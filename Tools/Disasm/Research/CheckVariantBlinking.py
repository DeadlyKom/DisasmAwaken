"""Все указатели ресурса и все маски Selected, исходные команды и полный контекст.

Документация: ../../../Docs/AnimatedVariants.md
"""
import json
from CheckAnimatedVariants import ROOT, make_context, sbc16_flags
from CheckPreviewCoordinateMultiply import Memory
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers
from PackedRefreshTrace import PackedRefreshTrace


def main():
    _, source, _ = make_context()
    memory = Memory([0] * 65536)
    memory[0xC000:0xC000 + len(source)] = source
    memory[0x7FFE:0x8000] = [255, 63]
    sim = Simulator(memory)
    initial = get_registers({'SP': 0x7FFE, 'HL': 0x1357, 'DE': 0x247A,
        'BC': 0x36C9, 'AF': 0x5A5D, 'IX': 0x2468, 'IY': 0x5C3A,
        '^HL': 0x369C, '^DE': 0x47AD, '^BC': 0x58BE, '^AF': 0x69CF}, None, False)
    flow = json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    rows = [row for region in flow if region['name'] == 'Map'
            for row in region['instructions'] if 0xC76E <= row['address'] < 0xC781]
    for row in rows:
        code = bytes.fromhex(row['hex'])
        offset = row['address'] - 0xC000
        assert bytes(source[offset:offset + len(code)]) == code
    refresh = PackedRefreshTrace(rows, 0)
    cases = 0
    seeds = set()
    outcomes = {'other': 0, 'selected_on': 0, 'selected_off': 0}
    # Проверка полного слова указателя, сам ресурс не читается и может лежать вне bitmap.
    for resource in range(65536):
        patterns = range(256) if resource == 0xCD93 else ((resource * 73) & 255,)
        for pattern in patterns:
            memory.recording = False
            memory[0xC777] = pattern
            sim.registers[:] = initial
            r = sim.registers
            r[6:8] = [resource >> 8, resource & 255]
            r[0] = (resource * 29 + pattern) & 255
            r[1] = (resource + pattern) & 255
            seed = cases & 255
            r[15] = seed
            r[14] = seed ^ 0xA5
            r[26] = seed & 1
            r[27] = seed % 3
            r[24] = 0xC76E
            before = r.copy()
            seeds.add(seed)
            memory.writes = []
            memory.recording = True
            refresh.initial_r = seed
            refresh.m1 = refresh.steps = 0
            refresh.prefix_counts.clear()
            refresh.instructions[0xC776] = bytes((0x3E, pattern))
            # Проверка каждой исходной команды, включая входной изменяемый операнд маски.
            for _ in range(12):
                if r[24] == 0x3FFF:
                    break
                refresh.before(memory, r[24], r[15])
                sim.run()
                refresh.after(r[15])
            else:
                raise AssertionError('Не завершён выбор мигающего ресурса')
            selected = resource == 0xCD93
            rotated = ((pattern >> 1) | (pattern << 7)) & 255
            out_hl = 0xCD03 if selected and not pattern & 1 else resource
            difference = (resource - 0xCD93) & 65535
            total = difference + 0xCD93
            flags = ((sbc16_flags(resource, 0xCD93, 0) & 0xC4)
                     | ((resource >> 8) & 0x28)
                     | (0x10 if (difference & 0xFFF) + 0xD93 > 0xFFF else 0)
                     | int(total > 65535))
            if selected:
                flags = (flags & 0xC4) | (rotated & 0x28) | (pattern & 1)
            cost = 6 if not selected else 10 if pattern & 1 else 12
            refresh.finish(r[15])
            assert refresh.m1 == cost and refresh.steps == cost - 1
            wanted = before.copy()
            wanted[0:2] = [rotated if selected else before[0], flags]
            wanted[4:8] = [0xCD, 0x93, out_hl >> 8, out_hl & 255]
            wanted[12] = 0x8000
            wanted[24] = 0x3FFF
            wanted[15] = (seed & 128) | ((seed + cost) & 127)
            assert all(r[index] == wanted[index] for index in range(len(r)) if index != 25)
            assert memory.writes == ([(0xC777, rotated)] if selected else [])
            assert memory[0xC777] == (rotated if selected else pattern)
            assert bytes(memory[0x7FFE:0x8000]) == bytes([255, 63])
            outcomes['other' if not selected else 'selected_on' if pattern & 1 else 'selected_off'] += 1
            cases += 1
    assert seeds == set(range(256)) and cases == 65791
    report = dict(passed=True, cases=cases, outcomes=outcomes,
        all_65536_resource_pointers=True, all_256_masks_for_Selected=True,
        all_initial_R_values=True, every_instruction_R_and_original_bytes_checked=True,
        input_mutable_mask_operand_checked=True, exact_all_registers_except_T=True,
        exact_only_mask_write_when_selected=True, M1_other=6, M1_selected_on=10,
        M1_selected_off=12, R_bit7_and_varied_I_IM_IFF_preserved=True,
        calls_stubbed=False, irq_executed=False, native_execution=False,
        assembly_executed=False)
    (ROOT/'Tools/Disasm/Reports/VariantBlinkingVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
