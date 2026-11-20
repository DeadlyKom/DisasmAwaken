"""DE специальных выходов CaseT_L и CaseL_B, настоящие производители и внешний кадр.

Документация: ../../../Docs/PreviewClippedFaceStream.md#de-двух-специальных-выходов
"""
import collections,json,random
from CheckPreviewClipCaseSemantics import ROOT,Simulator,get_registers,payload,expected
from CheckClipGeometry import classify
from PreviewClippedFaceOracle import special_segment_de


def main():
 raw=payload(6);m=bytearray(65536);m[0xC000:0xC000+len(raw)]=raw;s=Simulator(m)
 initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 decisions={(c['first'],c['second']):c for c in json.loads((ROOT/'Tools/Disasm/Reports/PreviewClipDecisionPaths.json').read_bytes())['cases']}
 prefixes={0xE497:'cde8e5cd26e6cde0e7fa5de8',0xE2C1:'cd26e6cd07e6cd08e8fa5de8'}
 # Проверка порядка производителей, сравнения и прямого JP M к снятию внешнего кадра по оригинальным байтам.
 for entry,hex_code in prefixes.items():
  code=bytes.fromhex(hex_code);assert raw[entry-0xC000:entry-0xC000+len(code)]==code
 cases=0;by_entry=collections.Counter();seeds=set();rng=random.Random(0xE497)
 for profile in ((15,23,16,24),(127,95,128,96),(255,255,256,256)):
  max_col,max_row,_,_=profile;m[0x7FFE:0x8000]=b'\xff\x3f';s.registers[:]=initial
  s.registers[6:8]=[max_row,max_col];s.registers[4:6]=[0,0];s.run(start=0xE011,stop=0x3FFF)
  for entry,pair in ((0xE497,(8,2)),(0xE2C1,(2,4))):
   fixtures=[]
   for n in range(768):
    inside_col=rng.randrange(max_col+1);inside_row=rng.randrange(max_row+1)
    if entry==0xE497:a,b=(inside_col,-rng.randrange(1,513)),(-rng.randrange(1,513),inside_row)
    else:a,b=(-rng.randrange(1,513),inside_row),(inside_col,max_row+rng.randrange(1,513))
    fixtures.append((a,b))
   for a,b in fixtures:
    assert (classify(a,profile),classify(b,profile))==pair
    decision=decisions[pair];assert decision['entry']==entry
    points,seen,exit,path_index=expected(decision,a,b,cases&255,1,profile)
    if exit!='special':continue
    assert not points and not decision['paths'][path_index]['actions']
    def packed(point,code):return b''.join((v&65535).to_bytes(2,'little') for v in point)+bytes((((~code&15)<<4)|code,))
    m[0xC22C:0xC231]=packed(a,pair[0]);m[0xC23C:0xC241]=packed(b,pair[1]);m[0xC24F]=cases&255
    m[0x7FFE:0x8000]=b'\xff\x3f';s.registers[:]=initial;r=s.registers
    seed=cases&255;r[15]=seed;r[14]=seed^0xA5;r[26]=seed&1;r[27]=seed%3
    r[4:6]=[seed,seed^0xFF];r[16:18]=[seed^0x69,seed^0xCF];before=r.copy()
    # Проверка конечного DE и сохранения альтернативного контекста через настоящий EAB6, без подмены арифметики.
    s.run(start=0xEAB6,stop=0x3FFF)
    assert r[4]*256+r[5]==special_segment_de(entry,a,b,profile),(entry,a,b,r[4:6])
    assert r[16:24]==before[16:24] and r[10:12]==before[10:12]
    assert (r[0],r[1],r[2]*256+r[3],r[6]*256+r[7],r[12])==(0xEB,0xA9,0xEA,0xEBF2,0x8000)
    assert (r[14],r[26],r[27])==(before[14],before[26],before[27])
    assert m[0xC22B]==0 and m[0xC24F]==seen and m[0xC250]==1
    seeds.add(seed);by_entry[hex(entry)]+=1;cases+=1
 assert seeds==set(range(256)) and len(by_entry)==2
 report=dict(passed=True,cases=cases,entries=dict(by_entry),profiles=[[15,23,16,24],[127,95,128,96],[255,255,256,256]],
  original_dominating_call_and_jump_bytes_checked=True,real_eab6_products_and_unwind=True,
  exact_special_DE_AF_BC_HL_SP_and_preserved_alternates=True,varied_initial_AF_shadow_and_DE=True,
  all_initial_R_values_distributed_across_cases=True,R_full_oracle=False,
  other_case_entries_or_intersection_paths_not_claimed=True,assembly_executed=False,native_execution=False,irq_executed=False)
 (ROOT/'Tools/Disasm/Reports/PreviewClipRejectRegistersVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
