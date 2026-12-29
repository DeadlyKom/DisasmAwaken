"""Оформление подтверждённой разметки, без изменения инструкций и адресов."""

from pathlib import Path
import re


BOILERPLATE = re.compile(
    r"^\s*; (?:расчёт арифметического результата с исходным учётом переноса|"
    r"проверка соотношения аккумулятора и .+|проверка бита \d+ в .+|"
    r"копирование блока по исходным HL, DE и BC с направлением команды)\s*$")
LAYOUT_ADDRESS_ASSERT = re.compile(r'^\s*assert \$ == #[0-9A-F]+\s*$', re.I)
COMMENT_INTRO = re.compile(r'^(?:[^"\r\n;]|"(?:[^"\\]|\\.)*")*;[ \t]*')
GLOBAL_SYMBOL_PREFIX = re.compile(r'@(?=[A-Za-z_])')
ASSEMBLY_STRING = re.compile(r'"(?:[^"\\]|\\.)*"')
INITIAL_RUSSIAN_WORD = re.compile(r'^(?:[А-ЯЁ][а-яё]+(?![А-Яа-яЁё])|[АВИКОСУЯ](?=[ \t]+\S))')
INITIAL_MARKDOWN_LINK = re.compile(r'^\[(?P<label>[^\]\r\n]+)\]\([^\)\r\n]+\)')


def structure_source_lines(path, ancestry=()):
    """Строки объявлений в порядке текстовых включений, с их физическими путями."""
    path = Path(path).resolve()
    if path in ancestry:
        raise ValueError(f'циклическое включение структур: {path.name}')
    for line in path.read_text(encoding='utf-8-sig').splitlines(keepends=True):
        yield path, line
        if include := re.fullmatch(r'\s*include\s+"([^"\r\n]+)"\s*', line.partition(';')[0], re.I):
            target = Path(include[1])
            if target.anchor:
                raise ValueError(f'абсолютное включение структур: {include[1]}')
            yield from structure_source_lines(path.parent / target, (*ancestry, path))


def lower_comment_value(value):
    link = INITIAL_MARKDOWN_LINK.match(value)
    opening = link['label'] if link else value
    if INITIAL_RUSSIAN_WORD.match(opening):
        start = link.start('label') if link else 0
        return value[:start] + value[start].lower() + value[start + 1:]
    return value


def source_comment_lines(lines):
    for line in lines:
        intro = COMMENT_INTRO.match(line)
        if intro:
            yield line[:intro.end()] + lower_comment_value(line[intro.end():])
        else:
            yield line


def localize_scoped_labels(lines, namespace, scopes):
    references = re.compile(r'(?<![\w.])@?' + re.escape(namespace) + r'\.([A-Za-z_]\w*)(?![\w.])')
    anchor = None
    defined = set()
    for line in lines:
        code, separator, comment = line.partition(';')
        if definition := re.match(r'^([A-Za-z_]\w*):[ \t]*', code):
            name = definition[1]
            if name in scopes:
                if scopes[name] != anchor or len(name) + 1 >= 16:
                    raise ValueError(f'неверная область метки {namespace}.{name}, текущий вход {anchor}')
                code = ('.' + name).ljust(16) + code[definition.end():]
                defined.add(name)
            else:
                anchor = name
        for reference in reversed(list(references.finditer(code))):
            name = reference[1]
            if name in scopes:
                spelling = '.' + name if scopes[name] == anchor else f'{namespace}.{scopes[name]}.{name}'
                code = code[:reference.start()] + spelling + code[reference.end():]
        if separator and code.strip():
            code = code.rstrip().ljust(80)
        yield code + separator + comment
    if defined != scopes.keys():
        raise ValueError(f'не найдены метки {namespace}: {sorted(scopes.keys() - defined)}')


def module_symbol_spelling(line):
    # ссылки между модулями используют полные имена, строковые литералы сохраняются буквально
    parts = []
    start = 0
    for quoted in ASSEMBLY_STRING.finditer(line):
        parts.extend((GLOBAL_SYMBOL_PREFIX.sub('', line[start:quoted.start()]), quoted[0]))
        start = quoted.end()
    parts.append(GLOBAL_SYMBOL_PREFIX.sub('', line[start:]))
    styled = ''.join(parts)
    if styled == line:
        return line
    if match := COMMENT_INTRO.match(styled):
        semicolon = match[0].rindex(';')
        code = styled[:semicolon].rstrip()
        if code:
            styled = code.ljust(80) + styled[semicolon:]
    return styled


def repeated_layout_assertions(lines):
    previous = None
    for index, line in enumerate(lines):
        if LAYOUT_ADDRESS_ASSERT.fullmatch(line):
            assertion = line.strip().upper()
            if assertion == previous:
                yield index
            previous = assertion
        elif line.strip() and not line.lstrip().startswith(';'):
            previous = None


def operation(line):
    if not line.strip() or line.lstrip().startswith(";"):
        return ""
    return line[16:].split(";", 1)[0].strip()


def instructions(text):
    return [op for line in text.splitlines() if (op := operation(line))
            and not op.lower().startswith(("module ", "endmodule"))]


def continuity(functions, flow):
    """Потенциальное продолжение при совпадении банка, физического и рабочего адреса."""
    decoded = {(r["name"], i["slot"], i["offset"]): i
               for r in flow for i in r["instructions"]}
    starts = {(f["region"], f["slot"], f["offset"]): f for f in functions}
    following = {}
    for function in functions:
        target = starts.get((function["region"], function["slot"], function["end_offset"]))
        if not target:
            continue
        # Проверка непрерывности рабочего адреса отдельно от дискового смещения.
        if target["address"] != function["address"] + function["end_offset"] - function["offset"]:
            continue
        block = [decoded[(function["region"], function["slot"], offset)]
                 for offset in range(function["offset"], function["end_offset"])
                 if (function["region"], function["slot"], offset) in decoded]
        last = block[-1]["operation"]
        # Проверка отсутствия обычного продолжения после безусловного выхода.
        if last in ("RET", "RETI", "RETN") or re.match(r"^(?:JP|JR) (?!NZ,|Z,|NC,|C,|PO,|PE,|P,|M,)", last):
            continue
        following[function["path"]] = target
    # Создание номеров только для связанных цепочек, независимо от порядка реестра.
    previous = {target["path"]: path for path, target in following.items()}
    order = {}
    for function in functions:
        path = function["path"]
        if path not in following or path in previous:
            continue
        index = 0
        while True:
            order[path] = index
            if path not in following:
                break
            path = following[path]["path"]
            index += 1
    return following, order


def format_function(text, target=None):
    lines = []
    for line in text.splitlines():
        if line.lstrip().startswith(";"):
            line = " " * 16 + line.lstrip()
        if BOILERPLATE.fullmatch(line):
            continue
        op = operation(line)
        # Отделение следующего кода после каждого перехода и варианта выхода.
        if line.strip() and lines and lines[-1] and re.match(r"^(?:JP|JR|DJNZ|RET|RETI|RETN)(?:\s|$)", operation(lines[-1])):
            lines.append("")
        lines.append(line)
    if target:
        continuation = (" " * 16 + f"; JP {target['region']}.{target['name']}.Entry, "
                        + "продолжение в " + target["path"].rsplit("/", 1)[-1])
        if continuation not in lines:
            # Добавление пояснения до закрытия модулей, без машинной команды.
            end = next(i for i, line in enumerate(lines) if operation(line).lower() == "endmodule")
            begin = end
            while begin and not lines[begin-1].strip():
                begin -= 1
            previous = operation(lines[begin-1]) if begin else ""
            gap = [""] if re.match(r"^(?:JP|JR|DJNZ|RET|RETI|RETN)(?:\s|$)", previous) else []
            lines[begin:end] = [*gap, continuation, ""]
    # Закрытие внутренних смысловых разделов перед концом модуля, без добавления инструкции.
    end = next((i for i, line in enumerate(lines) if operation(line).lower() == "endmodule"), len(lines))
    seen_code = False
    has_internal_sections = False
    divider = "; -----------------------------------------"
    for line in lines[:end]:
        op = operation(line)
        if op and not op.lower().startswith("module "):
            seen_code = True
        if seen_code and line.strip() == divider:
            has_internal_sections = True
    last = next((line.strip() for line in reversed(lines[:end]) if line.strip()), "")
    if has_internal_sections and last != divider:
        lines.insert(end, " " * 16 + divider)
    result = "\n".join(lines).rstrip() + "\n"
    if instructions(result) != instructions(text):
        raise ValueError("Оформление изменило последовательность инструкций")
    return result
