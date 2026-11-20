"""Области обращений не-шаблонного затвора до BuildRandom.

Документация: ../../../Docs/ActionSpawnPhysicalRows.md#затвор-нешаблонной-ветви
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckIntro import ROOT


def inspect_gate(code):
    pending = [0x799B]
    visited, exits, writes = set(), set(), set()
    while pending:
        pc = pending.pop()
        if pc == 0x79CC:
            exits.add('BuildRandom')
            continue
        if pc in visited:
            continue
        assert 0x799B <= pc < 0x79CC
        row = code[pc]
        op = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        visited.add(pc)
        if branch := re.fullmatch(r'(JP|JR) (P|C),#([0-9A-F]{4})', op):
            target = int(branch[3], 16)
            assert target > pc
            pending.extend((target, following))
        elif op in ('RET NZ', 'RET C'):
            exits.add('external_RET')
            pending.append(following)
        elif store := re.fullmatch(r'LD \(#([0-9A-F]{4})\),A', op):
            writes.add(int(store[1], 16))
            pending.append(following)
        else:
            assert '(' not in op and 'SP' not in op
            assert op.split()[0] in ('LD', 'CP', 'AND', 'ADD', 'RRA')
            pending.append(following)
    assert visited == set(code) and exits == {'BuildRandom', 'external_RET'}
    return dict(visited=sorted(visited), exits=sorted(exits), direct_data_reads=[],
                direct_data_writes=sorted(writes), own_stack_writes=[],
                stack_reads_only_external_RET=True, all_nonreturn_transfers_forward=True)


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    allocation = next(row for row in manifest['entries'] if row['slot'] == 17)
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    code = {row['address']: row for group in json.loads(flow_bytes) if group['name'] == 'Action'
            for row in group['instructions'] if 0x799B <= row['address'] < 0x79CC}
    cursor = 0x799B
    for pc, row in sorted(code.items()):
        assert cursor == pc and row['slot'] == 17
        raw = bytes.fromhex(row['hex'])
        base = allocation['offset'] + row['offset']
        assert disk[base:base + len(raw)] == raw
        cursor += len(raw)
    assert cursor == 0x79CC
    assert code[0x799B]['operation'] == 'LD DE,#0000'
    assert code[0x79B7]['operation'] == 'LD A,R'
    proof = inspect_gate(code)
    assert proof['direct_data_writes'] == [0x79DE, 0x7A6A, 0x7B61]
    map_bytes = (reports / 'SourceMap.json').read_bytes()
    table = next(row for row in json.loads(map_bytes) if row['path'] == 'Source/Action/Data/SpawnTemplates.asm')
    assert (table['slot'], table['origin'], table['length']) == (17, 0x7799, 192)
    base = allocation['offset'] + table['offset']
    data = disk[base:base + table['length']]
    pointers = [int.from_bytes(data[index:index + 2], 'little') for index in range(0, 32, 2)]
    lows = sorted(pointer + 8 for pointer in pointers)
    assert len(set(lows)) == 16
    for address in lows:
        index = address - 0x7799
        assert data[index:index + 2] == bytes.fromhex('ff80')
    assert not set(lows) & set(proof['direct_data_writes'])
    # Проверка отказа при неожиданном чтении ограничителя либо стековой записи.
    for op in ('LD A,(#77D5)', 'PUSH HL'):
        changed = dict(code)
        changed[0x799B] = dict(code[0x799B], operation=op)
        try:
            inspect_gate(changed)
        except AssertionError:
            pass
        else:
            raise AssertionError(('negative_control_not_rejected', op))
    parent_bytes = (reports / 'SpawnTemplateSelectorAccessDomainsInspection.json').read_bytes()
    parent = json.loads(parent_bytes)
    assert parent['passed'] and not parent['other_TemplateMode_branch_executed']
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), source_map_sha256=sha256(map_bytes).hexdigest(),
        original_instructions_checked=len(code), prefix_entry=0x799B, stop_before=0x79CC,
        result=proof, original_template_low_end_addresses=lows,
        template_low_bytes_not_data_read_or_written_in_this_gate=True,
        parent_selector_report_sha256=sha256(parent_bytes).hexdigest(), negative_controls_rejected=2,
        saved_word_and_comparison_immediates_may_be_patched_without_address_changes=True,
        assumptions=['Исходные opcode и ветвления сохранены, допустимы штатные изменения непосредственных слов и пределов',
            'Адрес внешнего возврата читаем и не перекрывает таблицу, IRQ/NMI и внешние писатели не вмешиваются'],
        BuildRandom_executed=False, global_low_byte_unusedness_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'SpawnAlternateGateAccessDomainsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, instructions=len(code), direct_data_reads=0,
                         direct_write_addresses=proof['direct_data_writes'], global_unused=False)))


if __name__ == '__main__':
    inspect()
