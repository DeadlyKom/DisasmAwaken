"""От успешной геометрии через настоящий RebuildInterface к счётчику торговых строк.

Документация: ../../../Docs/TradePanel.md#настоящий-рисователь-после-геометрии
"""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from types import SimpleNamespace

from CheckMusic import ROOT, Simulator, get_registers
from CheckRowHighlight import make_context
from CheckScreenUpdate import PortTrace, put
from ProbeShipPreviewCallbacks import Fixture, Trace
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simutils import PC, SP, H, L, D, E, B, C, A, F, IXh, IXl, xA


class MouseTrace(Trace):
    def __init__(self,cpu):
        super().__init__(cpu)
        self.buttons,self.mouse_x,self.mouse_y=0xFE,0,0
        self.mouse_reads=[]

    def read_port(self,registers,port,offset=0):
        values={0xFADF:self.buttons,0xFBDF:self.mouse_x,0xFFDF:self.mouse_y}
        if port in values:
            value=values[port]
            self.mouse_reads.append(dict(port=port,value=value))
            return value
        return super().read_port(registers,port,offset)


def main(real_irq=False,full_tracker=False,from_dispatch=False,from_poll=False,from_mouse=False):
    assert not from_dispatch or full_tracker
    assert not from_poll or from_dispatch
    assert not from_mouse or (from_poll and real_irq)
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    station,map_data,base_banks = make_context()
    assert not any(base_banks[3])
    for slot,data in ((4,station),(7,map_data)):
        entry = next(row for row in manifest['entries'] if row['slot']==slot)
        assert disk[entry['offset']:entry['offset']+len(data)]==bytes(data)
    boot = []
    if real_irq:
        flow = json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
        for group in flow:
            if group['name']=='StationBoot':
                for row in group['instructions']:
                    if 0x4196<=row['address']<0x41B1:
                        raw = bytes.fromhex(row['hex'])
                        assert bytes(station[row['offset']:row['offset']+len(raw)])==raw
                        boot.append((row['address'],raw))
    results = []
    for after_draw,height,base,mode in product((False,) if from_dispatch else (False,True),
        (3,11,19,23,24),(0,11,29),('visible',) if from_dispatch else ('visible','hidden','absent','active')):
        memory = SliceableMemory(banks=[bank.copy() for bank in base_banks],out7ffd=0x10)
        cpu = Simulator(memory,config={'fast_ldir':False,'fast_djnz':False})
        trace = MouseTrace(cpu) if from_mouse else (Trace(cpu) if real_irq else PortTrace(cpu))
        cpu.set_tracer(trace)
        if real_irq:
            for address,raw in boot:
                put(memory,address,raw)
            cpu.run(start=0x4196,stop=0x41B1)
            assert memory[0x8181:0x8184]==[0xC3,0xEA,0x9A]
            memory[0x9B62]=memory[0x99B2]=memory[0x9A99]=0
            memory[0x9B7E],memory[0x9B72] = 50,0x5A
            put(memory,0x9A8D,[255,255])
            put(memory,0x9A90,[0x58,0x9A])
            put(memory,0x9A89,[0x58,0x9A])
        put(memory,0x6307,[255,191])
        memory[0x6306],memory[0x6548],memory[0x9B16] = 0x10,0xA5,1 if from_mouse else 0x5A
        memory[0x9E78],memory[0x9CAA],memory[0x9A82] = int(mode=='active'),int(mode=='hidden'),1
        record = bytearray(memory[0xF31D:0xF32D])
        assert record[4]==1 and record[8:12]==bytes((0,0,25,19))
        record[:4] = bytes((0,0,25,height))
        put(memory,0xF31D,record)
        if full_tracker:
            put(memory,0xF31D,[0,0,25,19])
            put(memory,0x6307,[0,144])
            put(memory,0x8500,bytes((0x80,255))*128)
            put(memory,0x8500,[34,0])
            put(memory,0x8600,bytes(768))
            memory[0x8840]=1
            memory[0xCA20]=0xFF if from_dispatch else record[4]
            for address in (0x6586,0x6587,0x6588,0x6589,0x66E8,0x66E9,0x66EA,0x66EB,
                            0x66EC,0x6585,0x66ED,0x658A):
                memory[address]=0
        put(memory,0x7072,[34,0])
        put(memory,0x7026,base.to_bytes(2,'little'))
        memory[0x7063],memory[0x7068] = 0xA7,0x90
        put(memory,0x9CA6,[0xDE,0xF3])
        put(memory,0xF3DE,[1,1] if mode=='absent' else [0x71,0x70,1,1])
        for row in range(30):
            put(memory,0x9555+2*row,[1,3])
            put(memory,0x9852+2*row,[2,4])
        memory[0x9591] = 255
        if from_poll:
            # Геометрия статусного элемента берётся из исходных Saved-полей для DrawStationCounter.
            put(memory,0xF0FD,memory[0xF105:0xF109])
            memory[0x9AD0]=0
            if not from_mouse:
                memory[0x66EC]=1
                memory[0x6585]=memory[0x658A]=memory[0x66ED]=0
        if from_mouse:
            memory[0x65A8]=0
            memory[0x9AB7]=0
            assert bytes(memory[0x658C:0x658E])==bytes(2)
            assert bytes(memory[0x65C7:0x65C9])!=bytes(2)
        words = [] if full_tracker else [0x579B,0x2468,0x1357,0x01A5,0xF31D]
        if after_draw:
            words.append(0xCC16)
        words.extend((0x6FF4,0x9AE7))
        if from_dispatch:
            words=[]
        stack = 0x8000-2*len(words)
        put(memory,stack,b''.join(word.to_bytes(2,'little') for word in words))
        cpu.registers[:] = get_registers(dict(PC=0x9A87 if from_mouse else (0x9AC2 if from_poll else (0x9AE4 if from_dispatch else (0xC87C if full_tracker else 0xCA04))),
            SP=stack,IY=0x5C3A,I=0x80,IX=0xABCD if from_dispatch else 0xF31D,
            DE=0x247A if from_poll else (0 if from_dispatch else 34),HL=0x1357,
            BC=0x36C9 if from_poll else (2 if from_dispatch else 0x579B),
            AF=0x5A5D if from_poll else (0x0202 if from_dispatch else 0x0100)),{'iff':1,'im':2},False)
        wake_context = SimpleNamespace(memory=memory,sim=cpu,trace=trace,wakes=0)
        initial_mouse_sources=None
        if from_mouse:
            Fixture.wake(wake_context,0x9A87)
            initial_mouse_sources=[memory[address] for address in (0x66EC,0x6585,0x66ED,0x658A)]
            assert initial_mouse_sources==[0,1,0,0]
            assert bytes(memory[0x65C7:0x65C9])==bytes(2)
            assert (memory[0x65CC],memory[0x65D1])==(0,5)
            assert bytes(memory[0x6307:0x6309])==bytes((0,144))
        wrapper,finish,rebuild,wakes = [],[],0,Counter()
        tracker_waits = Counter()
        geometry_finishes = 0
        tracker_entry = None
        dispatch_entries = 0
        poll_entries = 0
        dispatch_context = None
        empty_callbacks = 0
        for operations in range(300000):
            pc = cpu.registers[PC]
            if pc==0x9A87:
                break
            if pc==0x9A58:
                empty_callbacks += 1
            if pc==0x9AC2:
                poll_entries += 1
            if pc==0x9AE4:
                r=cpu.registers
                dispatch_context=dict(A=r[A],F=r[F],C=r[C],D=r[D],PreviousAction=memory[0x9AD0])
                if from_poll:
                    assert dispatch_context==dict(A=2,F=2,C=2,D=0,PreviousAction=2)
            if pc==0x9DBA:
                dispatch_entries += 1
            if pc==0xC87C:
                r=cpu.registers
                tracker_entry=dict(SP=r[SP],words=[r[B]*256+r[C],r[D]*256+r[E],r[H]*256+r[L],
                    r[A]*256+r[F],r[IXh]*256+r[IXl]])
                assert memory[0xCA20]==record[4]
                if from_dispatch:
                    assert tracker_entry['SP']==0x7FFC
                    assert tracker_entry['words']==[0x0073,34,0x7071,0x0100,0xF31D]
                    assert bytes(memory[0x7FFC:0x8000])==bytes.fromhex('f46fe79a')
            if pc==0xCA04:
                geometry_finishes += 1
                assert bytes(memory[0xF31D:0xF321])==bytes((0,0,25,height))
                if full_tracker:
                    assert tracker_entry is not None
                    entry_stack=tracker_entry['SP']
                    assert cpu.registers[SP]==entry_stack-10
                    assert bytes(memory[entry_stack-10:entry_stack])==b''.join(word.to_bytes(2,'little') for word in tracker_entry['words'])
            if pc==0x9C77:
                rebuild += 1
                assert memory[0x9A82]==0
            if pc==0x7071:
                wrapper.append(memory[pc])
            if pc==0x7091:
                finish.append(cpu.registers[xA])
            if memory[pc]==0x76:
                if full_tracker and pc==0xCA40:
                    assert tracker_waits[pc]==0
                    if from_mouse:
                        trace.mouse_y=(19-height)&255
                        trace.buttons=0xFF if height==19 else 0xFE
                        Fixture.wake(wake_context,pc)
                    else:
                        put(memory,0x6307,[128,96+2*(height-19)])
                        memory[0x66EC],memory[0x66ED],memory[0x6586]=1,0,1
                        cpu.registers[PC] += 1
                    tracker_waits[pc] += 1
                    continue
                if full_tracker and pc==0xCAD5:
                    assert tracker_waits[pc]==0
                    if from_mouse:
                        trace.buttons=0xFF
                        Fixture.wake(wake_context,pc)
                        assert [memory[address] for address in (0x66EC,0x6585,0x66ED,0x658A)]==[0,0,0,0]
                    else:
                        memory[0x66EC]=memory[0x66ED]=0
                        cpu.registers[PC] += 1
                    tracker_waits[pc] += 1
                    continue
                assert pc==0xC089
                if real_irq:
                    Fixture.wake(wake_context,pc)
                else:
                    # Условие исходной модели, пробуждение без исполнения ISR и изменения контекста.
                    cpu.registers[PC] += 1
                wakes[pc] += 1
            else:
                cpu.run()
        else:
            raise AssertionError(('Нет возврата к кадровому HALT',after_draw,height,base,mode,hex(pc)))
        assert rebuild==1 and cpu.registers[SP]==0x8000
        assert dispatch_entries==int(from_dispatch)
        assert poll_entries==int(from_poll)
        assert geometry_finishes==1
        assert sum(tracker_waits.values())==(2 if full_tracker else 0)
        assert bytes(memory[0xF31D:0xF32D])==bytes(record)
        assert bytes(memory[0x7026:0x7028])==base.to_bytes(2,'little')
        if mode=='visible':
            assert wrapper==[0x21] and len(finish)==1 and memory[0x7063]==finish[0]
            assert finish[0] <= min(30-base,max(1,height-5))
            assert memory[0x7068]==255 and memory[0x9A82]==1
        else:
            assert finish==[] and memory[0x7063]==0xA7 and memory[0x7068]==0x90, (
                after_draw,height,base,mode,wrapper,finish,memory[0x7063],memory[0x7068])
            assert wrapper==([0xC9] if mode=='hidden' else [])
            assert memory[0x9A82]==int(mode!='active')
        assert sum(wakes.values())==int(mode=='visible')
        assert wake_context.wakes==((sum(wakes.values())+sum(tracker_waits.values())+1)
                                    if from_mouse else (sum(wakes.values()) if real_irq else 0))
        if from_mouse:
            assert empty_callbacks==2 and wake_context.wakes==4
            assert Counter(row['port'] for row in trace.mouse_reads)==Counter({0xFADF:5,0xFBDF:4,0xFFDF:4})
        results.append(dict(after_draw=after_draw,height=height,CargoBase=base,mode=mode,
            tracker_entry=tracker_entry,dispatcher_calls=dispatch_entries,
            poll_calls=poll_entries,dispatch_call_context=dispatch_context,
            wrapper_opcodes=wrapper,FinishCounts_input=finish,HoverRows=memory[0x7063],
            CargoRow=memory[0x7068],EventEnabled=memory[0x9A82],
            tracker_HALT_wakeups=sum(tracker_waits.values()),
            actual_IRQ_returns=wake_context.wakes,initial_mouse_sources=initial_mouse_sources,
            mouse_port_reads=trace.mouse_reads if from_mouse else None,
            empty_MainLoop_callbacks=empty_callbacks,
            internal_HALT_wakeups=sum(wakes.values()),final_SP=cpu.registers[SP],operations=operations))
    result = dict(passed=True,cases=len(results),original_disk_sha256=manifest['sha256'],
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        source_sha256={name:sha256((ROOT/'Source/Station'/f'{name}.asm').read_bytes()).hexdigest()
            for name in ('Interrupt','PollMouse','ConfigureMouseButtons','ReadMouseMotion',
                         'MergeActionInputs','SaveTextWindow','DrawStationCounter','RestoreTextWindow',
                         'DispatchInterfaceEvent','TrackItemGeometry','ResizeGeometry','FinishGeometry',
                         'RepaintItemCore','RepaintAndFlag','HandleTradePanelClick','MainLoop','RebuildInterface','DrawTradePanel')},
        helper_sha256={name:sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
            for name in ('CheckRowHighlight.py','CheckScreenUpdate.py','ProbeShipPreviewCallbacks.py')},
        mode_counts=dict(Counter(row['mode'] for row in results)),profiles=results,
        original_trade_renderer_and_rebuild_not_synthetic_wrappers=True,
        prepared_single_real_wrapper_list_and_game_values=True,
        original_default_draw_list_address=0xF3DE,
        full_tracker_executed=full_tracker,frame_guard_prepared=not full_tracker,
        generated_frame_guard_bytes_checked=full_tracker,
        tracker_initial_geometry=[0,0,25,19] if full_tracker else None,
        tracker_capture_pointer=[0,144] if full_tracker else None,
        tracker_motion_input=('mouse ports Y=(19-target_height)&255, bit0 pressed then released'
                              if from_mouse else ('128, 96+2*(target_height-19), hold=2 then release=0' if full_tracker else None)),
        from_original_MainLoop_dispatch_CALL=from_dispatch,
        from_original_MainLoop_PollActions=from_poll,
        from_original_MainLoop_HALT_and_mouse_ISR=from_mouse,
        action_AF_C_generated_by_original_Merge_and_MainLoop=from_poll,
        model_entry=0x9A87 if from_mouse else (0x9AC2 if from_poll else (0x9AE4 if from_dispatch else (0xC87C if full_tracker else 0xCA04))),
        status_geometry_from_original_Saved_fields=from_poll,
        prepared_poll_sources={'66EC':1,'6585':0,'66ED':0,'658A':0} if from_poll and not from_mouse else None,
        previous_action_input=0 if from_poll else None,
        outer_return_words_prepared=not from_dispatch,
        FlagsCache_prepared_by_original_dispatcher=from_dispatch,
        tracker_input_frames_prepared_and_tracker_IRQ_not_executed=full_tracker and not from_mouse,
        mouse_port_samples_prepared_physical_device_not_attached=from_mouse,
        background_bank_fixture_zero_not_original_generated_background=True,
        internal_HALT_wakeup_assumed_balanced_without_ISR=not real_irq,
        actual_station_IM2_ISR_executed=real_irq,music_disabled_in_real_IRQ_profile=real_irq,
        actual_IM2_ISR_return_count=sum(row['actual_IRQ_returns'] for row in results),
        IRQ_delivery_only_at_internal_HALTs=real_irq and not from_mouse,
        IRQ_delivery_only_at_explicit_HALTs=real_irq,
        outer_operation_count_excludes_steps_inside_IRQ_wake_helper=True,
        stopped_before_MainLoop_HALT_periodic_and_hover=not from_mouse,
        stopped_before_next_MainLoop_HALT=True,
        initial_MainLoop_empty_periodic_and_hover_callbacks_executed=from_mouse,
        complete_independent_bitmap_or_all_state_proof_not_claimed=True,
        assembly_executed=False,native_execution=False)
    if real_irq:
        baseline_name = 'TradeGeometryPollRedrawVerification.json' if from_poll else (
            'TradeGeometryDispatchRedrawVerification.json' if from_dispatch else (
            'TradeGeometryFullTrackerRedrawVerification.json' if full_tracker else 'TradeGeometryRedrawRefreshVerification.json'))
        baseline_path = ROOT/'Tools/Disasm/Reports'/baseline_name
        baseline_bytes = baseline_path.read_bytes()
        baseline = json.loads(baseline_bytes)
        assert baseline['producer_sha256']==result['producer_sha256']
        assert baseline['source_sha256']==result['source_sha256'] and baseline['helper_sha256']==result['helper_sha256']
        assert baseline['original_disk_sha256']==manifest['sha256']
        fields = ('after_draw','height','CargoBase','mode','wrapper_opcodes','FinishCounts_input',
                  'HoverRows','CargoRow','EventEnabled','internal_HALT_wakeups','tracker_HALT_wakeups',
                  'tracker_entry','dispatcher_calls','poll_calls','dispatch_call_context','final_SP')
        assert len(baseline['profiles'])==len(results)
        assert all(all(old[key]==new[key] for key in fields) for old,new in zip(baseline['profiles'],results))
        result['baseline_comparison'] = dict(passed=True,report_sha256=sha256(baseline_bytes).hexdigest(),
            compared_profiles=len(results),compared_fields=fields,
            full_screen_CPU_or_pointer_state_equality_not_claimed=True)
    if from_mouse:
        name = 'TradeGeometryMouseISRRedrawVerification.json'
    elif from_poll:
        name = 'TradeGeometryPollRedrawIRQVerification.json' if real_irq else 'TradeGeometryPollRedrawVerification.json'
    elif from_dispatch:
        name = 'TradeGeometryDispatchRedrawIRQVerification.json' if real_irq else 'TradeGeometryDispatchRedrawVerification.json'
    elif full_tracker:
        name = 'TradeGeometryFullTrackerRedrawIRQVerification.json' if real_irq else 'TradeGeometryFullTrackerRedrawVerification.json'
    else:
        name = 'TradeGeometryRedrawIRQVerification.json' if real_irq else 'TradeGeometryRedrawRefreshVerification.json'
    (ROOT/'Tools/Disasm/Reports'/name).write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,cases=len(results),real_IRQ=real_irq,full_tracker=full_tracker,
        from_dispatch=from_dispatch,from_poll=from_poll,from_mouse=from_mouse,mode_counts=result['mode_counts'])))


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--real-irq',action='store_true')
    parser.add_argument('--full-tracker',action='store_true')
    parser.add_argument('--from-dispatch',action='store_true')
    parser.add_argument('--from-poll',action='store_true')
    parser.add_argument('--from-mouse',action='store_true')
    args=parser.parse_args()
    main(args.real_irq or args.from_mouse,args.full_tracker or args.from_dispatch or args.from_poll or args.from_mouse,
         args.from_dispatch or args.from_poll or args.from_mouse,args.from_poll or args.from_mouse,args.from_mouse)
