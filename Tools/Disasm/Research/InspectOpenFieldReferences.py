"""Именованные обращения к открытым полям, без сборки и вывода о неиспользуемости.

Документация: ../../../Docs/ConformancePlan.md#именованные-обращения-к-открытым-полям
"""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

from AuditConformance import unresolved_structure_annotations
from CheckArchiveEngineSource import DRIVER as ENGINE_DRIVER, compare_source as compare_engine_source
from VerifySources import structure_symbols, record_role_offsets
from SourcePresentation import structure_source_lines


ROOT = Path(__file__).resolve().parents[3]
TOKEN = re.compile(r'(?<![\w.])@?([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+)(?![\w.])')
DECLARATION = re.compile(r'\s*([\w.@]+):?\s+(F\w+)\s*\{', re.I)
UNIT_ROLE_GAP = re.compile(r'\b(?:роль|назначение)(?: и единицы)? (?:не установ\w*|неизвест\w*)')
MNEMONICS = set(('ADC ADD AND BIT CALL CCF CP CPD CPDR CPI CPIR CPL DAA DEC DI DJNZ EI '
                 'EX EXX HALT IM IN INC IND INDR INI INIR JP JR LD LDD LDDR LDI LDIR '
                 'NEG NOP OR OTDR OTIR OUT OUTD OUTI POP PUSH RES RET RETI RETN RL RLA '
                 'RLC RLCA RLD RR RRA RRC RRCA RRD RST SBC SCF SET SLA SLL SRA SRL SUB XOR').split())
MEMORY_OPERAND = re.compile(r'^LD (?:(A|HL|DE|BC|SP|IX|IY),\(#([0-9A-F]{4})\)|\(#([0-9A-F]{4})\),(A|HL|DE|BC|SP|IX|IY))$')

# Владельцы только для разобранных контекстов этих прямых операндов.
UPPER_BANK_BY_SLOT = {4: 0, 5: 6, 6: 4, 7: 1, 17: 0, 19: 0, 24: 4}
FIXED_TARGET_SITES = {
    4: {0x692D, 0x6997, 0x6A0F, 0x6A9E, 0x6B1D, 0x7020, 0x71B3, 0x7377, 0x75CD,
        0x9BE3, 0x9BEF, 0xA402, 0xA408},
    7: {0xCA2E, 0xCA34},
    17: {0xE142, 0xE49F, 0xE4BB},
}
UPPER_TARGET_SITES = {
    (4, 4): {0xBF51, 0xBF56, 0xBF67, 0xBF6A, 0xBF83},
    (17, 24): {0xA9A5, 0xA9A8, 0xA9B1},
}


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


def contextual_owner_slot(instruction, address):
    """Возвращает владельца в разобранной фазе, если его можно указать однозначно."""
    slot, pc = instruction['slot'], instruction['address']
    if address < 0x8000:
        return None
    if address < 0xC000:
        if pc not in FIXED_TARGET_SITES.get(slot, ()):
            return None
        # KARTA редактирует сохранённую станционную запись в фиксированном банке 2.
        return 4 if slot == 7 else slot
    if pc >= 0xC000 and slot in UPPER_BANK_BY_SLOT:
        return slot
    return next((owner for (caller, owner), sites in UPPER_TARGET_SITES.items() if caller == slot and pc in sites), None)


def inspect_original_storage(rows, layout):
    """Дисковые экземпляры и числовые совпадения отдельных абсолютных чтений и записей."""
    reports = ROOT / 'Tools/Disasm/Reports'
    disk_path = ROOT / 'Tools/Disasm/Disk'
    disk = (disk_path / 'original.trd').read_bytes()
    manifest = json.loads((disk_path / 'Manifest.json').read_bytes())
    digest = sha256(disk).hexdigest()
    assert digest == manifest['sha256'] and len(disk) == manifest['size'] == 655360
    slot_starts = {}
    for entry in manifest['entries']:
        slot = entry['slot']
        header = disk[slot * 16:slot * 16 + 16]
        assert header[14] < 16
        slot_starts[slot] = (header[15] * 16 + header[14]) * 256
        assert slot_starts[slot] == entry['offset']

    map_bytes = (reports / 'SourceMap.json').read_bytes()
    by_path = defaultdict(list)
    source_map = json.loads(map_bytes)
    for allocation in source_map:
        if allocation['kind'] == 'typed_data':
            by_path[allocation['path']].append(allocation)
    symbol_bytes = (reports / 'Symbols.json').read_bytes()
    addresses = {name.upper(): address for name, address in json.loads(symbol_bytes).items()}

    # ENGINE имеет отдельный драйвер и не входит в активную SourceMap.
    engine_slot, engine_origin = 46, 0x4000
    header = disk[engine_slot * 16:engine_slot * 16 + 16]
    assert header[0] == 0 and header[14] < 16
    engine_start = slot_starts[engine_slot] = (header[15] * 16 + header[14]) * 256
    engine = disk[engine_start:engine_start + header[13] * 256]
    archive_symbols = {}
    compare_engine_source(engine, origin=engine_origin, symbols_out=archive_symbols)
    driver = ENGINE_DRIVER.read_bytes()
    for path in ('Source/ArchiveEngine/Data/Fighters.asm', 'Source/ArchiveEngine/Data/Scene.asm'):
        include = '../' + path.removeprefix('Source/')
        placements = re.findall(rf'disp #([0-9A-F]+)\s+include "{re.escape(include)}"\s+ent\s+assert \$ == #([0-9A-F]+)',
                                driver.decode('utf-8'))
        assert len(placements) == 1
        origin, end_offset = (int(value, 16) for value in placements[0])
        offset = origin - engine_origin
        data = engine[offset:end_offset]
        by_path[path].append(dict(slot=engine_slot, offset=offset, length=len(data), origin=origin,
                                  sha256=sha256(data).hexdigest()))
    addresses.update({name: address for name, address in archive_symbols.items() if name.startswith(
        ('ARCHIVEFIGHTERS.FIRST', 'ARCHIVEFIGHTERS.SECOND', 'ARCHIVEENGINESCENE.VIEW'))})
    hit_fields = defaultdict(set)
    checked_fragments = set()
    declarations = {}
    for index, row in enumerate(rows):
        path = row['path']
        if path not in declarations:
            declarations[path] = (ROOT / path).read_text(encoding='utf-8').splitlines()
        declaration = declarations[path][row['line'] - 1].partition(';')[0]
        match = re.fullmatch(r'\s*(\w+)\s+(db|dw)\s+([^,]+)\s*', declaration, re.I)
        size = None if not match else (1 if match[2].lower() == 'db' else 2)
        if match:
            assert match[1] == row['field']
        row.update(disk_instances=[], instances_without_disk_binding=[], absolute_address_candidates=[])
        for instance in row['physical_instance_mentions']:
            name, kind, suffix = (instance[key].upper() for key in ('name', 'instance_type', 'field_suffix'))
            base = addresses.get(name)
            offset = layout[kind + '.' + suffix]
            if base is None or size is None:
                row['instances_without_disk_binding'].append(dict(instance=instance['name'], reason='no_anchor_or_field_width'))
                continue
            address = base + offset
            registered_field = addresses.get(name + '.' + suffix)
            assert registered_field is None or registered_field == address, (name, suffix, registered_field, address)
            owners = []
            for item in by_path[instance['path']]:
                start = item['offset'] if item['origin'] is None else item['origin']
                if start <= base and base + layout[kind] <= start + item['length']:
                    owners.append((item, start))
            if len(owners) != 1:
                row['instances_without_disk_binding'].append(dict(instance=instance['name'], reason='no_unique_source_map_owner'))
                continue
            owner, start = owners[0]
            slot = owner['slot']
            first = slot_starts[slot] + owner['offset']
            extent = first, owner['length'], owner['sha256']
            if extent not in checked_fragments:
                assert sha256(disk[first:first + owner['length']]).hexdigest() == owner['sha256']
                checked_fragments.add(extent)
            physical = first + address - start
            row['disk_instances'].append(dict(instance=instance['name'], path=instance['path'], slot=slot,
                address=address if owner['origin'] is not None else None, file_offset=physical - slot_starts[slot],
                width=size, disk_offset=physical, original_hex=disk[physical:physical + size].hex()))
            if owner['origin'] is not None:
                for byte in range(size):
                    hit_fields[address + byte].add(index)

    # Пул ACTION размечен бинарным ресурсом, его формат задаёт сама вставка узла с шагом 14.
    queue, = [item for item in source_map if item.get('format') == 'INITIAL_ACTION_RENDER_QUEUE']
    assert queue['slot'] == 17 and queue['origin'] == 0x8F00 and queue['length'] == 18 * layout['FACTIONRENDERNODE']
    first = slot_starts[queue['slot']] + queue['offset']
    extent = first, queue['length'], queue['sha256']
    pool = disk[first:first + queue['length']]
    assert sha256(pool).hexdigest() == queue['sha256'] and pool == (ROOT / queue['path']).read_bytes()
    checked_fragments.add(extent)
    for index, row in enumerate(rows):
        if row['structure'] != 'FActionRenderNode':
            continue
        offset = layout['FACTIONRENDERNODE.' + row['field'].upper()]
        for node, start in enumerate(range(0, len(pool), layout['FACTIONRENDERNODE'])):
            position = start + offset
            address = queue['origin'] + position
            row['disk_instances'].append(dict(pool_index=node, path=queue['path'], slot=queue['slot'], address=address,
                file_offset=queue['offset'] + position, width=1, disk_offset=first + position,
                original_hex=pool[position:position + 1].hex()))
            hit_fields[address].add(index)

    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    active_allocations = defaultdict(list)
    for allocation in source_map:
        if allocation['origin'] is not None:
            active_allocations[allocation['slot']].append(allocation)
    contextual_counts = defaultdict(int)
    checked, absolute = 0, 0
    for region in json.loads(flow_bytes):
        for ins in region['instructions']:
            raw = bytes.fromhex(ins['hex'])
            start = slot_starts[ins['slot']] + ins['offset']
            assert disk[start:start + len(raw)] == raw
            checked += 1
            match = MEMORY_OPERAND.fullmatch(ins['operation'])
            if not match:
                continue
            absolute += 1
            address = int(match[2] or match[3], 16)
            size = 1 if (match[1] or match[4]) == 'A' else 2
            overlaps = defaultdict(list)
            for byte in range(size):
                touched = (address + byte) & 0xFFFF
                for index in hit_fields.get(touched, ()):
                    overlaps[index].append(touched)
            for index, touched_addresses in sorted(overlaps.items()):
                row = rows[index]
                owner_slot = contextual_owner_slot(ins, address)
                resolved_bytes = []
                for touched in touched_addresses:
                    owners = [owner for owner in active_allocations[owner_slot]
                              if owner['origin'] <= touched < owner['origin'] + owner['length']]
                    if len(owners) != 1:
                        continue
                    owner = owners[0]
                    first = slot_starts[owner_slot] + owner['offset']
                    assert sha256(disk[first:first + owner['length']]).hexdigest() == owner['sha256']
                    offset = first + touched - owner['origin']
                    same_field = any(instance['disk_offset'] <= offset < instance['disk_offset'] + instance['width']
                                     for instance in row['disk_instances'])
                    resolved_bytes.append(dict(address=touched, bank=2 if touched < 0xC000 else UPPER_BANK_BY_SLOT[owner_slot],
                        slot=owner_slot, path=owner['path'], disk_offset=offset, matches_field=same_field))
                if len(resolved_bytes) != len(touched_addresses):
                    context = 'unresolved_storage'
                elif any(item['matches_field'] for item in resolved_bytes):
                    context = 'field_in_documented_context'
                else:
                    context = 'other_storage_in_documented_context'
                contextual_counts[context] += 1
                rows[index]['absolute_address_candidates'].append(dict(region=region['name'], slot=ins['slot'],
                    pc=ins['address'], disk_offset=start, operation=ins['operation'], operand=address, width=size,
                    access='read' if match[1] else 'write', overlapping_addresses=touched_addresses,
                    context=context, resolved_bytes=resolved_bytes))
    profile_counts = defaultdict(int)
    fields_by_disk_byte = defaultdict(set)
    for row in rows:
        locations = {(item['disk_offset'], item['width']) for item in row['disk_instances']}
        if not locations:
            row['disk_value_profile'] = None
            profile_counts['no_bound_instance'] += 1
            continue
        widths = {width for _, width in locations}
        assert len(widths) == 1, (row['structure'], row['field'], widths)
        width, = widths
        values = defaultdict(int)
        for physical, _ in locations:
            values[int.from_bytes(disk[physical:physical + width], 'little')] += 1
            for byte_offset in range(physical, physical + width):
                fields_by_disk_byte[byte_offset].add((row['structure'], row['field']))
        ever_set = 0
        always_set = (1 << (8 * width)) - 1
        for value in values:
            ever_set |= value
            always_set &= value
        if len(locations) == 1:
            category = 'one_bound_instance'
        elif len(values) > 1:
            category = 'varying_values'
        elif ever_set:
            category = 'repeated_nonzero'
        else:
            category = 'repeated_zero'
        profile_counts[category] += 1
        row['disk_value_profile'] = dict(category=category, distinct_disk_locations=len(locations),
            value_counts={f'{value:0{2 * width}X}': values[value] for value in sorted(values)},
            always_set_mask=f'{always_set:0{2 * width}X}',
            varying_bit_mask=f'{ever_set ^ always_set:0{2 * width}X}')

    assert sum(profile_counts.values()) == len(rows)
    shared_disk_bytes = [dict(disk_offset=offset, fields=[f'{structure}.{field}'
                         for structure, field in sorted(fields)])
                         for offset, fields in sorted(fields_by_disk_byte.items()) if len(fields) > 1]
    confirmed_absolute_fields = [f"{row['structure']}.{row['field']}" for row in rows
                                 if any(candidate['context'] == 'field_in_documented_context'
                                        for candidate in row['absolute_address_candidates'])]
    return dict(original_sha256=digest, source_map_sha256=sha256(map_bytes).hexdigest(),
                archive_engine_driver_sha256=sha256(driver).hexdigest(),
                symbols_sha256=sha256(symbol_bytes).hexdigest(), control_flow_sha256=sha256(flow_bytes).hexdigest(),
                disk_ranges_checked=len(checked_fragments), registered_instructions_checked=checked,
                absolute_memory_instructions_checked=absolute,
                fields_with_disk_instances=sum(bool(row['disk_instances']) for row in rows),
                bound_disk_instances=sum(len(row['disk_instances']) for row in rows),
                unbound_instance_mentions=sum(len(row['instances_without_disk_binding']) for row in rows),
                fields_with_address_candidates=sum(bool(row['absolute_address_candidates']) for row in rows),
                address_candidates=sum(len(row['absolute_address_candidates']) for row in rows),
                contextual_candidate_counts=dict(contextual_counts),
                fields_with_address_match_in_documented_context=confirmed_absolute_fields,
                disk_value_profile_counts=dict(sorted(profile_counts.items())),
                unique_bound_disk_bytes=len(fields_by_disk_byte),
                disk_bytes_shared_by_open_fields=shared_disk_bytes,
                open_storage_union=compare_open_storage(reports, disk, slot_starts, map_bytes, fields_by_disk_byte),
                disk_value_profiles_include_runtime_values=False,
                address_match_proves_bank_or_field_usage=False, runtime_instances_covered=False)


def compare_open_storage(reports, disk, slot_starts, map_bytes, fields_by_disk_byte):
    """Свести три списка по физическим байтам. Совпадение адресов Z80 здесь не используется."""
    resources = (reports / 'ResourceSemanticLimits.json').read_bytes()
    ranges = (reports / 'UnclassifiedRangeReferences.json').read_bytes()
    groups, gaps = json.loads(resources), json.loads(ranges)
    assert groups['source_map_sha256'] == gaps['source_map_sha256'] == sha256(map_bytes).hexdigest()
    assert groups['original_disk_sha256'] == sha256(disk).hexdigest()
    # Для неопознанных диапазонов сверяем границы и байты исходного TRD.
    unclassified = set()
    for row in gaps['entries']:
        start = slot_starts[row['slot']] + row['offset']
        end = start + row['length']
        assert 0 <= start < end <= len(disk)
        assert sha256(disk[start:end]).hexdigest() == row['sha256']
        unclassified.update(range(start, end))
    assert len(unclassified) == gaps['unclassified_bytes'] == groups['unclassified_bytes']
    assert len(gaps['entries']) == gaps['ranges'] == groups['unclassified_ranges']
    # Одно и то же поле может присутствовать в нескольких группах и ещё иметь копии вне них.
    grouped, shared_fields, overlaps = set(), set(), []
    for group in groups['groups']:
        offsets = set()
        for row in group['original_disk_ranges']:
            start = slot_starts[row['slot']] + row['file_offset']
            end = start + row['bytes']
            assert start == row['disk_offset'] and 0 <= start < end <= len(disk)
            offsets.update(range(start, end))
        assert len(offsets) == group['physical_bytes'] and offsets.isdisjoint(grouped)
        grouped.update(offsets)
        common = offsets.intersection(fields_by_disk_byte)
        if common:
            names = {name for offset in common for name in fields_by_disk_byte[offset]}
            shared_fields.update(names)
            overlaps.append(dict(group=group['name'], bytes=len(common),
                fields=sorted(f'{structure}.{field}' for structure, field in names)))
    assert len(grouped) == groups['classified_format_or_extent_bytes_with_unproved_game_use']
    assert grouped.isdisjoint(unclassified)
    field_bytes = set(fields_by_disk_byte)
    outside = {name for offset in field_bytes - grouped for name in fields_by_disk_byte[offset]}
    return dict(resource_report_sha256=sha256(resources).hexdigest(),
                unclassified_report_sha256=sha256(ranges).hexdigest(),
                resource_bytes=len(grouped), unclassified_bytes=len(unclassified),
                field_bytes_in_resources=len(field_bytes & grouped),
                field_bytes_in_unclassified=len(field_bytes & unclassified),
                fields_in_resources=len(shared_fields), fields_also_outside_resources=len(shared_fields & outside),
                resource_overlaps=overlaps, unique_disk_bytes=len(field_bytes | grouped | unclassified))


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

    # контекстное имя поля не должно скрывать чтение или запись в общем физическом байте
    roles = record_role_offsets(symbols)
    targets = [i for i,row in enumerate(rows) if (row['structure'],row['field'])==('FActionRecord','Unknown11')]
    assert len(targets)<=1
    const_path = ROOT/'Includes/Const/Include.inc'
    found_roles = set()
    for number, code, _, modules in modules_and_lines(texts[const_path]):
        m = re.fullmatch(r'(\w+)\s+equ\s+FActionRecord\.Unknown11',code.strip(),re.I)
        if not m:
            continue
        name = '.'.join((*modules,m[1]))
        assert name.upper() in roles and name not in found_roles
        found_roles.add(name)
        for i in targets:
            rows[i]['qualified_names'] = sorted([*rows[i]['qualified_names'],name])
            aliases[name.upper()].add(i)
        verified_equ_aliases.append(dict(name=name,offset=roles[name.upper()],
            declaration_path=const_path.relative_to(ROOT).as_posix(),declaration_line=number,
            physical_field='FActionRecord.Unknown11',structure='FActionRecord',field='Unknown11',
            scope='role_of_physical_field_by_caller',field_in_current_open_remainder=bool(targets)))
    assert {name.upper() for name in found_roles}==set(roles)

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
    original_storage = inspect_original_storage(rows, symbols)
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
        fields=rows, original_storage=original_storage, numeric_indexed_indirect_block_stack_and_generated_accesses_resolved=False,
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
