"""Условный RUN удалённой записи ZXTime от BASIC до границы распакованного кода.

Документация: ../../../Docs/DeletedXTimeArchive.md#вход-через-basic-и-пзу
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckAwakenBasicRun import BasicLoadMemory, BasicReadPorts, Simulator, PC, SP, ROOT, prepare_memory, put, run_with_rom
from skoolkit.simutils import B, C, D, E, H, L, IM


BASE = ROOT / 'Tools/Disasm'
RESEARCH = BASE / 'Research'


def digest(data):
    return sha256(data).hexdigest()


def read_rom(part, expected):
    raw = (RESEARCH / part).read_bytes()
    assert len(raw) == 0x4000 and digest(raw) == expected
    return raw


def check_line(raw, basic):
    # Проверка лексем непосредственно по строкам ПЗУ с установленным старшим битом последней буквы.
    start = 0x96
    tokens = {}
    for i in range(start, 0x215):
        if basic[i] & 128:
            tokens[0xA5 + len(tokens)] = basic[start:i] + bytes([basic[i] & 127])
            start = i + 1
    assert [tokens[k] for k in (0xFD, 0xD9, 0xC0, 0xEA, 0xF7)] == [b'CLEAR', b'INK', b'USR', b'REM', b'RUN']
    assert raw[:4] == b'\x00\x01\x43\x01' and raw[0x146:0x14B] == b'\r\x80\xaa\x01\x00'
    assert raw[4] == 0xFD and raw[12:15] == b'\x3a\xd9\xc0' and raw[22:24] == b'\x3a\xea'
    # Печатный ноль в обоих местах предшествует сохранённому ненулевому целому.
    for start, number in ((5, 0x5FFF), (15, 0x5D53)):
        assert raw[start:start+7] == b'0\x0e\x00\x00' + number.to_bytes(2, 'little') + b'\x00'
    assert 0x5D3B + 24 == 0x5D53 and raw[24] == 0xF3
    assert raw[0x37:0x42] == bytes.fromhex('21 00 60 06 26 CD 86 5D CD 00 60')
    assert raw[0x4B:0x54] == bytes.fromhex('ED 5B F4 5C 0E 05 C3 13 3D')


def inspect():
    basic = read_rom('vendor/skoolkit-10.1/skoolkit/resources/128-1.rom',
                     '8d93c3342321e9d1e51d60afcd7d15f6a7afd978c231b43435a7c0757c60b9a3')
    dos = read_rom('Runtime/Unreal/rom/trdos504t.rom',
                   'e21d37271d087eab5ef8f88d8f3a58c8c19da1fa857b9790eaa974b231db9e13')
    manifest = json.loads((BASE / 'Disk/Manifest.json').read_bytes())
    disk = (BASE / 'Disk/original.trd').read_bytes()
    assert digest(disk) == manifest['sha256'] == '55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    entry, = [e for e in manifest['entries'] if e['slot'] == 0]
    assert entry['deleted'] and (entry['offset'], entry['length'], entry['sector_count']) == (0x1000, 327, 237)
    assert disk[:9] == b'\x01XTime15B'
    raw = disk[0x1000:0xFD00]
    assert raw == (ROOT / (entry['path'] + '.sectors.bin')).read_bytes()
    assert digest(raw) == entry['sectors_sha256'] and digest(raw[:327]) == entry['payload_sha256']
    check_line(raw, basic)

    # Только копия для чтения через порты. Счётчик файлов и координаты секторов остаются прежними.
    fixture = b'Z' + disk[1:]
    memory = BasicLoadMemory()
    memory.roms = (basic, basic)
    memory.out7ffd(0x10)
    put(memory, 0x5C00, prepare_memory(basic)[0x5C00:0x5D3E])
    origin, stack = 0x5D3B, 0xFEFE
    line = b'\xf7"' + fixture[:8] + b'"\r\x80'
    put(memory, origin + 1, line)
    for address in (0x5C61, 0x5C63, 0x5C65):
        put(memory, address, (origin + 1 + len(line)).to_bytes(2, 'little'))
    memory[0x5CB6], memory[0x5D0C], memory[0x5CF8], memory[0x5C3B] = 0xF4, 0xFF, 0, 0x80
    put(memory, 0x5D13, b'\x54\xff')
    put(memory, 0x5D1A, b'\xcb\x02')
    put(memory, 0x5D1C, stack.to_bytes(2, 'little'))
    ports = BasicReadPorts(memory)
    ports.disk = fixture
    cpu = Simulator(memory, {'PC': 0x02FC, 'SP': stack, 'IY': 0x5C3A}, state={'im': 1},
                    config={'fast_ldir': False, 'fast_djnz': True})
    cpu.set_tracer(ports)
    r = memory.registers = cpu.registers
    checkpoints = []

    def word(a):
        return int.from_bytes(memory[a:a+2], 'little')

    def set_rom(image):
        memory.memory[0] = image

    def boundary(pc, sp, tos):
        assert (r[PC], r[SP], word(sp), memory.o7ffd) == (pc, sp, tos, 0x10)
        checkpoints.append([pc, sp, tos, len(ports.attempts)])

    def reach(pc, sp, tos, trdos=False):
        run_with_rom(cpu, basic, dos, set_rom, pc, initial_dos=trdos)
        boundary(pc, sp, tos)

    # Проверка автозапуска, двух секторов BASIC и перехода внутрь REM.
    reach(0x012A, stack, 0, True)
    initial = [(0, 9), (0, 1), (0, 1), (1, 1), (1, 2)]
    assert ports.attempts == initial and word(0x5C53) == 0x5E3C
    assert bytes(memory[0x5E3C:0x5E3C+332]) == raw[:332]
    reach(0x5D53, 0x5FE6, 0x2D2B, True)
    assert (word(0x5C53), word(0x5CB2), word(0x5CF4)) == (origin, 0x5FFF, 0x0102)
    assert bytes(memory[origin:origin+327]) == raw[:327]
    assert (r[B], r[C]) == (0x5D, 0x53)

    # Временной профиль прерываний применяется только при выводе трёх строк.
    interrupts = Counter()
    accept = cpu.accept_interrupt

    def record_irq(registers, ram, pc):
        accepted = accept(registers, ram, pc)
        if accepted:
            assert registers[IM] == 1 and registers[PC] == 0x38
            interrupts[pc] += 1
        return accepted

    cpu.accept_interrupt = record_irq
    cpu.run(stop=0x5D86, interrupts=True)
    boundary(0x5D86, 0x5FE4, 0x5D7A)
    assert interrupts == {0x5DC1: 66} and memory[0x5DC1] == 0x76
    assert ports.attempts == initial and word(0x5FE6) == 0x2D2B
    reach(0x3D13, 0x5FE4, 0x5D7A)
    assert (r[H], r[L], r[D], r[E], r[B], r[C]) == (0x60, 0, 1, 2, 38, 5)
    reach(0x5D7A, 0x5FE6, 0x2D2B, True)
    sectors = [(n // 16, 1 + n % 16) for n in range(0x12, 0x38)]
    assert len(sectors) == 38 and ports.attempts == initial + sectors
    assert ports.read_destinations[5:] == [(s, 0x6000 + 256*i) for i, s in enumerate(sectors)]
    assert word(0x5CF4) == 0x0308 and bytes(memory[0x6000:0x8600]) == disk[0x1200:0x3800]

    # Сравнение слова, оставленного CALL, с сохранённым SP в перемещённой части распаковщика.
    reach(0x6000, 0x5FE4, 0x5D7D)
    assert word(0x5FE6) == 0x2D2B and bytes(memory[0x5D7D:0x5D80]) == b'\xcd\x8f\x5d'
    relocated = bytearray(memory[0x6025:0x6103])
    assert relocated[0xD7:0xDE] == bytes.fromhex('31 00 00 FB C3 00 60')
    relocated[0xD8:0xDA] = r[SP].to_bytes(2, 'little')
    reach(0x5B00, 0x5FE4, 0x5D7D)
    assert bytes(memory[0x5B00:0x5BDE]) == relocated and word(0x5BD8) == 0x5FE4
    reach(0x5BDB, 0x5FE4, 0x5D7D)
    assert bytes(memory[0x5BDB:0x5BDE]) == b'\xc3\x00\x60'
    # Исполняется только JP, останавливаемся перед первой командой распакованного приложения.
    cpu.run()
    boundary(0x6000, 0x5FE4, 0x5D7D)
    assert word(0x5FE6) == 0x2D2B and ports.attempts == initial + sectors
    assert not any((cmd & 0xE0) == 0xA0 for cmd in ports.commands)
    assert ports.disk == fixture and (BASE / 'Disk/original.trd').read_bytes() == disk
    previous = json.loads((BASE / 'Reports/DeletedXTimeArchiveVerification.json').read_bytes())
    decoded = bytes(memory[0x6000:])
    assert len(decoded) == 40960 and decoded == (BASE / 'Extracted/Deleted/00__XTime15.B.unpacked.bin').read_bytes()
    assert digest(decoded) == previous['decoded_sha256'] and previous['sectors_preloaded_for_model']
    return dict(passed=True, source_sha256=digest(Path(__file__).read_bytes()), disk_sha256=digest(disk),
                basic_rom_sha256=digest(basic), dos_rom_sha256=digest(dos), decoded_sha256=digest(decoded),
                conditional_RUN=True, fixture_changes=[[0, 1, 90]], fixture_sha256=digest(fixture),
                initial_reads=initial, sector_count=len(sectors), first=sectors[0], last=sectors[-1],
                irq_scope=[0x5D53, 0x5D86], accepted_im1=interrupts[0x5DC1], halt=0x5DC1,
                checkpoint_columns=['PC', 'SP', 'stack_word', 'reads'], checkpoints=checkpoints, checkpoint_7ffd=0x10,
                copied_saved_sp_address=0x5BD8, decoded_bytes=len(decoded), expanded_application_executed=False,
                return_to_basic_loader_observed=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (BASE / 'Reports/DeletedXTimeBasicEntryVerification.json').write_text(
        json.dumps(result, indent=2) + '\n', encoding='utf8')
    print('ZXTime, 38 секторов, 66 прерываний IM 1, SP=#5FE4, возврат #5D7D, 40960 байтов')
