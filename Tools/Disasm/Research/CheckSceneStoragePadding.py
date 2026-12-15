"""Отличимые поля сцены, межстрочные байты и дополнительная строка ENGINE.

Документация: ../../../Docs/Scene1PixelPairs.md#подмена-границ-хранения-при-крайних-прыжках
"""
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

from CheckArchiveEngineSource import ROOT
from CheckArchiveResidualSpriteCode import check as boot_check
from CheckReachedArchiveSceneHorizontal import EDGE_JUMPS, FIELDS, ROWS, STRIDE, observe
from CheckStationFlightCycle import payload


def inspect():
    snapshots = []
    parent_report = ROOT / 'Tools/Disasm/Reports/ArchiveResidualSpriteCodeVerification.json'
    previous = parent_report.read_bytes()
    write_text = Path.write_text

    def preserve_report(path, data, *args, **kwargs):
        return len(data) if path == parent_report else write_text(path, data, *args, **kwargs)

    with patch.object(Path, 'write_text', preserve_report):
        boot = boot_check(engine_snapshot_observer=snapshots.append)
    assert parent_report.read_bytes() == previous and boot['passed'] and len(snapshots) == 1
    snapshot = snapshots[0]
    original = payload(30)
    assert len(original) == STRIDE * ROWS

    logical_padding = [row * STRIDE + column for row in range(ROWS) for column in (90, 91)]
    linear_padding = {(5 if address < 0x8000 else 2, address & 0x3FFF)
                      for address in (0x7700 + offset for offset in logical_padding)}
    banked_padding = {(13, offset) if offset < 0x3FF8 else (14, offset - 0x3FF8 + 0x54)
                      for offset in logical_padding}
    assert len(linear_padding) == len(banked_padding) == 406
    extra_row = {(14, offset) for offset in range(0x950, 0x9AC)}
    source_guards = linear_padding | banked_padding | extra_row
    assert len(source_guards) == 904
    assert all(snapshot['banks'][bank][offset] == 0 for bank, offset in linear_padding | banked_padding)
    metadata = {(5, address - 0x4000): value for address, value in zip(FIELDS, (0xE2, 0xC7, 0x5D), strict=True)}
    values = {place: ((index * 17) % 255) + 1 for index, place in enumerate(sorted(source_guards))} | metadata
    fighter_fields = (0x484A, 0x484C, 0x489D, 0x489F)
    fighter_values = {(5, address - 0x4000): value
                      for address, value in zip(fighter_fields, (0x41, 0x82, 0xC3, 0xFF), strict=True)}
    before = {place: snapshot['banks'][place[0]][place[1]] for place in values.keys() | fighter_values.keys()}
    assert all(before[place] == 0 for place in fighter_values)

    def profile(replacements):
        banks = [bytearray(bank) for bank in snapshot['banks']]
        for (bank, offset), value in replacements.items():
            banks[bank][offset] = value
        initial = before | replacements
        frames = []
        dimension_pairs = set()

        def watch(cpu):
            normalized = [bytearray(bank) for bank in cpu.memory.banks]
            for (bank, offset), expected in initial.items():
                assert normalized[bank][offset] == expected
                normalized[bank][offset] = before[bank, offset]
            frames.append((list(cpu.registers), cpu.memory.o7ffd, sha256(b''.join(normalized)).hexdigest()))
            dimension_pairs.add(tuple(normalized[5][address - 0x4000]
                                      for address in (0x4849, 0x484B, 0x489C, 0x489E)))

        result = observe(snapshot | {'banks': banks}, EDGE_JUMPS,
                         watched_storage=source_guards | fighter_values.keys(), frame_observer=watch)
        assert len(frames) == result['frame_count'] == 288
        return result, frames, dimension_pairs

    baseline, frames, dimensions = profile({})
    assert profile(values) == (baseline, frames, dimensions)
    assert profile(fighter_values) == (baseline, frames, dimensions)
    assert len(dimensions) > 1
    return dict(passed=True, original_disk_sha256=boot['original_disk_sha256'], frames_per_profile=len(frames),
                linear_padding_bytes=len(linear_padding), banked_padding_bytes=len(banked_padding),
                extra_row_bytes=len(extra_row), modified_metadata_value=list(metadata.values()),
                all_addresses_unchanged_in_both_profiles=True, storage_reads=0, storage_writes=0,
                equal_registers_and_normalized_RAM_per_frame=True,
                previous_dimension_neighbour_comparison=dict(addresses=list(fighter_fields),
                    modified_values=list(fighter_values.values()), frames=len(frames), accesses=0,
                    observed_width_height_pairs_for_both_fighters=sorted(dimensions)),
                frame_state_sha256=sha256(json.dumps(frames).encode()).hexdigest(),
                positions=baseline['phases'], assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/SceneStoragePaddingVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверены 904 фоновых байта и три байта записи сцены на крайних прыжках')
