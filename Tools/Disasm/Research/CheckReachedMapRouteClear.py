"""Очистка заполненного маршрута в исходной карте после ROM-загрузки.

Документация: ../../../Docs/SecondaryPointOrder.md#очистка-заполненного-маршрута
"""
from collections import Counter
from contextlib import contextmanager, redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
from unittest.mock import patch

import CheckStationMapStackOrigin as parent
from CheckBootBankFileReads import watch_addresses
from CheckStationFlightCycle import payload
from MarkerSpriteTables import RESOURCES
from skoolkit.simutils import PC, SP


INTERFACE_FLAGS = tuple(range(0xF101, 0xF3E1, 16))
DRAW_LIST_TAIL = range(0xF3F4, 0x10000)
UNCLASSIFIED_TAIL = 0xF4E2
QUADRANT, RADIUS = 0xDFAD, 0xDFAE
AUXILIARY_KEYS = range(0x9983, 0x99A3)
AUXILIARY_CODES = range(0x99A5, 0x99AD)


def observe_route_clear(cpu, mouse, *, watch=watch_addresses, layout_high_bits=0, observe_frame=None):
    """Очистка заполненного маршрута действительной кнопкой карты."""
    memory = cpu.memory
    fields = range(0x993D,0x997B)
    before = bytes(memory[fields.start:fields.stop])
    assert before[50:52] == bytes((0x80, 0x2A | layout_high_bits))
    assert before[52:] == bytes(range(0,50,5))
    x,y,width,height = memory[0xF1DD:0xF1E1]
    column,row = x+width//2,y+height//2
    owner = memory[0x8600+32*row+column]-1
    assert 0<=owner<=255
    index = ((owner<<1)&255)|(owner>>7)
    assert memory[0x8500+index] == 14 and memory[0x8500+((index+1)&255)] == 0
    mouse.x,mouse.y = 4*column+2,(-4*row-2)&255
    expected = bytearray(before)
    starts = list(range(0x993D,0x996F,5))
    for address in starts:
        expected[address-fields.start] = 0xFF
    expected[51] = 0x20 | layout_high_bits
    controls = parent.observer_controls(cpu.memory.roms[1],dict.fromkeys(fields,2))
    events, frames = [], []
    for stage, buttons in enumerate((255,253,255,255,255,255),1):
        mouse.buttons = buttons
        with watch(cpu,fields,2) as accesses:
            cpu.run(0x9A81,0x9A81,interrupts=True)
        assert (cpu.registers[PC],cpu.registers[SP],memory.o7ffd)==(0x9A81,0x5FFF,0x10)
        after = bytes(memory[fields.start:fields.stop])
        frames.append(dict(stage=stage,buttons=buttons,layout=after[51]))
        events.extend((stage,operation,address,pc) for operation,address,pc in accesses)
        assert after == (before if stage<3 else expected), (stage,after.hex())
        if observe_frame is not None:
            observe_frame(stage, cpu)
    writes = [(stage,address,pc) for stage,operation,address,pc in events if operation=='write']
    assert writes == [(3,address,0x7C77) for address in starts]+[(3,0x9970,0xCA34)], writes
    assert [(stage,address,pc) for stage,op,address,pc in events if op=='read' and pc==0x7C72] == [
        (3,address,0x7C72) for address in (*starts,0x996F)]
    assert not any(pc==0xD1AC for _,_,_,pc in events)
    return dict(mouse_ports=[mouse.x,mouse.y],frames=frames,before=before.hex(),after=after.hex(),
        writes=[dict(stage=stage,address=address,PC=pc) for stage,address,pc in writes],
        read_sites=[dict(stage=stage,address=address,PC=pc,count=count)
                    for (stage,operation,address,pc),count in sorted(Counter(events).items())
                    if operation=='read'],
        stale_order_bytes_preserved=True, observer_controls=controls)


def inspect():
    original = parent.check_intro_transition
    reports = parent.ROOT / 'Tools/Disasm/Reports'
    base = reports / 'StationMapRouteCapacityVerification.json'
    prior = base.read_bytes()
    observation = {}
    flags_frames = []
    arc_frames = []
    flag_banks = dict.fromkeys(INTERFACE_FLAGS, 0)
    tail_banks = dict.fromkeys(DRAW_LIST_TAIL, 0)
    arc_banks = dict.fromkeys((QUADRANT, RADIUS), 1)
    marker_banks = dict.fromkeys((*AUXILIARY_KEYS, *AUXILIARY_CODES), 2)
    marker_frames = []
    tail_accesses = Counter()
    station_bytes = payload(4)
    original_markers = bytes(station_bytes[address - 0x6000] for address in marker_banks)
    assert original_markers == bytes(32) + bytes([1]) * 8
    original_flags = bytes(station_bytes[address - 0x6000] for address in INTERFACE_FLAGS)
    assert len(original_flags) == 46 and all(not value & 8 for value in original_flags)
    disk_tail = station_bytes[UNCLASSIFIED_TAIL - 0x6000:]
    assert disk_tail == bytes(0x10000 - UNCLASSIFIED_TAIL)

    @contextmanager
    def observe_station_banks(cpu, addresses, upper_bank):
        if cpu.registers[PC] != 0x9A81:
            with watch_addresses(cpu, addresses, upper_bank) as accesses:
                yield accesses
            return
        addresses = set(addresses)
        assert not addresses.intersection(flag_banks.keys() | tail_banks.keys() | arc_banks.keys() | marker_banks.keys())
        banks = dict(upper_bank) if isinstance(upper_bank, dict) else dict.fromkeys(addresses, upper_bank)
        banks.update(flag_banks)
        banks.update(tail_banks)
        banks.update(arc_banks)
        banks.update(marker_banks)
        bank_zero = cpu.memory.banks[0]
        bank_one = cpu.memory.banks[1]
        bank_two = cpu.memory.banks[2]
        assert bytes(bank_two[address - 0x8000] for address in marker_banks) == original_markers
        arc_before = tuple(bank_one[QUADRANT - 0xC000:RADIUS - 0xC000 + 1])
        assert bytes(bank_zero[UNCLASSIFIED_TAIL - 0xC000:]) == disk_tail
        before = bytes(bank_zero[address - 0xC000] for address in INTERFACE_FLAGS)
        filtered = []
        with watch_addresses(cpu, banks, banks) as accesses:
            yield filtered
        filtered.extend(row for row in accesses if row[1] in addresses)
        arc_after = tuple(bank_one[QUADRANT - 0xC000:RADIUS - 0xC000 + 1])
        arc_frames.append((arc_before, arc_after, Counter(row for row in accesses if row[1] in arc_banks)))
        marker_frames.append(Counter(row for row in accesses if row[1] in marker_banks))
        assert bytes(bank_two[address - 0x8000] for address in marker_banks) == original_markers
        after = bytes(bank_zero[address - 0xC000] for address in INTERFACE_FLAGS)
        assert all((disk_value ^ value) & 0xFE == 0
                   for disk_value, value in zip(original_flags, before, strict=True))
        assert all((disk_value ^ value) & 0xFE == 0
                   for disk_value, value in zip(original_flags, after, strict=True))
        flags_frames.append((before, after, Counter(row for row in accesses if row[1] in flag_banks)))
        assert bytes(bank_zero[UNCLASSIFIED_TAIL - 0xC000:]) == disk_tail
        tail_accesses.update(row for row in accesses if row[1] in tail_banks)

    def extended_boot(*args, **kwargs):
        original_route = kwargs['flight_check']

        def clear_after_fill(cpu, *rom_args, **options):
            result = original_route(cpu, *rom_args, **options)
            mouse = cpu.tracer
            assert len(observation) == 0
            before_reads = len(mouse.attempts)
            observation.update(observe_route_clear(cpu, mouse, watch=observe_station_banks))
            assert len(mouse.attempts) == before_reads
            return result

        kwargs['flight_check'] = clear_after_fill
        return original(*args, **kwargs)

    parent.check_intro_transition = extended_boot
    try:
        with redirect_stdout(io.StringIO()), patch.object(parent, 'watch_addresses', observe_station_banks):
            capacity = parent.check(add_route_point=True, second_route_point=True, fill_route=True, publish=False)
    finally:
        parent.check_intro_transition = original
    assert base.read_bytes() == prior
    previous = json.loads(prior)
    changes = {key for key in previous.keys() | capacity.keys() if previous.get(key) != capacity.get(key)}
    assert changes <= {'producer_sha256', 'underlying_result_sha256', 'symbols_sha256'}, sorted(changes)
    assert capacity['producer_sha256'] == sha256(Path(parent.__file__).read_bytes()).hexdigest()
    assert len(capacity['input_frames']) == 132
    assert capacity['input_frames'][-1]['Layout_after'] == 0x2A
    assert capacity['capacity_limit_attempt']['ten_records_terminator_and_layout_unchanged']
    assert len(flags_frames) == 138
    assert all(flags_frames[i][1] == flags_frames[i+1][0] for i in range(len(flags_frames)-1))
    flag_accesses = Counter()
    for before, after, accesses in flags_frames:
        flag_accesses.update(accesses)
        for index, address in enumerate(INTERFACE_FLAGS):
            toggles = accesses['write', address, 0x9EB3]
            assert before[index] ^ after[index] == toggles & 1
    flag_sites = Counter()
    for (operation, _, pc), count in flag_accesses.items():
        flag_sites[operation, pc] += count
    assert {pc: count for (operation, pc), count in flag_sites.items() if operation == 'write'} == {0x9EB3: 26}
    assert station_bytes[0x9EB1 - 0x6000:0x9EB4 - 0x6000] == bytes.fromhex('EE 01 77')
    tail_by_site = {}
    for (operation, address, pc), count in tail_accesses.items():
        operations = tail_by_site.setdefault((operation, pc), Counter())
        operations[address] += count
    assert max(address for _, address, _ in tail_accesses) == 0xF487
    assert max(address for operation, address, _ in tail_accesses if operation == 'write') == 0xF485
    for pc, encoding in ((0x9CEF, 'ED B8'), (0x9D02, 'ED B0'), (0xBE5E, 'ED B0')):
        assert station_bytes[pc - 0x6000:pc - 0x6000 + 2] == bytes.fromhex(encoding)
    assert max(tail_by_site['read', 0xBE5E]) == 0xF487
    assert max(tail_by_site['write', 0xBE5E]) == 0xF485
    basic = (parent.ROOT / capacity['basic_rom']).read_bytes()
    karta = payload(7)
    assert karta[QUADRANT - 0xC000] == arc_frames[0][0][0] == 0x0F
    for pc, encoding in ((0xC09E, '32 AD DF CD C3 DF'), (0xDFD8, '3A AE DF FE 09 D8')):
        raw = bytes.fromhex(encoding)
        assert karta[pc - 0xC000:pc - 0xC000 + len(raw)] == raw
    scene_entries = Counter(row['stage'] for row in capacity['observed_entries'] if row['name'] == 'DrawMapScene')
    stack_report_path = reports / 'MapStackReadDomainsInspection.json'
    stack_report_bytes = stack_report_path.read_bytes()
    stack_report = json.loads(stack_report_bytes)
    assert stack_report['passed'] and stack_report['original_disk_sha256'] == capacity['original_disk_sha256']
    assert stack_report['control_flow_sha256'] == sha256((reports / 'ControlFlow.json').read_bytes()).hexdigest()
    stack_profile = next(row for row in stack_report['symbolic_profiles']
                         if row['root'] == 0xC000 and row['stop'] == 0xC173)
    assert stack_profile['model_scope'] == 'Map' and stack_profile['saved_CPU_SP_at_boundary'] == [True]
    assert not stack_profile['SP_contract_summary_sites']
    assert next(row for row in stack_report['restored_return_profiles'] if row['root'] == 0xC000)['RET'] == 0xC230
    borrowed = next(row for row in stack_report['borrowed_stack_profiles'] if row['start'] == 0xC173)
    assert borrowed['read_interval'] == [0xF1FE, 0xF5FF] and borrowed['all_POP_reads_outside_phase_tails']
    marker_tail_bytes = {base + 16 * phase + offset for _, base in RESOURCES
                         for phase in range(8) for offset in (14, 15)}
    scene_stacks = []
    for row in capacity['observed_entries']:
        if row['name'] != 'DrawMapScene':
            continue
        assert row['PC'] == 0xC000 and row['return_address'] == 0x6D9B
        sp = row['SP']
        stack_bytes = {(sp + offset) & 65535 for offset in
                       [*stack_profile['stack_read_byte_offsets'],
                        *stack_profile['own_Map_stack_write_byte_offsets'], 0, 1]}
        assert stack_bytes.isdisjoint(marker_tail_bytes)
        scene_stacks.append(dict(frame=row['stage'], SP=sp, fixed_stack_bytes=[min(stack_bytes), max(stack_bytes)]))
    assert len(scene_stacks) == 31
    arc_transitions = []
    arc_sites = Counter()
    for frame, (before, after, accesses) in enumerate(arc_frames, 1):
        assert frame == 1 or before == arc_frames[frame - 2][1]
        arc_sites.update(accesses)
        quadrant_writes = accesses['write', QUADRANT, 0xC09E]
        assert sum(count for (mode, address, _), count in accesses.items() if address == QUADRANT) == quadrant_writes
        assert accesses['read', RADIUS, 0xDFD8] == quadrant_writes
        if frame <= 132:
            assert quadrant_writes == scene_entries[frame]
        if quadrant_writes:
            assert after == (3, 0)
            arc_transitions.append(dict(frame=frame, writer_calls=quadrant_writes,
                                        quadrant_before=before[0], quadrant_after=after[0],
                                        radius_at_frame_end=after[1]))
        else:
            assert before[0] == after[0]
    assert arc_transitions[0]['frame'] == 4 and len(arc_transitions) == 22
    assert sum(row['writer_calls'] for row in arc_transitions) == 32
    expected_marker_reads = Counter(('read', address, 0xC100) for address in AUXILIARY_CODES)
    key_read_pcs = (0xC109, 0xC10C, 0xC10F, 0xC112)
    expected_marker_reads.update(('read', address, key_read_pcs[index % 4])
                                 for index, address in enumerate(AUXILIARY_KEYS))
    for pc, encoding in zip((0xC100, *key_read_pcs), ('7E', 'DD5E00', 'DD5601', 'DD4E02', 'DD4603'), strict=True):
        raw = bytes.fromhex(encoding)
        assert karta[pc - 0xC000:pc - 0xC000 + len(raw)] == raw
    for frame, accesses in enumerate(marker_frames, 1):
        _, _, arc_reads = arc_frames[frame - 1]
        scenes = arc_reads['write', QUADRANT, 0xC09E]
        assert accesses == Counter({site: count * scenes for site, count in expected_marker_reads.items() if scenes})
    marker_accesses = sum(marker_frames, Counter())
    marker_observation = dict(bank=2, marker_slots=list(range(2, 10)), frames=len(marker_frames),
        original_keys_and_codes_hex=original_markers.hex(), original_bytes_at_all_frame_boundaries=True,
        read_events=sum(marker_accesses.values()), writes=0,
        visits_per_byte=[dict(address=address, PC=pc, count=count)
                         for (_, address, pc), count in sorted(marker_accesses.items())],
        same_original_marker_reads_in_every_scene=True,
        observer_controls=parent.observer_controls(basic, marker_banks))
    arc_workspace = dict(bank=1, frames=len(arc_frames), original_quadrant=karta[QUADRANT - 0xC000],
        quadrant_reads=0, quadrant_writes=sum(row['writer_calls'] for row in arc_transitions),
        frames_with_writes=arc_transitions,
        access_sites=[dict(operation=operation, address=address, pc=pc, count=count)
                      for (operation, address, pc), count in sorted(arc_sites.items())],
        observer_controls=parent.observer_controls(basic, arc_banks))
    draw_tail = dict(bank=0, frames=len(flags_frames), watched_start=DRAW_LIST_TAIL.start,
        watched_end_exclusive=DRAW_LIST_TAIL.stop, unclassified_start=UNCLASSIFIED_TAIL,
        unclassified_bytes_match_original_at_frame_boundaries=True,
        unclassified_reads=0, unclassified_writes=0, three_block_instructions_match_disk=True,
        access_sites=[dict(operation=operation, pc=pc, count=sum(rows.values()),
                           lowest_address=min(rows), highest_address=max(rows))
                      for (operation, pc), rows in sorted(tail_by_site.items())],
        observer_controls=parent.observer_controls(basic, tail_banks))
    interface_flags = dict(bank=0, frames=len(flags_frames), watched_addresses=list(INTERFACE_FLAGS),
        original_flags=original_flags.hex(), first_flags=flags_frames[0][0].hex(), final_flags=flags_frames[-1][1].hex(),
        all_bits_except_frame_bit_preserved=True,
        toggle_writer_bytes_match_original=True,
        toggle_counts_by_item={str(index): flag_accesses['write', address, 0x9EB3]
                               for index, address in enumerate(INTERFACE_FLAGS)
                               if flag_accesses['write', address, 0x9EB3]},
        access_sites=[dict(operation=operation, pc=pc, count=count)
                      for (operation, pc), count in sorted(flag_sites.items())],
        observer_controls=parent.observer_controls(basic, flag_banks))
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=capacity['original_disk_sha256'],
        parent_report=base.relative_to(parent.ROOT).as_posix(), parent_report_sha256=sha256(prior).hexdigest(),
        parent_script_sha256=capacity['producer_sha256'], current_symbols_sha256=capacity['symbols_sha256'],
        baseline_parent_script_sha256=previous['producer_sha256'],
        parent_report_provenance_fields_changed=sorted(changes),
        baseline_parent_frames=132,
        clear_filled_route=observation, continued_original_controller_and_RAM=True,
        interface_flags=interface_flags, draw_list_tail=draw_tail, arc_workspace=arc_workspace,
        auxiliary_marker_slots=marker_observation,
        route_scene_stack_contexts=dict(entries=scene_stacks,
            symbolic_report_sha256=sha256(stack_report_bytes).hexdigest(),
            fixed_stack_envelope=[min(row['fixed_stack_bytes'][0] for row in scene_stacks),
                                  max(row['fixed_stack_bytes'][1] for row in scene_stacks)],
            borrowed_sector_POP_read_interval=borrowed['read_interval'],
            independent_IRQ_stack_effects_proved=False,
            existing_saved_CPU_SP_and_symbolic_preconditions_required=True),
        CPU_execution=True, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (parent.ROOT / 'Tools/Disasm/Reports/StationMapClearFilledRouteVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True, frames=len(result['clear_filled_route']['frames']),
                          writes=len(result['clear_filled_route']['writes']))))
