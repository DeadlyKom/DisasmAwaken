"""Абсолютные обращения и непосредственные указатели к четырём неизвестным байтам SAVE.

Документация: ../../../Docs/SavedStateLayout.md#абсолютные-обращения-к-неразмеченным-байтам
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from StationLegacyReturnPublication import inspect_delta


ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_raw = (reports / 'ControlFlow.json').read_bytes()
    publication = inspect_delta()
    assert publication['control_flow_sha256'] == sha256(flow_raw).hexdigest()
    flow = json.loads(flow_raw)
    canonical = [0x9904, 0x9905, 0x9907, 0x9909, 0x9C86, 0x9C87, 0x9C89, 0x9C8B]
    watched = set(canonical) | {address + 0x4000 for address in canonical}
    pointers_to_check = watched | {address - 1 for address in watched}
    pair = r'(?:HL|DE|BC|SP|IX|IY)'
    memory_sites, pointer_sites, branch_sites, adjacent_byte_sites = [], [], [], []
    adjacent_known = {0x9906, 0x9908, 0x9C88, 0x9C8A}
    adjacent_known |= {address + 0x4000 for address in adjacent_known}
    checked = 0
    for group in flow:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            checked += 1
            operation = row['operation']
            site = dict(region=group['name'], row=row)
            # Проверка адреса RAM отдельно от портов и целей переходов.
            if not operation.startswith(('IN ', 'OUT ')):
                for match in re.finditer(r'\(#([0-9A-F]{4})\)', operation):
                    address = int(match[1], 16)
                    word = re.fullmatch(r'LD ' + pair + r',\(#[0-9A-F]{4}\)|LD \(#[0-9A-F]{4}\),' + pair, operation)
                    touched = watched.intersection(range(address, address + (2 if word else 1)))
                    if touched:
                        memory_sites.append(dict(**site, touched=sorted(touched)))
                    if address in adjacent_known and not word:
                        adjacent_byte_sites.append(dict(**site, width=1, target=address))
            match = re.fullmatch(r'LD ' + pair + r',#([0-9A-F]{4})', operation)
            if match and int(match[1], 16) in pointers_to_check:
                pointer_sites.append(site)
            match = re.fullmatch(r'(?:CALL|JP|JR|DJNZ) (?:(?:[A-Z]+),)?#([0-9A-F]{4})', operation)
            if match and int(match[1], 16) in watched:
                branch_sites.append(site)
    assert checked == 50959 and not memory_sites
    assert [(site['region'], site['row']['address'], site['target']) for site in adjacent_byte_sites] == [
        ('Station', 0x7E7E, 0x9906), ('Station', 0x7E83, 0x9906),
        ('Map', 0xE830, 0x9908), ('Action', 0x7108, 0x9C8A), ('Action', 0x7127, 0x9C8A)]
    assert [(site['region'], site['row']['address'], site['row']['operation']) for site in pointer_sites] == [
        ('Map', 0xC40F, 'LD IX,#9905')]
    map_code = {row['address']: row for group in flow if group['name'] == 'Map' for row in group['instructions']}
    prefix = []
    pc = 0xC40F
    for expected in ('LD IX,#9905', 'LD BC,#0005'):
        row = map_code[pc]
        assert row['operation'] == expected
        prefix.append(row)
        pc += len(bytes.fromhex(row['hex']))
    row = map_code[pc]
    assert re.fullmatch(r'LD DE,\(#[0-9A-F]{4}\)', row['operation'])
    prefix.append(row)
    pc += len(bytes.fromhex(row['hex']))
    for expected in ('ADD IX,BC', 'LD A,(IX+#00)'):
        row = map_code[pc]
        assert row['operation'] == expected
        prefix.append(row)
        pc += len(bytes.fromhex(row['hex']))
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_raw).hexdigest(),
        legacy_return_publication=publication,
        original_instructions_checked=checked, canonical_addresses=canonical,
        canonical_and_upper_numeric_addresses=sorted(watched),
        absolute_memory_sites=memory_sites, immediate_pointer_sites=pointer_sites,
        byte_accesses_to_adjacent_known_values=adjacent_byte_sites,
        direct_control_targets_not_data_access=branch_sites,
        Map_initial_pointer_prefix=prefix, Map_first_indexed_read_address=0x990A,
        Map_first_read_is_not_unknown_SAVE_byte=True,
        all_indirect_or_block_accesses_excluded=False,
        pointer_loop_wrap_or_arbitrary_indirect_entry_excluded=False,
        numeric_upper_aliases_do_not_prove_runtime_bank=True,
        unknown_byte_roles_or_global_nonuse_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'SavedUnknownLiteralAliasesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Сверено', checked, 'инструкций, абсолютных обращений нет, один указатель до первой записи карты.')
    return result


if __name__ == '__main__':
    inspect()
