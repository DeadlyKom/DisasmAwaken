"""От косвенной записи счётчика до чтения, записи EYE или полного возврата кадра.

Документация: ../../../Docs/ActionInputContextData.md#непрерывное-продолжение-от-записи-счётчика-до-eye
Документация: ../../../Docs/ActionInputContextData.md#продолжение-до-первой-записи-eye
Документация: ../../../Docs/ActionInputContextData.md#полный-возврат-кадра-после-записи-счётчика
Документация: ../../../Docs/ActionInputContextData.md#полный-кадр-с-базисом-после-37-поворотов
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckIntro import ROOT
from CheckSpawnGateOpcode import check
from CheckScreenUpdate import PortTrace
from skoolkit.simutils import PC, SP


def inspect(*, until_eye_write=False, until_frame_return=False, rotated_basis=False):
    assert not (until_eye_write and until_frame_return)
    assert not rotated_basis or until_frame_return
    reports = ROOT / 'Tools/Disasm/Reports'
    modified_bytes = (reports / 'ModifiedCode.json').read_bytes()
    modified = json.loads(modified_bytes)
    allowed = {(row['target_slot'], row['target_offset'] + i)
               for row in modified for i in range(row['size'])}
    witness = {}

    def observe(cpu, memory, disk, entries, codes):
        assert cpu.registers[PC] == 0x79A8 and cpu.registers[SP] == 0xBFFC
        assert memory.o7ffd == 0x10 and memory[0x688B] == 128
        original_fields = bytes(memory[0x9B98:0x9BA1])
        hits = []
        eye_writes = []
        write_events = []
        active = False
        inputs = []
        ports = None
        if until_frame_return:
            class FramePorts(PortTrace):
                def read_port(self, registers, port):
                    if port & 0xC002 == 0xC000:
                        assert 0 <= self.outfffd < 16
                        value = self.ay[self.outfffd]
                    else:
                        assert port & 255 in (0xFE, 0x1F, 0xDF), (registers[PC], port)
                        value = 0 if port & 255 in (0x1F, 0xDF) else 255
                    inputs.append(dict(pc=registers[PC], port=port, value=value))
                    return value

            # Устройства модели, клавиши отпущены, джойстик нейтрален, начальные регистры AY нулевые.
            ports = FramePorts(cpu)
            cpu.set_tracer(ports)

        class EyeWatch(type(memory)):
            def __getitem__(self, address):
                value = super().__getitem__(address)
                if active and isinstance(address, int) and 0x9B98 <= address < 0x9BA1:
                    hits.append(dict(pc=cpu.registers[PC], address=address, value=value, bank=2))
                return value

            def __setitem__(self, address, value):
                if active:
                    assert isinstance(address, int) and address >= 0x4000
                    bank = 5 if address < 0x8000 else 2 if address < 0xC000 else self.o7ffd & 7
                    write_events.append((cpu.registers[PC], bank, address, value))
                    if 0x9B98 <= address < 0x9BA1:
                        eye_writes.append(dict(pc=cpu.registers[PC], address=address, value=value, bank=2))
                return super().__setitem__(address, value)

        # Меняется только наблюдение объекта памяти Python, регистры и байты игры не подставляются.
        memory.__class__ = EyeWatch
        visited = set()
        differences = set()
        milestones = []
        for steps in range(2000000 if until_eye_write or until_frame_return else 100000):
            pc = cpu.registers[PC]
            region = 'Action' if pc < 0xC000 else {
                0: 'Action', 1: 'Controls', 3: 'Voxel', 4: 'ThreeD'}[memory.o7ffd & 7]
            row = codes[region][pc]
            raw = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            actual = bytes(memory[pc:pc + len(raw)])
            for i, (original, value) in enumerate(zip(raw, actual)):
                if original != value:
                    assert (row['slot'], row['offset'] + i) in allowed, (region, pc, i)
                    differences.add((region, pc + i))
            visited.add((region, pc))
            if pc in (0x79A8, 0x79CF, 0xA86A, 0xE020, 0x6B16, 0x6A40, 0x67C8, 0x688A, 0x690D):
                milestones.append(dict(region=region, pc=pc))
            active = True
            cpu.run()
            active = False
            assert memory[0x688B] == 128
            if until_frame_return:
                if cpu.registers[PC] == 0xA85C:
                    break
            elif (until_eye_write and eye_writes) or (not until_eye_write and hits):
                break
        else:
            raise AssertionError('Заданное обращение EYE не достигнуто в пределах проверяемой цепочки')
        assert hits[0] == dict(pc=0x6A40, address=0x9B9A, value=0, bank=2)
        assert memory.o7ffd == 0x10
        if until_frame_return:
            assert cpu.registers[PC] == 0xA85C and cpu.registers[SP] == 0xC000
            assert len(eye_writes) == 9 and {row['address'] for row in eye_writes} == set(range(0x9B98, 0x9BA1))
            assert all(row['value'] == 255 and row['bank'] == 2 for row in eye_writes)
            assert bytes(memory[0x9B98:0x9BA1]) == bytes([255] * 9)
        elif until_eye_write:
            assert eye_writes == [dict(pc=0x690D, address=0x9B98, value=255, bank=2)]
            assert cpu.registers[PC] == 0x6910 and cpu.registers[SP] == 0xBFFC
            assert {row['address'] for row in hits} == set(range(0x9B98, 0x9BA1))
            assert bytes(memory[0x9B98:0x9BA1]) == b'\xFF' + original_fields[1:]
        else:
            assert len(hits) == 1 and not eye_writes
            assert cpu.registers[PC] == 0x6A43
            assert bytes(memory[0x9B98:0x9BA1]) == original_fields
            assert not any(0x9B98 <= address < 0x9BA1 for _, _, address, _ in write_events)
        assert len(write_events) >= 6000
        assert [(pc, bank, address, value) for pc, bank, address, value in write_events
                if 0x9B98 <= address < 0x9BA1] == [
                    (row['pc'], row['bank'], row['address'], row['value']) for row in eye_writes]
        assert all(any(item['pc'] == pc for item in milestones)
                   for pc in (0x79A8, 0x79CF, 0xA86A, 0xE020, 0x6B16, 0x6A40))
        witness.update(instruction_steps=steps + 1, unique_instruction_positions=len(visited),
            milestones=milestones, first_EYE_reads=hits[:1], EYE_reads=hits, EYE_writes=eye_writes,
            final_PC=cpu.registers[PC], final_SP=cpu.registers[SP], final_page=memory.o7ffd,
            counter_preserved_at_128_at_every_step=True,
            EYE_STP_bytes_before=original_fields.hex(),
            EYE_STP_bytes_after=bytes(memory[0x9B98:0x9BA1]).hex(),
            EYE_STP_bytes_unchanged=not (until_eye_write or until_frame_return),
            frame_device_model_enabled=until_frame_return,
            port_reads_recorded_by_frame_model=inputs if ports else None,
            port_writes_recorded_by_frame_model=ports.writes if ports else None,
            final_AY_registers=ports.ay if ports else None,
            write_events=len(write_events),
            write_events_sha256=sha256(json.dumps(write_events, separators=(',', ':')).encode()).hexdigest(),
            executed_modified_byte_positions=[dict(region=region, address=address)
                                              for region, address in sorted(differences)],
            original_instructions_checked_before_execution=True,
            modified_byte_differences_require_existing_registration=True,
            registers_memory_and_page_not_reassigned_after_counter_write=True)

    if rotated_basis:
        from CheckSpawnCounterRotationWitness import inspect as rotation_witness
        parent = rotation_witness(counter_observer=observe)
        parent_report_name = 'SpawnCounterRotationWitnessVerification.json'
    else:
        parent = check(counter_observer=observe)
        parent_report_name = 'SpawnGateOpcodeVerification.json'
    assert witness
    parent_bytes = (reports / parent_report_name).read_bytes()
    result = dict(passed=True, original_disk_sha256=parent['original_disk_sha256'],
        control_flow_sha256=parent['control_flow_sha256'],
        modified_code_sha256=sha256(modified_bytes).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        parent_script_sha256=parent['source_script_sha256'],
        parent_report_sha256=sha256(parent_bytes).hexdigest(),
        parent_report=parent_report_name,
        continuation=witness, radar_phase=0, prepared_opcode=2,
        prepared_matrix_and_upstream_fixtures_remain_required=not rotated_basis,
        basis_obtained_by_original_rotation_sequence=rotated_basis,
        upstream_angles_vector_opcode_and_call_fixtures_remain_required=True,
        upstream_joint_native_reachability_proved=False,
        full_frame_return_proved=until_frame_return,
        first_EYE_write_proved=until_eye_write or until_frame_return,
        all_keys_released_and_joystick_neutral=until_frame_return,
        initial_AY_registers_zero_fixture=until_frame_return,
        CPU_execution=True, IRQ_executed=False, assembly_executed=False, native_run=False)
    report_name = ('SpawnCounterRotatedEyeFrameVerification.json' if rotated_basis
                   else 'SpawnCounterEyeFrameContinuationVerification.json' if until_frame_return
                   else 'SpawnCounterEyeWriteContinuationVerification.json' if until_eye_write
                   else 'SpawnCounterEyeContinuationVerification.json')
    (reports / report_name).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Непрерывное продолжение:', witness['instruction_steps'], 'инструкций,',
          'полный кадр вернулся в #A85C' if until_frame_return
          else 'EyeX.Low записан по #690D' if until_eye_write else 'EyeY.Low прочитан по #6A40')
    return result


if __name__ == '__main__':
    inspect()
