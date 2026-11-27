"""Регистровый договор трёх исполняемых слоёв START с полным входным F.

Документация: ../../../Docs/BankArchiveTileLayers.md#договор-исполняемых-слоёв
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckArchiveStartLayerPrograms import LAYERS, FIXED_OFFSET, BANK_OFFSET, original_layer
from CheckTimerGlyphContract import Memory
from CheckMusic import ROOT, Simulator, get_registers
from skoolkit.simutils import A, F, D, E, H, L, PC, SP, R, T, I, IFF, IM


def main():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    baseline = [(address * 29 ^ address >> 8) & 255 for address in range(65536)]
    baseline[0x6000:0xC000] = disk[FIXED_OFFSET:BANK_OFFSET]
    baseline[0x5BFC:0x5BFE] = [0xFF, 0x5B]
    memory = Memory(baseline)
    cpu = Simulator(memory, config={'fast_ldir': False, 'fast_djnz': False})
    cases = 0
    for entry, origin, _ in LAYERS:
        pixels = original_layer(origin)
        assert len(pixels) == 3360
        for flags in range(256):
            memory.recording = False
            memory[:] = baseline
            memory[origin + 0x1BD0:origin + 0x1BD2] = [0x7A, 0x65]
            initial = get_registers(dict(PC=entry, SP=0x5BFC, HL=0x1357, DE=0x2468,
                BC=0x579B, AF=((flags ^ 0x59) << 8) | flags, IX=0xABCD, IY=0x5C3A,
                **{'^HL':0x3579, '^DE':0x468A, '^BC':0x579B, '^AF':0xA55A}), None, False)
            initial[R], initial[T], initial[I] = flags, 0x34567, flags
            initial[IFF], initial[IM] = flags & 1, flags % 3
            expected = list(memory)
            expected[0x657B:0x657D] = [0xFC, 0x5B]
            for offset, value in pixels.items():
                expected[0xC000 + offset] = value
            wanted = initial.copy()
            wanted[H], wanted[L], wanted[D], wanted[E] = 0xD8, 0xFA, 0, 0
            wanted[F] = 0x88 | (flags & 1)
            wanted[PC], wanted[SP] = 0x5BFF, 0x5BFE
            wanted[R] = initial[R] & 128 | (initial[R] + 3723) & 127
            wanted[T] = initial[T] + 37230
            cpu.registers[:] = initial
            memory.writes = []
            memory.recording = True
            for operations in range(4000):
                if cpu.registers[PC] == 0x5BFF:
                    break
                if cpu.registers[PC] == origin + 0x1BCF:
                    assert cpu.registers[SP] == 0xD7E6
                    assert (cpu.registers[H], cpu.registers[L]) == (0xD8, 0xFA)
                cpu.run()
            else:
                raise AssertionError(('Нет возврата', origin, flags))
            memory.recording = False
            assert memory == expected, (origin, flags, 'RAM')
            assert len(memory.writes) == 3362
            assert memory.writes[:2] == [(0x657B, 0xFC), (0x657C, 0x5B)]
            assert len({address for address, _ in memory.writes[2:]}) == 3360
            assert {address for address, _ in memory.writes[2:]} == {0xC000 + offset for offset in pixels}
            assert cpu.registers == wanted, (origin, flags,
                [(index, actual, value) for index, (actual, value) in enumerate(zip(cpu.registers, wanted))
                 if actual != value])
            assert operations == 3722  # LD (nn),SP имеет две выборки M1, остальных префиксов нет.
            cases += 1
    result = dict(passed=True, cases=cases, full_initial_F_domain=list(range(256)),
        original_disk_sha256=manifest['sha256'], producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        source_game_file_sha256={name:sha256((ROOT / 'Source/ArchiveStart' / name).read_bytes()).hexdigest()
            for name in ('FirstLayerProgram.asm','SecondLayerProgram.asm','ThirdLayerProgram.asm')},
        helpers_sha256={name:sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
            for name in ('CheckArchiveStartLayerPrograms.py','CheckTimerGlyphContract.py')},
        all_30_register_cells_64K_R_T_compared=True, writes_per_call=3362,
        original_immediate_pixels=True, screen_window='flat C000..DAFF, selected screen page abstracted',
        original_external_wrappers_and_common_restore_executed=True,
        block_M1=3718, block_T_without_contention=37180,
        with_common_restore_M1=3720, with_common_restore_T_without_contention=37200,
        with_wrapper_M1=3723, with_wrapper_T_without_contention=37230,
        initial_A_R_I_IFF_IM_profiles_coupled_to_F=True,
        runtime_modified_tile_immediates_and_hardware_page_routing_not_exhausted=True,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ArchiveLayerContractVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, cases=cases, all_registers_and_memory_compared=True)))


if __name__ == '__main__':
    main()
