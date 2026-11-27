"""Регистрация исходного сброса RowOperand D3D, без изменения игровых инструкций.

Документация: ../../../Docs/ControlPanelGroups.md#регистрация-сброса-строки-d3d
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from ControlPanelGroupFacts import MODIFIED_WRITES

ROOT = Path(__file__).resolve().parents[3]


def register(*, write=False):
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {value['slot']: value for value in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    code = {region['name']: {value['address']: value for value in region['instructions']}
            for region in json.loads(flow_bytes)}
    functions = json.loads((reports / 'Functions.json').read_bytes())
    assert MODIFIED_WRITES == ((0x7E4A, 0xE146, 'D3D', 0xE145, 1, 4),)
    prefix = [code['Station'][pc] for pc in (0x7E44, 0x7E46, 0x7E49, 0x7E4A)]
    assert [value['operation'] for value in prefix] == ['LD A,#14', 'CALL #6396', 'XOR A', 'LD (#E146),A']
    target = code['D3D'][0xE145]
    assert target['operation'] == 'LD A,#00' and target['hex'] == '3e00'
    selector = [code['Station'][pc] for pc in sorted(code['Station']) if 0x6396 <= pc <= 0x63A9]
    assert [value['operation'] for value in selector] == [
        'PUSH BC', 'LD C,A', 'LD A,(#6306)', 'AND #F8', 'OR C', 'POP BC',
        'PUSH BC', 'LD (#6306),A', 'LD BC,#7FFD', 'OUT (C),A', 'POP BC', 'RET']
    for value in prefix + selector + [target]:
        raw = bytes.fromhex(value['hex'])
        start = entries[value['slot']]['offset'] + value['offset']
        assert disk[start:start + len(raw)] == raw
    owner = next(value for value in functions if value['region'] == 'Station'
                 and value['slot'] == 4 and value['offset'] <= prefix[-1]['offset'] < value['end_offset'])
    assert owner['name'] == 'ResetShipPanelSelection'
    registry = reports / 'ModifiedCode.json'
    before = registry.read_bytes()
    records = json.loads(before)
    # Проверка существующего оформления, публикация не должна переформатировать остальные записи.
    newline = '\r\n' if b'\r\n' in before else '\n'
    def encode(values):
        return (json.dumps(values, ensure_ascii=False, indent=2) + '\n').replace('\n', newline).encode('utf8')
    assert encode(records) == before
    template = next(value for value in records if value['region'] == 'Station' and value['writer'] == 0x7A6B)
    row = dict(template)
    row.update(writer=0x7E4A, path=owner['path'], writer_offset=prefix[-1]['offset'])
    assert row['target'] == 0xE146 and row['target_region'] == 'D3D' and row['target_bank'] == 4
    assert row['target_slot'] == target['slot'] and row['target_offset'] == target['offset'] + 1
    existing = [value for value in records if value['region'] == 'Station'
                and value['writer'] == 0x7E4A and value['target'] == 0xE146]
    if existing:
        assert existing == [row]
        added = False
    else:
        records.append(row)
        added = True
    after = encode(records)
    assert records[:-1] == json.loads(before) if added else records == json.loads(before)
    assert all((((value & 0xF8) | 0x14) & 7) == 4 for value in range(256))
    if write:
        registry.write_bytes(after)
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        facts_sha256=sha256(Path(__file__).with_name('ControlPanelGroupFacts.py').read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        registry_before_sha256=sha256(before).hexdigest(), registry_after_sha256=sha256(after).hexdigest(),
        record=row, original_prefix=prefix, selector=selector, added=added,
        written=write, other_existing_records_identical=True,
        original_zero_written_to_bank4_operand=True,
        unlocked_paging_intact_stack_and_context_preserving_IRQ_required=True,
        game_source_or_original_disk_changed=False, CPU_execution=False, assembly_executed=False)
    if write:
        (reports / 'ShipPanelRowOperandRegistration.json').write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print('Verified original writer 7E4A -> D3D:E146, added:', added, 'written:', write)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true')
    register(write=parser.parse_args().write)
