"""Полный RenderLookupTexture до входа продолжения, обе настоящие сгенерированные цепочки."""
from collections import Counter
import json
from CheckIntro import ROOT,original_memory,execute
from CheckActionParameterActivation import RecordedBanks
from CheckMusic import Simulator,get_registers,PC,SP
from PackedRefreshTrace import PackedRefreshTrace
from skoolkit.simutils import I,R,IFF,IM,T


def main():
    flat=original_memory();generated=original_memory()
    execute(generated,{'PC':0x6C9C},stop=0x6CF9)
    sum_chain=flat[0x6D7E:0x6D8D]*256;sum_chain[-2]=0xC9
    assert generated[0x9900:0xA800]==sum_chain
    copy_chain=[]
    for row in range(38):
        for col in range(8):copy_chain.extend((0xE1,0x22,2*col,0xC0+row))
    copy_chain.extend((0xC3,0xBC,0x6B))
    assert generated[0xA800:0xACC3]==copy_chain
    flat[0x9900:0xA800]=sum_chain;flat[0xA800:0xACC3]=copy_chain
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'))
    rows=[row for region in flow if region['name']=='Intro' for row in region['instructions']
          if 0x6B9C<=row['address']<0x6BBC]
    template=[row for region in flow if region['name']=='IntroTemplates' for row in region['instructions']
              if 0x6D7E<=row['address']<0x6D8D]
    assert len(template)==15 and all(len(bytes.fromhex(row['hex']))==1 for row in template)
    for copy in range(256):
        for row in template:
            address=0x9900+15*copy+row['address']-0x6D7E
            rows.append(dict(address=address,hex='c9' if address==0xA7FE else row['hex']))
    for row in range(38):
        for col in range(8):
            address=0xA800+32*row+4*col
            rows.extend((dict(address=address,hex='e1'),
                         dict(address=address+1,hex=bytes((0x22,2*col,0xC0+row)).hex())))
    rows.append(dict(address=0xACC0,hex='c3bc6b'))
    base=[bytearray([0xA0+i]*0x4000) for i in range(8)]
    base[5],base[2],base[1]=bytearray(flat[0x4000:0x8000]),bytearray(flat[0x8000:0xC000]),bytearray(flat[0xC000:])
    memory=RecordedBanks(banks=[bytearray(b) for b in base],out7ffd=17)
    simulator=Simulator(memory);cases=0
    for phase in range(256):
        for stack in (0xBFFE,0x5FFE,0x8FFE):
            memory.recording=False
            for bank in (1,2,5):memory.banks[bank][:]=base[bank]
            phases=(phase,(phase*73+19)&255,(phase*37+11)&255,(phase*109+7)&255)
            for address,value in zip((0x6BA2,0x6BA6,0x6BA9,0x6BAC),phases):memory[address]=value
            pointer=0xF000+16*(39+phase%33)
            memory[0x6BB2],memory[0x6BB3]=pointer&255,pointer>>8
            memory[stack],memory[stack+1]=255,63
            tables=[]
            # Создание независимых фазовых таблиц, включая переполнение байтовой суммы.
            for page in range(0x94,0x99):
                table=[(index*37+phase*53+page*11)&255 for index in range(256)]
                tables.append(table)
                memory.banks[2][(page-0x80)*256:(page-0x7F)*256]=bytes(table)
            for index in range(608):memory[pointer+index]=(index*73+phase*19)&255
            initial=get_registers({'AF':((phase*73)&255)*256+phase,'HL':0x1234,
                'DE':0x2468,'BC':0x3600+((phase*19)&255),'IX':0xABCD,'IY':0x5C3A,
                '^HL':0xFEDC,'^DE':0xBA98,'^BC':0x7654,'^AF':0x3210,
                'SP':stack,'PC':0x6B9C},None,False)
            initial[I],initial[R],initial[IFF],initial[IM]=phase,phase,phase&1,phase%3
            expected=[bytearray(b) for b in memory.banks];writes=[]

            def put(address,value):
                bank=5 if address<0x8000 else 2 if address<0xC000 else 1
                expected[bank][address&0x3FFF]=value
                writes.append((bank,address&0x3FFF,value))

            put(stack-1,0x6B);put(stack-2,0xB1)
            # Расчёт 256 сумм, индексы всех четырёх таблиц оборачиваются без переноса страницы.
            for index in range(256):
                values=[tables[n][(phases[n]+index)&255] for n in range(4)]
                total=sum(values)&255;value=tables[4][total]
                put(0x9300+index,value)
            carry=((sum(values[1:])&255)+values[0])>255
            final_f=(phase&0xA8)|(0x40 if phase==0 else 0)|(0x10 if phase&15==0 else 0)|(4 if phase==0x80 else 0)|carry
            put(0x6BBD,stack&255);put(0x6BBE,stack>>8)
            # Перенос 304 слов через POP, по восемь слов в начало каждой из 38 страниц.
            for row in range(38):
                for col in range(16):put(0xC000+256*row+col,memory[pointer+16*row+col])
            final_word=memory[pointer+606]+256*memory[pointer+607]
            wanted=list(initial)
            wanted[0:8]=[value,final_f,0x98,total,0x93,0xFF,final_word>>8,final_word&255]
            wanted[18:24]=[0x95,phases[1],0x97,phases[3],0x96,phases[2]]
            wanted[SP],wanted[PC]=pointer+608,0x6BBC
            wanted[R]=(initial[R]&128)|((initial[R]+4461)&127)
            simulator.registers[:]=initial;memory.writes=[];memory.recording=True
            trace=PackedRefreshTrace(rows,initial[R]);r=simulator.registers
            # Проверка четырёх фаз и выбранной строки по независимым входным данным.
            for address,opcode,high,low in ((0x6BA1,0x21,0x94,phases[0]),
                (0x6BA5,0x01,0x95,phases[1]),(0x6BA8,0x21,0x96,phases[2]),
                (0x6BAB,0x11,0x97,phases[3]),(0x6BB1,0x21,pointer>>8,pointer&255)):
                trace.instructions[address]=bytes((opcode,low,high))
            for _ in range(4461):
                if r[PC]==0x6BBC:break
                trace.before(memory,r[PC],r[R]);simulator.run();trace.after(r[R])
            else:raise AssertionError(('нет перехода к продолжению',phase,stack))
            memory.recording=False;trace.finish(r[R])
            assert trace.m1==4461 and trace.steps==4460
            # Проверка временного SP на входе продолжения, CPU SP здесь ещё не восстановлен.
            compared=tuple(i for i in range(len(wanted)) if i!=T)
            assert all(wanted[i]==simulator.registers[i] for i in compared),(phase,hex(stack),
                [(i,wanted[i],simulator.registers[i]) for i in compared if wanted[i]!=simulator.registers[i]])
            assert all(a==b for a,b in zip(expected,memory.banks)),(phase,hex(stack),'RAM')
            assert Counter(writes)==Counter(memory.writes),(phase,hex(stack),'writes')
            # CALL модели присваивает младший байт раньше старшего, это не трасса аппаратных циклов стека.
            assert Counter(memory.writes[:2])==Counter(writes[:2])
            assert memory.writes[2:]==writes[2:] and len(writes)==868,(phase,hex(stack),'data write order')
            cases+=1
    report=dict(passed=True,total_cases=cases,all_four_phase_low_bytes_covered=True,
        cpu_stack_locations=3,actual_generated_chains_executed=True,
        sum_chain_bytes=3840,transfer_chain_bytes=1219,lookup_bytes_written=256,
        transferred_bytes=608,destination_pages=38,stop_PC=0x6BBC,
        cpu_SP_restored_at_stop=False,all_registers_except_time_checked=True,
        all_initial_R_values=True,every_instruction_and_R_step_checked=True,
        M1_per_entry=4461,stepped_instructions_per_entry=4460,
        CPU_writes_per_entry=868,exact_data_and_operand_write_order_checked=True,
        CALL_return_word_address_value_and_multiplicity_checked=True,
        CALL_return_byte_bus_order_proved=False,
        all_physical_ram_bytes_proved=True,write_multiplicity_proved=True,
        independent_numeric_oracle=True,all_phase_combinations_exhausted=False,
        continuation_and_IRQ_executed=False,native_execution=False,assembly_executed=False,timing_proved=False)
    (ROOT/'Tools/Disasm/Reports/IntroLookupTransferVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
