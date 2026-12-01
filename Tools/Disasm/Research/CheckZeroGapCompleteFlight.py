"""Клавиатурная последовательность в 117 полных кадрах исходного ACTION.

Документация: ../../../Docs/ActionInputContextData.md#последовательность-нажатий-в-полных-кадрах-action
Загрузочные вызовы TR-DOS обслуживает существующий стенд TraceFlight.
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckIntro import ROOT
from CheckMusic import Simulator
from CheckScreenUpdate import PortTrace
from CheckVoxelBasisRotation import coefficients, reference
from CheckZeroGapKeyboardRotation import control_schedule
from TraceFlight import main as trace_boot
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simutils import IYh, IYl, PC, SP


def inspect(access_observer=None):
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    candidate_bytes = (reports / 'SpawnCounterSmallAngleCandidate.json').read_bytes()
    candidate = json.loads(candidate_bytes)
    schedule = control_schedule(candidate['angles'])
    action = (ROOT / 'Tools/Disasm/Extracted/Active/17_ACTION.C.bin').read_bytes()
    entry = entries[17]
    assert action == disk[entry['offset']:entry['offset'] + entry['length']]
    entry = entries[20]
    table = coefficients(disk[entry['offset']:entry['offset'] + entry['length']])
    frame = 0
    cpu_active = False
    eye_reads, eye_writes, count_writes, opcode_writes = [], [], [], []
    boot_count_writes, boot_opcode_writes = [], []
    initial_frame_state = {}
    accepted_interrupts = []

    class FlightMemory(SliceableMemory):
        def physical(self, address):
            if address < 0x4000:
                return None, address
            return (5 if address < 0x8000 else 2 if address < 0xC000 else self.o7ffd & 7), address & 0x3FFF

        def __getitem__(self, address):
            value = super().__getitem__(address)
            if access_observer is not None and cpu_active and isinstance(address, int):
                bank, offset = self.physical(address)
                access_observer('read', frame, cpu.registers[PC], address, bank, value)
            if cpu_active and frame and isinstance(address, int):
                bank, offset = self.physical(address)
                if bank == 2 and 0x1B98 <= offset < 0x1BA1:
                    eye_reads.append(dict(frame=frame, pc=cpu.registers[PC], address=address, bank=bank,
                                          value=value, kind='instruction_body_read'))
            return value

        def __setitem__(self, address, value):
            if cpu_active:
                bank, offset = self.physical(address)
                if access_observer is not None:
                    access_observer('write', frame, cpu.registers[PC], address, bank, value)
                eye = frame and bank == 2 and 0x1B98 <= offset < 0x1BA1
                count = bank == 5 and offset == 0x288B
                opcode = bank == 5 and offset == 0x3B60
                if eye or count or opcode:
                    event = dict(frame=frame, pc=cpu.registers[PC], address=address, bank=bank,
                                 before=super().__getitem__(address), value=value)
                    if eye:
                        eye_writes.append(event)
                    elif count:
                        (count_writes if frame else boot_count_writes).append(event)
                    elif opcode:
                        (opcode_writes if frame else boot_opcode_writes).append(event)
            super().__setitem__(address, value)

    memory = FlightMemory(out7ffd=0x10)
    for index, value in enumerate(action):
        memory[0x6000 + index] = value
    class FlightSimulator(Simulator):
        def accept_interrupt(self, registers, mem, previous_pc):
            accepted = super().accept_interrupt(registers, mem, previous_pc)
            if accepted:
                accepted_interrupts.append(dict(frame=frame, previous_pc=previous_pc))
            return accepted

    cpu = FlightSimulator(memory, {'PC': 0x6000, 'SP': 0x5FFF, 'IY': 0x5C3A},
                    config={'fast_ldir': False, 'fast_djnz': False})

    class FlightPorts(PortTrace):
        def __init__(self, simulator):
            super().__init__(simulator)
            self.events = self.writes
            self.rows = {255 ^ (1 << index): 255 for index in range(8)}
            self.scanner_reads = Counter()

        def read_port(self, registers, port):
            if port & 255 == 254:
                value = 255
                if frame:
                    for index in range(8):
                        if not (port >> 8) & (1 << index):
                            value &= self.rows[255 ^ (1 << index)]
                if registers[PC] == 0x6F34:
                    self.scanner_reads[frame] += 1
                return value
            if port & 0xC002 == 0xC000:
                assert 0 <= self.outfffd < 16
                return self.ay[self.outfffd]
            assert port & 255 in (31, 223), (registers[PC], port)
            return 0

    ports = FlightPorts(cpu)
    cpu.set_tracer(ports)
    render_inputs, render_outputs, returns = [], [], []
    steps_by_frame = Counter()
    expected_rotation = None
    boot_running = True
    original_opcodes = tuple(cpu.opcodes)
    for opcode, original in enumerate(original_opcodes):
        def execute(original=original):
            nonlocal cpu_active, expected_rotation
            pc = cpu.registers[PC]
            if access_observer is not None:
                bank, offset = memory.physical(pc)
                access_observer('dispatch', frame, pc, pc, bank, memory[pc])
            if frame:
                steps_by_frame[frame] += 1
                assert steps_by_frame[frame] <= 3000000, ('frame instruction limit', frame, pc)
                if not boot_running:
                    assert pc != 0x3D13 and pc >= 0x4000, ('unexpected ROM/DOS entry', frame, pc)
                bank, offset = memory.physical(pc)
                if bank == 2 and 0x1B98 <= offset < 0x1BA1:
                    eye_reads.append(dict(frame=frame, pc=pc, address=pc, bank=bank,
                                          value=memory[pc], kind='opcode_fetch'))
                if pc == 0xE04E and memory.o7ffd & 7 == 0:
                    angles = list(memory[0x9B95:0x9B98])
                    expected_angles = [0, 0, 0] if frame == 1 else list(schedule[frame - 2][1])
                    assert angles == expected_angles
                    words = [memory[a] | memory[a + 1] << 8 for a in range(0x9B00, 0x9B12, 2)]
                    seed = cpu.registers[IYh] * 256 + cpu.registers[IYl]
                    expected_rotation = reference(words, angles, seed, table)[:2]
                    render_inputs.append(dict(frame=frame, angles=angles, IY=seed))
                elif pc == 0xE0C0 and memory.o7ffd & 7 == 0:
                    words = [memory[a] | memory[a + 1] << 8 for a in range(0x9B00, 0x9B12, 2)]
                    seed = cpu.registers[IYh] * 256 + cpu.registers[IYl]
                    assert expected_rotation == (words, seed)
                    render_outputs.append(dict(frame=frame, basis=words, IY=seed))
                    expected_rotation = None
                elif pc == 0xA85C:
                    assert cpu.registers[SP] == 0xBFFE and memory.o7ffd == 0x10
                    returns.append(frame)
            cpu_active = True
            try:
                original()
            finally:
                cpu_active = False
        cpu.opcodes[opcode] = execute

    def boot_observer(frame_index, mem, registers):
        nonlocal frame
        if registers[PC] == 0xA85E:
            frame = frame_index + 1
            if frame == 1:
                initial_frame_state.update(count=memory[0x688B], opcode=memory[0x7B60],
                                           IY=registers[IYh] * 256 + registers[IYl])

    boot = trace_boot(['--verify-flight-cycle', '--frames', '2'], boot_simulator=cpu,
                      ports_factory=lambda mem: ports, instruction_observer=boot_observer,
                      save_reports=False, instruction_limit=2000000)
    boot_running = False
    for load in boot['loads']:
        if 'slot' in load:
            entry = entries[load['slot']]
            data = (ROOT / (entry['path'] + '.sectors.bin')).read_bytes()
            assert data == disk[entry['offset']:entry['offset'] + entry['allocated_length']]
    keys = {'Y': ((253, 2), (254, 4)), 'X': ((191, 4), (191, 2)), 'Turn': ((127, 8), (127, 4))}
    snapshots = []
    for frame in range(2, 118):
        for row in ports.rows:
            ports.rows[row] = 255
        masks = schedule[frame - 1][0] if frame <= 116 else (0, 0, 0)
        for name, mask in zip(('Y', 'X', 'Turn'), masks):
            for bit, (row, key) in enumerate(keys[name]):
                if mask & (1 << bit):
                    ports.rows[row] &= 255 ^ key
        assert cpu.registers[PC] == 0xA85E and cpu.registers[SP] == 0xBFFC
        cpu.run(0xA85E, 0xA85E)
        assert cpu.registers[SP] == 0xBFFC and memory.o7ffd == 0x10
        snapshots.append(dict(frame=frame, count=memory[0x688B], opcode=memory[0x7B60]))
    assert returns == list(range(1, 118))
    assert len(render_inputs) == len(render_outputs) == 117 and expected_rotation is None
    assert all(ports.scanner_reads[index] == 27 for index in range(1, 118))
    assert not eye_reads and not eye_writes and not opcode_writes
    assert not accepted_interrupts
    assert bytes(memory[0x9B98:0x9BA1]) == bytes(9)
    assert all(row['pc'] == 0xDE1D and 0 <= row['value'] <= 6 for row in count_writes)
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        schedule_script_sha256=sha256((ROOT / 'Tools/Disasm/Research/CheckZeroGapKeyboardRotation.py').read_bytes()).hexdigest(),
        candidate_sha256=sha256(candidate_bytes).hexdigest(),
        complete_frames=117, frame_returns=returns, instruction_steps_by_frame=dict(steps_by_frame),
        scanner_reads=dict(ports.scanner_reads), render_inputs=render_inputs, render_outputs=render_outputs,
        frame_snapshots=snapshots, EYE_reads=eye_reads, EYE_writes=eye_writes,
        initial_frame_state=initial_frame_state,
        boot_wide_count_writes=boot_count_writes, boot_schedule_opcode_writes=boot_opcode_writes,
        wide_count_writes=count_writes, schedule_opcode_writes=opcode_writes,
        final_EYE_bytes=bytes(memory[0x9B98:0x9BA1]).hex(), final_opcode=memory[0x7B60],
        final_basis_matches_prepared_IY_zero_candidate=render_outputs[-1]['basis'] == candidate['basis'],
        boot_loads=boot['loads'], boot_first_frame_verification=boot,
        controller_bytes_basis_IY_and_counter_not_reassigned_between_frames=True,
        keyboard_and_AY_register_models_used=True, real_TRDOS_and_BASIC_intro_executed=False,
        boot_TRDOS_service_stub_used=True, IRQ_execution_requested=False,
        accepted_interrupts=accepted_interrupts,
        all_other_game_scenarios_or_global_unused_status_proved=False,
        assembly_executed=False, native_execution=False)
    (reports / 'ZeroGapCompleteFlightVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('117 полных кадров, все углы воспроизведены, EYE не читается и не пишется, опкод остаётся #3E')
    return result


if __name__ == '__main__':
    inspect()
