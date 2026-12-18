"""Проверка инициализации кэшированных произведений и числа выходных точек на всех ветвях.

Документация: ../../../Docs/MapClipHandlers.md#фаза-таблицы-и-рабочие-наложения
"""
from hashlib import sha256
from pathlib import Path
import collections,json,re
ROOT=Path(__file__).resolve().parents[3]
PRODUCT={0xD8E2:'Top',0xD901:'Bottom',0xD920:'Left',0xD93F:'Right'}
APPEND={0xD95E:('Top',False),0xD961:('Top',True),0xD9A9:('Bottom',False),0xD9AC:('Bottom',True),
 0xD9F4:('Left',False),0xD9F7:('Left',True),0xDA52:('Right',False),0xDA55:('Right',True)}
DIFFERENCE={0xDADC:('Top','Left'),0xDAF0:('Top','Right'),0xDB04:('Bottom','Left'),0xDB18:('Bottom','Right')}


def bind_decision_paths(dispatch, decisions, table, writes, original_payload):
    """Сопоставляет явные пути с оригинальными байтами целей до и после обмена точек."""
    snapshot = {(row['first'],row['second']):row for row in dispatch['pairs']}
    paths_by_pair = {(row['first'],row['second']):row for row in decisions['cases']}
    valid_codes = (0,1,2,4,5,6,8,9,10)
    assert len(dispatch['pairs']) == len(decisions['cases']) == 81
    assert set(snapshot) == set(paths_by_pair) == {(a,b) for a in valid_codes for b in valid_codes}
    for (first,second), row in snapshot.items():
        index = 16*first+second
        low, high = original_payload[0x1E00+index], original_payload[0x1F00+index]
        assert row['index'] == index and row['target'] == ((high<<8)|low)
        assert row['target'] == paths_by_pair[first,second]['entry']
        assert row['effective_after_inside_first_swap'] == (first!=0 or second==0)
    assert set(dispatch['roots']) == {row['target'] for row in snapshot.values()} | {0xD4DD}
    selected = []
    for first,second in sorted(snapshot):
        pair = (first,second) if first else (second,first)
        row = snapshot[pair]
        selected.append(dict(first=first,second=second,index=row['index'],entry=row['target'],
                             paths=len(paths_by_pair[pair]['paths'])))
    effective_indices = {row['index'] for row in selected}
    assert len(effective_indices) == 73 and effective_indices == set(table['effective_indices'])
    assert set(dispatch['effective_roots']) == {row['entry'] for row in selected} | {0xD4DD}
    address_bytes = {page+index for page in (0xDE00,0xDF00) for index in effective_indices}
    for row in writes:
        assert not address_bytes.intersection(range(row['target'],row['target']+row['width']))
    effective_paths = sum(len(paths_by_pair[pair]['paths']) for pair,row in snapshot.items()
                          if row['index'] in effective_indices)
    return dict(physical_pairs=len(snapshot), physical_paths=sum(len(row['paths']) for row in paths_by_pair.values()),
                effective_indices=len(effective_indices), effective_paths=effective_paths,
                effective_pointer_bytes=len(address_bytes), disjoint_registered_writes=len(writes),
                selections_after_swap=selected, all_runtime_writers_exhausted=False)


def paths(entry,ops):
 pending=[(entry,(),frozenset(),0)];visited=set();ends=set();checked=0
 while pending:
  state=pending.pop()
  if state in visited:continue
  visited.add(state);pc,stack,products,count=state;checked+=1
  assert len(stack)<8 and count<=2,(hex(entry),hex(pc),stack,products,count)
  def return_from(new_products=products,new_count=count):
   if stack:pending.append((stack[-1],stack[:-1],new_products,new_count))
   else:ends.add(('normal',new_count))
  if pc in PRODUCT:return_from(products|{PRODUCT[pc]});continue
  if pc in APPEND:
   product,cached=APPEND[pc]
   if cached:assert product in products,('uninitialized_cached_intersection',hex(entry),hex(pc),products)
   return_from(products|{product},count+1);continue
  if pc in DIFFERENCE:
   assert set(DIFFERENCE[pc])<=products,('uninitialized_difference',hex(entry),hex(pc),products)
   return_from();continue
  if pc in (0xDAB0,0xDABB,0xDAC6,0xDAD1,0xDB2C,0xDB37):return_from();continue
  if pc==0xDB42:return_from(products,count+1);continue
  if pc==0xDB59:
   assert not stack,('special_exit_with_nested_call',hex(entry),stack)
   ends.add(('special',count));continue
  if pc==0xD4DD:ends.add(('normal',count));continue
  item=ops[pc];operation=item['operation'];next_pc=pc+len(bytes.fromhex(item['hex']))
  if operation=='RET':return_from();continue
  match=re.fullmatch(r'(JP|CALL) (?:(M|P|NZ),)?#([0-9A-F]+)',operation)
  if match:
   kind,condition,literal=match.groups();target=int(literal,16)
   if condition:pending.append((next_pc,stack,products,count))
   pending.append((target,stack+(next_pc,) if kind=='CALL' else stack,products,count));continue
  assert not operation.startswith(('JP','JR','CALL','RET','DJNZ')),operation
  pending.append((next_pc,stack,products,count))
 return checked,ends


def main():
 reports=ROOT/'Tools/Disasm/Reports'
 flow=json.loads((reports/'ControlFlow.json').read_text('utf-8'))
 ops={i['address']:i for group in flow if group['name']=='Map' for i in group['instructions'] if i['slot']==7}
 names=('MapClipDispatch.json','ClipDecisionPaths.json','MapClipTablePagesVerification.json','MapRuntimeWrites.json')
 inputs={name:(reports/name).read_bytes() for name in names}
 dispatch,decisions,table,writes=(json.loads(inputs[name]) for name in names)
 assert dispatch['passed'] and table['passed'] and writes['passed']
 disk_dir=ROOT/'Tools/Disasm/Disk'
 manifest=json.loads((disk_dir/'Manifest.json').read_bytes())
 disk=(disk_dir/'original.trd').read_bytes()
 assert sha256(disk).hexdigest()==manifest['sha256']==table['original_disk_sha256']
 entry=next(row for row in manifest['entries'] if row['slot']==7)
 payload=disk[entry['offset']:entry['offset']+entry['length']]
 assert sha256(payload).hexdigest()==entry['payload_sha256']==table['source_payload_sha256']
 assert sha256(inputs[names[0]]).hexdigest()==table['original_target_report_sha256']
 binding=bind_decision_paths(dispatch,decisions,table,writes['writes'],payload)
 binding['inputs_sha256']={name:sha256(data).hexdigest() for name,data in inputs.items()}
 rows=[]
 # Проверка обеих ветвей каждого условия даже при недостижимой геометрической комбинации, только при CornerBlock=1.
 for entry in dispatch['roots']:
  checked,ends=paths(entry,ops);rows.append(dict(entry=entry,abstract_states=checked,terminal_outcomes=sorted(ends)))
 report=dict(passed=True,method='all_conditional_paths_cached_product_definite_initialization_and_output_bound',roots_checked=len(rows),
  corner_block_precondition=1,conditional_branches_both_explored=True,maximum_output_points=2,
  initialized_products_proved=True,special_exits_have_no_nested_case_calls=True,roots=rows,
  decision_path_binding=binding,
  arithmetic_ordering_independently_proved=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/ClipCasePathsVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps({k:v for k,v in report.items() if k not in ('roots','decision_path_binding')},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
