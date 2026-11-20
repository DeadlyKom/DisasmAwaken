"""Проверка команды i в исходном торговом сценарии, без сборки и исполнения.

Документация: ../../../Docs/StationTransportTradeTables.md#команда-i-в-неизменённом-торговом-сценарии
"""
from hashlib import sha256
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[3]
REPORT = 'Tools/Disasm/Reports/MarketScriptSecondaryTokenInspection.json'


def inspect_registered_writers(disk, manifest):
    """Отдельно учитываем банковые совпадения адресов, не объявляя их записями LANG."""
    reports = ROOT / 'Tools/Disasm/Reports'
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    mutation_bytes = (reports / 'ModifiedCode.json').read_bytes()
    flow = json.loads(flow_bytes)
    mutations = json.loads(mutation_bytes)
    entries = {row['slot']: row for row in manifest['entries']}
    checked = 0
    stores = 0
    aliases = []
    for region in flow:
        for row in region['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            checked += 1
            match = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|HL|DE|BC|SP|IX|IY)', row['operation'])
            if not match:
                continue
            stores += 1
            target = int(match[1], 16)
            size = 1 if match[2] == 'A' else 2
            if any(0xCA8F <= ((target + index) & 0xFFFF) < 0xCF18 for index in range(size)):
                aliases.append(dict(region=region['name'], pc=row['address'],
                    slot=row['slot'], operation=row['operation'], target=target, size=size))
    text_stores = [row for row in aliases if row['region'] == 'Text']
    registered = [row for row in mutations if row.get('target_slot') == 5
                  and row['target'] < 0xCF18 and row['target'] + row['size'] > 0xCA8F]
    assert not text_stores and not registered
    return dict(control_flow_sha256=sha256(flow_bytes).hexdigest(),
        modified_code_sha256=sha256(mutation_bytes).hexdigest(),
        original_instructions_checked=checked, absolute_LD_stores_checked=stores,
        numeric_address_overlaps_in_other_regions=aliases,
        Text_absolute_LD_stores_touching_script=text_stores,
        registered_modified_code_writes_touching_LANG_script=registered,
        registered_mutation_count=len(mutations),
        other_region_bank_contexts_exhausted=False,
        indirect_indexed_stack_and_block_writes_exhausted=False,
        runtime_script_immutability_proved=False)


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    assert manifest['sha256'] == '55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    source_map = json.loads((ROOT / 'Tools/Disasm/Reports/SourceMap.json').read_bytes())
    source_path = 'Source/Text/Data/MarketScript.asm'
    span = next(row for row in source_map if row['path'] == source_path)
    entry = next(row for row in manifest['entries'] if row['slot'] == span['slot'])
    assert (span['slot'], span['origin'], span['length']) == (5, 0xCA8F, 1161)
    start = entry['offset'] + span['offset']
    original = disk[start:start + span['length']]

    # Проверяем сохранённые DB, не вызывая ассемблер или сборочные сценарии.
    rebuilt = bytearray()
    for line in (ROOT / source_path).read_text(encoding='utf-8-sig').splitlines():
        match = re.match(r'^\s*(?:\w+:\s*)?DB\s+(.+)$', line, re.I)
        if not match:
            continue
        text = match[1].split(';', 1)[0].strip()
        tokens = list(re.finditer(r'"([^"\r\n]*)"|#([0-9A-Fa-f]{2})', text))
        # Отказываемся от неподдерживаемых выражений вместо их молчаливого пропуска.
        assert re.sub(r'"[^"\r\n]*"|#[0-9A-Fa-f]{2}|[,\s]', '', text) == ''
        for token in tokens:
            if token[1] is not None:
                rebuilt.extend(token[1].encode('ascii'))
            else:
                rebuilt.append(int(token[2], 16))
    assert bytes(rebuilt) == original
    assert original[-1] == 0 and 0 not in original[:-1]
    assert original.count(0x69) == 0

    # Связываем отсутствие байта именно с физическими читателем и писателем i.
    lang = disk[entry['offset']:entry['offset'] + entry['length']]
    bindings = []
    for role, first, count, handler in (
        ('reader', 0xC983, 36, 0xC1E6),
        ('writer', 0xCA3D, 7, 0xC6E4),
    ):
        rows = [(first + 3 * index, lang[first - 0xC000 + 3 * index:first - 0xC000 + 3 * index + 3])
                for index in range(count)]
        matches = [(address, raw) for address, raw in rows if raw[0] == 0x69]
        assert len(matches) == 1
        address, raw = matches[0]
        assert int.from_bytes(raw[1:], 'little') == handler
        bindings.append(dict(role=role, address=address, raw=raw.hex(), handler=handler))

    result = dict(
        original_disk_sha256=manifest['sha256'], source=source_path,
        source_sha256=sha256((ROOT / source_path).read_bytes()).hexdigest(),
        inspection_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        slot=5, origin=span['origin'], length=len(original), disk_offset=start,
        script_bytes_sha256=sha256(original).hexdigest(),
        source_DB_matches_original=True, first_NUL_offset=len(original) - 1,
        registered_writer_inspection=inspect_registered_writers(disk, manifest),
        lower_i_count=original.count(0x69), upper_I_count=original.count(0x49),
        original_token_bindings=bindings,
        literal_i_dispatch_from_unchanged_script_excluded=True,
        computed_or_indirect_accesses_exhausted=False,
        runtime_script_writers_exhausted=False,
        all_speed_field_consumers_exhausted=False,
        CPU_execution_performed=False, build_performed=False, native_run_performed=False,
    )
    (ROOT / REPORT).write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('MarketScript: 1161 исходный байт совпал, команда i отсутствует, обе привязки проверены')
    return result


if __name__ == '__main__':
    inspect()
