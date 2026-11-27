"""Сверка двух банковых движков на периодических IM2 и исходных полных кадрах.

Документация: ../../../Docs/PreviewFrame.md#сверка-двух-движков-периодического-im2
"""
from array import array
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from ProbePreviewPolygon import context, ROOT
from CheckRowHighlight import make_context
from CheckStationIrqD3DBank import ObservedBank, BankedPorts
from InspectStationIm2Entry import prepare_input_profile
from CheckScreenUpdate import put
from skoolkit import CSimulator
from skoolkit.simulator import Simulator
from skoolkit.simutils import PC, SP, T, I, IFF, IM
import skoolkit.csimulator as csimulator


PERIOD, PULSE, RETURN, LIMIT = 71680, 32, 0x3FFF, 200000


class PeriodicPorts(BankedPorts):
    border = outfe = outfffd = 0
    out7ffd = 0x14

    def write_port(self, registers, port, value, offset=0):
        super().write_port(registers, port, value, offset)
        self.out7ffd = self.memory.o7ffd
        self.outfffd = self.selected


def original_fragments():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    raw_flow = (reports / 'ControlFlow.json').read_bytes()
    fragments = {key: bytearray() for key in ('matrix', 'im2')}
    count = 0
    for group in json.loads(raw_flow):
        for row in group['instructions']:
            key = ('matrix' if 0x40E0 <= row['address'] < 0x4107 else
                   'im2' if 0x4195 <= row['address'] < 0x41B1 else None)
            if group['name'] == 'D3D' or group['name'] == 'StationBoot' and key:
                raw = bytes.fromhex(row['hex'])
                offset = entries[row['slot']]['offset'] + row['offset']
                assert disk[offset:offset + len(raw)] == raw
                if group['name'] == 'StationBoot':
                    fragments[key].extend(raw)
                else:
                    count += 1
    assert count == 4086 and [len(fragments[k]) for k in ('matrix', 'im2')] == [39, 28]
    return fragments, manifest['sha256'], sha256(raw_flow).hexdigest()


class PeriodicFixture:
    def __init__(self, fragments, selector, model, width, height, origin):
        flat, preparation, initial = context()
        flat.recording = False
        flat[0x40E0:0x4107] = fragments['matrix']
        preparation.run(0x40E0, 0x4107)
        flat[0xE146] = model
        preparation.registers[:] = initial
        r = preparation.registers
        r[0], r[6], r[7], r[4], r[5] = selector, height - 1, width - 1, 0, 0
        r[20], r[21] = (origin[0] - 16) & 255, (origin[1] - 8) & 255
        preparation.run(0xE13C, RETURN)
        self.seed = preparation.registers.copy()
        _, _, banks = make_context()
        banks[5], banks[2], banks[4] = list(flat[0x4000:0x8000]), list(flat[0x8000:0xC000]), list(flat[0xC000:65536])
        memory, cpu, _ = self.machine(Simulator, banks)
        saved = list(memory[0x4195:0x41B1])
        put(memory, 0x4195, fragments['im2'])
        cpu.run(0x4195, 0x41B1)
        put(memory, 0x4195, saved)
        prepare_input_profile(memory, clear_screen=False)
        self.banks = [[list(bank) for bank in memory.banks]]
        for _ in range(2):
            cpu.registers[:] = self.seed
            cpu.registers[SP] = 0x7FFE
            cpu.run(0x6364, RETURN)
            self.banks.append([list(bank) for bank in memory.banks])

    @staticmethod
    def machine(engine, banks):
        memory = ObservedBank(banks=[list(bank) for bank in banks], out7ffd=0x14)
        cpu = engine(memory, config={'frame_duration': PERIOD, 'int_active': PULSE,
                                     'fast_ldir': False, 'fast_djnz': False})
        memory.cpu, memory.reads, memory.writes = cpu, [], []
        ports = PeriodicPorts([tuple(memory[a:a + 2]) for a in range(0x99B6, 0x99C2, 2)], 0, 0xA5)
        ports.memory = memory
        cpu.set_tracer(ports)
        return memory, cpu, ports

    def make(self, engine, angles, accumulator, phase, continuation, acceptance_phase):
        memory, cpu, ports = self.machine(engine, self.banks[phase])
        put(memory, 0xCDC7, angles)
        seed = self.seed.copy()
        seed[SP], seed[PC], seed[0] = 0x7FFE, 0xE07F, accumulator
        seed[T], seed[I], seed[IM], seed[IFF] = 3405 + continuation + acceptance_phase, 0x80, 2, 1
        cpu.registers[:] = array(cpu.registers.typecode, seed) if engine is CSimulator else seed
        return memory, cpu, ports


def python_frame(cpu):
    """Ограниченный цикл исходного Simulator.run, то же окно и проверка предыдущего opcode."""
    r, memory = cpu.registers, cpu.memory
    next_int = ((r[T] + PERIOD - PULSE) // PERIOD) * PERIOD
    for operations in range(1, LIMIT + 1):
        previous_pc = r[PC]
        cpu.run()
        if r[T] >= next_int:
            if r[T] < next_int + PULSE:
                if r[IFF]:
                    cpu.accept_interrupt(r, memory, previous_pc)
            else:
                next_int += PERIOD
        if r[PC] == RETURN:
            return operations
    return LIMIT


def main():
    fragments, disk_hash, flow_hash = original_fragments()
    samples = [((0, 0, 0), 0), ((0, 0, 0), 2), ((255, 254, 253), 1),
               ((8, 2, 0), 1), ((47, 30, 117), 1), ((9, 4, 3), 2)]
    profiles, witnesses = [], []
    all_cases = 0
    for width, height, origin in ((128, 96, (0, 0)), (111, 71, (56, 64))):
        for selector, count in ((0, 7), (1, 4)):
            for model in range(count):
                fixture = PeriodicFixture(fragments, selector, model, width, height, origin)
                cases, irq_counts, fill_modes = 0, Counter(), Counter()
                image_differences = 0
                for angles, phase in samples:
                    for accumulator in (0, 1):
                        for continuation, acceptance in ((30, 0), (163, 31)):
                            wanted = dict(window=[width, height], selector=selector, model=model,
                                          angles=list(angles), header_phase=phase, accumulator=accumulator,
                                          continuation=continuation, acceptance_phase=acceptance)
                            results = []
                            for engine in (Simulator, CSimulator):
                                memory, cpu, ports = fixture.make(engine, angles, accumulator, phase, continuation, acceptance)
                                if engine is Simulator:
                                    operations = python_frame(cpu)
                                else:
                                    _, operations = cpu.trace(cpu.registers[PC], RETURN, LIMIT, 0, True,
                                                               None, None, None, None, None)
                                results.append((list(cpu.registers), [bytes(b) for b in memory.banks],
                                                ports.outputs.copy(), ports.reads.copy(), operations))
                            assert results[0] == results[1], wanted
                            assert cpu.registers[PC] == RETURN and cpu.registers[SP] == 0x8000, wanted
                            final_T = cpu.registers[T]
                            final_result = results[1]
                            memory, observed, ports = fixture.make(CSimulator, angles, accumulator, phase, continuation, acceptance)
                            observed_steps = 0
                            while True:
                                condition, steps = observed.trace(observed.registers[PC], 0xD41B, LIMIT, final_T, True,
                                                                  None, None, None, None, None)
                                observed_steps += steps
                                if observed.registers[PC] == RETURN and observed.registers[T] == final_T:
                                    break
                                assert condition == 3 and observed.registers[PC] == 0xD41B, wanted
                                mode = memory[0xC23B]
                                fill_modes[mode] += 1
                                if mode >= 5:
                                    witnesses.append(dict(**wanted, reason='extra_fill_mode', mode=mode))
                            assert (list(observed.registers), [bytes(b) for b in memory.banks],
                                    ports.outputs, ports.reads, observed_steps) == final_result, wanted
                            paging = [value for port, value in ports.outputs if port == 0x7FFD]
                            assert len(paging) % 2 == 0 and paging == [0x10, 0x14] * (len(paging) // 2), wanted
                            irq_counts[len(paging) // 2] += 1
                            ordinary_memory, ordinary, _ = fixture.make(CSimulator, angles, accumulator, phase, continuation, acceptance)
                            stop, _ = ordinary.trace(ordinary.registers[PC], RETURN, LIMIT, 0, False,
                                                      None, None, None, None, None)
                            assert stop == 3
                            different = sum(a != b for a, b in zip(ordinary_memory.banks[5][:6912], memory.banks[5][:6912]))
                            if different:
                                image_differences += 1
                                witnesses.append(dict(**wanted, reason='IRQ_bitmap_or_attributes_difference', bytes=different))
                            cases += 1
                assert cases == 24
                all_cases += cases
                profiles.append(dict(window=[width, height], selector=selector, model=model, cases=cases,
                    IRQ_count_distribution=dict(irq_counts), fill_modes=dict(fill_modes),
                    image_difference_cases=image_differences))
                print(json.dumps(profiles[-1]), flush=True)
    assert all_cases == 528
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=disk_hash, control_flow_sha256=flow_hash,
        helper_sha256={name: sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                       for name in ('ProbePreviewPolygon.py', 'CheckRowHighlight.py',
                                    'CheckStationIrqD3DBank.py', 'InspectStationIm2Entry.py')},
        accelerator_binary_name=Path(csimulator.__file__).name,
        accelerator_binary_sha256=sha256(Path(csimulator.__file__).read_bytes()).hexdigest(),
        cases=all_cases, profiles=profiles, witnesses=witnesses,
        all_30_registers_eight_banks_ports_and_operation_counts_equal=True,
        port_read_order_compared=True, port_write_order_compared=True,
        segmented_fill_observer_equal_to_uninterrupted_C_run=True,
        period=PERIOD, pulse=PULSE, prior_T_offset_base=3405,
        actual_station_IM2_executed=True, limited_prepared_input_and_music_profile=True,
        all_angles_and_phases_covered=False, source_game_bytes_patched=False,
        IRQ_executed=True, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/PreviewPeriodicEngineVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, cases=all_cases, witnesses=len(witnesses))), flush=True)


if __name__ == '__main__':
    main()
