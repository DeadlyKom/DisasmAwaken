"""Фиксированные назначения 23 LDIR и их пересечение со связанными индексами.

Документация: ../../../Docs/MoveDrawItem.md#фиксированные-блочные-переносы
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckMusic import PC, SP, Simulator, get_registers

ROOT = Path(__file__).resolve().parents[3]

FIXED = {
    ('StationBoot', 0x630A): (0x5801, 0x02FF), ('StationBoot', 0x6316): (0x4000, 0x02B5),
    ('StationBoot', 0x4009): (0x6322, 0x1C6A), ('StationBoot', 0x4021): (0xC001, 0x1AFF),
    **{('StationBoot', pc): (0x5CDD, 9) for pc in (0x4083, 0x409D, 0x40BA, 0x40D4, 0x4115, 0x412F)},
    ('StationBoot', 0x41A4): (0x8001, 0x0100),
    ('Station', 0x6E0C): (0x4000, 0x0200),
    ('Station', 0x7455): (0x5CDD, 9), ('Station', 0x74DE): (0x5CDD, 9),
    ('Station', 0x7E75): (0xD801, 0x02FF), ('Station', 0x7E90): (0x5801, 0x02FF),
    ('Station', 0x7EB0): (0x4000, 0x0200), ('Station', 0x7EBB): (0x4200, 0x0100),
    ('Station', 0x9ED1): (0x8601, 0x02FF), ('Station', 0x9EE5): (0x8501, 0x007F),
    ('Station', 0xA1EA): (0xD800, 0x0300), ('Station', 0xA255): (0xC000, 0x1800),
    ('Station', 0xA918): (0x9556, 0x003B),
}


def physical(address, upper_bank):
    assert address >= 0x4000
    return (5 if address < 0x8000 else 2 if address < 0xC000 else upper_bank, address & 0x3FFF)


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {e['slot']: e for e in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    binding_bytes = (reports / 'StationBootBoundItemIndicesVerification.json').read_bytes()
    items = json.loads(binding_bytes)['bound_draw_handlers']
    assert len(items) == 46 and all(0x4000 <= e['operand'] < 0xC000 - 1 for e in items)
    fields = {physical(e['operand'] + i, 0): e['index'] for e in items for i in range(2)}
    assert len(fields) == 92
    modified_bytes = (reports / 'ModifiedCode.json').read_bytes()
    modified = json.loads(modified_bytes)
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    inventory = []
    results = []
    # Проверка каждого блочного opcode и физических исходных непосредственных операндов.
    for group in flow:
        if group['name'] not in ('Station', 'StationBoot'):
            continue
        rows = group['instructions']
        for position, row in enumerate(rows):
            if row['operation'] not in ('LDI', 'LDIR', 'LDD', 'LDDR'):
                continue
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            owner, = [f for f in functions if f['region'] == group['name'] and f['slot'] == row['slot']
                      and f['offset'] <= row['offset'] < f['end_offset']]
            inventory.append(dict(region=group['name'], PC=row['address'], operation=row['operation'], function=owner['name']))
            key = group['name'], row['address']
            if key not in FIXED:
                continue
            destination, count = FIXED[key]
            assert row['operation'] == 'LDIR' and 0 < count and destination + count <= 65536
            setup = {}
            for previous in reversed(rows[max(0, position - 7):position]):
                match = re.fullmatch(r'LD (DE|BC),#([0-9A-F]{4})', previous['operation'])
                if match and match[1] not in setup:
                    setup[match[1]] = previous
                if len(setup) == 2:
                    break
            assert len(setup) == 2
            assert setup['DE']['operation'] == f'LD DE,#{destination:04X}'
            assert setup['BC']['operation'] == f'LD BC,#{count:04X}'
            first = min(setup['DE']['address'], setup['BC']['address'])
            path = [r for r in rows[max(0, position - 7):position] if first <= r['address'] < row['address']]
            for step in path:
                assert (re.fullmatch(r'LD (?:HL|DE|BC),#[0-9A-F]{4}', step['operation'])
                        or re.fullmatch(r'LD \(HL\),(?:L|#[0-9A-F]{2})', step['operation'])
                        or step['operation'] == 'PUSH DE'), (key, step)
            for step in path:
                body = bytes.fromhex(step['hex'])
                start = entries[step['slot']]['offset'] + step['offset']
                assert disk[start:start + len(body)] == body
            # Проверка зарегистрированных изменений непосредственных DE/BC, условие фиксированности не подменяется именем.
            setup_mutations = []
            for register, setup_row in setup.items():
                operand_offsets = {setup_row['offset'] + 1, setup_row['offset'] + 2}
                for mutation in modified:
                    if (mutation['target_slot'] == setup_row['slot'] and operand_offsets.intersection(
                            range(mutation['target_offset'], mutation['target_offset'] + mutation['size']))):
                        setup_mutations.append(dict(register=register, writer_region=mutation['region'],
                            writer=mutation['writer'], target=mutation['target']))
            if key == ('StationBoot', 0x630A):
                assert {(m['register'], m['writer_region'], m['writer'], m['target']) for m in setup_mutations} == {
                    ('DE', 'StationBoot', 0x428C, 0x6304), ('BC', 'StationBoot', 0x41E6, 0x6307)}
            else:
                assert not setup_mutations
            hits = set()
            byte_hits = set()
            for bank in range(8):
                for address in range(destination, destination + count):
                    point = physical(address, bank)
                    if point in fields:
                        hits.add(fields[point])
                        byte_hits.add(point)
            if key == ('StationBoot', 0x4009):
                assert len(hits) == 43 and len(byte_hits) == 86
            else:
                assert not hits, (key, hits)
            results.append(dict(region=key[0], PC=key[1], function=owner['name'], destination=destination,
                length=count, end_exclusive=destination + count,
                DE_setup=setup['DE']['address'], BC_setup=setup['BC']['address'],
                registered_setup_mutations=setup_mutations,
                fresh_original_source_required=key == ('StationBoot', 0x630A),
                intersecting_bound_indices=sorted(hits), intersecting_operand_bytes=len(byte_hits)))
    assert len(inventory) == 296 and len(results) == len(FIXED) == 23
    class BootMemory(list):
        recording = False

        def __setitem__(self, address, value):
            if self.recording and isinstance(address, int) and 0x4000 <= address < 0xC000:
                point = physical(address, 0)
                if point in fields:
                    self.index_writes.append((self.cpu.registers[PC], address, value))
            super().__setitem__(address, value)

    memory = BootMemory([0] * 65536)
    station = entries[4]
    memory[0x6000:0x10000] = disk[station['offset']:station['offset'] + station['length']]
    cpu = Simulator(memory, config={'fast_ldir': False, 'fast_djnz': False})
    memory.cpu = cpu
    memory.index_writes = []
    memory.recording = True
    cpu.registers[:] = get_registers(dict(PC=0x6300, SP=0x5FFF), None, False)
    first_clear = None
    # Исполнение свежего bootstrap до завершения переноса ядра, поздние писатели 6304/6307 ещё не достигаются.
    for _ in range(20000):
        pc = cpu.registers[PC]
        if pc == 0x400B:
            break
        assert pc not in (0x41E6, 0x428C)
        if pc == 0x630A and first_clear is None:
            first_clear = dict(destination=cpu.registers[4] * 256 + cpu.registers[5],
                count=cpu.registers[2] * 256 + cpu.registers[3])
        cpu.run()
    else:
        raise AssertionError('bootstrap_core_copy_limit')
    memory.recording = False
    assert first_clear == dict(destination=0x5801, count=0x02FF)
    assert cpu.registers[SP] == 0x5FFF
    assert len(memory.index_writes) == 86
    assert all(pc == 0x4009 and value == 0 for pc, _, value in memory.index_writes)
    assert len({address for _, address, _ in memory.index_writes}) == 86
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(functions_bytes).hexdigest(),
        modified_code_sha256=sha256(modified_bytes).hexdigest(), boot_binding_report_sha256=sha256(binding_bytes).hexdigest(),
        block_sites=len(inventory), block_inventory=inventory,
        block_counts=dict(Counter(r['operation'] for r in inventory)), fixed_LDIR_sites=results,
        all_eight_upper_RAM_bank_aliases_checked=True,
        only_core_relocation_4009_overlaps_bound_operands=True,
        core_relocation_happens_before_binding=True,
        immediate_setup_must_execute_before_initial_LDIR=True,
        bootstrap_630A_proof_applies_before_later_41E6_and_428C_writers=True,
        fresh_bootstrap_CPU_start=0x6300, fresh_bootstrap_CPU_stop=0x400B,
        bootstrap_first_attribute_clear_observed=first_clear,
        bootstrap_actual_index_byte_writes=memory.index_writes,
        bootstrap_core_copy_86_actual_zero_writes=True,
        late_6304_6307_writers_not_executed_in_bootstrap_prefix=True,
        other_instructions_in_setup_or_indirect_operand_mutations_exhausted=False,
        remaining_block_sites_not_excluded_by_this_fixed_range_proof=273,
        whole_bound_index_immutability_or_station_tail_unused_proved=False,
        CPU_execution=True, only_fresh_bootstrap_prefix_CPU_executed=True,
        other_fixed_block_sites_CPU_executed=False, physical_paging_emulated=False,
        assembly_executed=False, native_execution=False)
    (reports / 'StationFixedBlockIndexWritesInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, block_sites=296, fixed_LDIR=23, disjoint_fixed_LDIR=22,
        boot_core_relocation_overlapping_indices=43)))


if __name__ == '__main__':
    inspect()
