"""Консервативное распространение известного H по исходному графу D3D.

Документация: ../../../Docs/PreviewRootSamples.md#распространение-страницы-h-по-графу
"""
from collections import Counter, deque
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectPreviewReadSites import read_kind
from CheckPreviewClipTablePages import CODES
from skoolkit.simulator import Simulator
from skoolkit.simutils import H, get_registers

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'
BRANCH = r'(CALL|JP|JR) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})'
HELPERS = {0xD518, 0xD525, 0xD532, 0xD53F}


def transfer_h(operation, value):
    """None означает неизвестный H, неподдержанные команды теряют константу."""
    if operation.startswith('LD '):
        destination, source = operation[3:].split(',', 1)
        if destination == 'H':
            return int(source[1:], 16) if re.fullmatch(r'#[0-9A-F]{2}', source) else None
        if destination == 'HL':
            return int(source[1:], 16) >> 8 if re.fullmatch(r'#[0-9A-F]{4}', source) else None
        return value
    if re.fullmatch(r'(?:INC|DEC) H', operation):
        return None if value is None else (value + (1 if operation.startswith('INC') else -1)) & 255
    if re.fullmatch(r'(?:INC|DEC) HL|(?:ADD|ADC|SBC) HL,.+', operation):
        return None
    if operation in ('EX DE,HL', 'EXX', 'EX (SP),HL', 'POP HL'):
        return None
    if operation.startswith('PUSH '):
        return value
    if re.fullmatch(r'(?:ADD|ADC|SBC) A,.+|(?:SUB|AND|OR|XOR|CP) .+', operation):
        return value
    if re.fullmatch(r'(?:INC|DEC|PUSH|POP) (?!H$|HL$).+', operation):
        return value
    if re.fullmatch(r'(?:RL|RLC|RR|RRC|SLA|SRA|SLL|SRL) .+', operation):
        return None if operation.split(',')[-1].split()[-1] == 'H' else value
    if operation.startswith('BIT '):
        return value
    if re.fullmatch(r'(?:SET|RES) [0-7],(?!H$).+', operation):
        return value
    if operation in ('NEG', 'CPL', 'SCF', 'CCF', 'RLA', 'RRA', 'RLCA', 'RRCA',
                     "EX AF,AF'", 'NOP', 'DI', 'EI', 'DAA', 'RLD', 'RRD'):
        return value
    if operation.startswith('OUT '):
        return value
    return None


def check_transfer_controls(code):
    """Независимая CPU-проверка определённых результатов, неизвестные не считаются доказательствами."""
    instructions = {row['hex']: row['operation'] for row in code}
    checks = 0
    for raw_hex, operation in instructions.items():
        raw = bytes.fromhex(raw_hex)
        for initial_H in (0, 0xC5, 255):
            expected = transfer_h(operation, initial_H)
            if expected is None:
                continue
            for initial_L in (0, 255):
                for carry in (0, 1):
                    # Исполнение одной исходной инструкции в отдельной памяти, без файловых или дисковых вызовов.
                    memory = bytearray(65536)
                    memory[0x5000:0x5000 + len(raw)] = raw
                    cpu = Simulator(memory)
                    cpu.registers[:] = get_registers(dict(PC=0x5000, SP=0x7FFE,
                        HL=initial_H * 256 + initial_L, DE=0x9200, BC=0x9300,
                        IX=0x9000, IY=0x9100, AF=0x5A00 + carry), None, False)
                    cpu.run()
                    assert cpu.registers[H] == expected, (operation, initial_H, initial_L, carry)
                    checks += 1
    assert checks > 0
    return dict(single_instruction_CPU_cases=checks, initial_H_values=[0, 0xC5, 255],
        initial_L_values=[0, 255], initial_carry_values=[0, 1],
        unknown_predictions_not_counted_as_proofs=True,
        exhaustive_CPU_register_space=False, game_execution=False)


def inspect():
    flow_bytes = (REPORTS / 'ControlFlow.json').read_bytes()
    functions_bytes = (REPORTS / 'Functions.json').read_bytes()
    flow = json.loads(flow_bytes)
    functions = json.loads(functions_bytes)
    code = next(region['instructions'] for region in flow if region['name'] == 'D3D')
    by_PC = {row['address']: row for row in code}
    modified_bytes = (REPORTS / 'ModifiedCode.json').read_bytes()
    registered_writes = [row for row in json.loads(modified_bytes) if row.get('target_slot') == 6]
    mutable = {0xC000 + row['target_offset'] + byte for row in registered_writes for byte in range(row['size'])}
    mutable_H_loads = {}
    for row in code:
        if re.fullmatch(r'LD H,#[0-9A-F]{2}|LD HL,#[0-9A-F]{4}', row['operation']):
            high_literal = row['address'] + len(bytes.fromhex(row['hex'])) - 1
            if high_literal in mutable:
                mutable_H_loads[row['address']] = high_literal
    assert mutable_H_loads == {0xD28F: 0xD291, 0xD357: 0xD359, 0xD915: 0xD917, 0xDBB5: 0xDBB7}
    # Проверка отдельного актуального доказательства исходных опкодов и сохранения H помощниками.
    product_bytes = (REPORTS / 'PreviewProductReadDomainsInspection.json').read_bytes()
    products = json.loads(product_bytes)
    assert products['passed'] and products['instruction_operations_redecoded_from_original_bytes']
    assert products['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert products['functions_sha256'] == sha256(functions_bytes).hexdigest()
    assert products['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewProductReadDomains.py').read_bytes()).hexdigest()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == products['original_disk_sha256']
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entry = next(row for row in manifest['entries'] if row['slot'] == 6)
    data = disk[entry['offset']:entry['offset'] + entry['length']]
    roots = {row['address'] for row in functions if row['region'] == 'D3D'}
    # Любая числовая прямая ссылка другого региона считается возможным входом с неизвестным H.
    external_roots = set()
    for region in flow:
        if region['name'] == 'D3D':
            continue
        for row in region['instructions']:
            match = re.fullmatch(BRANCH, row['operation'])
            if match and int(match[3], 16) in by_PC:
                external_roots.add(int(match[3], 16))
            if row['operation'].startswith('DJNZ '):
                target = int(row['operation'][-4:], 16)
                if target in by_PC:
                    external_roots.add(target)
    roots.update(external_roots)
    targets = {data[0xC00 + first * 16 + second] + 256 * data[0xD00 + first * 16 + second]
               for first in CODES for second in CODES}
    assert len(targets) == 71 and targets <= by_PC.keys()
    roots.update(targets)
    continuations = []
    for region in flow:
        for index, row in enumerate(region['instructions']):
            match = re.fullmatch(BRANCH, row['operation'])
            if not match or int(match[3], 16) != 0xEB10:
                continue
            # Восстановление переданного в DE возврата по исходной паре LD DE / JP.
            assert region['name'] == 'D3D' and match[1] == 'JP' and match[2] is None
            previous = region['instructions'][index - 1]
            load = re.fullmatch(r'LD DE,#([0-9A-F]{4})', previous['operation'])
            assert load and previous['address'] + len(bytes.fromhex(previous['hex'])) == row['address']
            target = int(load[1], 16)
            assert target == row['address'] + len(bytes.fromhex(row['hex'])) and target in by_PC
            continuations.append(dict(JP_to_multiply_PC=row['address'], DE=target))
    continuation_targets = {row['DE'] for row in continuations}
    assert continuation_targets == {0xEB8B, 0xEB99, 0xEBAC, 0xEBC2, 0xEBD1, 0xEBE5, 0xEBFB, 0xEC0A, 0xEC1E}
    roots.update(continuation_targets)
    prepared_frames = []
    for target, pushes in ((0xE1E2, 1), (0xEB08, 3)):
        candidates = [index for index, row in enumerate(code) if row['operation'] == f'LD DE,#{target:04X}']
        assert len(candidates) == 1
        index = candidates[0]
        sequence = code[index:index + pushes + 2]
        assert [row['operation'] for row in sequence] == [f'LD DE,#{target:04X}'] + ['PUSH DE'] * pushes + ['JP (HL)']
        for before, after in zip(sequence, sequence[1:]):
            assert before['address'] + len(bytes.fromhex(before['hex'])) == after['address']
        prepared_frames.append(dict(load_DE_PC=sequence[0]['address'], target=target, PUSH_DE_count=pushes))
        roots.add(target)
    transform_entries = []
    for region in flow:
        for index, row in enumerate(region['instructions']):
            match = re.fullmatch(BRANCH, row['operation'])
            if not match or int(match[3], 16) != 0xEB7E:
                continue
            assert region['name'] == 'D3D' and match[1] == 'JP' and match[2] is None
            previous = region['instructions'][index - 1]
            assert previous['operation'] == 'LD IY,#ED11'
            assert previous['address'] + len(bytes.fromhex(previous['hex'])) == row['address']
            assert row['address'] + len(bytes.fromhex(row['hex'])) == 0xED11
            transform_entries.append(row['address'])
    assert transform_entries == [0xED0E]
    roots.add(0xED11)
    scale_jumps = (0xDA1F, 0xDA3A, 0xDAF8, 0xED5B, 0xEDC3, 0xEDFC)
    scale_edges = {}
    for pc in scale_jumps:
        # Исходный самопереход и пять удвоений, допустимая подготовка выбирает пропуск 0..5.
        assert data[pc - 0xC000:pc - 0xC000 + 7] == bytes.fromhex('18fe2929292929')
        assert by_PC[pc]['operation'] == f'JR #{pc:04X}'
        scale_edges[pc] = [pc] + list(range(pc + 2, pc + 8))
        assert set(scale_edges[pc]) <= by_PC.keys()
    assert roots <= by_PC.keys()
    incoming, pending = {pc: None for pc in roots}, deque(roots)
    unregistered_successors = set()
    while pending:
        pc = pending.popleft()
        value = incoming[pc]
        row = by_PC[pc]
        operation = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        successors = []
        branch = re.fullmatch(BRANCH, operation)
        if pc in scale_edges:
            successors.extend(scale_edges[pc])
        elif pc == 0xEB7B:
            assert operation == 'JP #0000'
            successors.extend(continuation_targets)
            value = None
        elif branch:
            kind, condition, target_hex = branch.groups()
            target = int(target_hex, 16)
            if kind == 'CALL':
                value = value if target in HELPERS else None
                successors.append(following)
            else:
                successors.append(target)
                if condition:
                    successors.append(following)
        elif operation in ('RET', 'RETI', 'RETN') or operation.startswith('JP ('):
            continue
        elif operation.startswith('RET '):
            successors.append(following)
        elif operation.startswith('DJNZ '):
            successors.extend((following, int(operation[-4:], 16)))
        else:
            value = transfer_h(operation, value)
            # Исходный литерал изменяемого старшего байта не задаёт его рабочего значения.
            if pc in mutable_H_loads:
                value = None
            successors.append(following)
        for target in successors:
            if target not in by_PC:
                unregistered_successors.add((pc, target))
                continue
            # Слияние разных констант и любого неизвестного пути даёт неизвестное значение.
            if target not in incoming:
                incoming[target] = value
                pending.append(target)
            else:
                joined = incoming[target] if incoming[target] == value else None
                if joined != incoming[target]:
                    incoming[target] = joined
                    pending.append(target)
    sites = []
    for row in code:
        if read_kind(row['operation']) != 'indirect_data' or '(HL)' not in row['operation']:
            continue
        reachable = row['address'] in incoming
        value = incoming.get(row['address'])
        sites.append(dict(PC=row['address'], operation=row['operation'], reached=reachable,
            H=value, excludes_C500=reachable and value is not None and value != 0xC5))
    counts = Counter(f'{row["H"]:02X}' if row['H'] is not None else 'unknown' for row in sites)
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=products['original_disk_sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(functions_bytes).hexdigest(),
        product_domain_report_sha256=sha256(product_bytes).hexdigest(),
        modified_code_sha256=sha256(modified_bytes).hexdigest(),
        registered_D3D_writer_records=len(registered_writes),
        registered_mutable_H_literal_loads=mutable_H_loads,
        registered_mutable_high_literals_replaced_by_unknown=True,
        read_classifier_sha256=sha256((ROOT / 'Tools/Disasm/Research/InspectPreviewReadSites.py').read_bytes()).hexdigest(),
        original_instruction_count=len(code), root_count=len(roots),
        external_numeric_roots=sorted(external_roots), normal_clip_dispatch_roots=sorted(targets),
        prepared_multiply_continuations=continuations,
        prepared_clip_return_roots=prepared_frames,
        prepared_IY_transform_return=dict(JP_to_transform_PC=0xED0E, target=0xED11),
        prepared_scale_successors=scale_edges,
        scale_header_domain=[1, 6], original_unprepared_scale_selfloops_also_retained=True,
        scale_headers_outside_1_to_6_and_arbitrary_stack_or_IY_returns_not_proved=True,
        original_zero_JP_not_treated_as_ROM_call=True,
        arbitrary_DE_or_additional_multiply_entries_excluded=False,
        reached_instruction_count=len(incoming), unreached_instruction_PCs=sorted(by_PC.keys() - incoming.keys()),
        unregistered_successor_edges=sorted(unregistered_successors),
        H_counts=dict(counts), HL_read_sites=sites,
        excluded_HL_read_positions=sum(row['excludes_C500'] for row in sites),
        transfer_controls=check_transfer_controls(code),
        original_control_flow_and_H_affecting_operations_required=True,
        own_and_external_self_modification_or_arbitrary_indirect_entries_not_proved=True,
        unregistered_successor_execution_and_reentry_not_proved=True,
        original_table_unused_proved=False, CPU_execution=True,
        CPU_scope='isolated original instructions for transfer controls only',
        assembly_executed=False, native_execution=False)
    (REPORTS / 'PreviewHLPageFlowInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, HL_reads=len(sites), H_counts=dict(counts),
        excluded=result['excluded_HL_read_positions'], unreached=len(result['unreached_instruction_PCs']))))
    return result


if __name__ == '__main__':
    inspect()
