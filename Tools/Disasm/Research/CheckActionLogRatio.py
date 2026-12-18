"""AE73, фактическая нормализация и две таблицы, знаки, особые нули и изменяемые JR."""
from collections import Counter
from hashlib import sha256
import json
from ClassifyControlsTextDisplay import ROOT
from CheckActionParameterActivation import flat_action
from CheckMusic import Simulator,get_registers,PC,SP
from CheckMusicGateTicks import Memory
from ReferenceControlsPointRespawn import refresh
from ReferenceActionLogRatio import LOG,EXP,evaluate,normalize
from CheckStationFlightCycle import DISK,ENTRIES


def original_layout(memory):
    reports=ROOT/'Tools/Disasm/Reports'
    flow=json.loads((reports/'ControlFlow.json').read_bytes())
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(DISK).hexdigest()==manifest['sha256']
    body={}
    callers=[]
    for region in flow:
        for row in region['instructions']:
            pc=row['address']
            if region['name']=='Action' and 0xAE73<=pc<0xAF43:
                body[pc]=row
            elif row['operation']=='CALL #AE73':
                callers.append((region['name'],pc,row))
    assert len(body)==138
    expected_callers={'Action':{0xADD2,0xADF8,0xAE33,0xE2C7,0xE2DB,0xE2F9},
                      'Voxel':{0xFA06,0xFA28}}
    assert {(region,pc) for region,pc,_ in callers}=={
        (region,pc) for region,pcs in expected_callers.items() for pc in pcs}
    for row in [*body.values(),*(row for _,_,row in callers)]:
        raw=bytes.fromhex(row['hex'])
        offset=ENTRIES[row['slot']]['offset']+row['offset']
        assert DISK[offset:offset+len(raw)]==raw
    assert all(memory[pc:pc+len(raw)]==list(raw)
               for pc,row in body.items() if (raw:=bytes.fromhex(row['hex'])))
    assert [body[pc]['hex'] for pc in (0xAF10,0xAF13,0xAF2B,0xAF2E)]==[
        '3214af','20fe','322faf','20fe']
    registry=json.loads((reports/'ModifiedCode.json').read_bytes())
    writers={(row['writer'],row['target'],row['size'],row['target_bank']) for row in registry
             if row['target_slot']==17 and 0xAE73<=row['target']<0xAF43}
    assert writers=={(0xAF10,0xAF14,1,2),(0xAF2B,0xAF2F,1,2)}
    return body,dict(instructions=len(body),disk_sha256=manifest['sha256'],
                     code_sha256=sha256(bytes(memory[0xAE73:0xAF43])).hexdigest(),
                     callers={region:sorted(pcs) for region,pcs in expected_callers.items()},
                     modified_operands=[dict(writer=writer,target=target,bank=bank)
                                        for writer,target,_,bank in sorted(writers)])


def main():
    baseline=flat_action()
    body,layout=original_layout(baseline)
    baseline[0x9100:0x9200]=[v&255 for v in LOG];baseline[0x9200:0x9300]=[v>>8 for v in LOG];baseline[0x9300:0x9400]=EXP
    memory=Memory(baseline);simulator=Simulator(memory);counts=Counter();touched=set()
    refresh_profiles={};initial_refresh=set()
    def check(numerator,denominator):
        nonlocal touched
        memory.recording=False
        for address in touched:memory[address]=baseline[address]
        memory[0xBFFE:0xC000]=[255,63];serial=counts.total()
        initial=get_registers({'AF':serial&65535,'HL':numerator,'DE':denominator,'BC':0x369C,
            '^AF':(serial*73)&65535,'^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC,'IX':0xABCD,'IY':0x5C3A,
            'SP':0xBFFE,'PC':0xAE73},None,False)
        initial[14],initial[15],initial[26],initial[27]=serial&255,serial&255,serial&1,serial%3
        wanted=list(initial);reference=evaluate(numerator,denominator);expected=list(memory)
        for address,value in reference['writes']:expected[address]=value
        for position,key in ((6,'hl'),(4,'de'),(2,'bc')):
            value=reference[key];wanted[position:position+2]=[value>>8,value&255]
        wanted[0:2]=reference['af'];wanted[16:18]=reference['alternate_af']
        wanted[SP],wanted[PC],wanted[15]=0xC000,0x3FFF,refresh(initial[15],reference['refresh_m1'])
        initial_refresh.add(initial[15])
        negative=bool(numerator&32768)
        ds=normalize(denominator)[1]
        ns=normalize((-numerator)&65535 if negative else numerator)[1]
        exponent=reference['bc']>>8 if reference['writes'] else None
        profile=(ds,ns,negative,reference['path'],exponent)
        simulator.registers[:]=initial;memory.writes=[];memory.recording=True
        if profile in refresh_profiles:
            simulator.run(0xAE73,0x3FFF)
        else:
            m1=0
            registers=simulator.registers
            for _ in range(160):
                pc=registers[PC]
                if pc==0x3FFF:
                    break
                raw=bytes.fromhex(body[pc]['hex'])
                assert memory[pc]==raw[0] and raw[:2] not in (b'\xED\x4F',b'\xED\x5F')
                if raw[0] in (0xCB,0xED,0xDD,0xFD):
                    assert memory[pc+1]==raw[1] and raw[1] not in (0xCB,0xED,0xDD,0xFD)
                    m1+=2
                else:
                    m1+=1
                simulator.run()
                assert registers[15]==refresh(initial[15],m1)
            else:
                raise AssertionError(('Возврат AE73 не достигнут',numerator,denominator))
            assert m1==reference['refresh_m1']
            refresh_profiles[profile]=dict(numerator=numerator,denominator=denominator,numerator_shifts=ns,
                                          denominator_shifts=ds,negative_numerator=negative,path=reference['path'],
                                          exponent=exponent,M1=m1)
        memory.recording=False
        compared=(*range(13),14,15,*range(16,24),PC,26,27)
        assert all(wanted[i]==simulator.registers[i] for i in compared),(numerator,denominator,reference,
            [(i,wanted[i],simulator.registers[i]) for i in compared if wanted[i]!=simulator.registers[i]])
        assert memory==expected and memory.writes==reference['writes'],(numerator,denominator,memory.writes,reference['writes'])
        touched={a for a,_ in memory.writes};counts[reference['path']]+=1
    # Проверка каждого слова числителя и знаменателя по независимым сечениям.
    for word in range(65536):check(word,256);check(511,word)
    # Проверка обоих знаков, крайних аргументов и нулей во всех парах выбранных границ.
    edges=(0,1,2,127,128,255,256,257,511,512,32767,32768,32769,65534,65535)
    for numerator in edges:
        for denominator in edges:check(numerator,denominator)
    # Проверка каждой мантиссы в каждом восьмибитовом диапазоне нормализации и при нескольких знаковых числителях.
    for index in range(256):
        for shift in range(8):
            for numerator in (0,1,127,128,511,32767,32768,65535):check(numerator,(index<<shift)&65535)
    assert initial_refresh==set(range(256))
    assert {row['exponent'] for row in refresh_profiles.values() if row['exponent'] is not None}==set(range(16))
    report=dict(passed=True,total_cases=counts.total(),paths=dict(counts),
        method='independent_normalized_table_formula_and_shift_oracle',
        exact_registers_flags_refresh_sp=True,every_ram_byte_and_write_checked=True,
        actual_tables_from_verified_integer_generator_formulas=True,all_numerator_words=True,all_denominator_words=True,
        original_zero_and_negative_denominator_behavior_preserved=True,self_modifying_shift_displacements_checked=True,
        original_layout=layout,initial_R_codes_covered=len(initial_refresh),
        stepwise_refresh_profiles=list(refresh_profiles.values()),
        maximum_additional_stack_bytes=0,all_joint_inputs_exhausted=False,
        assembly_executed=False,irq_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ActionLogRatioVerification.json').write_bytes((json.dumps(report,indent=2)+'\n').encode('utf-8'))
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
