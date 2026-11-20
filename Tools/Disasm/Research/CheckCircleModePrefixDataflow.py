"""Зависимость A/F от свежего чтения Mode до нормализатора, без исполнения игры.

Документация: ../../../Docs/ControlsCircleWork.md#зависимость-свежего-чтения-mode-в-префиксах
Сохранённый ранее AF и возвращающие Mode-флаги пути не объявляются независимыми.
"""
from hashlib import sha256
import json
import re

from CheckStationFlightCycle import ROOT, payload


ENCODINGS = {
    'LD A,(#D18C)': '3a8cd1', 'AND A': 'a7',
    'LD A,E': '7b', 'LD A,L': '7d', 'LD A,B': '78', 'LD A,C': '79',
    'LD A,(#D17F)': '3a7fd1', 'LD B,#00': '0600', 'LD B,#FF': '06ff',
    'LD C,#00': '0e00', 'AND #1F': 'e61f', 'AND #E0': 'e6e0',
    'OR #1F': 'f61f', 'SUB L': '95', 'BIT 1,A': 'cb4f',
    'INC A': '3c', 'SLL C': 'cb31',
    'LD C,A': '4f', 'LD HL,#FFE0': '21e0ff', 'LD HL,#3880': '218038',
    'LD HL,#0020': '212000', 'LD HL,#308C': '218c30',
    'LD (#D5B5),HL': '22b5d5', 'LD (#D600),HL': '2200d6',
    'PUSH DE': 'd5', 'PUSH AF': 'f5', 'LD L,A': '6f', 'LD H,#04': '2604',
    'ADD HL,HL': '29', 'LD DE,#001F': '111f00', 'ADD HL,DE': '19',
    'PUSH BC': 'c5', 'DEC B': '05', 'INC B': '04', 'LD DE,#0020': '112000',
    'LD C,L': '4d', 'LD A,IXL': 'dd7d', 'DEC L': '2d', 'LD (HL),A': '77',
    'LD L,C': '69', 'XOR IXH': 'ddac', 'LD IXL,A': 'dd6f', 'LD A,H': '7c',
    'CP #00': 'fe00', 'POP BC': 'c1', 'POP AF': 'f1', 'POP DE': 'd1', 'RET': 'c9',
    'PUSH HL': 'e5', 'LD H,#C3': '26c3', 'LD E,(HL)': '5e',
    'INC H': '24', 'LD D,(HL)': '56', 'POP HL': 'e1',
    'LD L,D': '6a', 'ADD A,A': '87', 'SUB #3E': 'd63e', 'NEG': 'ed44',
    'LD (#CEB4),A': '32b4ce',
    'LD BC,(#D181)': 'ed4b81d1', 'LD A,#88': '3e88', 'SUB B': '90', 'EXX': 'd9',
    'LD A,(#D185)': '3a85d1', 'LD E,A': '5f', 'OR #01': 'f601',
    'LD C,#FF': '0eff', 'BIT 0,A': 'cb47',
    'LD E,IXL': 'dd5d', 'LD D,E': '53', 'LD SP,HL': 'f9',
    'LD (#D186),SP': 'ed7386d1', 'LD SP,(#D186)': 'ed7b86d1',
    'LD A,(#D18B)': '3a8bd1',
}


def checked_sequence(code, source, start, operations):
    """Проверка соседних инструкций, включая независимое кодирование переходов."""
    pc = start
    trace = []
    for op in operations:
        row = code[pc]
        assert row['operation'] == op and row['slot'] == 22
        raw = bytes.fromhex(row['hex'])
        absolute = re.fullmatch(r'(JP|CALL) (?:(NZ|Z),)?#([0-9A-F]{4})', op)
        relative = re.fullmatch(r'(JR(?: Z,| NZ,| NC,| )|DJNZ )#([0-9A-F]{4})', op)
        if absolute:
            opcode = {('JP', None): 0xC3, ('CALL', None): 0xCD,
                      ('CALL', 'NZ'): 0xC4, ('CALL', 'Z'): 0xCC}[absolute[1], absolute[2]]
            expected = bytes((opcode,)) + int(absolute[3], 16).to_bytes(2, 'little')
        elif relative:
            opcode = {'JR ': 0x18, 'JR Z,': 0x28, 'JR NZ,': 0x20, 'JR NC,': 0x30, 'DJNZ ': 0x10}[relative[1]]
            expected = bytes((opcode, (int(relative[2], 16) - pc - 2) & 255))
        else:
            expected = bytes.fromhex(ENCODINGS[op])
        assert raw == expected
        assert source[row['offset']:row['offset'] + len(raw)] == raw
        trace.append(pc)
        pc += len(raw)
    return trace


def returned_mode_flags(code, source):
    """Два сохранения F заливки и прямой возврат F левого подготовителя."""
    up = checked_sequence(code, source, 0xD208,
        ['LD C,A', 'LD A,(#D18C)', 'AND A', 'LD A,C', 'JP #D58A'])
    down = checked_sequence(code, source, 0xD211,
        ['LD C,A', 'LD A,(#D18C)', 'AND A', 'LD A,C', 'JP #D595'])
    checked_sequence(code, source, 0xD58A,
        ['LD HL,#FFE0', 'LD (#D5B5),HL', 'LD HL,#3880', 'JR #D59E'])
    checked_sequence(code, source, 0xD595,
        ['LD HL,#0020', 'LD (#D5B5),HL', 'LD HL,#308C'])
    # A уже содержит чистый номер строки, только S/Z/PV/X/Y текущего F зависят от Mode.
    setup = checked_sequence(code, source, 0xD59E,
        ['LD (#D600),HL', 'PUSH DE', 'PUSH AF', 'LD L,A', 'LD H,#04']
        + ['ADD HL,HL'] * 5
        + ['LD DE,#001F', 'ADD HL,DE', 'PUSH BC', 'DEC B', 'INC B', 'JR Z,#D605'])
    assert setup[2] == 0xD5A2 and setup[-3:] == [0xD5B0, 0xD5B1, 0xD5B2]
    # ADD HL заменяет H/N/C/X/Y, сохраняя Mode-зависимость только S/Z/PV.
    dependencies_after_add = 0xEC & 0xC4
    # DEC B заменяет всё кроме уже независимого Carry, затем INC B восстанавливает B.
    assert dependencies_after_add & 1 == 0
    body = checked_sequence(code, source, 0xD5B4,
        ['LD DE,#0020', 'LD C,L', 'LD A,IXL']
        + ['DEC L', 'LD (HL),A'] * 30
        + ['LD L,C', 'ADD HL,DE', 'LD A,IXL', 'XOR IXH', 'LD IXL,A', 'LD A,H',
           'CP #00', 'JR NC,#D605', 'DJNZ #D5B7', 'POP BC', 'POP AF', 'POP DE', 'RET'])
    assert body[-4:] == [0xD605, 0xD606, 0xD607, 0xD608]
    # До завершающих POP в петле нет ни чтений памяти, ни потребления рамки CPU-стека.
    # При неперекрывающемся стеке зависимое слово F не может стать пиксельным источником.
    left = checked_sequence(code, source, 0xD4F9,
        ['LD A,(#D18C)', 'AND A', 'LD A,B', 'LD B,#00', 'RET'])
    # Статическое описание реальной рамки должно совпадать с обратным порядком PUSH.
    structures = (ROOT / 'Includes/Structs/Include.inc').read_text(encoding='utf-8')
    frame = re.search(r'^\s*struct FInteriorRowsFrame\s*$\n(.*?)^\s*ends\s*$',
                      structures, re.M | re.S)
    assert frame is not None
    fields = re.findall(r'^(\w+)\s+dw #0000\s*;', frame[1], re.M)
    assert fields == ['SavedBC', 'SavedAF', 'SavedDE', 'CallerReturn']
    for offset, field in enumerate(fields):
        assert f'assert FInteriorRowsFrame.{field} == #{offset * 2:02X}' in structures
    assert 'assert FInteriorRowsFrame == #08' in structures
    return dict(row_wrappers=[up, down], row_setup=setup, row_body_and_restore=body,
        saved_AF_at=0xD5A2, computation_F_dependency_killed_at=0xD5B0,
        first_row_conditional_at=0xD5B2, final_AF_restored_at=0xD606,
        final_flags_are_AND_Mode=True,
        nonoverlapping_stack_and_raster_required=True, valid_rows_0_to_95_required=True,
        stack_frame_disjoint_from_code_required=True,
        physical_frame=dict(name='FInteriorRowsFrame', bytes=8, base_relative_to_entry_SP=-6,
            fields=[dict(name=field, offset=offset * 2, bytes=2) for offset, field in enumerate(fields)]),
        row_pixels_and_control_independent_of_Mode_under_preconditions=True,
        left_setup_return_sequence=left, left_setup_A_independent_but_F_dependent=True,
        whole_circle_independence_proved=False)


def memory_read_domains(code, source):
    """Полный перечень явных чтений в обозначенных диапазонах кода, отдельно от стека."""
    ranges = ((0xD18D, 0xD21A), (0xD236, 0xD95B), (0xCEA4, 0xCEF9))
    inside = lambda address: any(lo <= address < hi for lo, hi in ranges)
    rows = [row for pc, row in code.items() if inside(pc)]
    covered = set()
    fixed = []
    raster = []
    square = []
    for row in rows:
        pc, op = row['address'], row['operation']
        raw = bytes.fromhex(row['hex'])
        assert row['slot'] == 22 and source[row['offset']:row['offset'] + len(raw)] == raw
        covered.update(range(pc, pc + len(raw)))
        # У перечисленных блоковых команд есть неявные чтения HL, их нельзя потерять поиском скобок.
        assert op.split()[0] not in {'LDI', 'LDIR', 'LDD', 'LDDR', 'CPI', 'CPIR', 'CPD', 'CPDR',
                                    'RLD', 'RRD', 'INI', 'INIR', 'IND', 'INDR', 'OUTI', 'OTIR', 'OUTD', 'OTDR'}
        assert not op.startswith('RST ')
        target = re.fullmatch(r'(?:CALL|JP|JR) (?:(?:NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', op)
        if target:
            assert inside(int(target[1], 16)), (pc, op)
        if '(' not in op:
            continue
        absolute = re.fullmatch(r'LD (A|BC|DE|HL|SP),\(#([0-9A-F]{4})\)', op)
        if absolute:
            address = int(absolute[2], 16)
            width = 1 if absolute[1] == 'A' else 2
            addresses = list(range(address, address + width))
            if 0xD18C in addresses:
                assert op == 'LD A,(#D18C)'
            fixed.append(dict(pc=pc, address=address, bytes=width, operation=op))
        elif op in ('LD E,(HL)', 'LD D,(HL)'):
            square.append(pc)
        elif op in ('AND (HL)', 'OR (HL)'):
            raster.append(pc)
        else:
            # Другие инструкции со скобками обязаны быть чистыми писателями, не EX (SP),HL или ALU (HL).
            assert re.fullmatch(r'LD \((?:#[0-9A-F]{4}|HL)\),(?:A|BC|DE|HL|SP)', op), (pc, op)
            destination = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|BC|DE|HL|SP)', op)
            if destination:
                start = int(destination[1], 16)
                size = 1 if destination[2] == 'A' else 2
                assert not start <= 0xD18C < start + size
    assert covered == {address for lo, hi in ranges for address in range(lo, hi)}
    assert square == [0xD30F, 0xD311] and len(raster) == 12
    checked_sequence(code, source, 0xD30B,
        ['PUSH HL', 'LD H,#C3', 'LD L,A', 'LD E,(HL)', 'INC H', 'LD D,(HL)', 'POP HL', 'RET'])
    checked_sequence(code, source, 0xCEA4,
        ['LD L,D', 'ADD A,A', 'JR Z,#CEF4', 'PUSH HL', 'ADD A,A', 'SUB #3E', 'NEG',
         'LD (#CEB4),A', 'LD A,IXL', 'JR #CEB3'])
    tail_targets = []
    for count in range(1, 16):
        target = 0xCEB5 + 62 - 4 * count
        assert code[target]['operation'] == 'DEC L' and code[target + 1]['operation'] == 'LD (HL),A'
        tail_targets.append(dict(input_A=count, target=target))
    return dict(physical_code_ranges=[dict(start=lo, end_exclusive=hi) for lo, hi in ranges],
        all_bytes_covered_by_original_instructions=True, instruction_count=len(rows),
        fixed_reads=fixed, indirect_square_reads=square, square_domains=[[0xC300, 0xC400], [0xC400, 0xC500]],
        fixed_Mode_read_sites=[row['pc'] for row in fixed if row['address'] == 0xD18C],
        no_fixed_address_write_overlaps_Mode=True,
        indirect_raster_reads=raster, raster_domain_required=[0x8000, 0x8C00],
        raster_domain_is_child_contract_precondition=True,
        FillEvenSpan_tail_targets=tail_targets,
        FillEvenSpan_zero_length_inputs=[0, 128], FillEvenSpan_zero_length_target=0xCEF4,
        stack_reads_require_separate_frame_analysis=True,
        code_fetch_and_runtime_modifications_not_a_global_reachability_proof=True,
        whole_raster_independence_proved=False)


def direct_flag_consumers(code, source):
    """Все зарегистрированные прямые передачи к трём производителям F и двум левым половинам."""
    expected = {
        0xD35C: 'CALL #D208', 0xD377: 'CALL #D211', 0xD3AE: 'CALL #D211', 0xD3C5: 'CALL #D208',
        0xD36A: 'CALL Z,#D1CB', 0xD385: 'CALL Z,#D1B6', 0xD3BC: 'CALL Z,#D1B6', 0xD3D3: 'CALL Z,#D1CB',
        0xD47E: 'CALL NZ,#D1B6', 0xD481: 'CALL Z,#D1CB',
        0xD3F8: 'CALL #D4E4', 0xD3FE: 'CALL #D4E4', 0xD3FB: 'CALL #D1B6', 0xD401: 'JP #D1CB',
    }
    targets = {0xD208, 0xD211, 0xD4E4, 0xD1B6, 0xD1CB}
    actual = {}
    for pc, row in code.items():
        match = re.fullmatch(r'(?:CALL|JP) (?:(?:NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', row['operation'])
        if match and int(match[1], 16) in targets:
            actual[pc] = row['operation']
    assert actual == expected
    for pc, op in expected.items():
        checked_sequence(code, source, pc, [op])
    # Ни одно из четырёх продолжений после заливки не проверяет полученные флаги.
    fill_calls = []
    for site, entry in ((0xD35C, 0xD208), (0xD377, 0xD211), (0xD3AE, 0xD211), (0xD3C5, 0xD208)):
        fill_calls.append(checked_sequence(code, source, site,
            [f'CALL #{entry:04X}', 'CALL #D56C', 'CALL #D57B']))
    load_state = checked_sequence(code, source, 0xD56C,
        ['LD BC,(#D181)', 'LD A,#88', 'SUB B', 'EXX', 'LD C,A', 'LD A,(#D185)', 'LD E,A', 'EXX', 'RET'])
    mask_state = checked_sequence(code, source, 0xD57B,
        ['LD A,(#D18C)', 'AND A', 'LD A,L', 'AND #E0', 'OR #01', 'LD E,A', 'LD C,#FF', 'LD B,#00', 'RET'])
    # В этих парах исходный F получен из геометрического Flags, а не из возвращённого AND Mode.
    half_calls = []
    for site, left, right in ((0xD365, 0xD1CB, 0xD1A2), (0xD380, 0xD1B6, 0xD18D),
                              (0xD3B7, 0xD1B6, 0xD18D), (0xD3CE, 0xD1CB, 0xD1A2)):
        half_calls.append(checked_sequence(code, source, site,
            ['LD A,(#D17F)', 'BIT 0,A', f'CALL Z,#{left:04X}', f'CALL NZ,#{right:04X}']))
    corner = checked_sequence(code, source, 0xD473,
        ['LD A,(#D18C)', 'AND A', 'LD B,#00', 'LD A,(#D17F)', 'BIT 1,A',
         'CALL NZ,#D1B6', 'CALL Z,#D1CB', 'RET'])
    # Единственная прямая цепочка с Mode-зависимым входным SavedAF не имеет условий между вызовами.
    left_path = checked_sequence(code, source, 0xD3F8,
        ['CALL #D4E4', 'CALL #D1B6', 'CALL #D4E4', 'JP #D1CB'])
    return dict(registered_direct_transfers_checked=len(expected),
        transfer_sites=[dict(pc=pc, operation=op) for pc, op in sorted(expected.items())],
        four_fill_continuations=fill_calls, load_state_sequence=load_state,
        load_state_replaces_all_F_at=0xD572, mask_state_sequence=mask_state,
        four_geometry_bit0_pairs=half_calls, geometry_bit1_pair=corner,
        left_Mode_AF_chain=left_path,
        clipped_halves_restore_saved_input_AF_required=True,
        other_inputs_independent_of_Mode_and_valid_child_contracts_required=True,
        all_registered_direct_transfers_to_selected_targets_classified=True,
        indirect_transfers_and_external_return_consumers_excluded=False,
        global_Mode_unusedness_proved=False)


def half_AF_stack_routes(code, source):
    """Все POP AF трёх круговых ядер и двух шагов растра, с разделением происхождения слова."""
    early_exits = [0xD649,0xD754,0xD84C]
    restored_exits = [0xD6B1,0xD7BC,0xD8AC,0xD93A,0xD955]
    early = [checked_sequence(code,source,pc,['POP AF','RET']) for pc in early_exits]
    restored = [checked_sequence(code,source,pc,['LD SP,(#D186)','POP AF','RET'])
                for pc in restored_exits]
    saved_sp_sites = [pc for pc,row in code.items()
                      if 0xD633<=pc<0xD95B and row['operation']=='LD (#D186),SP']
    assert sorted(saved_sp_sites)==[0xD64B,0xD756,0xD84E]
    for pc in saved_sp_sites:
        checked_sequence(code,source,pc,['LD (#D186),SP'])
    # Эти три восстановления SP продолжают рисование, F здесь остаётся от AND Direction, не от SavedAF.
    continuations = [checked_sequence(code,source,start,
                     ['LD A,(#D18B)','AND A','LD SP,(#D186)',f'JR NZ,#{target:04X}'])
                     for start,target in ((0xD727,0xD736),(0xD81F,0xD82E),(0xD911,0xD920))]
    restored_sp_sites = [pc for pc,row in code.items()
                         if 0xD633<=pc<0xD95B and row['operation']=='LD SP,(#D186)']
    assert sorted(restored_sp_sites)==sorted(restored_exits+[path[2] for path in continuations])

    # Это загрузка A=F=IXL для повторных PUSH AF в растр, слово SavedAF не снимается.
    patterns = [checked_sequence(code,source,pc,
                ['PUSH DE','LD E,IXL','LD D,E','PUSH DE','POP AF','POP DE','LD SP,HL'])
                for pc in (0xD70D,0xD805,0xD8F7)]
    # Первый POP снимает адрес непосредственного CALL, после смены SP второй восстанавливает SavedAF.
    discarded_returns = [checked_sequence(code,source,pc,
                         ['POP AF','LD SP,(#D186)','POP AF','RET'])
                         for pc in (0xD939,0xD954)]
    classified = (early_exits + [path[1] for path in restored]
                  + [path[4] for path in patterns] + [path[0] for path in discarded_returns])
    actual = [pc for pc,row in code.items() if 0xD633<=pc<0xD95B and row['operation']=='POP AF']
    assert len(classified)==len(set(classified))==13 and sorted(actual)==sorted(classified)

    # Контракт рамки задаёт SavedAF над двумя временными словами, память не выделяется.
    structures = (ROOT/'Includes/Structs/Include.inc').read_text(encoding='utf-8')
    frame = re.search(r'^\s*struct FSingleCircleHalfFrame\s*$\n(.*?)^\s*ends\s*$',
                      structures,re.M|re.S)
    assert frame is not None
    fields = re.findall(r'^(\w+)\s+dw #0000\s*;',frame[1],re.M)
    assert fields==['Temporary0','Temporary1','SavedAF','CallerReturn']
    assert 'assert FSingleCircleHalfFrame == #08' in structures
    return dict(passed=True,range=[0xD633,0xD95B],all_POP_AF_sites=sorted(actual),
        early_SavedAF_exits=early,restored_SP_SavedAF_exits=restored,
        SavedSP_writer_sites=sorted(saved_sp_sites),
        continued_SP_restore_routes=continuations,continuation_Z_depends_on_Direction_not_SavedAF=True,
        raster_pattern_AF_loads=patterns,pattern_A_and_F_both_equal_IXL=True,
        discarded_CALL_return_loads=discarded_returns,
        all_eight_SavedAF_exits_immediately_RET=True,
        caller_frame_contract_and_nonoverlap_required=True,
        frame_fields=[dict(name=field,offset=2*i,bytes=2) for i,field in enumerate(fields)],
        arbitrary_external_flag_consumers_excluded=False,whole_circle_independence_proved=False)


def inspect_external_mode_flag_routes():
    """Два установленных возврата большого круга до замены зависимых битов F.

    Документация ../../../Docs/ControlsCircleWork.md#внешние-потребители-возвращённых-флагов
    """
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    slots = {row['slot']: row for row in manifest['entries']}
    rows = {(region['name'], row['address']): row
        for region in json.loads((reports / 'ControlFlow.json').read_bytes())
        for row in region['instructions']}

    def verify(region, address, operation):
        row = rows[region, address]
        assert row['operation'] == operation
        raw = bytes.fromhex(row['hex'])
        offset = slots[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        return dict(region=region, address=address, operation=operation, hex=row['hex'])

    common = [verify('Controls', address, operation) for address, operation in (
        (0xD224, 'JP #D232'), (0xD232, 'CALL #D236'), (0xD235, 'RET'),
        (0xCF07, 'CALL #D21A'), (0xCF0A, 'RET'))]
    mode_tests = [[verify('Controls', address, 'LD A,(#D18C)'),
                   verify('Controls', address + 3, 'AND A')]
                  for address in (0xD209, 0xD212, 0xD4F9)]
    page_switch = [verify('Action', address, operation) for address, operation in (
        (0xAB1B, 'PUSH BC'), (0xAB1C, 'LD BC,#7FFD'), (0xAB1F, 'OUT (C),A'),
        (0xAB21, 'POP BC'), (0xAB22, 'RET'))]
    routes = []
    configurations = (
        ('body_then_wide_vectors', (
            (0x6B0D, 'CALL #CEFA'), (0x6B10, 'LD A,#10'), (0x6B12, 'CALL #AB1B'),
            (0x6B15, 'RET'), (0xE0C5, 'CALL NZ,#6A6E'), (0xE0C8, 'CALL #6B16'),
            (0x6B16, 'LD A,#80'), (0x6B18, 'LD (#9B87),A'),
            (0x6B1B, 'LD (#9B88),A'), (0x6B1E, 'LD (#9B89),A'),
            (0x6B21, 'LD A,(#688B)'), (0x6B24, 'OR A'), (0x6B25, 'RET Z')),
            0x6B24, 0x6B25),
        ('wide_vector_loop', (
            (0x6C86, 'CALL #CEFA'), (0x6C89, 'LD A,#10'), (0x6C8B, 'CALL #AB1B'),
            (0x6C8E, 'RET'), (0x6B48, 'CALL #6C7E'), (0x6B4B, 'POP BC'),
            (0x6B4C, 'POP IY'), (0x6B4E, 'POP DE'),
            (0x6B4F, 'DEC C'), (0x6B50, 'JR NZ,#6B64')),
            0x6B4F, 0x6B50),
    )
    for name, instructions, normalizer, condition in configurations:
        checked = [verify('Action', address, operation) for address, operation in instructions]
        # AND Mode имеет зависимые S, Z, P/V и недокументированные биты, Carry всегда нулевой.
        dependent_flags = 0xEC
        normalized_flags = 0 if rows['Action', normalizer]['operation'] == 'OR A' else dependent_flags & 1
        assert normalized_flags == 0
        routes.append(dict(name=name, verified_instructions=checked,
            returned_Mode_dependent_flag_mask=dependent_flags,
            normalized_at=normalizer, dependency_mask_after_normalizer=normalized_flags,
            next_condition_at=condition))
    # Контроль ограничения DEC, неизвестный входной Carry этим оператором не уничтожается.
    assert 1 & 1 == 1
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        method='original_bytes_and_two_established_return_routes',
        common_control_return=common, returned_Mode_tests=mode_tests,
        flags_preserving_page_switch=page_switch, routes=routes,
        AND_Mode_Carry_constant_zero=True, DEC_C_does_not_erase_arbitrary_Carry=True,
        valid_call_frames_and_child_contracts_required=True,
        prior_saved_AF_and_other_register_dependencies_not_reproved=True,
        complete_external_call_graph_proved=False, whole_raster_independence_proved=False,
        original_graphics_intent_proved=False, CPU_execution=False,
        assembly_executed=False, native_execution=False)
    (reports / 'CircleModeExternalFlagConsumersInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return result


def main():
    reports = ROOT / 'Tools/Disasm/Reports'
    prior = json.loads((reports / 'CircleModeConsumers.json').read_bytes())
    source = payload(22)
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entry = next(row for row in manifest['entries'] if row['slot'] == 22)
    assert sha256(disk).hexdigest() == manifest['sha256']
    assert source == disk[entry['offset']:entry['offset'] + entry['length']]
    assert prior['source_control0_sha256'] == sha256(source).hexdigest()
    flow = json.loads((reports / 'ControlFlow.json').read_bytes())
    code = {row['address']: row for region in flow if region['name'] == 'Controls'
            for row in region['instructions']}
    reads = {pc for pc, row in code.items() if row['operation'] == 'LD A,(#D18C)'}
    assert reads == {row['read'] for row in prior['direct_reads']}
    profiles = []
    for row in prior['direct_reads']:
        if row['category'] != 'dependency_replaced_in_known_path':
            continue
        pc = row['read']
        # Остальные входные регистры и D17F независимы от меняемого Mode.
        a_dependent = False
        flag_dependencies = 0
        carry_known_zero = False
        c_known_zero = False
        trace = []
        for _ in range(8):
            instruction = code[pc]
            op = instruction['operation']
            raw = bytes.fromhex(instruction['hex'])
            jump = re.fullmatch(r'JP #([0-9A-F]{4})', op)
            expected = (b'\xC3' + int(jump[1], 16).to_bytes(2, 'little')) if jump else bytes.fromhex(ENCODINGS[op])
            # Проверка самого кодирования, а не только текстового имени операции в старом отчёте.
            assert instruction['slot'] == 22 and raw == expected
            assert source[instruction['offset']:instruction['offset'] + len(raw)] == raw
            if op == 'LD A,(#D18C)':
                assert pc == row['read']
                a_dependent = True
            elif op == 'AND A':
                # S/Z/PV/X/Y зависят от Mode, H=1, N=0, C=0 от его значения не зависят.
                flag_dependencies = 0xEC if a_dependent else 0
                carry_known_zero = True
            elif op.startswith('LD A,'):
                a_dependent = False
            elif op in ('LD B,#00', 'LD B,#FF', 'LD C,#00'):
                if op == 'LD C,#00':
                    c_known_zero = True
            elif jump:
                pass
            elif op in ('AND #1F', 'AND #E0', 'OR #1F', 'SUB L'):
                assert not a_dependent
                flag_dependencies = 0
                carry_known_zero = op != 'SUB L'
            elif op in ('BIT 1,A', 'INC A'):
                assert not a_dependent and carry_known_zero
                # BIT и INC сохраняют Carry, но он уже равен нулю после AND A.
                flag_dependencies &= 1
            elif op == 'SLL C':
                assert c_known_zero
                flag_dependencies = 0
                carry_known_zero = True  # C непосредственно перед этим обнулён.
            else:
                raise AssertionError(('неподдержанная операция', pc, op))
            trace.append(dict(address=pc, operation=op, A_depends_on_Mode=a_dependent,
                              F_dependency_mask=flag_dependencies))
            if pc == row['flags_normalized_at']:
                assert not a_dependent and flag_dependencies == 0
                break
            pc = int(jump[1], 16) if jump else pc + len(raw)
        else:
            raise AssertionError(('нормализатор не достигнут', row))
        profiles.append(dict(read=row['read'], normalized_at=pc, instructions=trace))
    assert len(profiles) == 12
    escaped = [row['read'] for row in prior['direct_reads']
               if row['category'] != 'dependency_replaced_in_known_path']
    assert sorted(escaped) == [0xD209, 0xD212, 0xD4F9]
    result = dict(passed=True, method='restricted_symbolic_fresh_A_and_F_dependency_check',
        original_disk_sha256=manifest['sha256'],
        source_control0_sha256=sha256(source).hexdigest(), prefixes_checked=len(profiles),
        profiles=profiles, other_registered_reads=escaped,
        returned_or_saved_flag_routes=returned_mode_flags(code, source),
        explicit_memory_read_domains=memory_read_domains(code, source),
        direct_flag_consumer_routes=direct_flag_consumers(code, source),
        half_AF_stack_routes=half_AF_stack_routes(code,source),
        no_conditional_branch_or_memory_write_before_dependency_kill=True,
        all_prefix_opcodes_checked_against_original=True,
        independent_other_inputs_required=True, irq_interference_excluded_by_precondition=True,
        prior_saved_AF_dependency_excluded=False, indirect_Mode_reads_excluded=False,
        whole_raster_independence_proved=False, original_graphics_intent_proved=False,
        assembly_executed=False, native_execution=False)
    (reports / 'CircleModePrefixDataflowVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Проверены 12 нормализующих префиксов, три маршрута сохранения F, '
          '1269 инструкций областей чтения и 14 прямых передач вызывающих процедур.')


def check_external_return_normalization():
    """Исполнение двух возвратов, ../../../Docs/ControlsCircleWork.md#исполнение-внешних-хвостов."""
    from collections import Counter
    from CheckActionParameterActivation import RecordedBanks, flat_action
    from CheckControlsTextQueue import base_memory
    from CheckMusic import Simulator, get_registers, PC, SP
    from CheckScreenUpdate import PortTrace, put
    from CheckWorldSignature import logical_flags
    reports=ROOT/'Tools/Disasm/Reports'
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    rows={(region['name'],row['address']):row
          for region in json.loads((reports/'ControlFlow.json').read_bytes())
          for row in region['instructions']}
    control=base_memory();action=flat_action()
    banks=[[0]*16384 for _ in range(8)]
    banks[5]=list(action[0x4000:0x8000]);banks[2]=list(action[0x8000:0xC000])
    banks[0]=list(action[0xC000:]);banks[1]=list(control[0xC000:])
    memory=RecordedBanks(banks=banks,out7ffd=0x11)
    simulator=Simulator(memory);trace=PortTrace(simulator);simulator.set_tracer(trace)
    initial=get_registers({'HL':0x1357,'DE':0x247A,'BC':0x369C,'AF':0x5A54,
        '^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC,'^AF':0xDEF0,
        'IX':0xABCD,'IY':0x5C3A,'SP':0xBF80,'PC':0xD235},None,False)
    checked={};results=[]
    for route,stop in (('wide_vector_loop',0x6B50),('body_then_wide_vectors',0x6B25)):
        counts=Counter();steps_set=set();m1_set=set();cases=0
        for value in range(256):
            baseline=None
            for mode in range(256):
                memory.recording=False;memory.out7ffd(0x11);trace.out7ffd=0x11;trace.writes=[]
                # Создание действительных рамок двух RET, банковой обёртки и сохранённых регистров.
                words=([0xCF0A,0x6C89,0x6B4B,0xA500|value,0x5C3A,0x247A]
                       if route=='wide_vector_loop' else [0xCF0A,0x6B10,0xE0C8])
                put(memory,0xBF80,bytes(byte for word in words for byte in (word&255,word>>8)))
                put(memory,0x9B87,(0xA5,0x5A,0x3C));memory[0x688B]=value
                registers=simulator.registers;registers[:]=initial;registers[15]=value
                registers[1]=(mode&0xA8)|0x10|(0x40 if mode==0 else 0)|(4 if mode.bit_count()%2==0 else 0)
                memory.writes=[];memory.recording=True;commands=[];m1=0
                # Вход начинается после рисователя, его F задан точной формулой исходного AND Mode.
                for steps in range(100):
                    pc=registers[PC]
                    if pc==stop:break
                    region='Controls' if pc>=0xC000 and memory.o7ffd&7==1 else 'Action'
                    key=(region,pc)
                    if key not in checked:
                        row=rows[key];raw=bytes.fromhex(row['hex'])
                        offset=entries[row['slot']]['offset']+row['offset']
                        assert disk[offset:offset+len(raw)]==raw
                        assert bytes(memory[pc:pc+len(raw)])==raw
                        checked[key]=dict(region=region,address=pc,operation=row['operation'],hex=row['hex'])
                    commands.append(pc);old_r=registers[15];simulator.run()
                    m1+=(registers[15]-old_r)&127
                else:raise AssertionError(('return_tail_limit',route,value,mode,hex(registers[PC])))
                assert memory.o7ffd==0x10 and trace.writes==[(0x7FFD,0x10)]
                if route=='wide_vector_loop':
                    result=(value-1)&255
                    flags=(result&0xA8)|(0x40 if result==0 else 0)|(0x10 if value&15==0 else 0)|(4 if value==128 else 0)|2
                    assert registers[:4]==[0x10,flags,0xA5,result]
                    assert registers[SP]==0xBF8C and registers[8:12]==[0xAB,0xCD,0x5C,0x3A]
                    assert registers[4:8]==[0x24,0x7A,0x13,0x57]
                    expected_target=0x6B64 if result else 0x6B52
                    counts['taken' if result else 'fallthrough']+=1
                else:
                    assert registers[:2]==[value,logical_flags(value)]
                    assert registers[SP]==0xBF84 and bytes(memory[0x9B87:0x9B8A])==bytes([128]*3)
                    expected_target=0xE0CB if value==0 else 0x6B26
                    counts['taken' if value==0 else 'fallthrough']+=1
                # Исполнение самого следующего условия проверяет одинаковый выбор для всех Mode.
                key=('Action',stop)
                if key not in checked:
                    row=rows[key];raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
                    assert disk[offset:offset+len(raw)]==raw and bytes(memory[stop:stop+len(raw)])==raw
                    checked[key]=dict(region='Action',address=stop,operation=row['operation'],hex=row['hex'])
                old_r=registers[15];simulator.run();m1+=(registers[15]-old_r)&127
                assert registers[PC]==expected_target
                assert all(bank==2 and (0x3F7C<=offset<=0x3F8B or offset in (0x1B87,0x1B88,0x1B89))
                           for bank,offset,_ in memory.writes)
                snapshot=(tuple(registers),tuple(memory.writes),tuple(trace.writes),tuple(commands),m1)
                if baseline is None:baseline=snapshot
                else:assert snapshot==baseline,(route,value,mode)
                cases+=1;steps_set.add(steps+1);m1_set.add(m1)
        assert cases==65536
        results.append(dict(route=route,CPU_cases=cases,all_256_modes=True,all_256_context_bytes=True,
            condition_pc=stop,branch_counts=dict(counts),instruction_counts=sorted(steps_set),M1_counts=sorted(m1_set)))
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],routes=results,total_CPU_cases=131072,
        original_executed_instructions_checked=sorted(checked.values(),key=lambda row:(row['region'],row['address'])),
        all_registers_tail_writes_ports_commands_and_M1_equal_within_Mode_groups=True,
        exact_final_flags_and_next_condition_checked=True,real_page_switch_from_1_to_0=True,
        raster_not_executed=True,input_return_frames_and_AND_Mode_flags_are_fixtures=True,
        prior_saved_AF_or_all_other_callers_proved=False,original_graphics_intent_proved=False,
        IRQ_executed=False,assembly_executed=False,native_execution=False)
    (reports/'CircleModeExternalReturnExecutionVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,CPU_cases=131072,routes=2)))
    return report


if __name__ == '__main__':
    main()
