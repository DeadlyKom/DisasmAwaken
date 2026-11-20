"""Ограниченный поиск кандидата позиции радара на последовательно поворачиваемом базисе.

Документация: ../../../Docs/ActionInputContextData.md#ограниченный-поиск-поворачиваемого-базиса
Отсутствие кандидата линейного подбора не доказывает недостижимость позиции.
"""
from hashlib import sha256
import json
from math import sqrt
from pathlib import Path
from random import Random

from CheckActionTextQueueCalls import Memory, Ports
from CheckMusic import Simulator, get_registers
from CheckSpawnGateOpcode import check
from CheckIntro import ROOT
from skoolkit.simutils import SP


def candidate(matrix):
    """Приближённая обратная матрица только для выбора пробного входа, не эталон Z80."""
    augmented = [[float(value) for value in row] + [float(target * 128)]
                 for row, target in zip(matrix, (-29824, 26752, -32640))]
    for column in range(3):
        pivot = max(range(column, 3), key=lambda index: abs(augmented[index][column]))
        if abs(augmented[pivot][column]) < 1e-8:
            return None
        augmented[column], augmented[pivot] = augmented[pivot], augmented[column]
        divisor = augmented[column][column]
        augmented[column] = [value / divisor for value in augmented[column]]
        for index in range(3):
            if index != column:
                factor = augmented[index][column]
                augmented[index] = [a - factor * b for a, b in zip(augmented[index], augmented[column])]
    values = [round(augmented[index][3]) for index in range(3)]
    if not all(-28416 <= value <= 28671 for value in values):
        return None
    outputs = []
    for row in matrix:
        products = [(abs(coefficient * value) // 128) * (1 if coefficient * value >= 0 else -1)
                    for coefficient, value in zip(row, values)]
        partial = products[0] + products[1] + (products[1] < 0)
        total = partial + products[2] + (products[2] < 0)
        if not (-32768 <= partial <= 32767 and -32768 <= total <= 32767):
            return None
        outputs.append(total)
    if [(value & 65535) >> 8 for value in outputs] != [0x8B, 0x68, 0x80]:
        return None
    return dict(input_words=values, approximate_output_words=outputs)


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    result = {}

    def search(parent_cpu, source, disk, entries, codes):
        memory = Memory(banks=[bytearray(bank) for bank in source.banks], out7ffd=0x10)
        for index, word in enumerate((0x7FFF, 0, 0, 0, 0x7FFF, 0, 0, 0, 0x7FFF)):
            memory[0x9B00 + 2 * index], memory[0x9B01 + 2 * index] = word & 255, word >> 8
        # Проверяем опорные исходные процедуры, остальная модель использует проверку родительского сценария.
        checked = 0
        for region, first, end in (('Action', 0xADB7, 0xADC5), ('Action', 0xE05D, 0xE0C0),
                                   ('Voxel', 0xE500, 0xEA00)):
            for pc, row in codes[region].items():
                if first <= pc < end:
                    raw = bytes.fromhex(row['hex'])
                    offset = entries[row['slot']]['offset'] + row['offset']
                    assert disk[offset:offset + len(raw)] == raw
                    checked += 1
        cpu = Simulator(memory)
        cpu.set_tracer(Ports(memory))
        cpu.registers[:] = get_registers(dict(SP=0xBFFE, IY=0), None, False)
        coefficient_addresses = ((0xCB3E, 0xCB54, 0xCB6F), (0xCB8B, 0xCBA1, 0xCBBC),
                                 (0xCBD8, 0xCBEE, 0xCC09))
        random = Random(8041)
        history = []
        maximum_row_norm = 0
        candidates = []
        for iteration in range(3000):
            angles = tuple(random.randrange(1, 256) for _ in range(3))
            history.extend(angles)
            for address, value in zip(range(0x9B12, 0x9B15), angles):
                memory[address] = value
            memory[0xBFFE], memory[0xBFFF] = 255, 63
            cpu.registers[SP] = 0xBFFE
            cpu.run(0xADB7, 0x3FFF)
            cpu.run(0xE05D, 0xE0C0)
            matrix = [[memory[address] if memory[address] < 128 else memory[address] - 256
                       for address in row] for row in coefficient_addresses]
            maximum_row_norm = max(maximum_row_norm,
                                   max(sqrt(sum(value * value for value in row)) / 128 for row in matrix))
            found = candidate(matrix)
            if found is not None:
                candidates.append(dict(iteration=iteration + 1, angles=angles, matrix=matrix, **found))
        result.update(rotations=3000, random_seed=8041, initial_IY=0,
            initial_basis='7FFF diagonal, other words zero',
            IY_and_basis_not_reassigned_between_rotations=True,
            angles_byte_stream_sha256=sha256(bytes(history)).hexdigest(),
            maximum_signed_coefficient_row_norm=maximum_row_norm,
            candidate_inputs=candidates, original_support_instructions_checked=checked)

    parent = check(counter_observer=search)
    result.update(original_disk_sha256=parent['original_disk_sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        parent_script_sha256=parent['source_script_sha256'],
        parent_report_sha256=sha256((reports / 'SpawnGateOpcodeVerification.json').read_bytes()).hexdigest(),
        control_flow_sha256=parent['control_flow_sha256'],
        search_is_not_exhaustive=True, linear_candidate_selection_is_not_Z80_execution_proof=True,
        all_possible_input_vectors_checked=False, all_initial_IY_checked=False,
        exact_ComputePatchedVector_candidate_execution_performed=False,
        impossibility_or_global_unused_status_proved=False,
        CPU_rotation_and_coefficient_copy_executed=True,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'SpawnCounterRotatedBasisSearch.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Поворотов:', result['rotations'], 'кандидатов приближённого подбора:', len(result['candidate_inputs']))
    return result


if __name__ == '__main__':
    inspect()
