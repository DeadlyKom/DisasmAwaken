"""Пересечение зарегистрированной самомодификации с 46 связанными индексами интерфейса.

Документация: ../../../Docs/MoveDrawItem.md#связанные-индексы-и-зарегистрированная-самомодификация
"""
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {e['slot']: e for e in manifest['entries']}
    binding_bytes = (reports / 'StationBootBoundItemIndicesVerification.json').read_bytes()
    binding = json.loads(binding_bytes)
    assert binding['passed'] and binding['original_disk_sha256'] == manifest['sha256']
    items = binding['bound_draw_handlers']
    assert [item['index'] for item in items] == list(range(46))
    assert len({item['draw_handler'] for item in items}) == 46
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code = {(g['name'], r['address']): r for g in flow for r in g['instructions']}
    fields = {}
    # Проверка физических исходных операндов, ещё не заполненных загрузчиком.
    for item in items:
        row = code['Station', item['draw_handler']]
        assert row['operation'] == 'LD HL,#0000' and row['hex'] == '210000'
        assert item['operand'] == row['address'] + 1 and row['slot'] == 4
        offset = entries[4]['offset'] + row['offset']
        assert disk[offset:offset + 3] == bytes.fromhex(row['hex'])
        for byte in (item['operand'], item['operand'] + 1):
            assert byte not in fields
            fields[byte] = item['index']
    assert len(fields) == 92
    modified_bytes = (reports / 'ModifiedCode.json').read_bytes()
    modified = json.loads(modified_bytes)
    overlaps = []
    station_targets = 0
    # Проверка происхождения каждого писателя и его пересечения с обоими байтами индекса.
    for mutation in modified:
        row = code[mutation['region'], mutation['writer']]
        assert row['slot'] == mutation['writer_slot'] and row['offset'] == mutation['writer_offset']
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        if mutation.get('target_region', mutation['region']) != 'Station':
            continue
        station_targets += 1
        touched = [((mutation['target'] + i) & 65535) for i in range(mutation['size'])
                   if ((mutation['target'] + i) & 65535) in fields]
        if touched:
            overlaps.append(dict(writer_region=mutation['region'], writer=mutation['writer'],
                target=mutation['target'], size=mutation['size'], operand_bytes=touched))
    assert station_targets and not overlaps
    absolute = []
    absolute_count = 0
    # Независимая проверка текущих прямых абсолютных LD в коде станции и её загрузчика.
    for group in flow:
        if group['name'] not in ('Station', 'StationBoot'):
            continue
        for row in group['instructions']:
            match = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|HL|DE|BC|SP|IX|IY)', row['operation'])
            if not match:
                continue
            absolute_count += 1
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            address = int(match[1], 16)
            width = 1 if match[2] == 'A' else 2
            touched = [((address + i) & 65535) for i in range(width) if ((address + i) & 65535) in fields]
            if touched:
                absolute.append(dict(region=group['name'], writer=row['address'], operand_bytes=touched))
    assert not absolute
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), modified_code_sha256=sha256(modified_bytes).hexdigest(),
        boot_binding_report_sha256=sha256(binding_bytes).hexdigest(),
        bound_wrappers=46, bound_operand_bytes=92, initial_instruction='LD HL,#0000',
        registered_SMC_writer_instructions_physically_checked=len(modified),
        registered_SMC_entries_targeting_Station=station_targets,
        registered_SMC_operand_overlaps=overlaps,
        Station_and_StationBoot_absolute_stores_checked=absolute_count,
        Station_and_StationBoot_absolute_operand_overlaps=absolute,
        all_46_source_instruction_operands_and_writer_origins_verified=True,
        boot_indirect_binding_is_separate_known_initializer=True,
        unregistered_indirect_block_stack_or_generated_writers_exhausted=False,
        all_later_index_mutations_or_candidate_HL_DE_agreement_proved=False,
        whole_station_list_invariant_or_tail_unused_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'StationBoundIndexMutationInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, operands=92, SMC_entries=len(modified),
        Station_target_entries=station_targets, overlaps=len(overlaps))))


if __name__ == '__main__':
    inspect()
