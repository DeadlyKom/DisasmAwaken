"""Штатное редактирование MouseOption сохраняет отрицательный ограничитель карты.

Документация: ../../../Docs/AuxiliaryMapPoints.md#ограничитель-после-редактирования-настроек
"""
from hashlib import sha256
import argparse
import json
from pathlib import Path

from CheckRowHighlight import make_context
from CheckMusic import Simulator, get_registers, PC, SP
from InspectRenderHeaderAbsoluteAccesses import absolute_operand
from skoolkit.pagingtracer import SliceableMemory

ROOT = Path(__file__).resolve().parents[3]


def inspect_boundary_operands(flow, disk, entries, symbols, patches):
    code = symbols['MapAuxiliaryCodes.State.Unknown10']
    mouse = symbols['InterfaceChoices.MouseOption']
    assert (code,mouse)==(0x99AD,0x99AE)
    context_displacement = 0x9BBD-0x983B
    fixed_targets = {code,mouse,code+context_displacement,mouse+context_displacement}
    targets = fixed_targets|{address+0x4000 for address in fixed_targets}
    candidates = []
    checked = 0
    for group in flow:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)] == raw
            checked += 1
            operand = absolute_operand(raw)
            if operand is None:
                continue
            mode,address,width = operand
            matched = sorted(targets.intersection((address+i)&0xFFFF for i in range(width or 2)))
            if matched:
                candidates.append(dict(region=group['name'],PC=row['address'],slot=row['slot'],offset=row['offset'],
                    operation=row['operation'],mode=mode,target=address,matched_addresses=matched))
    assert [(row['region'],row['PC'],row['operation']) for row in candidates] == [
        ('StationBoot',0x4234,'LD A,(#99AE)'),('StationBoot',0x4245,'LD DE,#99AE'),
        ('Station',0x6AFC,'LD DE,#99AE'),('D3D',0xD928,'LD (#D9AE),HL'),('D3D',0xD9A7,'LD HL,#D9AD')]
    context = ('startup_mouse_poll_gate', 'format_interface_settings_label', 'parse_edited_interface_settings_label',
               'preview_bank4_packed_vertex_word_patch', 'preview_bank4_vertex1_resume_address')
    for row,use in zip(candidates,context,strict=True):
        row['context']=use
    patch = next(row for row in patches if row['region']=='D3D' and row['writer']==0xD928)
    assert (patch['target'],patch['size'],patch['target_bank'],patch['target_instruction'])==(0xD9AE,2,4,0xD9AD)
    assert patch['target_operation']=='LD DE,#0000'
    return dict(original_instructions_checked=checked, fixed_and_upper_alias_addresses_checked=sorted(targets),
        candidates=candidates, direct_fixed_mouse_option_writes=0, computed_writes_exhausted=False)


def check(*, saved_contexts=False):
    reports = ROOT/'Tools/Disasm/Reports'
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    symbols_bytes = (reports/'Symbols.json').read_bytes()
    symbols = json.loads(symbols_bytes)
    functions = json.loads((reports/'Functions.json').read_bytes())
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {e['slot']:e for e in manifest['entries']}
    patches_bytes = (reports/'ModifiedCode.json').read_bytes()
    boundary = inspect_boundary_operands(flow,disk,entries,symbols,json.loads(patches_bytes))
    names = {'FormatSettingsLabel','ParseSettingsLabel','HandleEnvironmentAction'}
    checked = 0
    for group in flow:
        owners = [f for f in functions if f['region']==group['name'] and f['name'] in names]
        for row in group['instructions']:
            if not any(f['slot']==row['slot'] and f['offset']<=row['offset']<f['end_offset'] for f in owners) and not (
                    group['name']=='Map' and 0xC100<=row['address']<=0xC105):
                continue
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)] == raw
            checked += 1
    _,_,banks = make_context()
    cases = []
    profiles = [dict(mouse=mouse,toggle=toggle,other_bits=bits,context=None,slot=None)
        for mouse in (0x80,0x81) for toggle in (False,True) for bits in range(8)]
    if saved_contexts:
        for slot in (4,11,12,13,14,15,16):
            offset = entries[slot]['offset']+(0x383B if slot==4 else 0)
            context = disk[offset:offset+512]
            assert len(context)==512
            for toggle in (False,True):
                profiles.append(dict(mouse=context[0x173],toggle=toggle,other_bits=None,
                                     context=context,slot=slot))
    for profile in profiles:
        mouse,toggle,other_bits = profile['mouse'],profile['toggle'],profile['other_bits']
        memory = SliceableMemory(banks=[b.copy() for b in banks],out7ffd=0x10)
        cpu = Simulator(memory)
        if profile['context'] is not None:
            for index,value in enumerate(profile['context']):
                memory[0x983B+index] = value
            assert bytes(memory[0x983B:0x9A3B]) == profile['context']
        else:
            memory[0x99AE] = mouse
            for index in range(3):
                memory[0x99B0+2*index] = 0x80|((other_bits>>index)&1)
        before = bytes(memory[0x99AE:0x99C8])

        def run(entry,stop=0x3FFF,**registers):
            memory[0x7FFE],memory[0x7FFF] = 0xFF,0x3F
            cpu.registers[:] = get_registers(dict(PC=entry,SP=0x7FFE,HL=0x1357,**registers),None,False)
            for steps in range(10000):
                if cpu.registers[PC]==stop:
                    return steps
                cpu.run()
            raise AssertionError(('block did not finish',hex(entry),hex(cpu.registers[PC])))

        run(symbols['Station.FormatSettingsLabel.Entry'],DE=0x99AE,BC=0x9728)
        assert mouse in (0,0x80,0x81)
        formatted = ord('0') if mouse==0 else ord('Y') if mouse==0x81 else ord('N')
        assert memory[0x9728] == formatted
        if toggle:
            memory[0x6B23] = memory[0x6B95] = 0
            run(symbols['Station.HandleEnvironmentAction.SelectValue'],
                symbols['Station.HandleEnvironmentAction.Redraw'])
        wanted_char = (ord('N') if formatted==ord('Y') else ord('Y')) if toggle else formatted
        wanted = mouse^int(toggle) if mouse in (0x80,0x81) else wanted_char-ord('0')
        assert memory[0x9728] == wanted_char
        run(symbols['Station.ParseSettingsLabel.Entry'],DE=0x99AE,BC=0x9728)
        assert memory[0x99AE] == wanted
        assert bytes(memory[0x99AF:0x99C8]) == before[1:]
        memory.out7ffd(0x11)
        cpu.registers[:] = get_registers(dict(PC=0xC100,SP=0x7FFE,HL=0x99AE,IX=0x99A7),None,False)
        sequence = []
        for _ in range(4 if wanted==0 else 5):
            sequence.append(cpu.registers[PC])
            cpu.run()
        assert sequence == [0xC100,0xC101,0xC102,0xC103]+([0xC105] if wanted else [])
        destination = 0xC124 if wanted&128 else 0xC108 if wanted else 0xC11C
        assert cpu.registers[PC]==destination and cpu.registers[SP]==0x7FFE
        cases.append(dict(initial_MouseOption=mouse,toggled=toggle,other_boolean_bits=other_bits,
            source_slot=profile['slot'],original_context_loaded_as_fixture=profile['context'] is not None,
            final_MouseOption=wanted,map_stop_PC=cpu.registers[PC],
            negative_code_terminates=bool(wanted&128),key_payload_read=False))
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        symbols_sha256=sha256(symbols_bytes).hexdigest(),original_instruction_positions_checked=checked,
        modified_code_sha256=sha256(patches_bytes).hexdigest(),boundary_absolute_operands=boundary,
        cases=cases,full_environment_record_roundtrip_compared=True,
        segmented_entries_stack_and_first_selected_row_prepared=True,
        redraw_full_callback_input_or_ROM_boot_executed=False,
        saved_context_profiles_included=saved_contexts,
        all_saved_contexts_are_valid_game_states_proved=False,
        only_tested_settings_transformations_covered=True,
        other_MouseOption_writers_or_global_map_termination_proved=False,
        IRQ_execution=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--saved-contexts',action='store_true')
    args = parser.parse_args()
    result = check(saved_contexts=args.saved_contexts)
    filename = ('MapAuxiliarySavedSettingsTerminatorVerification.json' if args.saved_contexts
                else 'MapAuxiliarySettingsTerminatorVerification.json')
    (ROOT/'Tools/Disasm/Reports'/filename).write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,cases=len(result['cases']))))
