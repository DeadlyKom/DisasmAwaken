"""Один IM2 после упаковки узла, влияние аппаратного PC на Next.

Документация: ../../../Docs/PreviewQueue.md#irq-после-последнего-push-узла
"""
from hashlib import sha256
import json
from pathlib import Path

from ProbePreviewPolygon import context, ROOT
from InspectStationIm2Entry import prepare_input_profile
from CheckStationIrqD3DBank import ObservedBank, BankedPorts
from CheckRowHighlight import make_context
from CheckScreenUpdate import put
from skoolkit.simulator import Simulator
from skoolkit.simutils import PC, SP, I, IFF, IM, T


BOUNDARY, NEXT_OBJECT = 0xEEEB, 0xEEF9
PHYSICAL = [*range(12), SP, I, *range(16, 24), PC, IFF, IM]


def main():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    fragments = {'matrix': bytearray(), 'im2': bytearray()}
    code = {}
    for group in flow:
        for row in group['instructions']:
            if group['name'] == 'D3D':
                code[row['address']] = row
            key = ('matrix' if 0x40E0 <= row['address'] < 0x4107 else
                   'im2' if 0x4195 <= row['address'] < 0x41B1 else None)
            if group['name'] == 'D3D' or group['name'] == 'StationBoot' and key:
                raw = bytes.fromhex(row['hex'])
                offset = entries[row['slot']]['offset'] + row['offset']
                assert disk[offset:offset + len(raw)] == raw
                if group['name'] == 'StationBoot':
                    fragments[key].extend(raw)
    assert len(code) == 4086 and [len(fragments[key]) for key in ('matrix', 'im2')] == [39, 28]
    assert code[0xEEEA]['operation'] == 'PUSH HL'
    assert code[BOUNDARY]['operation'] == 'JP #ECAE'
    assert code[NEXT_OBJECT]['operation'] == 'PUSH HL'
    # Исходная первая модель и матрица, тот же профиль окна 128 на 96.
    flat, preparation, initial = context()
    flat.recording = False
    flat[0x40E0:0x4107] = fragments['matrix']
    preparation.run(start=0x40E0, stop=0x4107)
    flat[0xE146] = 0
    preparation.registers[:] = initial
    r = preparation.registers
    r[0], r[6], r[7], r[4], r[5], r[20], r[21] = 0, 95, 127, 0, 0, 240, 248
    preparation.run(start=0xE13C, stop=0x3FFF)
    _, _, template = make_context()
    template[5], template[2], template[4] = list(flat[0x4000:0x8000]), list(flat[0x8000:0xC000]), list(flat[0xC000:65536])

    def machine(banks, registers=None):
        memory = ObservedBank(banks=[bank.copy() for bank in banks], out7ffd=0x14)
        cpu = Simulator(memory)
        memory.cpu, memory.reads, memory.writes = cpu, [], []
        ports = BankedPorts([tuple(memory[a:a + 2]) for a in range(0x99B6, 0x99C2, 2)], 0, 0xA5)
        ports.memory = memory
        cpu.set_tracer(ports)
        if registers is not None:
            cpu.registers[:] = registers
        return memory, cpu

    memory, cpu = machine(template)
    saved = list(memory[0x4195:0x41B1])
    put(memory, 0x4195, fragments['im2'])
    cpu.run(start=0x4195, stop=0x41B1)
    put(memory, 0x4195, saved)
    prepare_input_profile(memory, clear_screen=False)
    cpu.registers[:] = preparation.registers
    r = cpu.registers
    r[SP], r[PC], r[0], r[T], r[I], r[IM], r[IFF] = 0x7FFE, 0xE07F, 0, 0, 0x80, 2, 1
    for _ in range(200000):
        if r[PC] == BOUNDARY:
            break
        assert r[PC] in code
        cpu.run()
    else:
        raise AssertionError('Не достигнута упаковка первого узла')
    assert (r[SP], memory[0xCF02], memory[0xCF03]) == (0xC701, 0, 14)
    assert memory[0xC700] == 1 and memory[0xC701] in (0, 1, 128, 129)
    checkpoint = r.copy()
    banks = [bank.copy() for bank in memory.banks]
    cases = []
    for interrupted in (False, True):
        memory, cpu = machine(banks, checkpoint)
        r = cpu.registers
        irq_T = 0
        hardware_writes = []
        if interrupted:
            # Выбранная граница IRQ задаётся стендом, периодическая достижимость не заявляется.
            memory.recording = True
            assert cpu.accept_interrupt(r, memory, 0xEEEA)
            hardware_writes = memory.writes.copy()
            assert [row[1:] for row in hardware_writes] == [(0xC6FF, 0xEB), (0xC700, 0xEE)]
            memory.writes.clear()
            for _ in range(20000):
                if r[PC] == BOUNDARY:
                    break
                cpu.run()
            else:
                raise AssertionError('IM2 не вернул управление к исходному JP')
            assert all(r[index] == checkpoint[index] for index in PHYSICAL)
            expected = banks[4].copy()
            expected[0x6FF], expected[0x700] = 0xEB, 0xEE
            assert memory.banks[4] == expected
            assert not memory.writes
            irq_T = r[T] - checkpoint[T]
            assert irq_T == 3405
            memory.recording = False
        nodes = []
        for step in range(200000):
            pc = r[PC]
            if pc == 0x3FFF:
                break
            assert pc in code or 0x6364 <= pc < 0x6396
            if pc == NEXT_OBJECT:
                address = r[6] * 256 + r[7]
                nodes.append(dict(address=address, next=memory[address], flags=memory[address + 1]))
                if interrupted and len(nodes) == 3:
                    break
            cpu.run()
        else:
            raise AssertionError('Не достигнут конец либо повторный узел')
        if interrupted:
            assert [row['address'] for row in nodes] == [0xC700, 0xC7EE, 0xC700]
            assert [row['next'] for row in nodes] == [0xEE, 0, 0xEE]
        else:
            assert r[PC] == 0x3FFF and [row['address'] for row in nodes] == [0xC700]
        cases.append(dict(IRQ=interrupted, IRQ_T=irq_T, hardware_writes=hardware_writes,
                          nodes=nodes, final_PC=r[PC], final_SP=r[SP], foreground_steps=step))
    result = dict(passed=True, source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        helper_sha256={name: sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                       for name in ('ProbePreviewPolygon.py', 'InspectStationIm2Entry.py',
                                    'CheckStationIrqD3DBank.py', 'CheckRowHighlight.py')},
        boundary_PC=BOUNDARY, boundary_SP=checkpoint[SP], boundary_base_T=checkpoint[T],
        flags_offset=1, next_offset=0, allocated_node_indices=[0], cases=cases,
        uninterrupted_frame_returns=True, interrupted_queue_walk_repeats_head=True,
        original_IM2_ISR_executed=True, original_code_and_queue_not_patched=True,
        IRQ_bank4_difference_only_hardware_PC_word=True,
        IRQ_restores_physical_registers_except_R_T=True,
        IRQ_boundary_selected_by_harness=True, periodic_IRQ_reachability_proved=False,
        limited_keyboard_music_profile=True, native_execution=False, assembly_executed=False)
    (reports / 'PreviewQueueInterruptLinkVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
