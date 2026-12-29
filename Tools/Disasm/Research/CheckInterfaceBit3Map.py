"""Парные ROM-цепочки карты и предпросмотра при разном Flags.bit3.

Документация: ../../../Docs/Interface.md#бит-3-при-открытии-карты-и-выборе-контракта
"""
import argparse
from collections import deque
from copy import deepcopy
from contextlib import redirect_stdout
from hashlib import sha256
import json
import io
from pathlib import Path
from struct import pack
from unittest.mock import patch

import CheckMapCallbackMouseOrigin as mouse_map
from CheckAwakenBasicRun import BasicReadPorts
from CheckInterfaceBit3Purchases import CACHE, FLAGS
from CheckStationFlightCycle import payload
from skoolkit.simutils import A, F, H, L, PC, SP


STACK_BYTES = (0x9C3D, 0x9C3E)
SAVE_AF = 0x9AF6
AF_PRODUCERS = (0x9EAC, 0x9EB1, 0x63C5, 0x63D4, 0xC2A2)


def run_profile(mask, *, preview=False):
    load = mouse_map.check_intro_transition
    frames = []
    preview_entries = []

    def transition(*args, flight_check, **kwargs):
        def watch(cpu, *flight_args, **flight_kwargs):
            memory = cpu.memory
            assert memory.o7ffd == 0x10 and all(not memory.banks[0][offset] & 8 for offset in FLAGS)
            if mask:
                for offset in FLAGS:
                    memory.banks[0][offset] |= mask
            run = cpu.run
            original_ops = tuple(cpu.opcodes)
            path = sha256()
            last_writes = {}
            recent_af = deque(maxlen=32)
            saved_af_source = ()
            af_producers = {}
            saved_af_producers = {}
            running = False
            memory_type = type(memory)

            class Observed(memory_type):
                def __setitem__(self, address, value):
                    if running and address in STACK_BYTES:
                        last_writes[address] = (cpu.registers[PC], cpu.registers[SP], value)
                    return super().__setitem__(address, value)

            def trace_opcode(original):
                def execute():
                    nonlocal running, saved_af_source, saved_af_producers
                    registers = cpu.registers
                    pc, page = registers[PC], memory.o7ffd
                    before_a, before_f = registers[A], registers[F]
                    if preview and pc == 0xE07F and page & 7 == 4:
                        preview_entries.append(dict(frame=len(frames) + 1, SP=registers[SP]))
                    if pc == SAVE_AF:
                        saved_af_source = tuple(recent_af)
                        saved_af_producers = af_producers.copy()
                    hl = registers[H] << 8 | registers[L] if pc in AF_PRODUCERS else None
                    path.update(pack('<BH', page, pc))
                    running = True
                    try:
                        return original()
                    finally:
                        running = False
                        state = (pc, page, before_a, before_f, registers[A], registers[F])
                        if not recent_af or recent_af[-1] != state:
                            recent_af.append(state)
                        if hl is not None:
                            af_producers[pc] = (hl, *state[2:])
                return execute

            def trace_frame(*run_args, **run_kwargs):
                result = run(*run_args, **run_kwargs)
                assert run_args == (0x9A81, 0x9A81) and run_kwargs.get('interrupts')
                frames.append(dict(registers=tuple(cpu.registers), page=memory.o7ffd,
                                   banks=tuple(bytes(bank) for bank in memory.banks), path=path.hexdigest(),
                                   stack_last_writes=last_writes.copy(), saved_af_source=saved_af_source,
                                   saved_af_producers=saved_af_producers))
                return result

            try:
                memory.__class__ = Observed
                cpu.opcodes[:] = [trace_opcode(operation) for operation in original_ops]
                with patch.object(cpu, 'run', trace_frame):
                    return flight_check(cpu, *flight_args, **flight_kwargs)
            finally:
                cpu.opcodes[:] = original_ops
                memory.__class__ = memory_type

        return load(*args, flight_check=watch, **kwargs)

    if preview:
        folder = mouse_map.ROOT / 'Tools/Disasm/Research'
        basic = (folder / 'vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
        dos = (folder / 'Runtime/Unreal/rom/trdos504t.rom').read_bytes()
        with redirect_stdout(io.StringIO()):
            result = transition(basic, dos, 0, mark_context=False, flight_check=follow_preview_mouse)
        assert len(frames) == 6 and [entry['SP'] for entry in preview_entries] == [0x5FF7, 0x5FF9, 0x5FFB, 0x5FFB]
        return dict(original_disk_sha256=sha256((mouse_map.ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest(),
                    input_preview_entries=preview_entries, **result['flight_transition']), frames

    old_report = mouse_map.ROOT / 'Tools/Disasm/Reports/ContractMapButtonMouseVerification.json'
    old_contents = old_report.read_bytes()
    write = Path.write_text

    def keep_baseline(path, data, *args, **kwargs):
        if path == old_report:
            return len(data)
        return write(path, data, *args, **kwargs)

    with patch.object(mouse_map, 'check_intro_transition', transition), patch.object(Path, 'write_text', keep_baseline):
        result = mouse_map.check(first_press_chord=True, then_center_contract=True)
    assert old_report.read_bytes() == old_contents
    assert len(frames) == len(result['frames']) + len(result['contract_button_trace']['frames'])
    return result, frames


def follow_preview_mouse(cpu, ports, basic_rom, dos_rom, set_rom, *, mark_context):
    memory = cpu.memory
    assert not mark_context and bytes(memory[0xF16D:0xF171]) == bytes((10, 21, 5, 2))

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

    mouse = PreviewMouse(memory)
    for name, value in vars(ports).items():
        if name != 'memory':
            setattr(mouse, name, deepcopy(value))
    cpu.set_tracer(mouse)
    attempts = len(mouse.attempts)
    for buttons in (255, 253, 255, 255, 255, 255):
        mouse.buttons = buttons
        cpu.run(0x9A81, 0x9A81, interrupts=True)
        assert cpu.registers[SP] == 0x5FFF and memory.o7ffd == 0x10
        assert bytes(memory[0x6307:0x6309]) == bytes((96, 176))
    assert len(mouse.attempts) == attempts
    return dict(periodic_callback=memory[0x9A89] | memory[0x9A8A] << 8, new_disk_attempts=0)


def inspect():
    raw = payload(4)
    encoded = {0x680: 'F1', 0x671: 'F5', 0x3EAC: '7E', 0x3EB1: 'EE01',
               0x3EB9: '76', 0x6089: '76', 0x62A2: '7E', 0x3AF6: 'F5'}
    for offset, hex_bytes in encoded.items():
        op = bytes.fromhex(hex_bytes)
        assert raw[offset:offset + len(op)] == op
    original, frames = run_profile(0)
    changed, changed_frames = run_profile(8)
    assert original == changed
    checkpoints = []
    for frame, (left, right) in enumerate(zip(frames, changed_frames, strict=True), 1):
        assert all(left[field] == right[field] for field in ('registers', 'page', 'path')), frame
        assert all(left['banks'][bank] == right['banks'][bank] for bank in (1, 3, 4, 5, 6, 7)), frame
        differences = {offset for offset, (old, new) in enumerate(zip(left['banks'][0], right['banks'][0], strict=True))
                       if old != new}
        assert differences in (set(FLAGS), {*FLAGS, CACHE}), (frame, sorted(differences - set(FLAGS)))
        assert all(left['banks'][0][offset] ^ right['banks'][0][offset] == 8 for offset in differences)
        stack_differences = []
        for offset, (old, new) in enumerate(zip(left['banks'][2], right['banks'][2], strict=True)):
            if old == new:
                continue
            address = offset + 0x8000
            assert address in STACK_BYTES, (frame, address)
            left_write, right_write = (row['stack_last_writes'][address] for row in (left, right))
            assert left_write[:2] == right_write[:2] and left_write[2] == old and right_write[2] == new
            assert left_write[:2] == (SAVE_AF, STACK_BYTES[0])
            assert old ^ new == (0x0C if address == STACK_BYTES[0] else 8)
            stack_differences.append(dict(address=address, PC=left_write[0], SP_at_write=left_write[1],
                                          original=old, bit3_set=new, diff_mask=old ^ new))
        checkpoints.append(dict(frame=frame, execution_path_sha256=left['path'],
                                screen_sha256=sha256(left['banks'][5][:0x1B00]).hexdigest(),
                                cached_flags_bit3_differs=CACHE in differences,
                                stack_differences=stack_differences))
        if stack_differences:
            key, reader, producer, halt = {2: (3, 0x9EAC, 0x63D4, 0x9EB9),
                5: (20, 0xC2A2, 0xC2A2, 0xC089), 10: (18, 0x9EAC, 0x63D4, 0x9EB9)}[frame]
            source_address = 0xF101 + 16 * key
            traces = []
            for row in (left, right):
                states = row['saved_af_producers']
                assert states[reader][0] == source_address
                if reader == 0x9EAC:
                    result = states[reader][3] ^ 1
                    flags = (result & 0xA8) | (4 if result.bit_count() % 2 == 0 else 0)
                    target_af = (result, flags)
                    assert states[0x9EB1][1] == states[reader][3]
                    assert states[0x9EB1][3:] == states[0x63C5][1:3] == states[producer][3:] == target_af
                else:
                    assert states[reader][2] == states[reader][4]
                    target_af = states[reader][3:]
                trail = row['saved_af_source']
                start = next(index for index, state in enumerate(trail) if state[0] == producer)
                assert trail[start][4:] == target_af
                assert halt in {state[0] for state in trail[start + 1:]}
                assert all(state[2:4] == state[4:] == target_af for state in trail[start + 1:])
                traces.append(dict(flag_byte=states[reader][3], before_IRQ_AF=target_af,
                                   PCs_until_IRQ_save=[state[0] for state in trail[start:]]))
            checkpoints[-1]['AF_source'] = dict(item=key, address=source_address, original_reader=reader,
                                               last_AF_producer=producer, interrupted_HALT=halt, traces=traces)
    assert [row['frame'] for row in checkpoints if row['stack_differences']] == [2, 5, 10]
    return dict(passed=True, original_disk_sha256=original['original_disk_sha256'],
                map_callback=original['callbacks'], contract_choice=original['contract_button_trace'],
                changed_item_flags=len(FLAGS), changed_bit=3, changed_only_model_RAM=True,
                stack_writer=dict(PC=SAVE_AF, opcode='f5', instruction='PUSH AF', physical_bank=2),
                seeded_before_opening=True, frames=checkpoints,
                global_bit3_role_proved=False, assembly_executed=False, native_execution=False)


def inspect_preview():
    original, frames = run_profile(0, preview=True)
    changed, changed_frames = run_profile(8, preview=True)
    assert original == changed
    assert len(original['input_preview_entries']) == 4
    snapshots = []
    for frame, (before, after) in enumerate(zip(frames, changed_frames, strict=True), 1):
        assert (before['registers'], before['page'], before['path']) == (
            after['registers'], after['page'], after['path']), frame
        assert all(before['banks'][bank] == after['banks'][bank] for bank in (1, 3, 4, 5, 6, 7))
        flags = {i for i, (left, right) in enumerate(zip(before['banks'][0], after['banks'][0], strict=True))
                 if left != right}
        assert flags in (set(FLAGS), {*FLAGS, CACHE}), (frame, sorted(flags - set(FLAGS)))
        assert all(before['banks'][0][i] ^ after['banks'][0][i] == 8 for i in flags)
        stack = []
        for offset, (left, right) in enumerate(zip(before['banks'][2], after['banks'][2], strict=True)):
            if left == right:
                continue
            address = offset + 0x8000
            assert address in STACK_BYTES, (frame, address)
            assert before['stack_last_writes'][address] == (SAVE_AF, STACK_BYTES[0], left)
            assert after['stack_last_writes'][address] == (SAVE_AF, STACK_BYTES[0], right)
            assert left ^ right == (0x0C if address == STACK_BYTES[0] else 8)
            stack.append(dict(address=address, PC=SAVE_AF, baseline=left, altered=right))
        snapshots.append(dict(frame=frame, cached_flags_bit3_differs=CACHE in flags,
            stack_residue=stack, execution_path_sha256=before['path'],
            preview_bank_sha256=sha256(before['banks'][4]).hexdigest(),
            screens_sha256=sha256(before['banks'][5][:0x1B00] + before['banks'][7][:0x1B00]).hexdigest()))
    return dict(passed=True, original_disk_sha256=original['original_disk_sha256'],
                preview_entries=original['input_preview_entries'], frames=snapshots,
                changed_item_flags=len(FLAGS), changed_bit=3, changed_only_model_RAM=True,
                periodic_callback=original['periodic_callback'], new_disk_attempts=original['new_disk_attempts'],
                all_boundary_registers_equal=True, global_bit3_role_proved=False,
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preview', action='store_true')
    args = parser.parse_args()
    result = inspect_preview() if args.preview else inspect()
    name = 'InterfaceBit3PreviewVerification.json' if args.preview else 'InterfaceBit3MapVerification.json'
    report = mouse_map.ROOT / 'Tools/Disasm/Reports' / name
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f"Регистры и ход выполнения совпали во всех {len(result['frames'])} кадрах")
