"""Структурная область кодов KARTA для любых координат и двух байтовых порогов.

Документация: ../../../Docs/ClipCases.md#недостижимость-индекса-39-из-неизменённых-кодов-построителя
Документация: ../../../Docs/MapPointOutcodes.md#структурная-область-выходных-кодов
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectZ80 import decoder


ROOT = Path(__file__).resolve().parents[3]
DOMAIN = {0, 1, 2, 4, 5, 6, 8, 9, 10}


def walk(code):
    pending = [(0xD43F, None, 0)]
    seen, exits = set(), set()
    while pending:
        pc, c, delta = item = pending.pop()
        if item in seen:
            continue
        seen.add(item)
        assert len(seen) < 200
        if pc == 0xD475:
            assert c is not None and delta == 2
            exits.add(c)
            continue
        row = code[pc]
        op = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        if match := re.fullmatch(r'LD C,#([0-9A-F]{2})', op):
            c = int(match[1], 16)
        elif match := re.fullmatch(r'SET ([0-7]),C', op):
            assert c is not None
            c |= 1 << int(match[1])
        elif op in ('INC L', 'DEC L'):
            delta += 1 if op == 'INC L' else -1
        elif match := re.fullmatch(r'(?:JP|JR) (?:(M|NZ|NC),)?#([0-9A-F]{4})', op):
            target = int(match[2], 16)
            assert pc < target <= 0xD475
            pending.append((target, c, delta))
            if match[1] is None:
                continue
        else:
            assert op in ('LD A,(HL)', 'AND A') or re.fullmatch(r'CP #[0-9A-F]{2}', op), op
        assert following <= 0xD475
        pending.append((following, c, delta))
    assert exits == DOMAIN
    assert {pc for pc, c, delta in seen} == {pc for pc in code if 0xD43F <= pc <= 0xD475}
    return dict(states=len(seen), point_class_domain=sorted(exits),
                all_conditional_edges_followed=True, coordinate_or_flags_values_not_assumed=True,
                low_address_delta_before_encoder=2)


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 7)
    data = disk[entry['offset']:entry['offset'] + entry['length']]
    flow_data = (reports / 'ControlFlow.json').read_bytes()
    function_data = (reports / 'Functions.json').read_bytes()
    functions = json.loads(function_data)
    fn = next(row for row in functions if row['region'] == 'Map' and row['name'] == 'BuildMapPointOutcodes')
    code = {row['address']: row for group in json.loads(flow_data) if group['name'] == 'Map'
            for row in group['instructions'] if fn['offset'] <= row['offset'] < fn['end_offset']}
    memory = bytearray(65536)
    memory[0xC000:0xC000 + len(data)] = data
    disassembler = decoder(memory)
    for pc, row in code.items():
        raw = bytes.fromhex(row['hex'])
        assert data[row['offset']:row['offset'] + len(raw)] == raw
        decoded = disassembler.disassemble(pc, pc + len(raw), 'h')
        assert len(decoded) == 1 and decoded[0].bytes == raw and decoded[0].operation == row['operation']
    assert [code[pc]['operation'] for pc in sorted(code) if pc < 0xD43F] == [
        'LD HL,#F801', 'XOR A', "EX AF,AF'", 'EXX', 'LD A,(HL)', 'EXX', 'AND #0F',
        'LD B,A', 'ADD A,A', 'ADD A,A', 'ADD A,B', 'LD B,A']
    assert [code[pc]['operation'] for pc in sorted(code) if pc >= 0xD475] == [
        'INC L', 'LD A,C', 'RLCA', 'RLCA', 'RLCA', 'RLCA', 'XOR #F0', 'OR C', 'LD (HL),A',
        "EX AF,AF'", 'OR (HL)', "EX AF,AF'", 'INC L', 'LD A,L', 'INC L', 'CP B',
        'JP NZ,#D43F', "EX AF,AF'", 'RET']
    assert [pc for pc, row in code.items() if row['operation'].startswith('LD (')] == [0xD47E]
    result = walk(code)
    # Проверка отказа при двух противоречивых признаках оси и при неверном исходном C.
    for pc, operation in ((0xD455, 'JP #D458'), (0xD43F, 'LD C,#03')):
        changed = dict(code)
        changed[pc] = dict(code[pc], operation=operation)
        try:
            walk(changed)
        except AssertionError:
            pass
        else:
            raise AssertionError(('negative_control_accepted', hex(pc)))
    encoded = {}
    for c in sorted(DOMAIN):
        a = c
        for _ in range(4):
            a = ((a << 1) | (a >> 7)) & 255
        encoded[c] = (a ^ 0xF0) | c
        assert encoded[c] == ((c ^ 15) << 4) | c
    indices = set()
    for first in encoded.values():
        for second in encoded.values():
            if first == 0xF0:
                first_after, second_after = second, first
            else:
                first_after, second_after = first, second
            indices.add(((~first_after) & 0xF0) | (second_after & 15))
    assert len(indices) == 73 and 0x39 not in indices and 0xC3 not in encoded.values()
    # Проверка циклического шага L, число ноль даёт 256 итераций без исключений для области C.
    iterations = {}
    for count in range(16):
        current = 1
        target = 5 * count
        for step in range(1, 257):
            compared = (current + 4) & 255
            current = (current + 5) & 255
            if compared == target:
                break
        else:
            raise AssertionError(('loop_not_closed', count))
        assert step == (count or 256)
        iterations[count] = step
    table_path = 'Tools/Disasm/Reports/MapClipTablePagesVerification.json'
    table_data = (ROOT / table_path).read_bytes()
    table = json.loads(table_data)
    assert table['passed'] and table['effective_indices'] == sorted(indices)
    assert table['producer_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/CheckMapClipTablePages.py').read_bytes()).hexdigest()
    for path, digest in table['dependencies_sha256'].items():
        assert sha256((ROOT / path).read_bytes()).hexdigest() == digest, path
    report = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_data).hexdigest(),
        functions_sha256=sha256(function_data).hexdigest(),
        source=fn['path'], source_sha256=sha256((ROOT / fn['path']).read_bytes()).hexdigest(),
        instruction_decoder_sha256=sha256((ROOT / 'Tools/Disasm/InspectZ80.py').read_bytes()).hexdigest(),
        original_instructions_redecoded=len(code), per_point_CFG=result,
        encoded_byte_domain=sorted(encoded.values()), class_to_encoded_byte=encoded,
        mutable_CP_operand_addresses=[0xD44D, 0xD468], both_threshold_bytes_unrestricted=True,
        ordinary_coordinate_words_unrestricted=True, iteration_counts_by_header_low_nibble=iterations,
        zero_count_wrap_preserves_code_domain=True, point_store_page=0xF8,
        point_store_PC=0xD47E, point_writes_do_not_overlap_function_code=True,
        normal_dispatch_indices=sorted(indices), index_39_excluded_from_unchanged_classifier_codes=True,
        table_CPU_proof=table_path, table_CPU_proof_sha256=sha256(table_data).hexdigest(),
        negative_controls_rejected=2,
        conditions=['Исходные инструкции и цели переходов, изменяться могут только два байта порогов CP.',
                    'Нормальный вход D430, нет внешней записи, IRQ, NMI или повторного входа.',
                    'В диспетчер переданы неизменённые кодовые байты, сформированные этим построителем.'],
        all_other_code_writers_or_external_dispatch_entries_excluded=False,
        global_SeenFlags_upper_bits_unused_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'MapPointOutcodeDomainInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Построитель KARTA: девять кодов, 73 индекса, #39 исключён при неизменённых выходных кодах.')
    return report


if __name__ == '__main__':
    inspect()
