"""Повторные операции Station после замены начала каталога ошибочным SAVE.

Документация: ../../../Docs/ArchiveMenuHandoff.md#повторное-чтение-после-ошибочного-save
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckSaveSlotDosRom import (
    DISK, ENTRIES, MODES, ROOT, make_context, model_rom_context, payload,
    prepare_slot, put, run_slot,
)
from skoolkit.simutils import A, D, E, H, L, I, IFF, IM, IXh, IXl, IYh, IYl, PC, SP


SAVE, LOAD = MODES
REPORTS = ROOT / 'Tools/Disasm/Reports'
RESEARCH = ROOT / 'Tools/Disasm/Research'
BUFFER = 0x983B
SECTORS = [(0, 1), (0, 2)]
MODELS = ('CheckSaveSlotDosRom.py', 'CheckSaveSlotProtocol.py', 'CheckStationFlightCycle.py',
          'CheckAwakenBasicRun.py', 'CheckBasicIntroDiskRead.py', 'CheckControlsLegacySectorRead.py',
          'ProbeShipPreviewCallbacks.py', 'CheckRowHighlight.py')


def context():
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    prior = json.loads((REPORTS / 'SaveSlotDosRomVerification.json').read_bytes())
    basic, dos, sysvars = model_rom_context(RESEARCH / 'Runtime/Unreal/rom/trdos504t.rom')
    # сверка физических байтов и обоих ПЗУ с прежним опытом одиночной операции
    assert sha256(DISK).hexdigest() == manifest['sha256'] == prior['original_disk_sha256']
    assert sha256(basic).hexdigest() == prior['basic_rom_sha256']
    assert sha256(dos).hexdigest() == prior['dos_rom_sha256']
    assert len(DISK) == 655360 and DISK[0xFF0:0x1000] == bytes(16)
    assert DISK[0x8E4] == 44 and DISK[16 * 44:16 * 48:16] == bytes(4)
    _, _, banks = make_context()
    # STATIONF переносит участок с физического +#05CE по #6322 до подготовки панели
    start = ENTRIES[4]['offset'] + 0x5CE + 0x7421 - 0x6322
    assert bytes(banks[5][0x3421:0x3539]) == DISK[start:start + 0x118]
    for address in (0x745F, 0x746D, 0x74E8, 0x74F6):
        assert bytes(banks[5][address - 0x4000:address - 0x4000 + 3]) == b'\xCD\x13\x3D'
    return banks, basic, dos, sysvars


def next_panel(cpu, mode, row, block):
    # повторная подготовка виджета и кадра внешнего вызова по образцу prepare_slot
    # сохраняются тот же CPU, системные переменные, контроллер, диск и содержимое буфера DOS
    entry, _, draw, key, hover, _, _ = mode
    memory, reg = cpu.memory, cpu.registers
    record = 0xF0FD + 16 * key
    put(memory, record, (0, 0, 12, 8, 6, memory[record + 5]))
    put(memory, draw + 1, (key, 0))
    put(memory, 0x9CA6, (0xDE, 0xF3))
    put(memory, 0xF3DE, (*draw.to_bytes(2, 'little'), 1, 1))
    memory[hover] = row
    memory[0x9E78], memory[0xCA20], memory[0x9A82] = 0, 6, 0xA7
    reg[H], reg[L], reg[D], reg[E] = draw >> 8, draw & 255, 0, key
    reg[IXh], reg[IXl], reg[IYh], reg[IYl] = record >> 8, record & 255, 0x13, 0x57
    reg[A], reg[PC], reg[SP] = 1, entry, 0x7FFE
    put(memory, reg[SP], (0xFF, 0x3F))
    # перед LOAD все 512 байтов отличаются от ожидаемых, перед SAVE задаётся новый блок
    put(memory, BUFFER, block)


def transfer(cpu, ports, basic, dos, mode, row, index, searches, offset, expected):
    disk = ports.disk
    before = bytes(disk)
    read_count, write_count = len(ports.attempts), len(ports.written_sectors)
    call_count, request_count = len(cpu.dos_calls), len(cpu.transfer_requests)
    run_slot(cpu, basic, dos)
    reg, memory = cpu.registers, cpu.memory
    # проверка исполнения поиска, чтения описателя и ровно одного переноса по координатам
    assert (reg[PC], reg[SP], reg[I], reg[IM], reg[IFF]) == (0x3FFF, 0x8000, 0x80, 2, 1)
    assert memory.o7ffd == 0x10 and memory[0x9A82] == 0
    assert bytes(memory[0x7530:0x7539]) == b'SAVE' + bytes(((row + 48) & 255,)) + b'   s'
    calls = cpu.dos_calls[call_count:]
    assert [number for number, _ in calls] == [0x0A, 0x08, mode[-1]] and calls[1] == (8, index)
    descriptor = before[index * 16:index * 16 + 16]
    assert cpu.transfer_requests[request_count:] == [dict(
        track=offset // 4096, sector=offset // 256 % 16, count=2, buffer=BUFFER,
        descriptor=descriptor.hex())]
    # сверка показаний контроллера по отдельности для поиска, #08 и передачи данных
    reads = [(0, n) for n in searches] + [(0, 1 + index // 16)]
    sectors = [(n // 16, n % 16 + 1) for n in range(offset // 256, offset // 256 + 2)]
    assert ports.pending_offset is None and bytes(memory[BUFFER:BUFFER + 512]) == expected
    if mode == SAVE:
        assert offset == 0 and sectors == SECTORS
        assert disk == expected + before[512:]
        assert ports.written_sectors[write_count:] == SECTORS
    else:
        assert disk == before and expected == before[offset:offset + 512]
        assert not ports.written_sectors[write_count:]
        reads += sectors
    assert ports.attempts[read_count:] == reads
    return reads


def first_save(env, block):
    banks, basic, dos, sysvars = env
    disk = bytearray(DISK)
    cpu, ports = prepare_slot(banks, sysvars, SAVE, 0xFF, disk, block)
    assert ports.disk is disk
    transfer(cpu, ports, basic, dos, SAVE, 0xFF, 255, (1, 2, 3), 0, block)
    assert disk == block + DISK[512:]
    return cpu, ports


def load(cpu, ports, basic, dos, row, searches, index=255, offset=0):
    expected = bytes(ports.disk[offset:offset + 512])
    next_panel(cpu, LOAD, row, bytes(value ^ 255 for value in expected))
    return transfer(cpu, ports, basic, dos, LOAD, row, index, searches, offset, expected)


def check_repeated(env):
    _, basic, dos, _ = env
    blocks = {'STATIONF': payload(4)[0x383B:0x3A3B]}
    for slot in range(11, 17):
        blocks[ENTRIES[slot]['name']] = payload(slot)
    # прежний различимый блок из check_missing_slot для строки #FF служит отдельным контролем
    blocks['pattern'] = bytes((j * 37 + 255 * 11 + 0x80) & 255 for j in range(512))
    assert len(set(blocks.values())) == 8 and all(len(block) == 512 for block in blocks.values())
    rows = []
    for name, block in blocks.items():
        # остановка поиска по первому нулю сокращает чтения каталога у всех семи исходных блоков
        first_zero = (block + DISK[512:768])[::16].index(0)
        assert first_zero == (44 if name == 'pattern' else 0 if name == 'SAVE5' else 1)
        searches = (1, 2, 3) if name == 'pattern' else (1,)
        other = 'SAVE0' if name == 'STATIONF' else 'STATIONF'
        replacement = blocks[other]
        for row in range(6):
            cpu, ports = first_save(env, block)
            # после первой ошибки обычная загрузка возвращает блок из каталога
            first_reads = load(cpu, ports, basic, dos, row, searches)
            # повторное сохранение обычной строки снова заменяет только каталог
            next_panel(cpu, SAVE, row, replacement)
            save_reads = transfer(cpu, ports, basic, dos, SAVE, row, 255, searches, 0, replacement)
            # запрос другой строки возвращает замену, подлинные SAVE на диске не менялись
            last_reads = load(cpu, ports, basic, dos, (row + 1) % 6, (1,))
            assert ports.disk == replacement + DISK[512:] and ports.written_sectors == SECTORS * 2
        rows.append(dict(source=name, block_sha256=sha256(block).hexdigest(), first_zero=first_zero,
                         replacement=other, first_LOAD_reads=first_reads, second_SAVE_reads=save_reads,
                         last_LOAD_reads=last_reads, chains=6))
    return rows


def check_search_boundary(env):
    _, basic, dos, _ = env
    # искусственный контроль, девять байтов ключа и параметры взяты от SAVE0
    # только координаты двух секторов подставлены из архивной записи, её имя остаётся скрытым
    assert DISK[256:265] == b'SAVE0   s'
    rows = []
    for slot, offset in enumerate((0x87300, 0x87400, 0x8B100, 0x8C200), 44):
        header = DISK[256:270] + DISK[slot * 16 + 14:slot * 16 + 16]
        assert (header[15] * 16 + header[14]) * 256 == offset
        for position in (0, 1, 2):
            block = bytearray(payload(4)[0x383B:0x3A3B])
            block[16 * position:16 * position + 16] = header
            cpu, ports = first_save(env, bytes(block))
            # в позиции 2 ключ закрыт нулём позиции 1, первые две позиции видимы
            index = position if position < 2 else 255
            data_offset = offset if position < 2 else 0
            reads = load(cpu, ports, basic, dos, 0, (1,), index, data_offset)
            assert ports.disk[512:] == DISK[512:]
            rows.append(dict(coordinates_from=slot, position=position, descriptor_index=index,
                             data_offset=data_offset, LOAD_sectors=reads[-2:]))
    return rows


def main():
    if not __debug__:
        raise RuntimeError('Для проверки требуется Python без флага -O')
    env = context()
    repeated = check_repeated(env)
    controls = check_search_boundary(env)
    chains = sum(item['chains'] for item in repeated)
    assert chains == 48 and len(controls) == 12
    report = dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
        basic_rom_sha256=sha256(env[1]).hexdigest(), dos_rom_sha256=sha256(env[2]).hexdigest(),
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        model_sha256={name: sha256((RESEARCH / name).read_bytes()).hexdigest() for name in MODELS},
        first_SAVE_row=255, first_SAVE_reads=[(0, 1), (0, 2), (0, 3), (0, 16)],
        sectors_written_per_SAVE=SECTORS, ordinary_rows=list(range(6)), last_LOAD_row='(row + 1) % 6',
        repeated_chains=chains, repeated_descriptor_index=255, repeated_profiles=repeated,
        synthetic_control_chains=len(controls), synthetic_headers=controls,
        total_transfers=chains * 4 + len(controls) * 2,
        same_CPU_controller_disk_and_sysvars_within_chain=True, panel_frames_and_blocks_prepared=True,
        row_FF_from_mouse_proved=False, synthetic_headers_from_game_proved=False,
        all_possible_saved_states_covered=False, archive_execution_proved=False,
        writes_in_memory_only=True, IRQ_executed=False, native_execution=False, assembly_executed=False)
    (REPORTS / 'RepeatedSaveSlotDosRomVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print({key: report[key] for key in ('passed', 'repeated_chains', 'synthetic_control_chains', 'total_transfers')})


if __name__ == '__main__':
    main()
