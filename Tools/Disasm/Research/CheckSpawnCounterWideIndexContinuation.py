"""Непрерывная условная цепочка от записи счётчика 128 до WideTargetIndex.

Документация: ../../../Docs/ActionWideVectorState.md#непрерывная-условная-запись-в-widetargetindex
"""
from hashlib import sha256
import contextlib
import io
import json
from pathlib import Path

from CheckSpawnGateOpcode import check, ROOT
from skoolkit.simutils import PC, SP, IYh, IYl


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    modified_bytes = (reports / 'ModifiedCode.json').read_bytes()
    allowed = {(row['target_slot'], row['target_offset'] + index)
               for row in json.loads(modified_bytes) for index in range(row['size'])}
    witness = {}

    def observe(cpu, memory, disk, entries, codes):
        assert cpu.registers[PC] == 0x79A8 and cpu.registers[SP] == 0xBFFC
        assert memory.o7ffd == 0x10 and memory[0x688B] == 128
        before = memory[0xA126]
        writes = []
        active = False

        class IndexWatch(type(memory)):
            def __setitem__(self, address, value):
                if active and address == 0xA126:
                    writes.append(dict(PC=cpu.registers[PC], bank=2, address=address, value=value))
                return super().__setitem__(address, value)

        # Установка наблюдателя не изменяет RAM, регистры, страницу или рамку вызовов.
        memory.__class__ = IndexWatch
        visited = set()
        differences = set()
        milestones = []
        for steps in range(2000000):
            pc = cpu.registers[PC]
            region = 'Action' if pc < 0xC000 else {
                0: 'Action', 1: 'Controls', 3: 'Voxel', 4: 'ThreeD'}[memory.o7ffd & 7]
            row = codes[region][pc]
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            actual = bytes(memory[pc:pc + len(raw)])
            for index, (original, value) in enumerate(zip(raw, actual)):
                if original != value:
                    assert (row['slot'], row['offset'] + index) in allowed, (region, pc, index)
                    differences.add((region, pc + index))
            visited.add((region, pc))
            if pc in (0x79A8, 0xA86A, 0x67C8, 0x688A):
                milestones.append(dict(region=region, PC=pc, SP=cpu.registers[SP]))
            active = True
            cpu.run()
            active = False
            assert memory[0x688B] == 128
            if writes and writes[-1]['PC'] == 0x6943:
                break
            assert cpu.registers[PC] != 0xA85C, 'Кадр вернулся без проверяемой записи'
        else:
            raise AssertionError('Запись WideTargetIndex не достигнута за установленный предел шагов')
        assert writes == [dict(PC=0x6943, bank=2, address=0xA126, value=memory[0xA126])]
        assert cpu.registers[PC] == 0x6946 and memory.o7ffd == 0x10
        assert cpu.registers[IYh] * 256 + cpu.registers[IYl] == 0xA11B
        assert before == 0 and memory[0xA126] == 255
        assert all(any(item['PC'] == pc for item in milestones)
                   for pc in (0x79A8, 0xA86A, 0x688A)), milestones
        witness.update(instruction_steps=steps + 1, unique_instruction_positions=len(visited),
            milestones=milestones, target='ActionObjectRecords.Record00.WideTargetIndex',
            target_address=0xA126, physical_bank=2, before=before, after=memory[0xA126], writes=writes,
            writer_PC=0x6943, writer_operation='LD (IY+#0B),H',
            wide_vector_row_index=127, row_IY=0xA11B,
            final_PC=cpu.registers[PC], final_SP=cpu.registers[SP], final_page=memory.o7ffd,
            counter_preserved_at_128_at_every_step=True,
            original_instructions_checked_before_execution=True,
            modified_byte_differences_require_existing_registration=True,
            executed_modified_byte_positions=[dict(region=region, address=address)
                                              for region, address in sorted(differences)],
            registers_memory_and_page_not_reassigned_after_counter_write=True)

    with contextlib.redirect_stdout(io.StringIO()):
        parent = check(counter_observer=observe)
    assert witness and parent['passed']
    assert parent['source_script_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/CheckSpawnGateOpcode.py').read_bytes()).hexdigest()
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=parent['original_disk_sha256'], control_flow_sha256=parent['control_flow_sha256'],
        modified_code_sha256=sha256(modified_bytes).hexdigest(),
        parent_script_sha256=parent['source_script_sha256'],
        parent_report_sha256=sha256((reports / 'SpawnGateOpcodeVerification.json').read_bytes()).hexdigest(),
        continuation=witness, radar_phase=0, upstream_conditional_count_write=dict(
            PC=0x7B60, physical_bank=5, address=0x688B, value=128),
        prepared_matrix_object_header_marker_opcode_and_upstream_call_frames_required=True,
        upstream_joint_normal_game_reachability_proved=False,
        complete_frame_return_checked_here=False, all_indices_or_counter_values_exhausted=False,
        CPU_execution=True, IRQ_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'SpawnCounterWideIndexContinuationVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Conditional count-to-WideTargetIndex continuation:', witness['instruction_steps'],
          'instructions, A126 written by 6943, value', witness['after'])
    return result


if __name__ == '__main__':
    inspect()
