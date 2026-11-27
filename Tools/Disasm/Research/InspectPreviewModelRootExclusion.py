"""Адреса двух POP модели не пересекают страницу корней при исходной таблице.

Документация: ../../../Docs/PreviewRootSamples.md#два-pop-выбора-модели
"""
from hashlib import sha256
import json
from pathlib import Path

from InspectPreviewModelSPReads import inspect as inspect_pointer_domain

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'


def word_bytes(address):
    return [address, (address + 1) & 65535]


def inspect():
    domain = inspect_pointer_domain()
    watched = set(range(0xC500, 0xC600))
    # Проверка второго байта на обеих границах страницы и оборачивания слова через FFFF.
    controls = [(0xC4FE, []), (0xC4FF, [0xC500]), (0xC500, [0xC500, 0xC501]),
                (0xC5FF, [0xC5FF]), (0xC600, []), (0xFFFF, [])]
    for address, expected in controls:
        assert sorted(watched.intersection(word_bytes(address))) == expected
    assert word_bytes(0xFFFF) == [0xFFFF, 0]
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256'] == domain['original_disk_sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 6)
    data = disk[entry['offset']:entry['offset'] + entry['length']]
    assert sha256(data[0x1000:0x1101]).hexdigest() == domain['original_pointer_read_bytes_sha256']
    first_reads, second_reads, selections = set(), set(), []
    for selected in range(256):
        # Расчёт обоих POP по исходному слову, выбор соседнего указателя не выходит из байтового индекса.
        pointer = int.from_bytes(data[0x1000 + selected:0x1002 + selected], 'little')
        first = word_bytes(0xD000 + selected)
        second = word_bytes(pointer)
        assert not watched.intersection(first + second)
        first_reads.update(first)
        second_reads.update(second)
        selections.append(dict(selected_offset=selected, pointer=pointer,
                               first_POP_addresses=first, second_POP_addresses=second))
    assert first_reads == set(range(0xD000, 0xD101))
    assert {row['pointer'] for row in selections} == {row['target'] for row in domain['target_groups']}
    assert len(domain['target_groups']) == 31
    # Сверка существующей CPU-проверки, она не заменяется и не запускается повторно этим инспектором.
    CPU_bytes = (REPORTS / 'PreviewModelSPReadsVerification.json').read_bytes()
    CPU = json.loads(CPU_bytes)
    assert CPU['passed'] and CPU['cases'] == 1024 and CPU['actual_POP_byte_reads'] == 4096
    assert CPU['control_flow_sha256'] == domain['control_flow_sha256']
    assert CPU['original_disk_sha256'] == manifest['sha256']
    assert CPU['domain_producer_sha256'] == domain['producer_sha256']
    assert CPU['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/CheckPreviewModelSPReads.py').read_bytes()).hexdigest()
    allocated = disk[entry['offset']:entry['offset'] + entry['allocated_length']]
    assert CPU['allocated_bytes_sha256'] == sha256(allocated).hexdigest()
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        domain_producer_sha256=domain['producer_sha256'],
        original_disk_sha256=manifest['sha256'], control_flow_sha256=domain['control_flow_sha256'],
        functions_sha256=sha256((REPORTS / 'Functions.json').read_bytes()).hexdigest(),
        original_pointer_read_bytes_sha256=domain['original_pointer_read_bytes_sha256'],
        checked_CPU_report_sha256=sha256(CPU_bytes).hexdigest(),
        word_boundary_controls=controls, stack_read_PCs=[0xED3F, 0xED41],
        selected_offsets=256, alternate_selection_already_within_same_full_domain=True,
        distinct_pointer_targets=31, first_POP_distinct_addresses=len(first_reads),
        second_POP_distinct_addresses=len(second_reads), selections=selections,
        C500_intersections=[], original_pointer_table_and_its_adjacent_byte_required=True,
        full_game_ModelOffset_provenance_or_pointer_page_preservation_proved=False,
        original_model_CPU_report_preserved=True, CPU_execution=False,
        assembly_executed=False, native_execution=False)
    (REPORTS / 'PreviewModelRootExclusionInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Два POP модели, 256 смещений, 31 цель, пересечений с C500..C5FF нет.')
    return result


if __name__ == '__main__':
    inspect()
