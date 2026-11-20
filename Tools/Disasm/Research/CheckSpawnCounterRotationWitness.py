"""Подтверждение найденной последовательности поворотов и записи счётчика исходным CPU.

Документация: ../../../Docs/ActionInputContextData.md#счётчик-из-базиса-полученного-37-поворотами
Документация: ../../../Docs/ActionInputContextData.md#пример-с-23-поворотами-на-малых-углах
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckActionTextQueueCalls import Memory, Ports
from CheckIntro import ROOT
from CheckMusic import Simulator, get_registers
from CheckSpawnGateOpcode import check
from CheckVoxelBasisRotation import coefficients, reference
from skoolkit.simutils import A, B, C, IYh, IYl, PC, SP


def inspect(*, counter_observer=None, small_angles=False):
    reports = ROOT / 'Tools/Disasm/Reports'
    candidate_name = ('SpawnCounterSmallAngleCandidate.json' if small_angles
                      else 'SpawnCounterRotationCandidate.json')
    candidate_bytes = (reports / candidate_name).read_bytes()
    candidate = json.loads(candidate_bytes)
    assert len(candidate['angles']) == (23 if small_angles else 37)
    if small_angles:
        assert all(value in (0, 1, 255) for angles in candidate['angles'] for value in angles)
    modified_bytes = (reports / 'ModifiedCode.json').read_bytes()
    allowed = {(row['target_slot'], row['target_offset'] + i)
               for row in json.loads(modified_bytes) for i in range(row['size'])}
    result = {}

    def observe(parent_cpu, source, disk, entries, codes):
        memory = Memory(banks=[bytearray(bank) for bank in source.banks], out7ffd=0x10)
        words = [0x7FFF, 0, 0, 0, 0x7FFF, 0, 0, 0, 0x7FFF]
        for i, word in enumerate(words):
            memory[0x9B00 + 2 * i], memory[0x9B01 + 2 * i] = word & 255, word >> 8
        # Возвращаем исходный нулевой счётчик до начала всей новой подготовки.
        memory[0x688B] = 0
        cpu = Simulator(memory)
        ports = Ports(memory)
        cpu.set_tracer(ports)
        cpu.registers[:] = get_registers(dict(SP=0xBFFE, IY=0), None, False)
        seen = set()
        changed = set()
        instruction_steps = 0
        dynamic_nops = 0
        count_changes = []

        def step():
            nonlocal instruction_steps, dynamic_nops
            pc = cpu.registers[PC]
            region = 'Action' if pc < 0xC000 else {
                0: 'Action', 1: 'Controls', 3: 'Voxel', 4: 'ThreeD'}[memory.o7ffd & 7]
            if region == 'Action' and pc == 0x7B61:
                # После LD (BC),A исходный байт операнда счётчика исполняется как NOP.
                owner = codes['Action'][0x7B60]
                offset = entries[owner['slot']]['offset'] + owner['offset'] + 1
                assert memory[pc] == disk[offset] == 0
                dynamic_nops += 1
            else:
                row = codes[region][pc]
                raw = bytes.fromhex(row['hex'])
                offset = entries[row['slot']]['offset'] + row['offset']
                assert disk[offset:offset + len(raw)] == raw
                actual = bytes(memory[pc:pc + len(raw)])
                for i, (original, value) in enumerate(zip(raw, actual)):
                    if original != value:
                        assert (row['slot'], row['offset'] + i) in allowed, (region, pc, i)
                        changed.add((region, pc + i))
            seen.add((region, pc))
            old_count = memory[0x688B]
            cpu.run()
            if memory[0x688B] != old_count:
                count_changes.append(dict(pc=pc, before=old_count, after=memory[0x688B], bank=5))
            instruction_steps += 1

        def run(start, stop, limit):
            cpu.registers[PC] = start
            for _ in range(limit):
                if cpu.registers[PC] == stop:
                    return
                step()
            raise AssertionError(('граница не достигнута', start, stop, cpu.registers[PC]))

        entry = entries[20]
        table = coefficients(disk[entry['offset']:entry['offset'] + entry['length']])
        seed = 0
        for angles in candidate['angles']:
            assert len(angles) == 3 and all(isinstance(value, int) and 0 <= value < 256 for value in angles)
            for address, value in zip(range(0x9B12, 0x9B15), angles):
                memory[address] = value
            memory[0xBFFE], memory[0xBFFF] = 255, 63
            cpu.registers[SP] = 0xBFFE
            expected, seed, *_ = reference(words, angles, seed, table)
            run(0xADB7, 0x3FFF, 10000)
            words = [memory[a] + 256 * memory[a + 1] for a in range(0x9B00, 0x9B12, 2)]
            assert words == expected
            assert cpu.registers[IYh] * 256 + cpu.registers[IYl] == seed
            assert memory.o7ffd == 0x10
            run(0xE05D, 0xE0C0, 200)
        assert words == candidate['basis'] and seed == candidate['final_IY']
        coefficients_addresses = ((0xCB3E, 0xCB54, 0xCB6F), (0xCB8B, 0xCBA1, 0xCBBC),
                                  (0xCBD8, 0xCBEE, 0xCC09))
        matrix = [[memory[a] if memory[a] < 128 else memory[a] - 256 for a in row]
                  for row in coefficients_addresses]
        assert matrix == candidate['matrix']
        for address, value in zip((0xAF48, 0xAF56, 0xAF69), candidate['input_words']):
            assert -28416 <= value <= 28671
            word = value & 65535
            memory[address], memory[address + 1] = word & 255, word >> 8
        cpu.registers[:] = get_registers(dict(SP=0xBFFE, IY=0xE14C,
            **{'^HL': 0xA100, '^BC': 0x40}), None, False)
        run(0xAF43, 0xE14C, 3000)
        assert not cpu.registers[1] & 4
        run(0xE14C, 0xE0E2, 1000)
        record = [memory[a] + 256 * memory[a + 1] for a in (0xA11A, 0xA11C, 0xA11E)]
        assert record == [value & 65535 for value in candidate['approximate_output_words']]
        assert [value >> 8 for value in record] == [0x8B, 0x68, 0x80]
        assert memory[0x688B] == 0
        # Выбор опкода и служебные условия задаются до передачи радара планировщику.
        memory.out7ffd(0x11)
        cpu.registers[:] = get_registers(dict(SP=0xBFFE, HL=2, DE=0), None, False)
        run(0xDDFB, 0xDE0A, 30)
        assert memory[0x7B60] == 2
        for address, value in {0xA78F: 0, 0xA790: 0, 0xE2B0: 0, 0xE2BC: 0,
                               0xA101: 1, 0xA112: 0, 0xA140: 0x80, 0xA141: 0x80}.items():
            memory[address] = value
        calls = []
        for number in range(1, 9):
            memory.out7ffd(0x11)
            for address, value in ((0xBFFC, 0xBE), (0xBFFD, 0xAA), (0xBFFE, 0x5C), (0xBFFF, 0xA8)):
                memory[address] = value
            cpu.registers[:] = get_registers(dict(SP=0xBFFC), None, False)
            stop = 0x79A8 if number == 8 else 0xA86A
            run(0xE291, stop, 30000)
            assert cpu.registers[B] * 256 + cpu.registers[C] == 0x688B
            assert memory[0x688B] == (128 if number == 8 else 0)
            calls.append(dict(call=number, stop_PC=cpu.registers[PC], BC=0x688B,
                              count=memory[0x688B], page=memory.o7ffd))
        assert dynamic_nops == 1
        assert count_changes == [dict(pc=0x7B60, before=0, after=128, bank=5)]
        result.update(rotations=len(candidate['angles']), final_basis=words, final_rotation_IY=seed,
            matrix=matrix, prepared_input_words=candidate['input_words'], CPU_record_words=record,
            calls=calls, original_or_registered_modified_instructions_checked=instruction_steps,
            CPU_counter_value_changes=count_changes,
            unique_instruction_positions=len(seen), dynamic_counter_operand_NOP_executions=dynamic_nops,
            executed_modified_byte_positions=[dict(region=r, address=a) for r, a in sorted(changed)],
            matrix_and_record_not_directly_prepared=True,
            BC_not_reassigned_between_radar_and_schedule=True,
            counter_zero_prepared_only_before_rotation_sequence=True)
        if counter_observer is not None:
            counter_observer(cpu, memory, disk, entries, codes)

    parent = check(counter_observer=observe)
    result.update(passed=True, candidate=candidate_name, candidate_sha256=sha256(candidate_bytes).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=parent['original_disk_sha256'], control_flow_sha256=parent['control_flow_sha256'],
        modified_code_sha256=sha256(modified_bytes).hexdigest(),
        parent_script_sha256=parent['source_script_sha256'],
        angles_inputs_opcode_and_call_frames_are_fixtures=True,
        small_angle_values_only=small_angles,
        original_keyboard_sequence_not_executed=True,
        rotations_are_not_complete_game_frames=True,
        joint_native_game_reachability_proved=False,
        CPU_execution=True, IRQ_executed=False, assembly_executed=False, native_execution=False)
    report_name = ('SpawnCounterSmallAngleWitnessVerification.json' if small_angles
                   else 'SpawnCounterRotationWitnessVerification.json')
    (reports / report_name).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(result['rotations'], 'поворотов подтверждены Z80, позиция получена CPU, радар передал #688B, счётчик стал #80')
    return result


if __name__ == '__main__':
    inspect()
