"""Захват и пуск ракеты игрока после вылета с исходного диска.

Документация: ../../../Docs/ActionMissileRequests.md#захват-и-пуск-клавишей-1-после-rom-загрузки
"""
from hashlib import sha256
import json
from pathlib import Path

import CheckMouseDepartureObjectGlyphs as departure
from CheckBootBankFileReads import watch_addresses
from CheckStationMapStackOrigin import observer_controls
from skoolkit.simutils import A, B, C, D, E, F, H, L, IYh, IYl, IXh, IXl, PC, SP


ROOT = Path(__file__).resolve().parents[3]
TARGET = 0x9B1B
STOCK = 0x9C12


class FlightEnded(Exception):
    pass


def check():
    original_ports = departure.BasicReadPorts
    original_transition = departure.check_intro_transition
    original_run = departure.run_with_rom
    active = False
    frame = 0
    initial = {}
    events, key_reads, child_writes = [], [], []
    child = None
    terminal = {}
    watched = {0x72E2, 0xE40E, 0x704C, 0x60AE, 0x6124, 0x6144, 0x70C6,
               0xF57F, 0xF59F, 0xF630, 0xF4EC, 0xF4F2, 0xF4F5, 0xF394, 0x6054}
    flow = json.loads((ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    code = {row['address']: row for group in flow if group['name'] == 'Action'
            for row in group['instructions'] if row['address'] in watched}
    assert set(code) == watched
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    slots = {row['slot']: row['offset'] for row in manifest['entries']}
    for row in code.values():
        raw = bytes.fromhex(row['hex'])
        start = slots[row['slot']] + row['offset']
        assert disk[start:start + len(raw)] == raw
    source_map = (ROOT / 'Tools/Disasm/Reports/SourceMap.json').read_bytes()
    tail_ranges = []
    for row in json.loads(source_map):
        if row['slot'] != 17 or row['kind'] != 'unclassified':
            continue
        offset, length = row['offset'], row['length']
        raw = (ROOT / row['path']).read_bytes()
        start = slots[17] + offset
        assert raw == disk[start:start + length] == bytes(length)
        assert sha256(raw).hexdigest() == row['sha256']
        tail_ranges.append((0x6000 + offset, 0x6000 + offset + length))
    tail_banks = {address: 0 for start, end in tail_ranges for address in range(start, end)}
    assert len(tail_banks) == sum(end - start for start, end in tail_ranges) == 1777
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    tail_controls = observer_controls(basic, tail_banks)
    tail_frames = []

    class KeyboardPorts(original_ports):
        def read_port(self, registers, port, offset=0):
            if active and registers[PC] == 0x6F34 and port & 255 == 0xFE:
                value = {0xFDFE: 0xFC, 0xBFFE: 0xFB}.get(port, 0xFF)
                if port == 0xBFFE and frame == 1:
                    value &= 0xEF
                if port == 0xF7FE and child is None and self.memory[TARGET] != 255 and self.memory[0xA85F] == 0:
                    value &= 0xFE
                if value != 255:
                    key_reads.append(dict(frame=frame, port=port, value=value))
                return value
            return super().read_port(registers, port, offset)

    def run_with_rom(*args, **kwargs):
        nonlocal active
        result = original_run(*args, **kwargs)
        cpu = args[0]
        if cpu.registers[PC] == 0xA85E and cpu.memory.o7ffd == 0x10:
            memory = cpu.memory
            initial.update(stock=list(memory[STOCK:STOCK + 2]), targets=list(memory[TARGET:TARGET + 3]),
                           request=memory[0xAA8E], ship=memory[0x9BCB])
            active = True
        return result

    def transition(*args, **kwargs):
        original_probe = kwargs['cpu_probe']

        def probe(cpu):
            original_probe(cpu)
            memory, registers = cpu.memory, cpu.registers
            original_frame_run = cpu.run
            running = False
            last_pc = None

            class ObservedMemory(type(memory)):
                def __setitem__(self, address, value):
                    if running and child is not None and isinstance(address, int):
                        canonical = address - 0x4000 if address >= 0xC000 and self.o7ffd & 7 == 2 else address
                        if canonical - child in (0, 1, 0x0A, 0x11, 0x12, 0x18):
                            child_writes.append(dict(frame=frame, PC=registers[PC], page=self.o7ffd,
                                                     offset=canonical - child,
                                                     before=self.banks[2][canonical - 0x8000], after=value))
                    return super().__setitem__(address, value)

            memory.__class__ = ObservedMemory
            for opcode, operation in enumerate(tuple(cpu.opcodes)):
                def execute(operation=operation):
                    nonlocal frame, child, running, last_pc
                    event = None
                    if active and memory.o7ffd == 0x10:
                        pc = registers[PC]
                        if pc == 0xA85E:
                            frame += 1
                            if child is not None and (memory[child + 1] == 0x80 or memory[child + 0x12] != 0x11):
                                terminal.update(component0=int.from_bytes(bytes(memory[child:child + 2]), 'little'),
                                                reuse=memory[child + 0x18], class_code=memory[child + 0x12],
                                                value11=memory[child + 0x11], stock=list(memory[STOCK:STOCK + 2]))
                                raise FlightEnded('child_released')
                        if pc in watched:
                            raw = bytes.fromhex(code[pc]['hex'])
                            assert bytes(memory[pc:pc + len(raw)]) == raw
                            ix = registers[IXh] << 8 | registers[IXl]
                            iy = registers[IYh] << 8 | registers[IYl]
                            event = dict(frame=frame, PC=pc, IX=ix, IY=iy, A=registers[A],
                                         B=registers[B], C=registers[C], F=registers[F],
                                         DE=registers[D] << 8 | registers[E], previous_PC=last_pc,
                                         HL=registers[H] << 8 | registers[L],
                                         value11=memory[(ix + 0x11) & 0xFFFF],
                                         class_code=memory[(ix + 0x12) & 0xFFFF],
                                         state_code=memory[(ix + 0x0A) & 0xFFFF],
                                         targets_before=list(memory[TARGET:TARGET + 3]),
                                         stock_before=list(memory[STOCK:STOCK + 2]))
                            if pc in (0xF57F, 0xF4F2, 0xF4F5, 0xF394) and ix != child:
                                event = None
                            if pc == 0xF394 and event is not None:
                                sp = registers[SP]
                                event['stack_return'] = memory[sp] | memory[(sp + 1) & 0xFFFF] << 8
                            if pc == 0x6054:
                                raise FlightEnded('noise')
                        last_pc = pc
                    running = True
                    try:
                        operation()
                    finally:
                        running = False
                    if event is not None:
                        event.update(next_PC=registers[PC], targets_after=list(memory[TARGET:TARGET + 3]),
                                     stock_after=list(memory[STOCK:STOCK + 2]))
                        events.append(event)
                        if event['PC'] == 0x6124 and event['A'] == 1:
                            child = event['IY']
                            event['child_value11_after'] = memory[child + 0x11]
                cpu.opcodes[opcode] = execute

            def observed_run(*args, **kwargs):
                if not active or args != (0xA85E, 0xA85E) or not kwargs.get('interrupts'):
                    return original_frame_run(*args, **kwargs)
                frame_number = frame + 1
                bank = memory.banks[0]
                assert all(bank[address - 0xC000] == 0 for address in tail_banks)
                with watch_addresses(cpu, tail_banks, tail_banks) as accesses:
                    result = original_frame_run(*args, **kwargs)
                assert all(bank[address - 0xC000] == 0 for address in tail_banks)
                assert not accesses, (frame_number, accesses[:10])
                tail_frames.append(frame_number)
                return result

            cpu.run = observed_run

        kwargs['cpu_probe'] = probe
        return original_transition(*args, **kwargs)

    stop = 'frames_completed'
    try:
        departure.BasicReadPorts = KeyboardPorts
        departure.check_intro_transition = transition
        departure.run_with_rom = run_with_rom
        try:
            departure.inspect(frames=128)
        except FlightEnded as reached:
            stop = reached.args[0]
    finally:
        departure.BasicReadPorts = original_ports
        departure.check_intro_transition = original_transition
        departure.run_with_rom = original_run
    assert active and initial == dict(stock=[5, 0], targets=[255] * 3, request=0, ship=6), initial
    assert (stop, frame, child) == ('child_released', 42, 0xA140)
    assert tail_frames == list(range(1, 42))
    assert terminal == dict(component0=0x8000, reuse=255, class_code=0x11, value11=1, stock=[4, 0])
    capture, = [row for row in events if row['PC'] == 0xE40E]
    launch, = [row for row in events if row['PC'] == 0x60AE]
    ownership, = [row for row in events if row['PC'] == 0x6124]
    stock, = [row for row in events if row['PC'] == 0x70C6]
    assert capture['frame'] == launch['frame'] == ownership['frame'] == stock['frame'] == 39
    assert capture['DE'] == TARGET and capture['targets_after'] == [0, 255, 255]
    assert launch['C'] == 0 and launch['targets_before'] == [255, 255, 255]
    assert (ownership['IY'], ownership['child_value11_after']) == (child, 1)
    assert stock['stock_before'] == [5, 0] and stock['stock_after'] == [4, 0]
    sweep, = [row for row in events if row['PC'] == 0xF4EC and row['HL'] == child + 1]
    sweep_call, = [row for row in events if row['PC'] == 0xF4F2]
    release, = [row for row in events if row['PC'] == 0xF394]
    assert (sweep['frame'], sweep['IX'], sweep['class_code'], sweep['state_code']) == (41, 0xA100, 0x12, 0x0A)
    assert (sweep_call['frame'], sweep_call['IX'], sweep_call['next_PC']) == (41, child, 0xEA29)
    assert (release['frame'], release['previous_PC'], release['stack_return']) == (41, 0xEAE6, 0xF4F5)
    assert not any(row['PC'] in (0xF59F, 0xF630) and row['IX'] == child for row in events)
    return dict(passed=True, original_disk_sha256=manifest['sha256'], initial=initial, terminal=terminal,
                producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                departure_model_sha256=sha256(Path(departure.__file__).read_bytes()).hexdigest(),
                stop=stop, frame=frame, child=child, events=events, key_reads=key_reads,
                child_writes=child_writes, input_changes_only_on_original_keyboard_read=True,
                unclassified_tail=dict(source_map_sha256=sha256(source_map).hexdigest(),
                    bank=0, ranges=tail_ranges, bytes=len(tail_banks), completed_frames=tail_frames,
                    access_events=[], all_original_bytes_preserved_at_frame_boundaries=True,
                    observer_controls=tail_controls),
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = check()
    report = ROOT / 'Tools/Disasm/Reports/ReachedPlayerMissileVerification.json'
    report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, terminal_frame=result['frame'], child=result['child'])))
