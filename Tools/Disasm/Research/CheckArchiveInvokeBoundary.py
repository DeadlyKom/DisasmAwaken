"""Собственные команды InvokeSelection, удержание и возврат настоящих обработчиков.

Документация: ../../../Docs/StartArchiveMenu.md#косвенный-вызов-и-восстановление-af
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckArchiveEngineSource import compare_source
from CheckBankStripArchiveConsumer import ExtendedMemory
from CheckMusic import Simulator, get_registers
from CheckStartArchiveMenu import PagingPorts, MENU_HALT
from CheckStationFlightCycle import put, run_to, DISK, ROOT
from InspectZ80 import decoder
from skoolkit.simutils import A, F, B, C, D, E, H, L, PC, SP, R, T, I, IM, IFF
from skoolkit.simutils import xA, xF, xB, xC, xD, xE, xH, xL, IYh, IYl

RETURN, ENTRY, AFTER, DISPATCH = 0x5BFF, 0x60DF, 0x6106, 0x6105


def cp_flags(value):
    result = (value - 3) & 255
    return (result & 128) | 2 | (64 if result == 0 else 0) | ((value ^ 3 ^ result) & 16) | \
        (4 if (value ^ 3) & (value ^ result) & 128 else 0) | int(value < 3)


def inspect():
    raw = DISK[0x87400:0x8B100]
    assert compare_source(raw, ROOT / 'Source/Files/45_RUN.inc', 0x6000) == (491, 47)
    child_oracles = {}
    # Проверка актуальности отдельных независимых оракулов обработчиков, здесь проверяется рамка их вызова.
    for report_name, producer in (('ArchiveRenderMenuVerification.json', 'CheckArchiveRenderMenu.py'),
                                  ('ArchiveModeCaptionVerification.json', 'CheckArchiveModeCaption.py')):
        path = ROOT / 'Tools/Disasm/Reports' / report_name
        verification = json.loads(path.read_bytes())
        assert verification['passed']
        assert verification['producer_sha256'] == sha256(Path(__file__).with_name(producer).read_bytes()).hexdigest()
        assert verification['helper_sha256'] == sha256(Path(__file__).with_name('CheckArchiveRunPrimitives.py').read_bytes()).hexdigest()
        for name, digest in verification['source_sha256'].items():
            assert digest == sha256((ROOT / 'Source/ArchiveRun' / (name + '.asm')).read_bytes()).hexdigest()
        child_oracles[report_name] = sha256(path.read_bytes()).hexdigest()
    flat = [0] * 65536
    flat[0x6000:0x6000 + len(raw)] = raw
    disassembler = decoder(flat)
    finish = int.from_bytes(raw[0xE8:0xEA], 'little')
    assert raw[0xE7] == 0xCA
    own_bytes = {}
    for pc in (*range(ENTRY, 0x610A), finish, finish + 1):
        instruction = next(iter(disassembler.disassemble(pc, pc + 1, 'h')))
        own_bytes[pc] = bytes(instruction.bytes)

    class Memory(ExtendedMemory):
        recording = False
        def __setitem__(self, address, value):
            if self.recording:
                self.own_writes.append((address, value))
            super().__setitem__(address, value)

    memory = Memory()
    put(memory, 0x6000, raw[:0x3CDD])
    cpu = Simulator(memory, config={'fast_ldir': False, 'fast_djnz': False})
    memory.cpu = cpu
    ports = PagingPorts(memory)
    cpu.set_tracer(ports)
    registers = cpu.registers
    bases = {}

    def call(entry):
        put(memory, 0x5FFE, RETURN.to_bytes(2, 'little'))
        registers[PC], registers[SP] = entry, 0x5FFE
        run_to(cpu, RETURN)

    # Подготовка настоящих меню исходными процедурами, прерывания не доставляются.
    for options in (False, True):
        for mode in range(3):
            put(memory, 0x6000, raw[:0x3CDD])
            registers[:] = get_registers(dict(PC=0x6000, SP=0x6000), None, False)
            run_to(cpu, MENU_HALT)
            if options or mode:
                call(0x62CC)
                for _ in range(mode):
                    call(0x62E6)
                if not options:
                    call(0x62D9)
            bases[options, mode] = [bytes(bank) for bank in memory.banks]

    def start(options, mode, selected, last, seed):
        for bank, baseline in zip(memory.banks, bases[options, mode]):
            bank[:] = baseline
        memory[0x62C8], memory[0x609A] = selected, last
        memory[0x6228] = 0
        memory.out7ffd(0x15)
        put(memory, 0x5FFE, RETURN.to_bytes(2, 'little'))
        state = get_registers(dict(PC=ENTRY, SP=0x5FFE, HL=0x1357, DE=0x2468,
            BC=0x579B, AF=(seed << 8) | (seed ^ 0xA5), IX=0xABCD, IY=0x5C3A,
            **{'^HL': 0x3579, '^DE': 0x468A, '^BC': 0x579B, '^AF': 0x9669}), None, False)
        state[R], state[T], state[I], state[IM], state[IFF] = seed, 0, 0x5E, seed % 3, seed & 1
        registers[:] = state
        memory.own_writes = []
        ports.writes.clear()
        return state

    def step(cost):
        pc = registers[PC]
        own = ENTRY <= pc < 0x610A or pc in (finish, finish + 1)
        before_R, before_T = registers[R], registers[T]
        if own:
            assert bytes(memory[pc:pc + len(own_bytes[pc])]) == own_bytes[pc]
        memory.recording = own
        try:
            cpu.run()
        finally:
            memory.recording = False
        if own:
            M1 = 2 if own_bytes[pc][0] in (0xCB, 0xDD, 0xED, 0xFD) else 1
            assert registers[R] == (before_R & 128) | ((before_R + M1) & 127)
            cost[0] += M1
            cost[1] += registers[T] - before_T

    def frame(last):
        return bytes((AFTER & 255, AFTER >> 8, cp_flags(last), last, 3, 0x24))

    held = 0
    # Проверка раннего возврата, включая полное сохранение RAM и основного AF.
    for seed in range(256):
        initial = start(False, 0, 1, 3, seed)
        before = [bytes(bank) for bank in memory.banks]
        cost = [0, 0]
        for _ in range(16):
            if registers[PC] == RETURN:
                break
            step(cost)
        else:
            raise AssertionError('held confirmation did not return')
        wanted = initial.copy()
        wanted[E], wanted[xA], wanted[xF], wanted[PC], wanted[SP] = 3, 3, 0x42, RETURN, 0x6000
        wanted[R], wanted[T] = (seed & 128) | ((seed + 7) & 127), 55
        assert registers == wanted and cost == [7, 55]
        assert not memory.own_writes and not ports.writes
        assert [bytes(bank) for bank in memory.banks] == before
        held += 1

    prefix_cases = 0
    inputs = [(options, selected, 0, selected) for options in (False, True) for selected in range(256)]
    inputs += [(False, 1, last, last) for last in range(256) if last != 3]
    # Проверка границы после JP без исполнения произвольного табличного адреса за пределами меню.
    for options, selected, last, seed in inputs:
        initial = start(options, 0, selected, last, seed)
        base = 0x6355 if options else 0x6339
        scaled = (4 * selected) & 255
        address = base + scaled + 2
        handler = int.from_bytes(bytes(memory[address:address + 2]), 'little')
        cost = [0, 0]
        while True:
            pc = registers[PC]
            step(cost)
            if pc == DISPATCH:
                break
            assert ENTRY <= registers[PC] <= DISPATCH
        wanted = initial.copy()
        pair_sum = base + scaled
        flags = (scaled & 128) | (64 if scaled == 0 else 0) | (4 if scaled.bit_count() % 2 == 0 else 0)
        flags |= ((pair_sum >> 8) & 0x28) | (16 if (base & 0xFFF) + scaled > 0xFFF else 0) | int(pair_sum > 65535)
        wanted[H], wanted[L], wanted[D], wanted[E] = handler >> 8, handler & 255, base >> 8, base & 255
        wanted[A], wanted[F], wanted[xA], wanted[xF] = handler & 255, flags, initial[A], initial[F]
        wanted[PC], wanted[SP], wanted[R], wanted[T] = handler, 0x5FF8, (seed & 128) | ((seed + 26) & 127), 195
        assert registers == wanted and cost == [26, 195]
        assert bytes(memory[0x5FF8:0x5FFE]) == frame(last)
        assert sorted(memory.own_writes) == list(zip(range(0x5FF8, 0x5FFE), frame(last)))
        assert not ports.writes
        prefix_cases += 1

    returning, profiles = 0, Counter()
    # Настоящие обработчики исполняются целиком, здесь независимо проверяется собственная рамка диспетчера.
    for options, selected, name in ((False, 2, 'ShowOptions'), (True, 1, 'CycleMemoryMode'), (True, 2, 'ShowMainMenu')):
        for mode in range(3):
            child_M1 = (2409, 2527, 2410)[mode] if selected == 1 else (4635 if mode == 0 else 4753)
            child_T = (17089, 17915, 17088)[mode] if selected == 1 else (33006 if mode == 0 else 33832)
            for last in (0, 1, 2, 4, 255):
                for seed in range(16):
                    initial = start(options, mode, selected, last, seed)
                    cost, returned_state = [0, 0], None
                    for _ in range(20000):
                        if registers[PC] == RETURN:
                            break
                        if registers[PC] == AFTER:
                            assert returned_state is None and registers[SP] == 0x5FFA
                            assert bytes(memory[0x5FF8:0x5FFE]) == frame(last)
                            assert (registers[xA], registers[xF]) == (initial[A], initial[F])
                            returned_state = registers.copy()
                        step(cost)
                    else:
                        raise AssertionError((name, 'callback did not return'))
                    assert returned_state is not None
                    wanted = returned_state.copy()
                    wanted[A], wanted[F], wanted[D], wanted[E] = initial[A], initial[F], initial[D], 3
                    wanted[xA], wanted[xF], wanted[PC], wanted[SP] = last, cp_flags(last), RETURN, 0x6000
                    wanted[R], wanted[T] = (seed & 128) | ((seed + 30 + child_M1) & 127), 229 + child_T
                    assert registers == wanted and cost == [30, 229]
                    assert sorted(memory.own_writes) == list(zip(range(0x5FF8, 0x5FFE), frame(last)))
                    for register in (xH, xL, xD, xE, xB, xC, IYh, IYl, I, IM, IFF):
                        assert registers[register] == initial[register]
                    assert memory[0x609A] == last
                    returning += 1
                    profiles[name, mode, 30 + child_M1, 229 + child_T] += 1

    class Keys(PagingPorts):
        def read_port(self, registers, port, offset=0):
            return 0xFE if port in (0xEFFE, 0xBFFE, 0x7FFE) else 0xFF

    for bank, baseline in zip(memory.banks, bases[True, 0]):
        bank[:] = baseline
    memory[0x609A] = 0
    memory.out7ffd(0x1F)
    keys = Keys(memory)
    cpu.set_tracer(keys)
    registers[:] = get_registers(dict(PC=MENU_HALT, SP=0x6000), None, False)
    registers[I], registers[IM], registers[IFF] = 0x5E, 2, 1
    frame_profiles = []
    # Проверка трёх подтверждений в одном настоящем проходе и их подавления на следующем кадре.
    for frame_index in range(2):
        registers[T] = (registers[T] // cpu.frame_duration + 1) * cpu.frame_duration
        cpu.run()
        assert cpu.accept_interrupt(registers, memory, MENU_HALT)
        invocations, callbacks, cost = [], [], [0, 0]
        for _ in range(100000):
            pc = registers[PC]
            if pc == MENU_HALT:
                break
            if pc == ENTRY:
                invocations.append((memory[0x609A], memory[0x6330]))
            if pc == DISPATCH:
                callbacks.append(registers[H] * 256 + registers[L])
            step(cost)
        else:
            raise AssertionError('confirmation frame did not return')
        assert registers[SP] == 0x6000 and memory[0x609A] == 3 and memory[0x6330] == 0
        assert invocations == ([(0, 0), (0, 1), (0, 2)] if frame_index == 0 else [(3, 0)] * 3)
        assert callbacks == ([0x62E6] * 3 if frame_index == 0 else [])
        frame_profiles.append(dict(frame=frame_index + 1, LastKey_and_mode_at_invocation=invocations,
                                   handlers=callbacks, final_mode=memory[0x6330], LastKey=memory[0x609A]))

    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=sha256(DISK).hexdigest(), original_RUN_sha256=sha256(raw).hexdigest(),
        source_sha256=sha256((ROOT / 'Source/ArchiveRun/InvokeSelection.asm').read_bytes()).hexdigest(),
        related_source_sha256={name: sha256((ROOT / 'Source/ArchiveRun' / (name + '.asm')).read_bytes()).hexdigest()
                               for name in ('RunMenu', 'MoveSelectionUp', 'ShowOptions', 'ShowMainMenu', 'CycleMemoryMode')},
        separate_child_oracle_report_sha256=child_oracles,
        held_cases=held, dispatch_boundary_cases=prefix_cases, original_callback_return_cases=returning,
        own_M1=dict(held=7, dispatch=26, returning=30), own_T=dict(held=55, dispatch=195, returning=229),
        profiles=[dict(callback=k[0], mode=k[1], M1=k[2], ticks=k[3], cases=v) for k, v in profiles.items()],
        own_bytes_and_R_checked_per_instruction=True, six_own_stack_writes_independently_predicted=True,
        invalid_selection_controls_stop_before_handler_execution=True,
        callback_full_bitmap_oracle_in_this_check=False,
        callback_inherited_registers_compared_with_observed_return_boundary=True,
        Start_loader_execution_in_this_check=False, Visible_in_return_cases=0,
        simultaneous_Zero_Enter_Space_frames=frame_profiles,
        direct_call_IRQ_delivery=False, keyboard_frame_IM2_interrupts_delivered=2,
        NMI_delivered=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ArchiveInvokeBoundaryVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{held} удержаний, {prefix_cases} границ JP и {returning} возвратов исходных обработчиков')
    return result


if __name__ == '__main__':
    inspect()
