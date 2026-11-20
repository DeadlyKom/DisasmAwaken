"""Два группирующих переноса RebuildInterface и связанные индексы.

Документация: ../../../Docs/MoveDrawItem.md#группировка-при-перестроении-интерфейса
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckIntro import ROOT


def physical(address, upper):
    assert 0x4000 <= address <= 0xFFFF
    return (5 if address < 0x8000 else 2 if address < 0xC000 else upper, address & 0x3FFF)


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    inputs = {}

    def read(name):
        raw = (reports / name).read_bytes()
        inputs[name] = sha256(raw).hexdigest()
        return json.loads(raw)

    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow = read('ControlFlow.json')
    functions = read('Functions.json')
    binding = read('StationBootBoundItemIndicesVerification.json')
    previous = read('WindowIconBoundIndicesVerification.json')
    combined = read('StationCombinedDrawTailVerification.json')
    assert previous['passed'] and combined['passed']
    assert previous['control_flow_sha256'] == inputs['ControlFlow.json']
    code = {row['address']: row for group in flow if group['name'] == 'Station'
            for row in group['instructions']}
    path = 'Source/Station/RebuildInterface.asm'
    owners = [row for row in functions if row['region'] == 'Station' and row['path'] == path]
    assert len(owners) == 1
    owner = owners[0]
    rows = [row for row in code.values() if row['slot'] == owner['slot']
            and owner['offset'] <= row['offset'] < owner['end_offset']]
    # Проверка исходного тела и команд, задающих голову, порядок обхода и оба диапазона.
    for row in rows:
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
    expected = {
        0x9CA5: 'LD HL,#F3DE', 0x9CB1: 'PUSH HL', 0x9CB2: 'POP IX',
        0x9CB9: 'CP (IX+#01)', 0x9CBC: 'JR Z,#9D0F',
        0x9CC0: 'CP (IX+#03)', 0x9CC3: 'JR Z,#9D0F',
        0x9CDA: 'INC IX', 0x9CDC: 'INC IX', 0x9CDE: 'JR NZ,#9CBE',
        0x9CE1: 'LD HL,(#9CA6)', 0x9CE4: 'LD BC,#007F',
        0x9CE7: 'ADD HL,BC', 0x9CE8: 'LD D,H', 0x9CE9: 'LD E,L',
        0x9CEA: 'INC DE', 0x9CEB: 'INC DE', 0x9CEC: 'LD BC,#0080', 0x9CEF: 'LDDR',
        0x9CF8: 'PUSH IX', 0x9CFA: 'POP HL', 0x9CFB: 'LD D,H', 0x9CFC: 'LD E,L',
        0x9CFD: 'INC HL', 0x9CFE: 'INC HL', 0x9CFF: 'LD BC,#0080', 0x9D02: 'LDIR',
    }
    for pc, operation in expected.items():
        assert code[pc]['operation'] == operation, (pc, code[pc]['operation'])
    fields = {physical(item['operand'] + byte, 0)
              for item in binding['bound_draw_handlers'] for byte in (0, 1)}
    assert len(fields) == 92
    assert all(item['operand'] + 1 < 0xC000 for item in binding['bound_draw_handlers'])
    head = 0xF3DE
    right_destination = (head + 2, head + 129)
    destinations = set(range(right_destination[0], right_destination[1] + 1))
    left_geometries = 0
    maximum_read = maximum_write = head
    # Проверка каждой рассматриваемой позиции для условного списка из 0..63 указателей.
    for count in range(64):
        for position in range(max(0, count - 1)):
            ix_after_increment = head + 2 * (position + 1)
            source = (ix_after_increment + 2, ix_after_increment + 129)
            destination = (ix_after_increment, ix_after_increment + 127)
            assert source[1] - source[0] + 1 == destination[1] - destination[0] + 1 == 128
            destinations.update(range(destination[0], destination[1] + 1))
            maximum_read = max(maximum_read, source[1])
            maximum_write = max(maximum_write, destination[1])
            left_geometries += 1
    assert left_geometries == 1953
    assert (maximum_read, maximum_write) == (0xF4DB, 0xF4D9)
    # Проверка физического совпадения, включая наложение верхнего окна на банки 5 и 2.
    alias_profiles = []
    for upper in range(8):
        hits = [dict(destination=address, bank=upper, fixed_address=0x4000 + (address & 0x3FFF))
                for address in sorted(destinations) if physical(address, upper) in fields]
        alias_profiles.append(dict(upper_bank=upper, hits=hits))
    assert not alias_profiles[0]['hits']
    assert [profile['upper_bank'] for profile in alias_profiles if profile['hits']] == [5]
    assert alias_profiles[5]['hits'] == [
        dict(destination=0xF493, bank=5, fixed_address=0x7493),
        dict(destination=0xF494, bank=5, fixed_address=0x7494)]
    limit = combined['rebuild_at_structural_limit']
    assert limit['maximum_tested_entries'] == 63
    assert limit['cases'][-1]['read_end_exclusive'] == maximum_read + 1
    assert limit['cases'][-1]['write_end_exclusive'] == maximum_write + 1
    sites = (0x9CEF, 0x9D02)
    remaining = [row for row in previous['remaining_block_sites'] if row['PC'] not in sites]
    assert len(remaining) == 5
    result = dict(passed=True, method='original_instruction_backed_conditional_interval_analysis',
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], input_report_sha256=inputs,
        checked_source_path=path, checked_source_sha256=sha256((ROOT / path).read_bytes()).hexdigest(),
        original_instructions_checked=len(rows), newly_covered_block_sites=list(sites),
        required_head_operand=head, count_domain=[0, 63], LDIR_geometries=left_geometries,
        LDDR_destination=list(right_destination), LDIR_maximum_source=maximum_read,
        LDIR_maximum_destination=maximum_write, physical_upper_pages_checked=8,
        physical_alias_profiles=alias_profiles, required_upper_bank=0,
        arbitrary_upper_bank_disjointness=False,
        bound_index_bytes=len(fields), no_physical_index_overlap_under_preconditions=True,
        preconditions=['upper window keeps station bank 0 throughout both block transfers',
                       'HeadOperand stays F3DE', 'list has at most 63 pointers and an accessible high-byte-1 terminator',
                       'IX advances through the aligned entries and no external writer changes the list during grouping'],
        all_head_operand_writers_or_global_list_invariant_proved=False,
        stack_and_callees_and_wrapper_opcode_writes_excluded=False,
        all_group_orders_symbolically_executed=False, new_CPU_execution=False,
        existing_CPU_limit_report_used_only_for_boundary_agreement=True,
        covered_block_sites_under_stated_conditions=previous['covered_block_sites_under_stated_conditions'] + 2,
        remaining_block_sites=remaining, whole_station_list_invariant_or_tail_unused_proved=False,
        assembly_executed=False, native_execution=False)
    (reports / 'RebuildBlockIndexWritesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, LDIR_geometries=left_geometries,
                         maximum_destination=hex(maximum_write), remaining_block_sites=len(remaining))))


if __name__ == '__main__':
    inspect()
