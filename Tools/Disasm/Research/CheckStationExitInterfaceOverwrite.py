"""Чтения прежних Flags банка 0 при выходе станции через настоящее ПЗУ TR-DOS."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckStationExit import ROOT, Simulator, PC, SP, put
from CheckAwakenBasicRun import BasicLoadMemory, BasicReadPorts
from CheckBasicIntroDiskRead import prepare_memory
from CheckControlsLegacySectorRead import run_with_rom
from CheckRowHighlight import make_context
from CheckStationFlightCycle import DISK, ENTRIES


TARGETS = frozenset(0xF101 + 16 * index for index in range(46))


class EpochMemory(BasicLoadMemory):
    def __init__(self, banks):
        super().__init__()
        self.banks = [bytearray(bank) for bank in banks]
        self.memory = [None, self.banks[5], self.banks[2], None]
        self.out7ffd(0x1F)
        self.recording = False
        self.events = []
        self.written = set()
        self.early_reads = []

    def __getitem__(self, address):
        if isinstance(address, slice):
            return [self[index] for index in range(*address.indices(65536))]
        if self.recording and address in TARGETS and self.o7ffd & 7 == 0:
            pc = self.registers[PC]
            self.events.append(('read', address, pc))
            if address not in self.written:
                self.early_reads.append((address, pc))
        return super().__getitem__(address)

    def __setitem__(self, address, value):
        if self.recording and isinstance(address, int) and address in TARGETS and self.o7ffd & 7 == 0:
            self.events.append(('write', address, self.registers[PC]))
            self.written.add(address)
        super().__setitem__(address, value)


def inspect():
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    assert sha256(basic).hexdigest() == '8d93c3342321e9d1e51d60afcd7d15f6a7afd978c231b43435a7c0757c60b9a3'
    assert sha256(dos).hexdigest() == 'e21d37271d087eab5ef8f88d8f3a58c8c19da1fa857b9790eaa974b231db9e13'
    assert sha256(DISK).hexdigest() == '55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    assert dos[0x3FE5:0x3FEF] == bytes.fromhex('dbffe6c028faf8eda218')
    station, _, banks = make_context()
    music = ENTRIES[10]
    banks[3][0x1B00:0x1B00 + music['length']] = DISK[music['offset']:music['offset'] + music['length']]
    memory = EpochMemory(banks)
    memory.roms = (basic, basic)
    memory.out7ffd(0x1F)
    # Системные переменные и исходное положение головки являются условиями стенда.
    flat = prepare_memory(basic)
    put(memory, 0x5C00, flat[0x5C00:0x5D3E])
    memory[0x5D06] = 9
    memory[0x6306] = 0x16
    put(memory, 0x4200, station[0x216C:0x226C])
    initial = bytes(memory.banks[0][address - 0xC000] for address in sorted(TARGETS))
    # Станционный цикл сохраняет SP=5FFF, стек 7FFE перекрывался бы загрузкой ACTION.
    cpu = Simulator(memory, {'PC': 0x4200, 'SP': 0x5FFF, 'IY': 0x5C3A},
                    config={'fast_ldir': False})
    memory.registers = cpu.registers
    ports = BasicReadPorts(memory)
    cpu.set_tracer(ports)

    def set_rom(image):
        memory.memory[0] = image

    # Наблюдение включает исходный загрузчик, инициализатор музыки и реальное ПЗУ.
    memory.recording = True
    visits, keyboard = run_with_rom(cpu, basic, dos, set_rom, 0x4236, step_limit=3000000)
    memory.recording = False
    assert not memory.early_reads, memory.early_reads[:10]
    assert memory.written == TARGETS
    action = ENTRIES[17]
    raw = DISK[action['offset']:action['offset'] + action['allocated_length']]
    assert bytes(memory[0x6000:0x6000 + len(raw)]) == raw
    assert cpu.registers[SP] == 0x5FFF and memory.o7ffd == 0x18
    writes = [event for event in memory.events if event[0] == 'write']
    assert len(writes) == 46 and {event[2] for event in writes} == {0x3FEC}
    accesses = Counter(event[0] for event in memory.events)
    # Полный список файловых секторов включает лишнее чтение начала DATAS.
    first = action['offset'] // 256
    indices = range(first, first + action['sector_count'] + 1)
    expected_sectors = [(index // 16, index % 16 + 1) for index in indices]
    assert [sector for sector in ports.attempts if sector[0]] == expected_sectors
    assert ports.read_destinations[-1] == (expected_sectors[-1], 0x5D25)
    # Отдельный CPU-контроль наблюдателя проверяет все адреса, срез и другой банк.
    control = EpochMemory(banks)
    control.roms = (basic, basic)
    control.out7ffd(0x18)
    probe = Simulator(control)
    control.registers = probe.registers
    control.recording = True
    read_pc, write_pc = basic.index(b'\x7e'), basic.index(b'\x77')
    for address in sorted(TARGETS):
        probe.registers[6:8] = [address >> 8, address & 255]
        probe.registers[PC] = read_pc
        probe.run()
        assert control.early_reads[-1] == (address, read_pc)
        probe.registers[PC] = write_pc
        probe.run()
        assert address in control.written
        probe.registers[PC] = read_pc
        count = len(control.early_reads)
        probe.run()
        assert len(control.early_reads) == count
    assert len(control.early_reads) == 46
    assert Counter(event[0] for event in control.events) == {'read': 92, 'write': 46}
    control.events = []
    assert len(control[0xF100:0xF3D3]) == 0x2D3
    assert {event[1] for event in control.events} == TARGETS and len(control.events) == 46
    control.events = []
    control.out7ffd(0x19)
    for address in TARGETS:
        value = control[address]
        control[address] = value
    assert not control.events
    control.recording = False
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                original_disk_sha256=sha256(DISK).hexdigest(),
                basic_rom_sha256=sha256(basic).hexdigest(), dos_rom_sha256=sha256(dos).hexdigest(),
                start_PC=0x4200, stop_PC=0x4236, bank=0,
                target_addresses=sorted(TARGETS), original_values=initial.hex(),
                old_value_reads_before_first_write=[], first_write_PC=0x3FEC,
                overwritten_bytes=46, read_write_counts=dict(accesses),
                physical_ACTION_allocation_compared=True, read_sectors=ports.attempts,
                ROM_landmarks=dict(visits), keyboard_checks=keyboard,
                observer_positive_controls_passed=True, CPU_read_controls=92,
                CPU_write_controls=46, slice_read_controls=46, wrong_bank_controls=92,
                entry_SP=0x5FFF, exit_SP=cpu.registers[SP], fast_LDIR=False,
                actual_ROM_executed=True, DOS_calls_substituted=False,
                staged_station_RAM_and_system_variables_are_fixtures=True,
                FDC_is_a_sector_model=True, interrupts_executed=False,
                ACTION_entry_executed=False, all_game_paths_proved=False,
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    report = inspect()
    (ROOT / 'Tools/Disasm/Reports/StationExitInterfaceOverwriteVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('TR-DOS: 46 прежних Flags перезаписаны до чтения, весь ACTION совпадает с образом.')
