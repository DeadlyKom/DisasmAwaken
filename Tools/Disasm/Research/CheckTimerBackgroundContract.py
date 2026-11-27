"""Точный договор возврата двух колонок таймера ENGINE.

Документация: ../../../Docs/ArchiveEngineTimerRaster.md#полный-договор-восстановления-фона
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckTimerGlyphContract import Memory, subtract_flags
from CheckMusic import ROOT, Simulator, get_registers
from InspectZ80 import decoder
from skoolkit.simutils import A, F, B, C, D, E, H, L, PC, SP, R, T, I, IFF, IM, xA, xF


def main():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    engine = disk[0x8B100:0x8C15B]
    archived = (ROOT / 'Tools/Disasm/Extracted/Archived/46_ENGINE.C.sectors.bin').read_bytes()
    assert archived[:len(engine)] == engine
    baseline = [(address * 37 ^ address >> 7 ^ 0x5A) & 255 for address in range(65536)]
    baseline[0x4000:0x4000 + len(engine)] = engine
    baseline[0xBFFE:0xC000] = [255, 63]
    decoded = decoder(baseline).disassemble(0x4B0B, 0x4B28, 'h')
    assert len(decoded) == 19 and decoded[-1].operation == 'RET'
    assert sum(1 + int(item.bytes[0] in (0xDD, 0xFD, 0xED, 0xCB)) for item in decoded[3:-1]) == 17
    assert len(decoded[3:-1]) == 15
    memory = Memory(baseline)
    cpu = Simulator(memory, config={'fast_ldir': False, 'fast_djnz': False})
    protected = set(range(0x4B0B, 0x4B28)) | set(range(0x4C68, 0x4C8A))
    protected |= {0x4A4B, 0x4A4C, 0xBFFE, 0xBFFF}
    fixtures = [(stride, 0xF000) for stride in (0, 1, 32, 92, 256, 0x7FFF, 0x8000, 0x8001, 0xFFFF)]
    fixtures.extend(((0xFFFE, 0xFFE0), (1, 0x800F)))
    counts, alt_flags = Counter(), set()
    for stride, destination in fixtures:
        destinations = [((destination - row * stride) & 65535) for row in range(16)]
        written_addresses = {address for start in destinations for address in (start, (start + 1) & 65535)}
        assert min(written_addresses) >= 0x4000 and not written_addresses.intersection(protected)
        for incoming_F in range(256):
            memory.recording = False
            memory[:] = baseline
            memory[0x4A4B:0x4A4D] = [stride & 255, stride >> 8]
            memory[0x4C88:0x4C8A] = [destination & 255, destination >> 8]
            background = bytes((index * 73 + incoming_F * 19) & 255 for index in range(32))
            memory[0x4C68:0x4C88] = background
            initial = get_registers(dict(PC=0x4B0B, SP=0xBFFE, HL=incoming_F * 257,
                DE=0x1357, BC=0x2468, AF=(incoming_F ^ 0xA5) * 256 + incoming_F,
                IX=0xABCD, IY=0x5C3A, **{'^AF': incoming_F * 257 ^ 0x5AA5,
                                       '^HL':0x3579, '^DE':0x468A, '^BC':0x579B}), None, False)
            initial[R], initial[T], initial[I] = incoming_F, 0x23456 + incoming_F * 17, incoming_F
            initial[IFF], initial[IM] = incoming_F & 1, incoming_F % 3
            expected, writes = list(memory), []
            # Восстановление идёт парами по порядку, совпадающее назначение получает более позднюю пару.
            for row, address in enumerate(destinations):
                for column in range(2):
                    target = (address + column) & 65535
                    value = background[2 * row + column]
                    expected[target] = value
                    writes.append((target, value))
            final_HL = (destination - 16 * stride) & 65535
            wanted = initial.copy()
            wanted[H], wanted[L] = divmod(final_HL, 256)
            wanted[D], wanted[E] = 0x4C, 0x88
            wanted[B], wanted[C] = divmod(stride, 256)
            wanted[A], wanted[F] = 0, 0x42 | incoming_F & 1
            wanted[xA], wanted[xF] = background[-1], subtract_flags(destinations[-1], stride)
            wanted[PC], wanted[SP] = 0x3FFF, 0xC000
            wanted[R] = initial[R] & 128 | (initial[R] + 276) & 127
            wanted[T] = initial[T] + 1878
            cpu.registers[:] = initial
            memory.writes = []
            memory.recording = True
            for operations in range(300):
                if cpu.registers[PC] == 0x3FFF:
                    break
                cpu.run()
            else:
                raise AssertionError(('Нет возврата', stride, destination, incoming_F))
            memory.recording = False
            assert operations == 244
            assert memory == expected and memory.writes == writes, (stride, destination, incoming_F)
            assert cpu.registers == wanted, (stride, destination, incoming_F,
                [(index, actual, value) for index, (actual, value) in enumerate(zip(cpu.registers, wanted))
                 if actual != value])
            counts[stride] += 1
            alt_flags.add(wanted[xF])
    assert sum(counts.values()) == 2816
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], original_engine_sha256=sha256(engine).hexdigest(),
        original_code_sha256=sha256(engine[0xB0B:0xB28]).hexdigest(), origin=0x4B0B, code_length=29,
        source_game_file_sha256=sha256((ROOT / 'Source/ArchiveEngine/RestoreTimerBackground.asm').read_bytes()).hexdigest(),
        reference_helper_sha256=sha256(Path(__file__).with_name('CheckTimerGlyphContract.py').read_bytes()).hexdigest(),
        cases=2816, initial_F_and_R_domains=list(range(256)), cases_by_RowBytes=dict(counts),
        fixtures=[dict(RowBytes=stride, Background=destination) for stride, destination in fixtures],
        row_count=16, source_buffer_start=0x4C68, source_buffer_length=32,
        instructions_per_call=244, M1_per_call=276, T_per_call_without_contention=1878,
        final_alternate_flag_values=sorted(alt_flags), ordered_write_events_compared=2816 * 32,
        full_64K_all_30_register_cells_ordered_writes_R_and_T_compared=True,
        zero_RowBytes_and_final_pointer_wrap_included=True,
        disjoint_buffer_code_RowBytes_Background_word_and_external_return_required=True,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/TimerBackgroundContractVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, cases=2816, instructions=244, M1=276, T=1878)))


if __name__ == '__main__':
    main()
