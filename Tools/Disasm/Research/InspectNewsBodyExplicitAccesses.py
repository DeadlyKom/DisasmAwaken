"""Явные адреса тела NEWS, совпадения иных фаз и банков сохранены отдельно.

Документация: ../../../Docs/StationNewsTransfer.md#явные-адреса-тела-и-совпадения-других-контекстов
"""
from hashlib import sha256
import json
from pathlib import Path

from InspectRenderHeaderAbsoluteAccesses import absolute_operand
from CheckMapCharacterTextIdentity import constant_HL_candidates
from InspectActionRecordByte11Accesses import constant_pair_candidates
from InspectFlightIndexedAccesses import indexed_access
from InspectStoredMapSearchDomains import inspect as inspect_stored_map_searches

ROOT = Path(__file__).resolve().parents[3]
TARGETS = set(range(0x98C0,0x98C6)) | set(range(0x9C42,0x9C48))
TARGETS |= {a+0x4000 for a in TARGETS}


def inspect_index_displacements(flow, functions, code):
    # Возможная база для любого знакового смещения, включая переход через границу слова.
    bases = {(target-displacement)&0xFFFF for target in TARGETS
             for displacement in range(-128, 128)}
    candidates = {pair:constant_HL_candidates(flow,functions,bases,observed_pair=pair)['candidates']
                  for pair in ('IX','IY')}
    assert not candidates['IY']
    assert [(hit['region'],hit['instruction_prefix'][-1]['address'],hit['value'])
            for hit in candidates['IX']] == [('Map',0xC40F,0x9905),('Map',0xC7EA,0x9938)]
    stored_searches = inspect_stored_map_searches()
    first = next(profile for profile in stored_searches['profiles'] if profile['root']==0xC40F)
    assert not TARGETS.intersection(first['read_addresses']+first['write_addresses'])

    # Проверка всей ветви выбора ресурса, начиная с установки базы второго списка.
    selector = next(row for row in functions if row['region']=='Map' and row['name']=='SelectVariantResource')
    rows = sorted((row for (region,pc),row in code.items()
                  if region=='Map' and pc>=0xC7EA and row['slot']==selector['slot']
                  and selector['offset']<=row['offset']<selector['end_offset']),key=lambda row:row['offset'])
    assert [row['operation'] for row in rows] == [
        'LD IX,#9938','LD BC,#0005','LD DE,(#9846)','ADD IX,BC','LD A,(IX+#00)',
        'OR A','JP M,#C822','LD L,(IX+#02)','LD H,(IX+#03)','OR A','SBC HL,DE','JR NZ,#C7F5',
        'LD L,A','LD H,(IX+#01)','LD DE,(#9844)','OR A','SBC HL,DE','JR NZ,#C7F1',
        'LD A,#00','CP (IX+#04)','JR NZ,#C7F1','LD HL,#CD63','POP BC','RET','LD HL,#CD03','POP BC','RET']
    accesses = [hit for row in rows if (hit := indexed_access(bytes.fromhex(row['hex']))) is not None]
    assert all(pair=='IX' and mode=='read' for pair,_,_,mode in accesses)
    assert [displacement for _,displacement,_,_ in accesses] == [0,2,3,1,4]
    # На отрицательном ограничителе после десятой записи читается только первый байт.
    record_size = stored_searches['record_size']
    record_count = stored_searches['records_before_terminator']
    second_start = candidates['IX'][1]['value']+record_size
    second_end = second_start+record_size*record_count
    second_reads = {address+displacement for address in range(second_start,second_end,record_size)
                    for _,displacement,_,_ in accesses}
    second_reads.update((second_end,0x9844,0x9845,0x9846,0x9847))
    assert not TARGETS.intersection(second_reads)
    return dict(signed_displacement_range=[-128,127], candidate_base_count=len(bases),
        constant_prefix_candidates=candidates, with_original_list_end_markers=[
            dict(entry=0xC40F, indexed_list_start=0x990A, indexed_list_end=0x993C,
                 checked_read_addresses=first['read_addresses']),
            dict(entry=0xC7EA, indexed_list_start=second_start, indexed_list_end=second_end,
                 checked_read_addresses=sorted(second_reads))],
        original_end_markers_required=True, external_stack_disjoint_from_list_fields_required=True,
        runtime_derived_index_bases_exhausted=False)


def inspect():
    folder = ROOT/'Tools/Disasm/Reports'
    flow_bytes = (folder/'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {e['slot']: e for e in manifest['entries']}
    # Проверка словной записи, пересекающей начало тела, и отличия указателя от доступа памяти.
    assert absolute_operand(bytes.fromhex('ed43bf98')) == ('write',0x98BF,2)
    assert absolute_operand(bytes.fromhex('31439c')) == ('immediate_word',0x9C43,0)
    assert absolute_operand(bytes.fromhex('c3429c')) is None
    pointer_targets = TARGETS | {(a-1)&65535 for a in TARGETS}
    hits, checked = [], 0
    code = {}
    for group in flow:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)] == raw
            checked += 1
            code[group['name'],row['address']] = row
            operand = absolute_operand(raw)
            if operand is None:
                continue
            mode,address,width = operand
            touched = ({address}&pointer_targets if mode=='immediate_word' else
                       TARGETS.intersection((address+i)&65535 for i in range(width)))
            if touched:
                hits.append(dict(region=group['name'],PC=row['address'],operation=row['operation'],
                    mode=mode,address=address,width=width,
                    touched_or_pointed_numeric_addresses=sorted(touched)))
    assert [(s['region'],s['PC']) for s in hits] == [
        ('Station',0x9AEF),('D3D',0xD595),('D3D',0xD770),
        ('D3D',0xD79B),('D3D',0xD7C2),('D3D',0xD7ED)]
    assert hits[0]['operation'] == 'LD SP,#9C43'
    hits[0]['context'] = 'station_ISR_stack_top_numeric_match_to_Action_NEWS_in_other_phase'
    assert code['D3D',0xD8C0]['operation'] == 'LD A,#00'
    for row in hits[1:]:
        assert row['operation'] == 'LD (#D8C1),A'
        row['context'] = 'D3D_LD_A_immediate_operand_in_bank4_if_original_page_selected'
    # Поиск составленных адресов дополняет готовые словные операнды, включая начало перед телом.
    functions_bytes = (folder/'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    prefixes = {'HL':constant_HL_candidates(flow,functions,pointer_targets)}
    prefixes.update({pair:constant_pair_candidates(flow,functions,pointer_targets,pair)
                     for pair in ('DE','BC')})
    assert all(not result['candidates'] for result in prefixes.values())
    indexed_prefixes = {}
    for pair in ('IX', 'IY'):
        analysis = constant_HL_candidates(flow, functions, pointer_targets, observed_pair=pair)
        assert not analysis['candidates'], (pair, analysis['candidates'])
        indexed_prefixes[pair] = dict(candidates=analysis['candidates'],
                                      supported_positions=analysis['supported_instruction_positions'])
    control_bytes = (folder/'ActionRecordByte11AccessesInspection.json').read_bytes()
    control = json.loads(control_bytes)
    adapter = Path(__file__).parent/'InspectActionRecordByte11Accesses.py'
    assert control['passed'] and control['producer_sha256']==sha256(adapter.read_bytes()).hexdigest()
    assert control['control_flow_sha256']==sha256(flow_bytes).hexdigest()
    details = control['absolute_and_constant_field_address_inspection']
    assert len(details['original_CPU_pair_controls'])==19
    for name,digest in details['classifier_sha256'].items():
        assert sha256((Path(__file__).parent/name).read_bytes()).hexdigest()==digest
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        decoder_source_sha256=sha256((Path(__file__).parent/'InspectRenderHeaderAbsoluteAccesses.py').read_bytes()).hexdigest(),
        original_instruction_positions_checked=checked, target_numeric_addresses=sorted(TARGETS),
        two_byte_overlaps_and_previous_byte_pointer_starts_checked=True,
        numeric_candidates=hits, other_original_explicit_memory_or_immediate_word_uses_found=False,
        functions_sha256=sha256(functions_bytes).hexdigest(),
        constant_pair_prefixes=prefixes,
        constant_index_prefixes=indexed_prefixes,
        signed_displacement_index_prefixes=inspect_index_displacements(flow,functions,code),
        known_index_base_plus_memory_displacement_exhausted=False,
        constant_pair_adapter_sha256=sha256(adapter.read_bytes()).hexdigest(),
        constant_pair_CPU_control_report_sha256=sha256(control_bytes).hexdigest(),
        constant_pair_CPU_controls_reexecuted_here=False,
        actual_paging_at_all_D3D_entries_proved=False,
        indirect_block_stack_computed_and_bytewise_pointer_uses_exhausted=False,
        own_NEWS_algorithm_or_global_unusedness_proved=False,
        CPU_execution=False,assembly_executed=False,native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/NewsBodyExplicitAccessesInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,instructions=result['original_instruction_positions_checked'],
                         numeric_candidates=len(result['numeric_candidates']))))
