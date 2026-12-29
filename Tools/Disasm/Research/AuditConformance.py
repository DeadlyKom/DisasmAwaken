"""Аудит текущих включённых исходников, без генерации кода и запуска сборки.

По умолчанию только печатает отчёт. --output сохраняет JSON по относительному пути.
Исторические снимки не участвуют в проверке текущего графа include.
"""

from pathlib import Path, PureWindowsPath
from collections import Counter
import argparse
import ast
import json
import re
import unicodedata
from urllib.parse import unquote

from SourcePresentation import (ASSEMBLY_STRING, BOILERPLATE, GLOBAL_SYMBOL_PREFIX, LAYOUT_ADDRESS_ASSERT, continuity, operation,
                                repeated_layout_assertions, source_comment_lines)
from MapRuntimeProfiles import GUARDS as MAP_ORIGINAL_PROFILE_GUARDS
from Knowledge import FUNCTION_USAGE
from InspectPreviewStackCoverageSummary import inspect as preview_stack_coverage_summary


ROOT = Path(__file__).resolve().parents[3]
ASM_COMMENT_START = re.compile(r'^(?:[^";]|"(?:[^"\\]|\\.)*")*;')
COMMENT_LITERAL = re.compile(
    r'«[^»]*»|“[^”]*”|„[^“]*“|"(?:[^"\\]|\\.)*"|`[^`]*`|https?://[^\s]+|\]\([^)]*\)'
)
COMMENT_COMMA_WITHOUT_SPACE = re.compile(r',(?=[^\s,])')
CONDITION = r'(?:NZ|Z|NC|C|PO|PE|P|M)'
CONDITIONAL_CONTROL = re.compile(rf'^(?:(JR|JP|CALL) {CONDITION},|(RET) {CONDITION}$)')
CONTROL_WITH_BLANK = re.compile(r'^(?:JP|JR|DJNZ|RET|RETI|RETN)(?:\s|$)')
LABEL_BODY = re.compile(r'^(?:\w+:|\.\w+:?)[ \t]*(\S.*)?$')
COMMENT_LABEL = re.compile(r'(?:\w+:|\.\w+:?)')
FLAG_COMMENT_OPENING = re.compile(r'^флаг\b', re.I)
CONTRACT_SECTION = re.compile(r'^\s*; (In|Out|Corrupt|Note):\s*$')
CONTRACT_DETAIL = re.compile(r'^\s*; {3,}(.*)$')
REGISTER_ORDER = {name: rank for rank, name in enumerate(
    ("HL", "DE", "BC", "AF", "HL'", "DE'", "BC'", "AF'", "IX", "IY"))}
REGISTER = r"(?:(?:HL|DE|BC|AF)['′]?|IX|IY)(?![\w'′])"
REGISTER_LIST = re.compile(rf'^{REGISTER}(?:(?:,\s+|\s+и\s+){REGISTER})+')
CONDITION_COMMENT = {'JP': 'переход, если ', 'JR': 'переход, если ',
                     'CALL': 'вызов, если ', 'RET': 'выход, если '}
UNKNOWN_LAYOUT_COMMENT = '; Unknown, исходные байты вне подтверждённого прямого потока управления'
LAYOUT_INCLUDE = re.compile(r'^\s*(?:include|incbin)\s+"([^"]+)"', re.I)


def contract_register_lists(lines):
    """Выбирает перечисления регистров в начале пояснений In, Out и Corrupt."""
    section = None
    for line_number, line in enumerate(lines, 1):
        if heading := CONTRACT_SECTION.fullmatch(line):
            section = heading[1]
            continue
        detail = CONTRACT_DETAIL.fullmatch(line)
        if not detail:
            section = None
        if section not in ('In', 'Out', 'Corrupt'):
            continue
        if listed := REGISTER_LIST.match(detail[1]):
            registers = re.findall(REGISTER, listed[0])
            ranks = [REGISTER_ORDER[name.replace('′', "'")] for name in registers]
            yield line_number, section, registers, ranks == sorted(ranks)


def layout_findings(path, lines, documented):
    for index in repeated_layout_assertions(lines):
        yield dict(line=index + 1, issue='repeated_layout_address_assertion')
    for index, line in enumerate(lines):
        if line.strip() != UNKNOWN_LAYOUT_COMMENT:
            continue
        for following in lines[index+1:]:
            if (not following.strip() or following.lstrip().startswith(';') or
                LAYOUT_ADDRESS_ASSERT.fullmatch(following) or re.match(r'^\s*disp\b', following, re.I)):
                continue
            if (material := LAYOUT_INCLUDE.match(following)) and project_build_path(path.parent, material[1]) in documented:
                yield dict(line=index + 1, issue='unknown_marker_before_documented_layout')
            break


def project_build_path(base, operand):
    spelling = PureWindowsPath(operand)
    if spelling.drive or spelling.root or '://' in operand or not operand:
        raise ValueError('Ожидается относительный путь сборки')
    target = (base / operand.replace('\\', '/')).resolve()
    if not target.is_relative_to(ROOT):
        raise ValueError('Путь сборки выходит за корень проекта')
    return target


def build_paths(findings, config=None):
    tasks_path = '.vscode/tasks.json'
    if config is None:
        config = json.loads((ROOT / tasks_path).read_text('utf-8'))
    defaults = [item for item in config['tasks']
                if isinstance(group := item.get('group'), dict)
                and group.get('kind') == 'build' and group.get('isDefault') is True]
    builder = 'Builder/Main.asm'
    packer = 'Tools/pack.lua'
    layout = 'Tools/Disasm/Disk/Layout.lua'
    inputs = []
    outputs = []

    def check(owner, operand, collection, *, output=False):
        try:
            target = project_build_path(ROOT, operand)
        except ValueError:
            findings.append(dict(path=owner, issue='nonrelative_build_path', operand=operand))
            return
        collection.append(target.relative_to(ROOT).as_posix())
        if not (target.parent.is_dir() if output else target.is_file()):
            findings.append(dict(path=owner, issue='missing_build_path', operand=operand))

    def command_paths(command, arguments):
        check(tasks_path, command, inputs)
        for argument in arguments:
            if not argument.startswith('--'):
                check(tasks_path, argument, inputs)
            elif argument.partition('=')[0] in ('--lst', '--sym', '--sld'):
                check(tasks_path, argument.partition('=')[2], outputs, output=True)

    if len(defaults) != 1:
        findings.append(dict(path=tasks_path, issue='default_build_task_count', actual=len(defaults)))
    else:
        task, = defaults
        command = task.get('command', '')
        args = task.get('args', [])
        command_paths(command, args)
        expected_outputs = {f'--{suffix}=Tmp/Awaken.{suffix}' for suffix in ('lst', 'sym', 'sld')}
        output_args = [arg for arg in args if arg.partition('=')[0] in ('--lst', '--sym', '--sld')]
        diagnostic_args = [arg for arg in args if arg.partition('=')[0] == '--fullpath']
        if (task.get('type') != 'process'
                or inputs != ['Tools/Sjasmplus/sjasmplus.exe', builder]
                or len(output_args) != len(expected_outputs)
                or {arg.replace('\\', '/') for arg in output_args} != expected_outputs
                or diagnostic_args != ['--fullpath=rel']):
            findings.append(dict(path=tasks_path, issue='build_task_command_contract'))
        matcher = task.get('problemMatcher')
        if not isinstance(matcher, dict) or matcher.get('fileLocation') != ['relative', '${workspaceFolder}']:
            findings.append(dict(path=tasks_path, issue='build_problem_matcher_path_base'))

        windows = task.get('windows', {})
        windows_args = windows.get('args', [])
        if (task.get('options', {}).get('cwd') != '${workspaceFolder}'
                or windows.get('options', {}).get('cwd', '${workspaceFolder}') != '${workspaceFolder}'
                or windows.get('command') != 'cmd.exe'
                or len(windows_args) != 4 or windows_args[:3] != ['/d', '/s', '/c']):
            findings.append(dict(path=tasks_path, issue='build_working_directory_or_shell'))
        else:
            prefix, separator, invocation = windows_args[3].partition(' && ')
            words = invocation.split()
            if prefix == 'chcp 65001 >nul' and separator and words:
                windows_command, *windows_build_args = words
                command_paths(windows_command, windows_build_args)
                if (windows_command.replace('\\', '/').removeprefix('./') != command.replace('\\', '/').removeprefix('./')
                        or windows_build_args != args):
                    findings.append(dict(path=tasks_path, issue='windows_build_inputs_differ'))
            else:
                findings.append(dict(path=tasks_path, issue='unrecognized_windows_build_invocation'))

    for owner in (builder, packer):
        text = (ROOT / owner).read_text('utf-8')
        for operand in re.findall(r'\b(?:dofile|read_file)\("([^"]+)"\)', text):
            check(owner, operand, inputs)
        if owner == builder:
            destinations = re.findall(r'^\s*(?:EMPTYTRD|SAVETRD)\s+"([^"]+)"', text, re.M | re.I)
        else:
            destinations = re.findall(r'^\s*local (?:image|report)_path\s*=\s*"([^"]+)"', text, re.M)
        for destination in destinations:
            check(owner, destination, outputs, output=True)

    for operand in re.findall(r'\bpath="([^"]+)"', (ROOT / layout).read_text('utf-8')):
        check(layout, operand, inputs)
    return dict(inputs=sorted(set(inputs)), outputs=sorted(set(outputs)),
                input_operands_checked=len(inputs), output_operands_checked=len(outputs),
                working_directory='workspace root', dynamic_lua_executed=False)


def has_code_documentation_link(text):
    """Ссылка из исходника на документ проекта, включая необязательный якорь раздела."""
    return bool(re.search(r"\]\(\.\./\.\./Docs/[^)#]+\.md(?:#[^)]*)?\)", text))


def markdown_anchor_ids(text):
    """Якоря ATX-заголовков проекта, дубликаты и явно заданные HTML id/name, без кода в оградах."""
    explicit=set();headings=set();fence=None
    for line in text.splitlines():
        marker=re.match(r'^ {0,3}(`{3,}|~{3,})(.*)$',line)
        if fence is not None:
            if marker and marker[1][0]==fence[0] and len(marker[1])>=fence[1] and not marker[2].strip():
                fence=None
            continue
        if marker:
            fence=(marker[1][0],len(marker[1]));continue
        explicit.update(re.findall(r'<[A-Za-z][^>]*?\b(?:id|name)=["\x27]([^"\x27]+)',line))
        heading=re.match(r'^ {0,3}#{1,6}\s+(.+?)(?:\s+#+\s*)?$',line)
        if not heading:continue
        title=re.sub(r'\[([^\]]+)\]\([^)]*\)',r'\1',heading[1])
        title=re.sub(r'<[^>]+>','',title).replace('`','').lower()
        slug=''.join(char for char in title if char in '-_ ' or
                     not unicodedata.category(char).startswith(('P','S','C'))).replace(' ','-')
        base=slug;duplicate=0
        while slug in headings:
            duplicate+=1;slug=base+'-'+str(duplicate)
        headings.add(slug)
    return headings|explicit


def documentation_link_targets(paths):
    """Относительные цели простых Markdown-ссылок и якоря ATX/HTML в документах проекта."""
    selected={path for path in paths if path.suffix.lower() in ('.asm','.inc','.md')}
    selected.update((ROOT/'Docs').rglob('*.md'))
    errors=[];local_links=external_links=anchor_links=other_anchors=0;anchors={}
    for path in sorted(selected):
        for number,line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(),1):
            for match in re.finditer(r'\]\(([^)\r\n]+)\)',line):
                target=match[1].strip().strip('<>')
                drive_path=bool(re.match(r'^[A-Za-z]:',target))
                if not drive_path and not target.lower().startswith('file:') and re.match(r'^[A-Za-z][A-Za-z0-9+.-]*:',target):
                    external_links+=1
                    continue
                name,separator,fragment=target.partition('#')
                target=unquote(name);fragment=unquote(fragment)
                if not target and not fragment:continue
                local_links+=1
                candidate=Path(target)
                issue=None
                if target.lower().startswith('file:') or candidate.drive or candidate.root:
                    issue='non_relative_documentation_link'
                else:
                    resolved=(path.parent/candidate).resolve() if target else path.resolve()
                    if not resolved.is_relative_to(ROOT):issue='documentation_link_outside_project'
                    elif not resolved.exists():issue='missing_documentation_link_target'
                    elif separator and fragment:
                        if resolved.is_file() and resolved.suffix.lower()=='.md':
                            anchor_links+=1
                            if resolved not in anchors:
                                anchors[resolved]=markdown_anchor_ids(resolved.read_text(encoding='utf-8-sig'))
                            if fragment not in anchors[resolved]:issue='missing_markdown_anchor'
                        else:other_anchors+=1
                if issue:
                    shown=target+('#'+fragment if separator else '')
                    errors.append(dict(path=path.relative_to(ROOT).as_posix(),line=number,target=shown,issue=issue))
    return dict(files_checked=len(selected),local_links_checked=local_links,
                external_links_skipped=external_links,errors=errors,anchors_checked=True,
                markdown_anchor_links_checked=anchor_links,non_markdown_anchor_links_skipped=other_anchors,
                anchor_scope='project_ATX_headings_with_duplicate_suffixes_and_explicit_HTML_ids_names',
                scope='included_asm_inc_and_all_Docs_markdown_simple_inline_links')


def function_detail_placeholders(text, document, described_paths):
    """Находит устаревшие пометки Unknown у уже описанных процедур в справочнике."""
    placeholder = re.compile(r'^\[[^]]+\]\((\.\./\.\./Source/[^)]+\.asm)\)\s+—\s+Unknown\b')
    for number, line in enumerate(text.splitlines(), 1):
        match = placeholder.match(line)
        if match and match[1].removeprefix('../../') in described_paths:
            yield dict(path=document, line=number, issue='described_function_marked_unknown',
                       function_path=match[1].removeprefix('../../'))


def numeric_control_contexts(functions, flow, modified, findings):
    """Физические инструкции и писатели числовых целей, замечания не исключаются из аудита."""
    owners = {f['path']: f for f in functions}
    rows = []
    for finding in findings:
        if finding['issue'] != 'numeric_control_target':
            continue
        owner = owners[finding['path']]
        line = (ROOT / owner['path']).read_text('utf-8').splitlines()[finding['line'] - 1]
        original = re.sub(r'\s', '', operation(line))
        matches = [i for region in flow if region['name'] == owner['region']
                   for i in region['instructions'] if i['slot'] == owner['slot']
                   and owner['offset'] <= i['offset'] < owner['end_offset']
                   and re.sub(r'\s', '', i['operation']) == original]
        row = dict(path=owner['path'], line=finding['line'], region=owner['region'],
                   slot=owner['slot'], matching_physical_instructions=len(matches))
        if len(matches) != 1:
            row['operand_status'] = 'ambiguous_instruction_mapping'
            rows.append(row)
            continue
        instruction = matches[0]
        writers = [m for m in modified
                   if len(bytes.fromhex(instruction['hex'])) == 3
                   and instruction['operation'].startswith(('JP ', 'CALL '))
                   and m.get('target_region', m['region']) == owner['region']
                   and m['target_instruction'] == instruction['address']
                   and m['target'] == instruction['address'] + 1 and m['size'] == 2
                   and m.get('target_slot', owner['slot']) == owner['slot']
                   and m.get('target_path', owner['path']) == owner['path']]
        row.update(address=instruction['address'], offset=instruction['offset'],
                   original_hex=instruction['hex'], operation=instruction['operation'],
                   operand_status='registered_modified_word' if writers else 'no_registered_operand_writer',
                   registered_writers=[dict(region=m['region'], address=m['writer'], path=m['path']) for m in writers],
                   writer_registration_is_not_runtime_target_proof=True)
        rows.append(row)
    return rows


def unresolved_structure_annotations(paths):
    """Явные неизвестные в объявлениях полей, без объявления остальных полей доказанными."""
    rows = []
    for path in sorted(paths):
        current = None
        for line_number, line in enumerate(path.read_text('utf-8').splitlines(), 1):
            code, _, comment = line.partition(';')
            declaration = re.fullmatch(r'\s*struct\s+(\w+)\s*', code, re.I)
            if declaration:
                current = declaration[1]
                continue
            if code.strip().lower() == 'ends':
                current = None
                continue
            field = re.fullmatch(r'\s*(\w+)\s+\w+\b.*', code, re.I) if current else None
            if not field:
                continue
            reasons = []
            if field[1].lower().startswith('unknown'):
                reasons.append('unknown_field_name')
            if re.search(r'\bUnknown\b|неизвест|не\s+(?:доказан|установлен|проверен|подтвержд[её]н|определ[её]н)', comment, re.I):
                reasons.append('unresolved_comment')
            if reasons:
                # Различаем открытые единицы и остальные аннотации, не снимая ни одного замечания.
                unit_only = not field[1].lower().startswith('unknown') and (
                    current == 'FPanelSignedWord' and field[1] == 'Value'
                    and comment.strip() == 'знаковая скорость движения игрока и источник шестой шкалы, физическая единица неизвестна'
                    or current == 'FActionComponents' and re.fullmatch(r'Component[0-2]', field[1])
                    and re.fullmatch(r'в записи смещение [XYZ]W из EQUS, в узле Output[0-2], единицы расстояния не установлены', comment.strip()))
                rows.append(dict(path=path.relative_to(ROOT).as_posix(), line=line_number,
                                 structure=current, field=field[1], comment=comment.strip(), reasons=reasons,
                                 unresolved_dimension='physical_unit_annotation' if unit_only else 'role_bits_or_usage_annotation'))
    return rows


def structure_fields(paths):
    """Поля реальных STRUCT, без доверия к внешнему реестру Symbols.json."""
    structures = {}
    for path in paths:
        current = None
        for line in path.read_text(encoding="utf-8").splitlines():
            code = line.split(";", 1)[0].strip()
            declaration = re.fullmatch(r"struct\s+(\w+)", code, re.I)
            if declaration:
                current = declaration[1]
                structures[current] = []
            elif current and code.lower() == "ends":
                current = None
            elif current and code:
                field = re.fullmatch(r"(\w+)\s+(\w+)(?:\s+.+)?", code, re.I)
                if not field:
                    raise ValueError("Неподдержанное поле STRUCT: " + code)
                structures[current].append((field[1],None if field[2].lower() in ('db','dw','ds','text') else field[2]))
    expanded = {}
    def expand(name,parents=()):
        if name in parents or name not in structures:
            raise ValueError('Неизвестный либо рекурсивный вложенный STRUCT: '+name)
        if name not in expanded:
            fields=[]
            for field,child in structures[name]:
                fields.append(field)
                if child:fields.extend(field+'.'+nested for nested in expand(child,(*parents,name)))
            expanded[name]=fields
        return expanded[name]
    # Создание полных имён вложенных полей независимо от порядка файлов в графе include.
    for name in structures:expand(name)
    return expanded


def physical_field_alignment(text):
    """Позиции директив DB/DW/DS/TEXT и правых комментариев внутри STRUCT."""
    current = None
    checked = 0
    findings = []
    for number, line in enumerate(text.splitlines(), 1):
        code = line.split(';', 1)[0].strip()
        declaration = re.fullmatch(r'struct\s+(\w+)', code, re.I)
        if declaration:
            current = declaration[1]
        elif current and code.lower() == 'ends':
            current = None
        elif current:
            field = re.match(r'^(\w+)\s+(db|dw|ds|text)\b', line, re.I)
            if not field:
                continue
            checked += 1
            # Проверка позиции директивы после физического имени поля.
            if field.start(2) != 16:
                findings.append(dict(line=number, structure=current, field=field[1],
                    issue='structure_field_directive_column', actual=field.start(2), expected=16))
            # Проверка линейки правого комментария, если он присутствует.
            if ';' in line and line.index(';') != 80:
                findings.append(dict(line=number, structure=current, field=field[1],
                    issue='structure_field_comment_column', actual=line.index(';'), expected=80))
    return checked, findings


def audit():
    functions = json.loads((ROOT / "Tools/Disasm/Reports/Functions.json").read_text(encoding="utf-8"))
    flow = json.loads((ROOT / "Tools/Disasm/Reports/ControlFlow.json").read_text(encoding="utf-8"))
    following, order = continuity(functions, flow)
    files = set()
    missing = []
    incbins = set()
    findings = []
    include_operands = Counter()

    def walk(path):
        path = path.resolve()
        if not path.is_relative_to(ROOT):
            raise ValueError("Включение вне проекта: " + str(path))
        if not path.is_file():
            missing.append(path.relative_to(ROOT).as_posix())
            return
        if path in files:
            return
        files.add(path)
        for kind, name in re.findall(r'^\s*(?:\w+:\s*)?(include|incbin)\s+"([^"]+)"', path.read_text(encoding="utf-8"), re.M | re.I):
            include_operands[kind.lower()] += 1
            try:
                target = project_build_path(path.parent, name)
            except ValueError:
                findings.append(dict(path=path.relative_to(ROOT).as_posix(),
                                     issue='nonrelative_build_path', operand=name))
                continue
            if kind.lower() == "include":
                walk(target)
            elif not target.is_relative_to(ROOT) or not target.is_file():
                missing.append(str(target))
            else:
                incbins.add(target)

    # Проверка фактического графа включений от единственной точки сборки.
    walk(ROOT / "Builder/Main.asm")
    build_path_inventory = build_paths(findings)
    registered_layout = json.loads((ROOT / 'Tools/Disasm/Reports/SourceMap.json').read_bytes())
    uncertain = {ROOT / row['path'] for row in registered_layout if row['kind'] == 'unclassified'}
    uncertain.update(ROOT / row['path'] for row in functions if row['semantic_status'] != 'described')
    documented = {ROOT / row['path'] for row in registered_layout} - uncertain
    layout_count = 0
    numeric_indices = []
    totals = Counter()
    unlinked = []
    unknown_contracts = []
    refresh_contract_review = []
    usage_classifications = []
    right_comments_checked = 0
    comment_separator_spacing_checked = 0
    comment_delimiters_checked = 0
    flag_comment_openings_checked = 0
    conditional_branch_comments_checked = 0
    comment_case_checked = 0
    symbol_prefix_lines_checked = 0
    register_lists_checked = 0
    # Проверка отдельных и правых комментариев во всём подключённом тексте, включая данные и Includes.
    for path in sorted(files):
        relative = path.relative_to(ROOT).as_posix()
        lines = path.read_text('utf-8').splitlines()
        for line_number, section, registers, ordered in contract_register_lists(lines):
            register_lists_checked += 1
            if not ordered:
                totals['contract_register_order'] += 1
                findings.append(dict(path=relative, line=line_number, issue='contract_register_order',
                                     section=section, registers=registers))
        for line_number, (line, styled) in enumerate(zip(lines, source_comment_lines(lines)), 1):
            if ASM_COMMENT_START.match(line):
                comment_case_checked += 1
            if line != styled:
                totals['uppercase_comment_opening'] += 1
                findings.append(dict(path=relative, line=line_number, issue='uppercase_comment_opening'))
        if path.parent == ROOT / 'Source/Files':
            layout_count += 1
            for issue in layout_findings(path, lines, documented):
                totals[issue['issue']] += 1
                findings.append(dict(path=relative, **issue))
        for line_number, line in enumerate(lines, 1):
            issues = []
            symbol_prefix_lines_checked += 1
            if GLOBAL_SYMBOL_PREFIX.search(ASSEMBLY_STRING.sub('', line)):
                issues.append('global_symbol_prefix')
            if comment_start := ASM_COMMENT_START.match(line):
                comment = line[comment_start.end():]
                opening = comment.lstrip()
                comment_separator_spacing_checked += 1
                comment_delimiters_checked += 1
                if ';' in comment:
                    issues.append('semicolon_inside_comment')
                if FLAG_COMMENT_OPENING.match(opening):
                    flag_comment_openings_checked += 1
                    if not opening.lower().startswith('флаг, '):
                        issues.append('flag_comment_without_comma')
                # Цитаты, фрагменты в обратных кавычках и адреса ссылок сохраняют исходное написание.
                if COMMENT_COMMA_WITHOUT_SPACE.search(COMMENT_LITERAL.sub('…', comment)):
                    issues.append('comment_comma_without_space')
                column = comment_start.end() - 1
                before = line[:column].rstrip()
                if not before or COMMENT_LABEL.fullmatch(before):
                    expected_column, column_issue = 16, 'standalone_comment_column'
                else:
                    expected_column, column_issue = 80, 'right_comment_column'
                    right_comments_checked += 1
                if column != expected_column:
                    totals[column_issue] += 1
                    findings.append(dict(path=relative, line=line_number, issue=column_issue,
                                         actual=column, expected=expected_column))
            if line.rstrip() != line:
                issues.append('trailing_whitespace')
            if (label := LABEL_BODY.match(line)) and label.start(1) != 16:
                issues.append('label_body_alignment')
            op = operation(line)
            if condition := CONDITIONAL_CONTROL.match(op):
                conditional_branch_comments_checked += 1
                expected = CONDITION_COMMENT[condition[1] or condition[2]]
                comment = line[comment_start.end():].strip() if comment_start else ''
                if not comment:
                    issues.append('conditional_without_right_comment')
                elif not comment.lower().startswith(expected):
                    issues.append('conditional_comment_prefix')
            if CONTROL_WITH_BLANK.match(op) and line_number < len(lines) and lines[line_number].strip():
                issues.append('missing_blank_after_control')
            for issue in issues:
                totals[issue] += 1
                findings.append(dict(path=relative, line=line_number, issue=issue))
    physical_fields_checked = 0
    # Проверка физического оформления полей независимо от смысловой полноты структур.
    for path in sorted(files):
        checked, issues = physical_field_alignment(path.read_text('utf-8'))
        physical_fields_checked += checked
        for issue in issues:
            totals[issue['issue']] += 1
            findings.append(dict(path=path.relative_to(ROOT).as_posix(), **issue))
    for function in functions:
        # Назначенная категория не стирает ограничений контракта и не доказывает недостижимость.
        usage = FUNCTION_USAGE.get((function['region'], function['address']))
        if usage is not None:
            usage_classifications.append(dict(region=function['region'], address=function['address'],
                path=function['path'], **usage))
        path = ROOT / function["path"]
        if path.resolve() not in files:
            unlinked.append(function["path"])
            continue
        text = path.read_text(encoding="utf-8")
        contract_block = re.search(r"^[ \t]*; In:[ \t]*\n(.*?)(?=^[ \t]*; Note:|^[ \t]*; -{3})", text, re.M | re.S)
        if contract_block and re.search(r"^[ \t]*;[ \t]+Unknown\b", contract_block[1], re.M):
            unknown_contracts.append(function["path"])
        # Поиск отсутствующего явного R только в Corrupt основного опубликованного договора.
        corrupt_block = re.search(r"^[ \t]*; Corrupt:[ \t]*\n(.*?)(?=^[ \t]*; Note:|^[ \t]*; -{3})",
                                  text, re.M | re.S)
        if corrupt_block and not re.search(r"(?<![A-Za-z0-9_])R(?![A-Za-z0-9_])", corrupt_block[1]):
            refresh_contract_review.append(dict(path=function['path'], region=function['region'],
                address=function['address'], reason='refresh_register_not_explicit_in_corrupt',
                review_required=True, omission_proves_R_preserved=False))
        lines = text.splitlines()
        for index, line in enumerate(lines):
            op = operation(line)
            issues = []
            if BOILERPLATE.fullmatch(line):
                issues.append("boilerplate_comment")
            if re.match(r"^Point[0-9A-F]+:", line):
                issues.append("address_label")
            if indexed := re.search(r"\((I[XY])\s*([+-])\s*#([0-9A-F]+)\)", op):
                issues.append("numeric_index_operand")
                # Сохранение фактического смещения без вывода о структуре или назначении указателя.
                displacement = int(indexed[3], 16) * (-1 if indexed[2] == '-' else 1)
                numeric_indices.append(dict(path=function['path'], line=index + 1,
                                            register=indexed[1], displacement=displacement, operation=op))
            if re.search(r"\b(?:JP|JR|CALL)\s+(?:[A-Z]+,\s*)?#[0-9A-F]+", op):
                issues.append("numeric_control_target")
            if re.search(r"; (?:переход|выход|вызов), если флаг (?:Z|Carry|Sign|P/V)", line):
                issues.append("condition_without_data_semantics")
            for issue in issues:
                totals[issue] += 1
                findings.append({"path": function["path"], "line": index + 1, "issue": issue})
        if function["path"] in following:
            target = following[function["path"]]
            marker = f"; JP {target['region']}.{target['name']}.Entry, продолжение в "
            if marker not in text:
                totals["missing_continuation"] += 1
        if not has_code_documentation_link(text):
            totals["missing_code_documentation_link"] += 1
    missing_order = []
    for path in files:
        for line in path.read_text(encoding="utf-8").splitlines():
            match = re.match(r'^\s*include "([^"]+)"', line, re.I)
            if not match:
                continue
            target = (path.parent / match[1]).resolve().relative_to(ROOT).as_posix()
            if target in order and f"({order[target]}) жёсткий порядок" not in line:
                missing_order.append({"path": path.relative_to(ROOT).as_posix(), "target": target})
    # Проверка объявлений глобальных ссылок в реальном графе, отдельно от чисел в Symbols.json.
    definitions = {}
    references = []
    local_references = []
    local_declarations_checked = 0
    duplicates = []
    exact_definitions = set()
    structures = structure_fields(files)
    for path in sorted(files):
        modules = []
        entry = None
        relative = path.relative_to(ROOT).as_posix()
        for index, line in enumerate(path.read_text(encoding="utf-8").splitlines()):
            code = line.split(";", 1)[0].strip()
            module = re.fullmatch(r"module\s+(\w+)", code, re.I)
            if module:
                modules.append(module[1])
                entry = None
                continue
            if code.lower() == "endmodule":
                modules.pop()
                entry = None
                continue
            # Регистрация размера структуры и смещений её фактически объявленных полей.
            declaration = re.fullmatch(r"struct\s+(\w+)", code, re.I)
            names = []
            if declaration:
                name = declaration[1]
                names = [name, *[name + "." + field for field in structures[name]]]
            label = re.match(r"^(\w+):|^(\w+)\s+equ\b", code, re.I)
            if label:
                name = label[1] or label[2]
                names.append(name)
                if label[1]:
                    entry = label[1]
                # Регистрация полей физического экземпляра только известного STRUCT.
                instance = re.match(r"^\w+:\s*(\w+)\b", code)
                if instance and instance[1] in structures:
                    names.extend(name + "." + field for field in structures[instance[1]])
            if local := re.match(r'^\.([A-Za-z_]\w*)(?=[\s:])', line):
                local_declarations_checked += 1
                if entry is None:
                    findings.append(dict(path=relative, line=index+1, issue='local_label_without_entry'))
                else:
                    names.append(entry + '.' + local[1])
            for name in names:
                exact_key = ".".join([*modules, name])
                exact_definitions.add(exact_key)
                key = exact_key.upper()
                if key in definitions:
                    duplicates.append({"symbol": key, "path": path.relative_to(ROOT).as_posix(), "line": index + 1})
                definitions[key] = path.relative_to(ROOT).as_posix()
            code_without_strings = ASSEMBLY_STRING.sub('', code)
            for symbol in re.findall(r'(?<![\w@.#])([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+)(?![\w.])', code_without_strings):
                references.append(dict(symbol=symbol, path=relative, line=index+1, modules=tuple(modules)))
            for name in re.findall(r'(?<![\w@.])\.([A-Za-z_]\w*)', operation(line)):
                local_references.append(dict(symbol='.'.join([*modules, entry or '', name]),
                                             path=relative, line=index+1))
    for reference in local_references:
        if reference['symbol'] not in exact_definitions:
            findings.append(dict(**reference, issue='unresolved_local_label'))
    unresolved = []
    case_mismatches = []
    for item in references:
        symbol = item['symbol']
        modules = item['modules']
        candidates = ['.'.join([*modules[:index], symbol]) for index in range(len(modules), -1, -1)]
        resolved = next((name for name in candidates if name in exact_definitions), None)
        if resolved is None:
            target = case_mismatches if any(name.upper() in definitions for name in candidates) else unresolved
            target.append(item)
        elif resolved != symbol and symbol in exact_definitions:
            findings.append(dict(**item, issue='shadowed_module_symbol', resolved=resolved))
    unused_sources = [path.relative_to(ROOT).as_posix() for path in (ROOT / "Source").rglob("*")
                      if path.is_file() and path.resolve() not in files | incbins]
    # Проверка синтаксиса собственных Python-сценариев без исполнения и создания pyc.
    python_files = [p for p in (ROOT / "Tools/Disasm").rglob("*.py")
                    if not any(part in ("vendor", "History", "__pycache__") for part in p.parts)]
    duplicate_keys = []
    for path in python_files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=path.relative_to(ROOT).as_posix())
        for node in ast.walk(tree):
            if not isinstance(node, ast.Dict):
                continue
            seen = set()
            for key in node.keys:
                try:
                    value = ast.literal_eval(key)
                    if value in seen:
                        duplicate_keys.append({"path": path.relative_to(ROOT).as_posix(), "line": key.lineno, "key": repr(value)})
                    seen.add(value)
                except (ValueError, TypeError, SyntaxError):
                    pass
    # Проверка целевых путей изменяемого кода по текущей физической разметке, прежние имена файлов недопустимы.
    from CheckModifiedCodePaths import audit as audit_modified_paths
    reports = ROOT / "Tools/Disasm/Reports"
    modified = json.loads((reports / "ModifiedCode.json").read_text(encoding="utf-8"))
    modified_paths = audit_modified_paths(
        modified,
        json.loads((reports / "SourceMap.json").read_text(encoding="utf-8")))
    from CheckObjectStateCoverage import audit as audit_object_state_coverage
    object_states = audit_object_state_coverage()
    from CheckClassHandlerCoverage import audit as audit_class_handler_coverage
    class_handlers = audit_class_handler_coverage()
    from CheckActionKeyboardCoverage import audit as audit_action_keyboard_coverage
    keyboard = audit_action_keyboard_coverage()
    unresolved_fields = unresolved_structure_annotations(files)
    from IndexedCursorContexts import audit as audit_indexed_cursor_contexts
    indexed_contexts = audit_indexed_cursor_contexts(numeric_indices,functions,flow)
    documentation_targets = documentation_link_targets(files)
    described_paths = {row['path'] for row in functions if row['semantic_status']=='described'}
    function_details = sorted((ROOT/'Docs/FunctionDetails').glob('*.md'))
    for path in function_details:
        findings.extend(function_detail_placeholders(
            path.read_text(encoding='utf-8-sig'),path.relative_to(ROOT).as_posix(),described_paths))
    return {
        "method": "static_source_audit_without_assembly",
        "documentation_link_targets": documentation_targets,
        "function_detail_files_checked_for_stale_unknown": len(function_details),
        "relative_build_paths": dict(include_operands=include_operands, **build_path_inventory),
        "modified_code_path_errors": modified_paths["errors"],
        "modified_code_physical_target_ranges": modified_paths["physical_target_ranges_checked"],
        "unregistered_object_state_callbacks": object_states["unregistered_targets"],
        "unregistered_object_state_callback_count": object_states["unregistered_entries"],
        "registered_object_state_callbacks": object_states["registered_entries"],
        "unregistered_class_callbacks": class_handlers["unregistered_targets"],
        "unregistered_class_callback_count": class_handlers["unregistered_entries"],
        "registered_class_callbacks": class_handlers["registered_entries"],
        "unique_class_handler_targets": class_handlers["unique_targets"],
        "registered_keyboard_callbacks": keyboard["registered_entries"],
        "unregistered_keyboard_callbacks": keyboard["unregistered_targets"],
        "unregistered_keyboard_callback_count": keyboard["unregistered_entries"],
        "overlapping_keyboard_step": keyboard["overlapping_step"],
        "included_text_files": len(files), "included_binary_files": len(incbins),
        "registered_functions": len(functions), "unlinked_functions": unlinked,
        "missing_includes_or_resources": missing, "missing_include_order": missing_order,
        "global_definitions": len(definitions), "global_references": len(references),
        "global_symbol_prefix_lines_checked": symbol_prefix_lines_checked,
        "local_label_declarations_checked": local_declarations_checked,
        "local_label_references_checked": len(local_references),
        "unresolved_global_references": unresolved, "duplicate_global_definitions": duplicates,
        "global_reference_case_mismatches": case_mismatches, "source_files_outside_graph": unused_sources,
        "unknown_fragments": sum(f["semantic_status"] == "unknown" for f in functions),
        "unknown_contract_fragments": len(unknown_contracts), "unknown_contract_files": unknown_contracts,
        "refresh_contract_review_count": len(refresh_contract_review),
        "refresh_contract_review": refresh_contract_review,
        "refresh_contract_review_is_not_automatic_corruption_proof": True,
        "function_usage_classifications": usage_classifications,
        "function_usage_with_unestablished_caller": [row['path'] for row in usage_classifications
            if row['status'] == 'current_caller_unestablished'],
        "unknown_contract_files_classified_unused": [row['path'] for row in usage_classifications
            if row['status'] == 'unused_in_current_version' and row['path'] in unknown_contracts],
        "unknown_contract_files_without_unused_classification": [path for path in unknown_contracts
            if not any(row['path'] == path and row['status'] == 'unused_in_current_version'
                       for row in usage_classifications)],
        "usage_classification_proves_global_unreachability": False,
        "usage_classifications_without_registered_function": [dict(region=key[0], address=key[1])
            for key in FUNCTION_USAGE if not any(row['region'] == key[0] and row['address'] == key[1]
                                                for row in usage_classifications)],
        "named_fragments_without_proved_contract": sum(
            f["semantic_status"] == "described" and f["path"] in unknown_contracts for f in functions),
        "original_profile_only_contracts": len(MAP_ORIGINAL_PROFILE_GUARDS),
        "runtime_profile_limits": "See RuntimeProfileQualification.json and Docs/MapRuntimeProfiles.md, whole game remains unproved",
        "pending_by_region": dict(Counter(f["region"] for f in functions if f["semantic_status"] == "unknown")),
        "potential_continuations": len(following), "ordered_fragments": len(order),
        "python_scripts_parsed": len(python_files), "python_duplicate_literal_keys": duplicate_keys,
        "totals": dict(totals),
        "numeric_control_contexts": numeric_control_contexts(functions, flow, modified, findings),
        "numeric_index_operands": numeric_indices,
        "numeric_index_cursor_contexts": indexed_contexts,
        "conditional_branch_comment_prefixes_checked": conditional_branch_comments_checked,
        "right_comment_columns_checked": right_comments_checked,
        "comment_separator_spacing_checked": comment_separator_spacing_checked,
        "comment_delimiters_checked": comment_delimiters_checked,
        "flag_comment_openings_checked": flag_comment_openings_checked,
        "comment_case_checked": comment_case_checked,
        "leading_contract_register_lists_checked": register_lists_checked,
        "allocation_layout_files_checked": layout_count,
        "physical_primitive_structure_fields_alignment_checked": physical_fields_checked,
        "structure_fields_with_unresolved_annotations": unresolved_fields,
        "structure_unresolved_annotation_counts": dict(Counter(row['structure'] for row in unresolved_fields)),
        "structure_unresolved_annotation_dimensions": dict(Counter(row['unresolved_dimension'] for row in unresolved_fields)),
        "unresolved_dimension_breakdown_does_not_resolve_fields": True,
        "preview_local_stack_domain_coverage": preview_stack_coverage_summary(),
        "findings": findings, "full_semantic_analysis_complete": False,
        "assembly_executed": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = audit()
    if args.output:
        if args.output.is_absolute() or not (ROOT / args.output).resolve().is_relative_to(ROOT):
            raise ValueError("Отчёт должен сохраняться по относительному пути внутри проекта")
        (ROOT / args.output).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k not in ("findings", "unknown_contract_files", "unregistered_object_state_callbacks")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
