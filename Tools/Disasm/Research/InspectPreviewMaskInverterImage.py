"""Проверка принадлежности текущих пар области значений авторского INVTAB3D.

Документация: ../../../Docs/PreviewEdgeMaskPages.md#возможность-получить-текущие-пары-преобразователем
Краевые формулы: ../../../Docs/PreviewEdgeMaskPages.md#проверка-каждого-дополнительного-поля-and
"""
from hashlib import sha256
import json

from ArchivedSourceInventory import ARCHIVE, load_sources
from ProbePreviewPolygon import ROOT
from PreviewEdgeMaskPages import TABLES, parse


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
