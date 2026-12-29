"""Широкий счётчик с исходным станционным блоком состояния вместо сырых полей ACTION.

Разбор 512 байтов: ../../../Docs/ActionNewsOrdersAndJumpCost.md#обход-перенесённого-состояния
Документация: ../../../Docs/ActionTransferredPlayerFields.md#счётчик-128-с-подготовленным-станционным-контекстом
"""
from hashlib import sha256
import json
from pathlib import Path

import CheckSpawnGateOpcode as gate
import CheckSpawnCounterEyeContinuation as continuation
from CheckMusic import PC, SP
from skoolkit.simutils import IYh, IYl
from StationLegacyReturnPublication import inspect_delta

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'


def follow_frames(cpu, memory, disk, entries, codes, count):
    """Продолжение текущего CPU без назначения регистров, RAM и страницы."""
    from CheckScreenUpdate import PortTrace

    class Ports(PortTrace):
        def read_port(self, registers, port):
            if port & 0xC002 == 0xC000:
                assert 0 <= self.outfffd < 16
                return self.ay[self.outfffd]
            assert port & 255 in (0xFE, 0x1F, 0xDF), (registers[PC], port)
            return 255 if port & 255 == 0xFE else 0

    # Копирование состояния наблюдателя сохраняет снимок портов первого кадра.
    ports = Ports(cpu)
    for name in ('out7ffd', 'border', 'outfe', 'outfffd'):
        setattr(ports, name, getattr(cpu.tracer, name))
    ports.ay = cpu.tracer.ay.copy()
    cpu.set_tracer(ports)
    allowed = {(row['target_slot'], row['target_offset'] + index)
               for row in json.loads((REPORTS / 'ModifiedCode.json').read_bytes())
               for index in range(row['size'])}
    frames, overlaps, differences = [], [], set()
    steps, frame_start = 0, 0
    reason = 'bounded_instruction_limit'
    for _ in range(10000000):
        pc, bank = cpu.registers[PC], memory.o7ffd & 7
        region = 'Action' if pc < 0xC000 else {
            0: 'Action', 1: 'Controls', 3: 'Voxel', 4: 'ThreeD'}.get(bank)
        if region == 'Action' and pc == 0xE5A5:
            from InspectZ80 import decoder
            entry = entries[17]
            original = bytes(0x6000) + disk[entry['offset']:entry['offset'] + entry['length']]
            instruction = decoder(original).disassemble(pc, pc + 1, 'h')[0]
            assert instruction.operation == 'LD A,L' and bytes(instruction.bytes) == b'\x7D'
            row = dict(hex='7d', slot=17, offset=0x85A5)
            overlaps.append(dict(step=steps, frame=len(frames) + 2, pc=pc, bank=bank))
        elif region not in codes or pc not in codes[region]:
            reason = 'before_unregistered_instruction'
            break
        else:
            row = codes[region][pc]
        raw = bytes.fromhex(row['hex'])
        start = entries[row['slot']]['offset'] + row['offset']
        assert disk[start:start + len(raw)] == raw
        actual = bytes(memory[pc:pc + len(raw)])
        assert len(actual) == len(raw)
        if region == 'Action' and pc == 0xE5A5:
            assert bank == 0 and actual == b'\x7D'
        assert all(a == b or (row['slot'], row['offset'] + index) in allowed
                   for index, (a, b) in enumerate(zip(raw, actual)))
        differences.update((region, pc + index) for index, (a, b) in enumerate(zip(raw, actual)) if a != b)
        # HALT требует отдельной модели прерывания, здесь пробуждение не подставляется.
        if actual[0] == 0x76:
            reason = 'before_HALT_requires_interrupt'
            break
        cpu.run()
        steps += 1
        if cpu.registers[PC] == 0xA85C:
            frames.append(dict(frame=len(frames) + 2, instruction_steps=steps - frame_start,
                indices=list(memory.banks[2][0x1BCB:0x1BCD]), counter=memory[0x688B],
                PC=cpu.registers[PC], SP=cpu.registers[SP], page=memory.o7ffd))
            frame_start = steps
            if len(frames) == count:
                reason = 'requested_frames_returned'
                break
    return dict(reason=reason, requested_extra_frames=count, completed_frames=frames,
        instruction_steps=steps, final_PC=cpu.registers[PC], final_SP=cpu.registers[SP],
        final_page=memory.o7ffd, final_indices=list(memory.banks[2][0x1BCB:0x1BCD]),
        final_counter=memory[0x688B], overlapping_entries=overlaps,
        modified_instruction_positions=[dict(region=region, address=address)
                                        for region, address in sorted(differences)],
        port_write_count=len(ports.writes), port_writes_sha256=sha256(
            json.dumps(ports.writes, separators=(',', ':')).encode()).hexdigest(),
        no_PC_register_RAM_or_page_assignments=True)


def validate_following_frames(following, count):
    """Успех требует всех запрошенных возвратов, досрочная остановка не является прохождением."""
    assert type(count) is int and 1 <= count <= 6
    assert following['reason'] == 'requested_frames_returned'
    assert following['requested_extra_frames'] == count
    frames = following['completed_frames']
    assert [row['frame'] for row in frames] == list(range(2, count + 2))
    assert [row['indices'] for row in frames] == [
        [4, 255], [3, 255], [2, 255], [1, 255], [0, 255], [255, 254]][:count]
    assert [row['instruction_steps'] for row in frames] == [
        655126, 628645, 629961, 621439, 620377, 627527][:count]
    assert following['instruction_steps'] == sum(row['instruction_steps'] for row in frames)
    assert all((row['PC'], row['SP'], row['page'], row['counter']) ==
               (0xA85C, 0xC000, 0x10, 128) for row in frames)
    assert (following['final_PC'], following['final_SP'], following['final_page'],
            following['final_counter']) == (0xA85C, 0xC000, 0x10, 128)
    assert following['final_indices'] == frames[-1]['indices']
    assert following['index_CPU_writes'] == [event
        for old, new in list(zip((5, 4, 3, 2, 1, 0), (4, 3, 2, 1, 0, 255)))[:count]
        for event in (dict(pc=0x6932, bank=2, address=0x9BCB, old_value=old, value=new),
                      dict(pc=0x6935, bank=2, address=0x9BCC, old_value=255,
                           value=254 if old == 0 else 255))]


def replay_context(disk, entries, flow, snapshot, *, returning):
    """Исполнение двух фрагментов LDIR с раздельной загрузкой кода по физическим смещениям."""
    from CheckMusic import Simulator, get_registers

    memory = bytearray(65536)
    cpu = Simulator(memory)
    cpu.registers[:] = get_registers(dict(SP=0xBFFE), None, False)
    source, dest, size = (0x9BBD, 0x983B, 481) if returning else (0x983B, 0x9BBD, 512)
    assert len(snapshot) == 512
    memory[source:source+512] = snapshot
    expected = bytearray(snapshot)
    expected[2], expected[3] = expected[3], expected[2]
    segments = (('Controls', 0xDCF2, 0xDD0B), ('Controls', 0x4220, 0x422B)) if returning else (
                ('Station', 0x7E99, 0x7EB2), ('StationExit', 0x4237, 0x4242))
    for index, (region, start, stop) in enumerate(segments):
        pc = start
        while pc < stop:
            row = flow[region][pc]
            data = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert data == disk[offset:offset+len(data)]
            memory[pc:pc+len(data)] = data
            pc += len(data)
        assert pc == stop
        # Заполнение приёмника инверсией позволяет проверить точную границу даже для нулевых байтов.
        target, count = (dest, size) if index else (0x4000, 512)
        guard = bytes(b ^ 255 for b in expected)
        memory[target:target+512] = guard
        cpu.registers[PC] = start
        for _ in range(530):
            if cpu.registers[PC] == stop:
                break
            assert start <= cpu.registers[PC] < stop
            cpu.run()
        assert cpu.registers[PC] == stop
        assert memory[target:target+512] == expected[:count] + guard[count:]
    if not returning:
        return bytes(memory[dest:dest+512])

    # Проверка входа карты с результатом второго LDIR, без вызова загрузчика и без замены кодов.
    map_entry = entries[7]
    start = map_entry['offset']
    data = disk[start:start + map_entry['length']]
    assert len(data) <= 0x4000
    memory[0xC000:0xC000+len(data)] = data
    assert memory[0x99A3] == 0xFF
    cpu.registers[PC] = 0xC0F9
    path = []
    for pc in (0xC0F9, 0xC0FD, 0xC100, 0xC101, 0xC102, 0xC103, 0xC105):
        assert cpu.registers[PC] == pc
        row = flow['Map'][pc]
        assert row['slot'] == 7 and row['offset'] == pc - 0xC000
        assert bytes.fromhex(row['hex']) == memory[pc:pc + len(row['hex'])//2]
        path.append(pc)
        cpu.run()
    assert cpu.registers[PC] == 0xC124
    return dict(station_copy_bytes=size, first_code=memory[0x99A3], map_path=path,
                stop=cpu.registers[PC], marker_calls=0, full_docking_not_executed=True)


class TransferredVectors:
    """Сверка пересечения 512 байтов с проекцией и движением без подстановки значений."""

    BASE, SAVE, END = 0x9B27, 0x9BBD, 0x9DBD
    FIRST, LAST = (SAVE - BASE) // 12, (END - 1 - BASE) // 12
    READ = (0x68CE, 0x68D1, 0x68E8, 0x68EB, 0x68F6, 0x68F9, 0x6910, 0x6913,
            0x691E, 0x6921, 0x6938, 0x693B)
    WRITE = (0x68E2, 0x68E5, 0x68F0, 0x68F3, 0x690A, 0x690D, 0x6918, 0x691B,
             0x6932, 0x6935, 0x6940, 0x6943)
    NEAR = (0x6C05, 0x6C07, 0x6C09, 0x6C0C, 0x6C0E, 0x6C10, 0x6C13, 0x6C15, 0x6C17)
    FAR = (0x6B6F, 0x6B9D, 0x6BCB)
    TEST = (0x6A29, 0x6A40, 0x6A57)
    WINDOWS = (('news', 0x9C41, 0x9C48), ('orders', 0x9C48, 0x9C88),
               ('jump_pair', 0x9C8A, 0x9C8C), ('codes', 0x9D25, 0x9D30))

    def __init__(self, memory, context, replay):
        self.replay = replay
        self.memory = memory
        self.frames = []
        self.projected, self.moved, self.events = [], [], []
        self.snapshot = self.block(self.SAVE, 512)
        assert self.snapshot == context
        assert self.FIRST == 12 and self.LAST == 55
        self.steps = None
        self.pending = None

    def block(self, address, size):
        return bytes(self.memory.banks[2][address - 0x8000:address - 0x8000 + size])

    def projection(self, iy):
        # Проверка каждого верхнего слова до первого отказа и восстановление порядка чтений.
        raw = self.block(iy, 12)
        expected = []
        for axis, pc in enumerate(self.TEST):
            offset = 4 * axis
            expected.extend(((pc, offset + 3), (pc + 3, offset + 2)))
            if not -60 <= int.from_bytes(raw[offset + 2:offset + 4], 'little', signed=True) < 60:
                shift = 4
                expected.extend((start + 3 * i, 4 * a + 3 - i)
                                for a, start in enumerate(self.FAR) for i in range(4))
                break
        else:
            shift = 0
            expected.extend(zip(self.NEAR, (0, 1, 2, 4, 5, 6, 8, 9, 10)))
        # Расчёт трёх 24-битных входов преобразования до исполнения ветки проекции.
        self.work = b''.join((int.from_bytes(raw[i:i+4], 'little', signed=True) >> shift
                             & 0xFFFFFF).to_bytes(3, 'little') for i in (0, 4, 8))
        self.pending = [(pc, iy + offset, raw[offset]) for pc, offset in expected
                        if self.SAVE <= iy + offset < self.END]
        self.projected.append(((iy - self.BASE) // 12, shift))

    def before(self, pc, iy):
        if pc == 0x6C19 and self.pending is not None:
            assert self.block(0x9B1E, 9) == self.work
            assert self.events[-len(self.pending):] == self.pending
            self.pending = None
            return
        if not self.BASE + 12*self.FIRST <= iy <= self.BASE + 12*self.LAST:
            return
        assert (iy - self.BASE) % 12 == 0
        if pc == 0x6B3C:
            assert self.pending is None
            self.projection(iy)
        elif pc == 0x68CD:
            # Проверка знаковой четверти активного смещения и кода замены нулевого шага.
            word = lambda a: int.from_bytes(bytes(self.memory[a:a+2]), 'little', signed=True)
            steps = [word(a) >> 2 or 1 for a in (0xE5B3, 0xE5D2, 0xE5ED)]
            assert steps == [word(a) for a in (0x68D5, 0x68FD, 0x6925)]
            if self.steps is None:
                self.steps = steps
            assert steps == self.steps
            raw = self.block(iy, 12)
            self.expected = b''.join(((int.from_bytes(raw[i:i+4], 'little') - steps[i//4])
                                      & 0xFFFFFFFF).to_bytes(4, 'little') for i in (0, 4, 8))
            self.motion = []
            for i in range(0, 12, 2):
                for table, values in ((self.READ, raw), (self.WRITE, self.expected)):
                    self.motion.extend((table[j], iy + j, values[j]) for j in (i, i+1)
                                       if self.SAVE <= iy + j < self.END)
        elif pc == 0x6946:
            assert self.events[-len(self.motion):] == self.motion
            assert self.block(iy, 12) == self.expected
            self.moved.append((iy - self.BASE)//12)

    def finish_frame(self):
        indices = list(range(self.FIRST, self.LAST + 1))
        assert [i for i, shift in self.projected] == self.moved == indices
        assert self.pending is None
        writes = [(a, v) for p, a, v in self.events if p in self.WRITE]
        assert [a for a, v in writes] == list(range(self.SAVE, self.END))
        after = self.block(self.SAVE, 512)
        windows = {}
        for key, start, stop in self.WINDOWS:
            sl = slice(start - self.SAVE, stop - self.SAVE)
            before, end = self.snapshot[sl], after[sl]
            accesses = [(p,a,v) for p,a,v in self.events if start <= a < stop]
            assert bytes(v for p,a,v in accesses if p in self.READ) == before
            assert bytes(v for p,a,v in accesses if p in self.WRITE) == end
            assert all(p in self.READ + self.WRITE or 0x6A29 <= p < 0x6A6E or 0x6B6F <= p < 0x6C19
                       for p,a,v in accesses)
            windows[key] = dict(before=before.hex(), after=end.hex(),
                                changed=sum(a != b for a,b in zip(before,end)),
                                projection_reads=len(accesses)-2*len(end), motion_writes=len(end))
        if not self.frames:
            assert windows['orders']['changed'] == 46 and windows['orders']['projection_reads'] == 81
            assert windows['codes']['after'] == 'ffff0001010100010101ff'
        self.frames.append(dict(frame=len(self.frames)+1, steps=self.steps,
            far_vectors=[i for i,shift in self.projected if shift],
            save_motion_writes=len(writes), save_after_sha256=sha256(after).hexdigest(),
            bank2_accesses_sha256=sha256(json.dumps(self.events, separators=(',', ':')).encode()).hexdigest(),
            station_replay=self.replay(after), **windows))
        self.snapshot = after
        self.projected, self.moved, self.events = [], [], []
        self.steps = None


def inspect(*, extra_frames=0):
    assert type(extra_frames) is int and 0 <= extra_frames <= 6
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    slots = {row['slot']: row for row in manifest['entries']}
    station = slots[4]
    flow = {region['name']: {r['address']: r for r in region['instructions']}
            for region in json.loads((REPORTS / 'ControlFlow.json').read_bytes())
            if region['name'] in ('Station', 'StationExit', 'Controls', 'Map')}
    start = station['offset'] + 0x383B
    context = replay_context(disk, slots, flow, disk[start:start+512], returning=False)
    assert context[14:16] == bytes((6, 255))
    old_factory, old_check = gate.flat_action, continuation.check
    paths = [REPORTS / name for name in ('SpawnGateOpcodeVerification.json',
                                        'SpawnCounterEyeFrameContinuationVerification.json')]
    originals = {path: path.read_bytes() for path in paths}
    witness = {}

    def action_with_station_context():
        flat = old_factory()
        # Снимок от двух исходных LDIR подставляется до подготовки сцены, загрузка между ними не исполняется.
        flat[0x9BBD:0x9DBD] = context
        return flat

    def check_with_index_observer(*, counter_observer):
        def observe(cpu, memory, original_disk, entries, codes):
            running = False
            events = []
            old_class, old_run = type(memory), cpu.run

            def replay(snapshot):
                return replay_context(disk, slots, flow, snapshot, returning=True)

            vectors = TransferredVectors(memory, context, replay)

            class Watch(old_class):
                def __getitem__(self, address):
                    value = super().__getitem__(address)
                    if running and isinstance(address, int) and 0x9BBD <= address < 0x9DBD:
                        assert cpu.registers[PC] not in vectors.WRITE
                        vectors.events.append((cpu.registers[PC], address, value))
                    return value

                def __setitem__(self, address, value):
                    if running and isinstance(address, int):
                        bank = 5 if address < 0x8000 else 2 if address < 0xC000 else self.o7ffd & 7
                        offset = address & 0x3FFF
                        if bank == 2 and 0x1BBD <= offset < 0x1DBD:
                            vectors.events.append((cpu.registers[PC], offset + 0x8000, value))
                        if bank == 2 and offset in (0x1BCB, 0x1BCC):
                            events.append(dict(pc=cpu.registers[PC], bank=bank, address=address,
                                old_value=self.banks[2][offset], value=value))
                    return super().__setitem__(address, value)

            def run(*args, **kwargs):
                nonlocal running
                pc = cpu.registers[PC]
                if pc in (0x6B3C, 0x6C19, 0x68CD, 0x6946):
                    vectors.before(pc, 256*cpu.registers[IYh] + cpu.registers[IYl])
                running = True
                try:
                    result = old_run(*args, **kwargs)
                finally:
                    running = False
                if cpu.registers[PC] == 0xA85C:
                    vectors.finish_frame()
                return result

            witness['before'] = list(memory.banks[2][0x1BCB:0x1BCD])
            assert witness['before'] == [6, 255]
            memory.__class__, cpu.run = Watch, run
            try:
                counter_observer(cpu, memory, original_disk, entries, codes)
                witness.update(after=list(memory.banks[2][0x1BCB:0x1BCD]), CPU_writes=events.copy(),
                    final_PC=cpu.registers[PC], final_SP=cpu.registers[SP],
                    final_page=memory.o7ffd, counter=memory[0x688B])
                if extra_frames:
                    witness['following_frames'] = follow_frames(
                        cpu, memory, original_disk, entries, codes, extra_frames)
                    witness['following_frames']['index_CPU_writes'] = events[len(witness['CPU_writes']):]
                assert len(vectors.frames) == 1 + extra_frames
                witness['vector_frames'] = vectors.frames
            finally:
                memory.__class__, cpu.run = old_class, old_run

        return old_check(counter_observer=observe)

    try:
        gate.flat_action = action_with_station_context
        continuation.check = check_with_index_observer
        frame = continuation.inspect(until_frame_return=True)
        computed = {path.name: json.loads(path.read_bytes()) for path in paths}
    finally:
        gate.flat_action, continuation.check = old_factory, old_check
        for path, raw in originals.items():
            path.write_bytes(raw)
    assert all(path.read_bytes() == raw for path, raw in originals.items())
    assert witness['after'] == [5, 255] and witness['final_PC'] == 0xA85C and witness['final_SP'] == 0xC000
    assert witness['final_page'] == 0x10 and witness['counter'] == 128
    assert witness['CPU_writes'] == [dict(pc=0x6932, bank=2, address=0x9BCB, old_value=6, value=5),
                                    dict(pc=0x6935, bank=2, address=0x9BCC, old_value=255, value=255)]
    # Предыстория счётчика совпала по всем результатам, полная копия её большого отчёта не нужна.
    gate_name = 'SpawnGateOpcodeVerification.json'
    old_gate, new_gate = json.loads(originals[paths[0]]), computed[gate_name]
    publication = inspect_delta()
    # Обе проверки проведены по текущей карте. Предыдущий граф отдельно проверен в inspect_delta.
    assert old_gate['control_flow_sha256'] == publication['control_flow_sha256']
    assert old_gate == new_gate
    assert frame['continuation']['instruction_steps'] == 649934
    if extra_frames:
        validate_following_frames(witness['following_frames'], extra_frames)
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], context_station_address=0x983B,
        context_action_address=0x9BBD, context_bytes=512, context_sha256=sha256(context).hexdigest(),
        initial_indices_from_original_station=[6, 255], station_LDIR_checked_in_isolated_segments=True,
        requested_extra_frames=extra_frames, all_requested_frames_checked=True,
        explicit_input_RAM_preparation=True, context_not_reassigned_after_start=True,
        upstream_prepared_matrix_opcode_and_other_fixtures_remain_required=True,
        native_joint_reachability_proved=False, index_observation=witness,
        frame_continuation=frame['continuation'],
        frame_scope={key: value for key, value in frame.items()
                     if key not in ('continuation', 'parent_report', 'parent_report_sha256')},
        gate_recomputation=dict(all_nonprovenance_results_equal=True, legacy_return_publication=publication,
            recomputed_report_sha256=frame['parent_report_sha256']),
        preserved_reports_sha256={path.relative_to(ROOT).as_posix(): sha256(raw).hexdigest()
                                  for path, raw in originals.items()},
        CPU_execution=True, IRQ_executed=False, assembly_executed=False, native_execution=False)
    name = ('SpawnCounterTransferredIndexFramesVerification.json' if extra_frames else
            'SpawnCounterTransferredIndicesVerification.json')
    (REPORTS / name).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Станционный контекст, индексы:', witness['before'], '->', witness['after'])
    print(witness['CPU_writes'])
    return result


if __name__ == '__main__':
    inspect()
