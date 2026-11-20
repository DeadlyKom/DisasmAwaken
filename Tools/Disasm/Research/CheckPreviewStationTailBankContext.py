"""Полные кадры D3D с разделением банка 4 и неизвестного хвоста STATIONF банка 0.

Документация: ../../../Docs/UnclassifiedRanges.md#хвост-stationf-и-совпадающие-адреса-d3d
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckActionParameterActivation import RecordedBanks
from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator
from CheckScreenUpdate import PortTrace, put
from ProbePreviewPolygon import context


class TailBanks(RecordedBanks):
    watching = False

    def __getitem__(self, address):
        if self.watching and isinstance(address, int) and 0xF4DE <= address <= 0xFFFF and self.o7ffd & 7 == 0:
            self.tail_reads.append((self.cpu.registers[PC], address))
        return super().__getitem__(address)

    def __setitem__(self, address, value):
        if self.watching and isinstance(address, int) and 0xF4DE <= address <= 0xFFFF and self.o7ffd & 7 == 0:
            self.tail_writes.append((self.cpu.registers[PC], address, value))
        super().__setitem__(address, value)


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {e['slot']: e for e in manifest['entries']}
    allocation_hashes = {}
    # Проверка секторных источников, которые использует готовый стенд предпросмотра.
    for slot in (4, 6, 7):
        entry = entries[slot]
        raw = (ROOT / (entry['path'] + '.sectors.bin')).read_bytes()
        assert raw == disk[entry['offset']:entry['offset'] + entry['allocated_length']]
        allocation_hashes[str(slot)] = sha256(raw).hexdigest()
    station = disk[entries[4]['offset']:entries[4]['offset'] + entries[4]['length']]
    original_tail = station[0x94DE:]
    assert original_tail == bytes(2850)
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    initialization = bytearray()
    # Проверка реального фрагмента инициализации матрицы перед подготовкой моделей.
    for group in json.loads(flow_bytes):
        if group['name'] != 'StationBoot':
            continue
        for row in group['instructions']:
            if 0x40E0 <= row['address'] < 0x4107:
                raw = bytes.fromhex(row['hex'])
                assert raw == station[row['offset']:row['offset'] + len(raw)]
                assert row['address'] == 0x40E0 + len(initialization)
                initialization.extend(raw)
    assert len(initialization) == 0x27
    # Проверка наблюдателя чтением и записью прежнего значения в реальном отображении банка 0.
    probe = TailBanks(banks=[bytearray(0x4000) for _ in range(8)], out7ffd=0x10)
    put(probe, 0x4000, bytes.fromhex('3a44f53248f5'))
    probe_cpu = Simulator(probe)
    probe.cpu = probe_cpu
    probe.tail_reads, probe.tail_writes = [], []
    probe_cpu.registers[PC] = 0x4000
    probe.watching = True
    probe_cpu.run()
    probe_cpu.run()
    assert probe.tail_reads == [(0x4000, 0xF544)]
    assert probe.tail_writes == [(0x4003, 0xF548, 0)]
    cases = []
    # Исполнение всех одиннадцати исходных моделей и четырёх последовательных кадров каждой.
    for selector, count in ((0, 7), (1, 4)):
        for model in range(count):
            flat, flat_cpu, initial = context()
            flat[0x40E0:0x4107] = initialization
            flat_cpu.run(start=0x40E0, stop=0x4107)
            flat[0xE146] = model
            flat_cpu.registers[:] = initial
            r = flat_cpu.registers
            r[0], r[6], r[7], r[4], r[5] = selector, 95, 127, 0, 0
            r[20], r[21] = 240, 248
            flat_cpu.run(start=0xE13C, stop=0x3FFF)
            banks = [bytearray(0x4000) for _ in range(8)]
            for bank, address in ((5, 0x4000), (2, 0x8000), (4, 0xC000)):
                banks[bank][:] = bytes(flat[address:address + 0x4000])
            banks[0][:] = station[0x6000:0xA000]
            memory = TailBanks(banks=banks, out7ffd=0x14)
            cpu = Simulator(memory, config={'fast_ldir': False, 'fast_djnz': False})
            memory.cpu = cpu
            for accumulator in (0, 1, 2, 255):
                flat[0x7FFE:0x8000] = [255, 63]
                put(memory, 0x7FFE, [255, 63])
                r = flat_cpu.registers
                r[PC], r[SP], r[0], r[26] = 0xE07F, 0x7FFE, accumulator, 0
                cpu.registers[:] = r
                ports = PortTrace(cpu)
                cpu.set_tracer(ports)
                memory.tail_reads, memory.tail_writes, memory.writes = [], [], []
                memory.watching = memory.recording = True
                for _ in range(200000):
                    if cpu.registers[PC] == 0x3FFF:
                        break
                    cpu.run()
                else:
                    raise AssertionError(('frame_limit', selector, model, accumulator))
                memory.watching = memory.recording = False
                flat_cpu.run(start=0xE07F, stop=0x3FFF)
                assert list(cpu.registers) == list(flat_cpu.registers)
                assert bytes(memory[0x4000:0x10000]) == bytes(flat[0x4000:])
                assert not ports.writes and memory.o7ffd == 0x14
                assert not memory.tail_reads and not memory.tail_writes
                assert bytes(memory.banks[0][0x34DE:]) == original_tail
                for address in (0xF544, 0xF548):
                    assert (4, address & 0x3FFF, flat[address]) in memory.writes
                assert all(bank in (2, 4, 5) for bank, _, _ in memory.writes)
                cases.append(dict(selector=selector, model=model, accumulator=accumulator,
                    physical_bank4_F544=memory.banks[4][0x3544],
                    physical_bank4_F548=memory.banks[4][0x3548],
                    bank0_tail_reads=0, bank0_tail_writes=0))
    helpers = ('ProbePreviewPolygon.py', 'CheckRowHighlight.py', 'CheckActionParameterActivation.py', 'CheckScreenUpdate.py')
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_allocation_sha256=allocation_hashes,
        helper_source_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
                              for name in helpers},
        cases=cases, CPU_frames=len(cases), flat_reference_frames=len(cases),
        bank4_same_numeric_addresses_actually_written=True,
        all_current_visible_RAM_and_registers_match_flat_model=True,
        physical_bank0_F4DE_FFFF_reads_or_writes=0, original_2850_tail_bytes_unchanged=True,
        same_value_read_write_positive_probe=True, page_14_prepared=True,
        original_setup_and_matrix_initialization_executed=True,
        EI_executed_but_interrupt_delivery_disabled=True,
        all_station_paths_or_global_tail_unused_proved=False,
        assembly_executed=False, native_execution=False)
    (reports / 'PreviewStationTailBankContextVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, CPU_frames=len(cases), bank0_tail_accesses=0)))


if __name__ == '__main__':
    check()
