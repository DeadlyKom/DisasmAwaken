"""Перенос купленного идентификатора целей и выбор значков радара.

Документация: ../../../Docs/ControlsObjectProjection.md#выбор-значка-после-покупки-идентификатора
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckBootBankFileReads import check_intro_transition, watch_addresses
from CheckControlsLegacySectorRead import run_with_rom
from CheckStationFlightCycle import DISK, ROOT, payload, purchase_equipment
from CheckStationMapStackOrigin import observer_controls
from skoolkit.simutils import H, L, IXh, IXl, PC, SP


def check():
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    controls = payload(23)
    assert controls[0xB28:0xB2B] == bytes.fromhex('7E 23 66')
    table = controls[0xB7F:0xBA7]
    tails = {0xE68D + 6 * phase + offset for phase in range(8) for offset in range(2, 6)}
    watched = dict.fromkeys(set(range(0xE65D, 0xE685)) | tails, 1)

    def profile(cpu, ports, basic_rom, dos_rom, set_rom, *, mark_context, buy):
        memory, regs = cpu.memory, cpu.registers
        assert not mark_context and memory[0x9849] == 6 and memory[0x98A9] == 255
        assert int.from_bytes(bytes(memory[0x984E:0x9850]), 'little') == 2000
        # Один допустимый корабль в обеих фикстурах, сам код оснащения не задаётся.
        memory[0x9849] = 0
        purchase = None
        if buy:
            messages, credits = purchase_equipment(cpu, 27)
            assert messages == [] and credits == 200
            purchase = dict(row=27, messages=messages, credits=credits)
        code = 254 if buy else 255
        assert memory[0x98A9] == code
        cpu.set_tracer(ports)
        regs[PC] = 0x7E5A
        run_with_rom(cpu, basic_rom, dos_rom, set_rom, 0xA82D, step_limit=10000000)
        set_rom(basic_rom)
        cpu.run(0xA82D, 0xA85E, interrupts=True)
        assert memory[0x9BCB] == 0 and memory[0x9C2B] == code
        assert bytes(memory.banks[1][0x265D:0x2685]) == table
        observed = Counter()

        load_from_hl = cpu.opcodes[0x7E]

        def pointer_read():
            if regs[PC] == 0xE606 and memory.o7ffd & 7 == 1:
                record = regs[IXh] << 8 | regs[IXl]
                assert 0xA100 <= record < 0xA740 and (record - 0xA100) % 64 == 0
                class_code = memory.banks[2][record + 0x12 - 0x8000]
                pointer_field = regs[H] << 8 | regs[L]
                index = class_code & 127 if buy else 1
                assert index < 20 and pointer_field == 0xE65D + 2 * index
                observed[class_code, pointer_field] += 1
            load_from_hl()

        cpu.opcodes[0x7E] = pointer_read
        try:
            with watch_addresses(cpu, watched, watched) as accesses:
                for _ in range(64):
                    cpu.run(0xA85E, 0xA85E, interrupts=True)
                    assert (regs[SP], memory.o7ffd) == (0xBFFC, 16)
        finally:
            cpu.opcodes[0x7E] = load_from_hl
        expected = Counter()
        for (_, pointer), count in observed.items():
            expected['read', pointer, 0xE606] += count
            expected['read', pointer + 1, 0xE608] += count
        assert observed and Counter(accesses) == expected, (observed, Counter(accesses) - expected)
        assert memory[0x9C2B] == code
        return dict(purchase=purchase, complete_frames=64, code_at_station=code,
            code_after_flight=memory[0x9C2B], tail_accesses=0,
            pointer_reads=[dict(ClassCode=class_code, address=address, count=count)
                           for (class_code, address), count in sorted(observed.items())])

    def run(buy):
        def flight(*args, **kwargs):
            return profile(*args, **kwargs, buy=buy)

        return check_intro_transition(basic, dos, 0, mark_context=False,
                                      flight_check=flight)['flight_transition']

    control, purchased = run(False), run(True)
    common = {row['ClassCode'] for row in control['pointer_reads']} & {
              row['ClassCode'] for row in purchased['pointer_reads']}
    assert common == {0x12}
    assert control['pointer_reads'] == [dict(ClassCode=0x12, address=0xE65F, count=57)]
    assert purchased['pointer_reads'] == [dict(ClassCode=0x12, address=0xE681, count=57)]
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        profiles=dict(absent=control, purchased=purchased), observed_classes_in_both=sorted(common),
        observer_controls=observer_controls(basic, watched),
        ship_model_prepared=0, starting_credits_from_original=True, equipment_byte_assigned=False,
        purchase_uses_original_LANG=True, departure_entry_prepared=True,
        TRDOS_calls_substituted=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = check()
    (ROOT / 'Tools/Disasm/Reports/TargetIdentityPurchaseFlightVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result['profiles'], ensure_ascii=False))
