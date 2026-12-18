"""Именованные обращения к открытым полям, без сборки и вывода о неиспользуемости.

Документация: ../../../Docs/ConformancePlan.md#именованные-обращения-к-открытым-полям
"""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

from AuditConformance import unresolved_structure_annotations
from VerifySources import structure_symbols
from SourcePresentation import structure_source_lines


ROOT = Path(__file__).resolve().parents[3]
TOKEN = re.compile(r'(?<![\w.])@?([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+)(?![\w.])')
DECLARATION = re.compile(r'\s*([\w.@]+):?\s+(F\w+)\s*\{', re.I)
UNIT_ROLE_GAP = re.compile(r'\b(?:роль|назначение)(?: и единицы)? (?:не установ\w*|неизвест\w*)')
MNEMONICS = set(('ADC ADD AND BIT CALL CCF CP CPD CPDR CPI CPIR CPL DAA DEC DI DJNZ EI '
                 'EX EXX HALT IM IN INC IND INDR INI INIR JP JR LD LDD LDDR LDI LDIR '
                 'NEG NOP OR OTDR OTIR OUT OUTD OUTI POP PUSH RES RET RETI RETN RL RLA '
                 'RLC RLCA RLD RR RRA RRC RRCA RRD RST SBC SCF SET SLA SLL SRA SRL SUB XOR').split())


def modules_and_lines(text):
    """Лексический контекст MODULE, без интерпретации include и условий ассемблера."""
    modules = []
    for number, line in enumerate(text.splitlines(), 1):
        code, _, comment = line.partition(';')
        declaration = re.fullmatch(r'\s*module\s+(\w+)\s*', code, re.I)
        if declaration:
            modules.append(declaration[1])
        yield number, code, comment, tuple(modules)
        if re.fullmatch(r'\s*endmodule\s*', code, re.I) and modules:
            modules.pop()


def inspect():
    structure_path = ROOT / 'Includes/Structs/Include.inc'
    declarations = list(structure_source_lines(structure_path))
    structure_files = set(path for path, _ in declarations)
    fields = unresolved_structure_annotations(sorted(structure_files))
    paths = sorted(path for directory in ('Source', 'Includes')
                   for path in (ROOT / directory).rglob('*')
                   if path.is_file() and path.suffix.lower() in ('.asm', '.inc'))
    texts = {path: path.read_text(encoding='utf-8') for path in paths}
    functions = json.loads((ROOT / 'Tools/Disasm/Reports/Functions.json').read_bytes())
    owners = defaultdict(list)
    for function in functions:
        owners[function['path']].append({key: function[key] for key in ('region', 'name', 'address')})

    # Поиск вложенных типов, неизвестное поле остаётся тем же полем при включении в другую структуру.
    parents = defaultdict(list)
    current = None
    for _, line in declarations:
        code = line.partition(';')[0].strip()
        if match := re.fullmatch(r'struct\s+(\w+)', code, re.I):
            current = match[1]
        elif code.lower() == 'ends':
            current = None
        elif current and (match := re.fullmatch(r'(\w+)\s+(F\w+)', code)):
            parents[match[2]].append((current, match[1]))

    # Поиск именованных физических экземпляров, их упоминание не считается чтением поля.
    instances = defaultdict(list)
    for path, text in texts.items():
        for number, code, _, modules in modules_and_lines(text):
            if match := DECLARATION.match(code):
                name = match[1].lstrip('@').rstrip(':')
                qualified = '.'.join((*modules, name))
                instances[match[2]].append(dict(name=qualified,
                    path=path.relative_to(ROOT).as_posix(), line=number))

    aliases = defaultdict(set)
    rows = []
    for index, field in enumerate(fields):
        placements = set()

        def place(kind, suffix, ancestry):
            assert kind not in ancestry, 'Циклическое вложение STRUCT'
            placements.add((kind, suffix))
            for parent, member in parents[kind]:
                place(parent, member + '.' + suffix, ancestry | {kind})

        place(field['structure'], field['field'], set())
        named = set()
        physical = []
        for kind, suffix in sorted(placements):
            named.add(kind + '.' + suffix)
            for instance in instances[kind]:
                named.add(instance['name'] + '.' + suffix)
                physical.append(dict(**instance, field_suffix=suffix, instance_type=kind))
        for name in named:
            aliases[name.upper()].add(index)
        rows.append(dict(**field, qualified_names=sorted(named), physical_instance_mentions=physical,
                         instruction_references=[], other_code_references=[], comment_reference_count=0))

    # Проверка конкретного EQU по физическому экземпляру и исходной разметке ACTION.
    variable_path = ROOT / 'Includes/Variables/Include.inc'
    alias_name = 'ActionPanelGaugesState.SpeedWord'
    declarations = []
    for number, code, _, modules in modules_and_lines(texts[variable_path]):
        match = re.fullmatch(r'\s*(\w+)\s+equ\s+#([0-9A-Fa-f]+)\s*', code, re.I)
        if match and '.'.join((*modules, match[1])) == alias_name:
            declarations.append((number, int(match[2], 16)))
    assert len(declarations) == 1, 'Нет единственного исходного EQU SpeedWord'
    alias_line, alias_address = declarations[0]
    physical_path = 'Source/Action/Data/PanelSignedWord.asm'
    physical_name = 'ActionPanelSignedWord.Value'
    physical_instances = [item for item in instances['FPanelSignedWord']
                          if item['name'] == physical_name and item['path'] == physical_path]
    assert len(physical_instances) == 1, 'Не подтверждён физический экземпляр скорости'
    map_path = ROOT / 'Tools/Disasm/Reports/SourceMap.json'
    allocations = [item for item in json.loads(map_path.read_bytes()) if item['path'] == physical_path]
    assert len(allocations) == 1
    allocation = allocations[0]
    symbols = structure_symbols()
    assert symbols['FPANELSIGNEDWORD'] == allocation['length'] == 2
    assert allocation['slot'] == 17 and allocation['kind'] == 'typed_data'
    assert alias_address == allocation['origin'] + symbols['FPANELSIGNEDWORD.VALUE'] == 0xA78F
    physical_text = texts[ROOT / physical_path]
    assert re.search(r'assert\s+\$\s*==\s*#A78F\b', physical_text, re.I)
    assert re.search(r'assert\s+\$\s*==\s*#A791\b', physical_text, re.I)
    assert re.search(r'assert\s+SpeedWord\s*==\s*@?ActionPanelSignedWord\.Value\.Value\b',
                     texts[variable_path], re.I)
    targets = [index for index, row in enumerate(rows)
               if (row['structure'], row['field']) == ('FPanelSignedWord', 'Value')]
    assert len(targets) <= 1
    # Привязка EQU сохраняется и после закрытия аннотации, но закрытое поле не возвращается в остаток.
    if targets:
        target = targets[0]
        rows[target]['qualified_names'] = sorted([*rows[target]['qualified_names'], alias_name])
        aliases[alias_name.upper()].add(target)
    verified_equ_aliases = [dict(name=alias_name, address=alias_address,
        declaration_path=variable_path.relative_to(ROOT).as_posix(), declaration_line=alias_line,
        physical_field=physical_name + '.Value', structure='FPanelSignedWord', field='Value',
        allocation=allocation, scope='original_ACTION_memory_layout',
        field_in_current_open_remainder=bool(targets),
        source_map_sha256=sha256(map_path.read_bytes()).hexdigest(),
        physical_source_sha256=sha256((ROOT / physical_path).read_bytes()).hexdigest())]

    def referenced(text, modules):
        found = set()
        for match in TOKEN.finditer(text):
            parts = match[1].split('.')
            for size in range(2, len(parts) + 1):
                name = '.'.join(parts[:size])
                for depth in range(len(modules) + 1):
                    qualified = '.'.join((*modules[:depth], name)).upper()
                    found.update(aliases.get(qualified, ()))
        return found

    # Разделение операндов Z80, прочего исходного текста и комментариев, без адресной интерпретации.
    for path, text in texts.items():
        relative = path.relative_to(ROOT).as_posix()
        if path in structure_files:
            continue
        for number, code, comment, modules in modules_and_lines(text):
            instruction = re.sub(r'^\s*(?:[\w.@]+:\s*|\.[A-Za-z_]\w*\s+)', '', code).strip()
            mnemonic = instruction.split(None, 1)[0].upper() if instruction else ''
            category = 'instruction_references' if mnemonic in MNEMONICS else 'other_code_references'
            for index in referenced(code, modules):
                rows[index][category].append(dict(path=relative, line=number, code=instruction,
                                                 registered_functions=owners.get(relative, [])))
            for index in referenced(comment, modules):
                rows[index]['comment_reference_count'] += 1

    assert len(rows) == len(fields) and len({(row['structure'], row['field']) for row in rows}) == len(rows)
    # Разделение упоминания единиц и одновременно неустановленной роли поля.
    # Это лексическая диагностика, согласованные внутренние единицы сами по себе
    # не доказывают назначение поля и не разрешают автоматически закрывать его.
    unit_annotations = []
    for row in rows:
        comment = row['comment'].lower()
        if 'единиц' not in comment:
            continue
        role_gap = bool(UNIT_ROLE_GAP.search(comment))
        unit_annotations.append(dict(structure=row['structure'], field=row['field'],
            path=row['path'], line=row['line'], comment=row['comment'],
            also_has_unresolved_role_annotation=role_gap,
            semantic_closure_proved=False))
    return dict(method='lexical_named_field_reference_inventory', open_fields=len(rows),
        scanned_files=len(paths), structure_source_sha256=sha256(structure_path.read_bytes()).hexdigest(),
        structure_include_sources={path.relative_to(ROOT).as_posix(): sha256(path.read_bytes()).hexdigest()
                                   for path in sorted(structure_files)},
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        source_set_sha256=sha256(b''.join(path.relative_to(ROOT).as_posix().encode('utf-8')+b'\0'+
            sha256(path.read_bytes()).digest() for path in paths)).hexdigest(),
        function_registry_sha256=sha256((ROOT/'Tools/Disasm/Reports/Functions.json').read_bytes()).hexdigest(),
        fields_with_named_instruction_references=sum(bool(row['instruction_references']) for row in rows),
        fields_without_named_instruction_references=sum(not row['instruction_references'] for row in rows),
        named_instruction_references=sum(len(row['instruction_references']) for row in rows),
        fields=rows, numeric_indexed_indirect_block_stack_and_generated_accesses_resolved=False,
        unit_annotation_review=dict(fields=unit_annotations,
            mentions_units=len(unit_annotations),
            also_mentions_unresolved_role=sum(row['also_has_unresolved_role_annotation'] for row in unit_annotations),
            without_explicit_role_gap=sum(not row['also_has_unresolved_role_annotation'] for row in unit_annotations),
            lexical_classification_only=True,automatic_field_closure_performed=False),
        include_configuration_and_physical_banks_resolved=False,
        verified_equ_aliases=verified_equ_aliases,
        EQU_and_macro_aliases_exhaustively_expanded=False, operand_reference_is_not_memory_access_proof=True,
        registered_function_name_is_not_reference_reachability_proof=True,
        missing_named_references_prove_unused=False, semantic_field_roles_proved=False,
        assembly_executed=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/OpenFieldReferencesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: value for key, value in result.items() if key != 'fields'}))
