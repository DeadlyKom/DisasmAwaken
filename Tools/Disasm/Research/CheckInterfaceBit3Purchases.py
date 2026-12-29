"""Парное исполнение покупок в двух панелях при различии только Flags.bit3.

Документация: ../../../Docs/ItemToggle.md#бит-3-в-парном-исполнении-покупок
"""

from contextlib import ExitStack
from hashlib import sha256
import json
from struct import pack
from unittest.mock import patch

import CheckStationTradeSavedTailMouse as trade
from skoolkit.simutils import PC, T


FLAGS = tuple(range(0x3101, 0x33E1, 16))
CACHE = 0x0A20


def observe(cpu, mouse, activation, basic, follow, mask, *, frame_count=21):
    assert len(FLAGS) == 46 and cpu.memory.o7ffd == 0x10
    table = cpu.memory.banks[0]
    assert all(not table[offset] & 8 for offset in FLAGS)
    if mask:
        for offset in FLAGS:
            table[offset] |= mask
    path, io = sha256(), sha256()
    steps = inputs = outputs = 0
    snapshots = []
    initial_ops = tuple(cpu.opcodes)
    run = cpu.run

    def trace_opcode(original):
        def execute():
            nonlocal steps
            path.update(pack('<BH', cpu.memory.o7ffd, cpu.registers[PC]))
            steps += 1
            return original()

        return execute

    def trace_read(original):
        def read(registers, port, *args):
            nonlocal inputs
            value = original(registers, port, *args)
            io.update(pack('<BHHBQ', 0, registers[PC], port, value, registers[T]))
            inputs += 1
            return value

        return read

    def trace_write(original):
        def write(registers, port, value, offset):
            nonlocal outputs
            io.update(pack('<BHHBQB', 1, registers[PC], port, value, registers[T], offset))
            outputs += 1
            return original(registers, port, value, offset)

        return write

    def trace_frame(*args, **kwargs):
        result = run(*args, **kwargs)
        snapshots.append(dict(registers=tuple(cpu.registers), page=cpu.memory.o7ffd,
                              banks=tuple(bytes(bank) for bank in cpu.memory.banks),
                              steps=steps, path_sha256=path.hexdigest(), io_sha256=io.hexdigest(),
                              in_count=inputs, out_count=outputs))
        return result

    try:
        with ExitStack() as stack:
            stack.enter_context(patch.object(cpu, 'run', trace_frame))
            for name in ('in_a_n_tracer', 'in_r_c_tracer', 'ini_tracer', 'out_tracer'):
                callback = getattr(cpu, name)
                if callback is not None:
                    decorate = trace_write if name == 'out_tracer' else trace_read
                    stack.enter_context(patch.object(cpu, name, decorate(callback)))
            for opcode, operation in enumerate(initial_ops):
                cpu.opcodes[opcode] = trace_opcode(operation)
            result = follow(cpu, mouse, activation, basic)
    finally:
        cpu.opcodes[:] = initial_ops
    observed_frames = len(result['frames']) if 'frames' in result else result['mouse_frames']
    assert len(snapshots) == observed_frames == frame_count and steps and inputs and outputs
    return result, snapshots


def compare(original, variant):
    evidence = []
    for frame, (left, right) in enumerate(zip(original, variant, strict=True), 1):
        assert {k: v for k, v in left.items() if k != 'banks'} == {
            k: v for k, v in right.items() if k != 'banks'}, frame
        differences = []
        for bank, (before, after) in enumerate(zip(left['banks'], right['banks'], strict=True)):
            differences.extend((bank, offset, old, new) for offset, (old, new) in
                               enumerate(zip(before, after, strict=True)) if old != new)
        expected = set(FLAGS) | ({CACHE} if frame >= 4 else set())
        assert {(bank, offset) for bank, offset, _, _ in differences} == {(0, offset) for offset in expected}
        assert all(old ^ new == 8 for _, _, old, new in differences)
        evidence.append({k: v for k, v in left.items() if k not in ('registers', 'banks')} | dict(
            frame=frame, register_sha256=sha256(json.dumps(left['registers']).encode()).hexdigest(),
            bitmap_and_attributes_sha256=sha256(left['banks'][5][:0x1B00]).hexdigest(),
            differing_item_flags=len(FLAGS), cached_Flags_bit3_differs=frame >= 4))
    return evidence


def inspect():
    follow = trade.follow_row
    observations, profiles = {}, {}
    for mask in (0, 8):
        def capture(cpu, mouse, activation, basic):
            result, snapshots = observe(cpu, mouse, activation, basic, follow, mask)
            observations[mask, activation] = snapshots
            return result

        with patch.object(trade, 'follow_row', capture):
            profiles[mask] = trade.inspect()
    assert profiles[0] == profiles[8]
    by_panel = {key: compare(observations[0, key], observations[8, key]) for key in (5, 6)}
    return dict(passed=True, original_disk_sha256=profiles[0]['profiles'][0]['original_disk_sha256'],
                changed_flags_bank=0, changed_flags_count=len(FLAGS), mask=8,
                mask_installed_after_opening=True, purchases_match=True, output_by_activation_key=by_panel,
                global_bit3_role_proved=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = trade.opening.ROOT / 'Tools/Disasm/Reports/InterfaceBit3PurchasesVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Совпали все кадры двух торговых панелей и три покупки при изменении Flags.bit3')
