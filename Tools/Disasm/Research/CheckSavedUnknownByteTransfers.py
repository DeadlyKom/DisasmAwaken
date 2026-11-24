"""Четыре неразмеченных байта каждого SAVE в настоящих ROM-передачах блока состояния.

Документация: ../../../Docs/SavedStateLayout.md#неразмеченные-байты-при-rom-передачах-save
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckSaveSlotDosRom import DISK, ENTRIES, MODES, make_context, model_rom_context, payload, transfer


ROOT = Path(__file__).resolve().parents[3]
OFFSETS = (0xC9, 0xCA, 0xCC, 0xCE)


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk_hash = sha256(DISK).hexdigest()
    assert DISK == (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert disk_hash == manifest['sha256']
    source_map_bytes = (reports / 'SourceMap.json').read_bytes()
    source_map = json.loads(source_map_bytes)
    paths = ['Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom',
             'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom']
    basic, dos, sysvars = model_rom_context(ROOT / paths[1])
    assert basic == (ROOT / paths[0]).read_bytes()
    _, _, banks = make_context()
    profiles = []
    for row in range(6):
        entry = next(entry for entry in ENTRIES.values() if entry['name'] == f'SAVE{row}')
        slot, start = entry['slot'], entry['offset']
        original = DISK[start:start + 512]
        assert original == payload(slot) and entry['length'] == entry['allocated_length'] == 512
        # Сверка всех трёх физических неизвестных диапазонов каждого файла.
        ranges = [span for span in source_map if span['slot'] == slot and span['kind'] == 'unclassified']
        assert sorted((span['offset'], span['length']) for span in ranges) == [(0xC9, 2), (0xCC, 1), (0xCE, 1)]
        for span in ranges:
            raw = original[span['offset']:span['offset'] + span['length']]
            assert raw == (ROOT / span['path']).read_bytes()
        disk = bytearray(DISK)
        pattern = bytes((index * 37 + row * 11 + 0x80) & 255 for index in range(512))
        # Чтение исходного файла, прежнее состояние RAM намеренно отличается.
        loaded, reads = transfer(banks, sysvars, basic, dos, MODES[1], row, disk, pattern, slot)
        assert loaded == original and disk == DISK and not reads.written_sectors
        # Запись изменённого состояния затрагивает только выделение выбранного файла в копии диска.
        stored, writes = transfer(banks, sysvars, basic, dos, MODES[0], row, disk, pattern, slot)
        assert stored == pattern
        assert bytes(disk) == DISK[:start] + pattern + DISK[start + 512:]
        # Повторное чтение возвращает записанные значения, без восстановления исходных нулей.
        reloaded, reload = transfer(banks, sysvars, basic, dos, MODES[1], row, disk, bytes(512), slot)
        assert reloaded == pattern and not reload.written_sectors
        for offset in OFFSETS:
            assert loaded[offset] == original[offset]
            assert stored[offset] == reloaded[offset] == pattern[offset]
        profiles.append(dict(row=row, slot=slot, file_disk_offset=start,
            unknown_bytes=[dict(file_offset=offset, station_address=0x983B + offset,
                                original=original[offset], loaded=loaded[offset],
                                stored=stored[offset], reloaded=reloaded[offset]) for offset in OFFSETS],
            read_sectors=reads.attempts[-2:], written_sectors=writes.written_sectors,
            reload_sectors=reload.attempts[-2:], full_512_byte_block_verified=True))
    dependencies = ['CheckSaveSlotDosRom.py', 'CheckSaveSlotProtocol.py', 'CheckAwakenBasicRun.py']
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=disk_hash, source_map_sha256=sha256(source_map_bytes).hexdigest(),
        ROM_sha256={path: sha256((ROOT / path).read_bytes()).hexdigest() for path in paths},
        helper_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest() for name in dependencies},
        profiles=profiles, SAVE_files_checked=6, unknown_ranges_checked=18,
        unknown_physical_bytes_checked=24, ROM_transfers_executed=18,
        real_DOS_entry_and_modelled_FDC=True, writes_only_to_in_memory_disk=True,
        original_disk_file_unchanged=(ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes() == DISK,
        row_5_selected_by_fixture_not_ordinary_UI=True,
        independent_field_purpose_or_global_nonuse_proved=False,
        all_game_paths_or_IRQ_timings_proved=False, assembly_executed=False, native_execution=False)
    (reports / 'SavedUnknownByteTransfersVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('SAVE0..5: 18 ROM-передач, 24 неизвестных байта перенесены без преобразования.')
    return result


if __name__ == '__main__':
    check()
