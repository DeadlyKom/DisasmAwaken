"""Историческая связь индекса ABONS, строки NABONS и ключа PSTARS.

Документация: ../../../Docs/AuxiliaryMapPoints.md#историческая-связь-индекса-и-имени
"""
from hashlib import sha256
import json
from pathlib import Path

from ArchivedSourceInventory import ARCHIVE_SHA256, load_sources

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'


def current_selector(disk):
    """Физический селектор текущей версии, без переноса архивных имён."""
    manifest_bytes = (ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes()
    manifest = json.loads(manifest_bytes)
    assert sha256(disk).hexdigest() == manifest['sha256']
    station = next(row for row in manifest['entries'] if row['slot'] == 4)
    flow_bytes = (REPORTS / 'ControlFlow.json').read_bytes()
    flow = next(row for row in json.loads(flow_bytes) if row['name'] == 'Station')
    rows = [row for row in flow['instructions'] if 0x7CC6 <= row['address'] < 0x7CF8]
    expected = bytes.fromhex(
        '3e0132bf9821a399233a0100a7f2d97c21a39928f322cc7c3a0100a7c8'
        '11a399ed52292911b098195e2356237e23666f181c')
    # Проверка непрерывного тела исключает выбор только удобных отдельных операндов.
    assert len(rows) == 28
    address = 0x7CC6
    for row in rows:
        raw = bytes.fromhex(row['hex'])
        assert row['address'] == address and row['slot'] == 4
        offset = station['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        address += len(raw)
    assert address == 0x7CF8 and b''.join(bytes.fromhex(row['hex']) for row in rows) == expected
    # Проверка фактических баз, двух абсолютных чтений и последовательного извлечения ключа.
    by_address = {row['address']: row for row in rows}
    assert by_address[0x7CCF]['operation'] == by_address[0x7CDE]['operation'] == 'LD A,(#0001)'
    assert by_address[0x7CE3]['operation'] == 'LD DE,#99A3'
    assert by_address[0x7CEA]['operation'] == 'LD DE,#98B0'
    assert 0x98B0 != 0x997B
    # Расчёт выбранного диапазона при стабильном отрицательном ROM, без моделирования CPU.
    # Ненулевое отрицательное первое чтение заменяет любой входной курсор базой 99A3.
    selected_offset = (0x99A3 - 0x99A3) & 0xFFFF
    selected_key = (0x98B0 + 4 * selected_offset) & 0xFFFF
    assert selected_key == 0x98B0
    return dict(control_flow_sha256=sha256(flow_bytes).hexdigest(),
        manifest_sha256=sha256(manifest_bytes).hexdigest(),
        instructions_checked=28, original_body_hex=expected.hex(),
        original_ROM_read_addresses=[0x7CCF, 0x7CDE], original_ROM_data_address=1,
        current_code_base=0x99A3, current_selected_key_base=0x98B0,
        current_marker_key_base=0x997B,
        current_selected_key_base_is_marker_key_base=False,
        stable_negative_ROM_case=dict(domain='128..255, unchanged between both reads',
            input_cursor_domain='all 65536 words', selected_cursor=0x99A3,
            selected_key_byte_addresses=list(range(selected_key, selected_key + 4))),
        archived_ABONS_PSTARS_link_not_preserved_by_this_handler=True,
        other_handlers_or_indirect_links_excluded=False,
        current_entities_established=False, CPU_execution=False)


def inspect():
    sources, _, _ = load_sources()
    evidence = []
    # Проверка точных архивных строк, а не перенос смысла по одному совпавшему имени процедуры.
    specifications = (
        ('OBR     a', 52, 983, (
            '068c05200683038b2c41424f4e53', '068c0520068303772c234646',
            '575f4e31', '068c052f068203773a0520037e2c03863a052f058b',
            '068c05300682037e3a05c2242d34', '068c05b60682575f4e32',
            '068c05200683037e2c0377', '068c05200683038c2c4e41424f4e533a05344c495354')),
        ('OBR2    a', 45, 565, (
            '068c05200683038b2c41424f4e533a0528038c2c058b',
            '068c414444484c484c2032', '068c05200683038b2c505354415253',
            '068c05250682038c2c058b')),
        ('DOPPROC a', 47, 575, (
            '4c495354', '20829b828e842092858a919280208f8e20888d84858a9193208220057e912030',
            'fe038c2d8285919c2092858a91922c20908087842e2030',
            '068c053420464c4953543a05334f7574747874')),
    )
    for name, slot, first_line, expected in specifications:
        source = next(row for row in sources if row['member'] == 'awk6.trd' and row['slot'] == slot)
        assert source['name'] == name
        lines = source['content'].split(b'\r')
        actual = lines[first_line - 1:first_line - 1 + len(expected)]
        assert [row.hex() for row in actual] == list(expected)
        evidence.append(dict(member=source['member'], slot=slot, name=name,
            source_sha256=sha256(source['content']).hexdigest(),
            lines=[dict(number=first_line + index, original_hex=row.hex())
                   for index, row in enumerate(actual)]))
    # Сверка исходных имён с архивом и дисковыми байтами нынешнего ресурса.
    identity_bytes = (REPORTS / 'MapCharacterTextIdentityVerification.json').read_bytes()
    identity = json.loads(identity_bytes)
    assert identity['passed'] and identity['author_archive_sha256'] == ARCHIVE_SHA256
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == identity['original_disk_sha256']
    datat = next(row for row in sources if row['member'] == 'awk6.trd' and row['slot'] == 57)
    # Проверка владельца по имени исключает случайную замену номера архивного слота.
    assert datat['name'] == 'DATAT   a'
    lines = datat['content'].split(b'\r')
    associations = []
    for index, row in enumerate(identity['rows']):
        assert row['text_row'] == index
        assert lines[row['archived_line'] - 1].hex() == row['archived_original_line_hex']
        raw = bytes.fromhex(row['bytes_hex'])
        start = row['original_disk_offset']
        assert disk[start:start + len(raw)] == raw
        associations.append(dict(archived_ABONS_index=index, archived_PSTARS_key_offset=4 * index,
            archived_NABONS_text_row=index, archived_name=row['name'], archived_system=row['system'],
            current_map_code_index_assigned=False))
    assert len(associations) == 16
    selector = current_selector(disk)
    result = dict(passed=True, author_archive_sha256=ARCHIVE_SHA256,
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        identity_report_sha256=sha256(identity_bytes).hexdigest(),
        original_disk_sha256=identity['original_disk_sha256'], source_evidence=evidence,
        historical_index_formula='NABONS row = ABONS offset = (PSTARS key address - PSTARS) / 4',
        historical_index_role='raw ABONS position, not ordinal among visible rows',
        historical_defined_text_rows=associations,
        current_selector_comparison=selector,
        historical_selected_pointer_within_ABONS_and_defined_NABONS_rows_required=True,
        current_ABONS_index_to_name_link_proved=False,
        current_eight_marker_entities_established=False,
        archived_source_not_assembled=True, CPU_execution=False,
        assembly_executed=False, native_execution=False)
    (REPORTS / 'CharacterArchivedIndexLinkInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Архивные ABONS/PSTARS/NABONS: индекс связан с 16 строками, связь текущих восьми слотов не доказана.')
    return result


if __name__ == '__main__':
    inspect()
