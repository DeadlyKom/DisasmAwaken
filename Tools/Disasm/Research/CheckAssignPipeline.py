"""Полный исходный путь присваивания семи полей до входа NextCommand, все одиннадцать операторов.

Суффикс цены: ../../../Docs/CargoField.md#присваивание-цене-через-gc
"""
from pathlib import Path
from itertools import product
import argparse,hashlib,json,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,B,C,D,E,H,L,SP
from CheckMultiplyBranches import reference as multiply
from CheckGeometryReturnEntries import Memory


def check_cargo_suffix():
 """Полный AssignValue с суффиксом цены, общий семибитовый Store не заменяется."""
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
 original=bytearray(65536)
 for slot,base in ((4,0x6000),(5,0xC000)):
  entry=next(e for e in manifest['entries'] if e['slot']==slot)
  data=(ROOT/(entry['path']+'.sectors.bin')).read_bytes()
  assert data==disk[entry['offset']:entry['offset']+entry['allocated_length']]
  assert hashlib.sha256(data).hexdigest()==entry['sectors_sha256']
  original[base:base+len(data)]=data
 memory=Memory(65536)
 sim=Simulator(memory)
 initial=get_registers({'SP':0x7FF0,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5C,
  'IX':0xB000,'IY':0x5C3A,'^HL':0xB800,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 selectors=(('g.c',29),('g1.c',0),('g30.c',29),('g257.c',0),('g0.c',255))
 cases=0
 for token,index in selectors:
  target=0x9853+2*index
  for old,right in product(range(256),(0,1,127,128,255,256,65535)):
   memory.recording=False
   memory[:]=original
   memory[0x7068]=5
   memory[0x7026]=24
   memory[target]=old
   cargo=bytes(memory[0x9852:0x988E])
   text=(token+':'+str(right)).encode()+b'\x00'
   memory[0xB000:0xB000+len(text)]=text
   memory[0x7FF0:0x7FF2]=bytes((255,63))
   sim.registers[:]=initial
   registers=sim.registers
   # Исполнение фабрики, суффикса и построения рамки до настоящего CopyRightOperand.
   sim.run(start=0xC09F,stop=0xC4D4)
   assert registers[D]*256+registers[E]==old
   assert registers[B]*256+registers[C]==right
   assert registers[SP]==0x7FE8
   assert bytes(memory[0x7FE8:0x7FEC])==bytes((0xA5,0xC6,target&255,target>>8))
   assert int.from_bytes(bytes(memory[0xC697:0xC699]),'little')==target
   assert memory[0xC69A]==old and memory[target]==old
   # Сохранение сохраняет прежний bit7 даже у выбранного байта Price.
   expected=(old&128)|(127 if right>>8 else right&127)
   memory.writes.clear()
   memory.recording=True
   sim.run(start=0xC4D4,stop=0xC00C)
   memory.recording=False
   assert memory[target]==expected
   assert [(address,value) for address,value in memory.writes if address==target]==[(target,expected)]
   expected_cargo=bytearray(cargo)
   if target<0x988E:
    expected_cargo[target-0x9852]=expected
   assert bytes(memory[0x9852:0x988E])==expected_cargo
   assert registers[SP]==0x7FF0 and registers[22]*256+registers[23]==0xB800
   assert registers[8]*256+registers[9]==0xB000+len(text)-1
   assert bytes(memory[0x7FF0:0x7FF2])==bytes((255,63))
   cases+=1
 report=dict(passed=True,cases=cases,original_disk_sha256=manifest['sha256'],
  selectors=[dict(token=token,effective_low_index=index,target=0x9853+2*index) for token,index in selectors],
  all_initial_price_bytes=True,RHS_values=[0,1,127,128,255,256,65535],
  original_AssignValue_reader_factory_operator_and_store_executed=True,
  old_high_bit_preserved_even_for_price_suffix=True,operator_frame_and_captured_address_checked=True,
  one_target_store_checked=True,cargo_array_contents_compared=True,expression_top_and_SP_restored=True,
  generated_fixture_scripts_not_claimed_original_market_commands=True,
  complete_register_context_or_R_proved=False,all_operators_or_word_indices_exhausted=False,
  outside_array_index_explicitly_prepared=True,irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/CargoPriceSuffixAssignmentVerification.json').write_text(
  json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print('Полный AssignValue, суффикс цены:',cases,'профилей, bit7 сохранён общим семибитовым Store.',flush=True)


def main():
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_text('utf-8'))
 sources={e['slot']:(ROOT/(e['path']+'.sectors.bin')).read_bytes() for e in manifest['entries'] if e['slot'] in (4,5)}
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
 for entry in manifest['entries']:
  if entry['slot'] in sources:
   assert sources[entry['slot']]==disk[entry['offset']:entry['offset']+entry['allocated_length']]
 original=bytearray(65536);original[0x6000:]=sources[4];original[0xC000:0xC000+len(sources[5])]=sources[5]
 memory=original.copy();sim=Simulator(memory)
 initial=get_registers({'SP':0x7FF0,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5C,'IX':0xB000,'IY':0x5C3A,
  '^HL':0xB800,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 ops={'=':(0xC3D5,lambda x,y:int(x==y)),'*':(0xC3DF,lambda x,y:multiply(x,y)[0]),
 '+':(0xC488,lambda x,y:min(x+y,65535)),'-':(0xC491,lambda x,y:max(x-y,0)),
 '<':(0xC49C,lambda x,y:int(x<y)),'>':(0xC4A6,lambda x,y:int(x>y)),
 '[':(0xC4B1,lambda x,y:int(x<=y)),']':(0xC4BC,lambda x,y:int(x>=y)),
 '&':(0xC4C6,lambda x,y:x&y),'!':(0xC4CD,lambda x,y:x|y),':':(0xC4D4,lambda x,y:y)}
 fields={'c':(0x984E,0xC648,0xC652,'word'),'u':(0x984B,0xC65D,0xC669,'byte'),
 'J':(0x9851,0xC674,0xC680,'byte'),'g':(0x9852,0xC695,0xC6A5,'cargo'),
 'G':(0x9555,0xC695,0xC6A5,'market'),'o':(0x988E,0xC6CB,0xC6DB,'weight'),'i':(0x98F6,0xC6CB,0xC6DB,'weight')}
 count=0
 indirect_sites=(0xC0CE,0xC651,0xC668,0xC67F,0xC6A4,0xC6DA,0xC7E2,0xC848)
 indirect_targets={pc:set() for pc in indirect_sites}
 indirect_counts={pc:0 for pc in indirect_sites}
 def run_traced(start,stop):
  r=sim.registers
  r[24]=start
  for _ in range(100000):
   pc=r[24]
   if pc==stop:
    return
   assert not 0x735F<=pc<0x741E,('вход во второй список',hex(pc))
   if memory[pc]==0xE9:
    assert pc in indirect_targets,(hex(pc),'неучтённый JP (HL)')
    target=r[H]*256+r[L]
    assert not 0x735F<=target<0x741E,(pc,target)
    if pc==0xC0CE:
     assert target==invoke,(key,pc,target,invoke)
    elif pc in (0xC651,0xC668,0xC67F,0xC6A4,0xC6DA):
     assert target==operator,(key,pc,target,operator)
    indirect_targets[pc].add(target)
    indirect_counts[pc]+=1
   sim.run()
  raise AssertionError('Путь присваивания не достиг ожидаемой границы')
 for key,(field,invoke,store,kind) in fields.items():
  for old,right,(symbol,(operator,formula)) in product((0,1,127,128,255,256,32767,65535),(0,1,127,255,256,32767,65535),ops.items()):
   memory[:]=original
   for address in (0x7068,0x7026,0x7217,0x71B9,0x73D8,0x737D):memory[address]=0
   raw=old if kind=='word' else old&255
   if kind=='word':memory[field:field+2]=raw.to_bytes(2,'little')
   else:memory[field]=raw
   text=(key+symbol+str(right)).encode()+b'\x00';memory[0xB000:0xB000+len(text)]=text;memory[0x7FF0:0x7FF2]=bytes([255,63])
   left=raw if kind in ('word','byte','cargo') else raw&127 if kind=='market' else raw if raw<128 else raw^255
   sim.registers[:]=initial;r=sim.registers;run_traced(start=0xC09F,stop=operator)
   indexed=kind in ('cargo','market','weight');operator_sp=0x7FE8 if indexed else 0x7FEA
   assert (r[D]*256+r[E],r[B]*256+r[C],r[H]*256+r[L],r[SP],r[22]*256+r[23])==(left,right,operator,operator_sp,0xCA7B),(key,symbol,old,right,list(r))
   assert memory[operator_sp:operator_sp+2]==store.to_bytes(2,'little')
   if indexed:assert memory[operator_sp+2:operator_sp+4]==field.to_bytes(2,'little')
   post=operator_sp+(4 if indexed else 2)
   assert memory[post:post+2]==bytes([0xCF,0xC0]) and memory[post+2:post+4]==bytes([0,0xB8])
   assert memory[0xCA7B:0xCA81]==invoke.to_bytes(2,'little')+operator.to_bytes(2,'little')+right.to_bytes(2,'little')
   result=formula(left,right);stored=result if kind=='word' else result&255 if kind=='byte' else ((raw&128)|(127 if result>>8 else result&127)) if kind in ('cargo','market') else (result&255)^(255 if raw&128 else 0)
   run_traced(start=operator,stop=0xC00C)
   assert int.from_bytes(memory[field:field+(2 if kind=='word' else 1)],'little')==stored,(key,symbol,old,right,result,stored)
   assert r[22]*256+r[23]==0xB800 and r[SP]==0x7FF0 and r[20]*256+r[21]==0xFFFB
   assert r[8]*256+r[9]==0xB000+len(text)-1 and r[10:12]==initial[10:12] and r[16:18]==initial[16:18] and r[19]==initial[19] and r[18]==({'g':1,'G':3,'o':2,'i':2}.get(key,initial[18])), (key,symbol,old,right,list(r),list(initial))
   assert memory[0x7FF0:0x7FF2]==bytes([255,63])
   count+=1
 report=dict(passed=True,cases=count,method='complete_original_assignment_until_next_command',all_seven_writers=True,all_eleven_operators=True,
  calls_stubbed=False,operator_frame_checked=True,original_expression_top_restored=True,
  source_script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
  original_disk_sha256=manifest['sha256'],
  register_indirect_targets=[dict(pc=pc,targets=sorted(indirect_targets[pc]),executions=indirect_counts[pc])
   for pc in indirect_sites],every_executed_JP_HL_observed=True,
  AssignValue_target_equals_selected_Invoke=True,scalar_and_indexed_Invoke_target_equals_selected_Operator=True,
  secondary_list_entered_in_checked_profiles=False,all_possible_expression_sources_and_stack_aliases_exhausted=False,
  irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/AssignPipelineVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--cargo-suffix',action='store_true')
 args=parser.parse_args()
 check_cargo_suffix() if args.cargo_suffix else main()
