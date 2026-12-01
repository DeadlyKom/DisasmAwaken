"""Константные указатели персонажей через операции, сохраняющие обычные регистры.

Документация: ../../../Docs/AuxiliaryMapPoints.md#префиксы-с-сохраняющими-регистры-командами
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckMapCharacterTextIdentity import constant_HL_candidates
from InspectActionRecordByte11Accesses import constant_pair_candidates

ROOT = Path(__file__).resolve().parents[3]
ADDRESS = r'(?:HL|BC|DE|#[0-9A-F]{4}|IX[+-]#[0-9A-F]{2}|IY[+-]#[0-9A-F]{2})'
NEUTRAL = re.compile(
    r'CP (?:[ABCDEHL]|#[0-9A-F]{2}|\((?:HL|IX[+-]#[0-9A-F]{2}|IY[+-]#[0-9A-F]{2})\))'
    r'|BIT [0-7],(?:[ABCDEHL]|\((?:HL|IX[+-]#[0-9A-F]{2}|IY[+-]#[0-9A-F]{2})\))'
    r'|LD \(' + ADDRESS + r'\),(?:[ABCDEHL]|BC|DE|HL|SP|IX|IY|#[0-9A-F]{2})'
    r'|NOP|SCF|CCF|DI|EI')


def infer(flow, functions, targets, pair):
    # Преобразование только регистрового эффекта, длина и границы исходных команд сохранены.
    original = {(g['name'], r['address']): r['operation'] for g in flow for r in g['instructions']}
    transformed = [dict(g, instructions=[dict(r, operation='LD A,A')
        if NEUTRAL.fullmatch(r['operation']) else r for r in g['instructions']]) for g in flow]
    result = (constant_HL_candidates(transformed, functions, targets) if pair == 'HL'
              else constant_pair_candidates(transformed, functions, targets, pair))
    for candidate in result['candidates']:
        for row in candidate['instruction_prefix']:
            row['operation'] = original[candidate['region'], row['address']]
    return dict(pair=pair, candidates=result['candidates'],
                supported_instruction_positions=result['supported_instruction_positions'])


def controls(instructions):
    from CheckMusic import Simulator, get_registers, PC
    from InspectZ80 import decoder
    from skoolkit.simutils import A, B, C, D, E, H, L
    primary = (A, B, C, D, E, H, L)
    encodings = {r['hex']: r['operation'] for r in instructions if NEUTRAL.fullmatch(r['operation'])}
    profiles = 0
    # Проверка каждого использованного кодирования на четырёх независимых состояниях CPU.
    for encoded, operation in sorted(encodings.items()):
        raw = bytes.fromhex(encoded)
        for seed in range(4):
            memory = [0] * 65536
            memory[0x6000:0x6000 + len(raw)] = raw
            cpu = Simulator(memory)
            cpu.registers[:] = get_registers(dict(PC=0x6000, SP=0x7FFE, IX=0x7000, IY=0x7100,
                HL=0x7400 + seed, DE=0x7300 + seed, BC=0x7200 + seed,
                A=(85 * seed) & 255, F=(85 * seed) & 255), None, False)
            before = [cpu.registers[r] for r in primary]
            cpu.run()
            assert [cpu.registers[r] for r in primary] == before, (operation, seed)
            assert cpu.registers[PC] == 0x6000 + len(raw), operation
            profiles += 1
    prefix_controls = []
    # Проверка сохранения раздельно загружаемых байтов и обрыва вывода после чтения RAM.
    for pair, high, low, begin, end in (
            ('HL', H, L, '26E0', '2EFC'), ('DE', D, E, '16E0', '1EFC'),
            ('BC', B, C, '06E0', '0EFC')):
        for name, middle, expected in (
                ('compare', 'FE00', True), ('bit', 'CB47', True),
                ('store', '320072', True), ('flags', '373F00', True),
                ('RAM_load', '3A0072', False), ('branch', '1800', False)):
            raw = bytes.fromhex(begin + middle + end)
            memory = [0] * 65536
            memory[0x6000:0x6000 + len(raw)] = raw
            rows = [dict(address=r.address, operation=r.operation, hex=r.bytes.hex())
                    for r in decoder(memory).disassemble(0x6000, 0x6000 + len(raw), 'h')]
            result = infer([dict(name='Synthetic', instructions=rows)], [], {0xE0FC}, pair)
            assert bool(result['candidates']) == expected, (pair, name)
            predictions = {r['instruction_prefix'][-1]['address']: r['value'] for r in result['candidates']}
            cpu = Simulator(memory)
            cpu.registers[:] = get_registers(dict(PC=0x6000, SP=0x7FFE), None, False)
            observed = {}
            for _ in range(16):
                pc = cpu.registers[PC]
                if pc == 0x6000 + len(raw):
                    break
                cpu.run()
                if pc in predictions:
                    observed[pc] = 256 * cpu.registers[high] + cpu.registers[low]
            else:
                raise AssertionError((pair, name, 'control did not finish'))
            assert observed == predictions and 256 * cpu.registers[high] + cpu.registers[low] == 0xE0FC
            prefix_controls.append(dict(pair=pair, name=name, encoded=raw.hex(), inferred=expected))
    return dict(distinct_original_encodings=len(encodings), CPU_profiles=profiles,
                initial_states_per_encoding=4, prefix_controls=prefix_controls,
                CPU_scope='synthetic RAM only, primary-register effects and inferred values')


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    function_bytes = (reports / 'Functions.json').read_bytes()
    flow, functions = json.loads(flow_bytes), json.loads(function_bytes)
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {r['slot']: r for r in manifest['entries']}
    instructions = [r for g in flow for r in g['instructions']]
    # Сверка физического происхождения всех исследуемых команд до абстрактного преобразования.
    for row in instructions:
        raw = bytes.fromhex(row['hex'])
        start = entries[row['slot']]['offset'] + row['offset']
        assert disk[start:start + len(raw)] == raw
    targets = set(range(0x9983, 0x99AE)) | set(range(0x9D05, 0x9D30)) | set(range(0xE0E4, 0xE262))
    results = [infer(flow, functions, targets, pair) for pair in ('HL', 'DE', 'BC')]
    # Сравнение с прежним поиском отделяет новые результаты от уже известных числовых совпадений.
    for row in results:
        pair = row['pair']
        baseline = (constant_HL_candidates(flow, functions, targets) if pair == 'HL'
                    else constant_pair_candidates(flow, functions, targets, pair))
        known = {(r['region'], r['value'], r['instruction_prefix'][-1]['address'])
                 for r in baseline['candidates']}
        row['baseline_supported_positions'] = baseline['supported_instruction_positions']
        row['additional_candidates'] = [r for r in row['candidates']
            if (r['region'], r['value'], r['instruction_prefix'][-1]['address']) not in known]
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        function_registry_sha256=sha256(function_bytes).hexdigest(), original_instructions=len(instructions),
        helper_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
                       for name in ('CheckMapCharacterTextIdentity.py', 'InspectActionRecordByte11Accesses.py')},
        targets=sorted(targets), substituted_positions=sum(bool(NEUTRAL.fullmatch(r['operation'])) for r in instructions),
        results=results, controls=controls(instructions),
        scope='original instructions, straight-line constant registers only, banks not inferred',
        conditions=['original code and operands unchanged', 'no IRQ or NMI within prefix'],
        RAM_stack_values_calls_branch_joins_and_generated_code_resolved=False,
        character_identity_or_global_nonuse_proved=False, game_CPU_execution=False,
        assembly_executed=False, native_execution=False)
    (reports / 'CharacterRegisterPreservingPrefixesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: result[k] for k in ('original_instructions', 'substituted_positions')}, ensure_ascii=False))
    print([(r['pair'], len(r['candidates'])) for r in results])
    return result


if __name__ == '__main__':
    inspect()
