"""R обычного IRQ ENGINE и невосстановленный стек при остановке таймера.

Документация: ../../../Docs/ArchiveEngineStartup.md#точный-возврат-и-остановка-isr
"""
from hashlib import sha256
import json
from pathlib import Path

import CheckArchiveEngineStartup as model
from CheckArchiveEngineSource import compare_source
from skoolkit.simutils import PC, SP, R, T, IFF, HALT, A, F

ROOT = model.ROOT


def main():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    assert compare_source(disk[0x8B100:0x8C200]) == (1325,653)
    cpu = model.init_prefix(0)
    model.check_screen_and_vector(cpu)
    memory, registers = cpu.memory, cpu.registers
    execute = cpu.run
    active, returns = None, []

    def run(*args, **kwargs):
        nonlocal active
        assert not args and not kwargs
        pc = registers[PC]
        if pc == 0x463F:
            assert active is None
            active = dict(entry_R=registers[R], entry_SP=registers[SP], M1=0,
                return_pc=model.word(memory,registers[SP]), entry_page=memory.o7ffd)
        old_R = registers[R]
        if active is not None:
            opcode = memory[pc]
            assert not (opcode == 0xED and memory[(pc+1)&65535] == 0x4F)
            M1 = 2 if opcode in (0xCB,0xDD,0xED,0xFD) else 1
            active['M1'] += M1
        result = execute()
        if active is not None:
            assert registers[R] == (old_R & 128) | ((old_R + M1) & 127)
            if registers[PC] == active['return_pc'] and registers[SP] == active['entry_SP'] + 2:
                assert registers[R] == (active['entry_R'] & 128) | ((active['entry_R'] + active['M1']) & 127)
                assert registers[IFF] == 1
                returns.append(dict(active, final_R=registers[R], final_SP=registers[SP], final_page=memory.o7ffd))
                active = None
        return result

    cpu.run = run
    original = model.check_interrupts(cpu)
    assert len(returns) == 16 and active is None
    assert all(row['final_page'] == row['entry_page'] for row in returns)
    # Проверка полной рамки обработчика при нулевых секундах и окончании периода.
    memory[0x4C8A],memory[0x4C8B] = 0,1
    registers[PC],registers[IFF] = model.RETURN,1
    registers[T] = (registers[T] // cpu.frame_duration + 1) * cpu.frame_duration
    assert cpu.accept_interrupt(registers,memory,0x4048)
    model.run_to(cpu,0x4A83)
    assert registers[SP] == 0x462B and registers[IFF] == 0
    assert model.word(memory,0x4669) == 0x5FFE
    assert model.word(memory,0x5FFE) == model.RETURN
    assert model.word(memory,0x462B) == 0x4659
    cpu.run()
    assert registers[HALT] == 1 and registers[PC] == 0x4A83
    assert (registers[A],registers[F],registers[SP],registers[IFF]) == (0,0x54,0x462B,0)
    assert memory[0x4C8B] == 50 and active is not None
    stopped = dict(active, PC=registers[PC], SP=registers[SP], IFF=registers[IFF],
        final_R=registers[R], saved_interrupted_SP=model.word(memory,0x4669),
        pending_UpdateTimer_return=model.word(memory,0x462B),
        interrupted_return=model.word(memory,0x5FFE), first_HALT_fetch_executed=True)
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        parent_model_sha256=sha256(Path(model.__file__).read_bytes()).hexdigest(),
        source_game_file_sha256=sha256((ROOT / 'Source/ArchiveEngine/Interrupt.asm').read_bytes()).hexdigest(),
        selector='Pentagon only', original_parent_IRQ_assertions=original,
        completed_IRQs=returns, stopped_IRQ=stopped,
        M1_scope='463F entry through RET or first HALT fetch, excludes IRQ acceptance and vector JP',
        exact_R_after_each_instruction_checked=True,
        nested_IRQ_NMI_or_post_HALT_resume_not_executed=True,
        model_fixture_not_full_game_boot=True, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/EngineInterruptContractVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, returned=len(returns), M1=[row['M1'] for row in returns], stopped=stopped)))


if __name__ == '__main__':
    main()
