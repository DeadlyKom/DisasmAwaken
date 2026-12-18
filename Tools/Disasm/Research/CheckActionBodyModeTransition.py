"""Три входа 6727, 6742 и 6765 до границ общего обработчика 6780."""
from collections import Counter
from itertools import product
import json

from CheckActionParameterActivation import flat_action
from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers
from ReferenceActionFoldedRandom import step
from ReferenceControlsPointRespawn import cp_flags, refresh
from skoolkit.simutils import A, F, H, L, R, xB, xH, T


def main():
    baseline = flat_action()
    baseline[0xBFFE:0xC000] = [255, 63]
    counts = Counter()
    costs = Counter()

    def check(entry, mode, seed, fold, words):
        memory = baseline.copy()

        def word(buffer, address, value):
            buffer[address:address + 2] = [value & 255, (value >> 8) & 255]

        memory[0x9B81] = mode
        word(memory, 0xEBF6, seed)
        memory[0xEBF8] = fold
        for address, value in zip((0x9B70, 0x9B73, 0x9B76), words):
            word(memory, address, value)
        serial = seed ^ fold ^ words[1] ^ mode
        initial = get_registers({
            'PC': entry, 'SP': 0xBFFE, 'HL': 0x1234, 'DE': 0xD80E, 'BC': 0x5678,
            'AF': (0xB700 | (serial & 255)), '^HL': 0x91E6, '^DE': 0x3982,
            '^BC': 0x8F43, '^AF': 0xD135, 'IX': 0x57AC, 'IY': 0x6E27,
        }, None, False)
        initial[R] = serial & 255
        expected = list(initial)
        wanted = memory.copy()
        destination = 0x688A
        if entry == 0x6765:
            outcome = 'subtract'
            destination = 0x679B
            for address, value in zip((0x9B70, 0x9B73, 0x9B76), words):
                word(wanted, address, value - 48)
            # Последнее ADD HL,BC относится ко второй компоненте, а не к третьей.
            value = words[1]
            result = (value - 48) & 0xFFFF
            expected[H:L + 1] = result.to_bytes(2, 'big')
            expected[2:4] = b'\xFF\xD0'
            expected[F] = ((initial[F] & 0xC4) | ((result >> 8) & 0x28)
                           | (0x10 if (value & 0xFFF) + 0xFD0 >= 0x1000 else 0)
                           | int(value >= 48))
            m1 = 11
        elif entry == 0x6727 and mode == 2:
            outcome = 'mode_2_return'
            destination = 0x3FFF
            expected[A:F + 1] = (2, cp_flags(2, 2))
            m1 = 3
        else:
            m1 = 70
            if entry == 0x6727:
                m1 += 11
                wanted[0x9B81] = 1
                wanted[0x7B6B] = 255
                seed, fold = 0x1527, 0x13
            value = step(seed, fold)
            word(wanted, 0xEBF6, value['word'])
            wanted[0xEBF8] = value['fold']
            word(wanted, 0xBFFA, value['word'])
            word(wanted, 0xBFFC, 0x6745)
            high, low = divmod(value['word'], 256)
            expected[H:L + 1] = (high, low)
            expected[xB:xH + 2] = (0, value['mixed_low'] & 255, high, low, 0xEB, 0xF6)
            expected[A:F + 1] = (high, cp_flags(high, 0x87))
            if high == 0x87:
                m1 += 3
                expected[A:F + 1] = (low, cp_flags(low, 0x46))
            outcome = 'wait'
            if value['word'] == 0x8746:
                m1 += 7
                outcome = 'activate'
                expected[A] = 2
                expected[H:L + 1] = (0x60, 0)
                wanted[0x9B81] = 2
                for address in (0x9B70, 0x9B73, 0x9B76):
                    word(wanted, address, 0x6000)
        sim = Simulator(memory)
        sim.registers[:] = initial
        for _ in range(150):
            if sim.registers[PC] in (0x688A, 0x679B, 0x3FFF):
                break
            sim.run()
        context = (entry, mode, seed, fold, words, outcome)
        expected[PC] = destination
        expected[SP] = 0xC000 if outcome == 'mode_2_return' else 0xBFFE
        expected[R] = refresh(initial[R], m1)
        compared = (*range(13), *range(14, T), 26, 27, 28)
        assert all(sim.registers[index] == expected[index] for index in compared), (
            context, [(index, sim.registers[index], expected[index]) for index in compared
                      if sim.registers[index] != expected[index]])
        assert memory == wanted, (context, [(i, a, b) for i, (a, b) in enumerate(zip(memory, wanted)) if a != b][:8])
        counts[outcome] += 1
        costs[entry, m1] += 1

    for mode in range(256):
        check(0x6727, mode, 0x5678, 0xA5, (0x1234, 0x8765, 0xFEDC))
    seed, fold = 0x1527, 0x13
    for number in range(1, 500001):
        next_state = step(seed, fold)
        if next_state['word'] == 0x8746:
            break
        seed, fold = next_state['word'], next_state['fold']
    assert (number, seed, fold) == (41862, 0x6D55, 0x7B)
    hit = seed
    for fold, seed in product(range(256), (0, 1, 0xFFFF, hit)):
        check(0x6742, 1, seed, fold, (0x1234, 0x8765, 0xFEDC))
    for word in range(65536):
        check(0x6765, 2, 0, 0, (word, word ^ 0x5555, word ^ 0xAAAA))
    assert set(counts) == {'subtract', 'mode_2_return', 'wait', 'activate'}
    report = dict(passed=True, total_cases=counts.total(), outcomes=dict(counts),
                  first_hit_from_reset_in_uninterrupted_stream=number,
                  exact_registers_flags_SP_and_R=True,
                  model_m1=[dict(entry=entry, M1=m1, cases=count)
                            for (entry, m1), count in sorted(costs.items())],
                  stopped_at_common_continuation=True, assembly_executed=False, native_execution=False)
    payload = json.dumps(report, indent=2) + '\n'
    (ROOT / 'Tools/Disasm/Reports/ActionBodyModeTransitionVerification.json').write_text(payload, encoding='utf-8')
    print(payload)


if __name__ == '__main__':
    main()
