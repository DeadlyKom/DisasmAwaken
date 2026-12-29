"""Происхождение обычного стека станции после загрузки через ROM TR-DOS.

Документация: ../../../Docs/ShipPreviewCallbacks.md
Текстовые входы: ../../../Docs/PreviewDescriptions.md#стек-в-достигнутых-текстовых-вызовах
Ресурсы: ../../../Docs/PreviewEdgeMaskPages.md#непрерывное-наблюдение-в-достигнутом-просмотре
"""
from collections import Counter
from copy import deepcopy
import argparse
import contextlib
from hashlib import sha256
import io
import json

from CheckBootBankFileReads import check_intro_transition, watch_addresses
from CheckAwakenBasicRun import BasicLoadMemory, BasicReadPorts
from CheckIntro import ROOT
from CheckMusic import Simulator
from PreviewModelGroups import records as model_records
from skoolkit.simutils import H, L, PC, SP
import re


def verify_preview_watch_controls(basic, addresses):
    """Изолированные opcode ROM, все выбранные адреса и исключение другого банка."""
    memory = BasicLoadMemory()
    memory.roms = (basic, basic)
    memory.out7ffd(0x14)
    cpu = Simulator(memory)
    baseline = [bytes(bank) for bank in memory.banks]
    controls = []
    for bank in (4, 0):
        memory.out7ffd(0x10 | bank)
        with watch_addresses(cpu, addresses, 4) as accesses:
            for operation, opcode in (('read', 0x7E), ('write', 0x77)):
                pc = basic.index(bytes((opcode,)))
                for address in sorted(addresses):
                    cpu.registers[PC] = pc
                    cpu.registers[H], cpu.registers[L] = address >> 8, address & 255
                    cpu.registers[0] = memory.memory[3][address & 0x3FFF]
                    cpu.run()
                    assert cpu.registers[PC] == pc+1
                controls.append(dict(bank=bank, operation=operation, ROM_byte_offset=pc,
                                     opcode=opcode, executions=len(addresses)))
        expected = Counter((row['operation'], address, row['ROM_byte_offset'])
            for row in controls if row['bank'] == bank for address in addresses) if bank == 4 else Counter()
        assert Counter(accesses) == expected
        assert [bytes(page) for page in memory.banks] == baseline
    return dict(addresses=len(addresses), controls=controls, unchanged_value_writes_detected=True,
                other_bank_excluded=True, all_RAM_preserved=True, isolated_opcodes_not_ROM_procedures=True)


def inspect(*, open_preview=False, scroll_description=False, watch_catalogue_speed=False):
    assert not scroll_description or open_preview
    assert not watch_catalogue_speed or scroll_description
    reports = ROOT / 'Tools/Disasm/Reports'
    basic_path = 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom'
    dos_path = 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'
    basic = (ROOT / basic_path).read_bytes()
    dos = (ROOT / dos_path).read_bytes()
    assert sha256(basic).hexdigest() == '8d93c3342321e9d1e51d60afcd7d15f6a7afd978c231b43435a7c0757c60b9a3'
    assert sha256(dos).hexdigest() == 'e21d37271d087eab5ef8f88d8f3a58c8c19da1fa857b9790eaa974b231db9e13'
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    allocations = {row['slot']: row for row in manifest['entries']}
    allocation = allocations[6]
    d3d = disk[allocation['offset']:allocation['offset']+allocation['length']]
    primitive_headers = set()
    for offset in range(0, 44, 2):
        cursor = model_records(d3d, offset)['terminator']-0xC000+1
        while d3d[cursor]:
            count = d3d[cursor] & 15
            assert count > 0
            primitive_headers.add(0xC000+cursor)
            cursor += count+1
            assert cursor < len(d3d)
    assert len(primitive_headers) == 223
    watched = frozenset(range(0xC000, 0xC200)) | primitive_headers
    watch_controls = verify_preview_watch_controls(basic, watched) if open_preview else None
    speed_models = {}
    speed_frames = []
    transport_table = range(0x9802, 0x9839)
    if watch_catalogue_speed:
        catalogue = json.loads((reports / 'PrintedTransportSpeedVerification.json').read_bytes())
        assert catalogue['passed'] and catalogue['disk_sha256'] == manifest['sha256']
        assert catalogue['d3d_sha256'] == sha256(d3d).hexdigest()
        for model in catalogue['models']:
            digits = model['digit_addresses']
            assert bytes(d3d[address - 0xC000] for address in digits) == str(model['literal']).encode('ascii')
            for address in digits:
                assert address not in speed_models
                speed_models[address] = model['selector'], model['index']
        watched |= speed_models.keys() | set(transport_table)

    def observe_speed(stage, accesses):
        counts = Counter((mode, address, pc) for mode, address, pc in accesses
                         if address in speed_models or address in transport_table)
        speed_frames.append(dict(stage=stage, accesses=[
            dict(operation=mode, address=address, PC=pc, count=count)
            for (mode, address, pc), count in sorted(counts.items())
        ]))
    toggle_writers = {}
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    functions_bytes=(reports/'Functions.json').read_bytes()
    functions=json.loads(functions_bytes)
    price_function=next(row for row in functions if row['region']=='D3D' and row['name']=='DrawPreviewPrices')
    price_entry=price_function['address']
    price_proof=json.loads((reports/'PreviewPriceStackInspection.json').read_bytes())
    assert price_proof['passed'] and price_proof['control_flow_sha256']==sha256(flow_bytes).hexdigest()
    price_offsets=price_proof['result']['write_offsets_from_entry_SP']
    assert price_offsets==list(range(-22,0)) and price_proof['result']['exit_SP_offsets']==[2]
    price_stack_low,price_stack_high=price_proof['sufficient_fixed_RAM_entry_SP_interval']
    panel_function=next(row for row in functions if row['region']=='Station' and row['name']=='DrawModelListPanel')
    panel_entry=panel_function['address']
    panel_end=panel_entry+panel_function['end_offset']-panel_function['offset']
    price_callers = {}
    text_functions={}
    text_callers={}
    for name,report_name in (('CountPreviewTextRows','PreviewTextCountStackInspection.json'),
                             ('PrintPreviewTextRows','PreviewTextPrintStackInspection.json')):
        function=next(row for row in functions if row['region']=='D3D' and row['name']==name)
        proof=json.loads((reports/report_name).read_bytes())
        assert proof['passed'] and proof['control_flow_sha256']==sha256(flow_bytes).hexdigest()
        assert proof['result']['exit_SP_offsets']==[2]
        text_functions[function['address']]=dict(name=name,report=report_name,
            offsets=proof['result']['write_offsets_from_entry_SP'],
            entry_interval=proof['sufficient_fixed_RAM_entry_SP_interval'],
            core_sha256=sha256(json.dumps(proof['result'],sort_keys=True).encode()).hexdigest())
    for group in json.loads(flow_bytes):
        if group['name'] != 'Station':
            continue
        for row in group['instructions']:
            for target in text_functions:
                if row['operation']==f'CALL #{target:04X}':
                    raw=bytes.fromhex(row['hex'])
                    offset=allocations[row['slot']]['offset']+row['offset']
                    assert disk[offset:offset+len(raw)]==raw==bytes((0xCD,))+target.to_bytes(2,'little')
                    text_callers[row['address']]=dict(target=target,returned=row['address']+len(raw))
            if row['operation']==f'CALL #{price_entry:04X}':
                raw=bytes.fromhex(row['hex'])
                offset=allocations[row['slot']]['offset']+row['offset']
                assert disk[offset:offset+len(raw)]==raw==bytes((0xCD,))+price_entry.to_bytes(2,'little')
                price_callers[row['address']]=row['address']+len(raw)
            if 0x6364 <= row['address'] < 0x63A0 and (match := re.fullmatch(r'LD \(#([0-9A-F]{4})\),A', row['operation'])):
                target = int(match[1], 16)
                assert target in primitive_headers
                opcode = bytes.fromhex(row['hex'])
                start = allocations[row['slot']]['offset']+row['offset']
                assert disk[start:start+len(opcode)] == opcode
                toggle_writers[row['address']] = target
    assert len(toggle_writers) == 13
    # Исходная команда CALL находится перед операндом MenuCommandState.PeriodicCall по #9A89.
    periodic_pc = 0x9A88
    counts, calls, returns = Counter(), Counter(), Counter()
    basic_stack_initializations = []
    initial = {}
    previous_pc = None
    station_active = False
    input_active, input_stage, frame_steps = False, 0, 0
    input_frames, preview_entries = [], []
    fill_modes = Counter()
    phase_names = {0x7DEA: 'HandleShipControl.Action', 0x7DF1: 'OpenShipPanels.Entry',
                   0x6877: 'DrawShipPreview.Entry', 0x68EA: 'AnimateShipPreview.Entry'}
    phase_entries = []
    queue_builds = []
    resource_access_frames = []
    price_calls = []
    price_active = None
    model_list_entries = []
    text_calls=[]
    text_active={}
    mouse=None

    def observe_queue(cpu, pc, stack):
        # Наблюдение не задаёт SP, регистры, указатели и байты сцены.
        memory = cpu.memory
        if pc == 0xEC28:
            queue_builds.append(dict(stage=input_stage, entry_SP=stack,
                entry_return=memory[stack]+256*memory[stack+1], records=[]))
        if not queue_builds:
            return
        current = queue_builds[-1]
        if pc == 0xECA3:
            assert 'capture_SP' not in current and stack == current['entry_SP']
            current['capture_SP'] = stack
        elif pc == 0xECA7:
            saved = memory[0xEEEF]+256*memory[0xEEF0]
            assert saved == current['entry_SP']
            current['saved_operand'] = saved
        elif pc == 0xECB0:
            address = cpu.registers[H]*256+cpu.registers[L]
            current['records'].append(dict(address=address,
                first_word=memory[address]+256*memory[address+1]))
        elif pc == 0xECB5:
            record = current['records'][-1]
            assert stack == record['address']+2
            assert cpu.registers[H]*256+cpu.registers[L] == record['first_word']
            record['SP_after_POP'] = stack
        elif pc == 0xEEEE:
            saved = memory[0xEEEF]+256*memory[0xEEF0]
            assert 'restore_entry' not in current and saved == current['entry_SP']
            current['restore_entry'] = dict(work_SP=stack, saved_SP=saved)
        elif pc == 0xEEF1:
            assert 'restore_entry' in current and stack == current['entry_SP']
            assert memory[stack]+256*memory[stack+1] == current['entry_return'] == 0xE0B0
            head, next_free = memory[0xCF02], memory[0xCF03]
            current['restored_SP'] = stack
            current['queue'] = dict(head=head, next_free=next_free,
                first_next=memory[0xC700] if head == 0 else None)

    def probe(cpu):
        nonlocal previous_pc
        initial.update(PC=cpu.registers[PC], SP=cpu.registers[SP])
        assert initial['PC'] == 0x5D41
        for opcode, operation in enumerate(tuple(cpu.opcodes)):
            def execute(operation=operation):
                nonlocal previous_pc, station_active, frame_steps, price_active
                pc, stack = cpu.registers[PC], cpu.registers[SP]
                bank = 5 if pc < 0x8000 else 2 if pc < 0xC000 else cpu.memory.o7ffd & 7
                # Тот же числовой PC встречается во вступлении, наблюдение станции начинается после её реального входа.
                if pc == 0x9A59 and bank == 2 and bytes(cpu.memory[pc:pc + 7]) == bytes.fromhex('af32b79a32999a'):
                    station_active = True
                if input_active:
                    frame_steps += 1
                    assert frame_steps < 4000000, ('input_frame_instruction_limit', input_stage, pc)
                    assert not 0x3D00 <= pc < 0x3E00, ('unexpected_DOS_entry', pc)
                    for target in tuple(text_active):
                        current=text_active[target]
                        if bank==5 and pc==current['return_address']:
                            assert stack==current['entry_SP']+2
                            current['returned_SP']=stack
                            del text_active[target]
                    if bank==4 and pc in text_functions:
                        # Сопоставление реального текстового входа с его отдельным локальным договором.
                        proof=text_functions[pc]
                        assert pc not in text_active and text_callers[previous_pc]['target']==pc
                        address=cpu.memory[stack]+256*cpu.memory[stack+1]
                        assert address==text_callers[previous_pc]['returned']
                        low,high=proof['entry_interval']
                        assert low<=stack<=high
                        current=dict(name=proof['name'],stage=input_stage,caller_PC=previous_pc,
                            entry_SP=stack,return_address=address,
                            conditional_local_write_interval=[stack+min(proof['offsets']),stack+max(proof['offsets'])])
                        text_active[pc]=current
                        text_calls.append(current)
                        if scroll_description and proof['name']=='CountPreviewTextRows':
                            mouse.buttons=255
                    if bank==5 and pc==panel_entry:
                        model_list_entries.append(dict(stage=input_stage,SP=stack,opcode=cpu.memory[pc],own_PCs=[],calls=[]))
                    if model_list_entries and bank==5 and panel_entry<=pc<panel_end:
                        model_list_entries[-1]['own_PCs'].append(pc)
                        if cpu.memory[pc]==0xCD:
                            model_list_entries[-1]['calls'].append(dict(PC=pc,target=cpu.memory[pc+1]+256*cpu.memory[pc+2]))
                    if price_active is not None and bank==5 and pc==price_active['return_address']:
                        assert stack==price_active['entry_SP']+2
                        price_active['returned_SP']=stack
                        price_active=None
                    if bank==4 and pc==price_entry:
                        # Наблюдение фактического банкового вызова, SP и рамка не подставляются.
                        assert price_active is None and previous_pc in price_callers
                        address=cpu.memory[stack]+256*cpu.memory[stack+1]
                        assert address==price_callers[previous_pc]
                        assert price_stack_low<=stack<=price_stack_high
                        price_active=dict(stage=input_stage,caller_PC=previous_pc,entry_SP=stack,
                            return_address=address,conditional_local_write_interval=[stack+min(price_offsets),stack+max(price_offsets)])
                        price_calls.append(price_active)
                    if bank == 5 and pc in phase_names:
                        phase_entries.append(dict(stage=input_stage, name=phase_names[pc], SP=stack))
                    if pc == 0xE07F and bank == 4:
                        preview_entries.append(dict(stage=input_stage, SP=stack,
                            return_address=cpu.memory[stack] + 256 * cpu.memory[stack + 1]))
                    if pc == 0xD41B and bank == 4:
                        fill_modes[cpu.memory[0xC23B]] += 1
                    if bank == 4 and pc in (0xEC28, 0xECA3, 0xECA7, 0xECB0, 0xECB5, 0xEEEE, 0xEEF1):
                        observe_queue(cpu, pc, stack)
                if station_active and not input_active and (pc, bank) in ((0x9A59, 2), (0x9A81, 2), (periodic_pc, 2), (0xE07F, 4)):
                    counts[(pc, stack)] += 1
                if station_active and not input_active and pc == periodic_pc:
                    assert cpu.memory[pc] == 0xCD
                    target = cpu.memory[pc + 1] + 256 * cpu.memory[pc + 2]
                    calls[(target, stack)] += 1
                if station_active and not input_active and previous_pc == periodic_pc:
                    address = cpu.memory[stack] + 256 * cpu.memory[stack + 1]
                    returns[(pc, stack, address)] += 1
                reset = pc == 0x5D42 and bytes(cpu.memory[pc:pc + 3]) == bytes.fromhex('31ff5f')
                operation()
                if reset:
                    assert cpu.registers[SP] == 0x5FFF
                    basic_stack_initializations.append(dict(PC=pc, SP_before=stack, SP_after=cpu.registers[SP]))
                previous_pc = pc
            cpu.opcodes[opcode] = execute

    def stop_at_station(cpu, ports, basic_rom, dos_rom, set_rom, *, mark_context):
        nonlocal input_active, input_stage, frame_steps, mouse
        assert not mark_context
        if open_preview:
            memory = cpu.memory
            # Проверка достигнутой геометрии кнопки корабельных панелей, сам элемент не подготавливается.
            assert bytes(memory[0xF16D:0xF171]) == bytes((10, 21, 5, 2))
            assert bytes(memory[0x6307:0x6309]) == bytes(2) and memory[0x9AD0] == 3
            initial_masks = bytes(memory.banks[4][:512])

            class MousePorts(BasicReadPorts):
                buttons = 255
                x, y = 48, 168

                def read_port(self, registers, port, offset=0):
                    if registers[PC] >= 0x4000:
                        if port == 0xFADF:
                            return self.buttons
                        if port == 0xFBDF:
                            return self.x
                        if port == 0xFFDF:
                            return self.y
                    return super().read_port(registers, port, offset)

            mouse = MousePorts(memory)
            for key, value in vars(ports).items():
                if key != 'memory':
                    setattr(mouse, key, deepcopy(value))
            cpu.set_tracer(mouse)
            initial_reads = len(mouse.attempts)
            input_active = True
            for input_stage, buttons in enumerate((255, 253, 255, 255, 255, 255), 1):
                mouse.buttons, frame_steps = buttons, 0
                with watch_addresses(cpu, watched, 4) as accesses:
                    cpu.run(0x9A81, 0x9A81, interrupts=True)
                if watch_catalogue_speed:
                    observe_speed(input_stage, accesses)
                mask_reads = [address for mode, address, pc in accesses
                              if mode == 'read' and 0xC000 <= address < 0xC200]
                writes = [(address, pc) for mode, address, pc in accesses if mode == 'write']
                mask_writes = [(address, pc) for address, pc in writes if 0xC000 <= address < 0xC200]
                header_writes = [(address, pc) for address, pc in writes if address in primitive_headers]
                assert not mask_writes, mask_writes
                assert all(toggle_writers.get(pc) == address for address, pc in header_writes), header_writes
                resource_access_frames.append(dict(stage=input_stage,
                    mask_reads=len(mask_reads), extra_mask_reads=sum(address % 16 >= 10 for address in mask_reads),
                    mask_writes=mask_writes, primitive_header_writes=[dict(address=address, PC=pc)
                        for address, pc in header_writes]))
                assert cpu.registers[SP] == 0x5FFF and memory.o7ffd == 0x10
                assert bytes(memory[0x6307:0x6309]) == bytes((96, 176))
                assert bytes(memory.banks[4][:512]) == initial_masks
                input_frames.append(dict(stage=input_stage, buttons=buttons, instructions=frame_steps,
                    SP=cpu.registers[SP], page=memory.o7ffd, pointer=[96, 176],
                    previous_action=memory[0x9AD0],
                    periodic_target=memory[periodic_pc + 1] + 256 * memory[periodic_pc + 2],
                    preview_calls_so_far=len(preview_entries)))
            assert len(mouse.attempts) == initial_reads
            assert [row['SP'] for row in preview_entries] == [0x5FF7, 0x5FF9, 0x5FFB, 0x5FFB]
            assert [row['return_address'] for row in preview_entries] == [0x68C6, 0x68C6, 0x690A, 0x690A], preview_entries
            assert input_frames[-1]['periodic_target'] == 0x68EA
            assert fill_modes and set(fill_modes) <= set(range(5))
            assert sum(len(row['primitive_header_writes']) for row in resource_access_frames) == 52
            assert [row['mask_reads'] for row in resource_access_frames] == [0, 0, 0, 1264, 608, 619]
            assert not any(row['extra_mask_reads'] for row in resource_access_frames)
            if scroll_description:
                # Движение в содержимое панели и повторное действие после её выбора.
                mouse.x,mouse.y=56,236
                for input_stage,buttons in enumerate((255,253,255,253,255,254,255,254,255),7):
                    mouse.buttons,frame_steps=buttons,0
                    if watch_catalogue_speed:
                        with watch_addresses(cpu, watched, 4) as accesses:
                            cpu.run(0x9A81, 0x9A81, interrupts=True)
                        observe_speed(input_stage, accesses)
                    else:
                        cpu.run(0x9A81,0x9A81,interrupts=True)
                    assert cpu.registers[SP]==0x5FFF and memory.o7ffd==0x10
                    input_frames.append(dict(stage=input_stage,buttons=buttons,instructions=frame_steps,
                        SP=cpu.registers[SP],page=memory.o7ffd,pointer=list(memory[0x6307:0x6309]),
                        previous_action=memory[0x9AD0],
                        periodic_target=memory[periodic_pc+1]+256*memory[periodic_pc+2],
                        preview_calls_so_far=len(preview_entries)))
            input_active = False
        return dict(PC=cpu.registers[PC], SP=cpu.registers[SP], page=cpu.memory.o7ffd,
                    periodic_target=cpu.memory[periodic_pc + 1] + 256 * cpu.memory[periodic_pc + 2])

    with contextlib.redirect_stdout(io.StringIO()):
        underlying = check_intro_transition(basic, dos, 0, mark_context=False,
            cpu_probe=probe, flight_check=stop_at_station)
    assert underlying['completed_station_frames'] == 7
    final = underlying['flight_transition']
    assert final['PC'] == 0x9A81 and final['SP'] == 0x5FFF and final['page'] == 0x10
    assert counts[0x9A59, 0x5FFF] == 1 and counts[periodic_pc, 0x5FFF] == 7
    assert basic_stack_initializations == [dict(PC=0x5D42, SP_before=initial['SP'], SP_after=0x5FFF)]
    assert sum(calls.values()) == sum(returns.values()) == 7
    assert all(stack == 0x5FFF for target, stack in calls)
    assert all(stack == 0x5FFD and address == periodic_pc + 3 for pc, stack, address in returns)
    if open_preview:
        assert price_calls and price_active is None
        assert not text_active
        assert all(row['returned_SP']==row['entry_SP']+2 for row in text_calls)
        if scroll_description:
            # Проверка достигнутых подсчётов после действия внутри описания.
            counted=[row for row in text_calls if row['name']=='CountPreviewTextRows']
            assert [row['stage'] for row in counted]==[12,14]
            assert all(row['caller_PC']==0x696B and row['entry_SP']==0x5FF9 and
                row['return_address']==0x696E and row['returned_SP']==0x5FFB for row in counted)
            assert all(row['pointer']==[112,40] for row in input_frames[6:])
        assert all(row['returned_SP']==row['entry_SP']+2 for row in price_calls)
        assert len(queue_builds) == len(preview_entries)
        assert len(preview_entries)>=4 if scroll_description else len(preview_entries)==4
        for build, frame in zip(queue_builds, preview_entries):
            assert build['stage'] == frame['stage'] and build['entry_SP'] == frame['SP']-2
            assert build['capture_SP'] == build['saved_operand'] == build['restored_SP'] == build['entry_SP']
            assert [row['address'] for row in build['records']] == [0xCDC0, 0xCE00]
            assert build['records'][0]['first_word'] == 0 and build['records'][1]['first_word'] == 0x8080
            assert [row['SP_after_POP'] for row in build['records']] == [0xCDC2, 0xCE02]
            assert build['restore_entry']['work_SP'] == 0xCE02
            assert build['queue'] == dict(head=0, next_free=14, first_next=1)
    result = dict(passed=True,
        script_sha256=sha256((ROOT / 'Tools/Disasm/Research/CheckStationPreviewStackOrigin.py').read_bytes()).hexdigest(),
        loader_harness_sha256=sha256((ROOT / 'Tools/Disasm/Research/CheckBootBankFileReads.py').read_bytes()).hexdigest(),
        disk_sha256=sha256((ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest(),
        basic_rom=basic_path, basic_rom_sha256=sha256(basic).hexdigest(),
        trdos_rom=dos_path, trdos_rom_sha256=sha256(dos).hexdigest(),
        at_BASIC_USR_entry=initial, baseline_station_frames=7,
        completed_station_frames=7 + len(input_frames), final_station=final,
        basic_stack_initializations=basic_stack_initializations,
        observed_entries=[dict(PC=pc, SP=stack, count=count) for (pc, stack), count in sorted(counts.items())],
        periodic_calls=[dict(target=target, SP=stack, count=count) for (target, stack), count in sorted(calls.items())],
        callback_entries=[dict(PC=pc, SP=stack, return_address=address, count=count)
            for (pc, stack, address), count in sorted(returns.items())],
        entry_and_periodic_counters_scope='seven_baseline_station_frames_before_optional_input',
        observed_preview_frames=sum(count for (pc, stack), count in counts.items() if pc == 0xE07F) + len(preview_entries),
        input_frames=input_frames, input_phase_entries=phase_entries,
        input_preview_entries=preview_entries, input_fill_mode_counts=dict(sorted(fill_modes.items())),
        input_price_call_stack_observations=price_calls,
        input_text_call_stack_observations=text_calls,
        input_text_functions_not_reached=sorted({row['name'] for row in text_functions.values()}-
            {row['name'] for row in text_calls}),
        both_text_entry_SP_values_observed=bool(open_preview and
            {row['name'] for row in text_calls}=={row['name'] for row in text_functions.values()}),
        input_text_local_contract_result_sha256={row['name']:row['core_sha256'] for row in text_functions.values()},
        input_price_entry=price_entry,input_model_list_entry=panel_entry,
        input_function_registry_sha256=sha256(functions_bytes).hexdigest(),
        input_price_local_contract_result_sha256=sha256(json.dumps(price_proof['result'],sort_keys=True).encode()).hexdigest(),
        input_price_observation_not_global_write_or_IRQ_safety_proof=True,
        input_model_list_entries=model_list_entries,
        price_entry_SP_from_reached_station_calls_proved=open_preview,
        input_queue_build_restore_observations=queue_builds,
        queue_build_restore_proved_for_observed_frames=open_preview,
        queue_restore_observer_changes_CPU_or_scene=False,
        input_resource_access_frames=resource_access_frames,
        input_resource_access_totals=dict(mask_reads=sum(row['mask_reads'] for row in resource_access_frames),
            extra_mask_reads=sum(row['extra_mask_reads'] for row in resource_access_frames),
            mask_writes=sum(len(row['mask_writes']) for row in resource_access_frames),
            primitive_header_writes=sum(len(row['primitive_header_writes']) for row in resource_access_frames)),
        input_resource_watch_controls=watch_controls,
        input_watched_primitive_headers=sorted(primitive_headers),
        input_resource_control_flow_sha256=sha256(flow_bytes).hexdigest(),
        resource_watch_includes_writes_of_unchanged_values=True,
        resource_watch_covers_scalar_Simulator_memory_accesses_only=True,
        arbitrary_host_writes_directly_to_banks_excluded=False,
        input_mouse_ports=dict(X=48, Y=168, buttons=[255, 253, 255, 255, 255, 255]) if open_preview else None,
        description_input_ports=dict(X=56,Y=236,buttons=[255,253,255,253,255,254,255,254,255],
            release_on_count_entry=True) if scroll_description else None,
        input_mouse_ports_only_changed=open_preview,
        input_masks_unchanged_at_all_six_frame_returns=open_preview,
        underlying_result_sha256=sha256(json.dumps(underlying, sort_keys=True).encode()).hexdigest(),
        stack_not_assigned_by_observer=True, periodic_callback_not_assigned_by_observer=True,
        preview_or_mouse_UI_path_prepared=False, trdos_calls_substituted=False,
        all_preview_callers_or_IRQ_schedules_proved=False,
        CPU_execution=True, assembly_executed=False, native_execution=False)
    report_name = ('StationCatalogueSpeedMouseVerification.json' if watch_catalogue_speed else
        'StationPreviewDescriptionStackVerification.json' if scroll_description else
        'StationPreviewMouseStackVerification.json' if open_preview else 'StationPreviewStackOriginVerification.json')
    if watch_catalogue_speed:
        base = json.loads((reports / 'StationPreviewDescriptionStackVerification.json').read_bytes())
        for key in ('disk_sha256', 'input_frames', 'input_text_call_stack_observations', 'final_station'):
            assert result[key] == base[key], key
        accesses = [row for frame in speed_frames for row in frame['accesses']]
        assert all(row['operation'] == 'read' and row['address'] in speed_models for row in accesses)
        assert {row['address'] for row in accesses if row['PC'] == 0xAE2A} == set(range(0xF70F, 0xF712))
        assert {row['address'] for row in accesses if row['PC'] == 0xA398} == set(range(0xF62E, 0xF631))
        result['catalogue_speed'] = dict(frames=speed_frames, original_frames_and_text_calls_equal=True,
            watched_table=list(transport_table),
            watched_digits=[dict(address=address, selector=selector, index=index,
                                 value=d3d[address - 0xC000])
                            for address, (selector, index) in sorted(speed_models.items())])
    (reports / report_name).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(final=final, periodic_calls=result['periodic_calls'],
        callback_entries=result['callback_entries'], preview_frames=result['observed_preview_frames'],
        input_preview_entries=preview_entries, fill_modes=dict(fill_modes))))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--catalogue-speed', action='store_true')
    args = parser.parse_args()
    inspect(open_preview=args.catalogue_speed, scroll_description=args.catalogue_speed,
            watch_catalogue_speed=args.catalogue_speed)
