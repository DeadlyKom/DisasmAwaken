"""E9A1, поиск записи с пропуском FF в поле 18 и явным маркером конца.

Документация: ../../../Docs/ActionRecordSearch.md#исходный-маркер-и-граница-player
"""
from collections import Counter
import json
from hashlib import sha256
import re
from ClassifyControlsTextDisplay import ROOT
from CheckActionParameterActivation import flat_action
from CheckMusic import Simulator,get_registers,PC,SP
from CheckMusicGateTicks import Memory
from ReferenceControlsPointRespawn import refresh


def inc_flags(value,carry):
    result=(value+1)&255
    return (result&0xA8)|(64 if not result else 0)|(16 if value&15==15 else 0)|(4 if value==127 else 0)|carry


def inspect_canonical_player_boundary():
    """Исключение PLAYER при сохранённом исходном маркере, без выдуманного предела цикла."""
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    flow=json.loads((reports/'ControlFlow.json').read_bytes())
    rows=[row for region in flow if region['name']=='Action' for row in region['instructions']
          if 0xE9A1<=row['address']<0xE9C2]
    expected=['LD IY,#A0C0','LD DE,#0040','ADD IY,DE','LD A,(IY+#01)','CP #80',
              'JR NZ,#E9A8','LD A,(IY+#00)','CP #80','RET Z','LD A,(IY+#18)',
              'LD (IY+#18),#00','INC A','JR Z,#E9A8','RET']
    assert [row['operation'] for row in rows]==expected
    base=flat_action()
    for row in rows:
        raw=bytes.fromhex(row['hex']);start=entries[row['slot']]['offset']+row['offset']
        assert disk[start:start+len(raw)]==raw==bytes(base[row['address']:row['address']+len(raw)])
    assert bytes(base[0xA740:0xA742])==b'\x80\x80'
    # Продолжения увеличивают только номер записи, у исходного маркера продолжения нет.
    abstract=[]
    for index in range(26):
        item=dict(index=index,IY=0xA100+64*index)
        if index<25:item.update(continue_if_occupied_or_skip_FF_to=index+1,
                               accepted_if_free_and_tag_not_FF=True,early_marker_can_return_Z=True)
        else:item.update(fixed_original_marker_returns_Z=True,continuation_possible=False)
        abstract.append(item)
    cases=[]
    for chosen in (*range(25),None,'damaged_marker'):
        memory=list(base)
        for index in range(25):
            address=0xA100+64*index
            skip=chosen is not None and chosen!='damaged_marker' and index<int(chosen) and index%2==0
            memory[address:address+2]=[0,0x80 if skip else 1]
            memory[address+0x18]=0xFF if skip else 0x37
        if isinstance(chosen,int):
            address=0xA100+64*chosen
            memory[address:address+2]=[0,0x80];memory[address+0x18]=chosen
            wanted=address;zero=False
        elif chosen is None:wanted=0xA740;zero=True
        else:
            memory[0xA740:0xA742]=[0,1]
            memory[0xA780:0xA782]=[0,0x80];memory[0xA798]=0
            wanted=0xA780;zero=False
        memory[0xBFFE:0xC000]=[255,63]
        cpu=Simulator(memory,{'PC':0xE9A1,'SP':0xBFFE})
        visited=[]
        for _ in range(1000):
            if cpu.registers[PC]==0x3FFF:break
            if cpu.registers[PC]==0xE9AA:visited.append(cpu.registers[10]*256+cpu.registers[11])
            cpu.run()
        else:raise AssertionError('Не завершён поиск до канонической границы')
        result=cpu.registers[10]*256+cpu.registers[11]
        assert result==wanted and bool(cpu.registers[1]&64)==zero and cpu.registers[SP]==0xC000
        if chosen!='damaged_marker':assert all(address<=0xA740 for address in visited)
        else:assert 0xA780 in visited
        cases.append(dict(chosen_slot=chosen,returned_IY=result,Z=zero,visited_record_bases=visited))
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],original_instructions_checked=len(rows),
        record_stride=64,canonical_slots=25,original_marker=0xA740,PLAYER=0xA780,
        abstract_record_positions=abstract,CPU_cases=cases,original_marker_excludes_PLAYER=True,
        damaged_marker_fixture_allows_PLAYER=True,CPU_joint_header_and_tag_product_exhausted=False,
        marker_integrity_in_every_game_state_proved=False,all_PLAYER_writers_excluded=False,
        assembly_executed=False,IRQ_executed=False,native_execution=False)
    (reports/'ActionRecordSearchPlayerBoundaryVerification.json').write_text(
        json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('25 свободных позиций, полный массив и повреждённый маркер, всего 27 CPU-профилей.')
    return report


def inspect_reusable_call_guards():
    """Прямые вызывающие E9A1 и проверка Z до продолжения создания записи."""
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    functions=json.loads((reports/'Functions.json').read_bytes())
    expected={0x60EC:['POP BC','RET Z'],0x617D:['RET Z'],0x6443:['RET Z'],
              0x78A1:['RET Z'],0x79CC:['RET Z'],0x7B6F:['RET Z'],
              0xE885:['RET Z'],0xF3FB:['JP Z,#F572']}
    found=[];checked=0;physical_bytes=set()
    for region in json.loads(flow_bytes):
        code={row['address']:row for row in region['instructions']}
        for row in region['instructions']:
            raw=bytes.fromhex(row['hex']);start=entries[row['slot']]['offset']+row['offset']
            assert disk[start:start+len(raw)]==raw
            checked+=1
            if not re.fullmatch(r'(?:CALL|JP|JR|DJNZ) (?:(?:[A-Z]+),)?#E9A1',row['operation']):continue
            assert region['name']=='Action' and row['operation']=='CALL #E9A1'
            owner=next(f for f in functions if f['region']==region['name'] and f['slot']==row['slot']
                       and f['offset']<=row['offset']<f['end_offset'])
            pc=row['address'];sequence=[]
            for operation in ['CALL #E9A1']+expected[pc]:
                current=code[pc]
                assert current['operation']==operation
                sequence.append(dict(pc=pc,operation=operation))
                physical_bytes.update((current['slot'],offset) for offset in
                                      range(current['offset'],current['offset']+len(bytes.fromhex(current['hex']))))
                pc+=len(bytes.fromhex(current['hex']))
            found.append(dict(call=row['address'],path=owner['path'],sequence=sequence,
                              flags_preserving_intermediate_operations=expected[row['address']][:-1]))
    assert {row['call'] for row in found}==set(expected) and checked==50959
    registry_bytes=(reports/'ModifiedCode.json').read_bytes()
    mutations=[]
    for row in json.loads(registry_bytes):
        if 'target_offset' not in row:continue
        if any((row['target_slot'],offset) in physical_bytes for offset in
               range(row['target_offset'],row['target_offset']+row['size'])):mutations.append(row)
    assert not mutations
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(),original_instructions_checked=checked,
        direct_callers=found,modified_code_sha256=sha256(registry_bytes).hexdigest(),
        registered_mutations_touching_calls_or_guards=mutations,
        all_registered_direct_callers_guard_Z=True,POP_BC_preserves_returned_flags=True,
        pre_search_side_effects_or_cleared_ReuseByte_not_excluded=True,
        indirect_callers_or_unregistered_code_mutations_exhausted=False,
        intact_canonical_end_marker_required_for_PLAYER_exclusion=True,
        CPU_executed=False,assembly_executed=False,native_execution=False)
    (reports/'ActionRecordSearchCallerGuardsInspection.json').write_text(
        json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(f'{checked} инструкций, восемь прямых вызовов, все проверяют Z, зарегистрированных правок вызовов и проверок нет.')
    return report


def main():
    original=flat_action();memory=Memory(original);simulator=Simulator(memory);counts=Counter();touched=set();skip_total=0
    costs=[];found_A80_cases=0
    def check(position,first,tag,marker,pattern,kind):
        nonlocal touched,skip_total,found_A80_cases
        serial=counts.total();memory.recording=False
        for address in touched:memory[address]=original[address]
        # Создание занятых строк и пропускаемых строк перед выбранной границей поиска.
        rows=[]
        for i in range(position):rows.append((17,128,255) if pattern and i%2==0 else (45,1,73))
        rows.append((128,128,tag) if marker else (first,128,tag))
        # Создание достижимого завершения для выбранной строки с тегом FF.
        if not marker and first!=128 and tag==255:rows.append((0,128,0))
        for i,row in enumerate(rows):
            base=0xA100+i*64;memory[base],memory[base+1],memory[base+24]=row
        memory[0xBFFE:0xC000]=[255,63]
        initial=get_registers({'AF':(serial*73)&65535,'HL':0x1357,'DE':0x2468,'BC':0x369C,
            '^AF':0xDEF0,'^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC,'IX':0xABCD,'IY':0x5C3A,
            'SP':0xBFFE,'PC':0xE9A1},None,False)
        initial[14],initial[15],initial[26],initial[27]=serial&255,serial&255,serial&1,serial%3
        wanted=list(initial);expected=list(memory);writes=[];m1=3
        # Поиск первой принятой строки или маркера по независимому списку записей.
        for i,(header,state,skip) in enumerate(rows):
            m1+=6
            if state!=128:continue
            m1+=4
            if header==128:
                wanted[0:2]=[128,0x42];result='end_marker';break
            base=0xA100+i*64;writes.append((base+24,0));expected[base+24]=0;m1+=6
            if skip==255:skip_total+=1;continue
            wanted[0:2]=[(skip+1)&255,inc_flags(skip,int(header<128))];m1+=1;result='found';break
        else:raise AssertionError('эталон без достижимого завершения')
        wanted[4:6]=[0,64];wanted[10:12]=[base>>8,base&255] if result=='found' else [(0xA100+i*64)>>8,(0xA100+i*64)&255]
        wanted[SP],wanted[PC],wanted[15]=0xC000,0x3FFF,refresh(initial[15],m1)
        simulator.registers[:]=initial;memory.writes=[];memory.recording=True
        measured_m1=0
        for _ in range(4000):
            if simulator.registers[PC]==0x3FFF:break
            old_r=simulator.registers[15]
            simulator.run()
            increment=(simulator.registers[15]-old_r)&127
            assert increment in (1,2),(serial,'неожиданное изменение R',increment)
            measured_m1+=increment
        else:raise AssertionError(('возврат',position,first,tag,marker,pattern))
        assert measured_m1==m1,(serial,'M1',measured_m1,m1)
        costs.append(m1)
        # Проверка ненулевого результата 80, совпадение A с маркером не означает отказа по Z.
        if result=='found' and skip==127:
            assert simulator.registers[0]==128 and not simulator.registers[1]&64
            found_A80_cases+=1
        memory.recording=False
        compared=(*range(13),14,15,*range(16,24),PC,26,27)
        assert all(wanted[i]==simulator.registers[i] for i in compared),(position,first,tag,marker,pattern,
            [(i,wanted[i],simulator.registers[i]) for i in compared if wanted[i]!=simulator.registers[i]])
        assert memory==expected and memory.writes==writes,(position,first,tag,marker,pattern)
        touched={0xA100+i*64+j for i in range(len(rows)) for j in (0,1,24)};counts[kind]+=1
    # Проверка каждой позиции до 255 с занятым и смешанным префиксом и обоими видами завершения.
    for position in range(256):
        for pattern in (0,1):
            for marker in (False,True):check(position,0,0,marker,pattern,'all_positions')
    print('All 256 positions and termination profiles passed',flush=True)
    # Проверка каждой пары первого байта и тега на двух префиксах, включая переполнение тега FF.
    for first in range(256):
        for tag in range(256):
            for pattern in (0,1):check(3,first,tag,False,pattern,'all_header_and_tag_pairs')
    assert counts.total()==132096 and found_A80_cases
    report=dict(passed=True,total_cases=counts.total(),cases_by_kind=dict(counts),cleared_skip_records=skip_total,
        method='independent_record_list_search_against_original_instructions',
        all_header_tag_pairs=True,all_positions_within_256_records=True,explicit_end_marker_and_skip_ff=True,
        exact_registers_flags_refresh_sp=True,every_ram_byte_and_write_checked=True,no_cpu_stack_writes=True,
        full_M1_count_compared_not_only_R_modulo_128=True,observed_M1_min=min(costs),observed_M1_max=max(costs),
        found_A80_with_Z_clear_cases=found_A80_cases,
        maximum_records_is_not_a_proved_game_limit=True,termination_requires_reachable_match_or_marker=True,
        all_joint_inputs_exhausted=False,record_field_game_meanings_proved=False,
        assembly_executed=False,irq_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ActionRecordSearchVerification.json').write_bytes(
        (json.dumps(report,indent=2)+'\n').encode('utf-8'));print(json.dumps(report,indent=2))


if __name__=='__main__':main()
