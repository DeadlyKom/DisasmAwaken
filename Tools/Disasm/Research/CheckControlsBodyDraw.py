"""D21A/D232, реальный выбор малого или большого рисователя после CP 09."""
from collections import Counter
import argparse
import json
import random

from CheckIntro import ROOT
from CheckActionParameterActivation import RecordedBanks
from CheckControlsCircleDispatch import evaluate as dispatch, profiles as dispatch_profiles
from CheckControlsLargeCircle import reference as large
from CheckControlsSmallBodies import reference as small
from CheckControlsTextQueue import base_memory
from CheckMusic import Simulator, get_registers
from CheckScreenUpdate import PortTrace
from ReferenceControlsPointRespawn import cp_flags


class CircleCallObserver(Simulator):
    def __init__(self, memory):
        super().__init__(memory)
        self.wrapper_calls = 0
        self.wrapper_returns = 0
        self.wrapper_initial_R = set()
        original_call, original_ret = self.opcodes[0xCD], self.opcodes[0xC9]

        def call():
            if self.registers[24] != 0xD232:
                original_call()
                return
            # Проверка четырёх исходных байтов обёртки и собственного слова возврата.
            assert bytes(memory[0xD232:0xD236]) == bytes.fromhex('cd36d2c9')
            before = list(self.registers)
            self.wrapper_initial_R.add(before[15])
            original_call()
            after = self.registers
            assert after[24] == 0xD236 and after[12] == (before[12] - 2) & 65535
            assert bytes(memory[after[12]:after[12] + 2]) == bytes.fromhex('35d2')
            assert after[15] == (before[15] & 128) | ((before[15] + 1) & 127)
            assert all(after[i] == before[i] for i in range(len(before)) if i not in (12, 15, 24, 25))
            self.wrapper_calls += 1

        def ret():
            if self.registers[24] != 0xD235:
                original_ret()
                return
            # Проверка снятия внешнего возврата и второй собственной выборки M1.
            before = list(self.registers)
            target = memory[before[12]] | memory[(before[12] + 1) & 65535] << 8
            original_ret()
            after = self.registers
            assert after[24] == target and after[12] == (before[12] + 2) & 65535
            assert after[15] == (before[15] & 128) | ((before[15] + 1) & 127)
            assert all(after[i] == before[i] for i in range(len(before)) if i not in (12, 15, 24, 25))
            self.wrapper_returns += 1

        self.opcodes[0xCD], self.opcodes[0xC9] = call, ret


def reference(banks, initial, x, y, radius, flags, small_mode, large_mode, pattern, background):
    r = list(initial)
    stack = r[12]
    writes = []
    if r[24] in (0xD21A, 0xD227):
        primary = r[24] == 0xD227
        flat = bytearray(0x4000) + banks[5] + banks[2] + banks[1]
        writes.extend(((stack - 2, 0x2A if primary else 0x1D), (stack - 1, 0xD2)))
        child = list(r)
        child[12] -= 2
        r, _, local_writes, path = small(flat, radius, small_mode, x, y, flags, pattern, child, primary=primary)
        for address, value in local_writes:
            if 0xBFF8 <= address <= 0xBFFD:
                address += stack - 0xBFFE - 2
            writes.append((address, value))
        r[1] = cp_flags(r[0], 9)
        if r[0] < 9:
            r[12], r[24] = stack + 2, 0x3FFF
            return r, writes, flat[0x8000:0x8C00], 'small_'+path
        large_mode = int(primary)
        r[:2] = [large_mode, r[1] if primary else 0x44]
        writes.append((0xD18C, large_mode))
    writes.extend(((stack - 2, 0x35), (stack - 1, 0xD2)))
    r[12], r[24] = stack - 2, 0xD236
    state, local_writes, raster, _, path = large(r, x, y, radius, flags, large_mode, background, pattern)
    state[12], state[24] = stack + 2, 0x3FFF
    return state, writes + local_writes, raster, 'large_'+path


def profiles():
    for mode in (0, 1, 2, 3, 4, 255):
        for radius in range(9):
            for x in (0, 1, 119, 120, 127, 128, 255):
                for y in (0, 1, 47, 48, 72, 73, 255):
                    for flags in range(16):
                        yield 0xD21A, x, y, radius, flags, mode
    selected = Counter()
    dummy = get_registers({'SP': 0xBFFE, 'PC': 0xD236}, None, False)
    for x, y, radius, flags, _ in dispatch_profiles():
        if radius < 9:
            continue
        _, _, path = dispatch(dummy, x, y, radius, flags)
        if selected[path] < 64:
            selected[path] += 1
            yield 0xD21A, x, y, radius, flags, selected[path] & 255
            yield 0xD232, x, y, radius, flags, selected[path] & 255
    generator = random.Random(0xD21A)
    for _ in range(2048):
        yield 0xD21A, *(generator.randrange(256) for _ in range(5))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--primary-refresh-only', action='store_true')
    args = parser.parse_args()
    flat = base_memory()
    banks = [bytearray([0xA0 + index] * 0x4000) for index in range(8)]
    banks[5], banks[2], banks[1] = bytearray(flat[0x4000:0x8000]), bytearray(flat[0x8000:0xC000]), bytearray(flat[0xC000:])
    memory = RecordedBanks(banks=banks, out7ffd=17)
    baseline = [bytearray(bank) for bank in memory.banks]
    simulator = CircleCallObserver(memory)
    counts, entries = Counter(), Counter()
    touched = set()
    standard = list(profiles())
    primary_profiles = [(0xD227, *case[1:]) for case in standard if case[0] == 0xD21A]
    cases = standard + primary_profiles
    refresh_seeds, refresh_costs, own_costs = set(), [], Counter()
    if args.primary_refresh_only:
        # Проверка всех начальных R на малом пути и ещё одной серии на большом пути.
        generator = random.Random(0xD227)
        cases = [(0xD227, generator.randrange(256), generator.randrange(256),
                  serial % 9 if serial < 256 else 9 + (serial - 256) % 247,
                  generator.randrange(16), (0, 1, 2, 3, 4, 255)[serial % 6])
                 for serial in range(512)]
    for entry, x, y, radius, flags, mode in cases:
        serial = counts.total()
        stack = (0x9008, 0xBFFE)[serial & 1]
        pattern, background = (serial * 307) & 65535, (serial * 73) & 255
        large_mode = (serial * 109) & 255
        memory.recording = False
        for bank, offset in touched:
            memory.banks[bank][offset] = baseline[bank][offset]
        memory.banks[2][:3072] = bytes([background]) * 3072
        for address, value in ((0xD17D, y), (0xD17E, x), (0xD17F, flags), (0xD180, radius),
                               (0xD18C, large_mode), (0xCEF9, mode), (0xD240, pattern & 255), (0xD241, pattern >> 8),
                               (stack, 255), (stack + 1, 63)):
            memory[address] = value
        initial = get_registers({'AF': serial & 65535, 'HL': 0x1357, 'DE': 0x2468, 'BC': 0x369C,
            '^HL': 0x1234, '^DE': 0x5678, '^BC': 0x9ABC, '^AF': 0xDEF0, 'IX': 0xABCD, 'IY': 0x5C3A,
            'SP': stack, 'PC': entry}, None, False)
        initial[15] = serial & 255
        wanted, writes, raster, path = reference(memory.banks, initial, x, y, radius, flags, mode, large_mode, pattern, background)
        expected = [bytearray(bank) for bank in memory.banks]
        expected[2][:3072] = bytes(raster)
        nonpixel = []
        for address, value in writes:
            bank = 1 if address >= 0xC000 else 2 if address >= 0x8000 else 5
            offset = address & 0x3FFF
            expected[bank][offset] = value
            if bank != 2 or offset >= 3072:
                nonpixel.append((bank, offset, value))
        simulator.registers[:] = initial
        trace = PortTrace(simulator)
        simulator.set_tracer(trace)
        memory.writes = []
        memory.recording = True
        if args.primary_refresh_only:
            # Подсчёт выборок по реально исполняемым opcode, LD R/A,R и HALT требуют отдельного анализа.
            simulator.registers[24] = entry
            total_m1 = own_m1 = 0
            refresh_seeds.add(initial[15])
            while simulator.registers[24] != 0x3FFF:
                pc = simulator.registers[24]
                opcode = memory[pc]
                assert opcode != 0x76, hex(pc)
                if opcode == 0xED:
                    assert memory[pc + 1] not in (0x4F, 0x5F), hex(pc)
                if opcode in (0xDD, 0xFD):
                    assert memory[pc + 1] not in (0xDD, 0xFD, 0xED), hex(pc)
                increment = 2 if opcode in (0xCB, 0xDD, 0xED, 0xFD) else 1
                old_r = simulator.registers[15]
                simulator.run()
                assert simulator.registers[15] == (old_r & 128) | ((old_r + increment) & 127), (hex(pc), old_r)
                total_m1 += increment
                if pc in (0xD227, 0xD22A, 0xD22C, 0xD22D, 0xD22F, 0xD232, 0xD235):
                    own_m1 += increment
                assert total_m1 < 1000000, 'Неожиданный цикл'
            assert own_m1 == (7 if path.startswith('large_') else 3), (path, own_m1)
            wanted[15] = (initial[15] & 128) | ((initial[15] + total_m1) & 127)
            refresh_costs.append(total_m1)
            own_costs[own_m1] += 1
        else:
            simulator.run(start=entry, stop=0x3FFF)
        memory.recording = False
        compared = (*range(25), 26, 27) if args.primary_refresh_only else (*range(15), *range(16, 25), 26, 27)
        assert all(wanted[reg] == simulator.registers[reg] for reg in compared), (serial, hex(entry), radius, x, y, flags, mode, path,
            [(reg, wanted[reg], simulator.registers[reg]) for reg in compared if wanted[reg] != simulator.registers[reg]])
        observed = [item for item in memory.writes if item[0] != 2 or item[1] >= 3072]
        assert Counter(nonpixel) == Counter(observed), (serial, 'nonpixel', path)
        assert all(a == b for a, b in zip(expected, memory.banks)), (serial, 'RAM', path)
        assert not trace.writes and memory.o7ffd == 17
        touched = {(bank, offset) for bank, offset, _ in memory.writes}
        counts[path] += 1
        entries[f'{entry:04X}'] += 1
    assert simulator.wrapper_calls == simulator.wrapper_returns
    assert simulator.wrapper_calls == sum(count for name, count in counts.items() if name.startswith('large_'))
    report = dict(passed=True, total_cases=counts.total(), paths=dict(counts), cases_by_entry=dict(entries),
        original_small_and_large_children_without_stubs=True, exact_registers_except_R=True,
        all_physical_ram_bytes_proved=True, nonpixel_write_multiplicity_proved=True,
        large_fallback_mode_by_entry={'D21A': 0, 'D227': 1}, alternate_small_entry_at_operand=True,
        actual_large_call_frame_preserved=True,
        wrapper_CALL_RET_own_m1=2,wrapper_own_R_step_bit7_and_preserved_registers_checked=True,
        wrapper_calls=simulator.wrapper_calls,wrapper_returns=simulator.wrapper_returns,
        wrapper_initial_R_values=sorted(simulator.wrapper_initial_R),full_child_R_cost_proved=False,
        assembly_executed=False, irq_executed=False, native_execution=False)
    report_path = ROOT / 'Tools/Disasm/Reports/ControlsBodyDrawVerification.json'
    if args.primary_refresh_only:
        assert refresh_seeds == set(range(256))
        report.update(exact_registers_except_R=False, exact_registers_including_R=True,
            every_executed_opcode_R_step_checked=True, initial_R_values=256,
            full_child_R_cost_proved=True, full_M1_range=[min(refresh_costs), max(refresh_costs)],
            own_M1_counts=dict(own_costs), primary_own_small_M1=3,
            primary_own_large_M1=5, common_tail_own_M1=2,
            full_input_product_exhausted=False, refresh_opcode_stream_is_not_independent_algorithm_oracle=True)
        report_path = ROOT / 'Tools/Disasm/Reports/ControlsBodyPrimaryRefreshVerification.json'
    report_path.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
