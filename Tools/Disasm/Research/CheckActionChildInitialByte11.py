"""Создание класса 9, порог State02 и последовательные обходы созданного State0E/0D.

Документация: ../../../Docs/ActionChildSpawn.md#начальный-байт-11-и-состояние-ребёнка
Последовательное освобождение: ../../../Docs/ActionChildSpawn.md#освобождение-после-46-обходов
Достижение порога State02: ../../../Docs/ActionChildSpawn.md#49-вызовов-state02-до-порога
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckIntro import ROOT
from CheckActionParameterActivation import RecordedBanks, flat_action
from CheckMusic import Simulator, get_registers
from CheckStationFlightCycle import payload
from ReferenceActionFoldedRandom import step
from CheckActionByte11ThresholdDomain import verify_local_threshold


def main(created_record_observer=None, *, verify_threshold=True, write_report=True, runtime_tables=False, object_data=False, stream0_input=None):
    original = payload(17)
    # Проверка машинных инструкций специализированного входа и передачи состояния 0E.
    assert original[0xE863 - 0x6000:0xE86B - 0x6000] == bytes.fromhex('dd7e12fe08c03e02')
    assert original[0xF6C8 - 0x6000:0xF6CD - 0x6000] == bytes.fromhex('3e0ecd6be8')
    assert original[0xF211 - 0x6000:0xF217 - 0x6000] == bytes.fromhex('7dddbe11300b')
    flat = flat_action()
    if stream0_input is not None:
        from ReferenceActionRecordFilters import STREAM_POINTERS
        pointer=STREAM_POINTERS[0];word,fold=stream0_input
        flat[pointer:pointer+3]=[word&255,word>>8,fold]
    if runtime_tables:
        from ReferenceActionLogRatio import LOG, EXP
        flat[0x9100:0x9200]=[value&255 for value in LOG]
        flat[0x9200:0x9300]=[value>>8 for value in LOG]
        flat[0x9300:0x9400]=EXP
    banks = [bytearray([0xA0 + i] * 0x4000) for i in range(8)]
    for bank, address in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        banks[bank] = bytearray(flat[address:address + 0x4000])
    if runtime_tables:
        from CheckControlsTextQueue import base_memory
        banks[1]=bytearray(base_memory()[0xC000:])
    if object_data:
        model_data=payload(24);banks[4][:len(model_data)]=model_data
    memory = RecordedBanks(banks=banks, out7ffd=16)
    baseline = [bytearray(bank) for bank in memory.banks]
    cpu = Simulator(memory)
    # Подбор исходного слова с допущенным первым новым младшим байтом потока 11.
    seed = next(value for value in range(65536) if step(value, 0)['word'] & 255 == 0)
    outcomes = []
    for entry, state in ((0xE863, 2), (0xE86B, 14)):
        memory.recording = False
        for bank in range(8):
            memory.banks[bank][:] = baseline[bank]
        # Один свободный слот, остальные заняты, родитель имеет полный класс 8.
        for row in range(25):
            pointer = 0xA100 + 64 * row
            memory[pointer], memory[pointer + 1], memory[pointer + 24] = 0, 1, 0
        memory[0xA101] = 128
        memory[0xA740], memory[0xA741] = 128, 128
        parent = 0xA700
        for axis, value in enumerate((0x1234, 0x2345, 0x3456)):
            memory[parent + axis * 2], memory[parent + axis * 2 + 1] = value & 255, value >> 8
        memory[parent + 18], memory[parent + 11] = 8, 1
        memory[0xEBED], memory[0xEBEE], memory[0xEBEF] = seed & 255, seed >> 8, 0
        memory[0xBFFE], memory[0xBFFF] = 255, 63
        initial = get_registers({'PC': entry, 'SP': 0xBFFE, 'AF': state * 256 + 0x57,
            'HL': 0x1357, 'DE': 0x2468, 'BC': 0x369C, '^AF': 0xDEF0,
            '^HL': 0x1234, '^DE': 0x5678, '^BC': 0x9ABC,
            'IX': parent, 'IY': 0x5C3A}, None, False)
        cpu.registers[:] = initial
        memory.writes = []
        memory.recording = True
        cpu.run(start=entry, stop=0x3FFF)
        memory.recording = False
        # Проверка настоящего результата с сохранением начального байта при обоих состояниях.
        child = 0xA100
        assert memory[child + 18] == 9 and memory[child + 10] == state
        assert memory[child + 17] == 40
        item = dict(entry=entry, state=state, class_code=9, child=child,
            initialized_byte11=40, real_creator_write_events=len(memory.writes),
            real_creator_complete_return=True)
        if created_record_observer is not None:
            created_record_observer(memory, cpu, initial, child)
        if state == 2 and verify_threshold:
            branches = verify_local_threshold(memory, cpu, initial, child)
            item.update(local_cases=sum(branches.values()), local_branches=dict(branches),
                exact_local_registers_R_model_T_and_all_RAM=True)
        elif state == 2:
            item.update(local_threshold_comparison_executed=False)
        else:
            item.update(State0E_executed=False, threshold_role_for_State0E_claimed=False)
        outcomes.append(item)
    result = dict(passed=True, original_action_sha256=sha256(original).hexdigest(),
        seed=seed, outcomes=outcomes, local_compare_entry=0xF211,
        all_low_bytes_and_input_F_for_created_State02=verify_threshold,
        other_constructor_inputs_exhausted=False, full_State02_executed=False,
        original_State0E_caller_executed=False, random_stream_sampled_in_local_comparison=False,
        irq_executed=False, assembly_executed=False, native_execution=False)
    if write_report:
        (ROOT / 'Tools/Disasm/Reports/ActionChildInitialByte11Verification.json').write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(json.dumps(result, ensure_ascii=False))
    return result


def check_created_child_free_link(*, continue_state0D=False, finish_iteration=False, finish_list=False, repeat_until_release=False, created_state02=False, repeat_state02_to_threshold=False):
    """Создание State0E, освобождение связанной записи и обработчик на тех же физических банках.

    Документация: ../../../Docs/ActionChildSpawn.md#созданный-ребёнок-после-освобождения-связи
    """
    from CheckMusic import PC, SP
    from CheckScreenUpdate import PortTrace
    assert not finish_iteration or continue_state0D
    assert not finish_list or finish_iteration
    assert not repeat_until_release or finish_list
    assert not created_state02 or not continue_state0D
    assert not repeat_state02_to_threshold or created_state02
    from ReferenceActionRecordFilters import STREAM_POINTERS
    stream0_seed=next(word for word in range(65536) if step(word,0)['word']&255==40) if created_state02 else None
    reports=ROOT/'Tools/Disasm/Reports'
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    flow=json.loads(flow_bytes);region=next(row for row in flow if row['name']=='Action')
    code={row['address']:row for row in region['instructions']}
    controls_code={row['address']:row for group in flow if group['name']=='Controls' for row in group['instructions']}
    functions=json.loads((reports/'Functions.json').read_bytes())
    free_entry=next(row['address'] for row in functions if row['region']=='Action' and row['name']=='MarkRecordForReuse')
    handler_name='HandleLinkedTargetState' if created_state02 else 'HandleLinkedRecordProximity'
    handler=next(row['address'] for row in functions if row['region']=='Action' and row['name']==handler_name)
    missile_window=next(row['address'] for row in functions if row['region']=='Action' and row['name']=='CheckMissileSpawnWindow')
    state0D=next(row['address'] for row in functions if row['region']=='Action' and row['name']=='HandleSelectedRecordProximity')
    distance_entry=next(row['address'] for row in functions if row['region']=='Action' and row['name']=='MaxRecordDeltaHigh')
    step_entry=next(row['address'] for row in functions if row['region']=='Action' and row['name']=='StepCodesTowardRecord')
    phase_step_entry=next(row['address'] for row in functions if row['region']=='Action' and row['name']=='StepRecordTargetCodes')
    list_entry=next(row['address'] for row in functions if row['region']=='Action' and row['name']=='UpdateObjects')
    idle_entry=next(row['address'] for row in functions if row['region']=='Action' and row['name']=='StepIdleObjectOffset')
    assert code[0xF735]['operation']=='LD DE,#0040' and code[0xF860]['operation']=='CALL #E55C'
    assert code[0xF85D]['operation']=='JP (HL)'
    distance_call=next(row for pc,row in code.items() if state0D<=pc<state0D+0x2B and row['operation']==f'CALL #{distance_entry:04X}')
    distance_return=distance_call['address']+len(bytes.fromhex(distance_call['hex']))
    modified_bytes=(reports/'ModifiedCode.json').read_bytes();modified=json.loads(modified_bytes)
    mutable={row['target']+offset for row in modified if row.get('target_region')=='Action' for offset in range(row['size'])}
    controls_mutable={row['target']+offset for row in modified if row.get('target_region')=='Controls' for offset in range(row['size'])}
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    profiles=[]
    class WatchedBanks(RecordedBanks):
        watching=False
        parameter_addresses=set(range(0xA111,0xA712,64))
        def __getitem__(self,address):
            value=super().__getitem__(address)
            if self.watching and isinstance(address,int) and address>=0xC000 and self.o7ffd&7==1:
                self.bank1_reads.append((self.cpu.registers[PC],address,value))
            if self.watching and isinstance(address,int) and address>=0xC000 and self.o7ffd&7==4:
                self.bank4_reads.append((self.cpu.registers[PC],address,value))
            if self.watching and isinstance(address,int) and address in self.parameter_addresses:
                self.parameter_events.append(('read',self.cpu.registers[PC],address,value))
            if self.watching and isinstance(address,int) and address==self.watched:
                self.events.append(('read',self.cpu.registers[PC],value))
            return value
        def __setitem__(self,address,value):
            if self.watching and isinstance(address,int) and address in self.parameter_addresses:
                self.parameter_events.append(('write',self.cpu.registers[PC],address,value))
            if self.watching and address==self.watched:
                self.events.append(('write',self.cpu.registers[PC],value))
            super().__setitem__(address,value)
    def observe(memory,cpu,initial,child):
        if memory[child+10]!=(2 if created_state02 else 0x0E):return
        # Проверка реального результата создателя, состояние и связь ребёнка не заменяются фикстурой.
        before=bytes(memory[child:child+64]);linked=memory[child+11];target=0xA100+64*linked
        initial_linked_target_components=bytes(memory[target:target+6])
        assert (before[10],before[11],before[17],before[18],before[22])==((2 if created_state02 else 0x0E),1,40,9,0x0D)
        watched=WatchedBanks(banks=memory.banks,out7ffd=memory.o7ffd)
        assert all(watched.banks[index] is memory.banks[index] for index in range(8))
        watched.watched=child+17;watched.events=[];watched.writes=[]
        watched.bank1_reads=[];watched.bank4_reads=[];watched.parameter_events=[]
        initial_parent_components=bytes(watched[0xA700:0xA706])
        runner=Simulator(watched);watched.cpu=runner;runner.registers[:]=cpu.registers[:]
        ports=PortTrace(runner);runner.set_tracer(ports)
        if continue_state0D or created_state02:
            for slot,origin in ((22,0xC000),(23,0xDADE)):
                entry=entries[slot];raw=disk[entry['offset']:entry['offset']+entry['length']]
                assert bytes(watched.banks[1][origin-0xC000:origin-0xC000+len(raw)])==raw
        if finish_iteration:
            entry=entries[24];raw=disk[entry['offset']:entry['offset']+entry['length']]
            assert bytes(watched.banks[4][:len(raw)])==raw
        assert bytes(watched[0xBFFE:0xC000])==b'\xFF\x3F'
        # Положительный контроль выполняется на отдельных копиях банков и не меняет созданную запись.
        probe=WatchedBanks(banks=[bytearray(bank) for bank in memory.banks],out7ffd=memory.o7ffd)
        probe.watched=child+17;probe.events=[];probe.writes=[];probe.bank1_reads=[];probe.bank4_reads=[];probe.parameter_events=[];probe_cpu=Simulator(probe);probe.cpu=probe_cpu
        read_pc=next(pc for pc,row in code.items() if 0xF009<=pc<0xF03D and row['operation']=='LD A,(HL)')
        write_pc=next(pc for pc,row in code.items() if pc<0xC000 and row['operation']=='LD (HL),A')
        probe_cpu.registers[6:8]=[probe.watched>>8,probe.watched&255];probe_cpu.registers[0]=40
        for pc in (read_pc,write_pc):
            row=code[pc];raw=bytes.fromhex(row['hex'])
            position=entries[row['slot']]['offset']+row['offset']
            assert disk[position:position+len(raw)]==raw
            assert bytes(probe[pc:pc+len(raw)])==raw
            probe_cpu.registers[PC]=pc;probe.watching=True;probe_cpu.run();probe.watching=False
        assert [(operation,value) for operation,pc,value in probe.events]==[('read',40),('write',40)]
        byte11_control_events=list(probe.events);ordinary_parameter_controls=[]
        bank1_control=None
        if continue_state0D or created_state02:
            # Проверка наблюдателя банкового чтения на отдельной копии, основной путь может выйти из малого корня без таблицы.
            bank_read_pc=next(pc for pc,row in code.items() if pc<0xC000 and row['operation']=='LD A,(HL)')
            probe.out7ffd(17);probe_cpu.registers[6:8]=[0xC0,0]
            row=code[bank_read_pc];raw=bytes.fromhex(row['hex']);position=entries[row['slot']]['offset']+row['offset']
            assert bytes(probe[bank_read_pc:bank_read_pc+len(raw)])==raw==disk[position:position+len(raw)]
            probe_cpu.registers[PC]=bank_read_pc;probe.bank1_reads=[]
            bank1_control=(bank_read_pc,0xC000,probe[0xC000])
            probe.watching=True;probe_cpu.run();probe.watching=False
            assert probe.bank1_reads==[bank1_control]
        if finish_iteration:
            # Проверка наблюдения всех 25 обычных полей, каждое читается и записывается прежним значением на копии банков.
            probe.out7ffd(16);probe.parameter_events=[]
            for address in sorted(probe.parameter_addresses):
                value=probe[address];probe_cpu.registers[6:8]=[address>>8,address&255]
                probe_cpu.registers[0]=value
                for pc in (read_pc,write_pc):
                    probe_cpu.registers[PC]=pc;probe.watching=True;probe_cpu.run();probe.watching=False
            ordinary_parameter_controls=list(probe.parameter_events)
            assert len(ordinary_parameter_controls)==50
            assert {address for operation,pc,address,value in ordinary_parameter_controls}==probe.parameter_addresses
        patched={(bank,offset):value for bank,offset,value in memory.writes}
        visited=set();phases=[];runtime_instruction_differences=set()
        phase_entries=([('created_State02',handler,child)] if created_state02 else
            [('free_linked_record',free_entry,target),('created_State0E',handler,child)])
        released_others=[]
        if finish_list:
            released_others=[address for address in range(0xA100,0xA701,64) if address not in (child,target,0xA700)]
            phase_entries.extend((f'free_other_{index:02d}',free_entry,address) for index,address in enumerate(released_others))
        if continue_state0D:phase_entries.append(('next_State0D_dispatch',list_entry if finish_list else 0xF735,child-64))
        update_count=0;state02_call_count=0
        for name,entry,ix in phase_entries:
            # Подготовка очередного внешнего вызова, предыдущий CALL уже завершён, байты ребёнка не переписываются.
            runner.registers[PC]=entry;runner.registers[SP]=0xBFFE
            if name!='next_State0D_dispatch' or not finish_list:runner.registers[8:10]=[ix>>8,ix&255]
            watched.writes=[];watched.events=[];watched.recording=True
            watched.bank1_reads=[];watched.bank4_reads=[];watched.parameter_events=[];ports.writes=[]
            stop=(0x3FFF if finish_list else 0xF735 if finish_iteration else 0xF860) if name=='next_State0D_dispatch' else 0x3FFF
            before_components=bytes(watched[child:child+6])
            before_phase_record=bytes(watched[child:child+64])
            phase_visited=set();selected_targets=[];component_deltas=[];absolute_component_deltas=[];distance_results=[];dispatched_targets=[];component_reference=None
            mark_calls=[]
            threshold_inputs=[];linked_phase_gate_inputs=[]
            code_step_reference=None;code_step_banks=None;code_step_checked=False
            stream0_before=bytes(watched[STREAM_POINTERS[0]:STREAM_POINTERS[0]+3]) if created_state02 else None
            independent_update=None;update_reference_path=[]
            if name=='next_State0D_dispatch':
                assert watched[child+10]==0x0D and watched[child+12]==0
                if finish_list:
                    assert [address for address in range(0xA100,0xA701,64) if watched[address+1]!=128]==[child,0xA700]
                    assert watched[0xA70A]==0 and bytes(watched[0xA740:0xA742])==b'\x80\x80'
                for axis in range(3):
                    left=int.from_bytes(bytes(watched[child+2*axis:child+2*axis+2]),'little')
                    right=int.from_bytes(bytes(watched[0xA700+2*axis:0xA700+2*axis+2]),'little')
                    difference=(right-left)&65535
                    magnitude=abs(difference-65536 if difference&32768 else difference)
                    absolute_component_deltas.append(magnitude);component_deltas.append(magnitude>>8)
                if not repeat_until_release or update_count==0:assert component_deltas==[2,2,2]
            for steps in range(50000):
                pc=runner.registers[PC]
                if pc==stop and steps>0:break
                if pc==0xF860 and finish_iteration and runner.registers[8]*256+runner.registers[9]==child:
                    # Расчёт независимого результата сложения компонент до входа масштаба, исходные векторы не подставляются.
                    bases=[];active=[];expected_components=[]
                    for axis,(base_operand,active_operand) in enumerate(zip((0xE5B0,0xE5CF,0xE5EA),(0xE5B3,0xE5D2,0xE5ED))):
                        assert code[base_operand-1]['operation']=='LD HL,#0000'
                        assert code[active_operand-1]['operation']=='LD DE,#0000'
                        base_value=int.from_bytes(bytes(watched[base_operand:base_operand+2]),'little')
                        active_value=int.from_bytes(bytes(watched[active_operand:active_operand+2]),'little')
                        old=int.from_bytes(bytes(watched[child+2*axis:child+2*axis+2]),'little')
                        bases.append(base_value);active.append(active_value)
                        expected_components.append((old+base_value-active_value)&65535)
                    inactive_header=watched[child+1]==128
                    if inactive_header:
                        expected_components=[int.from_bytes(bytes(watched[child+2*axis:child+2*axis+2]),'little') for axis in range(3)]
                    component_reference=dict(Base=bases,Active=active,expected_components=expected_components,
                        skipped_reusable_header=inactive_header)
                if repeat_until_release and 0xE5A0<=pc<=0xE5A4 and runner.registers[8]*256+runner.registers[9]==child:
                    from ReferenceActionRecordUpdate import RecordUpdate
                    independent_update=RecordUpdate(watched.banks,runner.registers).run(pc)
                if repeat_until_release and pc==0xF863 and runner.registers[8]*256+runner.registers[9]==child:
                    assert independent_update is not None
                    assert all(bytes(watched.banks[index])==bytes(independent_update.banks[index]) for index in range(8))
                    update_reference_path=list(independent_update.path)
                if pc==distance_entry:selected_targets.append(runner.registers[10]*256+runner.registers[11])
                if pc==distance_return:distance_results.append(runner.registers[0])
                if pc==0xF85D:dispatched_targets.append(runner.registers[6]*256+runner.registers[7])
                if created_state02 and pc==phase_step_entry+3:
                    from ReferenceActionRecordCodeStep import apply_codes
                    assert code[pc]['operation']=='LD A,(IX+#08)'
                    assert code[0x6278]['operation']=='LD A,(IX+#25)'
                    assert int.from_bytes(bytes(watched[runner.registers[SP]:runner.registers[SP]+2]),'little')==0xF204
                    code_step_reference=apply_codes(runner.registers,watched[child+8],watched[child+9],watched[child+0x25],return_address=0xF204)
                    code_step_banks=[bytearray(bank) for bank in watched.banks]
                    for address,value in code_step_reference['writes']:code_step_banks[2][address&0x3FFF]=value
                if created_state02 and pc==0xF204 and code_step_reference is not None:
                    differences=[(index,value,code_step_reference['registers'][index]) for index,value in enumerate(runner.registers) if index!=25 and value!=code_step_reference['registers'][index]]
                    assert not differences,differences
                    assert all(bytes(watched.banks[index])==bytes(code_step_banks[index]) for index in range(8))
                    code_step_checked=True
                if created_state02 and pc==0xF211:
                    threshold_inputs.append(dict(HL=runner.registers[6]*256+runner.registers[7],
                        low=runner.registers[7],threshold=watched[child+17]))
                if created_state02 and pc==0xF209:
                    linked_phase_gate_inputs.append(dict(A=runner.registers[0],H=runner.registers[6],L=runner.registers[7]))
                if pc==free_entry:
                    stack=runner.registers[SP]
                    mark_calls.append(dict(IX=runner.registers[8]*256+runner.registers[9],
                        return_word=int.from_bytes(bytes(watched[stack:stack+2]),'little'),instruction_index=steps))
                in_controls=pc>=0xC000 and watched.o7ffd&7==1
                row=(controls_code if in_controls else code)[pc];raw=bytes.fromhex(row['hex']);position=entries[row['slot']]['offset']+row['offset']
                assert disk[position:position+len(raw)]==raw
                if name.startswith('free_') or name=='created_State0E':assert not row['operation'].startswith('OUT ')
                for offset,original_byte in enumerate(raw):
                    address=pc+offset;actual=watched[address]
                    if actual!=original_byte:
                        bank=5 if address<0x8000 else 2 if address<0xC000 else watched.o7ffd&7
                        assert address in (controls_mutable if in_controls else mutable) and patched.get((bank,address&0x3FFF))==actual,(pc,address,original_byte,actual)
                        runtime_instruction_differences.add(address)
                old_writes=len(watched.writes);watched.watching=True
                runner.run();watched.watching=False;visited.add(pc);phase_visited.add(pc)
                for bank,offset,value in watched.writes[old_writes:]:patched[(bank,offset)]=value
            else:raise AssertionError(('Нет полного возврата',name))
            watched.recording=False
            assert runner.registers[SP]==(0xBFFE if name=='next_State0D_dispatch' and not finish_list else 0xC000)
            if not created_state02:assert not watched.events
            else:assert all(event[0]=='read' for event in watched.events)
            assert watched[child+17]==40
            if name.startswith('free_'):
                assert bytes(watched[ix:ix+2])==b'\x00\x80' and watched[ix+24]==255
                assert bytes(watched[child:child+64])==before_phase_record
            elif name=='created_State02':
                if threshold_inputs:
                    assert threshold_inputs[0]['low']==threshold_inputs[0]['threshold']==40
                    expected_random=step(stream0_seed,0)
                    assert threshold_inputs[0]['HL']==expected_random['word']
                    assert bytes(watched[STREAM_POINTERS[0]:STREAM_POINTERS[0]+3])==bytes((expected_random['word']&255,expected_random['word']>>8,expected_random['fold']))
                    assert missile_window in phase_visited
                    assert watched.events==[('read',0xF212,40)]
                else:
                    assert linked_phase_gate_inputs and linked_phase_gate_inputs[-1]['A']>=6
                    assert not watched.events and bytes(watched[STREAM_POINTERS[0]:STREAM_POINTERS[0]+3])==stream0_before
                assert code_step_checked and watched[child+10]==2
            else:
                assert (watched[child+10],watched[child+11],watched[child+22])==(0x0D,1,0x0D)
                if name=='next_State0D_dispatch':
                    assert state0D in phase_visited
                    if not repeat_until_release or max(component_deltas)>=2:assert step_entry in phase_visited
                    elif repeat_until_release:assert free_entry in phase_visited
                    assert selected_targets==[0xA700]
                    if not finish_iteration:assert watched[child+1]!=128
                    assert dispatched_targets==([state0D,idle_entry] if finish_list else [state0D])
                    assert distance_results==[max(component_deltas)]
                    assert runner.registers[8]*256+runner.registers[9]==(0xA740 if finish_list else child)
                    assert watched.o7ffd&7==0
                    assert all(0xC000<=address<0xC300 for pc,address,value in watched.bank1_reads)
                    expected_ports=[(0x7FFD,17),(0x7FFD,16)]
                    if finish_iteration:expected_ports.extend(((0x7FFD,20),(0x7FFD,16)))
                    if finish_list:expected_ports.extend(((0x7FFD,20),(0x7FFD,16)))
                    if repeat_until_release:
                        assert all(port==0x7FFD and value in (16,17,20) for port,value in ports.writes)
                    else:assert ports.writes==expected_ports and not watched.bank1_reads
                    if finish_iteration:assert len(watched.bank4_reads)==(4 if finish_list else 2)
                    if finish_iteration:
                        assert component_reference is not None
                        if not repeat_until_release:
                            assert bytes(watched[child:child+6])==b''.join(value.to_bytes(2,'little') for value in component_reference['expected_components'])
                            assert not watched.parameter_events
                        else:assert update_reference_path
                    if finish_list:
                        active_after=[address for address in range(0xA100,0xA701,64) if watched[address+1]!=128]
                        assert active_after==([0xA700] if watched[child+1]==128 else [child,0xA700])
                        if not repeat_until_release:assert active_after==[child,0xA700]
                        assert bytes(watched[0xA700:0xA706])==initial_parent_components
            if name=='next_State0D_dispatch':update_count+=1
            if name=='created_State02':state02_call_count+=1
            phases.append(dict(name=name,entry=entry,IX=ix,CPU_steps=steps,write_events=len(watched.writes),
                update_index=update_count if name=='next_State0D_dispatch' else None,
                State02_call_index=state02_call_count if name=='created_State02' else None,
                byte11_events=list(watched.events),final_StateCode=watched[child+10],final_LinkedIndex=watched[child+11],
                final_byte11=watched[child+17],child_active_after=watched[child+1]!=128,
                MarkRecordForReuse_calls=mark_calls,
                threshold_comparison_inputs=threshold_inputs,
                threshold_comparison_executed=bool(threshold_inputs),
                independent_code_step_checked=code_step_checked,
                code_step_reference_magnitudes=list(code_step_reference['magnitudes']) if code_step_reference else None,
                linked_phase_gate_inputs=linked_phase_gate_inputs,
                Stream0_before=stream0_before.hex() if stream0_before is not None else None,
                Stream0_after=bytes(watched[STREAM_POINTERS[0]:STREAM_POINTERS[0]+3]).hex() if created_state02 else None,
                final_SP=runner.registers[SP],final_IX=runner.registers[8]*256+runner.registers[9],
                stop_before=stop,selected_targets_at_distance_call=selected_targets,
                dispatched_handler_targets=dispatched_targets,returned_maximum_delta_high=distance_results,
                port_writes=list(ports.writes),bank1_reads=list(watched.bank1_reads),
                bank4_reads=list(watched.bank4_reads),all_ordinary_record_byte11_events=list(watched.parameter_events),
                components_before=before_components.hex(),components_after=bytes(watched[child:child+6]).hex(),
                independent_component_reference=component_reference,
                independent_complete_record_update_path=update_reference_path,
                component_delta_high_bytes_before_dispatch=component_deltas,
                absolute_component_deltas_before_dispatch=absolute_component_deltas,
                reached_instruction_count=len(phase_visited),
                reached_instruction_positions=sorted(phase_visited) if max(update_count,state02_call_count)<=1 else []))
            if repeat_state02_to_threshold and name=='created_State02' and not threshold_inputs and state02_call_count<256:
                phase_entries.append(('created_State02',handler,child))
            if repeat_until_release and name=='next_State0D_dispatch' and watched[child+1]!=128 and update_count<256:
                phase_entries.append(('next_State0D_dispatch',list_entry,child-64))
        repeated_updates=[phase for phase in phases if phase['update_index'] is not None]
        if repeat_state02_to_threshold:
            assert state02_call_count<256 and phases[-1]['threshold_comparison_executed']
            assert all(not phase['threshold_comparison_executed'] for phase in phases[:-1])
            assert all(phase['independent_code_step_checked'] for phase in phases)
            assert all(phase['components_before']==before[:6].hex()==phase['components_after'] for phase in phases)
        if repeat_until_release:
            # Проверка причины завершения конкретной исходной фикстуры, параметр 28 не является обратным счётчиком сорока обходов.
            assert update_count==46 and watched[child+1]==128 and watched[child+24]==255
            assert repeated_updates[39]['child_active_after'] and repeated_updates[39]['final_byte11']==40
            last=repeated_updates[-1]
            assert last['absolute_component_deltas_before_dispatch']==[501,14,330]
            assert last['returned_maximum_delta_high']==[1]
            assert [(item['IX'],item['return_word']) for item in last['MarkRecordForReuse_calls']]==[(child,0xF85E)]
            assert all(not phase['all_ordinary_record_byte11_events'] for phase in repeated_updates)
        profiles.append(dict(child=child,linked_target=target,created_record_hex=before.hex(),phases=phases,
            initial_linked_target_components=initial_linked_target_components.hex(),
            total_list_update_instructions=sum(phase['CPU_steps'] for phase in repeated_updates),
            total_list_update_write_events=sum(phase['write_events'] for phase in repeated_updates),
            parent_components_unchanged_on_every_list_update=True,
            final_child_record_hex=bytes(watched[child:child+64]).hex(),
            final_parent_record_hex=bytes(watched[0xA700:0xA740]).hex(),
            other_records_released_by_real_calls=released_others,
            complete_list_update_calls=update_count,child_released=watched[child+1]==128,
            complete_State02_handler_calls=state02_call_count,
            total_State02_handler_instructions=sum(phase['CPU_steps'] for phase in phases if phase['State02_call_index'] is not None),
            total_State02_handler_write_events=sum(phase['write_events'] for phase in phases if phase['State02_call_index'] is not None),
            child_final_ReuseByte=watched[child+24],
            initial_and_final_byte11=40,final_StateCode=watched[child+10],final_SavedStateCode=watched[child+22],final_LinkedIndex=watched[child+11],
            observer_controls=byte11_control_events,ordinary_parameter_observer_controls=ordinary_parameter_controls,
            bank1_read_observer_control=bank1_control,reached_instruction_positions=sorted(visited),
            changed_instruction_bytes_explained_by_registered_prior_writes=sorted(runtime_instruction_differences)))
    constructor=main(created_record_observer=observe,verify_threshold=False,write_report=False,runtime_tables=continue_state0D or created_state02,
        object_data=finish_iteration,stream0_input=(stream0_seed,0) if created_state02 else None)
    assert len(profiles)==1
    result=dict(passed=True,method=('real_created_State02_handlers_reach_actual_random_threshold_after_code_alignment' if repeat_state02_to_threshold else
        'real_created_class9_State02_complete_handler_with_prepared_Stream0_input' if created_state02 else
        'real_created_class9_child_repeated_UpdateObjects_until_release_or_bound' if repeat_until_release else
        'real_created_class9_child_real_releases_and_full_UpdateObjects_list_return' if finish_list else
        'real_created_class9_State0E_then_real_link_free_and_complete_handler_on_same_RAM_banks'),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        modified_code_sha256=sha256(modified_bytes).hexdigest(),constructor_seed=constructor['seed'],profiles=profiles,
        constructed_child_not_reinitialized=True,original_RAM_bank_objects_reused=True,
        continuation_has_no_OUT_instructions=not (continue_state0D or created_state02),
        original_CONTROL_bank_and_reference_LOG_EXP_prepared_before_creation=continue_state0D or created_state02,
        prepared_Stream0_word_before_creation=stream0_seed,prepared_Stream0_fold=0 if created_state02 else None,
        prepared_Stream0_pointer=STREAM_POINTERS[0] if created_state02 else None,
        complete_created_State02_handler_executed=created_state02,
        repeated_State02_calls_until_threshold=repeat_state02_to_threshold,
        UpdateObjects_or_component_movement_between_State02_calls_executed=False,
        real_log_table_initializers_executed=False,
        three_separately_invoked_original_procedures=not finish_list,external_call_registers_and_frames_prepared=True,
        next_record_iteration_executed_to_before_scale=continue_state0D and not finish_iteration,
        next_record_iteration_entry=(list_entry if finish_list else 0xF735) if continue_state0D else None,
        record_scale_executed=finish_iteration,later_records_not_executed=not finish_list,
        full_UpdateObjects_list_executed_to_RET=finish_list,
        repeated_object_updates_until_release_or_bound=repeat_until_release,
        maximum_object_list_updates=256 if repeat_until_release else 1,
        RAM_and_R_not_reset_between_list_updates=True,
        record_scale_and_later_records_not_executed=not finish_iteration,
        original_OBJECT3D_bank_prepared_before_creation=finish_iteration,
        original_AcquireLinkAndApplyOffsets_caller_executed=False,complete_game_loop_executed=False,
        other_State0E_paths_proved=False,original_byte11_global_role_proved=False,
        IRQ_executed=False,assembly_executed=False,native_execution=False)
    report_name=('ActionCreatedChildState02ThresholdPathVerification.json' if repeat_state02_to_threshold else
        'ActionCreatedChildState02HandlerVerification.json' if created_state02 else
        'ActionCreatedChildLifeCycleVerification.json' if repeat_until_release else
        'ActionCreatedChildFullListVerification.json' if finish_list else
        'ActionCreatedChildFullIterationVerification.json' if finish_iteration else
        'ActionCreatedChildState0DDispatchVerification.json' if continue_state0D else 'ActionCreatedChildFreeLinkVerification.json')
    (reports/report_name).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,profiles=len(profiles),byte11=40,final_StateCode=profiles[0]['final_StateCode'])))
    return result


if __name__ == '__main__':
    import sys
    if '--created-state02-to-threshold' in sys.argv:check_created_child_free_link(created_state02=True,repeat_state02_to_threshold=True)
    elif '--created-state02-handler' in sys.argv:check_created_child_free_link(created_state02=True)
    elif '--created-life-cycle' in sys.argv:check_created_child_free_link(continue_state0D=True,finish_iteration=True,finish_list=True,repeat_until_release=True)
    elif '--created-full-list' in sys.argv:check_created_child_free_link(continue_state0D=True,finish_iteration=True,finish_list=True)
    elif '--created-full-iteration' in sys.argv:check_created_child_free_link(continue_state0D=True,finish_iteration=True)
    elif '--created-state0d-dispatch' in sys.argv:check_created_child_free_link(continue_state0D=True)
    elif '--created-free-link' in sys.argv:check_created_child_free_link()
    else:main()
