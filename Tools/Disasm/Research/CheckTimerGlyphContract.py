"""Полный договор отдельного столбца цифры ENGINE, включая счётчик 0 и повторный адрес.

Документация: ../../../Docs/ArchiveEngineTimerRaster.md#полный-договор-одного-столбца
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckMusic import ROOT, Simulator, get_registers
from InspectZ80 import decoder
from skoolkit.simutils import A, F, B, C, D, E, H, L, IXh, IXl, PC, SP, R, T, I, IFF, IM, xA, xF


class Memory(list):
    recording = False

    def __setitem__(self, address, value):
        if self.recording:
            self.writes.append((address, value))
        super().__setitem__(address, value)


def subtract_flags(left, right):
    result = (left - right) & 65535
    return (2 | ((result >> 8) & 0xA8) | (0x40 if result == 0 else 0)
            | (0x10 if (left ^ right ^ result) & 0x1000 else 0)
            | (4 if (left ^ right) & (left ^ result) & 0x8000 else 0)
            | int(left < right))


def main():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    engine = disk[0x8B100:0x8C15B]
    archived = ROOT / 'Tools/Disasm/Extracted/Archived/46_ENGINE.C.sectors.bin'
    assert archived.read_bytes()[:len(engine)] == engine
    original_code = engine[0xAD5:0xAF2]
    assert len(original_code) == 29
    baseline = [((address * 73) ^ (address >> 8) ^ 0xA5) & 255 for address in range(65536)]
    baseline[0x4000:0x4000 + len(engine)] = engine
    baseline[0xBFFE:0xC000] = [255, 63]
    decoded = decoder(baseline).disassemble(0x4AD5, 0x4AF2, 'h')
    assert len(decoded) == 20 and decoded[-1].operation == 'RET'
    row_M1 = sum(1 + int(item.bytes[0] in (0xDD, 0xFD, 0xED, 0xCB)) for item in decoded[:-1])
    assert row_M1 == 24
    memory = Memory(baseline)
    cpu = Simulator(memory, config={'fast_ldir': False, 'fast_djnz': False})
    source, saved = 0x6000, 0xA000
    protected = set(range(source, source + 512)) | set(range(saved, saved + 512))
    protected |= set(range(0x4AD5, 0x4AF2)) | {0x4A4B, 0x4A4C, 0xBFFE, 0xBFFF}
    counts, rejected, zero_cases = Counter(), Counter(), 0
    final_alt_flags = set()
    total_rows = total_operations = 0
    fixtures = [(count, stride, 0xF000) for count in range(256)
                for stride in (0, 1, 32, 92, 256, 0x7FFF, 0x8000, 0x8001, 0xFFFF)]
    fixtures.extend((1, stride, address) for stride, address in ((0x8000, 0x8000), (0xFFFF, 0xFFFF)))
    for counter, stride, destination in fixtures:
        rows = counter or 256
        destinations = [(destination - stride * row) & 65535 for row in range(rows)]
        if any(address < 0x4000 or address in protected for address in destinations):
            rejected[stride] += 2
            continue
        for carry in (0, 1):
            memory.recording = False
            memory[:] = baseline
            memory[0x4A4B:0x4A4D] = [stride & 255, stride >> 8]
            for row in range(rows):
                memory[source + 2 * row] = (row * 37 + counter * 11) & 255
                memory[source + 2 * row + 1] = (row * 19 + counter * 73 + 0xA5) & 255
            initial = get_registers(dict(PC=0x4AD5, SP=0xBFFE, HL=destination, DE=source,
                BC=0x1357, IX=saved, IY=0x5C3A, AF=counter * 256 + ((counter & 254) | carry),
                **{'^AF': counter * 257 ^ 0xA55A, '^HL':0x2468, '^DE':0x369C, '^BC':0x48AD}), None, False)
            initial[R], initial[T], initial[I] = counter, 0x12345 + counter * 13, counter
            initial[IFF], initial[IM] = counter & 1, counter % 3
            expected, writes = list(memory), []
            # Расчёт последовательного наложения, повторный адрес при stride=0 использует уже изменённый пиксель.
            for row, address in enumerate(destinations):
                old = expected[address]
                mask, pattern = expected[source + 2 * row:source + 2 * row + 2]
                intermediate, result = old & mask, (old & mask) | pattern
                expected[saved + 2 * row] = old
                expected[address] = result
                writes.extend(((saved + 2 * row, old), (address, intermediate), (address, result)))
            final_pointer = (destination - rows * stride) & 65535
            expected_registers = initial.copy()
            expected_registers[A], expected_registers[F] = 0, 0x42 | carry
            expected_registers[H], expected_registers[L] = divmod(final_pointer, 256)
            expected_registers[D], expected_registers[E] = divmod(source + 2 * rows, 256)
            expected_registers[B], expected_registers[C] = divmod(stride, 256)
            expected_registers[IXh], expected_registers[IXl] = divmod(saved + 2 * rows, 256)
            expected_registers[xA] = result
            expected_registers[xF] = subtract_flags(destinations[-1], stride)
            expected_registers[SP], expected_registers[PC] = 0xC000, 0x3FFF
            expected_registers[R] = initial[R] & 128 | (initial[R] + 24 * rows + 1) & 127
            expected_registers[T] = initial[T] + 163 * rows + 5
            cpu.registers[:] = initial
            memory.writes = []
            memory.recording = True
            for operations in range(5000):
                if cpu.registers[PC] == 0x3FFF:
                    break
                cpu.run()
            else:
                raise AssertionError(('Нет возврата', counter, stride, destination))
            memory.recording = False
            assert memory == expected, (counter, stride, carry, 'RAM')
            assert memory.writes == writes, (counter, stride, carry, 'write order')
            assert cpu.registers == expected_registers, (counter, stride, carry,
                [(index, actual, wanted) for index, (actual, wanted) in enumerate(zip(cpu.registers, expected_registers))
                 if actual != wanted])
            assert bytes(memory[0x4AD5:0x4AF2]) == original_code
            counts[stride] += 1
            zero_cases += int(counter == 0)
            total_rows += rows
            total_operations += operations
            final_alt_flags.add(expected_registers[xF])
    assert all(counts[stride] for stride in (0, 1, 32, 92, 256, 0x7FFF, 0x8000, 0x8001, 0xFFFF))
    assert zero_cases and sum(counts.values()) > 3000
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], original_engine_sha256=sha256(engine).hexdigest(),
        original_glyph_code_sha256=sha256(original_code).hexdigest(), origin=0x4AD5, code_length=29,
        source_game_file_sha256=sha256((ROOT / 'Source/ArchiveEngine/DrawTimerGlyph.asm').read_bytes()).hexdigest(),
        cases=sum(counts.values()), cases_by_RowBytes=dict(counts), excluded_alias_or_ROM_write_cases=dict(rejected),
        zero_counter_256_row_cases=zero_cases, rows=total_rows, instructions=total_operations,
        static_row_instruction_positions=19, static_row_M1=row_M1, final_RET_M1=1,
        final_alternate_flag_values=sorted(final_alt_flags), all_counter_values_and_both_carries_used=True,
        ordinary_memory_write_events_compared=3 * total_rows,
        full_64K_all_30_register_cells_exact_ordered_writes_R_and_T_checked=True,
        formulas=dict(rows='N=A if A!=0 else 256', M1='24*N+1', T='163*N+5',
            AF='A=0, F=42h OR incoming Carry', alternate_AF='last pixel OR result, flags of final SBC HL,RowBytes'),
        disjoint_font_saved_buffer_code_RowBytes_and_external_return_required=True,
        repeated_destination_for_zero_RowBytes_included=True,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/TimerGlyphContractVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, cases=result['cases'], rows=total_rows, zero_counter_cases=zero_cases)))


if __name__ == '__main__':
    main()
