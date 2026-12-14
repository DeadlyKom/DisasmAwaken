"""Сопоставляет поле высоты файла и предел окна после архивной ROM-загрузки.

Документация: ../../../Docs/Scene1PixelPairs.md#сравнение-sourcerows-и-maxvertical-при-прыжках
"""
from hashlib import sha256
import json

from CheckArchiveEngineSource import ROOT
from CheckArchiveResidualSpriteCode import check as boot_check
from CheckReachedArchiveSceneVertical import observe


SOURCE_ROWS = (0x4A51, 0x4A52)
MAX_VERTICAL = 0x4A53


def inspect():
    snapshots = []
    boot = boot_check(engine_snapshot_observer=snapshots.append)
    assert boot['passed'] and len(snapshots) == 1
    snapshot = snapshots[0]
    assert snapshot['banks'][5][0xA51:0xA54] == bytes.fromhex('CB000B')

    def profile(overrides):
        frames = []

        def watch(cpu, offset):
            memory = cpu.memory
            banks = [bytearray(bank) for bank in memory.banks]
            for address in SOURCE_ROWS:
                assert banks[5][address - 0x4000] == overrides.get(address, snapshot['banks'][5][address - 0x4000])
                banks[5][address - 0x4000] = 0
            frames.append(dict(vertical_offset=offset, registers=list(cpu.registers), page=memory.o7ffd,
                               banks_sha256=[sha256(bank).hexdigest() for bank in banks]))

        result = observe(snapshot, field_overrides=overrides, frame_observer=watch)
        assert len(frames) == result['frame_count'] == 112
        return result, frames

    original, frames = profile({})
    modified_rows, changed_rows_frames = profile(dict(zip(SOURCE_ROWS, (1, 0))))
    smaller_limit, changed_limit_frames = profile({MAX_VERTICAL: 6})
    assert modified_rows == original and changed_rows_frames == frames
    assert original['highest_logical_row'] == 202 and smaller_limit['highest_logical_row'] == 197
    assert all(phase['offsets'] == ({0: phase['frames']} if phase['key'] is None else {0: 22, 5: 4, 6: 6})
               for phase in smaller_limit['phases'])
    affected = [index for index, (base, limit) in enumerate(zip(frames, changed_limit_frames), 1)
                if base['vertical_offset'] != limit['vertical_offset']]
    assert len(affected) == 12
    return dict(passed=True, original_disk_sha256=boot['original_disk_sha256'],
                restored_catalogue_fixture_sha256=boot['restored_catalogue_fixture_sha256'],
                initial_engine_checkpoint=boot['initial_engine_checkpoint'],
                frames_per_profile=len(frames), source_rows_original=203, source_rows_test_value=1,
                original_vertical_limit=11, positive_control_vertical_limit=6,
                outside_two_modified_SourceRows_bytes_all_RAM_and_registers_matched=True,
                original=original, reduced_vertical_limit=smaller_limit, affected_frame_ordinals=affected,
                original_frame_state_sha256=sha256(json.dumps(frames, sort_keys=True).encode()).hexdigest(),
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/SceneSourceRowsAndVerticalLimitVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Три серии по 112 кадров, предел изменился только после замены MaxVertical')
