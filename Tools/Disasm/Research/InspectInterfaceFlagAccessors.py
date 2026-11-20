"""Прямые вызовы аксессоров полей интерфейса и сохранение бита 3 Flags.

Документация: ../../../Docs/ItemToggle.md
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckIntro import ROOT


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    calls, checked, station = [], 0, {}
    absolute_hits, absolute_count = [], 0
    codes = {}
    flag_addresses = {0xF101 + 16 * index: index for index in range(46)}
    absolute_pattern = re.compile(r'LD \(#([0-9A-F]{4})\),(A|BC|DE|HL|SP|IX|IY)$')
    for group in flow:
        rows = group['instructions']
        codes[group['name']] = {row['address']: row for row in rows}
        for index, row in enumerate(rows):
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            checked += 1
            if group['name'] == 'Station':
                station[row['address']] = row
            if absolute := absolute_pattern.fullmatch(row['operation']):
                address, register = int(absolute[1], 16), absolute[2]
                prefixes = {'A': '32', 'HL': '22', 'BC': 'ed43', 'DE': 'ed53',
                            'SP': 'ed73', 'IX': 'dd22', 'IY': 'fd22'}
                allowed = [bytes.fromhex(prefixes[register]) + address.to_bytes(2, 'little')]
                if register == 'HL':
                    allowed.append(bytes.fromhex('ed63') + address.to_bytes(2, 'little'))
                assert raw in allowed
                width = 1 if register == 'A' else 2
                absolute_count += 1
                hits = [dict(address=(address + i) & 65535, item_index=flag_addresses[(address + i) & 65535],
                             source_byte=i) for i in range(width) if (address + i) & 65535 in flag_addresses]
                if hits:
                    absolute_hits.append(dict(region=group['name'], PC=row['address'], target=address,
                        width=width, operation=row['operation'], touched_flags=hits))
            values = [int(value, 16) for value in re.findall(r'#([0-9A-F]{4})', row['operation'])]
            if not any(value in (0x9EEB, 0x9EED) for value in values):
                continue
            assert row['operation'] in ('CALL #9EEB', 'CALL #9EED'), row
            field = 4
            prefix = []
            if row['operation'] == 'CALL #9EED':
                cursor = index - 1
                following = row['address']
                while True:
                    previous = rows[cursor]
                    assert previous['address'] + len(bytes.fromhex(previous['hex'])) == following
                    prefix.append(previous['address'])
                    if previous['operation'] == 'XOR A':
                        field = 0
                        break
                    if value := re.fullmatch(r'LD A,#([0-9A-F]{2})', previous['operation']):
                        field = int(value.group(1), 16)
                        break
                    assert re.fullmatch(r'LD HL,\(#[0-9A-F]{4}\)', previous['operation']), previous
                    following, cursor = previous['address'], cursor - 1
            calls.append(dict(region=group['name'], PC=row['address'], slot=row['slot'], file_offset=row['offset'],
                operation=row['operation'], field_offset=field, constant_argument_prefix=sorted(prefix)))
    assert checked == 50957 and len(calls) == 21
    assert Counter(row['field_offset'] for row in calls) == {0: 10, 4: 9, 10: 1, 12: 1}
    assert station[0x9EEB]['hex'] == '3e04'
    # Проверка вычисления адреса поля до анализа младших разрядов, переполнение индекса сохраняется.
    field_ops = ['PUSH BC', 'ADD HL,HL', 'ADD HL,HL', 'ADD HL,HL', 'ADD HL,HL',
        'LD C,#FD', 'ADD A,C', 'LD C,A', 'LD A,#F0', 'ADC A,#00', 'LD B,A', 'ADD HL,BC',
        'OR A', 'POP BC', 'RET']
    pc = 0x9EED
    for operation in field_ops:
        assert station[pc]['operation'] == operation
        pc += len(bytes.fromhex(station[pc]['hex']))
    for index in range(65536):
        for field in (0, 4, 10, 12):
            address = (16 * index + 0xF0FD + field) & 65535
            assert (address & 15 == 1) == (field == 4)
    stores = {0x7E38: 'SET 0,(HL)', 0x7E42: 'RES 0,(HL)', 0x9EB3: 'LD (HL),A',
              0xA80C: 'RES 0,(HL)', 0xA81F: 'SET 0,(HL)'}
    for pc, operation in stores.items():
        assert station[pc]['operation'] == operation
    assert [station[pc]['operation'] for pc in (0x9EAC, 0x9EAD, 0x9EAF, 0x9EB1, 0x9EB3)] == [
        'LD A,(HL)', 'BIT 4,A', 'JR NZ,#9EC0', 'XOR #01', 'LD (HL),A']
    for flags in range(256):
        for changed in (flags | 1, flags & 254, flags ^ 1):
            assert changed & 8 == flags & 8
    assert absolute_count == 2514 and absolute_hits == [dict(region='Action', PC=0xE787,
        target=0xF1F0, width=2, operation='LD (#F1F0),HL',
        touched_flags=[dict(address=0xF1F1, item_index=15, source_byte=1)])]
    assert codes['Action'][0xF1EF]['operation'] == 'LD BC,#0000'
    # Проверка условных фиксированных назначений по ранее полученному доказательству, без запуска его CPU-моделей.
    fixed_path = reports / 'StationFixedBlockIndexWritesInspection.json'
    fixed_bytes = fixed_path.read_bytes()
    fixed = json.loads(fixed_bytes)
    assert fixed['passed'] and fixed['original_disk_sha256'] == manifest['sha256']
    assert fixed['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert fixed['source_script_sha256'] == sha256((Path(__file__).parent / 'InspectStationFixedBlockIndexWrites.py').read_bytes()).hexdigest()
    for name, key in (('Functions.json', 'functions_sha256'), ('ModifiedCode.json', 'modified_code_sha256')):
        assert fixed[key] == sha256((reports / name).read_bytes()).hexdigest()
    assert len(fixed['fixed_LDIR_sites']) == 23
    for row in fixed['fixed_LDIR_sites']:
        code = codes[row['region']]
        assert code[row['PC']]['operation'] == 'LDIR'
        assert code[row['DE_setup']]['operation'] == f"LD DE,#{row['destination']:04X}"
        assert code[row['BC_setup']]['operation'] == f"LD BC,#{row['length']:04X}"
        assert row['end_exclusive'] == row['destination'] + row['length'] <= 65536
        assert not any(row['destination'] <= address < row['end_exclusive'] for address in flag_addresses)
    result = dict(passed=True, source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_instructions_physically_checked=checked, direct_accessor_calls=calls,
        call_field_offset_counts=dict(sorted(Counter(row['field_offset'] for row in calls).items())),
        field_address_formula='(16*index + 0xF0FD + field_offset) & 65535',
        all_65536_indices_checked_for_four_original_field_offsets=True,
        flag_store_sites=[station[pc] for pc in sorted(stores)], bit3_preserved_by_three_store_transforms=True,
        absolute_store_count=absolute_count, absolute_numeric_flag_overlaps=absolute_hits,
        sole_absolute_overlap_is_Action_Component1_high_byte_in_separate_program_phase=True,
        fixed_block_report_sha256=sha256(fixed_bytes).hexdigest(),
        fixed_LDIR_sites_disjoint_from_flags_for_original_setups=fixed['fixed_LDIR_sites'],
        fixed_block_setup_conditions_including_fresh_boot_code_not_removed=True,
        all_other_block_destinations_and_opcode_mutations_exhausted=False,
        indirect_entry_prefix_bypass_other_store_and_stack_writers_exhausted=False,
        flag_bit3_globally_unused_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'InterfaceFlagAccessorsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, direct_calls=21, flag_store_sites=5, checked_field_addresses=262144)))
    return result


if __name__ == '__main__':
    inspect()
