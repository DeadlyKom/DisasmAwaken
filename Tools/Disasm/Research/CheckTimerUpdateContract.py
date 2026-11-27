"""Полный байтовый вход таймера, флаги четырёх ветвей и остановка HALT.

Документация: ../../../Docs/ArchiveEngineStartup.md#полный-байтовый-договор-отсчёта
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckTimerGlyphContract import Memory
from CheckMusic import ROOT, Simulator, get_registers
from skoolkit.simutils import A, F, H, L, PC, SP, R, T, I, IFF, IM, HALT


def logical_flags(value, half=False):
    return (value & 0xA8) | (64 if value == 0 else 0) | (4 if value.bit_count() % 2 == 0 else 0) | (16 if half else 0)


def main():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    engine = disk[0x8B100:0x8C15B]
    assert (ROOT / 'Tools/Disasm/Extracted/Archived/46_ENGINE.C.sectors.bin').read_bytes()[:len(engine)] == engine
    baseline = [(address * 29 ^ address >> 8) & 255 for address in range(65536)]
    baseline[0x4000:0x4000 + len(engine)] = engine
    baseline[0xBFFE:0xC000] = [255, 63]
    memory = Memory(baseline)
    cpu = Simulator(memory, config={'fast_ldir': False, 'fast_djnz': False})
    branches = Counter()
    for seconds in range(256):
        for ticks in range(256):
            memory.recording = False
            memory[0x4C8A], memory[0x4C8B] = seconds, ticks
            initial = get_registers(dict(PC=0x4A5C, SP=0xBFFE, HL=0x1357,
                DE=0x2468, BC=0x579B, AF=(seconds << 8) | ticks, IX=0xABCD, IY=0x5C3A,
                **{'^HL':0x3579, '^DE':0x468A, '^BC':0x579B, '^AF':0xA55A}), None, False)
            initial[R], initial[T], initial[I] = ticks, 0x34567, seconds
            initial[IFF], initial[IM] = (seconds ^ ticks) & 1, seconds % 3
            wanted = initial.copy()
            if ticks != 1:
                branch, m1, cycles = 'subtick', 6, 51
                value = (ticks - 1) & 255
                writes = [(0x4C8B, value)]
                wanted[A], wanted[F] = value, logical_flags(value)
            elif seconds & 15:
                branch, m1, cycles = 'decrement_ones', 12, 116
                value = seconds - 1
                writes = [(0x4C8B, 50), (0x4C8A, value)]
                wanted[A], wanted[F] = seconds & 15, (value & 0xA8) | 2 | (64 if value == 0 else 0)
                wanted[H], wanted[L] = 0x4C, 0x8A
            elif seconds:
                branch, m1, cycles = 'borrow_tens', 16, 144
                value = (seconds - 16) | 9
                writes = [(0x4C8B, 50), (0x4C8A, value)]
                wanted[A], wanted[F] = value, logical_flags(value)
            else:
                branch, m1, cycles = 'stop', 14, 120
                writes = [(0x4C8B, 50)]
                wanted[A], wanted[F] = 0, 0x54
                wanted[IFF], wanted[HALT] = 0, 1
            wanted[PC], wanted[SP] = (0x4A83, 0xBFFE) if branch == 'stop' else (0x3FFF, 0xC000)
            wanted[R] = initial[R] & 128 | (initial[R] + m1) & 127
            wanted[T] = initial[T] + cycles
            cpu.registers[:] = initial
            memory.writes = []
            memory.recording = True
            for operations in range(32):
                if cpu.registers[PC] == 0x3FFF or cpu.registers[HALT]:
                    break
                cpu.run()
            else:
                raise AssertionError(('Нет возврата или HALT', seconds, ticks))
            memory.recording = False
            assert memory.writes == writes, (seconds, ticks, memory.writes, writes)
            assert cpu.registers == wanted, (seconds, ticks, branch,
                [(index, actual, value) for index, (actual, value) in enumerate(zip(cpu.registers, wanted))
                 if actual != value])
            assert operations == m1
            branches[branch] += 1
    # Проверка всей памяти завершает индукцию, каждое предыдущее исполнение имело только заявленные записи.
    memory[0x4C8A:0x4C8C] = baseline[0x4C8A:0x4C8C]
    assert memory == baseline
    assert sum(branches.values()) == 65536 and branches['stop'] == 1
    result = dict(passed=True, cases=sum(branches.values()), branches=dict(branches),
        original_disk_sha256=manifest['sha256'], original_engine_sha256=sha256(engine).hexdigest(),
        original_code_sha256=sha256(engine[0xA5C:0xA8A]).hexdigest(),
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        memory_helper_sha256=sha256(Path(__file__).with_name('CheckTimerGlyphContract.py').read_bytes()).hexdigest(),
        source_game_file_sha256=sha256((ROOT / 'Source/ArchiveEngine/UpdateTimer.asm').read_bytes()).hexdigest(),
        all_30_register_cells_R_T_and_ordered_model_writes_compared=True,
        full_memory_preservation_by_per_case_write_trace_and_final_64K_comparison=True,
        initial_AF_R_I_IFF_IM_profiles_coupled_to_Seconds_and_Ticks=True,
        arbitrary_input_bytes_not_claimed_reachable_from_original_initializer=True,
        stopped_before_hardware_NMI_reset_or_further_HALT_fetches=True,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/TimerUpdateContractVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, cases=sum(branches.values()), branches=dict(branches))))


if __name__ == '__main__':
    main()
