"""Исходная команда RUN, чтение первого сектора AWAKEN и переход BASIC на USR."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from BasicProgramData import detached_line_suffix, line_token_from_rom
from CheckBasicIntroDiskRead import FileReadPorts, prepare_memory
from CheckControlsLegacySectorRead import run_with_rom
from CheckMusic import PC, SP, Simulator
from CheckScreenUpdate import put
from CheckStationFlightCycle import DISK, ENTRIES, ROOT
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simutils import H, L


class BasicLoadMemory(SliceableMemory):
    def __init__(self):
        super().__init__(out7ffd=0x10)
        self.registers = None
        self.load_writes = []
        self.watched_addresses = frozenset()
        self.watched_upper_bank = None
        self.watched_accesses = []

    def is_watched(self, address):
        if not isinstance(address, int) or address not in self.watched_addresses:
            return False
        bank = self.watched_upper_bank
        if isinstance(bank, dict):
            bank = bank[address]
        return address < 0xC000 or bank is None or self.o7ffd & 7 == bank

    def __getitem__(self, address):
        if isinstance(address, slice):
            return [self[index] for index in range(*address.indices(65536))]
        if self.is_watched(address):
            self.watched_accesses.append(('read', address, self.registers[PC]))
        return super().__getitem__(address)

    def __setitem__(self, address, value):
        if isinstance(address, int) and self.registers is not None and self.registers[PC] == 0x2FF0:
            self.load_writes.append((address, value))
        if self.is_watched(address):
            self.watched_accesses.append(('write', address, self.registers[PC]))
        super().__setitem__(address, value)


def verify_tail_observer(basic):
    """Отдельные контроли чтений и записей до использования наблюдателя в загрузке."""
    memory = BasicLoadMemory()
    memory.roms = (basic, basic)
    memory.out7ffd(0x10)
    cpu = Simulator(memory)
    memory.registers = cpu.registers
    addresses = frozenset(range(0x5DA1, 0x5E25))
    memory.watched_addresses = addresses
    controls = []
    # Исполнение одиночных LD A,(HL) и LD (HL),A на каждом адресе хвоста.
    # Используются байты ПЗУ как изолированные opcode, вызов процедур ПЗУ не моделируется.
    for operation, opcode in (('read', 0x7E), ('write', 0x77)):
        pc = basic.index(bytes((opcode,)))
        assert memory[pc] == opcode
        for address in sorted(addresses):
            cpu.registers[PC] = pc
            cpu.registers[H], cpu.registers[L] = address >> 8, address & 255
            cpu.registers[0] = memory.memory[address // 0x4000][address % 0x4000]
            cpu.run()
            assert cpu.registers[PC] == pc + 1
        controls.append(dict(operation=operation, isolated_opcode=opcode, ROM_byte_offset=pc,
                             watched_addresses=len(addresses)))
    expected = Counter((row['operation'], address, row['ROM_byte_offset'])
                       for row in controls for address in addresses)
    assert Counter(memory.watched_accesses) == expected
    memory.watched_accesses.clear()
    # Проверка среза через обе границы, внешние адреса не должны попасть в журнал.
    pc = controls[0]['ROM_byte_offset']
    cpu.registers[PC] = pc
    values = memory[0x5DA0:0x5E26]
    assert len(values) == 134
    assert Counter(memory.watched_accesses) == Counter(('read', address, pc) for address in addresses)
    return dict(isolated_CPU_read_controls=132, same_value_CPU_write_controls=132,
                slice_read_controls=132, slice_outside_endpoints_excluded=True,
                controls=controls, separate_memory_from_boot_profile=True)


class BasicReadPorts(FileReadPorts):
    def __init__(self, memory):
        super().__init__(0)
        self.memory = memory
        self.read_destinations = []
        self.watched_sector = None

    def write_port(self, registers, port, value, offset):
        if port == 0x7FFD and registers[PC] >= 0x4000:
            self.memory.out7ffd(value)
        else:
            super().write_port(registers, port, value, offset)

    def read_port(self, registers, port, offset=0):
        if registers[PC] >= 0x4000:
            return 0 if port & 255 in (0x1F, 0xDF) else 255
        if port & 255 == 0x7F and self.commands[-1:] == [0x80] and not self.cursor:
            self.read_destinations.append((self.attempts[-1], registers[H] * 256 + registers[L]))
            if self.attempts[-1] == self.watched_sector:
                self.memory.watched_accesses.clear()
        return super().read_port(registers, port, offset)


def load_basic(basic, dos, *, memory_factory=None, cpu_probe=None):
    observer_controls = verify_tail_observer(basic)
    entry = ENTRIES[3]
    offset = entry['offset']
    length = entry['length']
    raw = DISK[offset:offset + 256]
    detached_line = detached_line_suffix(raw)
    assert detached_line[4] == line_token_from_rom(basic)
    origin = 0x5D3B
    buffer_size = 0x101
    stack = 0xFEFE

    memory = (memory_factory or BasicLoadMemory)()
    memory.roms = (basic, basic)
    memory.out7ffd(0x10)
    flat = prepare_memory(basic)
    put(memory, 0x5C00, flat[0x5C00:0x5D3E])
    # Фикстура редактора начинается с пустой программы и уже набранного RUN.
    header = DISK[3 * 16:4 * 16]
    line = b'\xf7"' + header[:8].rstrip(b' ') + b'"\r\x80'
    edit_line = origin + 1
    put(memory, edit_line, line)
    for address in (0x5C61, 0x5C63, 0x5C65):
        put(memory, address, (edit_line + len(line)).to_bytes(2, 'little'))
    memory[0x5CB6], memory[0x5D0C], memory[0x5CF8], memory[0x5C3B] = 0xF4, 0xFF, 0, 0x80
    put(memory, 0x5D13, b'\x54\xff')
    put(memory, 0x5D1A, b'\xcb\x02')
    put(memory, 0x5D1C, stack.to_bytes(2, 'little'))
    ports = BasicReadPorts(memory)
    cpu = Simulator(memory, {'PC': 0x02FC, 'SP': stack, 'IY': 0x5C3A}, state={'im': 1},
                    config={'fast_ldir': False, 'fast_djnz': True})
    cpu.set_tracer(ports)
    memory.registers = cpu.registers
    if cpu_probe is not None:
        cpu_probe(cpu)

    def set_rom(image):
        memory.memory[0] = image

    # Разбор RUN и загрузка файла завершаются на входе обработчика автозапуска.
    tail_offset = length + 5
    tail_start = 0x5D25 + tail_offset
    tail_end = 0x5D25 + 0x0100
    first_sector = (entry['first_track'], entry['first_sector'] + 1)
    ports.watched_sector = first_sector
    memory.watched_addresses = frozenset(range(tail_start, tail_end))
    run_with_rom(cpu, basic, dos, set_rom, 0x012A, initial_dos=True)
    ports.watched_sector = None
    tail_accesses = memory.watched_accesses.copy()
    memory.watched_addresses = frozenset()
    memory.watched_accesses.clear()
    tail_reads = [address for operation, address, _ in tail_accesses if operation == 'read']
    tail_writes = [address for operation, address, _ in tail_accesses if operation == 'write']
    assert not tail_reads, tail_accesses
    assert tail_writes == list(range(tail_start, tail_end)), tail_accesses
    catalogue = [(0, 9), (0, 1), (0, 1)]
    assert ports.attempts == catalogue + [first_sector]
    assert ports.read_destinations == [(sector, 0x5D25) for sector in ports.attempts]
    assert bytes(memory[0x5CDD:0x5CED]) == header
    staged = int.from_bytes(memory[0x5C53:0x5C55], 'little')
    assert staged == origin + buffer_size
    assert memory.load_writes == [(staged + index, value) for index, value in enumerate(raw[:length + 5])]
    memory.registers = None
    assert bytes(memory[0x5D25:0x5E25]) == raw
    assert bytes(memory[staged:staged + length + 5]) == raw[:length + 5]
    assert bytes(memory[staged + length:staged + length + 4]) == b'\x80\xaa\x14\x00'
    usr = int.from_bytes(raw[115:117], 'little')
    memory.registers = cpu.registers
    memory.watched_addresses = frozenset(range(tail_start, tail_end))
    run_with_rom(cpu, basic, dos, set_rom, usr, initial_dos=True)
    memory.watched_addresses = frozenset()
    memory.registers = None
    overwritten = set()
    original_reads = []
    for operation, address, pc in memory.watched_accesses:
        if operation == 'write':
            overwritten.add(address)
        elif address not in overwritten:
            original_reads.append((address, pc))
    memory.watched_accesses.clear()
    assert not original_reads, original_reads
    assert overwritten == set(range(tail_start, tail_end)), overwritten
    assert usr == 0x5D41 and bytes(memory[origin:origin + length]) == raw[:length]
    assert int.from_bytes(memory[0x5C53:0x5C55], 'little') == origin
    assert bytes(memory[0x5C45:0x5C47]) == b'\x14\x00'
    next_track, next_sector = divmod(offset // 256 + 1, 16)
    assert bytes(memory[0x5CF4:0x5CF6]) == bytes((next_sector, next_track))
    return cpu, ports, dict(logical_basic_bytes=length, copied_bytes_before_buffer_release=length + 5,
                            copied_byte_after_autostart=raw[length + 4],
                            detached_line_suffix=dict(token=detached_line[4], token_text='LINE',
                                                      decimal_digits=detached_line[5:7].decode('ascii'),
                                                      original_command_established=False),
                            first_sector_tail=dict(file_offsets=[tail_offset, 0x0100],
                                                   observer_controls=observer_controls,
                                                   buffer_addresses=[tail_start, tail_end],
                                                   reads_before_autostart=len(tail_reads),
                                                   writes_before_autostart=len(tail_writes),
                                                   original_reads_until_usr=len(original_reads),
                                                   overwritten_before_usr=len(overwritten)),
                            directory_and_service_reads=catalogue, first_sector=first_sector,
                            sector_read_destination=ports.read_destinations[-1][1],
                            autostart_line=20, actual_basic_usr_entry=usr,
                            next_intro_sector_word=next_track * 256 + next_sector,
                            catalogue_header_supplied=False, editor_command_parsing_executed=True,
                            input_line_supplied_as_basic_tokens=True)


def model_rom_context(dos_rom):
    """ПЗУ и системные переменные после настоящего входа BASIC в загрузчик."""
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = dos_rom.read_bytes()
    assert len(basic) == len(dos) == 0x4000
    cpu, _, _ = load_basic(basic, dos)
    return basic, dos, bytes(cpu.memory[0x5C00:0x5D25])


def continue_RUN_to_intro(basic,dos):
    """Один CPU от RUN через настоящий USR до 6500, без повторной подготовки машинного входа.

    Документация: ../../../Docs/BasicProgram.md#непрерывная-модель-run-usr-и-чтения-вступления
    """
    assert sha256(DISK).hexdigest()=='55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    cpu,ports,trace=load_basic(basic,dos)
    memory=cpu.memory
    assert cpu.registers[PC]==0x5D41
    # Сохранение границы чтений RUN, контроллер и системные переменные не сбрасываются.
    before_attempts=list(ports.attempts)
    before_destinations=list(ports.read_destinations)
    memory.registers=cpu.registers

    def set_rom(image):
        memory.memory[0]=image

    run_with_rom(cpu,basic,dos,set_rom,0x6500)
    entry=ENTRIES[3]
    first=entry['offset']//256+1
    count=entry['sector_count']-1
    expected=[(index//16,index%16+1) for index in range(first,first+count)]
    actual=ports.attempts[len(before_attempts):]
    destinations=ports.read_destinations[len(before_destinations):]
    # Проверка всей последовательности секторов, включая отсутствие повторного чтения первого сектора BASIC.
    assert count==44 and actual==expected and tuple(trace['first_sector']) not in actual
    assert destinations==[(sector,0x6400+256*i) for i,sector in enumerate(expected)]
    assert bytes(memory[0x6400:0x9000])==DISK[first*256:(first+count)*256]
    assert cpu.registers[PC]==0x6500 and cpu.registers[SP]==0x5FFF
    assert bytes(memory[0x5CF4:0x5CF6])==bytes((0x0E,0x14))
    return dict(passed=True,**trace,original_disk_sha256=sha256(DISK).hexdigest(),
        dos_rom_sha256=sha256(dos).hexdigest(),basic_rom_sha256=sha256(basic).hexdigest(),
        continued_after_actual_BASIC_USR_without_CPU_or_FDC_reset=True,
        intro_read=dict(sectors=actual,destinations=destinations,
            sector_coordinates='track_zero_based_sector_one_based',
            count=count,first_file_offset=256,compared_bytes=44*256,
            first_BASIC_sector_reread=False,stop_PC=0x6500,final_SP=0x5FFF,
            following_sector_word=0x140E),
        later_reads_after_6500_excluded=False,modelled_FDC_and_ROM_paging=True,
        asynchronous_IRQ_executed=False,assembly_executed=False,native_execution=False)


def inspect_first_sector_over_existing_cycle(basic,dos):
    """Наблюдение секторного журнала существующего сквозного сценария без дублирования его исполнения.

    Документация: ../../../Docs/BasicProgram.md#первый-сектор-в-существующем-сквозном-сценарии
    """
    from CheckBootBankFileReads import check_intro_transition
    captured=[]

    def capture(cpu):
        captured.append((cpu,cpu.tracer))

    # Существующая модель задаёт исходные устройства, выбор покупок и гиперперехода по своему договору.
    result=check_intro_transition(basic,dos,0,mark_context=False,cpu_probe=capture)
    assert len(captured)==1
    cpu,ports=captured[0]
    first=tuple(result['basic_run']['first_sector'])
    indices=[i for i,sector in enumerate(ports.attempts) if sector==first]
    assert indices==[len(result['basic_run']['directory_and_service_reads'])]
    prior_path=ROOT/'Tools/Disasm/Reports/BootBankFileReadsVerification.json'
    prior_bytes=prior_path.read_bytes();prior=json.loads(prior_bytes)
    # Сравнение в представлении JSON, с отдельной проверкой позднее добавленного свидетельства наблюдателя.
    current=json.loads(json.dumps(result))
    previous=prior['intro_transitions'][0]
    standalone_path=ROOT/'Tools/Disasm/Reports/AwakenBasicRunVerification.json'
    standalone_bytes=standalone_path.read_bytes();standalone=json.loads(standalone_bytes)
    controls=current['basic_run']['first_sector_tail']['observer_controls']
    assert prior['passed'] and standalone['passed']
    assert controls==standalone['first_sector_tail']['observer_controls']
    qualified_previous=json.loads(json.dumps(previous))
    historical_missing_controls='observer_controls' not in qualified_previous['basic_run']['first_sector_tail']
    if historical_missing_controls:
        qualified_previous['basic_run']['first_sector_tail']['observer_controls']=controls
    assert current==qualified_previous
    report=dict(passed=True,original_disk_sha256=sha256(DISK).hexdigest(),
        dos_rom_sha256=sha256(dos).hexdigest(),basic_rom_sha256=sha256(basic).hexdigest(),
        reused_scenario='CheckBootBankFileReads.check_intro_transition(frames=0, mark_context=False)',
        reused_report='Tools/Disasm/Reports/BootBankFileReadsVerification.json',
        reused_report_sha256=sha256(prior_bytes).hexdigest(),reused_profile_index=0,
        existing_profile_previous_fields_reproduced_exactly=True,
        historical_profile_missing_observer_controls=historical_missing_controls,
        added_observer_controls_verified_against='Tools/Disasm/Reports/AwakenBasicRunVerification.json',
        added_observer_controls_report_sha256=sha256(standalone_bytes).hexdigest(),
        first_BASIC_sector=list(first),
        sector_coordinates='track_zero_based_sector_one_based',total_sector_reads=len(ports.attempts),
        first_BASIC_sector_read_indices=indices,first_BASIC_sector_read_after_initial_RUN=False,
        final_PC=cpu.registers[PC],final_SP=cpu.registers[SP],final_page=cpu.memory.o7ffd,
        original_model_purchase_and_hyperjump_fixtures_retained=True,
        all_game_paths_or_later_sector_reads_excluded=False,
        modelled_FDC_and_ROM_paging=True,assembly_executed=False,native_execution=False)
    assert report['original_disk_sha256']=='55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    return report


def inspect_detached_byte(basic, dos):
    from collections import Counter
    from CheckAuxiliaryMarkerDockingRoundTrip import install

    # Три физических позиции одного файлового смещения в фазах RUN.
    source, staged, relocated = (base + 0x7B for base in (0x5D25, 0x5E3C, 0x5D3B))
    ordered = []

    class AccessLog(Counter):
        def __setitem__(self, key, value):
            ordered.append(key)
            super().__setitem__(key, value)

    events = AccessLog()

    def probe(cpu):
        install(cpu, events, {source, staged, relocated})

    cpu, _, run = load_basic(basic, dos, cpu_probe=probe)
    assert run['actual_basic_usr_entry'] == 0x5D41 and run['copied_byte_after_autostart'] == 0x75
    assert dos[0x3FEC:0x3FEE] == b'\xED\xA2' and dos[0x2FF0:0x2FF2] == b'\xED\xB0'
    assert all(basic[pc:pc + 2] == b'\xED\xB0' for pc in (0x19F7, 0x33C3))
    assert [event for event in ordered if event[-1] == 0x75] == [
        ('write', 0x3FEC, source, 0x75), ('read', 0x2FF0, source, 0x75),
        ('write', 0x2FF0, staged, 0x75), ('read', 0x19F7, staged, 0x75),
        ('write', 0x19F7, relocated, 0x75),
    ]
    last_copy = ordered.index(('write', 0x19F7, relocated, 0x75))
    assert next(event for event in ordered[last_copy + 1:] if event[2] == relocated) == (
        'write', 0x33C3, relocated, 0)
    assert cpu.memory[relocated] == 0
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                file_offset=0x7B, sector_buffer_address=source, staged_address=staged,
                final_basic_relative_address=relocated, value_at_usr=cpu.memory[relocated],
                accesses=[dict(operation=operation, PC=pc, address=address, value=value)
                          for operation, pc, address, value in ordered],
                reached_original_usr=run['actual_basic_usr_entry'], assembly_executed=False,
                native_execution=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dos_rom', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--through-intro',action='store_true')
    mode.add_argument('--inspect-existing-cycle',action='store_true')
    mode.add_argument('--inspect-detached-byte', action='store_true')
    args = parser.parse_args()
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = args.dos_rom.read_bytes()
    assert len(basic) == len(dos) == 16384
    if args.inspect_detached_byte:
        report = inspect_detached_byte(basic, dos)
        (ROOT/'Tools/Disasm/Reports/AwakenBasicDetachedByteInspection.json').write_text(
            json.dumps(report, indent=2) + '\n', encoding='utf-8')
        return
    if args.inspect_existing_cycle:
        report=inspect_first_sector_over_existing_cycle(basic,dos)
        (ROOT/'Tools/Disasm/Reports/AwakenFirstSectorCycleReadsInspection.json').write_text(
            json.dumps(report,indent=2)+'\n',encoding='utf-8')
        print(json.dumps(report,indent=2))
        return
    if args.through_intro:
        report=continue_RUN_to_intro(basic,dos)
        (ROOT/'Tools/Disasm/Reports/AwakenRUNToIntroVerification.json').write_text(
            json.dumps(report,indent=2)+'\n',encoding='utf-8')
        print(json.dumps(dict(passed=True,continued_to_intro=True,sectors=44,bytes_compared=11264)))
        return
    _, _, trace = load_basic(basic, dos)
    report = dict(passed=True, **trace, dos_rom_sha256=sha256(dos).hexdigest(),
                  basic_rom_sha256=sha256(basic).hexdigest(), assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/AwakenBasicRunVerification.json').write_text(
        json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
