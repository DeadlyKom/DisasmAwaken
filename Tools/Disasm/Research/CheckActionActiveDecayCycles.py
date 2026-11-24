"""Последовательные полные State07 с активным общим хвостом.

Документация: ../../../Docs/ActionTimedDecayState.md#активный-вычислитель-в-повторных-вызовах
"""
from collections import Counter
from hashlib import sha256
import json

from CheckActionTimedOffsetsComposition import (
    ROOT, RecordedBanks, flat_action, decay_reference, prepare_reference,
    vector_reference, Simulator, get_registers, PortTrace)


def main():
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    entry=next(row for row in manifest['entries'] if row['slot']==17)
    source=disk[entry['offset']:entry['offset']+entry['length']]
    assert source==(ROOT/'Tools/Disasm/Extracted/Active/17_ACTION.C.bin').read_bytes()
    flat=flat_action()
    assert bytes(flat[0xC000:])==source[0x6000:]
    profiles=[];calls=0;active_calls=0
    # Последовательные вызовы сохраняют поля, изменяемые операнды и остатки стека предыдущего вызова.
    for timer in (0,1,18,255):
        for cls in (3,20):
            for scale in (0,1,2,255):
                banks=[bytearray([0xA0+i]*0x4000) for i in range(8)]
                for bank,start in ((5,0x4000),(2,0x8000),(0,0xC000)):
                    banks[bank][:]=bytes(flat[start:start+0x4000])
                memory=RecordedBanks(banks=banks,out7ffd=16)
                ix=0xA100
                fields={1:127,7:3,8:5,9:9,10:7,15:3,16:scale,
                        17:timer,18:cls,24:0,36:128}
                for offset,value in fields.items():memory[ix+offset]=value
                cpu=Simulator(memory)
                duration=timer or 256
                for call in range(1,duration+1):
                    memory.recording=False
                    memory[0xBFFE],memory[0xBFFF]=255,63
                    initial=get_registers({'PC':0xF66A,'SP':0xBFFE,'IX':ix,
                        'AF':0xA501,'HL':0x1357,'DE':0x2468,'BC':0x369C,
                        '^AF':0xDEF0,'^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC,'IY':0x5C3A},None,False)
                    record={offset:memory[ix+offset] for offset in range(64)}
                    expected=[bytearray(bank) for bank in memory.banks]
                    writes=[]
                    def apply(updates,update_record=False):
                        for address,value in updates:
                            bank=5 if address<0x8000 else 2 if address<0xC000 else 0
                            expected[bank][address&0x3FFF]=value
                            writes.append((bank,address&0x3FFF,value))
                            if update_record and ix<=address<ix+64:record[address-ix]=value
                    # Независимая композиция трёх уже проверенных числовых договоров.
                    wanted,updates,_=decay_reference(initial,record,ix)
                    apply(updates,True)
                    if call<duration:
                        assert wanted[24]==0xF0F8
                        wanted,updates,_=prepare_reference(wanted,ix,record)
                        apply(updates)
                        assert wanted[24]==0x6D06
                        result=vector_reference(RecordedBanks(banks=expected,out7ffd=16),wanted,
                            (record[7],(record[8]+128)&255,record[9]),0x3FFF)
                        wanted=result['registers'];apply(result['writes']);active_calls+=1
                    else:assert wanted[24]==0x3FFF
                    cpu.registers[:]=initial
                    trace=PortTrace(cpu);cpu.set_tracer(trace)
                    memory.writes=[];memory.recording=True
                    for _ in range(2000):
                        if cpu.registers[24]==0x3FFF:break
                        cpu.run()
                    else:raise AssertionError('Нет внешнего возврата State07')
                    memory.recording=False
                    assert all(cpu.registers[i]==wanted[i] for i in (*range(25),26,27))
                    assert memory.banks==expected and Counter(memory.writes)==Counter(writes)
                    assert not trace.writes and memory.o7ffd==16
                    assert memory[ix+17]==(timer-call)&255
                    assert memory[ix+24]==(255 if call==duration else 0)
                    calls+=1
                profiles.append(dict(timer=timer,class_code=cls,initial_scale=scale,
                    calls=duration,final_scale=memory[ix+16],final_high_scale=memory[ix+36]))
    assert len(profiles)==32 and calls==4240 and active_calls==4208
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],profiles=profiles,
        full_calls=calls,active_vector_calls=active_calls,full_registers_including_R=True,
        all_eight_banks_and_write_multiplicity=True,all_returns_and_no_OUT_checked=True,
        RAM_not_restored_between_calls=True,input_registers_and_external_frame_prepared_each_call=True,
        timer_samples=[0,1,18,255],all_joint_inputs_exhausted=False,
        ordinary_record_update_and_dispatcher_executed=False,IRQ_executed=False,
        assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ActionActiveDecayCyclesVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('32 последовательности, 4240 полных вызовов, 4208 активных вычислительных хвостов')


if __name__=='__main__':main()
