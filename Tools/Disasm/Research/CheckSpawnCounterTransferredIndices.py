"""Широкий счётчик с исходным станционным блоком состояния вместо сырых полей ACTION.

Документация: ../../../Docs/ActionTransferredPlayerFields.md#счётчик-128-с-подготовленным-станционным-контекстом
"""
from hashlib import sha256
import json
from pathlib import Path

import CheckSpawnGateOpcode as gate
import CheckSpawnCounterEyeContinuation as continuation
from CheckMusic import PC, SP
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


def inspect(*, extra_frames=0):
    assert type(extra_frames) is int and 0 <= extra_frames <= 6
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    station = next(row for row in manifest['entries'] if row['slot'] == 4)
    start = station['offset'] + 0x383B
    context = bytearray(disk[start:start + 512])
    # Та же перестановка младших BCD-пар перед вылетом, остальные байты берутся из оригинального STATIONF.
    context[2], context[3] = context[3], context[2]
    assert context[14:16] == bytes((6, 255))
    old_factory, old_check = gate.flat_action, continuation.check
    paths = [REPORTS / name for name in ('SpawnGateOpcodeVerification.json',
                                        'SpawnCounterEyeFrameContinuationVerification.json')]
    originals = {path: path.read_bytes() for path in paths}
    witness = {}

    def action_with_station_context():
        flat = old_factory()
        # Это подготовка входной RAM модели, исполнение самого станционного LDIR здесь не подменяется доказанным.
        flat[0x9BBD:0x9DBD] = context
        return flat

    def check_with_index_observer(*, counter_observer):
        def observe(cpu, memory, original_disk, entries, codes):
            running = False
            events = []
            old_class, old_run = type(memory), cpu.run

            class Watch(old_class):
                def __setitem__(self, address, value):
                    if running and isinstance(address, int):
                        bank = 5 if address < 0x8000 else 2 if address < 0xC000 else self.o7ffd & 7
                        offset = address & 0x3FFF
                        if bank == 2 and offset in (0x1BCB, 0x1BCC):
                            events.append(dict(pc=cpu.registers[PC], bank=bank, address=address,
                                old_value=self.banks[2][offset], value=value))
                    return super().__setitem__(address, value)

            def run(*args, **kwargs):
                nonlocal running
                running = True
                try:
                    return old_run(*args, **kwargs)
                finally:
                    running = False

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
    assert old_gate['control_flow_sha256'] == publication['previous_control_flow_sha256']
    assert new_gate['control_flow_sha256'] == publication['control_flow_sha256']
    assert {key: value for key, value in old_gate.items() if key != 'control_flow_sha256'} == {
        key: value for key, value in new_gate.items() if key != 'control_flow_sha256'}
    assert frame['continuation']['instruction_steps'] == 649934
    if extra_frames:
        validate_following_frames(witness['following_frames'], extra_frames)
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], context_station_address=0x983B,
        context_action_address=0x9BBD, context_bytes=512, context_sha256=sha256(context).hexdigest(),
        initial_indices_from_original_station=[6, 255], station_LDIR_not_executed=True,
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
