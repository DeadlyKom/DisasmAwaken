"""StateCode после непрерывного кадра с исходным писателем широкого счётчика.

Документация: ../../../Docs/ActionObjectStateDispatch.md#состояния-после-непрерывного-кадра-со-счётчиком-128
"""
from hashlib import sha256
import json
from pathlib import Path
import re

import CheckSpawnCounterEyeContinuation as continuation
from CheckMusic import PC, SP
from CheckScreenUpdate import PortTrace
from StationLegacyReturnPublication import inspect_delta

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'


def inspect(*, next_frame=False, after_dispatch=False):
    assert not after_dispatch or next_frame
    constants = ROOT / 'Includes/Const/Include.inc'
    section = constants.read_text('utf-8').split('module ActionRecordUpdateConst', 1)[1].split('endmodule', 1)[0]
    binding = re.search(r'^LowByteEntry\s+equ\s+#([0-9A-F]+)\s*;', section, re.M)
    assert binding and int(binding[1], 16) == 0xE5A5
    saved_check = continuation.check
    tracked = {}
    paths = [REPORTS / name for name in (
        'SpawnGateOpcodeVerification.json', 'SpawnCounterEyeFrameContinuationVerification.json')]
    originals = {path: path.read_bytes() for path in paths}

    def parent_with_state_observation(*, counter_observer):
        def observe(cpu, memory, disk, entries, codes):
            running = False
            events = []
            tail_writes = []
            pointer_writes = []
            old_run = cpu.run
            old_class = type(memory)

            def snapshot():
                bank = memory.banks[2]
                return [dict(index=index, physical_label=f'Record{index:02X}' if index < 25 else 'EndMarker',
                    component0_high=bank[0x2101 + 64 * index], state=bank[0x210A + 64 * index],
                    model_offset=bank[0x2106 + 64 * index],
                    saved_state=bank[0x2116 + 64 * index], class_code=bank[0x2112 + 64 * index])
                    for index in range(26)]

            class StateWatch(old_class):
                def __setitem__(self, address, value):
                    if running and isinstance(address, int):
                        bank = 5 if address < 0x8000 else 2 if address < 0xC000 else self.o7ffd & 7
                        offset = address & 0x3FFF
                        if bank == 4 and offset in (0x3FE2, 0x3FE3):
                            tail_writes.append(dict(pc=cpu.registers[PC], address=address, value=value))
                        if bank == 2 and offset in (0x1EFF, 0x1E00):
                            pointer_writes.append(dict(pc=cpu.registers[PC], address=address,
                                old_value=self.banks[2][offset], value=value))
                        if bank == 2 and 0x210A <= offset <= 0x274A and (offset - 0x210A) % 64 == 0:
                            index = (offset - 0x210A) // 64
                            events.append(dict(pc=cpu.registers[PC], address=address, bank=bank,
                                index=index, old_value=self.banks[2][offset], value=value,
                                class_before=self.banks[2][0x2112 + 64 * index]))
                    return super().__setitem__(address, value)

            def run(*args, **kwargs):
                nonlocal running
                running = True
                try:
                    return old_run(*args, **kwargs)
                finally:
                    running = False

            # Дополнение наблюдения Python, байты, регистры и банковый порт не меняются.
            before = snapshot()
            tail_before = bytes(memory.banks[4][0x3FE2:0x3FE4])
            pointer_before = [memory.banks[2][offset] for offset in (0x1EFF, 0x1E00)]
            memory.__class__ = StateWatch
            cpu.run = run
            try:
                counter_observer(cpu, memory, disk, entries, codes)
                tracked.update(before=before, after=snapshot(), StateCode_CPU_writes=events.copy(),
                    pointer_bytes_before=pointer_before,
                    pointer_bytes_after=[memory.banks[2][offset] for offset in (0x1EFF, 0x1E00)],
                    pointer_CPU_writes=pointer_writes.copy(),
                    final_PC=cpu.registers[PC], counter=memory[0x688B])
                # Расчёт только предполагаемой выборки следующего диспетчера, его инструкции не исполняются.
                state = tracked['after'][0]['state']
                word_address = 0xEF50 + ((2 * state) & 255)
                raw_offset = entries[17]['offset'] + word_address - 0x6000
                word = disk[raw_offset:raw_offset + 2]
                assert word_address == 0xF04E and word == bytes.fromhex('9ee6')
                assert bytes(memory[word_address:word_address + 2]) == word
                tracked['hypothetical_next_dispatch'] = dict(state=state, word_address=word_address,
                    original_word_hex=word.hex(), target=int.from_bytes(word, 'little'),
                    dispatcher_and_target_not_executed=True, target_is_not_zero_tail=True)
                if next_frame:
                    next_inputs = []

                    class NextFramePorts(PortTrace):
                        def read_port(self, registers, port):
                            if port & 0xC002 == 0xC000:
                                assert 0 <= self.outfffd < 16
                                value = self.ay[self.outfffd]
                            else:
                                assert port & 255 in (0xFE, 0x1F, 0xDF), (registers[PC], port)
                                value = 0 if port & 255 in (0x1F, 0xDF) else 255
                            next_inputs.append(dict(pc=registers[PC], port=port, value=value))
                            return value

                    # Продолжение того же состояния устройств с отдельными списками наблюдений.
                    # Списки предыдущего кадра не дополняются событиями следующего.
                    ports = NextFramePorts(cpu)
                    for name in ('out7ffd', 'border', 'outfe', 'outfffd'):
                        setattr(ports, name, getattr(cpu.tracer, name))
                    ports.ay = cpu.tracer.ay.copy()
                    cpu.set_tracer(ports)
                    allowed = {(row['target_slot'], row['target_offset'] + index)
                               for row in json.loads((REPORTS / 'ModifiedCode.json').read_bytes())
                               for index in range(row['size'])}
                    milestones, recent, differences, overlaps, header_reads, table_reads = [], [], set(), [], [], []
                    reason = None
                    first_dispatch = None
                    for step in range(2000000):
                        pc = cpu.registers[PC]
                        bank = memory.o7ffd & 7
                        region = 'Action' if pc < 0xC000 else {
                            0: 'Action', 1: 'Controls', 3: 'Voxel', 4: 'ThreeD'}.get(bank)
                        if after_dispatch and region == 'Action' and pc == 0xE5A5:
                            from InspectZ80 import decoder
                            entry = entries[17]
                            original = bytes(0x6000) + disk[entry['offset']:entry['offset'] + entry['length']]
                            instruction = decoder(original).disassemble(pc, pc + 1, 'h')[0]
                            assert instruction.operation == 'LD A,L' and bytes(instruction.bytes) == b'\x7D'
                            row = dict(address=pc, operation='LD A,L', hex='7d', slot=17, offset=0x85A5)
                            overlaps.append(dict(pc=pc, operation=row['operation'], original_hex=row['hex'],
                                containing_instruction=0xE5A4, containing_operation='LD A,#7D',
                                before_A=cpu.registers[0], before_F=cpu.registers[1],
                                before_HL=cpu.registers[6] * 256 + cpu.registers[7],
                                not_a_new_physical_byte=True))
                        elif region not in codes or pc not in codes[region]:
                            reason = 'before_unregistered_instruction'
                            break
                        else:
                            row = codes[region][pc]
                        raw = bytes.fromhex(row['hex'])
                        start = entries[row['slot']]['offset'] + row['offset']
                        assert disk[start:start + len(raw)] == raw
                        actual = bytes(memory[pc:pc + len(raw)])
                        assert all(a == b or (row['slot'], row['offset'] + index) in allowed
                                   for index, (a, b) in enumerate(zip(raw, actual)))
                        differences.update((region, pc + index) for index, (a, b) in enumerate(zip(raw, actual)) if a != b)
                        ix = cpu.registers[8] * 256 + cpu.registers[9]
                        position = dict(region=region, pc=pc, page=memory.o7ffd, IX=ix,
                            IY=cpu.registers[10] * 256 + cpu.registers[11])
                        if region == 'Action' and pc in (0xAAD8, 0xAADA):
                            address = cpu.registers[6] * 256 + cpu.registers[7]
                            loaded_end = 0xC000 + entries[24]['allocated_length']
                            header_reads.append(dict(pc=pc, address=address, page=memory.o7ffd,
                                value_before_instruction=memory[address],
                                within_loaded_OBJECT3D=(memory.o7ffd & 7) == 4 and 0xC000 <= address < loaded_end,
                                zero_initialized_bank4_tail=(memory.o7ffd & 7) == 4 and address >= loaded_end))
                        if region == 'Action' and pc in (0xAACF, 0xAAD1):
                            address = cpu.registers[6] * 256 + cpu.registers[7]
                            table_reads.append(dict(pc=pc, address=address, value_before_instruction=memory[address]))
                        recent = (recent + [position])[-16:]
                        if pc in (0xA85C, 0xA859, 0xE020, 0xF729, 0xF7C6, 0xF843, 0xF85D,
                                  0xE69E, 0xF85E, 0xE55C, 0xE59D, 0xE5A5):
                            milestones.append(position)
                        cpu.run()
                        if region == 'Action' and pc in (0xAAD8, 0xAADA):
                            actual_value = cpu.registers[0 if pc == 0xAAD8 else 6]
                            assert actual_value == header_reads[-1]['value_before_instruction']
                            header_reads[-1]['actual_CPU_loaded_value'] = actual_value
                        if region == 'Action' and pc in (0xAACF, 0xAAD1):
                            actual_value = cpu.registers[0 if pc == 0xAACF else 6]
                            assert actual_value == table_reads[-1]['value_before_instruction']
                            table_reads[-1]['actual_CPU_loaded_value'] = actual_value
                        if region == 'Action' and pc == 0xE5A5:
                            overlaps[-1].update(after_A=cpu.registers[0], after_F=cpu.registers[1],
                                after_PC=cpu.registers[PC])
                        if region == 'Action' and pc == 0xE5A7 and overlaps and 'boundary_B' not in overlaps[-1]:
                            overlaps[-1]['boundary_B'] = cpu.registers[2]
                        if region == 'Action' and pc == 0xF85D and ix == 0xA100:
                            if first_dispatch is None:
                                first_dispatch = dict(steps=step + 1, target=cpu.registers[PC],
                                    SP=cpu.registers[SP], A=cpu.registers[0])
                            if not after_dispatch:
                                reason = 'after_first_Record00_state_dispatch'
                                break
                        if after_dispatch and first_dispatch and cpu.registers[PC] == 0xA85C:
                            reason = 'second_frame_returned'
                            break
                    else:
                        reason = 'bounded_instruction_limit'
                    tracked['next_frame'] = dict(reason=reason, CPU_steps=step + (reason in (
                            'after_first_Record00_state_dispatch', 'second_frame_returned')),
                        first_dispatch=first_dispatch,
                        header_word_reads=header_reads,
                        pointer_table_reads=table_reads,
                        bank4_tail_fixture=dict(addresses=[0xFFE2, 0xFFE3], before=tail_before.hex(),
                            after=bytes(memory.banks[4][0x3FE2:0x3FE4]).hex(), actual_CPU_writes=tail_writes,
                            OBJECT3D_loaded_end_exclusive=0xC000 + entries[24]['allocated_length'],
                            original_file_does_not_supply_these_bytes=True,
                            original_game_initialization_of_these_bytes_not_proved=True),
                        original_overlapping_entries_executed=overlaps,
                        final_PC=cpu.registers[PC], final_SP=cpu.registers[SP], final_page=memory.o7ffd,
                        final_A=cpu.registers[0], final_HL=cpu.registers[6] * 256 + cpu.registers[7],
                        milestones=milestones, recent_positions=recent,
                        object_snapshot=snapshot(), StateCode_CPU_writes=events[len(tracked['StateCode_CPU_writes']):],
                        port_reads=next_inputs, port_writes=ports.writes, final_AY=ports.ay,
                        original_instructions_checked_before_execution=True,
                        executed_modified_byte_positions=[dict(region=region, address=address)
                                                          for region, address in sorted(differences)],
                        final_bytes=bytes(memory[cpu.registers[PC]:cpu.registers[PC] + 16]).hex(),
                        no_PC_register_RAM_or_page_assignments=True)
            finally:
                cpu.run = old_run
                memory.__class__ = old_class

        return saved_check(counter_observer=observe)

    # Сохранение исторических отчётов, пересчитанные снимки помещаются внутрь нового результата.
    try:
        continuation.check = parent_with_state_observation
        frame = continuation.inspect(until_frame_return=True)
        computed = {path.name: path.read_bytes() for path in paths}
    finally:
        continuation.check = saved_check
        for path, raw in originals.items():
            path.write_bytes(raw)
    assert all(path.read_bytes() == raw for path, raw in originals.items())
    assert tracked and tracked['final_PC'] == 0xA85C and tracked['counter'] == 128
    assert tracked['StateCode_CPU_writes'] == [dict(pc=0x691B, address=0xA10A, bank=2,
        index=0, old_value=0, value=255, class_before=0)]
    assert tracked['before'][0]['state'] == tracked['before'][0]['class_code'] == 0
    assert tracked['after'][0]['state'] == tracked['after'][0]['class_code'] == 255
    assert tracked['before'][1:] == tracked['after'][1:]
    assert tracked['pointer_bytes_before'] == [0xE3, 0]
    assert tracked['pointer_bytes_after'] == [0xE2, 0xFF]
    assert [(row['address'], row['old_value'], row['value']) for row in tracked['pointer_CPU_writes']] == [
        (0x9E00, 0, 0xFF), (0x9EFF, 0xE3, 0xE2)]
    if next_frame:
        following = tracked['next_frame']
        assert following['first_dispatch'] == dict(steps=599137, target=0xE69E, SP=0xBFF8, A=0x9E)
        if not after_dispatch:
            assert following['reason'] == 'after_first_Record00_state_dispatch'
            assert following['final_PC'] == 0xE69E and following['final_page'] == 0x10
            assert following['final_A'] == 0x9E and following['final_HL'] == 0xE69E
            assert following['CPU_steps'] == 599137 and following['StateCode_CPU_writes'] == []
            assert following['object_snapshot'][0]['state'] == following['object_snapshot'][0]['class_code'] == 255
        else:
            assert following['reason'] == 'second_frame_returned' and following['CPU_steps'] == 622002
            assert following['final_PC'] == 0xA85C and following['final_SP'] == 0xC000
            assert len(following['original_overlapping_entries_executed']) == 1
            overlap = following['original_overlapping_entries_executed'][0]
            assert (overlap['before_A'], overlap['before_HL'], overlap['after_A'], overlap['after_PC'],
                    overlap['boundary_B']) == (6, 200, 200, 0xE5A6, 200)
            assert overlap['before_F'] == overlap['after_F']
            assert [(row['address'], row['actual_CPU_loaded_value']) for row in following['pointer_table_reads']] == [
                (0x9EFF, 0xE2), (0x9E00, 0xFF)]
            assert [(row['address'], row['actual_CPU_loaded_value']) for row in following['header_word_reads']] == [
                (0xFFE2, 0), (0xFFE3, 0)]
            assert following['bank4_tail_fixture']['before'] == following['bank4_tail_fixture']['after'] == '0000'
            assert following['bank4_tail_fixture']['actual_CPU_writes'] == []
            returns = [row for row in following['milestones'] if row['region'] == 'Action' and row['pc'] == 0xF85E]
            assert len(returns) == 1 and returns[0]['IY'] == 0xC880
    # Сопоставление прежних и пересчитанных результатов без раздувания отчёта полными копиями.
    compared = {}
    for path in paths:
        old, new = json.loads(originals[path]), json.loads(computed[path.name])
        permitted = {'control_flow_sha256'}
        if path.name == 'SpawnCounterEyeFrameContinuationVerification.json':
            permitted |= {'modified_code_sha256', 'parent_report_sha256'}
        changed = {key for key in old.keys() | new.keys() if old.get(key) != new.get(key)}
        assert changed <= permitted, (path.name, changed)
        assert {key: value for key, value in old.items() if key not in permitted} == {
            key: value for key, value in new.items() if key not in permitted}
        compared[path.name] = dict(all_nonprovenance_results_equal=True,
            provenance_changes={key: dict(previous=old[key], current=new[key]) for key in sorted(changed)})
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        overlapping_entry_alias=dict(name='ActionRecordUpdateConst.LowByteEntry', address=0xE5A5, bank=0,
            path=constants.relative_to(ROOT).as_posix(), source_sha256=sha256(constants.read_bytes()).hexdigest()),
        legacy_return_publication=inspect_delta(),
        original_disk_sha256=frame['original_disk_sha256'],
        preserved_report_sha256={path.relative_to(ROOT).as_posix(): sha256(raw).hexdigest()
                                 for path, raw in originals.items()},
        recomputation_comparison=compared,
        recomputed_report_sha256={name: sha256(raw).hexdigest() for name, raw in computed.items()},
        object_state_observation=tracked,
        running_observation_only=True, upstream_prepared_matrix_and_opcode_required=True,
        next_frame_executed=next_frame, natural_game_input_origin_proved=False,
        CPU_execution=True, IRQ_executed=False, assembly_executed=False, native_execution=False)
    name = ('SpawnCounterObjectAfterDispatchVerification.json' if after_dispatch else
            'SpawnCounterObjectNextDispatchVerification.json' if next_frame else 'SpawnCounterObjectStatesVerification.json')
    (REPORTS / name).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Record00.StateCode: 00 -> FF по #691B, ClassCode на выходе FF, остальные слоты сохранены.')
    if next_frame:
        print('Следующий кадр:', tracked['next_frame']['reason'], hex(tracked['next_frame']['final_PC']))
    return result


if __name__ == '__main__':
    inspect()
