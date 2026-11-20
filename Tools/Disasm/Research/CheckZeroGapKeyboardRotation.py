"""Физические нажатия, полный сканер и исходный поворот с нулевыми промежутками.

Документация: ../../../Docs/ActionInputContextData.md#клавиатурное-получение-углов-с-нулевыми-промежутками
Не является исполнением полных игровых кадров между проходами сканера.
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from ActionControlKeyLayout import ENTRIES
from CheckActionTextQueueCalls import Memory, Ports
from CheckIntro import ROOT
from CheckMusic import Simulator, get_registers
from CheckSpawnGateOpcode import check
from CheckVoxelBasisRotation import coefficients, reference
from skoolkit.simutils import H, IYh, IYl, L, PC, SP


def control_schedule(angles):
    schedule = [((0, 0, 0), (0, 0, 0)), ((3, 3, 3), (0, 0, 0))]
    for index, target in enumerate(angles):
        for tick in range(1, 5):
            masks = tuple((3 if name == 'Turn' and tick == 1 else 2) if value == 1
                          else (3 if tick < 4 else 1) if value == 255 else 3
                          for name, value in zip(('Y', 'X', 'Turn'), target))
            schedule.append((masks, tuple(target) if tick == 4 else (0, 0, 0)))
        if index + 1 < len(angles):
            schedule.append(((3, 3, 3), (0, 0, 0)))
    return schedule


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    candidate_bytes = (reports / 'SpawnCounterSmallAngleCandidate.json').read_bytes()
    candidate = json.loads(candidate_bytes)
    schedule = control_schedule(candidate['angles'])
    assert len(schedule) == 116
    modified_bytes = (reports / 'ModifiedCode.json').read_bytes()
    allowed = {(row['target_slot'], row['target_offset'] + index)
               for row in json.loads(modified_bytes) for index in range(row['size'])}
    result = {}

    def observe(parent_cpu, source, disk, entries, codes):
        memory = Memory(banks=[bytearray(bank) for bank in source.banks], out7ffd=0x10)
        words = [0x7FFF, 0, 0, 0, 0x7FFF, 0, 0, 0, 0x7FFF]
        for index, word in enumerate(words):
            memory[0x9B00 + 2 * index], memory[0x9B01 + 2 * index] = word & 255, word >> 8
        memory[0x688B] = 0
        assert bytes(memory[0x9B95:0x9B98]) == bytes(3)
        conditions = bytes(memory[0x9D4C:0x9D82])
        pointers_raw = bytes(memory[0x7017:0x704D])
        pointers = [pointers_raw[2 * i] | pointers_raw[2 * i + 1] << 8 for i in range(27)]
        key_map = {}
        for index in range(6):
            layout = next(row for row in ENTRIES if row[0] == pointers[index])
            row_select, mask = conditions[2 * index:2 * index + 2]
            assert (255 ^ row_select).bit_count() == mask.bit_count() == 1
            key_map[layout[3], 1 if layout[4] < 0 else 2] = row_select, mask
        keyboard_rows = {255 ^ (1 << index): 255 for index in range(8)}
        inputs = []

        def keyboard_value(select):
            value = 255
            for index in range(8):
                if not select & (1 << index):
                    value &= keyboard_rows[255 ^ (1 << index)]
            return value

        class KeyboardPorts(Ports):
            def read_port(self, registers, port):
                assert registers[PC] == 0x6F34 and port & 255 == 254
                value = keyboard_value(port >> 8)
                inputs.append((port, value))
                return value

        cpu = Simulator(memory)
        ports = KeyboardPorts(memory)
        cpu.set_tracer(ports)
        cpu.registers[:] = get_registers(dict(SP=0xBFFE, IY=0), None, False)
        entry = entries[20]
        table = coefficients(disk[entry['offset']:entry['offset'] + entry['length']])
        seed = 0
        profiles = []
        selected = []
        visited = set()
        changed = set()
        steps = 0

        def run(start, stop, limit):
            nonlocal steps
            cpu.registers[PC] = start
            for _ in range(limit):
                pc = cpu.registers[PC]
                if pc == stop:
                    return
                region = 'Action' if pc < 0xC000 else {0: 'Action', 3: 'Voxel'}[memory.o7ffd & 7]
                row = codes[region][pc]
                raw = bytes.fromhex(row['hex'])
                offset = entries[row['slot']]['offset'] + row['offset']
                assert disk[offset:offset + len(raw)] == raw
                actual = bytes(memory[pc:pc + len(raw)])
                for index, (original, value) in enumerate(zip(raw, actual)):
                    if original != value:
                        assert (row['slot'], row['offset'] + index) in allowed
                        changed.add((region, pc + index))
                if pc == 0x6F4D:
                    assert actual == b'\xE9'
                    selected.append(cpu.registers[H] * 256 + cpu.registers[L])
                visited.add((region, pc))
                cpu.run()
                steps += 1
            raise AssertionError(('граница не достигнута', start, stop, cpu.registers[PC]))

        for scan, (masks, expected) in enumerate(schedule, 1):
            for row in keyboard_rows:
                keyboard_rows[row] = 255
            for name, mask in zip(('Y', 'X', 'Turn'), masks):
                for bit in (1, 2):
                    if mask & bit:
                        row, key = key_map[name, bit]
                        keyboard_rows[row] &= 255 ^ key
            expected_targets = [pointers[i] for i in range(27)
                                if keyboard_value(conditions[2 * i]) & conditions[2 * i + 1] == 0]
            first_input, first_handler = len(inputs), len(selected)
            memory[0xBFFE], memory[0xBFFF] = 255, 63
            cpu.registers[SP] = 0xBFFE
            run(0x6F1D, 0x3FFF, 10000)
            actual_angles = tuple(memory[0x9B95:0x9B98])
            assert actual_angles == expected and len(inputs) - first_input == 27
            assert selected[first_handler:] == expected_targets
            assert cpu.registers[IYh] * 256 + cpu.registers[IYl] == seed
            assert bytes(memory[0x9D4C:0x9D82]) == conditions
            assert bytes(memory[0x7017:0x704D]) == pointers_raw
            expected_words, seed, *_ = reference(words, actual_angles, seed, table)
            cpu.registers[SP] = 0xBFFE
            # Углы копирует сам RenderSceneFrame, прямой записи Phase0..2 нет.
            run(0xE04E, 0xE0C0, 10000)
            words = [memory[a] | memory[a + 1] << 8 for a in range(0x9B00, 0x9B12, 2)]
            assert words == expected_words and cpu.registers[IYh] * 256 + cpu.registers[IYl] == seed
            assert memory[0x688B] == 0 and memory.o7ffd == 0x10
            profiles.append(dict(scan=scan, key_masks=masks, angles=actual_angles,
                                 handlers=expected_targets, IY=seed))
        assert [list(row['angles']) for row in profiles if any(row['angles'])] == candidate['angles']
        assert words == candidate['basis'] and seed == candidate['final_IY']
        result.update(scans=116, keyboard_IN_reads=len(inputs), profiles=profiles,
            keyboard_values_sha256=sha256(json.dumps(inputs, separators=(',', ':')).encode()).hexdigest(),
            handler_calls={f'{address:04X}': count for address, count in sorted(Counter(selected).items())},
            instruction_steps=steps, unique_instruction_positions=len(visited),
            executed_modified_byte_positions=[dict(region=r, address=a) for r, a in sorted(changed)],
            final_basis=words, final_IY=seed, nonzero_rotations=23, zero_rotations=93,
            initial_IY_zero_fixture=True, controls_and_angle_bytes_not_directly_assigned=True,
            complete_27_condition_scanner_executed=True,
            overlapping_last_handler_executed_as_selected=True,
            basis_and_IY_checked_after_every_scan=True)

    parent = check(counter_observer=observe)
    result.update(passed=True, original_disk_sha256=parent['original_disk_sha256'],
        control_flow_sha256=parent['control_flow_sha256'],
        candidate_sha256=sha256(candidate_bytes).hexdigest(),
        modified_code_sha256=sha256(modified_bytes).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        parent_script_sha256=parent['source_script_sha256'],
        hardware_key_schedule_and_call_frames_are_fixtures=True,
        complete_game_frames_between_scans_executed=False,
        extra_clip_handler_geometry_contract_proved=False,
        joint_native_game_reachability_proved=False,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'ZeroGapKeyboardRotationVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('116 полных сканирований, 3132 IN, углы и базис получены исходным CPU без подстановки')
    return result


if __name__ == '__main__':
    inspect()
