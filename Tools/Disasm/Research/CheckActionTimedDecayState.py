"""State07, полный декремент счётчика, деление байта и освобождение без временного стека."""
from collections import Counter
import json
from CheckIntro import ROOT
from CheckActionParameterActivation import RecordedBanks,flat_action
from CheckMusic import Simulator,get_registers
from CheckActionMissileConsume import dec_flags
from ReferenceActionClampVectorWords import logical_flags
from ReferenceControlsPointRespawn import refresh


def reference(initial, record, ix):
    # Только собственный префикс и реальное освобождение, общий F0F8 компонуется отдельно.
    wanted = list(initial)
    timer, value = record[17], record[16]
    carry = initial[1] & 1
    new_timer = (timer - 1) & 255
    operations = [(ix + 17, new_timer)]
    if new_timer == 0:
        wanted[1] = dec_flags(timer, carry)
        wanted[24], wanted[12] = 0x3FFF, initial[12] + 2
        m1, path = 10, 'expired_reuse'
        operations.extend(((ix + 1, 128), (ix, 0), (ix + 24, 255)))
    elif value == 0:
        wanted[0:2] = [0, 0x54]
        wanted[24] = 0xF0F8
        m1, path = 7, 'zero_unchanged'
    else:
        result = value >> 1
        wanted[0:2] = [result, logical_flags(result) | (value & 1)]
        wanted[24] = 0xF0F8
        m1, path = 12, 'halve'
        operations.append((ix + 16, result))
    wanted[15] = refresh(initial[15], m1)
    return wanted, operations, path


def main():
    flat=flat_action();banks=[bytearray([0xA0+i]*0x4000) for i in range(8)]
    banks[5],banks[2],banks[0]=bytearray(flat[0x4000:0x8000]),bytearray(flat[0x8000:0xC000]),bytearray(flat[0xC000:])
    memory=RecordedBanks(banks=banks,out7ffd=16);baseline=[bytearray(bank) for bank in banks]
    simulator=Simulator(memory);counts=Counter();cases=0
    for timer in range(256):
        for value in range(256):
            for carry in (0,1):
                memory.recording=False
                for page in (0,2,5):memory.banks[page][:]=baseline[page]
                ix=0xA100+64*(cases%26);stack=0xBFFE
                memory[ix+17],memory[ix+16]=timer,value;memory[stack],memory[stack+1]=255,63
                initial=get_registers({'PC':0xF66A,'SP':stack,'AF':0xA5FE|carry,'HL':0x1357,'DE':0x2468,'BC':0x369C,
                    '^AF':0xDEF0,'^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC,'IX':ix,'IY':0x5C3A},None,False)
                initial[14],initial[15],initial[26],initial[27]=cases&255,(cases*17)&255,cases&1,cases%3
                wanted,operations,path=reference(initial,{17:timer,16:value},ix)
                expected=[bytearray(bank) for bank in memory.banks];writes=[]
                for address,byte in operations:
                    bank=5 if address<0x8000 else 2 if address<0xC000 else 0
                    expected[bank][address&0x3FFF]=byte;writes.append((bank,address&0x3FFF,byte))
                simulator.registers[:]=initial;memory.writes=[];memory.recording=True
                for _ in range(30):
                    if simulator.registers[24]==wanted[24]:break
                    simulator.run()
                else:raise AssertionError(('нет выхода',timer,value,carry))
                memory.recording=False
                assert all(wanted[i]==simulator.registers[i] for i in (*range(25),26,27)),(timer,value,carry,[(i,wanted[i],simulator.registers[i]) for i in (*range(25),26,27) if wanted[i]!=simulator.registers[i]])
                assert memory.banks==expected and Counter(memory.writes)==Counter(writes)
                counts[path]+=1;cases+=1
    assert cases==131072
    result=dict(passed=True,total_cases=cases,outcomes=dict(counts),all_timer_value_and_input_carry_products=True,
        exact_registers_flags_r_sp=True,full_eight_bank_ram_and_write_multiplicity_compared=True,
        actual_mark_record_child_executed=True,additional_stack_bytes=0,common_tail_executed=False,
        boundaries=[0x3FFF,0xF0F8],assembly_executed=False,irq_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ActionTimedDecayStateVerification.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2))


def check_duration():
    """Полные повторные вызовы на маркере, ../../../Docs/ActionTimedDecayState.md#цикл-счётчика."""
    flat=flat_action()
    # Проверка исходных байтов декремента и хвостового освобождения по физическому ACTION.
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    from hashlib import sha256
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    entry=next(row for row in manifest['entries'] if row['slot']==17)
    source=disk[entry['offset']:entry['offset']+entry['length']]
    assert bytes(flat[0xF66A:0xF67F])==source[0x966A:0x967F]
    profiles=[];total=0;executed=set()
    for timer in range(256):
        banks=[bytearray([0xA0+i]*0x4000) for i in range(8)]
        for bank,start in ((5,0x4000),(2,0x8000),(0,0xC000)):
            banks[bank][:]=bytes(flat[start:start+0x4000])
        memory=RecordedBanks(banks=banks,out7ffd=16)
        ix=0xA100
        memory[ix],memory[ix+1],memory[ix+16],memory[ix+17],memory[ix+24]=0x34,0x80,0,timer,0
        cpu=Simulator(memory)
        duration=timer or 256
        # Повторное исполнение исходного обработчика без восстановления счётчика между вызовами.
        for call in range(1,duration+1):
            memory.recording=False
            memory[0xBFFE],memory[0xBFFF]=255,63
            initial=get_registers({'PC':0xF66A,'SP':0xBFFE,'IX':ix,'AF':0xA501},None,False)
            cpu.registers[:]=initial
            expected=[bytearray(bank) for bank in memory.banks]
            value=(timer-call)&255
            writes=[(2,(ix+17)&0x3FFF,value)]
            if call==duration:
                writes.extend(((2,(ix+1)&0x3FFF,0x80),(2,ix&0x3FFF,0),(2,(ix+24)&0x3FFF,255)))
            for bank,offset,byte in writes:expected[bank][offset]=byte
            memory.writes=[];memory.recording=True
            for _ in range(40):
                if cpu.registers[24]==0x3FFF:break
                pc=cpu.registers[24]
                assert 0xC000<=pc<0xFFFC
                assert bytes(memory[pc:pc+4])==source[pc-0x6000:pc-0x6000+4]
                executed.add(pc)
                cpu.run()
            else:raise AssertionError('Нет полного возврата State07')
            memory.recording=False
            assert memory.banks==expected and Counter(memory.writes)==Counter(writes)
            assert cpu.registers[12]==0xC000
            assert memory[ix+24]==(255 if call==duration else 0)
            total+=1
        profiles.append(dict(initial=timer,calls_until_release=duration))
    assert total==32896
    report=dict(passed=True,profiles=profiles,full_handler_calls=total,
        executed_original_instruction_positions=sorted(executed),
        original_disk_sha256=manifest['sha256'],all_initial_counter_values=True,
        full_banks_and_write_multiplicity_checked=True,full_external_returns=True,
        fixture_component_high=128,fixture_offset_scale_low=0,
        call_frames_and_registers_prepared_each_call=True,other_game_updates_executed=False,
        active_vector_branch_executed=False,full_register_contract_checked=False,
        assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ActionTimedDecayDurationVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Все 256 начальных счётчиков, 32896 полных вызовов, ноль освобождается на вызове 256')


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--duration',action='store_true')
    args=parser.parse_args()
    if args.duration:check_duration()
    else:main()
