"""Хвост E65F, настоящий итератор списка, пометка IY и условный восстановитель смещений."""
from collections import Counter
import json
from CheckIntro import ROOT
from CheckActionParameterActivation import RecordedBanks,flat_action
from CheckMusic import Simulator,get_registers,PC,SP
from CheckActionOffsetRestore import cp_flags
from ReferenceControlsPointRespawn import refresh


def profiles(record_count=26):
    assert record_count in (25, 26)
    mixed=tuple(i%3 for i in range(record_count))
    # Проверка полного кода класса, только 12 запускает проход списка, 14 восстанавливает операнды.
    for code in range(256):yield code,mixed,code
    # Проверка пустого, полного несовпадающего и полного совпадающего списка.
    for kind in range(3):yield 0x12,(kind,)*record_count,kind
    # Проверка каждого положения в каждом из трёх состояний, остальные записи неактивны.
    for position in range(record_count):
        for kind in range(3):yield 0x12,tuple(kind if i==position else 0 for i in range(record_count)),position*3+kind
    # Создание воспроизводимых смешанных списков, полное пространство 3^26 не перебирается.
    for seed in range(1024):
        value=seed+1;row=[]
        for _ in range(record_count):value=(1664525*value+1013904223)&0xFFFFFFFF;row.append((value>>16)%3)
        yield 0x12,tuple(row),seed&255
    # Проверка всех входных F на трёх крайних состояниях списка.
    for flags in range(256):
        for kind in range(3):yield 0x12,(kind,)*record_count,flags


def main(entry=0xE65F,report_tag='ActionClassReuse', *, canonical_layout=False):
    assert entry in (0xE65F,0xE658)
    flat=flat_action();base=[bytearray([0xA0+i]*0x4000) for i in range(8)]
    base[5],base[2],base[0]=bytearray(flat[0x4000:0x8000]),bytearray(flat[0x8000:0xC000]),bytearray(flat[0xC000:])
    memory=RecordedBanks(banks=[bytearray(b) for b in base],out7ffd=16);simulator=Simulator(memory)
    observed = {'m1': 0}
    if canonical_layout:
        # Учёт фактически исполненных выборок команд, чтобы проверить M1 сверх остатка R.
        for opcode, original in enumerate(simulator.opcodes):
            def execute(original=original, opcode=opcode):
                observed['m1'] += 2 if opcode in (0xCB, 0xDD, 0xED, 0xFD) else 1
                original()
            simulator.opcodes[opcode] = execute
    counts=Counter();cases=0
    record_count = 25 if canonical_layout else 26
    marker = 0xA100 + 64 * record_count
    for code,kinds,flags in profiles(record_count):
        kinds=list(kinds)
        memory.recording=False
        for page in (0,2,5):memory.banks[page][:]=base[page]
        # Создание независимой входной записи для хвоста либо реальной записи массива для полного отказа E658.
        memory[0x9012]=code;memory[0xBFFE],memory[0xBFFF]=255,63
        memory[0x9B82],memory[0x9B83]=flags,(flags*73)&255
        for i,kind in enumerate(kinds):
            pointer=0xA100+64*i
            memory[pointer],memory[pointer+1]=i+1,128 if kind==0 else 1+i%7
            memory[pointer+0x12],memory[pointer+0x18]=0x12 if kind==2 else 0x34,i+17
        if canonical_layout:
            assert memory[marker] == memory[marker + 1] == 128
        else:
            memory[marker],memory[marker + 1]=128,128
        pointer=0xA100+64*(cases%record_count) if entry==0xE658 else 0x9000
        memory[pointer+0x12]=code
        if entry==0xE658:
            memory[0xE605],memory[0xE606]=0xFE,0xBF
        originals=(0x8001^flags,0x7FFF-flags,0xA55A^flags)
        for address,value in zip((0xE68C,0xE692,0xE698),originals):memory[address],memory[address+1]=value&255,value>>8
        initial=get_registers({'AF':((flags*109)&255)*256+flags,'HL':0x1357,'DE':0x2468,'BC':0x369C,
            '^HL':0xFEDC,'^DE':0xBA98,'^BC':0x7654,'^AF':0x3210,'IX':pointer,'IY':0x5C3A,
            'SP':pointer+2*(cases%3) if entry==0xE658 else 0xBFFE,'PC':entry},None,False)
        initial[14],initial[15],initial[26],initial[27]=flags,flags,flags&1,flags%3
        expected=[bytearray(b) for b in memory.banks];writes=[];wanted=list(initial)

        def put(address,value):
            bank=5 if address<0x8000 else 2 if address<0xC000 else 0
            expected[bank][address&0x3FFF]=value;writes.append((bank,address&0x3FFF,value))

        def word(address,value):put(address,value&255);put(address+1,value>>8)

        if entry==0xE658:
            # Создание эталона восстановления SP и настоящего CALL пометки входной записи IX.
            word(0xBFFC,0xE65F);put(pointer+1,128);put(pointer,0);put(pointer+0x18,255)
            kinds[cases%record_count]=0
        if code!=0x12:
            wanted[0:2]=[code,cp_flags(code)];m1=15 if code==0x14 else 8
            if code==0x14:
                for address,value in zip((0xE5B3,0xE5D2,0xE5ED),originals):word(address,value)
                wanted[6:8]=[originals[2]>>8,originals[2]&255]
            counts['tail_restore' if code==0x14 else 'tail_without_restore']+=1
        else:
            put(0x9B83,0);put(0x9B82,0)
            # Расчёт M1 и следа записей по числовому списку без исполнения дочерних процедур в эталоне.
            m1=10;position=0
            while True:
                word(0xBFFC,0xE677);m1+=1
                while position<record_count and kinds[position]==0:position+=1;m1+=10
                if position==record_count:m1+=12;break
                m1+=11
                if kinds[position]==2:
                    pointer=0xA100+64*position;word(0xBFFC,0xE682)
                    put(pointer+1,128);put(pointer,0);put(pointer+0x18,255);m1+=9
                position+=1
            wanted[0:2]=[128,0x42];wanted[2:4]=[0,64];wanted[10:12]=[marker>>8,marker&255]
            counts['list_scan']+=1
        wanted[15],wanted[SP],wanted[PC]=refresh(initial[15],m1+(10 if entry==0xE658 else 0)),0xC000,0x3FFF
        simulator.registers[:]=initial;memory.writes=[];memory.recording=True
        observed['m1'] = 0
        simulator.run(start=entry,stop=0x3FFF);memory.recording=False
        if canonical_layout:
            assert observed['m1'] == m1 + (10 if entry == 0xE658 else 0), (cases, observed['m1'], m1)
            assert memory[marker] == memory[marker + 1] == 128
            assert memory.banks[2][0x2780:0x2795] == base[2][0x2780:0x2795]
        compared=(*range(25),26,27)
        assert all(wanted[i]==simulator.registers[i] for i in compared),(cases,code,
            [(i,wanted[i],simulator.registers[i]) for i in compared if wanted[i]!=simulator.registers[i]])
        assert all(a==b for a,b in zip(expected,memory.banks)),(cases,code,'RAM')
        assert Counter(memory.writes)==Counter(writes),(cases,code,'writes',memory.writes,writes)
        cases+=1
    report=dict(passed=True,total_cases=cases,cases_by_kind=dict(counts),entry=entry,
        restored_CPU_SP_before_first_CALL_proved=entry==0xE658,all_256_class_codes=True,all_256_initial_flags=True,
        list_records=record_count,marker_address=marker,all_record_positions_and_three_states=True,random_list_patterns=1024,
        all_list_combinations_exhausted=False,real_iterator_setter_and_restorer_executed=True,
        independent_numeric_oracle=True,exact_registers_including_R=True,all_physical_ram_bytes_proved=True,
        write_multiplicity_proved=True,hardware_bus_write_order_proved=False,
        class12_maximum_additional_stack_bytes=2,other_classes_cpu_stack_not_written=entry!=0xE658,
        marker_ret_bypasses_restorer=True,irq_executed=False,native_execution=False,assembly_executed=False,timing_proved=False)
    if canonical_layout:
        assert cases == 2126
        report.update(original_marker_preserved_after_each_case=True,
            PLAYER_A780_to_A794_preserved_after_each_case=True,
            actual_instruction_M1_count_compared_to_oracle=True,
            synthetic_26_slot_list_used=False)
        report_tag += 'CanonicalLayout'
    (ROOT/('Tools/Disasm/Reports/'+report_tag+'Verification.json')).write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return report


if __name__=='__main__':main()
