"""Обратное преобразование подписи, все ненулевые символы и все исходные дискриминаторы."""
from pathlib import Path
import json,sys,random
from CheckPreviewFrame import FrameRefreshTrace
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,SP,PC
from CheckRowHighlight import make_context


def main():
    station,_,banks=make_context();m=bytearray(65536);m[0x4000:0x8000]=bytes(banks[5]);m[0x8000:0xC000]=bytes(banks[2]);m[0xC000:]=bytes(banks[0]);s=Simulator(m)
    initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0xB400,'BC':0xB000,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
    table=bytes(m);cases=words=numeric=markers=0;costs=set()
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    rows=[row for region in flow if region['name']=='Station' for row in region['instructions'] if 0xA191<=row['address']<0xA1CD]
    for row in rows:
        raw=bytes.fromhex(row['hex']);assert station[row['offset']:row['offset']+len(raw)]==raw
    def execute(text,records):
        nonlocal cases,words,numeric,markers
        expected=bytearray(records)
        for i,code in enumerate(text):
            old=records[2*i]
            if old==127 or old>=130:
                # Индекс удваивается в одном байте, перенос первого удвоения не доходит до H.
                offset=(2*((code-29)&255))&255;address=0x96AC+offset
                expected[2*i:2*i+2]=table[address:address+2];words+=1
            elif 128<=old<=129 and code in (ord('N'),ord('Y')):
                expected[2*i]=128 if code==ord('N') else 129;markers+=1
            else:expected[2*i]=(code-48)&255;numeric+=1
        n=len(text);m[0xB000:0xB001+n]=bytes(text)+bytes([0]);m[0xB3FF:0xB401+2*n]=bytes([0xA5])+bytes(records)+bytes([0x5A]);m[0x7FFE:0x8000]=bytes([255,63]);s.registers[:]=initial;r=s.registers;seed=cases&255;r[15]=seed;r[14]=seed^0xA5;r[26]=seed&1;r[27]=seed%3;r[PC]=0xA191;before=bytes(m);proof=FrameRefreshTrace(rows,seed)
        # Проверка только исходного преобразователя, синтетические буферы не исполняются как код.
        while r[PC]!=0x3FFF:
            assert 0xA191<=r[PC]<0xA1CD
            proof.before(m,r[PC],r[15]);s.run();proof.after(r[15])
        proof.finish(r[15])
        expected_m1=6+sum(21 if old<127 else 23 if old==127 else 25 if old>=130 else 26 if code==ord('Y') else 30 if code==ord('N') else 32 for code,old in zip(text,records[::2]))
        assert proof.m1==expected_m1
        costs.add(proof.m1)
        expected_memory=bytearray(before);expected_memory[0xB400:0xB400+2*n]=expected;expected_memory[0x7FFC:0x7FFE]=bytes((0x57,0x13))
        assert m==expected_memory
        assert r[14]==seed^0xA5 and r[26]==seed&1 and r[27]==seed%3
        assert m[0xB400:0xB400+2*n]==expected,(text,records,expected,m[0xB400:0xB400+2*n])
        assert m[0xB3FF]==0xA5 and m[0xB400+2*n]==0x5A and m[0xB000:0xB001+n]==bytes(text)+bytes([0])
        assert (r[6]*256+r[7],r[2]*256+r[3],r[4]*256+r[5],r[A],r[F],r[SP])==(0x1357,0xB000+n,0xB400+2*n,0,0x54,0x8000)
        assert r[8:12]==initial[8:12] and r[16:24]==initial[16:24];cases+=1
    # Проверка полного декартова произведения входного символа и прежнего типа записи.
    for code in range(1,256):
        for old in range(256):execute([code],[old,(code*73+old)&255])
    execute([],[]);rng=random.Random(0xA191)
    # Проверка неоднородных последовательностей и точного двухбайтового шага назначения.
    for length in range(1,65):
        for _ in range(4):execute([rng.randrange(1,256) for _ in range(length)],[rng.randrange(256) for _ in range(2*length)])
    report=dict(passed=True,each_original_instruction_R_checked=True,independent_per_record_M1_formula=True,M1_min=min(costs),M1_max=max(costs),initial_R_values=256,whole_64K_RAM_including_exact_stack_compared=True,synthetic_buffers_never_executed=True,cases=cases,all_nonzero_characters_and_old_discriminators=255*256,matrix_word_writes=words,numeric_byte_writes=numeric,ny_marker_writes=markers,
                low_byte_lookup_doubling_checked=True,old_second_byte_preserved_on_byte_writes=True,mixed_lengths_0_64=True,
                source_and_destination_guards_compared=True,all_return_registers_checked=True,
                irq_executed=False,native_execution=False,assembly_executed=False)
    (ROOT/'Tools/Disasm/Reports/ParseSettingsLabelVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
