"""Проверяет средние биты Flags в достигнутом предпросмотре с кадровым IRQ.

Документация: ../../../Docs/PreviewQueue.md#средние-биты-в-достигнутом-кадре-с-irq
"""
from contextlib import redirect_stdout
from copy import deepcopy
from hashlib import sha256
import io
import json

from CheckAwakenBasicRun import BasicReadPorts
from CheckBootBankFileReads import check_intro_transition
from CheckStationFlightCycle import DISK, ROOT, payload
from skoolkit.simutils import E, PC, SP, T


WORKING, NODE = 0xCEFA, 0xC701
PHYSICAL_OFFSETS = (WORKING - 0xC000, NODE - 0xC000)
BUTTONS = (255, 253, 255, 255, 255, 255)


class PreviewMouse(BasicReadPorts):
    buttons = 255

    def read_port(self, registers, port, offset=0):
        if registers[PC] >= 0x4000:
            if port == 0xFADF:
                return self.buttons
            if port == 0xFBDF:
                return 48
            if port == 0xFFDF:
                return 168
        return super().read_port(registers, port, offset)


def inspect():
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    d3d = payload(6)
    opcodes = {0xEEE7: '2aface', 0xEEEA: 'e5', 0xEEFB: '5e', 0xEEFF: 'ed53face'}
    for pc, encoded in opcodes.items():
        raw = bytes.fromhex(encoded)
        assert d3d[pc - 0xC000:pc - 0xC000 + len(raw)] == raw

    def profile(mask):
        frames, interrupts = [], []
        transfer_trace, modified_frame_interrupts = [], []
        first_frame_return = {}
        stage = frame = 0
        injected = False

        def follow(cpu, ports, *_args, mark_context):
            nonlocal stage
            assert not mark_context
            memory, registers = cpu.memory, cpu.registers
            mouse = PreviewMouse(memory)
            for name, value in vars(ports).items():
                if name != 'memory':
                    setattr(mouse, name, deepcopy(value))
            cpu.set_tracer(mouse)
            initial_reads = len(mouse.attempts)
            original_accept = cpu.accept_interrupt
            preview_return = None

            def snapshot():
                banks = [bytearray(bank) for bank in memory.banks]
                flags = [banks[4][offset] for offset in PHYSICAL_OFFSETS]
                for offset in PHYSICAL_OFFSETS:
                    banks[4][offset] &= 0x81
                return dict(registers=list(registers), flags=flags,
                            banks_sha256=[sha256(bank).hexdigest() for bank in banks])

            def accept(registers, mem, previous_pc):
                interrupted = (stage, registers[T], registers[PC], registers[SP], mem.o7ffd)
                accepted = original_accept(registers, mem, previous_pc)
                if accepted:
                    interrupts.append(interrupted)
                    if preview_return is not None and frame == 1 and interrupted[4] & 7 == 4:
                        flags = tuple(memory.banks[4][offset] for offset in PHYSICAL_OFFSETS)
                        assert all(value & 0x7E == mask for value in flags)
                        modified_frame_interrupts.append(dict(T=interrupted[1], PC=interrupted[2],
                                                              SP=interrupted[3], flags=list(flags)))
                return accepted

            cpu.accept_interrupt = accept
            for opcode, operation in enumerate(tuple(cpu.opcodes)):
                def execute(operation=operation):
                    nonlocal frame, injected, preview_return
                    pc = registers[PC]
                    bank_number = memory.o7ffd & 7
                    if pc == 0xE07F and bank_number == 4:
                        assert preview_return is None
                        stack = registers[SP]
                        preview_return = int.from_bytes(bytes(memory[stack:stack + 2]), 'little')
                    if pc == preview_return:
                        if frame == 1:
                            first_frame_return.update(snapshot())
                        preview_return = None
                    if pc not in opcodes or bank_number != 4:
                        operation()
                        return
                    work_offset, node_offset = PHYSICAL_OFFSETS
                    bank = memory.banks[4]
                    if pc == 0xEEE7:
                        frame += 1
                        assert bank[work_offset] in (0, 1)
                        if frame == 1:
                            bank[work_offset] |= mask
                            injected = True
                    operation()
                    if frame == 1:
                        assert injected and bank[work_offset] & 0x7E == mask
                        if pc != 0xEEE7:
                            assert bank[node_offset] == bank[work_offset]
                        if pc in (0xEEFB, 0xEEFF):
                            assert registers[E] == bank[node_offset]
                        transfer_trace.append(dict(PC=pc, flags=bank[work_offset], T=registers[T], SP=registers[SP]))
                cpu.opcodes[opcode] = execute

            for stage, mouse.buttons in enumerate(BUTTONS, 1):
                cpu.run(0x9A81, 0x9A81, interrupts=True)
                assert registers[SP] == 0x5FFF and memory.o7ffd == 0x10
                assert preview_return is None
                frames.append(dict(stage=stage, preview_frames=frame, **snapshot()))
            assert len(mouse.attempts) == initial_reads

        with redirect_stdout(io.StringIO()):
            check_intro_transition(basic, dos, 0, mark_context=False, flight_check=follow)
        assert injected and [row['PC'] for row in transfer_trace] == list(opcodes)
        assert frame == 4 and len(frames) == len(BUTTONS)
        assert modified_frame_interrupts and first_frame_return
        return dict(frames=frames, IRQs=interrupts, transfers=transfer_trace,
                    first_frame_return=first_frame_return, first_frame_render_IRQs=modified_frame_interrupts)

    baseline = profile(0)
    profiles = []
    for mask in (4, 0x7E):
        variant = profile(mask)
        expected = deepcopy(baseline)
        for row in expected['transfers']:
            row['flags'] |= mask
        returned = expected['first_frame_return']
        returned['flags'] = [value | mask for value in returned['flags']]
        for irq in expected['first_frame_render_IRQs']:
            irq['flags'] = [value | mask for value in irq['flags']]
        for frame in expected['frames']:
            if frame['preview_frames'] == 1:
                frame['flags'] = [value | mask for value in frame['flags']]
        assert variant == expected, mask
        profiles.append(dict(mask=mask, transfers=variant['transfers'], first_frame_render_IRQs=variant['first_frame_render_IRQs'],
                             flags_at_preview_return=variant['first_frame_return']['flags'],
                             frames_flags=[row['flags'] for row in variant['frames']]))
    return dict(passed=True, disk_sha256=sha256(DISK).hexdigest(), TRDOS_ROM_sha256=sha256(dos).hexdigest(),
                baseline=baseline, variants=profiles, changed_before_PC=0xEEE7, physical_bank=4,
                absolute_flag_addresses=[WORKING, NODE], mouse_buttons=BUTTONS,
                IRQ_schedule_and_final_registers_equal=True, final_RAM_equal_except_two_flag_addresses=True,
                naturally_nonzero_middle_bits_or_all_accesses_proved=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ReachedPreviewFlagReplayVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверены два варианта Flags в достигнутом просмотре с кадровыми IRQ')
