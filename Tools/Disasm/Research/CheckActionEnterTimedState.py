"""62B5, все пары R/старое состояние и реальная рамка из трёх сохранённых слов."""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
import re
from CheckIntro import ROOT
from CheckActionParameterActivation import RecordedBanks,flat_action
from CheckMusic import PC, SP, Simulator, get_registers
from ReferenceActionLinkedMotionGate import MotionGateMachine


def check_near_motion_callers(baseline, flat):
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow = json.loads((ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    spans = (range(0x624B, 0x6265), range(0x62B5, 0x62CF), range(0xF138, 0xF204))
    branch = re.compile(r'(?:CALL|JP|JR|DJNZ) (?:(?:[A-Z]+),)?#([0-9A-F]{4})')
    incoming, preceding = [], []
    for region in flow:
        for row in region['instructions']:
            data = bytes.fromhex(row['hex'])
            match = branch.fullmatch(row['operation'])
            target = int(match[1], 16) if match else -1
            edge = any(target in span and row['address'] not in span for span in spans)
            adjacent = region['name'] == 'Action' and any(row['address'] + len(data) == span.start for span in spans)
            if not (edge or adjacent):
                continue
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(data)] == data
            fact = dict(region=region['name'], pc=row['address'], operation=row['operation'], bytes=row['hex'])
            (incoming if edge else preceding).append(fact)
    assert {(row['pc'], row['operation']) for row in incoming if row['region'] == 'Action'} == {
        (0x616F, 'JP #F142'), (0x6260, 'JR C,#62B5'), (0xF201, 'CALL #624B'), (0xF353, 'JP #F201')}
    assert {(row['pc'], row['operation']) for row in preceding} == {
        (0x624A, 'RET'), (0x62B4, 'RET'), (0xF135, 'JP #6D06')}
    # Числовая цель #F142 у #616F относится к CONTROL после выбора страницы #11.
    panel_prefix = bytes(flat[0x6161:0x6172])
    panel_offset = entries[17]['offset'] + 0x6161 - 0x6000 + 0x23D
    assert panel_prefix == disk[panel_offset:panel_offset + len(panel_prefix)]
    assert panel_prefix == bytes.fromhex('3E11 CD1BAB 2ABF9B ED5BBD9B 06FF C342F1')
    panel_source = (ROOT / 'Source/Action/RefreshFlightPanel.asm').read_text(encoding='utf-8')
    assert 'JP @Controls.DrawBcdCounter.Entry' in panel_source
    for row in incoming:
        if row['pc'] == 0x616F and row['region'] == 'Action':
            row.update(target_region='Controls', page=1, preceding_page_select_bytes=panel_prefix.hex())
    table_base = 0xEF50
    table_raw = bytes(flat[table_base:table_base + 44])
    table_offset = entries[17]['offset'] + table_base - 0x6000
    assert table_raw == disk[table_offset:table_offset + len(table_raw)]
    handlers = [int.from_bytes(table_raw[i:i + 2], 'little') for i in range(0, len(table_raw), 2)]
    assert [(state, pc) for state, pc in enumerate(handlers) if any(pc in span for span in spans)] == [(2, 0xF138)]
    assert handlers[5] == 0xF289

    cases = []
    current, target, stack = 0xA100, 0xA140, 0xBFFE
    for state, high in product((2, 5), (1, 11, 0x80)):
        memory = RecordedBanks(banks=[bank.copy() for bank in baseline], out7ffd=0x10)
        for address in (current, target):
            for offset, value in enumerate(bytes.fromhex('00 01 00 02 00 03')):
                memory[address + offset] = value
        for offset, value in {0x0A: state, 0x0B: 1, 0x11: 18, 0x12: 3, 0x13: 0x40,
                              0x14: 0, 0x1A: 0, 0x1B: 0, 0x1C: 0, 0x1D: 0, 0x1E: 0, 0x1F: 1}.items():
            memory[current + offset] = value
        memory[target + 1] = high
        memory[stack], memory[stack + 1] = 0xFF, 0x3F
        cpu = Simulator(memory)
        cpu.registers[:] = get_registers(dict(PC=0xF843, SP=stack, IX=current), None, False)
        visits = []
        for _ in range(512):
            pc = cpu.registers[PC]
            visits.append(pc)
            if pc in (0x62B5, 0x6265, 0xF0F8):
                break
            cpu.run()
        else:
            raise AssertionError((state, high, visits[-10:]))
        assert handlers[state] in visits and memory[current + 0x0A] == state
        edge_sites = [pc for pc in visits if pc in (0xF353, 0xF201, 0x624B, 0x6260)]
        expected = [0xF353] if state == 5 else []
        expected += [0xF201, 0x624B, 0x6260]
        assert edge_sites == ([] if high == 0x80 else expected)
        assert pc == {1: 0x62B5, 11: 0x6265, 0x80: 0xF0F8}[high]
        case = dict(state=state, target_component0_high=high, edges=edge_sites, boundary=pc)
        if high == 1:
            assert cpu.registers[SP] == stack - 12
            cpu.run(0x62B5, 0xF204)
            assert cpu.registers[SP] == stack - 4
            assert tuple(memory[current + off] for off in (0x0A, 0x11, 0x19)) == (0x11, 18, state)
            case['timed_resume_code'] = state
        cases.append(case)
    return dict(original_disk_sha256=manifest['sha256'], numeric_direct_targets=incoming,
                action_links=[0xF353, 0xF201, 0x6260],
                preceding_action_instructions=preceding, table_address=table_base, table_handlers=handlers,
                prepared_object_profiles=cases, indirect_entries_excluded=False)


def check_timed_state_sequence(baseline):
    ix, stack = 0xA100, 0xBFFE
    total_ticks = 0
    profiles = 0
    resumed_decay = []
    for refresh_low, old_state in product(range(16), (0, 7, 0x10, 0x11, 0x87, 0xFF)):
        memory = RecordedBanks(banks=[bank.copy() for bank in baseline], out7ffd=0x10)
        counter = 1 if refresh_low & 1 else 18
        object_class = 0x10 if old_state == 0x87 else 3
        memory[ix + 8], memory[ix + 9] = 0xF8, 0xFC
        memory[ix + 0x0A], memory[ix + 0x0B] = old_state, 0xFF
        memory[ix + 0x11] = counter
        memory[ix + 0x12] = object_class
        memory[0xA781] = 0x80
        memory[stack], memory[stack + 1] = 0xFF, 0x3F
        cpu = Simulator(memory)
        cpu.registers[:] = get_registers(
            {'PC': 0x62B5, 'SP': stack - 6, 'IX': ix, 'R': (refresh_low - 9) & 15}, None, False)
        cpu.run(0x62B5, 0x3FFF)
        duration = refresh_low + 5
        assert (memory[ix + 0x0A], memory[ix + 0x17], memory[ix + 0x19]) == (0x11, duration, old_state)
        assert cpu.registers[SP] == stack + 2
        # Исполняется табличная диспетчеризация, каждый тик останавливается у общего F0F8.
        for tick in range(1, duration + 71):
            cpu.registers[SP] = stack
            cpu.run(0xF843, 0xF0F8)
            if tick < duration:
                state, timer = 0x11, duration - tick
            elif tick < duration + 70:
                state, timer = 0x10, duration + 70 - tick
            else:
                state, timer = old_state, 0
            context = (refresh_low, old_state, tick)
            assert cpu.registers[PC] == 0xF0F8 and cpu.registers[SP] == stack - 4, context
            assert (memory[ix + 0x0A], memory[ix + 0x17], memory[ix + 0x19]) == (state, timer, old_state), context
            phase_ticks = min(tick, duration)
            assert memory[ix + 8] == (0xF8 + 4 * phase_ticks) & 0xFF, context
            assert memory[ix + 9] == (0xFC + 2 * phase_ticks) & 0xFF, context
            assert memory[ix + 0x11] == counter, context
            total_ticks += 1
        if old_state in (7, 0x87):
            cpu.registers[SP] = stack
            if old_state == 0x87:
                # На копии то же восстановленное состояние для класса 3 заменяется до чтения таблицы.
                control = RecordedBanks(banks=[bank.copy() for bank in memory.banks], out7ffd=0x10)
                control[ix + 0x12] = 3
                control_cpu = Simulator(control)
                control_cpu.registers[:] = cpu.registers
                control_cpu.run(0xF7C6, 0xF843)
                assert (control[ix + 0x0A], control[ix + 0x11]) == (5, counter)
            cpu.run(0xF7C6, 0xF66A)
            assert (cpu.registers[PC], cpu.registers[SP]) == (0xF66A, stack - 4)
            assert memory[ix + 0x0A] == old_state and memory[ix + 0x11] == counter
            stop = 0xF85E if counter == 1 else 0xF0F8
            cpu.run(0xF66A, stop)
            assert memory[ix + 0x11] == counter - 1
            if counter == 1:
                assert bytes(memory[ix:ix + 2]) == b'\x00\x80' and memory[ix + 0x18] == 0xFF
            resumed_decay.append(dict(previous_state=old_state, object_class=object_class, phase11_ticks=duration,
                                      counter_before=counter, counter_after=counter - 1,
                                      released=counter == 1, handler=0xF66A, stop=stop))
        profiles += 1
    return dict(profiles=profiles, dispatched_ticks=total_ticks, states=[0x11, 0x10],
                phase_11_duration_range=[5, 20], phase_10_duration=70,
                previous_code_restored=True, unavailable_link_fixture=True,
                byte_11_preserved_through_both_timed_states=True, resumed_decay=resumed_decay,
                class03_control_replaces_state87_with_state05=16,
                common_tail_executed=False)


def main():
    flat=flat_action();banks=[bytearray([0xA0+i]*0x4000) for i in range(8)]
    banks[5],banks[2],banks[0]=bytearray(flat[0x4000:0x8000]),bytearray(flat[0x8000:0xC000]),bytearray(flat[0xC000:])
    memory=RecordedBanks(banks=banks,out7ffd=16);baseline=[bytearray(b) for b in banks];simulator=Simulator(memory);cases=0;timers=Counter()
    for r in range(256):
        for state in range(256):
            memory.recording=False
            for page in (0,2,5):memory.banks[page][:]=baseline[page]
            ix=0xA100;stack=0xBFF8;memory[ix+10]=state
            for k,word in enumerate((cases*73&65535,cases*109&65535,cases*137&65535,0x3FFF)):
                memory[stack+2*k],memory[stack+2*k+1]=word&255,word>>8
            initial=get_registers({'PC':0x62B5,'SP':stack,'AF':cases&65535,'HL':0x1357,'DE':0x2468,'BC':0x369C,
                '^AF':0xDEF0,'^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC,'IX':ix,'IY':0xA140},None,False)
            initial[14],initial[15],initial[26],initial[27]=cases&255,r,cases&1,cases%3
            model=MotionGateMachine(memory.banks,initial);model.enter_timed()
            simulator.registers[:]=initial;memory.writes=[];memory.recording=True;simulator.run(start=0x62B5,stop=0x3FFF);memory.recording=False
            compared=(*range(25),26,27)
            assert all(model.r[i]==simulator.registers[i] for i in compared),(cases,[(i,model.r[i],simulator.registers[i]) for i in compared if model.r[i]!=simulator.registers[i]])
            assert memory.banks==model.banks and Counter(memory.writes)==Counter(model.writes),(cases,'RAM')
            timers[memory[ix+23]]+=1;cases+=1
    assert cases==65536 and set(timers)==set(range(5,21))
    result=dict(passed=True,total_cases=cases,all_initial_R_by_all_old_states=True,timers=dict(timers),
        timed_state_sequence=check_timed_state_sequence(baseline),
        near_motion_callers=check_near_motion_callers(baseline, flat),
        exact_registers_flags_r_sp=True,full_eight_bank_ram_and_write_multiplicity_compared=True,
        restores_three_words_before_outer_RET=True,additional_stack_writes=False,refresh_m1=17,
        complete_input_product_exhausted=False,assembly_executed=False,irq_executed=False,native_execution=False)
    path=ROOT/'Tools/Disasm/Reports/ActionEnterTimedStateVerification.json'
    temporary=path.with_suffix('.json.tmp');temporary.write_text(json.dumps(result,indent=2)+'\n','utf-8');temporary.replace(path)
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
