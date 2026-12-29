"""Сверка исходников ENGINE и физической разметки без ассемблирования."""
from hashlib import sha256
import json
import re

from InspectZ80 import ROOT, decoder
from SourcePresentation import structure_source_lines
from VerifySources import structure_symbols


ORIGIN = 0x4000
DISK_OFFSET = 0x8B100
PHYSICAL_SIZE = 0x1100
LOGICAL_SIZE = 0x105B
DRIVER = ROOT / 'Source/Files/46_ENGINE.inc'
ARCHIVE = ROOT / 'Tools/Disasm/Extracted/Archived'
INCBIN = r'incbin "([^"]+)"(?:, #([0-9A-F]+), #([0-9A-F]+))?'
SYMBOL = r'@?[A-Za-z_]\w*(?:\.\w+)*'


def source_lines(path):
    return [line.partition(';')[0].strip() for line in path.read_text('utf-8').splitlines()]


def instruction_mnemonic(line):
    """Мнемоника отдельно от операндов, пробел между ними имеет смысл."""
    match = re.match(r'\s*([A-Za-z]+)(?=\s|$)', line)
    assert match, line
    return match[1].upper()


def constants():
    result = structure_symbols()
    for relative in ('Includes/Const/ArchiveEngine.inc', 'Includes/Variables/ArchiveEngine.inc',
                     'Includes/Const/ArchiveRun.inc', 'Includes/Const/ArchiveStart.inc',
                     'Includes/Const/Include.inc', 'Includes/Variables/Include.inc'):
        module = ''
        for _, source in structure_source_lines(ROOT / relative):
            line = source.partition(';')[0].strip()
            if match := re.fullmatch(r'module\s+(\w+)', line):
                module = match[1]
            elif line == 'endmodule':
                module = ''
            elif module and (match := re.fullmatch(r'(\w+)\s+equ\s+#([0-9a-fA-F]+)', line)):
                result[f'{module}.{match[1]}'.upper()] = int(match[2], 16)
    return result


def read_structure(lines, kind, key, address, symbols, memory, deferred):
    fields = sorted((offset, name[len(kind) + 1:]) for name, offset in symbols.items()
                    if name.startswith(kind + '.'))
    parents = {field.rsplit('.', 1)[0] for _, field in fields if '.' in field}
    leaves = [(offset, field) for offset, field in fields if field not in parents]
    ends = [offset for offset, _ in leaves[1:]] + [symbols[kind]]
    values = []
    depth = 1
    while depth:
        line = next(lines)
        if line == '{':
            depth += 1
        elif line in ('}', '},'):
            depth -= 1
        else:
            value = re.fullmatch(rf'(#[0-9A-F]+|{SYMBOL}|(?:HIGH|LOW)\({SYMBOL}\)),?', line)
            assert value, line
            values.append(value[1])
    assert len(values) == len(leaves), (key, len(values), len(leaves))
    for offset, field in fields:
        symbols[f'{key}.{field}'] = address + offset
    result = bytearray()
    for initializer, (offset, _), end in zip(values, leaves, ends):
        width = end - offset
        if initializer.startswith('#'):
            value = int(initializer[1:], 16)
        elif part := re.fullmatch(rf'(HIGH|LOW)\(({SYMBOL})\)', initializer):
            shift = 8 if part[1] == 'HIGH' else 0
            value = (symbols[part[2].lstrip('@').upper()] >> shift) & 255
        else:
            name = initializer.lstrip('@').upper()
            if name in symbols:
                value = symbols[name]
            else:
                value = int.from_bytes(memory[address + offset:address + end], 'little')
                deferred.append((name, value))
        result.extend(value.to_bytes(width, 'little'))
    return result


def read_module(path, address, end, symbols, instruction_decoder, memory, deferred, macros):
    module = []
    anchor = None
    instructions = []
    physical_keys = bytearray()
    structured_bytes = 0
    lines = iter(filter(None, source_lines(path)))
    for line in lines:
        if line.startswith('module '):
            module.append(line.split()[1])
            anchor = None
            continue
        if line == 'endmodule':
            module.pop()
            anchor = None
            continue
        label = re.match(r'(?:([A-Za-z_]\w*):\s*|(\.[A-Za-z_]\w*):?(?:\s+|$))', line)
        if label:
            if label[1]:
                anchor = '.'.join([*module, label[1]]).upper()
                key = anchor
            else:
                assert anchor is not None, (path, line)
                key = anchor + label[2].upper()
            assert key not in symbols
            symbols[key] = address
            line = line[label.end():]
            if not line:
                continue
        if record := re.fullmatch(r'FTrDosFileKey\s+\{\s*\{ "(.{8})" \},\s*#([0-9A-F]{2}) \}', line):
            physical_keys.extend(record[1].encode('ascii'))
            physical_keys.append(int(record[2], 16))
            address += symbols['FTRDOSFILEKEY']
            structured_bytes += symbols['FTRDOSFILEKEY']
        elif record := re.fullmatch(r'(FArchive\w+|FBasicLineHeader|FBasicSmallInteger|FTrDosBasicAutostart)\s+\{', line):
            assert label
            kind = record[1].upper()
            physical_keys.extend(read_structure(lines, kind, key, address, symbols, memory, deferred))
            address += symbols[kind]
            structured_bytes += symbols[kind]
        elif span := re.fullmatch(INCBIN, line):
            data = read_slice(path, span)
            physical_keys.extend(data)
            address += len(data)
        elif line.startswith('db '):
            atom = r'"[^"\r\n]*"|#[0-9A-F]{2}'
            values = line[3:]
            assert re.fullmatch(rf'(?:{atom})(?:,\s*(?:{atom}))*', values), line
            data = b''.join(value[1:-1].encode('ascii') if value.startswith('"') else bytes.fromhex(value[1:])
                            for value in re.findall(atom, values))
            physical_keys.extend(data)
            address += len(data)
        elif word := re.fullmatch(rf'dw\s+(#[0-9A-F]{{4}}|{SYMBOL})', line):
            if word[1].startswith('#'):
                value = int(word[1][1:], 16)
            else:
                name = word[1].lstrip('@').upper()
                value = int.from_bytes(memory[address:address + 2], 'little')
                deferred.append((name, value))
            physical_keys.extend(value.to_bytes(2, 'little'))
            address += 2
        elif fill := re.fullmatch(r'ds\s+#([0-9A-F]{4}),\s*#([0-9A-F]{2})', line):
            length, byte = (int(value, 16) for value in fill.groups())
            physical_keys.extend(bytes((byte,)) * length)
            address += length
        else:
            name, _, arguments = line.partition(' ')
            operations = [line]
            if name.upper() in macros:
                parameters, body = macros[name.upper()]
                replacements = dict(zip(parameters, map(str.strip, arguments.split(',')), strict=True))
                operations = [re.sub(r'\b\w+\b', lambda m: replacements.get(m[0], m[0]), op) for op in body]
            for operation in operations:
                def qualify(local):
                    assert anchor is not None, (path, local[0])
                    return anchor + local[0].upper()

                operation = re.sub(r'(?<![\w.@])\.[A-Za-z_]\w*', qualify, operation)
                expected, *_ = instruction_decoder.disassemble(address, address + 1, 'h')
                instructions.append((address, operation, expected.operation))
                address += len(expected.bytes)
    assert not module and address == end, (path.name, address, end)
    return instructions, bytes(physical_keys), structured_bytes


def read_slice(path, span):
    data = project_input(path, span[1]).read_bytes()
    if span[2] is None:
        return data
    start, size = int(span[2], 16), int(span[3], 16)
    assert start + size <= len(data)
    return data[start:start + size]


def project_input(driver, relative):
    source = (driver.parent / relative).resolve()
    assert not re.match(r'^(?:[A-Za-z]:|[/\\])',relative) and source.is_relative_to(ROOT), relative
    return source


def compare_source(raw, driver=DRIVER, origin=ORIGIN, *, macros=None, instructions_out=None,
                   symbols_out=None, driver_text=None):
    memory = bytearray(0x10000)
    memory[origin:origin + len(raw)] = raw
    instruction_decoder = decoder(memory)
    symbols = constants()
    # Подмена только текста драйвера позволяет проверять ошибочное размещение без записи файлов.
    driver_lines = (source_lines(driver) if driver_text is None else
                    [line.partition(';')[0].strip() for line in driver_text.splitlines()])
    lines = [line for line in driver_lines if line]
    instructions = []
    deferred = []
    covered = 0
    structured_bytes = 0
    index = 0
    assertion = r'assert \$ == #([0-9A-F]+)'
    while index < len(lines):
        line = lines[index]
        if span := re.fullmatch(INCBIN, line):
            data = read_slice(driver, span)
            assert data and data == raw[covered:covered + len(data)]
            covered += len(data)
        elif span := re.fullmatch(r'disp #([0-9A-F]+)', line):
            start = int(span[1], 16)
            assert index+3 < len(lines), (driver.name,line)
            include = re.fullmatch(r'include "([^"]+)"', lines[index + 1])
            boundary = re.fullmatch(assertion,lines[index+3])
            assert start == origin + covered and include and lines[index + 2] == 'ent' and boundary
            end_offset = int(boundary[1],16)
            assert covered < end_offset <= len(raw), (driver.name,covered,end_offset)
            end = origin+end_offset
            rows, records, typed = read_module(project_input(driver,include[1]), start, end, symbols,
                                              instruction_decoder, memory, deferred, macros or {})
            instructions.extend(rows)
            if records:
                assert records == raw[covered:end - origin] and not rows
                structured_bytes += typed
            covered = end_offset
            index += 2
        elif boundary := re.fullmatch(assertion,line):
            assert int(boundary[1],16) == covered
        else:
            raise AssertionError((driver.name,line))
        index += 1
    assert covered == len(raw) and re.fullmatch(assertion,lines[-1])
    for name, value in deferred:
        assert symbols[name] == value, (name, symbols[name], value)

    def normalize(line):
        mnemonic, separator, operands = line.upper().partition(' ')
        operands = re.sub(rf'(?<![\w#.])({SYMBOL})',
                          lambda m: f'#{symbols[m[1].lstrip("@")]:X}' if m[1].lstrip('@') in symbols else m[0],
                          operands)
        line = mnemonic + separator + operands
        line = re.sub(r'(HIGH|LOW)\(#([0-9A-F]+)\)',
                      lambda m: f'#{(int(m[2], 16) >> (8 if m[1] == "HIGH" else 0)) & 255:X}', line)
        line = re.sub(r'#([0-9A-F]+)\s*\+\s*(#[0-9A-F]+|[0-9]+)',
                      lambda m: f'#{int(m[1], 16) + (int(m[2][1:], 16) if m[2].startswith("#") else int(m[2])):X}', line)
        line = re.sub(r'#([0-9A-F]+)', lambda m: f'#{int(m[1], 16):X}', line)
        line = re.sub(r'(?<![#A-Z0-9_])\b[0-9]+\b', lambda m: f'#{int(m[0]):X}', line)
        return re.sub(r'\s+', '', line)

    for address, actual, expected in instructions:
        # Проверка мнемоники до удаления пробелов исключает совпадение RL D с RLD и RRC A с RRCA.
        assert instruction_mnemonic(actual) == instruction_mnemonic(expected), (f'{address:04X}', actual, expected)
        assert normalize(actual) == normalize(expected), (f'{address:04X}', actual, expected)
    if instructions_out is not None:
        instructions_out.extend((address, normalize(actual)) for address, actual, _ in instructions)
    if symbols_out is not None:
        symbols_out.update(symbols)
    return len(instructions), structured_bytes


def compare_layout(disk):
    layout = (ROOT / 'Tools/Disasm/Disk/Layout.lua').read_text('utf-8')
    unit_text = (ROOT / 'Tools/Disasm/Disk/BuildUnits.lua').read_text('utf-8')
    builder = (ROOT / 'Builder/Main.asm').read_text('utf-8')
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    names = re.findall(r'SAVETRD "Awakenv02\.trd", "S(\d{2})\.C", 0, (\d+)', builder)
    entries = re.findall(r'\{slot=(\d+), offset=(\d+), size=(\d+)(, archived=true)?\}', unit_text)
    assert [(int(n), int(size)) for n, size in names] == [(int(s), int(size)) for s, _, size, _ in entries]
    archive_files = {44: ('BASIC', '_K-II.d2.B'), 45: ('RUN', 'RUN.C'),
                     46: ('ENGINE', 'ENGINE.C'), 47: ('START', 'START.C')}
    assert {int(slot) for slot, _, _, archived in entries if archived} == set(archive_files)
    assert sum(not archived for _, _, _, archived in entries) == 41
    files = {row['slot']: row for row in manifest['entries']}
    chunks = []
    for slot, offset, size, archived in entries:
        slot, offset, size = int(slot), int(offset), int(size)
        if archived:
            name, archive_key = archive_files[slot]
            assert f'include "../Source/Files/{slot}_{name}.inc"' in builder
            header = disk[16 * slot:16 * (slot + 1)]
            assert header[0] == 0 and header[13] * 256 == size
            assert (header[15] * 16 + header[14]) * 256 == offset
            data = (ARCHIVE / f'{slot}_{archive_key}.sectors.bin').read_bytes()
        else:
            original = files[slot]
            assert not original['deleted'] and original['offset'] == offset
            data = (ROOT / (original['path'] + '.sectors.bin')).read_bytes()
        assert len(data) == size
        chunks.append((offset, data))
    for offset, size, path, start, source_size in re.findall(
            r'\{offset=(\d+), size=(\d+), path="([^"]+)"(?:, source_offset=(\d+), source_size=(\d+))?\}', layout):
        offset, size = int(offset), int(size)
        data = (ROOT / path).read_bytes()
        if start:
            assert len(data) == int(source_size)
            start = int(start)
            data = data[start:start + size]
        assert len(data) == size
        chunks.append((offset, data))
    cursor = 0
    for offset, data in sorted(chunks):
        assert offset == cursor and disk[offset:offset + len(data)] == data
        cursor += len(data)
    assert cursor == len(disk) == 655360


def main():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    raw = (ARCHIVE / '46_ENGINE.C.sectors.bin').read_bytes()
    tail = (ARCHIVE / '46_ENGINE.C.tail.bin').read_bytes()
    assert raw == disk[DISK_OFFSET:DISK_OFFSET + PHYSICAL_SIZE]
    assert tail == raw[LOGICAL_SIZE:] and disk[46 * 16] == 0
    instructions, structured = compare_source(raw)
    compare_layout(disk)
    result = dict(passed=True, slot=46, original_disk_offset=DISK_OFFSET, origin=ORIGIN,
                  instructions=instructions, structured_bytes=structured, verified_disk_layout_bytes=len(disk),
                  instruction_mnemonics_compared_before_whitespace_removal=True,
                  legacy_compact_instruction_output_preserved=True,
                  engine_physical_sha256=sha256(raw).hexdigest(), assembly_executed=False)
    (ROOT / 'Tools/Disasm/Reports/ArchiveEngineSourceVerification.json').write_text(
        json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
