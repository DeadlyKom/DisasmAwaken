"""Судьба восстановленного AF в двух продолжениях станционного IRQ.

Документация: ../../../Docs/ItemToggle.md#возврат-различающегося-af-в-обработчики-меню
"""
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path

from CheckMapCallbackMouseOrigin import ROOT, check
from CheckInterfaceBit3Purchases import FLAGS
from skoolkit.simulator import Simulator
from skoolkit.simutils import A, F, PC, SP


PANELS = {2: 0x7AAE, 3: 0x7AC4, 4: 0x7D87, 5: 0x7DA9, 6: 0x7DC5, 7: 0x7DF1, 9: 0x7A92}
POP = 0x9C07
RESUME = (0x9C07, 0x9C08, 0x9C0A, 0x9C0C, 0x9C0F, 0x9C10)
CENTER = (0x9EBA, 0xC2DF, 0xC2E0, 0xC2E1, 0xC2E2, 0xC2E3, 0xC2E5, 0xC2E8, 0xC2E9)
BAND = (0xC08A, 0xC093, 0xC094, 0xC097, 0xC09C, 0xC09F, 0xC0A0, 0xC0A1, 0xC0A2, 0xC0A3,
        0xC0A4, 0xBF4E, 0xBF51, 0xBF54, 0xBF56)
# Координаты, запрет обновления, форма, число строк, состояние восстановления, фон и наведение.
POINTER = ((0x6307, 2), (0x9B16, 1), (0x64B3, 2), (0x6501, 1), (0x6548, 1),
           (0x6550, 2), (0x6575, 16), (0x9A8D, 2), (0x9A90, 2))


def pointer(memory):
    return bytes(memory[address + i] for address, size in POINTER for i in range(size))


def panel(key, mask, samples):
    traces = []

    def observe(cpu, mouse, basic, follow):
        memory = cpu.memory
        assert memory.o7ffd == 0x10 and all(not memory.banks[0][off] & 8 for off in FLAGS)
        if mask:
            for off in FLAGS:
                memory.banks[0][off] |= mask
        operations = tuple(cpu.opcodes)
        saved = None

        def wrap(original):
            def execute():
                nonlocal saved
                r = cpu.registers
                pc = r[PC]
                # Проверка пары PUSH/POP в собственном стеке IM2 по ходу каждого кадра.
                if pc == 0x9AF6:
                    assert saved is None and r[SP] == 0x9C3F
                    saved = (r[A], r[F])
                if pc == POP:
                    assert r[SP] == 0x9C3D and saved == (memory[0x9C3E], memory[0x9C3D])
                    traces.append([])
                if traces and len(traces[-1]) < 23:
                    n = len(traces[-1])
                    if n == 1:
                        assert saved == (r[A], r[F])
                        saved = None
                    state = pointer(memory) if n in (1, 6, 14, 20, 21) else None
                    traces[-1].append((pc, memory.o7ffd, tuple(r), state))
                    # Сохранение реальных входов для отдельной проверки всех значений AF.
                    if n == 6 and not mask and pc in (CENTER[0], BAND[0]) and pc not in samples:
                        assert memory.o7ffd & 7 == 0
                        # Копия физических страниц не добавляет чтений в журнал действующих инструкций.
                        image = b''.join(bytes(page) for page in memory.memory)
                        assert len(image) == 65536
                        samples[pc] = (tuple(r), image)
                return original()
            return execute

        try:
            cpu.opcodes[:] = [wrap(op) for op in operations]
            result = follow()
            assert saved is None
            return result
        finally:
            cpu.opcodes[:] = operations

    with redirect_stdout(io.StringIO()):
        result = check(first_press_chord=True, activation_key=key, mouse_observer=observe)
    assert result['observed_callback_target'] == PANELS[key] and len(result['frames']) == 8
    assert result['original_BASIC_intro_station_boot_and_UI_executed'] and not result['trdos_calls_substituted']
    assert result['UI_ISR_entries'] == len(traces)
    return traces, result


def compare(key, samples):
    original, base = panel(key, 0, samples)
    changed, variant = panel(key, 8, samples)
    assert base == variant
    evidence = []
    for interrupt, (first, second) in enumerate(zip(original, changed, strict=True), 1):
        # Сравнение состояния указателя на выходе из POP и при продолжении прерванного кода.
        for i in (1, 6):
            pc, page, regs, ptr = first[i]
            other_pc, other_page, other_regs, other_ptr = second[i]
            assert (pc, page, ptr, regs[2:]) == (other_pc, other_page, other_ptr, other_regs[2:])
        before, after = (trace[1][2][:2] for trace in (first, second))
        if before == after:
            continue
        resume = first[6][0]
        assert resume in (CENTER[0], BAND[0])
        body = CENTER if resume == CENTER[0] else BAND
        if body == BAND and before[0] & 1:
            body = BAND[:4] + (0xC099,) + BAND[4:]
        route = RESUME + body
        assert before[0] ^ after[0] == 8
        assert before[1] ^ after[1] == (12 if resume == CENTER[0] else 0)
        # Поиск первой инструкции, перед которой полные регистры и состояние указателя совпали.
        for i, pc in enumerate(route):
            left, right = first[i], second[i]
            assert left[0] == right[0] == pc and left[1] == right[1]
            assert left[2][2:] == right[2][2:] and left[3] == right[3]
            if i:
                assert (left[2] == right[2]) == (pc == route[-1])
        assert first[len(route)-1][3] is not None
        evidence.append(dict(IRQ=interrupt, resume=resume, AF=[list(before), list(after)],
            equal_registers_before=route[-1], pointer_at_resume_hex=first[6][3].hex()))
    return dict(key=key, callback=PANELS[key], interrupts=len(original), restored_AF_differences=evidence,
                original_disk_sha256=base['original_disk_sha256'], ROM_sha256=base['ROM_sha256'])


def exhaust(entry, saved, code):
    # В отдельной копии меняется только AF сразу после изменяемого JP из ISR.
    seed, image = saved
    body = CENTER if entry == CENTER[0] else BAND
    for pc in (*body, *((0xC099,) if body == BAND else ())):
        raw = bytes.fromhex(code[pc]['hex'])
        assert image[pc:pc + len(raw)] == raw, hex(pc)
    ram = bytearray(image)
    cpu = Simulator(ram)
    r = cpu.registers
    reference = {}
    for af in range(65536):
        ram[:] = image
        r[:] = seed
        r[A], r[F] = divmod(af, 256)
        group = r[A] & 1 if body == BAND else 0
        cpu.run(entry, body[-1])
        if group not in reference:
            reference[group] = (tuple(r), bytes(ram))
        regs, expected = reference[group]
        assert tuple(r) == regs and ram == expected
    if body == BAND:
        assert [memory[0xC0CA:0xC0CC] for _, memory in reference.values()] == [b'\xc0\xc1', b'\xcf\xc1']
    assert all(pointer(memory) == pointer(image) for _, memory in reference.values())
    return dict(entry=entry, stop_before=body[-1], AF_cases=65536,
        distinct_register_and_RAM_outcomes=len(reference), initial_memory_sha256=sha256(image).hexdigest(),
        varying_AF_outcomes=[dict(A_bit0=group if body == BAND else None,
            memory_sha256=sha256(memory).hexdigest(),
            changed_bytes=[i for i, (x, y) in enumerate(zip(image, memory, strict=True)) if x != y])
            for group, (_, memory) in reference.items()])


def main():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    slots = {e['slot']: e['offset'] for e in manifest['entries']}
    flow = (ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    code = {row['address']: row for g in json.loads(flow) if g['name'] == 'Station' for row in g['instructions']}
    for pc in (*RESUME, *CENTER, *BAND, 0xC099, 0x9AF6, 0x9EB9, 0xC089):
        raw = bytes.fromhex(code[pc]['hex'])
        start = slots[code[pc]['slot']] + code[pc]['offset']
        assert disk[start:start + len(raw)] == raw
    profiles, samples = [], {}
    for key in PANELS:
        profile = compare(key, samples)
        assert profile['original_disk_sha256'] == manifest['sha256']
        profiles.append(profile)
        print(key, profile['interrupts'], len(profile['restored_AF_differences']), flush=True)
    assert set(samples) == {CENTER[0], BAND[0]}
    resumes = Counter(case['resume'] for p in profiles for case in p['restored_AF_differences'])
    assert set(resumes) == set(samples)
    result = dict(passed=True, source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow).hexdigest(),
        helpers={name: sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                 for name in ('CheckMapCallbackMouseOrigin.py', 'CheckBootBankFileReads.py',
                              'CheckInterfaceBit3Purchases.py')},
        paired_profiles=profiles, paired_interrupts=sum(p['interrupts'] for p in profiles),
        different_AF_by_resume=resumes, pointer_fields=POINTER, flags_or_mask=8, altered_slots=len(FLAGS),
        replay=[exhaust(pc, samples[pc], code) for pc in sorted(samples)],
        all_AF_in_replay_only=True, replay_interrupts=False, assembly_executed=False,
        global_bit3_role_proved=False, native_execution=False)
    output = ROOT / 'Tools/Disasm/Reports/ItemBit3InterruptResumeVerification.json'
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(dict(passed=True, differing_resumes=dict(resumes), paired_interrupts=result['paired_interrupts']))


if __name__ == '__main__':
    main()
