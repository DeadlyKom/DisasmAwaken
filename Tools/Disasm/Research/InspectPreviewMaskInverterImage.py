"""Проверка принадлежности текущих пар области значений авторского INVTAB3D.

Документация: ../../../Docs/PreviewEdgeMaskPages.md#возможность-получить-текущие-пары-преобразователем
Краевые формулы: ../../../Docs/PreviewEdgeMaskPages.md#проверка-каждого-дополнительного-поля-and
"""
from hashlib import sha256
import json
from zipfile import ZipFile

from ArchivedSourceInventory import ARCHIVE, load_sources
from ArchivedStormSources import load_storm_sources
from CheckControlsArchivedHyperEffect import read_entry
from InspectUnresolvedAuthorSymbols import inspect as inspect_storm
from ProbePreviewPolygon import ROOT
from PolygonFillPhysicalData import PATTERNS
from PreviewEdgeMaskPages import TABLES, parse


def archive_inverter_copies(sources):
    # Сохраняем исходные записи двух токенизированных копий в их физических форматах.
    storm = next(row for row in load_storm_sources() if row['member'] == 'awk2.trd' and row['slot'] == 32)
    assert storm['name'] == 'INVTAB3DC'
    storm_rows = [row['data'].hex() for row in storm['records']]
    assert storm_rows == [
        '098d0080', '3e8d0090', '308980', 'ccc1', '37362a112a31372a4b35',
        '37362a112a59312a3637', '4c352a4b34', '37362a112a31372a4b35',
        '37362a112a59312a3637', '4b352a4c34', '4fcc81', '52', '098d0090',
        '4901dc44393030302b00',
    ]
    zasm = next(row for row in sources if row['member'] == 'awk4.trd' and row['slot'] == 48)
    assert zasm['name'] == 'INVTAB3Da'
    zasm_rows = zasm['content'].split(b'\r')[1:-1]
    assert zasm_rows == [
        b'\x06\x88\x05e#8000', b'\x06\x88\x05 \x03\x8c,#9000',
        b'\x06\x88\x05 \x03w,#80', b'M1',
        b'\x06\x88\x05 \x03~,\x03}:\x03L:\x05 \x03x,\x03~:\x05/\x05|',
        b'\x06\x88\x05 \x03~,\x03}:\x03L:\x05)\x03x:\x05 \x03},\x05~',
        b'\x06\x88\x050\x03|:\x05/\x05{',
        b'\x06\x88\x05 \x03~,\x03}:\x03L:\x05 \x03x,\x03~:\x05/\x05|',
        b'\x06\x88\x05 \x03~,\x03}:\x03L:\x05)\x03x:\x05 \x03},\x05~',
        b'\x06\x88\x05/\x03|:\x050\x05{', b'\x06\x88\x056M1',
        b'\x06\x88\x05$', b'\x06\x88\x05e#9000', b'\x06\x88\x05m"D9000+.C"',
    ]
    includes = inspect_storm({'D9000', 'INVTAB3D'})['mentions']
    assert [(item['member'], item['slot'], item['line'], item['kind'], item['text']) for item in includes] == [
        ('awk2.trd', 32, 14, 'string_literal', 'D9000+'),
        ('awk2.trd', 67, 18, 'string_literal', 'D9000'),
    ]
    with ZipFile(ARCHIVE) as archive:
        disk2, disk4 = archive.read('awk2.trd'), archive.read('awk4.trd')
    _, input_data, _ = read_entry(disk2, b'D9000+  C')
    _, output_data, _ = read_entry(disk2, b'D9000   C')
    _, output_copy, _ = read_entry(disk4, b'D9000   C')
    assert len(input_data) == len(output_data) == 512 and output_data == output_copy
    assert not any(disk4[i:i + 9] == b'D9000+  C' for i in range(0, 0x800, 16))
    converted = bytearray(input_data)
    for offset in range(1, len(converted), 2):
        converted[offset] = (converted[offset] ^ 255) & (converted[offset - 1] ^ 255)
    assert converted == output_data
    return dict(storm_member=storm['member'], storm_slot=storm['slot'], storm_sha256=storm['sha256'],
                storm_record_bodies=storm_rows, storm_literal_references=includes,
                zasm_member=zasm['member'], zasm_slot=zasm['slot'],
                zasm_sha256=sha256(zasm['content']).hexdigest(),
                zasm_record_bodies=[line.hex() for line in zasm_rows],
                input_with_storm_copy_sha256=sha256(input_data).hexdigest(),
                output_on_both_disks_sha256=sha256(output_data).hexdigest(),
                input_catalogue_entry_present_on_awk4=False,
                complete_transform_matches_both_archived_outputs=True)


def common_phase_patterns(data):
    """Проверяет один цветовой шаблон на восемь фаз, с учётом эффективной маски."""
    groups = []
    for page in range(2):
        for mode in range(8):
            sides = {}
            for side, side_offset in (('Left', 0), ('Right', 16)):
                constraints = []
                for phase in range(8):
                    offset = page * 256 + phase * 32 + side_offset + 2 * mode
                    keep, set_bits = data[offset:offset + 2]
                    effective_keep = keep & (set_bits ^ 255)
                    clear_bits = (effective_keep | set_bits) ^ 255
                    constraints.append(dict(phase=phase, address=0xC000 + offset,
                        effective_keep=effective_keep, required_one=set_bits, required_zero=clear_bits))
                possible = [pattern for pattern in range(256) if all(
                    pattern & (row['effective_keep'] ^ 255) == row['required_one'] for row in constraints)]
                witness = None
                if not possible:
                    set_row, clear_row = next((left, right) for left in constraints for right in constraints
                                              if left['required_one'] & right['required_zero'])
                    witness = dict(set_phase=set_row['phase'], clear_phase=clear_row['phase'],
                                   bits=set_row['required_one'] & clear_row['required_zero'])
                sides[side] = dict(patterns=possible, conflict=witness, phase_constraints=constraints)
            common = sorted(set(sides['Left']['patterns']) & set(sides['Right']['patterns']))
            if mode < 5:
                first, delta = PATTERNS[mode]
                assert common == [first ^ (delta if page else 0)]
            else:
                assert not common
            groups.append(dict(page=page, fill_mode=mode, sides=sides, shared_patterns=common))
    alternatives = [(row['page'], row['fill_mode'], side, values['patterns'])
                    for row in groups if row['fill_mode'] >= 5
                    for side, values in row['sides'].items() if values['patterns']]
    assert alternatives == [(1, 5, 'Right', [0]), (1, 6, 'Right', [0])]
    return groups


def inspect():
    archive_hash = sha256(ARCHIVE.read_bytes()).hexdigest()
    assert archive_hash == 'd3a9efb3b7d4dbd9a2c44f5ed4d43801723a2a9f6393e7266c7ebb57c6c3647b'
    sources, _, _ = load_sources(ARCHIVE)
    source = next(row for row in sources if row['member'] == 'awk4.trd' and row['slot'] == 45)
    lines = [line.strip().decode('ascii') for line in source['content'].split(b'\r')[1:] if line.strip()]
    # Проверка исходных команд, первая компонента пары сохраняется при преобразовании.
    assert lines == ['ORG #8000', 'LD HL,#9000', 'LD B,#80', 'M1',
        'LD A,(HL):CPL:LD C,A:INC L', 'LD A,(HL):CPL:AND C:LD (HL),A',
        'DEC L:INC H', 'LD A,(HL):CPL:LD C,A:INC L',
        'LD A,(HL):CPL:AND C:LD (HL),A', 'INC L:DEC H', 'DJNZ M1', 'RET',
        'ORG #9000', 'INCB "D9000+"']
    copies = archive_inverter_copies(sources)

    # Перебор всей области входов одной пары и подсчёт прообразов каждого результата.
    preimages = [[0] * 256 for _ in range(256)]
    for keep in range(256):
        for old_or in range(256):
            result = (old_or ^ 255) & (keep ^ 255)
            assert not result & keep
            preimages[keep][result] += 1
    for keep in range(256):
        for result in range(256):
            assert preimages[keep][result] == (0 if keep & result else 1 << keep.bit_count())

    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 6)
    current = disk[entry['offset']:entry['offset'] + 512]
    definition = TABLES[0][2]
    source_path = ROOT / definition[1]
    active, labels = parse(source_path.read_text('utf-8'), 0xC000, definition)
    assert active == current
    names = {address: name for name, address in labels.items() if '.Left' in name or '.Right' in name}

    # Поиск пар, несовместимых с результатом утилиты при любом исходном образе.
    incompatible = []
    for offset in range(0, 512, 2):
        keep, pattern = current[offset:offset + 2]
        effective_keep = keep & (pattern ^ 255)
        assert all((old & keep) | pattern == (old & effective_keep) | pattern for old in range(256))
        count = preimages[keep][pattern]
        if count == 0:
            incompatible.append(dict(offset=offset, address=0xC000 + offset,
                and_field=names[0xC000 + offset], or_field=names[0xC001 + offset],
                And=keep, Or=pattern, overlap_mask=keep & pattern,
                fill_mode=(offset % 16) // 2))
    assert len(incompatible) == 31
    assert all(row['fill_mode'] in (5, 6, 7) for row in incompatible)
    assert not any(current[o] & current[o + 1] for o in range(0, 512, 2) if o % 16 < 10)
    # Проверка обычной геометрической формулы и отдельный контрпример для каждого дополнительного поля AND.
    edge_fields = []
    regular_checked = 0
    for side, side_offset in (('Left', 0), ('Right', 16)):
        for mode in range(8):
            mismatches = []
            outside_witness = None
            for parity in range(2):
                for phase in range(8):
                    offset = parity * 256 + phase * 32 + side_offset + mode * 2
                    keep, pattern = current[offset:offset + 2]
                    geometric = ((255 << (8 - phase)) & 255) if side == 'Left' else 255 >> phase
                    if mode < 5:
                        assert keep == geometric
                        regular_checked += 1
                        continue
                    if keep != geometric:
                        mismatches.append(dict(address=0xC000+offset,field=names[0xC000+offset],
                            parity=parity,phase=phase,actual_AND=keep,regular_AND=geometric))
                    # Расчёт изменения вне полуинтервала, два крайних старых байта дают полный критерий сохранения каждого бита.
                    for old in (0, 255):
                        value = (old & keep) | pattern
                        changed = (old ^ value) & geometric
                        if changed and outside_witness is None:
                            outside_witness = dict(address=0xC000+offset,field=names[0xC000+offset],
                                parity=parity,phase=phase,AND=keep,OR=pattern,regular_AND=geometric,
                                old=old,result=value,changed_outside_mask=changed)
            if mode >= 5:
                assert mismatches and outside_witness is not None
                edge_fields.append(dict(field=side+'And'+str(mode),physical_values_checked=16,
                    mismatches=len(mismatches),coincident_values=16-len(mismatches),
                    first_mismatch=mismatches[0],pair_outside_change_witness=outside_witness))
    assert regular_checked == 160 and sum(row['mismatches'] for row in edge_fields) == 91
    report = dict(passed=True, method='complete_byte_pair_transform_image_enumeration',
        archive_sha256=archive_hash, inverter_source_sha256=sha256(source['content']).hexdigest(),
        inverter_source=dict(member=source['member'], slot=source['slot'], lines=lines),
        tokenized_inverter_copies=copies,
        original_disk_sha256=manifest['sha256'], current_masks_sha256=sha256(current).hexdigest(),
        source_path=definition[1], source_sha256=sha256(source_path.read_bytes()).hexdigest(),
        input_pairs_enumerated=65536, output_pairs_classified=65536,
        transform='(K, O) -> (K, (O XOR FF) AND (K XOR FF))',
        output_criterion='K AND OrNew == 0',
        preimage_count='0 if K AND OrNew != 0 else 2**popcount(K)',
        physical_current_pairs_checked=256, regular_pairs_compatible=160,
        regular_AND_values_checked=regular_checked, additional_AND_field_families=edge_fields,
        additional_AND_values_checked=96,additional_AND_regular_formula_mismatches=91,
        additional_AND_regular_formula_coincidences=5,
        outside_change_scope='literal single-byte AND/OR operation, not a complete polygon CPU execution',
        additional_pairs_compatible=65, additional_pairs_incompatible=31,
        single_pattern_phase_groups=common_phase_patterns(current),
        incompatible_pairs=incompatible,
        current_full_block_cannot_be_unmodified_complete_utility_output=True,
        arbitrary_later_writes_excluded=False, true_original_generator_identified=False,
        intended_game_use_of_additional_fields_proved=False,
        compiled_utility_executed=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/PreviewMaskInverterImageInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: report[key] for key in ('passed', 'input_pairs_enumerated',
        'physical_current_pairs_checked', 'additional_pairs_incompatible')}, ensure_ascii=False))


if __name__ == '__main__':
    inspect()
