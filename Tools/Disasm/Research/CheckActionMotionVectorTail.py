"""Три проекции слова A78F на коэффициенты третьей строки матрицы."""
from collections import Counter
from pathlib import Path
import argparse,json

from CheckActionObjectOffsetVector import multiply
from CheckActionParameterActivation import flat_action
from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers
from ReferenceControlsPointRespawn import refresh


def trace_boot_motion_frames(*, held_increase=False, hold_until_limit=False, free_flight_cycle=False):
    """Оригинальный загрузчик и кадры, числовой масштаб и задержка вектора.

    Документация: ../../../Docs/ActionMotionVectorTail.md
    """
    from hashlib import sha256
    from TraceFlight import main as trace_flight, Ports
    assert not hold_until_limit or held_increase
    assert not free_flight_cycle or held_increase and not hold_until_limit
    completed_count=24 if free_flight_cycle else 16 if hold_until_limit else 8
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entry=next(row for row in manifest['entries'] if row['slot']==17)
    action=(ROOT/(entry['path']+'.bin')).read_bytes()
    assert action==disk[entry['offset']:entry['offset']+entry['length']]
    functions={row['name']:row for row in json.loads((ROOT/'Tools/Disasm/Reports/Functions.json').read_bytes())
               if row['region']=='Action'}
    flow=next(region['instructions'] for region in json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
              if region['name']=='Action')
    frame=functions['UpdateFrame']
    rows=[row for row in flow if row['slot']==frame['slot'] and frame['offset']<=row['offset']<frame['end_offset']]
    names=('UpdateObjects','SubtractScaledWorkVector','UpdateMotionFromControls')
    calls={next(row['address'] for row in rows if row['operation']==f"CALL #{functions[name]['address']:04X}"):name
           for name in names}
    motion_return=next(pc for pc,name in calls.items() if name=='UpdateMotionFromControls')+3
    motion=functions['UpdateMotionFromControls']
    stores={row['address']:index for index,address in enumerate((0xE5B3,0xE5D2,0xE5ED))
            for row in flow if row['slot']==motion['slot'] and motion['offset']<=row['offset']<motion['end_offset']
            and row['operation']==f'LD (#{address:04X}),HL'}
    assert len(calls)==3 and len(stores)==3
    increase=functions['IncreaseGaugeWord']
    increase_compare=next(row for row in flow if row['slot']==increase['slot']
        and increase['offset']<=row['offset']<increase['end_offset'] and row['operation']=='CP #3A')
    increase_gate=increase_compare['address']+2
    free=functions['ToggleFreeFlightMode']
    free_store=next(row['address'] for row in flow if row['slot']==free['slot']
        and free['offset']<=row['offset']<free['end_offset'] and row['operation']=='LD (#6E72),A')
    frames=[];input_events=[];increase_entries=[];limit_checks=[];speed_stores=[];free_flight_entries=[];increase_gates=[];opcode_stores=[]
    class IncreaseKey(Ports):
        def read_port(self,registers,port):
            if free_flight_cycle and len(frames) in (2,22) and registers[PC]==0x6F34 and port==0xFDFE:
                input_events.append(dict(frame=len(frames),port=port,value=0xF7))
                return 0xF7
            if held_increase and registers[PC]==0x6F34 and port==0x7FFE:
                input_events.append(dict(frame=len(frames),port=port,value=0xFE))
                return 0xFE
            return super().read_port(registers,port)
    def signed(value):return value-65536 if value&32768 else value
    def active(memory):
        bank=memory.banks[0]
        return [bank[a-0xC000]+256*bank[a-0xC000+1] for a in (0xE5B3,0xE5D2,0xE5ED)]
    def observe(frame_number,memory,r):
        pc=r[PC]
        if pc==0xA85E:frames.append(dict(frame=len(frames)+1,events=[],products=[]))
        if not frames:return
        current=frames[-1]
        if free_flight_cycle and pc==functions['ToggleFreeFlightMode']['address']:
            free_flight_entries.append(dict(frame=len(frames),delay_before=memory[0xA85F],
                equipment=memory[0x9C28],limit=memory[0x7693]+256*memory[0x7694],opcode_before=memory[0x6E72]))
        if free_flight_cycle and pc==increase_gate:
            assert memory[pc]==0xC0 and r[0]==memory[0x6E72]
            assert bool(r[1]&64)==(r[0]==0x3A)
            increase_gates.append(dict(frame=len(frames),opcode=r[0],rejected=not bool(r[1]&64)))
        if free_flight_cycle and pc==free_store:
            assert bytes(memory[pc+i] for i in range(3))==bytes.fromhex('32 72 6E')
            opcode_stores.append(dict(frame=len(frames),PC=pc,value=r[0]))
        if held_increase and pc==functions['IncreaseGaugeWord']['address']:
            increase_entries.append(dict(frame=len(frames),speed_before=signed(memory[0xA78F]+256*memory[0xA790])))
        if hold_until_limit and pc==0x7699:
            # Проверка настоящего RET P после восстановления кандидата, Sign взят исходным SBC.
            assert memory[pc]==0xF0
            limit_checks.append(dict(frame=len(frames),candidate=r[6]*256+r[7],
                limit=memory[0x7693]+256*memory[0x7694],rejected=not bool(r[1]&128)))
        if (hold_until_limit or free_flight_cycle) and pc==0x769A:
            # Наблюдение исходной записи слова скорости после принятого кандидата.
            assert memory[pc]==0x22 and memory[pc+1]==0x8F and memory[pc+2]==0xA7
            speed_stores.append(dict(frame=len(frames),value=r[6]*256+r[7]))
        if pc in calls:
            assert memory.o7ffd&7==0
            current['events'].append(dict(name=calls[pc],pc=pc,active=active(memory)))
        if pc==0x6E72:
            # Расчёт ожидаемых трёх компонент по уже обработанным управлению и знаковой скорости.
            assert memory.o7ffd&7==0 and memory[pc] in ((0x3A,0xC9) if free_flight_cycle else (0x3A,))
            assert memory[pc+1]==0xD8 and memory[pc+2]==0xCB
            word=memory[0xA78F]+256*memory[0xA790]
            coefficients=[memory[address] for address in (0xCBD8,0xCBEE,0xCC09)]
            pairs=[bytes(memory[address+i] for i in range(2)).hex() for address in (0x6E75,0x6E88,0x6E9B)]
            assert pairs==['0000']*3
            current.update(speed=signed(word),coefficients=coefficients,polarity_pairs=pairs,motion_opcode=memory[pc])
            expected=[]
            for coefficient in coefficients:
                a=coefficient-256 if coefficient&128 else coefficient
                product=0 if coefficient==128 else signed(word)*a
                value=(abs(product)//128)*(-1 if product<0 else 1)
                expected.append(value&65535)
            current['expected_active']=active(memory) if memory[pc]==0xC9 else expected
        if pc in stores:
            value=r[6]*256+r[7];index=stores[pc]
            assert value==current['expected_active'][index]
            current['products'].append(dict(component=index,pc=pc,value=value))
        if pc==motion_return:
            current['after_motion']=active(memory)
            assert current['after_motion']==current['expected_active']
    arguments=['--frames',str(completed_count+1)]
    if free_flight_cycle:arguments.append('--verify-flight-cycle')
    trace=trace_flight(arguments,instruction_observer=observe,save_reports=False,
                       ports_factory=IncreaseKey if held_increase else Ports)
    assert len(frames)==completed_count+1
    if free_flight_cycle:assert trace['complete_frame_returns']==completed_count
    else:assert trace['reason']=='requested_frame_entries'
    completed=frames[:completed_count]
    for index,row in enumerate(completed):
        assert [event['name'] for event in row['events']]==list(names)
        assert len(row['products'])==(0 if row['motion_opcode']==0xC9 else 3)
        assert row['events'][0]['active']==row['events'][1]['active']==row['events'][2]['active']
        if index:assert row['events'][0]['active']==completed[index-1]['after_motion']
    assert completed[0]['events'][0]['active']==[0,0,0]
    assert all(row['coefficients']==[0,0,127] for row in completed)
    if held_increase:
        # Расчёт принятой скорости с исходной строгой границей candidate<136.
        expected_speeds=([28]+[36]*21+[44,52] if free_flight_cycle else
                         [min(20+8*(index+1),132) for index in range(completed_count)])
        assert [row['speed'] for row in completed]==expected_speeds, dict(
            observed_speeds=[row['speed'] for row in completed],
            observed_vectors=[row['after_motion'] for row in completed],free_flight_entries=free_flight_entries,
            increase_entries=increase_entries)
        if free_flight_cycle:
            assert [row['motion_opcode'] for row in completed]==[0x3A]+[0xC9]*20+[0x3A]*3
            assert [row['after_motion'] for row in completed]==[[0,0,27]]*21+[[0,0,35],[0,0,43],[0,0,51]]
            assert len(increase_gates)==24
            assert [row['frame'] for row in increase_gates if row['rejected']]==list(range(3,23))
            assert opcode_stores==[dict(frame=2,PC=free_store,value=0xC9),dict(frame=22,PC=free_store,value=0x3A)]
            assert [row['frame'] for row in speed_stores]==[1,2,23,24]
            assert [row['value'] for row in speed_stores]==[28,36,44,52]
            assert free_flight_entries==[
                dict(frame=2,delay_before=0,equipment=0xFE,limit=136,opcode_before=0x3A),
                dict(frame=22,delay_before=0,equipment=0xFE,limit=136,opcode_before=0xC9)]
        else:
            assert [row['after_motion'] for row in completed]==[[0,0,speed*127//128] for speed in expected_speeds]
        assert len(increase_entries)==completed_count
        assert [row['speed_before'] for row in increase_entries]==[20]+expected_speeds[:-1]
        assert input_events
    else:assert all(row['speed']==20 and row['after_motion']==[0,0,19] for row in completed)
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],completed_frames=completed_count,
        original_loader_executed=True,frames=frames,full_motion_products_checked=sum(len(row['products']) for row in completed),
        old_vector_consumed_before_new_control_vector=True,no_scene_or_speed_fixture_writes=True,
        TRDOS_interface_stubbed=True,physical_SI_units_proved=False,real_time_step_proved=False,
        arbitrary_keys_or_full_game_exhausted=False,assembly_executed=False,native_execution=False)
    name='ActionBootMotionFrameScaleVerification'
    if held_increase:
        name='ActionBootSpeedIncreaseMotionFrameVerification'
        report.update(input_events=input_events,increase_handler_entries=increase_entries,
            key_input_only_at_dispatcher_IN=True,SpeedWord_written_by_original_handler=True,
            observed_speed_values=[row['speed'] for row in completed])
    if hold_until_limit:
        assert len(limit_checks)==16 and all(row['limit']==136 for row in limit_checks)
        assert [row['frame'] for row in limit_checks if row['rejected']]==[15,16]
        assert [row['candidate'] for row in limit_checks[-2:]]==[140,140]
        assert [row['frame'] for row in speed_stores]==list(range(1,15))
        assert [row['value'] for row in speed_stores]==expected_speeds[:14]
        name='ActionBootSpeedLimitMotionFrameVerification'
        report.update(first_limit_rejection_frame=15,repeated_rejection_frames=[15,16],
            original_limit_checks=limit_checks,original_speed_stores=speed_stores)
    if free_flight_cycle:
        name='ActionBootFreeFlightMotionCycleVerification'
        report.update(free_flight_handler_entries=free_flight_entries,
            original_increase_opcode_gate=increase_gates,
            original_opcode_stores=opcode_stores,original_speed_stores=speed_stores,
            flight_cycle_checks=trace,
            source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
            original_command_opcode_stores_observed=True,MotionOpcode_not_overridden_by_observer=True,
            CommandDelay_not_overridden=True,
            equipment_not_overridden=True,enabled_frames=list(range(2,22)),disabled_again_frame=22)
    (ROOT/('Tools/Disasm/Reports/'+name+'.json')).write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,completed_frames=completed_count,products=report['full_motion_products_checked'])))


def record_scale_examples():
    """Три исходных фрагмента, без выбора модели и без полного игрового кадра."""
    symbols = json.loads((ROOT / 'Tools/Disasm/Reports/Symbols.json').read_bytes())
    stop_update = symbols['Action.UpdateRecordComponents.LoadBase1']
    functions = {row['name']: row for row in json.loads(
        (ROOT / 'Tools/Disasm/Reports/Functions.json').read_bytes()) if row['region'] == 'Action'}
    frame = functions['UpdateFrame']
    flow = next(row for row in json.loads((ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
                if row['name'] == 'Action')['instructions']
    frame_rows = [row for row in flow if row['slot'] == frame['slot']
                  and frame['offset'] <= row['offset'] < frame['end_offset']]
    flat = flat_action()
    order = []
    # Проверка порядка потребителей старого вектора и последующего пересчёта.
    for name in ('UpdateObjects', 'SubtractScaledWorkVector', 'UpdateMotionFromControls'):
        target = functions[name]['address']
        calls = [row for row in frame_rows if row['operation'] == f'CALL #{target:04X}']
        assert len(calls) == 1
        site = calls[0]['address']
        assert bytes(flat[site:site + 3]) == bytes([0xCD, target & 255, target >> 8])
        order.append(dict(procedure=name, call_address=site, target=target))
    assert [row['call_address'] for row in order] == sorted(row['call_address'] for row in order)
    rows = []
    for speed, expected_product in ((20, 19), (-20, -19), (1, 0), (-1, 0)):
        for code in (1, 0x14):
            memory = flat_action()
            cpu = Simulator(memory)
            cpu.registers[:] = get_registers({'AF': 0x7F00, 'DE': speed & 65535,
                'IX': 0x3FFF, 'SP': 0xBFFE, 'PC': 0xD12C}, None, False)
            # Расчёт одной компоненты по настоящему умножителю с коэффициентом 127.
            cpu.run(start=0xD12C, stop=0x3FFF)
            product = cpu.registers[6] * 256 + cpu.registers[7]
            assert product == expected_product & 65535
            for address, value in ((0xE5B3, product), (0xE5D2, 0), (0xE5ED, 0),
                                   (0xA100, 0x1000)):
                memory[address:address + 2] = [value & 255, value >> 8]
            memory[0xA112] = code
            cpu.registers[8:10] = [0xA1, 0]
            cpu.registers[12] = 0xBFFE
            # Подготовка активного смещения, остановка до чтения заголовка модели.
            cpu.run(start=0xE55C, stop=0xE58E)
            effective = expected_product // 2 if code == 0x14 else expected_product
            active = memory[0xE5B3] | memory[0xE5B4] << 8
            assert active == effective & 65535
            assert memory[0xE5B0:0xE5B2] == [0, 0]
            # Отдельный допустимый вход e=1, HL=200, заголовок модели в этом опыте не читается.
            cpu.registers[6:8] = [0, 200]
            cpu.run(start=0xE5A4, stop=stop_update)
            component = memory[0xA100] | memory[0xA101] << 8
            assert component == 0x1000 - effective
            rows.append(dict(speed_word_signed=speed, coefficient=127, class_code=code,
                product_signed=expected_product, effective_active_signed=effective,
                initial_component=0x1000, final_component=component,
                delta_signed=component - 0x1000))
    return dict(passed=True, cases=rows, update_frame_call_order=order,
        original_multiply_entry=0xD12C,
        original_prepare_start=0xE55C, original_prepare_stop=0xE58E,
        original_update_entry=0xE5A4, original_update_stop=stop_update,
        assumed_valid_model_scale=1, explicit_phase_boundary_register_setup=True,
        model_header_selection_executed=False, full_record_update_executed=False,
        whole_frame_executed=False, physical_unit_proved=False,
        irq_executed=False, assembly_executed=False, native_execution=False)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--rear',action='store_true');args=parser.parse_args()
    baseline = flat_action()
    memory = baseline.copy()
    memory[0xBFFE:0xC000] = [255, 63]
    if args.rear:
        for address in (0x6E75,0x6E88,0x6E9B):memory[address:address+2]=[0xED,0x44]
    sim = Simulator(memory)
    counts = Counter()

    def check(word, coefficients):
        for address, value in zip((0xCBD8, 0xCBEE, 0xCC09), coefficients):
            memory[address] = value
        memory[0xA78F:0xA791] = [word & 255, word >> 8]
        initial = get_registers({'PC': 0x6E72, 'SP': 0xBFFE, 'BC': 0x5A3C,
                                 '^AF': 0x1234, 'IX': 0xABCD, 'IY': 0x2468}, None, False)
        wanted = list(initial)
        cycles = 28
        products = []
        for coefficient in coefficients:
            value, fetches = multiply(wanted, (-coefficient)&255 if args.rear else coefficient, word)
            products.append(value)
            cycles += fetches
        wanted[8:10] = [0x6E, 0xA8]
        wanted[PC], wanted[SP], wanted[15] = 0x3FFF, 0xC000, refresh(initial[15], cycles)
        sim.registers[:] = initial
        sim.run(0x6E72, 0x3FFF)
        compared = (*range(13), 14, 15, *range(16, 25), 26, 27)
        assert all(sim.registers[i] == wanted[i] for i in compared), (
            word, coefficients, [(i, sim.registers[i], wanted[i]) for i in compared if sim.registers[i] != wanted[i]])
        for address, value in zip((0xE5B3, 0xE5D2, 0xE5ED), products):
            assert memory[address:address + 2] == [value & 255, value >> 8]
        counts['cases'] += 1

    for word in range(65536):
        check(word, (word & 255, word >> 8, (word * 73 + 17) & 255))
    report = dict(passed=True, total_cases=counts['cases'], every_input_word=True,
                  start=0x6E72, preceding_key_dispatch_executed=False, rear_NEG_pairs_executed=args.rear,
                  original_NOP_pairs_executed=not args.rear, exact_registers_flags_R_and_SP=True,
                  all_memory_side_effects_checked=False,assembly_executed=False,native_execution=False)
    payload = json.dumps(report, indent=2) + '\n'
    (ROOT / ('Tools/Disasm/Reports/'+('ActionMotionRearTail' if args.rear else 'ActionMotionVectorTail')+'Verification.json')).write_text(payload, encoding='utf-8')
    print(payload)


if __name__ == '__main__':
    main()
