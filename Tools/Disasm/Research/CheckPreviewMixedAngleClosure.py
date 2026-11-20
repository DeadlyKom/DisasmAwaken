"""Точное замыкание параметров двух исходных шагов, без исполнения полного кадра.

Документация: ../../../Docs/PreviewFrame.md#замыкание-смешанных-шагов
"""
from collections import deque
from hashlib import sha256
import json
from pathlib import Path

from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers


def advance(state, special):
    first, second, third = state
    return (8, (second + 2) & 255, 0) if special else (
        (first + 1) & 255, (second + 2) & 255, (third + 3) & 255)


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 6)
    data = disk[entry['offset']:entry['offset'] + entry['length']]
    initial_state = tuple(data[0xDC7:0xDCA])
    assert initial_state == (0, 0, 0)
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    rows = [row for group in flow if group['name'] == 'D3D' for row in group['instructions']
            if 0xE07F <= row['address'] < 0xE0AD]
    code = {row['address']: row for row in rows}
    assert code[0xE07F]['operation'] == 'DEC A'
    assert code[0xE080]['operation'].startswith('JR NZ,')
    # Каждая исходная команда префикса сверяется с оригинальным D3D до применения переходов.
    for row in rows:
        raw = bytes.fromhex(row['hex'])
        assert data[row['offset']:row['offset'] + len(raw)] == raw
    states, pending = {initial_state: 0}, deque([initial_state])
    # Обход обеих ветвей строит наименьшее замкнутое множество, а не ограниченную длиной серию.
    while pending:
        state = pending.popleft()
        for special in (False, True):
            following = advance(state, special)
            if following not in states:
                states[following] = states[state] + 1
                pending.append(following)
    pure_general = {((n & 255), (2 * n) & 255, (3 * n) & 255) for n in range(256)}
    after_special = {(a, b, (3 * (a - 8)) & 255) for a in range(256) for b in range(0, 256, 2)}
    assert not pure_general.intersection(after_special)
    assert set(states) == pure_general | after_special
    assert len(states) == 33024 and len(after_special) == 32768
    # Независимый конструктивный путь S^s G^k подтверждает достижимость каждой тройки второго множества.
    for a, b, c in after_special:
        k = (a - 8) & 255
        s = ((b // 2 - k) % 128) or 128
        assert 1 <= s <= 128 and 0 <= k <= 255
        assert (a, b, c) == ((8 + k) & 255, (2 * (s + k)) & 255, (3 * k) & 255)

    class Memory(list):
        recording = False

        def __setitem__(self, address, value):
            if self.recording:
                assert isinstance(address, int)
                self.writes.append((self.cpu.registers[PC], address, value))
            super().__setitem__(address, value)

    memory = Memory([0] * 65536)
    memory[0xC000:0xC000 + len(data)] = data
    cpu = Simulator(memory)
    memory.cpu = cpu
    initial = get_registers(dict(SP=0x7FFE, HL=0x1357, DE=0x2468, BC=0x369C,
                                IX=0x47AD, IY=0x5C3A), None, False)
    transitions = 0
    # Обе реальные ветви исполняются для каждой достижимой тройки до CALL построителя очереди.
    for state in sorted(states):
        for special in (False, True):
            memory[0xCDC7:0xCDCA] = state
            cpu.registers[:] = initial
            cpu.registers[PC], cpu.registers[0] = 0xE07F, int(special)
            memory.writes = []
            memory.recording = True
            for steps in range(12):
                pc = cpu.registers[PC]
                if pc == 0xE0AD:
                    break
                assert pc in code
                cpu.run()
            else:
                raise AssertionError(('prefix_limit', state, special))
            memory.recording = False
            wanted = advance(state, special)
            assert tuple(memory[0xCDC7:0xCDCA]) == wanted
            assert steps == (10 if special else 11)
            assert cpu.registers[SP] == 0x7FFE
            assert len(memory.writes) == 3
            assert {address for _, address, _ in memory.writes} == {0xCDC7, 0xCDC8, 0xCDC9}
            transitions += 1
    assert transitions == 66048
    mixed_example = advance(advance(initial_state, True), False)
    assert mixed_example == (9, 4, 3)
    assert mixed_example not in pure_general
    assert mixed_example not in {(8, (2 * n) & 255, 0) for n in range(128)}
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), original_prefix_instructions=len(rows),
        initial_angles=list(initial_state), reachable_angle_states=len(states),
        reachable_without_special=256, reachable_after_special=32768,
        shortest_path_maximum=max(states.values()), original_CPU_transitions=transitions,
        reachable_states_sha256=sha256(b''.join(bytes(state) for state in sorted(states))).hexdigest(),
        exact_finite_closure_and_constructive_reachability_checked=True,
        all_reachable_states_both_original_prefixes_checked=True,
        second_component_even_in_all_states=True,
        mixed_state_outside_separate_periods=list(mixed_example), mixed_example_steps=[1, 0],
        only_three_angle_bytes_written=True, prefix_stop_before_queue=0xE0AD,
        fixed_initial_D3D_state_and_original_commands_required=True,
        queue_and_render_effects_on_angles_proved=False,
        arbitrary_external_writers_or_full_frame_reachability_proved=False,
        full_frames_or_contour_bounds_for_all_states_checked=False,
        IRQ_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'PreviewMixedAngleClosureVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, reachable_angle_states=len(states),
                         original_CPU_transitions=transitions, shortest_path_maximum=max(states.values()))))


if __name__ == '__main__':
    check()
