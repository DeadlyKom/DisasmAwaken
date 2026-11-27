"""Составной договор адреса таймера, байтовое оборачивание строки и конечные флаги.

Документация: ../../../Docs/ArchiveEngineTimerRaster.md#байтовая-строка-и-полный-договор-адреса
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckTimerGlyphContract import Memory
from CheckMusic import ROOT, Simulator, get_registers
from InspectZ80 import decoder
from skoolkit.simutils import A, F, B, C, D, E, H, L, PC, SP, R, T, I, IFF, IM


def main():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    engine = disk[0x8B100:0x8C15B]
    assert (ROOT / 'Tools/Disasm/Extracted/Archived/46_ENGINE.C.sectors.bin').read_bytes()[:len(engine)] == engine
    baseline = [(address * 19 ^ address >> 7 ^ 0x96) & 255 for address in range(65536)]
    baseline[0x4000:0x4000 + len(engine)] = engine
    baseline[0xBFFE:0xC000] = [255, 63]
    decoded = decoder(baseline).disassemble(0x4AF2, 0x4B0B, 'h')
    assert len(decoded) == 10 and decoded[-1].operation == 'RET'
    assert sum(1 + int(item.bytes[0] in (0xDD, 0xFD, 0xED, 0xCB)) for item in decoded) == 12
    assert engine[0xAFB:0xAFE] == bytes.fromhex('cd2d50')
    memory = Memory(baseline)
    cpu = Simulator(memory, config={'fast_ldir': False, 'fast_djnz': False})
    cases, wrapped, zero_addresses, zero_flag_with_nonzero_address = 0, 0, 0, 0
    flags, costs, witnesses = Counter(), Counter(), []
    strides = (0, 1, 92, 255, 256, 0x1234, 0x7FFF, 0x8000, 0x8001, 0xFFFF)
    for vertical in range(256):
        row = (vertical + 189) & 255
        population = row.bit_count()
        for stride in strides:
            product = row * stride & 65535
            columns = (0, 0x7FFF, 0x8000, 0xFFFF, 0x7700, 0x773A,
                       -product & 65535, (-product - 15) & 65535)
            for column in columns:
                memory.recording = False
                memory[:] = baseline
                memory[0x4A4B:0x4A4D] = [stride & 255, stride >> 8]
                memory[0x4A55] = vertical
                memory[0x4A57:0x4A59] = [column & 255, column >> 8]
                initial = get_registers(dict(PC=0x4AF2, SP=0xBFFE, HL=0x1357, DE=0x2468,
                    BC=0x5A00 + ((vertical + column) & 255), AF=((vertical ^ 0xA5) << 8) | vertical,
                    IX=0xABCD, IY=0x5C3A, **{'^HL':0x3579, '^DE':0x468A, '^BC':0x579B,
                                           '^AF':vertical * 257 ^ 0xA55A}), None, False)
                initial[R], initial[T], initial[I] = vertical, 0x34567 + 17 * vertical, vertical
                initial[IFF], initial[IM] = vertical & 1, vertical % 3
                intermediate = (product + column) & 65535
                address = (intermediate + 15) & 65535
                low_stride = stride & 255
                # ADD HL сохраняет S/Z/PV последнего RL D множителя, остальные флаги принадлежат последнему сложению.
                preserved = low_stride & 128 | (0x40 if low_stride == 0 else 0)
                preserved |= 4 if low_stride.bit_count() % 2 == 0 else 0
                final_F = preserved | ((address >> 8) & 0x28)
                final_F |= 0x10 if (intermediate & 0xFFF) + 15 > 0xFFF else 0
                final_F |= int(intermediate + 15 > 65535)
                wanted = initial.copy()
                wanted[H], wanted[L] = divmod(address, 256)
                wanted[D], wanted[E] = 0, 15
                wanted[B], wanted[A], wanted[F] = 0, 0, final_F
                wanted[PC], wanted[SP] = 0x3FFF, 0xC000
                wanted[R] = initial[R] & 128 | (initial[R] + 79 + population) & 127
                wanted[T] = initial[T] + 549 + 6 * population
                expected = list(memory)
                writes = [(0xBFFC, 0xFE), (0xBFFD, 0x4A), (0x4C88, address & 255), (0x4C89, address >> 8)]
                for target, value in writes:
                    expected[target] = value
                cpu.registers[:] = initial
                memory.writes = []
                memory.recording = True
                for operations in range(100):
                    if cpu.registers[PC] == 0x3FFF:
                        break
                    cpu.run()
                else:
                    raise AssertionError(('Нет возврата', vertical, stride, column))
                memory.recording = False
                assert memory == expected and memory.writes == writes, (vertical, stride, column, 'RAM')
                assert cpu.registers == wanted, (vertical, stride, column,
                    [(index, actual, value) for index, (actual, value) in enumerate(zip(cpu.registers, wanted))
                     if actual != value])
                cases += 1
                wrapped += int(vertical >= 67)
                zero_addresses += int(address == 0)
                zero_flag_with_nonzero_address += int(bool(final_F & 0x40) and address != 0)
                flags[final_F] += 1
                costs[population] += 1
                if vertical in (66, 67) and stride == 92 and column == 0x7700:
                    witnesses.append(dict(VerticalOffset=vertical, RowBytes=stride, ViewColumn=column,
                        byte_row=row, address=address, final_F=final_F))
    assert cases == 20480 and len(witnesses) == 2
    assert witnesses[1]['address'] == 0x770F and witnesses[1]['byte_row'] == 0
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], original_engine_sha256=sha256(engine).hexdigest(),
        original_code_sha256=sha256(engine[0xAF2:0xB0B]).hexdigest(), origin=0x4AF2, code_length=25,
        source_game_file_sha256=sha256((ROOT / 'Source/ArchiveEngine/CalculateTimerAddress.asm').read_bytes()).hexdigest(),
        reference_helper_sha256=sha256(Path(__file__).with_name('CheckTimerGlyphContract.py').read_bytes()).hexdigest(),
        cases=cases, VerticalOffset_domain=list(range(256)), RowBytes_profiles=list(strides),
        column_profiles_per_vertical_and_stride=8, repeated_equal_column_values_not_deduplicated=True,
        byte_add_wrap_cases=wrapped, zero_result_address_cases=zero_addresses,
        Zero_flag_with_nonzero_address_cases=zero_flag_with_nonzero_address,
        final_F_distribution=dict(flags), popcount_profiles=dict(costs), wrap_witnesses=witnesses,
        all_30_register_cells_64K_R_T_and_ordered_model_assignments_compared=True,
        model_assignment_order_not_physical_bus_cycle_order=True,
        own_M1=12, composed_M1='79+popcount((VerticalOffset+189)&255)',
        composed_T_without_contention='549+6*popcount((VerticalOffset+189)&255)',
        full_helper_executed=True, all_joint_words_IRQ_or_native_states_not_covered=True,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/TimerAddressContractVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, cases=cases, wrapped_byte_add_cases=wrapped, witnesses=witnesses)))


if __name__ == '__main__':
    main()
