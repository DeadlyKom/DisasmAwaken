"""Доступ к NEWS после исходной условной записи счётчика 128.

Документация: ../../../Docs/StationNewsTransfer.md#непрерывная-условная-цепочка-от-счётчика-128
"""
import contextlib
from hashlib import sha256
import io
import json
from pathlib import Path

from CheckSpawnGateOpcode import ROOT, check
from skoolkit.simutils import PC, SP, IYh, IYl


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    parent_path = reports / 'SpawnGateOpcodeVerification.json'
    parent_bytes = parent_path.read_bytes()
    previous_bytes = (reports / 'SpawnCounterWideIndexContinuationVerification.json').read_bytes()
    previous = json.loads(previous_bytes)
    assert previous['passed']
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = [row for row in json.loads(functions_bytes) if row['region'] == 'Action']
    assert previous['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/CheckSpawnCounterWideIndexContinuation.py').read_bytes()).hexdigest()
    assert previous['parent_report_sha256'] == sha256(parent_bytes).hexdigest()
    modified_bytes = (reports / 'ModifiedCode.json').read_bytes()
    allowed = {(row['target_slot'], row['target_offset'] + index)
               for row in json.loads(modified_bytes) for index in range(row['size'])}
    news = range(0x9C41, 0x9C48)
    header = {0x9B8D, 0x9B8E}
    expected_writers = dict(zip(news, (0x6918, 0x691B, 0x6932, 0x6935, 0x6940, 0x6943, 0x68E2)))
    witness = {}

    def observe(cpu, memory, disk, entries, codes):
        assert cpu.registers[PC] == 0x79A8 and cpu.registers[SP] == 0xBFFC
        assert memory.o7ffd == 0x10 and memory[0x688B] == 128
        before = list(memory[news.start:news.stop])
        events = []
        header_before = list(memory[0x9B8D:0x9B8F])
        header_events = []
        header_motion = {}
        active = False

        class NewsWatch(type(memory)):
            def __getitem__(self, address):
                value = super().__getitem__(address)
                if active and isinstance(address, int) and address in news:
                    events.append(dict(kind='read', PC=cpu.registers[PC], bank=2,
                                       address=address, value=value))
                if active and isinstance(address, int) and address in header:
                    header_events.append(dict(kind='read', PC=cpu.registers[PC], bank=2,
                                              address=address, value=value))
                return value

            def __setitem__(self, address, value):
                if active and isinstance(address, int) and address in news:
                    events.append(dict(kind='write', PC=cpu.registers[PC], bank=2,
                                       address=address, before=super().__getitem__(address), value=value,
                                       IY=cpu.registers[IYh] * 256 + cpu.registers[IYl]))
                if active and isinstance(address, int) and address in header:
                    header_events.append(dict(kind='write', PC=cpu.registers[PC], bank=2,
                                              address=address, before=super().__getitem__(address), value=value,
                                              IY=cpu.registers[IYh] * 256 + cpu.registers[IYl]))
                return super().__setitem__(address, value)

        # Подключение наблюдателя не присваивает регистры, RAM, страницы или стек.
        memory.__class__ = NewsWatch
        differences = set()
        for step in range(2000000):
            pc = cpu.registers[PC]
            region = 'Action' if pc < 0xC000 else {
                0: 'Action', 1: 'Controls', 3: 'Voxel', 4: 'ThreeD'}[memory.o7ffd & 7]
            row = codes[region][pc]
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            actual = bytes(memory[pc:pc + len(raw)])
            assert len(actual) == len(raw)
            for index, (original, value) in enumerate(zip(raw, actual)):
                if original != value:
                    assert (row['slot'], row['offset'] + index) in allowed, (region, pc, index)
                    differences.add((region, pc + index))
            if pc == 0x68CD and cpu.registers[IYh] * 256 + cpu.registers[IYl] == 0x9B87:
                # Расчёт независимого 32-битного результата Y до начала девятой итерации.
                original_y = int.from_bytes(bytes(memory[0x9B8B:0x9B8F]), 'little')
                step_y = int.from_bytes(bytes(memory[0x68FD:0x68FF]), 'little', signed=True)
                header_motion.update(before_Y=original_y, step_Y=step_y,
                                     expected_Y=(original_y-step_y)&0xFFFFFFFF)
            active = True
            cpu.run()
            active = False
            if pc == 0x691B and cpu.registers[IYh] * 256 + cpu.registers[IYl] == 0x9B87:
                header_motion['after_Y'] = int.from_bytes(bytes(memory[0x9B8B:0x9B8F]), 'little')
                assert header_motion['after_Y'] == header_motion['expected_Y']
            assert memory[0x688B] == 128
            if cpu.registers[PC] == 0x6946 and cpu.registers[IYh] * 256 + cpu.registers[IYl] == 0xA11B:
                break
            assert cpu.registers[PC] != 0xA85C, 'Кадр завершился до проверяемой границы'
        else:
            raise AssertionError('Не достигнута граница широкого обхода')
        writes = [row for row in events if row['kind'] == 'write']
        reads = [row for row in events if row['kind'] == 'read']
        assert len(writes) == 7
        assert {row['address']: row['PC'] for row in writes} == expected_writers
        assert {row['address'] for row in reads} == set(news)
        assert len(reads) == 14
        # Разделение чтений проекции и движения по настоящим владельцам исходных инструкций.
        for event in events + header_events:
            owners = [row['name'] for row in functions
                      if row['address'] <= event['PC'] < row['address'] + row['end_offset'] - row['offset']]
            assert len(owners) == 1, event
            event['procedure'] = owners[0]
        assert [(row['kind'],row['PC'],row['address'],row['value']) for row in header_events] == [
            ('read',0x6B9D,0x9B8E,0),('read',0x6BA0,0x9B8D,0),
            ('write',0xE12A,0x9B8E,0),('write',0xE142,0x9B8D,1),
            ('read',0xE1A7,0x9B8E,0),('write',0xE1AF,0x9B8E,2),
            ('read',0x6910,0x9B8D,1),('read',0x6913,0x9B8E,2),
            ('write',0x6918,0x9B8D,1),('write',0x691B,0x9B8E,2)]
        assert all(row['IY']==0x9B87 for row in header_events[-2:])
        assert [row['procedure'] for row in reads].count('ProjectWideVectors') == 6
        assert [row['procedure'] for row in reads].count('CopyAndTransformComponents') == 1
        assert [row['procedure'] for row in reads].count('UpdateBodyMotion') == 7
        assert {row['procedure'] for row in writes} == {'UpdateBodyMotion'}
        assert all(row['kind'] == 'read' and row['procedure'] in (
            'ProjectWideVectors', 'CopyAndTransformComponents') for row in events[:7])
        assert all(row['procedure'] == 'UpdateBodyMotion' for row in events[7:])
        for row in writes:
            index, displacement = divmod(row['address'] - 0x9B27, 12)
            assert index in (23, 24) and row['IY'] == 0x9B27 + 12 * index
            assert row['address'] == row['IY'] + displacement
        assert step + 1 == previous['continuation']['instruction_steps']
        assert cpu.registers[SP] == previous['continuation']['final_SP']
        assert memory.o7ffd == previous['continuation']['final_page']
        assert memory[0xA126] == previous['continuation']['after'] == 255
        witness.update(instruction_steps=step + 1, before=before,
                       render_header_before=header_before,
                       render_header_after=list(memory[0x9B8D:0x9B8F]),
                       render_header_events=header_events,
                       render_header_motion=header_motion,
                       after=list(memory[news.start:news.stop]), events=events,
                       reads=len(reads), writes=len(writes), final_PC=cpu.registers[PC],
                       final_SP=cpu.registers[SP], final_page=memory.o7ffd,
                       executed_modified_byte_positions=[dict(region=region, address=address)
                                                         for region, address in sorted(differences)])

    with contextlib.redirect_stdout(io.StringIO()):
        parent = check(counter_observer=observe)
    assert witness and parent['passed']
    assert parent_path.read_bytes() == parent_bytes, 'Повторная проверка изменила родительский отчёт'
    assert parent['original_disk_sha256'] == previous['original_disk_sha256']
    assert parent['control_flow_sha256'] == previous['control_flow_sha256']
    result = dict(
        passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=parent['original_disk_sha256'], control_flow_sha256=parent['control_flow_sha256'],
        functions_sha256=sha256(functions_bytes).hexdigest(),
        parent_script_sha256=parent['source_script_sha256'],
        parent_report_sha256=sha256(parent_bytes).hexdigest(),
        wide_index_continuation_report_sha256=sha256(previous_bytes).hexdigest(),
        modified_code_sha256=sha256(modified_bytes).hexdigest(), continuation=witness,
        upstream_count_writer=dict(PC=0x7B60, bank=5, address=0x688B, value=128),
        news_accesses_are_wide_vector_components=True,
        projection_reads_precede_motion_reads_and_writes=True,
        counter_preserved_at_128_at_every_step=True,
        no_register_memory_page_or_stack_reassignment_after_counter_write=True,
        original_instructions_checked_before_each_step=True,
        all_instruction_byte_changes_require_registered_modified_code=True,
        original_prepared_matrix_header_marker_opcode_and_upstream_frames_required=True,
        normal_game_reachability_proved=False, independent_NEWS_algorithm_found=False,
        complete_frame_return_checked=False, all_counters_or_initial_news_values_exhausted=False,
        access_events_are_simulator_memory_API_not_hardware_bus_cycles=True,
        CPU_execution=True, IRQ_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'SpawnCounterNewsContinuationVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Conditional counter-to-NEWS continuation:', witness['instruction_steps'],
          'instructions,', witness['reads'], 'reads,', witness['writes'], 'writes.')
    return result


if __name__ == '__main__':
    inspect()
