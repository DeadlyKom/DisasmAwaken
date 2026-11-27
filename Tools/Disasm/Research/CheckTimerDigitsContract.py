"""Два столбца таймера, включая пересечение нештатной цифры A с буфером.

Документация: ../../../Docs/ArchiveEngineTimerRaster.md#полный-договор-двух-цифр
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckTimerGlyphContract import Memory, subtract_flags
from CheckMusic import ROOT, Simulator, get_registers
from InspectZ80 import decoder
from skoolkit.simutils import A, F, B, C, D, E, H, L, IXh, IXl, PC, SP, R, T, I, IFF, IM, xA, xF


def main():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    engine = disk[0x8B100:0x8C15B]
    assert (ROOT / 'Tools/Disasm/Extracted/Archived/46_ENGINE.C.sectors.bin').read_bytes()[:len(engine)] == engine
    baseline = [(address * 19 ^ address >> 7 ^ 0x96) & 255 for address in range(65536)]
    baseline[0x4000:0x4000 + len(engine)] = engine
    baseline[0xBFFE:0xC000] = [255, 63]
    decoded = decoder(baseline).disassemble(0x4A95, 0x4AD5, 'h')
    assert len(decoded) == 30 and decoded[-1].operation == 'RET'
    calls = [item for item in decoded if item.operation.startswith('CALL ')]
    assert [list(item.bytes) for item in calls] == [[0xCD, 0xD5, 0x4A]] * 2
    memory = Memory(baseline)
    cpu = Simulator(memory, config={'fast_ldir': False, 'fast_djnz': False})
    strides = (0, 1, 32, 92, 256, 0x7FFF, 0x8000, 0x8001, 0xFFFF)
    cases = valid_bcd = low_A = high_A = 0
    for seconds in range(256):
        for stride in strides:
            destination = 0xF000
            targets = {(destination + column - row * stride) & 65535
                       for column in (0, 1) for row in range(16)}
            protected = set(range(0x4A95, 0x4AF2)) | set(range(0x4C68, 0x4C8B))
            protected |= {0x4A4B, 0x4A4C, 0xBFFC, 0xBFFD, 0xBFFE, 0xBFFF}
            assert not targets & protected and min(targets) >= 0x4000
            for profile in (0, 1):
                memory.recording = False
                memory[:] = baseline
                memory[0x4A4B:0x4A4D] = [stride & 255, stride >> 8]
                memory[0x4C88:0x4C8B] = [destination & 255, destination >> 8, seconds]
                memory[0x4C68:0x4C88] = [(row * 37 + profile * 113) & 255 for row in range(32)]
                initial = get_registers(dict(PC=0x4A95, SP=0xBFFE, HL=0x1357, DE=0x2468,
                    BC=0x579B, AF=seconds * 257, IX=0xABCD, IY=0x5C3A,
                    **{'^HL':0x3579, '^DE':0x468A, '^BC':0x579B, '^AF':0xA55A}), None, False)
                initial[R], initial[T], initial[I] = seconds, 0x34567, seconds
                initial[IFF], initial[IM] = seconds & 1, seconds % 3
                expected, writes = list(memory), []
                for column, digit in enumerate((seconds >> 4, seconds & 15)):
                    before_column = [expected[address] for address in sorted(targets)]
                    return_address = (0x4AB0, 0x4AD4)[column]
                    for target, value in ((0xBFFC, return_address & 255), (0xBFFD, return_address >> 8)):
                        writes.append((target, value))
                        expected[target] = value
                    for row in range(16):
                        address = (destination + column - row * stride) & 65535
                        old = expected[address]
                        saved = 0x4C68 + column + 2 * row
                        # Сохранение фона предшествует чтению шаблона, при цифре A области пересекаются.
                        expected[saved] = old
                        glyph = 0x4B28 + 32 * digit + 2 * row
                        intermediate = old & expected[glyph]
                        result = intermediate | expected[glyph + 1]
                        writes.extend(((saved, old), (address, intermediate), (address, result)))
                        expected[address] = result
                    if column == 1 and digit == 10:
                        assert [expected[address] for address in sorted(targets)] == before_column
                wanted = initial.copy()
                wanted[H], wanted[L] = divmod((destination + 1 - 16 * stride) & 65535, 256)
                wanted[D], wanted[E] = divmod(0x4B28 + 32 * (seconds & 15) + 32, 256)
                wanted[B], wanted[C] = divmod(stride, 256)
                wanted[IXh], wanted[IXl] = 0x4C, 0x89
                wanted[A], wanted[F] = 0, 0x42
                wanted[xA], wanted[xF] = result, subtract_flags(address, stride)
                wanted[PC], wanted[SP] = 0x3FFF, 0xC000
                wanted[R] = initial[R] & 128 | (initial[R] + 808) & 127
                wanted[T] = initial[T] + 5524
                cpu.registers[:] = initial
                memory.writes = []
                memory.recording = True
                for operations in range(1000):
                    if cpu.registers[PC] == 0x3FFF:
                        break
                    cpu.run()
                else:
                    raise AssertionError(('Нет возврата', seconds, stride, profile))
                memory.recording = False
                assert memory == expected and memory.writes == writes, (seconds, stride, profile, 'RAM')
                assert cpu.registers == wanted, (seconds, stride, profile,
                    [(index, actual, value) for index, (actual, value) in enumerate(zip(cpu.registers, wanted))
                     if actual != value])
                assert operations == 640 and len(writes) == 100
                cases += 1
                valid_bcd += int(seconds >> 4 < 10 and seconds & 15 < 10)
                low_A += int(seconds & 15 == 10)
                high_A += int(seconds >> 4 == 10)
    assert cases == 4608 and low_A == high_A == 288 and valid_bcd == 1800
    result = dict(passed=True, cases=cases, valid_BCD_cases=valid_bcd,
        low_nibble_A_cases_with_final_right_pixels_unchanged=low_A, high_nibble_A_cases=high_A,
        Seconds_domain=list(range(256)), RowBytes_profiles=list(strides), initial_buffer_profiles=2,
        original_disk_sha256=manifest['sha256'], original_engine_sha256=sha256(engine).hexdigest(),
        original_code_sha256=sha256(engine[0xA95:0xAD5]).hexdigest(),
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        helper_sha256=sha256(Path(__file__).with_name('CheckTimerGlyphContract.py').read_bytes()).hexdigest(),
        source_game_file_sha256=sha256((ROOT / 'Source/ArchiveEngine/DrawTimerDigits.asm').read_bytes()).hexdigest(),
        instructions_per_call=640, M1_per_call=808, T_without_contention=5524,
        logical_model_assignments_per_call=100, all_30_register_cells_64K_R_T_compared=True,
        assignment_order_not_physical_bus_cycle_order=True,
        full_joint_addresses_strides_and_initial_memory_not_covered=True,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/TimerDigitsContractVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, cases=cases, valid_BCD_cases=valid_bcd, low_A=low_A)))


if __name__ == '__main__':
    main()
