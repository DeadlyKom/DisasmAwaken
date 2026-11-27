"""Поток влияния битов 6..1 Flags после исходных проверок и объединений.

Документация: ../../../Docs/PreviewQueue.md#временные-флаги-cpu-после-чтения-flags
"""
from hashlib import sha256
import json
from pathlib import Path
import re
import inspect as python_inspect

from CheckMusic import Simulator, get_registers
from skoolkit.simutils import F, PC

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'
CONDITION_MASKS = {'Z': 64, 'NZ': 64, 'M': 128, 'P': 128,
                   'C': 1, 'NC': 1, 'PE': 4, 'PO': 4}
BRANCH = re.compile(r'(JP|JR|CALL) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})')


def walk(code, entry, *, A_tainted, F_tainted, allowed_transport=()):
    pending = [(entry, A_tainted, F_tainted)]
    seen, erased, transports = set(), set(), set()
    while pending:
        state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        assert len(seen) < 1000
        pc, a, f = state
        if not a and not f:
            erased.add(pc)
            continue
        row = code[pc]
        op = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        if branch := BRANCH.fullmatch(op):
            kind, condition, target = branch.groups()
            assert condition is None or not f & CONDITION_MASKS[condition], ('tainted_condition', pc, op)
            # В рассматриваемых префиксах CALL достигает уничтожения влияния до своего RET.
            pending.append((int(target, 16), a, f))
            if condition:
                pending.append((following, a, f))
            continue
        if op.startswith('LD '):
            destination, source = op[3:].split(',', 1)
            assert op not in ('LD A,I', 'LD A,R')
            if source == 'A' and a:
                if pc in allowed_transport:
                    assert op == 'LD (HL),A'
                    transports.add(pc)
                else:
                    assert destination == 'A', ('tainted_data_escape', pc, op)
            elif destination == 'A':
                a = False
            assert source not in ('AF', "AF'") and destination not in ('AF', "AF'")
        elif op.startswith(('RES ', 'SET ')):
            assert not a or not op.endswith(',A')
        elif op in ('SRA A', 'SRA L', 'SBC HL,BC', 'SBC HL,DE', 'AND #3F',
                    'ADD A,#40', 'SUB B'):
            # Эти исходные операции задают все зависимые разряды F, C до них не помечен.
            assert not f & 1
            assert not a or op.startswith('SBC HL,'), ('tainted_arithmetic', pc, op)
            f = 0
        else:
            raise AssertionError(('unsupported_before_erasure', pc, op, a, f))
        pending.append((following, a, f))
    assert erased
    return dict(entry=entry, states=len(seen), erasure_frontier=sorted(erased),
                transport_store_PCs=sorted(transports))


def inspect():
    raw = (REPORTS / 'PreviewFlagAccessesInspection.json').read_bytes()
    evidence = json.loads(raw)
    assert evidence['passed']
    assert evidence['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewFlagAccesses.py').read_bytes()).hexdigest()
    for filename, digest in evidence['input_sha256'].items():
        assert sha256((REPORTS / filename).read_bytes()).hexdigest() == digest
    for filename, digest in evidence['source_sha256'].items():
        assert sha256((ROOT / filename).read_bytes()).hexdigest() == digest
    assert sha256((ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest() == evidence['original_disk_sha256']
    flow = json.loads((REPORTS / 'ControlFlow.json').read_bytes())
    code = {row['address']: row for group in flow if group['name'] == 'D3D' for row in group['instructions']}
    proofs = []
    # Для BIT (HL) допускается зависимость F.3/F.5 от источника, индексный BIT проверяется отдельно.
    bit_tests = [row['PC'] for row in evidence['compose_indexed_tests']] + [0xEF61]
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entry = next(row for row in manifest['entries'] if row['slot'] == 6)
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    memory = [0] * 65536
    memory[0xC000:0xC000 + entry['length']] = disk[entry['offset']:entry['offset'] + entry['length']]
    cpu = Simulator(memory)
    indexed_cases = 0
    for pc in bit_tests:
        assert code[pc]['operation'] in ('BIT 0,(HL)', 'BIT 0,(IY+#00)')
        indexed = code[pc]['operation'] == 'BIT 0,(IY+#00)'
        if indexed:
            assert code[pc]['hex'].lower() == 'fdcb0046'
            for value in range(256):
                for carry in (0, 1):
                    memory[0xCEFA] = value
                    cpu.registers[:] = get_registers(dict(PC=pc, IY=0xCEFA, AF=0x5A00 | carry), None, False)
                    cpu.run()
                    expected = 0x10 | (0xCE & 0x28) | carry | (0 if value & 1 else 0x44)
                    assert cpu.registers[F] == expected and cpu.registers[PC] == pc + 4
                    indexed_cases += 1
        proof = walk(code, pc + len(bytes.fromhex(code[pc]['hex'])), A_tainted=False,
                     F_tainted=0 if indexed else 0x28)
        proofs.append(dict(kind='bit0', reader_PC=pc, **proof))
    # После OR зависят A, F.Z, F.P/V и F.3/F.5, но не перенос и не знак при сохранённом бите 7.
    for pc in (0xEE3B, 0xEE69, 0xED48):
        assert code[pc]['operation'] in ('OR (IX+#01)', 'OR (IY+#01)', 'OR (HL)')
        proof = walk(code, pc + len(bytes.fromhex(code[pc]['hex'])), A_tainted=True,
                     F_tainted=0x6C, allowed_transport=(0xED49,) if pc == 0xED48 else ())
        proofs.append(dict(kind='OR', reader_PC=pc, **proof))
    # Контроли подменяют только копию графа, исходники игры и физические байты не меняются.
    changed = dict(code)
    changed[0xEE3E] = dict(code[0xEE3E], operation='JP Z,#EE4F')
    try:
        walk(changed, 0xEE3E, A_tainted=True, F_tainted=0x6C)
    except AssertionError as error:
        assert error.args[0][0] == 'tainted_condition'
    else:
        raise AssertionError('Пропущена зависимая проверка Z')
    changed = dict(code)
    changed[0xEE93] = dict(code[0xEE93], operation='LD L,A')
    try:
        walk(changed, 0xEE3E, A_tainted=True, F_tainted=0x6C)
    except AssertionError as error:
        assert error.args[0][0] == 'tainted_data_escape'
    else:
        raise AssertionError('Пропущен перенос зависимого A в указатель')
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        input_report_sha256=sha256(raw).hexdigest(), original_disk_sha256=evidence['original_disk_sha256'],
        inspected_low_source_bits=[6, 5, 4, 3, 2, 1], preserved_semantic_bits=[7, 0],
        proofs=proofs, bit0_paths=len(bit_tests), OR_paths=3, negative_controls_rejected=2,
        indexed_BIT_single_instruction_CPU_cases=indexed_cases,
        indexed_BIT_F35_from_pointer_high_in_model=True,
        simulator_sha256=sha256(Path(python_inspect.getfile(Simulator)).read_bytes()).hexdigest(),
        register_initializer_sha256=sha256(Path(python_inspect.getfile(get_registers)).read_bytes()).hexdigest(),
        branch_conditions_never_read_tainted_F=True, full_byte_store_ED49_is_explicit_transport=True,
        original_code_pointer_arguments_and_paired_other_state_required=True,
        IRQ_external_mutation_other_entry_paths_and_all_aliases_proved=False,
        pack_unpack_transport_and_memory_observation_exceptions_not_erased=True,
        global_unused_bits_proved=False, CPU_execution=True,
        CPU_scope='4096 isolated original indexed BIT instructions; continuation influence analysis is static',
        assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (REPORTS / 'PreviewFlagConsumersInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Flags bits 6..1: 9 BIT and 3 OR continuations checked; 2 negative controls rejected')
