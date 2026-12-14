"""Текущая кодировка имён KARTA и система в строках абонентов.

Документация: ../../../Docs/AuxiliaryMapPoints.md#названия-систем-абонентов-и-текущая-karta
"""
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from ArchivedSourceInventory import ARCHIVE, ARCHIVE_SHA256
from CheckControlsArchivedHyperEffect import read_entry
from CheckDeletedArticleLoader import decode_hr21
from CheckRowHighlight import make_context
from CheckSystemName import Simulator, SliceableMemory, get_registers, PC, SP, D, E, put
from PackedResourceCodec import decode

ROOT = Path(__file__).resolve().parents[3]


def separator_paths(code):
    """Все собственные пути обычного возврата, дочерние CALL возвращаются по своим договорам."""
    body = {pc: row for pc, row in code.items() if 0xE6AB <= pc < 0xE6F6}
    stores = {}
    for pc, row in body.items():
        if row['operation'] in ('LD A,#2D', 'LD A,#2F'):
            following = pc + len(bytes.fromhex(row['hex']))
            assert body[following]['operation'] == 'LD (DE),A'
            stores[following] = (pc, row['operation'])
    assert len(stores) == 3
    bits = {pc: 1 << index for index, pc in enumerate(sorted(stores))}

    def walk(marked):
        pending, seen, exits = [(0xE6AB, 0)], set(), set()
        while pending:
            pc, mask = pending.pop()
            if (pc, mask) in seen:
                continue
            seen.add((pc, mask))
            row = body[pc]
            mask |= marked.get(pc, 0)
            operation = row['operation']
            following = pc + len(bytes.fromhex(row['hex']))
            if operation == 'RET':
                exits.add(mask)
            elif operation.startswith('JR NZ,#'):
                pending.extend(((int(operation.rsplit('#', 1)[1], 16), mask), (following, mask)))
            else:
                # Проверка отсутствия иных передач, которые могли бы обойти запись разделителя.
                assert not operation.startswith(('JP ', 'JR ', 'RET ', 'DJNZ ', 'RST '))
                if operation.startswith('CALL '):
                    assert operation in ('CALL #A390', 'CALL #E6F6')
                pending.append((following, mask))
        return exits, len(seen)

    exits, states = walk(bits)
    assert exits == {7}
    # Отрицательный контроль, пропуск любого обязательного события нарушает полную маску возврата.
    for omitted in bits:
        assert walk({pc: bit for pc, bit in bits.items() if pc != omitted})[0] != {7}
    return dict(separator_stores=[dict(PC=pc, value=0x2D if value[1] == 'LD A,#2D' else 0x2F)
                                  for pc, value in sorted(stores.items())], abstract_states=states,
        every_normal_return_executes_all_three_stores=True, omitted_store_controls_rejected=3,
        callee_normal_return_and_forward_only_decimal_output_required=True,
        IRQ_and_external_buffer_writers_excluded=True)


def compare_archived_name_format(current):
    """Сравнение архивного тела и таблицы префиксов, без исполнения старого CALL."""
    assert sha256(ARCHIVE.read_bytes()).hexdigest() == ARCHIVE_SHA256
    with ZipFile(ARCHIVE) as archive:
        origin, old, _ = read_entry(archive.read('awk6.trd'), b'KARTA   C')
    assert origin == 0xC000
    start, stop = 0xE6AB, 0xE779
    old_bytes = old[start - origin:stop - origin]
    new_bytes = current[start - origin:stop - origin]
    differences = [
        (start + index, before, after)
        for index, (before, after) in enumerate(zip(old_bytes, new_bytes))
        if before != after
    ]
    assert len(old_bytes) == len(new_bytes) == stop - start
    assert differences == [(0xE6B3, 0x88, 0x90), (0xE6B4, 0xA4, 0xA3)]
    assert old[0xE6B2 - origin] == new_bytes[0xE6B2 - start] == 0xCD
    return dict(member='awk6.trd', file='KARTA.C', address_range=[start, stop - 1],
                compared_bytes=len(old_bytes), differences=differences,
                prefix_bytes=87, decimal_formatter_bytes=44,
                archived_prefix_call_target=0xA488, current_prefix_call_target=0xA390)


def inspect_packed_names(disk, identity_rows, resource):
    stems = []
    for row in identity_rows[2:10]:
        surname = row['name'].split()[-1].lower()
        if surname in ('покровский', 'опорский'):
            surname = surname[:-2]
        stems.extend((surname, row['system'].lower()))
    needles = [value.encode('cp866') for value in stems]
    control = resource.decode('cp866').lower().encode('cp866')
    assert len(set(needles)) == 16 and all(control.count(needle) == 1 for needle in needles)
    with ZipFile(ARCHIVE) as archive:
        images = [('original.trd', disk), *((name, archive.read(name))
                   for name in sorted(archive.namelist()) if name.endswith('.trd'))]
    scans = []
    for name, image in images:
        streams, rejected = [], 0
        for marker in re.finditer(rb'HR|hr21', image):
            position = marker.start()
            old = marker[0] == b'hr21'
            field = position + (4 if old else 2)
            expanded = int.from_bytes(image[field:field + 2], 'little')
            packed = int.from_bytes(image[field + 2:field + 4], 'little')
            end = position + packed + (8 if old else 0)
            if not (7 <= expanded <= 65535 and packed >= 15 and end <= len(image)):
                rejected += 1
                continue
            try:
                data = decode_hr21(image[position:end]) if old else decode(image[position:end], image[end:end+2])['data']
            except (AssertionError, IndexError, ValueError):
                rejected += 1
                continue
            assert len(data) == expanded
            normalized = data.decode('cp866').lower().encode('cp866')
            matches = [stem for stem, needle in zip(stems, needles, strict=True) if needle in normalized]
            assert not matches, (name, position, matches)
            streams.append(dict(offset=position, codec=marker[0].decode('ascii'),
                                decoded_bytes=len(data), decoded_sha256=sha256(data).hexdigest()))
        scans.append(dict(image=name, streams=streams, rejected_header_candidates=rejected))
    assert [len(row['streams']) for row in scans] == [35, 5, 3, 0, 0, 19, 16]
    assert sum(stream['decoded_bytes'] for scan in scans for stream in scan['streams']) == 612935
    return dict(case_insensitive_CP866_fragments=stems, original_NABONS_positive_controls=len(needles),
                total_successful_streams=78, total_decoded_bytes=612935, matches=0, images=scans,
                other_formats_or_rendered_pixels_scanned=False)


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    _, source, banks = make_context()
    entry = entries[7]
    assert bytes(source) == disk[entry['offset']:entry['offset'] + len(source)]
    prefixes = bytes(source[0x2722:0x2779]).split(bytes([10]))
    assert prefixes[-1] == b'' and len(prefixes) == 17
    prefixes = prefixes[:-1]
    identity_bytes = (reports / 'MapCharacterTextIdentityVerification.json').read_bytes()
    identity = json.loads(identity_bytes)
    resource = (ROOT / identity['current_resource']).read_bytes()
    assert sha256(resource).hexdigest() == identity['current_resource_sha256']
    rows = []
    for row in identity['rows']:
        offset = row['original_disk_offset']
        raw = bytes.fromhex(row['bytes_hex'])
        assert disk[offset:offset + len(raw)] == raw
        name, system = raw.rstrip(bytes([13, 10])).split(bytes([2]))
        assert system.decode('cp866') == row['system']
        rows.append(dict(text_row=row['text_row'], system=system.decode('cp866'),
                         matches_current_prefix=system in prefixes,
                         contains_full_name_separators=b'-' in system and b'/' in system))
    assert len(rows) == 16
    assert not any(row['matches_current_prefix'] or row['contains_full_name_separators'] for row in rows)
    # Проверка исходного нулевого ключа, именно такие ключи сохранены в восьми дополнительных слотах.
    station = entries[4]
    keys = disk[station['offset'] + 0x397B:station['offset'] + 0x39A3]
    codes = disk[station['offset'] + 0x39A3:station['offset'] + 0x39AE]
    assert keys[8:] == bytes(32) and codes[2:10] == bytes([1]) * 8
    memory = SliceableMemory(banks=[bytearray(bank) for bank in banks], out7ffd=0x11)
    cpu = Simulator(memory)
    cpu.registers[:] = get_registers(dict(SP=0x7FFE, HL=0, DE=0, BC=0, IX=0x2468, IY=0x5C3A), None, False)
    put(memory, 0x7FFE, [255, 63])
    cpu.registers[PC] = 0xE6AB
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    code = {row['address']: row for region in json.loads(flow_bytes) for row in region['instructions']
            if region['name'] == 'Map' and 0xE6AB <= row['address'] < 0xE722
            or region['name'] == 'Station' and 0xA390 <= row['address'] < 0xA3A1}
    instructions = 0
    while cpu.registers[PC] != 0x3FFF:
        assert instructions < 3000
        # Проверка каждой исполняемой команды по её физическому дисковому владельцу.
        row = code[cpu.registers[PC]]
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw == bytes(memory[row['address']:row['address'] + len(raw)])
        cpu.run()
        instructions += 1
    assert cpu.registers[SP] == 0x8000
    end = cpu.registers[D] * 256 + cpu.registers[E]
    generated = bytes(memory[0x630B:end + 1])
    assert generated.startswith(prefixes[0] + b'-') and generated[-1] == 10
    assert b'/' in generated
    assert generated[:-1].decode('cp866') == 'Алфа-0/0-А'
    assert all(row['system'] != generated[:-1].decode('cp866') for row in rows)
    # Проверка физических байтов всего собственного графа, а не только нулевого CPU-профиля.
    for pc, row in code.items():
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
    separators = separator_paths(code)
    assert all('/' not in row['system'] for row in rows)
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], identity_report_sha256=sha256(identity_bytes).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), executed_instructions_physically_verified=True,
        full_name_separator_paths=separators,
        archived_name_format=compare_archived_name_format(bytes(source)),
        packed_character_name_scan=inspect_packed_names(disk, identity['rows'], resource),
        current_prefixes=[value.decode('cp866') for value in prefixes], subscriber_systems=rows,
        zero_key_slots=list(range(2, 10)), zero_key_name_hex=generated.hex(),
        zero_key_name=generated[:-1].decode('cp866'), CPU_instructions=instructions,
        name_format_is_not_a_character_slot_binding=True,
        alternative_naming_contexts_or_future_slot_writers_exhausted=False,
        gameplay_entities_established=False, CPU_execution=True, IRQ_executed=False,
        assembly_executed=False, native_execution=False)
    (reports / 'CharacterSystemNameCompatibilityVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(result['zero_key_name'], len(rows), 'subscriber systems compared')
    return result


if __name__ == '__main__':
    check()
