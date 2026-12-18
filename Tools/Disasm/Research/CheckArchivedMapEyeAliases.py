"""Границы байтов EYEX, EYEY и KCORD в KARTA и их сохранение в Awakenv02.

Документация: ../../../Docs/MapScene.md#архивные-имена-начала-окна
"""
from hashlib import sha256
import json
import re

from CheckMapAuxiliaryArchiveLayout import compare_entire_map
from CheckStationFlightCycle import DISK, ROOT, payload
from InspectUnresolvedAuthorSymbols import inspect_all
from CheckControlsArchivedHyperEffect import read_entry
from zipfile import ZipFile
from ArchivedSourceInventory import ARCHIVE


def inspect():
    source_search = inspect_all(('EYE_X', 'EYE_Y', 'EYE_Z', 'EYEX', 'EYEY', 'EYEZ', 'AVAR', 'KCORD'))
    text = source_search['text_mentions']
    definitions = {}
    for symbol, operand in dict(AVAR='#6300', EYEX='AVAR', EYEY='EYEX+1', KCORD='EYEY+1').items():
        row, = [row for row in text if row['member'] == 'awk6.trd' and row['source'] == 'EQUS    a'
                and row['identifier'] == symbol and bytes.fromhex(row['raw_line_hex']).startswith(symbol.encode())]
        assert bytes.fromhex(row['raw_line_hex']).endswith(operand.encode())
        definitions[symbol] = row | dict(expression=operand)
    assert not source_search['structured_storm_inspection']['mentions']
    underscored = [row for row in text if row['identifier'] in ('EYE_X', 'EYE_Y', 'EYE_Z')]
    assert len(underscored) == 12 and {row['source'] for row in underscored} == {'3DTABS  a', '3DTABS_ a', 'LABELS  a'}
    assert not any(row['identifier'] == 'EYEZ' for row in text)

    with ZipFile(ARCHIVE) as archive:
        member, = [name for name in archive.namelist() if name.endswith('awk6.trd')]
        origin, historical, _ = read_entry(archive.read(member), b'KARTA   C')
    current = payload(7)
    assert origin == 0xC000
    delta = compare_entire_map(historical, current)
    assert delta['reconstructed_current_map_is_byte_identical']
    flow = json.loads((ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    code, = [region['instructions'] for region in flow if region['name'] == 'Map']
    accesses = []
    for row in code:
        match = re.search(r'\(#(630[0-5])\)', row['operation'])
        if match is None:
            continue
        offset, raw = row['address'] - origin, bytes.fromhex(row['hex'])
        assert historical[offset:offset + len(raw)] == current[offset:offset + len(raw)] == raw
        accesses.append(dict(PC=row['address'], operand_address=int(match[1], 16),
                             operation=row['operation'], bytes=row['hex']))
    assert [row['PC'] for row in accesses if row['operation'].startswith('LD (#')] == [0xC360, 0xC363]
    assert len(accesses) == 26 and {row['operand_address'] for row in accesses} == set(range(0x6300, 0x6306))
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                original_map_sha256=sha256(current).hexdigest(), archive_sha256=source_search['archive_sha256'],
                archived_map_sha256=sha256(historical).hexdigest(), definitions=definitions,
                source_entries=source_search['total_source_entries'], current_and_historical_accesses=accesses,
                distinct_action_eye_definitions=underscored, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    path = ROOT / 'Tools/Disasm/Reports/ArchivedMapEyeAliasesVerification.json'
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(len(result['current_and_historical_accesses']))
