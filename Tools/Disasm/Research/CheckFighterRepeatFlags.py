"""Полный байт повтора, перенос заголовка и договор AdvanceFighterStep.

Документация: ../../../Docs/ArchiveEngineAnimation.md#полный-байт-повтора-и-договор-счётчика
"""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

from CheckArchiveEngineSource import DISK_OFFSET, PHYSICAL_SIZE, compare_source
from CheckMusic import ROOT, Simulator, get_registers, PC, SP
from skoolkit.simutils import A, F, R, T
from FighterAssetData import original, decode


class Writes(bytearray):
    recording = False

    def __setitem__(self, address, value):
        if self.recording:
            assert isinstance(address, int)
            self.writes.append((address, value))
        super().__setitem__(address, value)


def cp_flags(a, b):
    result = (a - b) & 255
    return (result & 128) | (b & 0x28) | 2 | (64 if result == 0 else 0) | ((a ^ b ^ result) & 16) | \
        (4 if (a ^ b) & (a ^ result) & 128 else 0) | int(a < b)


def check_original_repeat_periods(cpu, memory, baseline, bar, pointers, groups):
    repeats = {group['offset']: group for group in groups if bar[group['offset'] + 1] == 0x40}
    profiles = []
    for action, offset in enumerate(pointers):
        if offset not in repeats:
            continue
        group = repeats[offset]
        repeat_index = bar[offset + 2]
        delays = [bar[record['offset']] or 256 for record in group['records']]
        count = len(delays)
        first_boundary = sum(delays)
        repeat_period = sum(delays[repeat_index:])
        for state in (0x4842, 0x4895):
            memory[:] = baseline
            memory[state + 5], memory[state + 6] = action, 255
            memory[state + 15], memory[state + 0x4E] = 0, 0
            initial = get_registers(dict(SP=0x7FFE, IX=state, IY=0x5C3A), None, False)

            def invoke(address):
                cpu.registers[:] = initial
                cpu.run(start=address, stop=0x3FFF)
                assert cpu.registers[SP] == 0x8000

            invoke(0x427B)
            assert memory[state + 6] == action and memory[state + 29] == 0x40
            assert memory[state + 15] == 0 and memory[state + 16] == delays[0] & 255
            index, remaining = 0, delays[0]
            boundaries = []
            for tick in range(1, first_boundary + 2 * repeat_period + 1):
                remaining -= 1
                pending = remaining == 0
                if pending:
                    index += 1
                    if index == count:
                        index = repeat_index
                        boundaries.append(tick)
                    remaining = delays[index]
                invoke(0x41F8)
                assert memory[state + 0x4D] == pending and memory[state + 15] == index
                assert memory[state + 5] == action and memory[state + 29] == 0x40
                invoke(0x427B)
                assert memory[state + 0x4D] == 0 and memory[state + 16] == remaining & 255
            assert boundaries == [first_boundary + period * repeat_period for period in range(3)]
            profiles.append(dict(action=action, fighter_state=state, source_header=offset,
                physical_delays=delays, repeat_index=repeat_index, first_boundary=first_boundary,
                periodic_calls=repeat_period, reached_boundaries=boundaries))
    assert len(profiles) == 2 * len(repeats) == 10
    return profiles


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    raw = disk[DISK_OFFSET:DISK_OFFSET + PHYSICAL_SIZE]
    instructions = []
    assert compare_source(raw, instructions_out=instructions) == (1325, 653)
    code = dict(instructions)
    flags_sites = [(pc, op) for pc, op in instructions if 'IX+#1D)' in op]
    assert flags_sites == [(0x4218, 'BIT#6,(IX+#1D)'), (0x42E2, 'LD(IX+#1D),A')]
    bar, banks = original()
    pointers, groups, _, _ = decode(bar, banks)
    entry = next(row for row in manifest['entries'] if row['slot'] == 39)
    assert bar == disk[entry['offset']:entry['offset'] + len(bar)]
    memory = Writes(65536)
    memory[0x4000:0x4000 + len(raw)] = raw
    memory[0xC000:0xC000 + len(bar)] = bar
    memory[0xD000:0xD000 + len(bar)] = bar
    memory[0x7FFE:0x8000] = bytes.fromhex('ff3f')
    cpu = Simulator(memory)
    # Подготовка маски двух бойцов исходным префиксом запуска, до выбора режима памяти.
    cpu.run(start=0x4000, stop=0x4012)
    baseline = bytes(memory)
    # Положительный контроль включает запись прежнего значения, она тоже должна наблюдаться.
    probe = Writes(65536); probe[0x3000:0x3003] = bytes.fromhex('320070')
    probe.writes = []; probe.recording = True
    test_cpu = Simulator(probe); test_cpu.registers[PC] = 0x3000; test_cpu.run()
    assert probe.writes == [(0x7000, 0)]
    profiles = (
        ('new_request', 2, 0, 83, 3, 4), ('wait_zero', 0, 0, 0, 3, 4),
        ('wait_two', 0, 0, 2, 3, 4), ('advance', 0, 0, 1, 0, 4),
        ('group_end', 0, 0, 1, 3, 4), ('index_wrap', 0, 0, 1, 255, 4),
        ('zero_count', 0, 0, 1, 255, 0))
    refresh_costs = defaultdict(set)
    cases = 0
    for state in (0x4842, 0x4895):
        for name, request, loaded, ticks, index, count in profiles:
            for flags in range(256):
                memory.recording = False; memory[:] = baseline
                for offset, value in ((5, request), (6, loaded), (16, ticks), (15, index),
                                      (24, count), (29, flags), (72, 1), (77, 0x80), (79, 7)):
                    memory[state + offset] = value
                initial = get_registers(dict(SP=0x7FFE, HL=0x1357, DE=0x247A, BC=0x36C9,
                    AF=0xA55A, IX=state, IY=0x5C3A, **{'^HL':0x369C, '^DE':0x47AD,
                    '^BC':0x58BE, '^AF':0x69CF}), None, False)
                initial[R] = flags; initial[14] = flags ^ 0xAA
                initial[26], initial[27] = flags & 1, flags % 3
                initial[PC] = 0x41F8
                cpu.registers[:] = initial
                expected = bytearray(memory)
                writes = []
                af = (1, cp_flags(request, loaded))
                if request != loaded:
                    writes.append((state + 77, 1))
                else:
                    remaining = (ticks - 1) & 255
                    writes.append((state + 16, remaining))
                    af = (remaining, 2 | (remaining & 0xA8) | (64 if remaining == 0 else 0)
                          | (16 if ticks & 15 == 0 else 0) | (4 if ticks == 128 else 0))
                    if ticks == 1:
                        next_index = (index + 1) & 255
                        writes += [(state + 77, 1), (state + 15, next_index)]
                        af = (next_index, cp_flags(next_index, count))
                        if next_index >= count:
                            if flags & 64:
                                af = (1, 16 | (((state + 29) >> 8) & 0x28))
                                writes.append((state + 15, 1))
                            else:
                                af = (0, 0x44)
                                writes += [(state + 5, 7), (state + 15, 0)]
                for address, value in writes:
                    expected[address] = value
                memory.writes = []; memory.recording = True
                m1 = 0
                for _ in range(64):
                    pc = cpu.registers[PC]
                    if pc == 0x3FFF: break
                    assert 0x41F8 <= pc < 0x4236 and pc in code
                    m1 += 2 if memory[pc] in (0xCB, 0xDD, 0xED, 0xFD) else 1
                    cpu.run()
                else: raise AssertionError('Счётчик не вернулся')
                memory.recording = False
                wanted = initial.copy(); wanted[A], wanted[F] = af
                wanted[R] = (flags & 128) | ((flags + m1) & 127)
                wanted[PC], wanted[SP] = 0x3FFF, 0x8000
                assert all(value == wanted[i] for i, value in enumerate(cpu.registers) if i != T), (name, flags, af)
                assert bytes(memory) == expected and memory.writes == writes
                refresh_costs[name + ('_repeat' if flags & 64 else '_next')].add(m1)
                cases += 1
    header_cases = whole_action_cases = 0
    whole_M1 = set()
    whole_write_addresses = set()

    def check_applied_registers(state, initial):
        r = cpu.registers
        step = int.from_bytes(memory[state+25:state+27],'little') + 14*memory[state+15]
        destination = int.from_bytes(memory[state+3:state+5],'little')
        calculated = (0x7700 + int.from_bytes(memory[0x4A4B:0x4A4D],'little') *
                      ((memory[state+28]+memory[0x4A59])&255) + memory[state+27]) & 65535
        assert destination == calculated
        assert r[6]*256+r[7] == r[4]*256+r[5] == destination
        assert (r[2],r[3],r[A]) == (0,memory[(step+7)&65535],0)
        assert all(r[i] == initial[i] for i in (*range(18,24),8,9,10,11,14,26,27))
    # Проверка всей передачи байта до первого ApplyFighterStep, без исполнения кадрового рисователя.
    for state, bar_base in ((0x4842, 0xC000), (0x4895, 0xD000)):
        for action, offset in enumerate(pointers):
            cache, whole_cache = {}, {}
            for flags in (0, 64, *[v for v in range(256) if v not in (0, 64)]):
                memory[:] = baseline
                memory[state + 5], memory[state + 6] = action, 255
                memory[state + 15], memory[state + 0x4E] = 0, 0
                header_flag = bar_base + offset + 1
                memory[header_flag] = flags
                initial = get_registers(dict(PC=0x427B,SP=0x7FFE,IX=state,IY=0x5C3A,
                    HL=0x1357,DE=0x247A,BC=0x36C9,AF=0xA55A,
                    **{'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF}),None,False)
                initial[14],initial[26],initial[27] = 0x80,1,2
                cpu.registers[:] = initial
                header_initial_R = cpu.registers[R]
                memory.writes = []; memory.recording = True
                trace = []
                for _ in range(256):
                    pc = cpu.registers[PC]
                    if pc == 0x4309: break
                    assert pc in code
                    trace.append(pc); cpu.run()
                else: raise AssertionError('Заголовок не подключён')
                assert memory[state + 29] == flags
                normalized = bytearray(memory)
                normalized[header_flag] &= 64; normalized[state + 29] &= 64
                observed = (tuple(cpu.registers), tuple(trace), bytes(normalized))
                if flags in (0, 64): cache[flags] = observed
                else: assert observed == cache[flags & 64]
                header_cases += 1
                # Исполнение настоящего продолжения с исходным полным байтом, нормализуется только снимок для сравнения.
                for _ in range(512):
                    pc = cpu.registers[PC]
                    if pc == 0x3FFF: break
                    assert pc in code
                    trace.append(pc); cpu.run()
                else: raise AssertionError('Полное применение действия не вернулось')
                memory.recording = False
                assert cpu.registers[SP] == 0x8000 and memory[state + 29] == flags
                check_applied_registers(state,initial)
                assert all(state <= address < state+0x53 or address == 0x4A57
                           or 0x7FFA <= address <= 0x7FFD for address,_ in memory.writes)
                whole_write_addresses.update(address for address,_ in memory.writes)
                normalized = bytearray(memory)
                normalized[header_flag] &= 64; normalized[state + 29] &= 64
                observed = (tuple(cpu.registers), tuple(trace), bytes(normalized))
                if flags in (0,64): whole_cache[flags] = observed
                else: assert observed == whole_cache[flags & 64]
                cost = sum(2 if memory[pc] in (0xCB,0xDD,0xED,0xFD) else 1 for pc in trace)
                assert cpu.registers[R] == (header_initial_R & 128) | ((header_initial_R + cost) & 127)
                whole_M1.add(cost)
                whole_action_cases += 1
    pending_cases = 0
    for state, bar_base in ((0x4842,0xC000),(0x4895,0xD000)):
        pending_reference = None
        for pending in range(256):
            memory[:] = baseline
            memory[state+5],memory[state+6],memory[state+15] = 0,0,0
            memory[state+0x19:state+0x1B] = (bar_base+pointers[0]+4).to_bytes(2,'little')
            memory[state+0x4D] = pending
            initial = get_registers(dict(PC=0x427B,SP=0x7FFE,HL=0x1357,DE=0x247A,
                BC=0x36C9,AF=0xA55A,IX=state,IY=0x5C3A,
                **{'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF}),None,False)
            before = bytes(memory); cpu.registers[:] = initial
            trace = []
            for _ in range(512):
                pc = cpu.registers[PC]
                if pc == 0x3FFF: break
                assert pc in code
                trace.append(pc); cpu.run()
            else: raise AssertionError('Ожидающее применение не вернулось')
            if pending == 0:
                wanted = initial.copy(); wanted[A],wanted[F] = 0,0x44
                wanted[SP],wanted[PC],wanted[R] = 0x8000,0x3FFF,9
                assert bytes(memory) == before
                assert all(value == wanted[i] for i,value in enumerate(cpu.registers) if i != T)
            else:
                assert memory[state+0x4D] == 0 and cpu.registers[SP] == 0x8000
                check_applied_registers(state,initial)
                observed = (tuple(cpu.registers),tuple(trace),bytes(memory))
                if pending == 1: pending_reference = observed
                else: assert observed == pending_reference
            pending_cases += 1
    return dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        documented_source_sha256={name:sha256((ROOT/'Source/ArchiveEngine'/name).read_bytes()).hexdigest()
            for name in ('AdvanceFighterStep.asm','ApplyFighterAction.asm')},
        source_comparison=[1325,653], original_indexed_ActionFlags_sites=flags_sites,
        state_addresses=[0x4842,0x4895], full_flag_domain=list(range(256)),
        counter_cases=cases, header_copy_cases=header_cases, pointer_actions=len(pointers),
        original_opponent_mask_initializer_stop=0x4012,
        whole_action_return_cases=whole_action_cases,
        whole_action_observed_M1=sorted(whole_M1),
        whole_action_register_destination_formula_and_preserved_registers_checked=True,
        whole_action_CPU_write_address_union=sorted(whole_write_addresses),
        whole_action_writes_only_current_record_ViewColumn_and_four_stack_bytes=True,
        whole_action_unknown_bits_only_in_input_and_copied_flags=True,
        original_repeat_period_profiles=check_original_repeat_periods(cpu, memory, baseline, bar, pointers, groups),
        whole_action_initial_LoadedAction=255, whole_action_initial_StepIndex=0,
        same_action_all_FramePending_values_cases=pending_cases,
        same_action_pending_zero_RAM_and_all_registers_except_T_checked=True,
        same_action_all_nonzero_pending_values_identical_to_one=True,
        whole_action_all_inputs_and_native_reachability_proved=False,
        header_prefix_stop=0x4309, all_registers_except_T_full_RAM_and_counter_write_sequence_checked=True,
        counter_M1_by_profile={name:sorted(values) for name,values in refresh_costs.items()},
        header_prefix_unknown_bits_only_in_input_and_copied_flags=True,
        same_value_write_observer_control=True, all_direct_indirect_or_external_writers_exhausted=False,
        originally_unset_bits_global_roles_proved=False, IRQ_executed=False,
        assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/FighterRepeatFlagsVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('counter_cases','header_copy_cases',
        'whole_action_return_cases','whole_action_observed_M1','counter_M1_by_profile')}))
