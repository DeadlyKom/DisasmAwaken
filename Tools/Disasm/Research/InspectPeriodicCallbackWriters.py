"""Прямые писатели двух байтов PeriodicCall и их исходные значения.

Документация: ../../../Docs/PeriodicVariants.md#все-прямые-писатели-periodiccall
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectRenderHeaderAbsoluteAccesses import absolute_operand

ROOT = Path(__file__).resolve().parents[3]


def inspect_pending_requests(flow, modified, verify, operations):
    fixed = {0x68EB,0x78D7}
    mirrored = {address+0x8000 for address in fixed}
    targets = fixed|mirrored
    found = []
    for group in flow:
        for row in group['instructions']:
            verify(group['name'],row)
            operand = absolute_operand(bytes.fromhex(row['hex']))
            if operand is None:
                continue
            mode,address,width = operand
            if targets.intersection((address+i)&0xFFFF for i in range(width or 2)):
                found.append(dict(region=group['name'],PC=row['address'],mode=mode,target=address))
    contexts = {
        0x68EB: (0x68EA, [0x67CC,0x68D1,0x7A35,0x7A75,0x7E24]),
        0x78D7: (0x78D6, [0x78C3,0x7AC6,0x7B63,0x7BC2,0x7C66,0x7C90,0x7D0A,0x7D36]),
    }
    installs = [0x688E,0x78A3]
    assert {row['region'] for row in found}=={'Station'}
    assert [row['PC'] for row in found if row['mode']=='immediate_word']==installs
    assert all(row['target'] in fixed for row in found if row['mode']!='immediate_word')
    assert len(found)==15 and all(row['mode'] in ('write','immediate_word') for row in found)
    registered = [row for row in modified if row['target_bank']==5 and row['target_slot']==4
                  and fixed.intersection(range(row['target'],row['target']+row['size']))]
    assert {(row['region'],row['writer'],row['target']) for row in registered}=={
        (row['region'],row['PC'],row['target']) for row in found if row['mode']=='write'}
    expected_zero_prefixes = {0x68D1:(0x68CC,['LD A,(#9E78)','OR A','RET NZ']),
                              0x78C3:(0x78BD,['LD A,(#9E78)','OR A','RET NZ','XOR A'])}
    result = []
    for target,(consumer,writers) in contexts.items():
        write_op = f'LD (#{target:04X}),A'
        assert operations(consumer,consumer+2)==['LD A,#00']
        assert [row['PC'] for row in found if row['mode']=='write' and row['target']==target]==writers
        for pc in writers:
            start,prefix = expected_zero_prefixes.get(pc,(pc-2,['LD A,#01']))
            assert operations(start,pc+3)==prefix+[write_op]
            patch, = [row for row in registered if row['region']=='Station' and row['writer']==pc and row['target']==target]
            assert (patch['writer_slot'],patch['size'],patch['target_slot'],patch['target_bank'])==(4,1,4,5)
            result.append(dict(PC=pc,target=target,consumer=consumer,value=int(pc not in expected_zero_prefixes),
                               checked_prefix_start=start,path=patch['path']))
    return dict(original_instruction_positions_checked=sum(len(group['instructions']) for group in flow),
        fixed_code_bank=5, possible_mirror_addresses=sorted(mirrored), explicit_operand_matches=found,
        checked_request_writers=result, other_indirect_writers_and_callback_lifetimes_exhausted=False)


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code = {group['name']: {row['address']: row for row in group['instructions']} for group in flow}
    checked = set()

    def verify(phase, row):
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        checked.add((phase, row['address']))

    # Двухбайтовые записи с соседнего адреса тоже учитываются, перенос через FFFF не теряется.
    store = re.compile(r'LD \(#([0-9A-F]{4})\),(A|BC|DE|HL|SP|IX|IY)$')
    candidates = []
    upper_alias_candidates = []
    absolute_stores = 0
    for group in flow:
        for row in group['instructions']:
            match = store.fullmatch(row['operation'])
            if not match:
                continue
            verify(group['name'], row)
            absolute_stores += 1
            address = int(match[1], 16)
            width = 1 if match[2] == 'A' else 2
            touched = {(address + index) & 65535 for index in range(width)}
            # Проверка верхнего отображения того же физического слова при выборе банка 2.
            if touched.intersection({0xDA89, 0xDA8A}):
                upper_alias_candidates.append(dict(phase=group['name'], PC=row['address'],
                    operation=row['operation'], touched_alias_bytes=sorted(touched & {0xDA89, 0xDA8A})))
            if touched.intersection({0x9A89, 0x9A8A}):
                assert row['operation'] == 'LD (#9A89),HL'
                candidates.append((group['name'], row['address']))
    expected = [0x6783, 0x6849, 0x6891, 0x6C6A, 0x784B, 0x78A6, 0xA773, 0xA784, 0xAA69]
    assert candidates == [('Station', address) for address in expected]
    assert upper_alias_candidates == []
    fixed = [address for address in expected if address not in (0x6891, 0x78A6)]
    for address in fixed:
        previous = code['Station'][address - 3]
        verify('Station', previous)
        assert previous['operation'] == 'LD HL,#9A58' and len(bytes.fromhex(previous['hex'])) == 3

    def operations(low, high):
        result = []
        position = low
        while position < high:
            row = code['Station'][position]
            verify('Station', row)
            result.append(row['operation'])
            position += len(bytes.fromhex(row['hex']))
        assert position == high
        return result

    # Обе входные величины Carry рассматриваются после безусловной загрузки пустой цели.
    assert operations(0x6889, 0x6894) == ['LD HL,#9A58', 'JR NC,#6891',
        'LD HL,#68EA', 'LD (#9A89),HL']
    assert operations(0x789E, 0x78A9) == ['LD HL,#9A58', 'JR NC,#78A6',
        'LD HL,#78D6', 'LD (#9A89),HL']
    assert operations(0x9A88, 0x9A8B) == ['CALL #9A58']
    assert operations(0x9A58, 0x9A59) == ['RET']
    modified_bytes = (reports / 'ModifiedCode.json').read_bytes()
    modified = json.loads(modified_bytes)
    registered = [row for row in modified if row.get('target', -1) <= 0x9A89 < row.get('target', -1) + row.get('size', 1)
                  or row.get('target', -1) <= 0x9A8A < row.get('target', -1) + row.get('size', 1)]
    assert {(row['region'], row['writer']) for row in registered} == set(candidates)
    writers = []
    for address in expected:
        values = [0x9A58, 0x68EA] if address == 0x6891 else [0x9A58, 0x78D6] if address == 0x78A6 else [0x9A58]
        record = next(row for row in registered if row['region'] == 'Station' and row['writer'] == address)
        assert record['target'] == 0x9A89 and record['size'] == 2
        assert record['writer_slot'] == record['target_slot'] == 4 and record['target_bank'] == 2
        writers.append(dict(PC=address, path=record['path'], values_under_checked_prefix=values,
                            writer_bank=record['writer_bank'], target_bank=2))
    pending = inspect_pending_requests(flow,modified,verify,operations)
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        modified_code_sha256=sha256(modified_bytes).hexdigest(), original_instruction_positions_checked=len(checked),
        all_direct_absolute_LD_store_positions_checked=absolute_stores,
        target_bytes=[0x9A89, 0x9A8A], original_value=0x9A58, writers=writers,
        bank2_upper_alias_bytes=[0xDA89, 0xDA8A],
        upper_alias_direct_store_matches=upper_alias_candidates,
        adjacent_deferred_callback_request_operands=pending,
        all_registered_phases_scanned_for_upper_alias=True,
        writer_count=9, fixed_empty_writer_count=7, conditional_writer_count=2,
        all_direct_writers_registered=True, other_phase_numeric_store_matches=[],
        values_under_original_prefixes=[0x9A58, 0x68EA, 0x78D6],
        only_direct_install_of_UpdateVariantPanel=0x78A6,
        no_byte_or_cross_boundary_direct_store_omitted=True,
        assumptions=['Рассматривается активный код программной фазы Station',
                     'Писатель достигнут через проверенный предшествующий LD HL либо условный префикс',
                     'Opcode и непосредственные адреса целей сохранны',
                     'IRQ/NMI и посторонние записи не вмешиваются между подготовкой HL и записью'],
        arbitrary_indirect_entries_into_store_positions_exhausted=False,
        indirect_block_stack_and_generated_writers_exhausted=False,
        global_PeriodicCall_value_invariant_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    report = inspect()
    (ROOT / 'Tools/Disasm/Reports/PeriodicCallbackWritersInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('PeriodicCall: 9 прямых писателей, 7 сбросов, 2 условных выбора, реестр самомодификации совпадает.')
