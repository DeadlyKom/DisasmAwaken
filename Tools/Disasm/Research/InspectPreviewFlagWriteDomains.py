"""Прямые и условные косвенные писатели рабочего Flags D3D.

Документация: ../../../Docs/PreviewQueue.md#прямые-и-косвенные-писатели-flags
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckPreviewStateDirectWriters import absolute_store, inspect_indirect_domains
from InspectPreviewStackWriterCoverage import stack_write
from InspectZ80 import decoder

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'
TARGET = 0xCEFA


def inspect():
    # Проверка исходных команд по физическому файлу и независимому декодеру.
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 6)
    flow_bytes = (REPORTS / 'ControlFlow.json').read_bytes()
    rows = next(region['instructions'] for region in json.loads(flow_bytes) if region['name'] == 'D3D')
    code = {row['address']: row for row in rows}
    data = disk[entry['offset']:entry['offset'] + entry['allocated_length']]
    memory = bytearray(65536)
    memory[0xC000:0xC000 + len(data)] = data
    disassembler = decoder(memory)
    direct, stack, absolute_count = [], [], 0
    for row in rows:
        raw = bytes.fromhex(row['hex'])
        assert row['slot'] == 6 and row['address'] == 0xC000 + row['offset']
        assert data[row['offset']:row['offset'] + len(raw)] == raw
        decoded_row = disassembler.disassemble(row['address'], row['address'] + len(raw), 'h')[0]
        assert decoded_row.operation == row['operation'] and decoded_row.bytes == raw
        decoded = absolute_store(raw)
        if decoded is not None:
            absolute_count += 1
            address, width = decoded
            if TARGET in {(address + index) & 65535 for index in range(width)}:
                direct.append(dict(PC=row['address'], operation=row['operation'], width=width))
        kind = stack_write(raw)
        if kind is not None:
            stack.append(dict(PC=row['address'], operation=row['operation'], kind=kind))
    assert len(rows) == 4086 and len(stack) == 340
    assert {row['PC'] for row in direct} == {0xED07, 0xEEFF}
    # Повторное сопоставление всех 97 исходных позиций косвенной записи с их локальными областями.
    indirect = inspect_indirect_domains()
    assert indirect['original_disk_sha256'] == manifest['sha256']
    assert indirect['explicit_indirect_store_sites'] == len(indirect['sites']) == 97
    hit = [row for row in indirect['sites']
           if row['domain_inclusive'][0] <= TARGET <= row['domain_inclusive'][1]]
    assert len(hit) == 1 and hit[0]['pc'] == 0xED49
    assert hit[0]['domain_inclusive'] == [TARGET, TARGET]
    assert hit[0]['operation'] == 'LD (HL),A'
    # Проверка полного пути формирования признака, включая обе ветви проверки двух углов.
    prefix = (0xECFA, 0xECFD, 0xECFE, 0xED01, 0xED02, 0xED04, 0xED06, 0xED07)
    expected = ('LD A,(#C220)', 'LD B,A', 'LD A,(#C21E)', 'OR B',
                'LD A,#01', 'JR Z,#ED07', 'XOR A', 'LD (#CEFA),A')
    assert tuple(code[pc]['operation'] for pc in prefix) == expected
    assert tuple(code[pc]['operation'] for pc in (0xED42, 0xED43, 0xED45, 0xED48, 0xED49)) == (
        'LD A,B', 'AND #80', 'LD HL,#CEFA', 'OR (HL)', 'LD (HL),A')
    assert code[0xEEFF]['operation'] == 'LD (#CEFA),DE'
    # Проверка всех сочетаний углов и обоих значений модельного бита, без симуляции CPU.
    outputs = {int(first == 0 and third == 0) | header
               for first in range(256) for third in range(256) for header in (0, 128)}
    assert outputs == {0, 1, 128, 129}
    dependencies = {}
    for filename in ('CheckPreviewStateDirectWriters.py', 'InspectPreviewStackWriterCoverage.py'):
        dependencies[filename] = sha256((ROOT / 'Tools/Disasm/Research' / filename).read_bytes()).hexdigest()
    dependencies['../InspectZ80.py'] = sha256((ROOT / 'Tools/Disasm/InspectZ80.py').read_bytes()).hexdigest()
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        dependency_producer_sha256=dependencies, target=TARGET,
        original_instruction_positions_redecoded=len(rows), original_absolute_LD_positions=absolute_count,
        original_absolute_Flags_writers=direct, conditional_indirect_domain_positions=97,
        conditionally_excluded_indirect_positions=96, conditional_Flags_indirect_writer=hit[0],
        indirect_domain_source_report_sha256=indirect['reused_report_sha256'],
        conditional_indirect_domains=indirect['sites'],
        angle_and_header_formula_cases=256 * 256 * 2, builder_formula_outputs=sorted(outputs),
        builder_bits_6_to_1_zero_under_own_sequence=True,
        render_word_store_preserves_unpacked_byte_without_masking=True,
        stack_write_positions=len(stack), stack_write_kinds=dict(Counter(row['kind'] for row in stack)),
        stack_positions_not_excluded_by_this_inspection=stack,
        all_stack_IRQ_modified_absolute_operands_generated_code_and_other_regions_proved=False,
        local_domain_preconditions_and_original_sequence_entries_required=True,
        indirect_CPU_proofs_reexecuted=False, global_unused_bits_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (REPORTS / 'PreviewFlagWriteDomainsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Flags CEFA: 2 original absolute writers, 1 of 97 conditional indirect writers; '
          '340 stack write positions remain outside this proof')
