"""Расположение архивного кода на месте нулевых байтов ACTION.

Документация: ../../../Docs/ActionArchivedFileEnd.md#три-варианта-байта-fe64
Документация: ../../../Docs/ActionSpawnWindow.md#архивный-вход-по-fa4a
"""

from hashlib import sha256
import json
from zipfile import ZipFile

from CheckActionArchivedFileEnd import read_space_file
from CheckControlsAuthorDemoHyperJump import MAIN, unpack
from CheckStationFlightCycle import DISK, ROOT, payload
from skoolkit.traceutils import disassemble


ORIGIN, ADDRESS = 0x6000, 0xFE64


def instruction(data, pc):
    operation, size = disassemble(bytes(ORIGIN) + data, pc, prefix='#')
    return dict(PC=pc, operation=operation, bytes=data[pc - ORIGIN:pc - ORIGIN + size].hex())


def compare_children(demo, action):
    old, new = demo[0x9E60:0x9ECC], action[0x8A6F:0x8AE0]
    normalized = bytearray(old)
    # Сравнение границ поиска, расположения списка и двух ветвей освобождения.
    patches = [
        (0x06, 'ccfe', 'e0ea'),
        (0x09, 'c1a7', 'c1a0'),
        (0x0B, '3e03', 'ed5fe603c602'),
        (0x16, '71fe', '84ea'),
        (0x1D, 'ccfe', 'e0ea'),
        (0x31, '44', 'b8'),
        (0x4E, '07f6e0', 'e61ff6a0'),
        (0x6A, '6dfe', '80ea'),
    ]
    for offset, old_hex, new_hex in reversed(patches):
        source, target = bytes.fromhex(old_hex), bytes.fromhex(new_hex)
        assert normalized[offset:offset + len(source)] == source
        normalized[offset:offset + len(source)] = target
    assert normalized == new
    assert demo[0x9ECC:0x9EDF] == bytes.fromhex('DD360000 DD360180 DD3618FF 214DF2 22F6F0 C9')
    assert action[0x8AE0:0x8AE9] == bytes.fromhex('214DEE 22F6EC C394F3')
    assert action[0x9394:0x93A1] == bytes.fromhex('DD360180 DD360000 DD3618FF C9')
    return dict(previous_start=0xFE60, current_start=0xEA6F,
                previous_shared_child_body_bytes=len(old), current_shared_child_body_bytes=len(new),
                modifications=[dict(previous_address=0xFE60 + offset, before=old_hex, after=new_hex)
                               for offset, old_hex, new_hex in patches],
                old_children_requested=3, current_children_requested=[2, 5],
                stride=0x40, previous_list_scan_baseline=0xA7C1, current_list_scan_baseline=0xA0C1,
                previous_release=0xFECC, current_release_tail=0xEAE0, current_release_helper=0xF394)


def compare_spawn_window(demo, action):
    start, end = 0xFA36, 0xFA6F
    old = bytearray(demo[start - ORIGIN:end - ORIGIN])
    relocations = {
        0xFA36: (0xFBAA, 0xEB72), 0xFA3F: (0xF869, 0xE804),
        0xFA44: (0x66FB, 0x64DF), 0xFA47: (0xF705, 0xF0F8),
        0xFA4C: (0xF705, 0xF0F8), 0xFA52: (0xF705, 0xF0F8),
        0xFA59: (0xF705, 0xF0F8), 0xFA5C: (0xFA75, 0xF255),
        0xFA64: (0xFAA6, 0xF280), 0xFA6C: (0xF705, 0xF0F8),
    }
    for pc, (previous, current) in relocations.items():
        operand = pc - start + 1
        assert old[operand:operand + 2] == previous.to_bytes(2, 'little')
        old[operand:operand + 2] = current.to_bytes(2, 'little')
    current = action[0x920E:0x924F]
    new_gate = bytes.fromhex('DD7E12 FE09 CAF8F0')
    gate = 0xF22D - 0xF20E
    assert current[gate:gate + len(new_gate)] == new_gate
    assert old == current[:gate] + current[gate + len(new_gate):]
    delay_bytes = bytes.fromhex('14 00 12 1E 00 1E 23 0A 28')
    assert demo[0x9AA6:0x9AAF] == action[0x9280:0x9289] == delay_bytes

    range_start, range_end = 0x9A28, 0x9A60
    resource = ROOT / 'Source/Resources/17_ACTION/Unclassified9A28_9A60.bin'
    assert resource.read_bytes() == action[range_start:range_end] == bytes(range_end - range_start)
    return dict(archived_span=[start, end], current_span=[0xF20E, 0xF24F],
                matched_bytes=len(old), relocated_operands=relocations,
                inserted_class_gate_PC=0xF22D, inserted_class_gate_hex=new_gate.hex(),
                archived_delay_table=0xFAA6, current_delay_table=0xF280, delay_bytes_hex=delay_bytes.hex(),
                archived_overlap_with_current_zero_range=[start, range_end + ORIGIN],
                current_original_zero_purpose_established=False)


def compare_unknown_ranges(action, space, demo, space_length, demo_length, known_spans):
    """Сравнение одинаковых файловых смещений только в пределах логических файлов."""
    source_map = (ROOT / 'Tools/Disasm/Reports/SourceMap.json').read_bytes()
    rows = []
    for item in json.loads(source_map):
        if item['slot'] != 17 or item['kind'] != 'unclassified':
            continue
        start, length = item['offset'], item['length']
        end = start + length
        assert action[start:end] == (ROOT / item['path']).read_bytes() == bytes(length)
        versions = {}
        for name, old, size in (('space', space, space_length), ('awaken_d', demo, demo_length)):
            previous = old[start:min(end, size)] if start < size else b''
            versions[name] = dict(logical_bytes=len(previous), nonzero_bytes=sum(bool(byte) for byte in previous))
        old_space = space[start:min(end, space_length, demo_length)]
        old_demo = demo[start:min(end, space_length, demo_length)]
        assert len(old_space) == len(old_demo)
        rows.append(dict(path=item['path'], file_offset=start, length=length, **versions,
                         both_old_logical_bytes=len(old_space), old_bytes_equal=sum(a == b for a, b in zip(old_space, old_demo)),
                         matched_old_code_spans={name: max(0, min(end, upper - ORIGIN) - max(start, lower - ORIGIN))
                                                 for name, (lower, upper) in known_spans.items()}))
    assert len(rows) == 41 and sum(row['length'] for row in rows) == 1777
    # #FF7F завершает открытые диапазоны. От #FF80 отдельные ресурсы и рабочее слово.
    assert max(row['file_offset'] + row['length'] for row in rows) == 0x9F80
    assert any(row['file_offset'] == 0x9F7F and row['length'] == 1 for row in rows)
    totals = {name: {key: sum(row[name][key] for row in rows) for key in ('logical_bytes', 'nonzero_bytes')}
              for name in ('space', 'awaken_d')}
    assert totals['space'] == dict(logical_bytes=1662, nonzero_bytes=1578)
    assert totals['awaken_d'] == dict(logical_bytes=1777, nonzero_bytes=1704)
    return dict(source_map_sha256=sha256(source_map).hexdigest(), ranges=rows, old_file_totals=totals,
                both_old_logical_bytes=sum(row['both_old_logical_bytes'] for row in rows),
                old_bytes_equal=sum(row['old_bytes_equal'] for row in rows),
                matched_old_code_span_bytes={name: sum(row['matched_old_code_spans'][name] for row in rows)
                                             for name in known_spans},
                current_original_zero_purpose_established=False)


def inspect():
    archives = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    space, metadata = read_space_file(archives / 'ArchiveAwakenSpace.zip')
    with ZipFile(archives / 'ArchiveAwakenAuthor.zip') as archive:
        scl = archive.read('AWAKEN_D.SCL')
    demo = unpack(scl, MAIN)
    footer = MAIN + int.from_bytes(scl[MAIN + 4:MAIN + 6], 'little')
    assert scl[footer:footer + 13] == b'SPACE   C\x00\x60\x88\x9F'

    action = payload(17)
    space_owner = instruction(space, 0xFE63)
    demo_owner = instruction(demo, 0xFE63)
    moved_space = instruction(action, 0xB044)
    moved_demo = instruction(action, 0xEA72)
    assert space_owner['operation'] == moved_space['operation'] == 'LD A,#00'
    assert demo_owner['operation'] == moved_demo['operation'] == 'CP #10'
    assert action[ADDRESS - ORIGIN] == 0
    resource = ROOT / 'Source/Resources/17_ACTION/Unclassified9E64_9E65.bin'
    assert resource.read_bytes() == action[ADDRESS - ORIGIN:ADDRESS - ORIGIN + 1]
    children = compare_children(demo, action)
    spawn_window = compare_spawn_window(demo, action)
    demo_length = int.from_bytes(scl[footer + 11:footer + 13], 'little')
    assert len(demo) == demo_length
    known_spans = {'awaken_d_children': (children['previous_start'], children['previous_release']),
                   'awaken_d_spawn_window': spawn_window['archived_span']}
    return dict(passed=True, current_disk_sha256=sha256(DISK).hexdigest(),
                historical_address=ADDRESS, operand_index=1, current_byte=0,
                space=dict(scl_sha256=metadata['scl_sha256'], at_historical_address=space_owner,
                           relocated_current=moved_space),
                awaken_d=dict(scl_sha256=sha256(scl).hexdigest(), main_sha256=sha256(demo).hexdigest(),
                              at_historical_address=demo_owner, relocated_current=moved_demo,
                              children=children, spawn_window=spawn_window),
                unknown_range_history=compare_unknown_ranges(action, space, demo, metadata['logical_length'],
                                                              demo_length, known_spans),
                current_original_zero_purpose_established=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ActionTailFE64HistoryInspection.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Сверены два прежних операнда по #FE64 и их текущие места')
