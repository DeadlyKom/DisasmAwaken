"""AF' внутри HandleBankFrame и восстановление регистров внешним ISR.

Документация: ../../../Docs/BankStripArchiveConsumer.md#альтернативный-af-кадровой-работы
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import CheckBankStripArchiveConsumer as model
from skoolkit.simutils import PC, SP, R, I, IM, IFF, H, L, D, E, B, C, A, F, IXh, IXl, IYh, IYl, xA, xF, xH, xL, xD, xE, xB, xC

ROOT = model.ROOT


def main():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256'] and model.DISK == disk
    factory = model.Simulator
    completed, handlers, interrupt_returns = [], [], []

    def simulator(*args, **kwargs):
        kwargs['config'] = dict(kwargs.get('config') or {}, fast_ldir=False, fast_djnz=False)
        cpu = factory(*args, **kwargs)
        execute = cpu.run
        active = None
        outer = None
        state = dict(pending=None)
        handlers.append(state)

        def run(*run_args, **run_kwargs):
            nonlocal active, outer
            assert not run_args and not run_kwargs
            registers = cpu.registers
            pc = registers[PC]
            if pc == 0x67A4:
                assert outer is None
                stack = registers[SP]
                outer = dict(before=registers.copy(), M1=0,
                    return_pc=int.from_bytes(cpu.memory[stack:stack+2], 'little'))
            if pc == 0x6198:
                assert active is None
                stack = registers[SP]
                target = int.from_bytes(cpu.memory[stack:stack+2], 'little')
                active = dict(before=registers.copy(), return_pc=target, calls=[])
                state['pending'] = active
            if active is not None and pc in (0x65E9,0x65FC,0x660F):
                active['calls'].append(pc)
            old_R = registers[R]
            if outer is not None:
                opcode = cpu.memory[pc]
                assert not (opcode == 0xED and cpu.memory[(pc+1)&65535] == 0x4F)
                M1 = 2 if opcode in (0xCB,0xDD,0xED,0xFD) else 1
                outer['M1'] += M1
            result = execute()
            if outer is not None:
                assert registers[R] == (old_R & 128) | ((old_R + M1) & 127)
            if active is not None and registers[PC] == active['return_pc'] and registers[SP] == active['before'][SP] + 2:
                before = active['before']
                preserved = (xH,xL,xD,xE,xB,xC,IXh,IXl,IYh,IYl,I,IM,IFF)
                assert all(before[cell] == registers[cell] for cell in preserved)
                old = before[xA] * 256 + before[xF]
                new = registers[xA] * 256 + registers[xF]
                completed.append(dict(before_AF_alt=old, after_AF_alt=new,
                    changed=old!=new, right_calls=active['calls'],
                    resulting_strip_phase=cpu.memory[0x6651],
                    entry_SP=before[SP], final_SP=registers[SP]))
                active = None
                state['pending'] = None
            if outer is not None and registers[PC] == outer['return_pc'] and registers[SP] == outer['before'][SP] + 2:
                cells = (H,L,D,E,B,C,A,F,xH,xL,xD,xE,xB,xC,xA,xF,IXh,IXl,IYh,IYl,I,IM)
                assert all(registers[cell] == outer['before'][cell] for cell in cells)
                assert registers[IFF] == 1
                assert registers[R] == (outer['before'][R] & 128) | ((outer['before'][R] + outer['M1']) & 127)
                interrupt_returns.append(dict(return_pc=registers[PC], final_SP=registers[SP],
                    entry_R=outer['before'][R], final_R=registers[R], M1=outer['M1']))
                outer = None
            return result

        cpu.run = run
        return cpu

    model.Simulator = simulator
    try:
        baseline = model.check_archive_start()
    finally:
        model.Simulator = factory
    baseline_frames = baseline['complete_frame_cycles']
    key_frames = sum(row['frames_until_change'] + 4 for row in baseline['tile_menu_keys'])
    assert len(completed) == baseline_frames + key_frames == len(interrupt_returns)
    assert baseline['complete_frame_cycles'] == 64
    assert baseline['enter_request']['stopped_at_trdos'] == 0x3D13
    pending = [state['pending'] for state in handlers if state['pending'] is not None]
    assert len(pending) == 1 and pending[0]['calls'] == []
    # Проверка связи изменения AF' с реально исполненным зеркальным переносом.
    assert all(row['changed'] == (0x660F in row['right_calls']) for row in completed)
    assert all(row['resulting_strip_phase'] == (1 if row['right_calls'][0] == 0x65E9 else 2)
               if row['right_calls'] else row['resulting_strip_phase'] in (0,3) for row in completed)
    assert sum(row['changed'] for row in completed) > 0
    distribution = Counter(tuple(row['right_calls']) for row in completed)
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        parent_model_sha256=sha256(Path(model.__file__).read_bytes()).hexdigest(),
        source_game_file_sha256=sha256((ROOT / 'Source/ArchiveStart/HandleBankFrame.asm').read_bytes()).hexdigest(),
        ISR_source_sha256=sha256((ROOT / 'Source/ArchiveStart/FrameInterrupt.asm').read_bytes()).hexdigest(),
        completed_calls=len(completed), AF_alt_changed_calls=sum(row['changed'] for row in completed),
        initial_idle_frames=baseline_frames, subsequent_keyboard_frames=key_frames,
        outer_ISR_register_restorations_checked=len(interrupt_returns),
        outer_ISR_R_observations=interrupt_returns,
        outer_ISR_M1_distribution=dict(Counter(row['M1'] for row in interrupt_returns)),
        R_checked_after_every_instruction_and_complete_return=True,
        hardware_acceptance_and_IM2_vector_jump_outside_M1_scope=True,
        fast_LDIR_and_DJNZ_disabled=True,
        executed_right_path_distribution=[dict(calls=list(calls), count=count) for calls,count in distribution.items()],
        observations=completed, alternative_HL_DE_BC_IX_IY_I_IM_IFF_preserved_on_return=True,
        enter_path_nonreturning_at_original_ENGINE_request=True,
        original_parent_model_frame_and_key_assertions_passed=True,
        original_parent_model_CPU_IRQ_entries_at_loop_boundaries=True,
        TRDOS_load_calls_substituted=True, arbitrary_key_states_or_nested_IRQ_not_covered=True,
        original_game_instructions_not_replaced_for_observation=True,
        assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/BankFrameAlternativeAFVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('completed_calls','AF_alt_changed_calls','executed_right_path_distribution')}))


if __name__ == '__main__':
    main()
