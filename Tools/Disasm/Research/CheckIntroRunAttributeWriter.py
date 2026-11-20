"""Исполнение реально созданного писателя, отдельно от HALT и обработчика ROM.

Документация: ../../../Docs/IntroPresentAttributes.md#точный-договор-исполняемого-писателя
"""
import json

from CheckIntro import ROOT,original_memory,execute,Simulator
from CheckActionParameterActivation import RecordedBanks
from PackedRefreshTrace import PackedRefreshTrace
from skoolkit.simutils import get_registers,H,L,PC,SP,R,I,IFF,IM,T


def main():
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'))
    core=[row for region in flow if region['name']=='Intro' for row in region['instructions']
          if 0x68A4<=row['address']<0x68A9 or 0x6929<=row['address']<0x692D]
    cases=0
    origins=(0x40,0x58,0x60,0x68,0x78,0x80,0xC0,0xF8)
    for origin in origins:
        generated=original_memory()
        # Исполнение подлинного построителя только до завершения генерации 128 байтов.
        execute(generated,{'PC':0x692D,'IX':origin},stop=0x694C)
        rows=list(core);code=[];targets=[]
        for row in range(8):
            for column in range(4):
                target=(((origin+row)&255)<<8)|((origin+2*column)&255)
                address=0x68A9+16*row+4*column;targets.append(target)
                rows.extend((dict(address=address,hex='e1'),
                             dict(address=address+1,hex=bytes((0x22,target&255,target>>8)).hex())))
                code.extend((0xE1,0x22,target&255,target>>8))
        assert generated[0x68A9:0x6929]==code
        base=[bytearray([0xA0+k]*16384) for k in range(8)]
        for bank,start in ((5,0x4000),(2,0x8000),(1,0xC000)):
            base[bank][:]=bytes(generated[start:start+16384])
        sources=(0x7400,0xBFE0) if origin==0x80 else (0x7400,)
        for source in sources:
            for flags in range(256):
                memory=RecordedBanks(banks=[bank.copy() for bank in base],out7ffd=0x11)
                stack=(0x5FFE,0xB0FE)[flags&1]
                data=[(i*37+flags*73)&255 for i in range(64)]
                for i,value in enumerate(data):memory[source+i]=value
                memory[stack],memory[stack+1]=255,63
                expected=[bank.copy() for bank in memory.banks];writes=[]
                def put(address,value):
                    bank=5 if address<0x8000 else 2 if address<0xC000 else 1
                    expected[bank][address&0x3FFF]=value;writes.append((bank,address&0x3FFF,value))
                put(0x692A,stack&255);put(0x692B,stack>>8)
                for i,target in enumerate(targets):put(target,data[2*i]);put(target+1,data[2*i+1])
                initial=get_registers({'PC':0x68A4,'SP':stack,'HL':source,'DE':0x2468,'BC':0x369C,
                    'AF':(((flags*19)&255)<<8)|flags,'IX':0x47AD,'IY':0x58BE,
                    '^HL':0x69CF,'^DE':0x7AD0,'^BC':0x8BE1,'^AF':0x9CF2},None,False)
                initial[R],initial[I],initial[IFF],initial[IM]=flags,flags^0xA5,flags&1,flags%3
                simulator=Simulator(memory);simulator.registers[:]=initial;r=simulator.registers
                trace=PackedRefreshTrace(rows,initial[R]);trace.instructions[0x6929]=bytes((0x31,stack&255,stack>>8))
                memory.writes=[];memory.recording=True
                for _ in range(69):
                    if r[PC]==0x3FFF:break
                    trace.before(memory,r[PC],r[R]);simulator.run();trace.after(r[R])
                else:raise AssertionError(('нет возврата',origin,flags))
                memory.recording=False;trace.finish(r[R])
                wanted=initial.copy();wanted[H],wanted[L]=data[-1],data[-2]
                wanted[PC],wanted[SP]=0x3FFF,stack+2
                assert all(r[k]==wanted[k] for k in range(len(r)) if k not in (R,T)),(origin,flags)
                assert trace.m1==69 and trace.steps==68 and memory.banks==expected
                assert memory.writes==writes and memory.o7ffd==0x11
                cases+=1
    report=dict(passed=True,profiles=cases,generated_origin_values=list(origins),
        all_initial_AF_R_values_separately=True,joint_inputs_exhausted=False,
        actual_code_generator_executed=True,generated_word_writes=32,
        source_crosses_fixed_and_selected_bank=True,CPU_stack_locations=2,CPU_stack_writes=0,
        all_physical_RAM_compared=True,exact_CPU_write_order_address_and_value_checked=True,
        all_registers_except_time_checked=True,every_instruction_and_R_step_checked=True,
        M1_per_call=69,stepped_instructions_per_call=68,
        irq_executed=False,native_execution=False,assembly_executed=False)
    (ROOT/'Tools/Disasm/Reports/IntroRunAttributeWriterVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
