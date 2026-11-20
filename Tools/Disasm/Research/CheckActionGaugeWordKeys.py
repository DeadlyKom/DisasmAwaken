"""Полный домен слова для обоих входов, семи ограничений увеличения и всех пар запрет/опкод."""
from collections import Counter
import json,random,sys
from hashlib import sha256
from CheckIntro import ROOT
from CheckActionParameterActivation import RecordedBanks,flat_action
from CheckMusic import Simulator,get_registers
from ReferenceActionGaugeWordKeys import evaluate


def profiles():
    for entry in (0x7680,0x76A3):
        for request in range(256):
            for opcode in range(256):yield entry,request,opcode,0x1357,0x88,'all_request_opcode_pairs'
    for word in range(65536):
        yield 0x76A3,0,58,word,0x88,'all_decrement_words'
        for limit in (0,1,0x88,0x7FFF,0x8000,0xFFFE,0xFFFF):yield 0x7680,0,58,word,limit,'all_increment_words_seven_limits'
    for limit in range(65536):yield 0x7680,0,58,(limit*73)&65535,limit,'all_limit_words'
    randomizer=random.Random(0x7680)
    for _ in range(8192):yield (0x7680,0x76A3)[randomizer.randrange(2)],randomizer.randrange(256),randomizer.randrange(256),randomizer.randrange(65536),randomizer.randrange(65536),'mixed_inputs'


def main():
    flat=flat_action();banks=[bytearray([0xA0+i]*0x4000) for i in range(8)]
    banks[5],banks[2],banks[0]=bytearray(flat[0x4000:0x8000]),bytearray(flat[0x8000:0xC000]),bytearray(flat[0xC000:])
    memory=RecordedBanks(banks=banks,out7ffd=16);baseline=[bytearray(b) for b in memory.banks]
    simulator=Simulator(memory);counts=Counter();by_entry=Counter();paths=Counter();touched=set();costs=set()
    for entry,request,opcode,word,limit,kind in profiles():
        serial=counts.total();memory.recording=False
        for bank,offset in touched:memory.banks[bank][offset]=baseline[bank][offset]
        stack=0xBFFE;old=serial&63;memory.out7ffd(old)
        setup={0x6F59:request,0x6E72:opcode,0xA78F:word&255,0xA790:word>>8,0x7693:limit&255,0x7694:limit>>8,
            0x669F:(serial*73)&255,stack:255,stack+1:63}
        for address,value in setup.items():memory[address]=value
        touched={(5 if a<0x8000 else 2,a&0x3FFF) for a in setup}
        initial=get_registers({'AF':(serial*73)&65535,'HL':0x1357,'DE':0x2468,'BC':0x369C,
            '^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC,'^AF':0xDEF0,'IX':0xABCD,'IY':0x5C3A,'SP':stack,'PC':entry},None,False)
        initial[14],initial[15],initial[26],initial[27]=serial&255,serial&255,serial&1,serial%3
        local=evaluate(initial,entry,request,opcode,word,limit);wanted=local['registers'];writes=[];expected={}
        for address,value in local['writes']:
            bank=5 if address<0x8000 else 2;offset=address&0x3FFF;writes.append((bank,offset,value));expected[bank,offset]=value
        simulator.registers[:]=initial;memory.writes=[];memory.recording=True
        simulator.run(start=entry,stop=0x3FFF);memory.recording=False
        assert wanted[:25]==simulator.registers[:25] and wanted[26:28]==simulator.registers[26:28],(hex(entry),request,opcode,word,limit,
            [(i,wanted[i],simulator.registers[i]) for i in (*range(25),26,27) if wanted[i]!=simulator.registers[i]])
        assert Counter(writes)==Counter(memory.writes) and memory.o7ffd==old,(serial,'writes_or_page')
        assert all(memory.banks[b][o]==value for (b,o),value in expected.items()),(serial,'RAM')
        counts[kind]+=1;by_entry[hex(entry)]+=1;paths[hex(entry)+'_'+local['reason']]+=1;costs.add(local['refresh_m1'])
        if counts.total()%131072==0:print(str(counts.total())+' cases passed',flush=True)
    for address,value in setup.items():baseline[5 if address<0x8000 else 2][address&0x3FFF]=value
    for (bank,offset),value in expected.items():baseline[bank][offset]=value
    assert all(a==b for a,b in zip(baseline,memory.banks))
    report=dict(passed=True,total_cases=counts.total(),cases_by_kind=dict(counts),cases_by_entry=dict(by_entry),paths=dict(paths),
        all_request_opcode_pairs_both_entries=True,all_decrement_words=True,all_increment_words_at_seven_limits=True,all_limit_words=True,
        exact_registers_including_R=True,all_physical_ram_bytes_proved=True,write_multiplicity_proved=True,no_cpu_stack_writes=True,
        increment_uses_sign_of_wrapped_difference=True,increment_ADD_keeps_SBC_sign_Z_and_PV=True,
        decrement_checks_low_bit4_for_negative_word=True,original_wraps_preserved=True,
        observed_m1=sorted(costs),complete_word_limit_product_exhausted=False,
        assembly_executed=False,irq_executed=False,native_execution=False,timing_proved=False)
    assert counts.total()==729088
    (ROOT/'Tools/Disasm/Reports/ActionGaugeWordKeysVerification.json').write_text(json.dumps(report,indent=2)+'\n','utf-8')
    print(json.dumps(report,indent=2))


def inspect_two_key_reachability():
    """Замыкание двух клавиш от исходной скорости при неизменённом ограничении.

    Документация: ../../../Docs/ActionGaugeWordKeys.md#замкнутая-область-двух-клавиш
    """
    flat=flat_action()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    functions=json.loads((ROOT/'Tools/Disasm/Reports/Functions.json').read_bytes())
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    checked=0
    for path in ('Source/Action/IncreaseGaugeWord.asm','Source/Action/DecreaseGaugeWord.asm'):
        owner=next(row for row in functions if row['path']==path)
        for group in flow:
            if group['name']!=owner['region']:continue
            for row in group['instructions']:
                if row['slot']!=owner['slot'] or not owner['offset']<=row['offset']<owner['end_offset']:continue
                raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
                assert raw==disk[offset:offset+len(raw)]==bytes(flat[row['address']:row['address']+len(raw)])
                checked+=1
    start=int.from_bytes(disk[entries[17]['offset']+0x478F:entries[17]['offset']+0x4791],'little')
    assert start==20 and flat[0x7693:0x7695]==[0x88,0]
    banks=[bytearray(0x4000) for _ in range(8)]
    banks[5][:]=bytes(flat[0x4000:0x8000]);banks[2][:]=bytes(flat[0x8000:0xC000]);banks[0][:]=bytes(flat[0xC000:])
    memory=RecordedBanks(banks=banks,out7ffd=16);cpu=Simulator(memory)
    pending=[start];seen={start};edges=[]
    # Проверка каждого перехода замыкания, другие писатели слова скорости исключены условием опыта.
    while pending:
        word=pending.pop()
        for entry,name in ((0x7680,'increase'),(0x76A3,'decrease')):
            memory.recording=False
            for address,value in {0x6F59:0,0x6E72:58,0x7693:0x88,0x7694:0,
                0xA78F:word&255,0xA790:word>>8,0x669F:0xA5,0xBFFE:255,0xBFFF:63}.items():memory[address]=value
            initial=get_registers({'PC':entry,'SP':0xBFFE,'HL':0x1357,'DE':0x2468,'BC':0x369C,
                'AF':0x5A5D,'IX':0xABCD,'IY':0x5C3A,'^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC,'^AF':0xDEF0},None,False)
            candidate=(word+8)&65535
            result=(candidate if (candidate-136)&32768 else word) if name=='increase' else (
                (word-8)&65535 if not word&32768 or word&16 else word)
            reference=evaluate(initial,entry,0,58,word,136)
            expected=[bytearray(bank) for bank in memory.banks]
            writes=[]
            for address,value in reference['writes']:
                bank=5 if address<0x8000 else 2
                expected[bank][address&0x3FFF]=value;writes.append((bank,address&0x3FFF,value))
            cpu.registers[:]=initial;memory.writes=[];memory.recording=True
            cpu.run(start=entry,stop=0x3FFF);memory.recording=False
            wanted=reference['registers']
            assert cpu.registers[:25]==wanted[:25] and cpu.registers[26:]==wanted[26:]
            assert memory.writes==writes and memory.o7ffd==16
            assert memory.banks==expected
            assert memory[0xA78F]+256*memory[0xA790]==result
            edges.append(dict(operation=name,source=word,target=result,written=bool(writes)))
            if result not in seen:seen.add(result);pending.append(result)
    signed=lambda word:word if word<32768 else word-65536
    states=sorted(signed(word) for word in seen)
    assert states==list(range(-20,133,8)) and len(edges)==40
    report=dict(passed=True,method='reachable_state_closure_and_original_CPU_execution_of_every_edge',
        original_disk_sha256=manifest['sha256'],original_instructions_checked=checked,
        initial_speed=start,limit_word=136,skip_detail=0,motion_opcode=58,
        reachable_signed_speeds=states,states=len(states),edges=edges,transition_cases=len(edges),
        minimum_signed_speed=-20,maximum_signed_speed=132,step=8,
        all_registers_except_time_compared=True,all_eight_RAM_banks_compared=True,
        exact_write_order_checked=True,ordinary_returns_and_page_preserved=True,
        only_two_key_handlers_enabled=True,other_speed_writers_executed=False,
        key_dispatch_and_frames_executed=False,physical_speed_unit_proved=False,
        irq_executed=False,assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ActionSpeedTwoKeyReachabilityVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps({key:report[key] for key in ('passed','states','transition_cases',
        'minimum_signed_speed','maximum_signed_speed','only_two_key_handlers_enabled')},indent=2))


if __name__=='__main__':
    if sys.argv[1:]==['--two-key-reachability']:inspect_two_key_reachability()
    elif not sys.argv[1:]:main()
    else:raise SystemExit('Usage: CheckActionGaugeWordKeys.py [--two-key-reachability]')
