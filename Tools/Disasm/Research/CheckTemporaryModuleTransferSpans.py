"""Проверка прямых блоковых переносов, пересекающих окна старого загрузчика."""
from collections import Counter
from hashlib import sha256
import json
import re

from CheckIntro import ROOT, execute, original_memory
from CheckStationFlightCycle import DISK, payload


PAIRS = ('HL', 'DE', 'BC')
BLOCK_COPY = ('LDI', 'LDD', 'LDIR', 'LDDR')
WINDOWS = {'fixed_wrapper': (0x5DA0, 0x5EDB), 'fixed_saved_context': (0x5EDB, 0x5F5D),
           'banked_wrapper': (0xDADE, 0xDB5D), 'banked_saved_context': (0xDC19, 0xDC9B),
           'current_font': (0xC600, 0xC870), 'viewport_code_prefix': (0xC870, 0xCA00)}
OPERANDS = {'copy_length': (0x5DC3, 0x5DC5), 'banked_length': (0xDB01, 0xDB03),
            'saved_sp': (0x5E33, 0x5E35), 'legacy_disk_position_and_count': (0x5E20, 0x5E24)}


def interval(start, size, direction):
    begin = (start - size + 1) & 0xFFFF if direction < 0 else start
    end = begin + size
    return [(begin, end)] if end <= 65536 else [(begin, 65536), (0, end - 65536)]


def intersections(start, size, direction):
    result = {}
    for label, (left, right) in WINDOWS.items():
        overlaps = [(max(left, begin), min(right, end)) for begin, end in interval(start, size, direction)
                    if begin < right and end > left]
        if overlaps:
            result[label] = overlaps
    return result


def transfer(row, state, region):
    opcode = row['operation']
    source, target, count = (state[pair] for pair in PAIRS)
    direction = -1 if opcode in ('LDD', 'LDDR') else 1
    repeats = opcode in ('LDIR', 'LDDR')
    size = (None if count is None else count or 65536) if repeats else 1
    result = dict(region=region, slot=row['slot'], pc=row['address'], disk_file_offset=row['offset'],
                  operation=opcode, source=source, target=target, size=size, direction=direction)
    if size is not None:
        result['source_windows'] = intersections(source, size, direction) if source is not None else {}
        result['target_windows'] = intersections(target, size, direction) if target is not None else {}
    state['HL'] = (source + size * direction) & 65535 if source is not None and size is not None else None
    state['DE'] = (target + size * direction) & 65535 if target is not None and size is not None else None
    state['BC'] = 0 if repeats else (count - 1) & 65535 if count is not None else None
    return result


def update(operation, state):
    if literal := re.fullmatch(r'LD (HL|DE|BC),#([0-9A-F]{4})', operation):
        state[literal[1]] = int(literal[2], 16)
    elif operation == 'EX DE,HL':
        state['DE'], state['HL'] = state['HL'], state['DE']
    elif shift := re.fullmatch(r'(INC|DEC) (HL|DE|BC)', operation):
        pair = shift[2]
        if state[pair] is not None:
            state[pair] = (state[pair] + (1 if shift[1] == 'INC' else -1)) & 65535
    elif re.fullmatch(r'(?:LD (?:\([^)]*\)|A|SP|IX|IY),.+|PUSH \w+|OUT .+|DI|EI|NOP|XOR A|OR A|AND #..)', operation):
        pass
    else:
        # Не переносим факты через вызовы, развилки и неподдерживаемые изменения регистров.
        state.update(dict.fromkeys(PAIRS))


def scan(flow):
    for region in flow:
        targets = set(region['roots']) | set(region['calls']) | set(region['branches'])
        targets.update(block['origin'] for block in region['blocks'])
        previous = None
        state = dict.fromkeys(PAIRS)
        for row in region['instructions']:
            pc = row['address']
            if pc in targets or previous != (row['slot'], row['offset'], pc):
                state.update(dict.fromkeys(PAIRS))
            length = len(bytes.fromhex(row['hex']))
            previous = row['slot'], row['offset'] + length, (pc + length) & 65535
            if row['operation'] in BLOCK_COPY:
                yield transfer(row, state, region['name'])
            else:
                update(row['operation'], state)


def direct_stores(flow):
    for region in flow:
        for row in region['instructions']:
            match = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|HL|DE|BC|IX|IY|SP)', row['operation'])
            if match is None:
                continue
            address = int(match[1], 16)
            size = 1 if match[2] == 'A' else 2
            hits = [name for name, (start, end) in OPERANDS.items()
                    if any(start <= ((address + offset) & 65535) < end for offset in range(size))]
            if hits:
                yield dict(region=region['name'], slot=row['slot'], pc=row['address'],
                           instruction=row['operation'], operand_names=hits)


def check_intro_overlap(transfers):
    copy = next(row for row in transfers if (row['region'], row['pc']) == ('Intro', 0x650A))
    source, target, count = (copy[name] for name in ('source', 'target', 'size'))
    assert (source, target, count) == (0x65B7, 0x5D3B, 256)
    memory = original_memory()
    expected = bytes(memory[source:source + count])
    execute(memory, {'PC': 0x6500}, stop=0x650C)
    assert bytes(memory[target:target + count]) == expected
    assert bytes(memory[0x5DA0:0x5DA6]) == bytes.fromhex('46 43 3E 16 11 FF')
    assert bytes(memory[0x5DC3:0x5DC5]) == b'\x67\x11'
    assert bytes(memory[0x5E33:0x5E35]) == b'\x3F\x32'
    return dict(pc=0x650A, source=source, target=target, bytes_copied=count,
                wrapper_prefix_hex=bytes(memory[0x5DA0:0x5DA6]).hex(),
                length_position_hex=bytes(memory[0x5DC3:0x5DC5]).hex(),
                saved_sp_position_hex=bytes(memory[0x5E33:0x5E35]).hex())


def inspect_wrapper_copies(flow):
    base = 0xDADE
    original = payload(23)[:127]
    controls = next(region for region in flow if region['name'] == 'Controls')
    code = [row for row in controls['instructions'] if base <= row['address'] < base + len(original)]
    assert b''.join(bytes.fromhex(row['hex']) for row in code) == original
    instructions = {row['address']: row['operation'] for row in code}
    pages = ((0xDAE9, 0xDAE4, 0x16), (0xDAFA, 0xDAF8, 0x11), (0xDB2F, 0xDB2D, 0x16),
             (0xDB40, 0xDB3E, 0x10), (0xDB49, 0xDB47, 0x11))
    assert {pc for pc, op in instructions.items() if op == 'OUT (C),A'} == {pc for pc, _, _ in pages}
    assert all(instructions[load] == f'LD A,#{value:02X}' for _, load, value in pages)
    assert [instructions[pc] for pc in (0xDB06, 0xDB07, 0xDB15, 0xDB16, 0xDB17, 0xDB1A)] == [
        'PUSH BC', 'PUSH DE', 'POP HL', 'POP BC', 'LD DE,#6400', 'PUSH DE']
    assert [instructions[pc] for pc in (0xDB20, 0xDB26, 0xDB43, 0xDB4C, 0xDB5A)] == [
        'CALL #AB23', 'CALL #6500', 'CALL #D10A', 'CALL #C870', 'JP #6000']
    source_and_target = {
        0xDAF5: (0x8C00, 0xC000, 0x3400), 0xDB08: (0xC600, 0x8000, 0),
        0xDB13: (0x6000, 0xE000, 0x2000), 0xDB1B: (0x8000, 0x6400, 0),
        0xDB3B: (0xC000, 0x8C00, 0x3400), 0xDB58: (0xE000, 0x6000, 0x2000),
    }
    copies = [row for row in scan([controls]) if base <= row['pc'] < base + len(original)]
    assert [row['pc'] for row in copies] == list(source_and_target)
    records = []
    for row in copies:
        pc = row['pc']
        source, target, count = source_and_target[pc]
        expected = (None, target, None) if pc == 0xDB1B else (source, target, count or 65536)
        assert (row['source'], row['target'], row['size']) == expected
        upper_bank = next(value & 7 for out, _, value in reversed(pages) if out < pc)
        source_bank = upper_bank if source >= 0xC000 else 2 if source >= 0x8000 else 5
        target_bank = upper_bank if target >= 0xC000 else 2 if target >= 0x8000 else 5
        records.append(dict(pc=pc, file_offset=pc - base, source=source, source_bank=source_bank,
                            destination=target, destination_bank=target_bank, initial_BC=count,
                            count_source='PackedLength' if count == 0 else 'literal',
                            transfers_if_opcode_survives=count or 65536))
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                original_wrapper_sha256=sha256(original).hexdigest(), copies=records,
                direct_entry_only_until_first_OUT=True, later_bank_transfers_require_fixed_copy=True,
                bank_numbers_apply_to_start_addresses_only=True, zero_length_does_not_guarantee_completion=True,
                assembly_executed=False, native_execution=False)


def main():
    reports = ROOT / 'Tools/Disasm/Reports'
    flow = json.loads((reports / 'ControlFlow.json').read_bytes())
    transfers = list(scan(flow))
    matches = [row for row in transfers if row.get('source_windows') or row.get('target_windows')]
    stores = list(direct_stores(flow))
    assert {(row['region'], row['pc'], row['instruction']) for row in stores} == {
        ('Help', 0xDB57, 'LD (#DB01),A'), ('ActionBoot', 0x4267, 'LD (#5E20),HL'),
        ('ActionBoot', 0x426A, 'LD (#5E23),A'), ('Controls', 0xDAE0, 'LD (#5E33),SP'),
    }
    wrapper_copies = {(row['region'], row['pc']) for row in matches if 'fixed_wrapper' in row['target_windows']}
    assert wrapper_copies == {('Intro', 0x650A), ('Controls', 0xDB08)}
    report = dict(passed=True, decoded_block_copies=len(transfers),
                  by_opcode=dict(Counter(row['operation'] for row in transfers)),
                  known_size_and_target=sum(row['size'] is not None and row['target'] is not None for row in transfers),
                  known_all_operands=sum(None not in (row['source'], row['target'], row['size']) for row in transfers),
                  matching_transfers=matches, overlapping_direct_stores=stores,
                  intro_overlap=check_intro_overlap(transfers), assumed_straight_line_only=True,
                  mutable_operands_and_selected_banks_inferred=False,
                  ordinary_game_caller_proved=False, assembly_executed=False)
    (reports / 'TemporaryModuleTransferSpansVerification.json').write_text(
        json.dumps(report, indent=2) + '\n', encoding='utf-8')
    (reports / 'TemporaryModuleWrapperTransfersInspection.json').write_text(
        json.dumps(inspect_wrapper_copies(flow), indent=2) + '\n', encoding='utf-8')
    for row in matches:
        print(f"{row['region']} #{row['pc']:04X} {row['operation']} "
              f"{row['source']!r} -> {row['target']!r}, {row['size']}: "
              f"{list(row['source_windows'])} -> {list(row['target_windows'])}")


if __name__ == '__main__':
    main()
