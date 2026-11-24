"""Точные условия пересечения стековых слов с 46 Flags, не достижимость такого SP.

Документация: ../../../Docs/ItemToggle.md#стековые-слова-и-физические-flags
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckMusic import Simulator, PC, SP


ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flags = {0xF101 + 16 * index for index in range(46)}
    exchanges = []
    for region in json.loads(flow_bytes):
        if region['name'] not in ('Station', 'StationBoot'):
            continue
        for row in region['instructions']:
            if row['operation'] != 'EX (SP),HL':
                continue
            raw = bytes.fromhex(row['hex'])
            assert raw == b'\xE3'
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start + 1] == raw
            exchanges.append({key: row[key] for key in ('address', 'slot', 'offset', 'operation', 'hex')})
    assert len(exchanges) == 13

    # Проверка обоих байтов стекового слова при всех 16-разрядных SP, включая оборачивание.
    exchange_sp = {sp for sp in range(65536) if flags.intersection((sp, (sp + 1) & 65535))}
    push_sp = {sp for sp in range(65536) if flags.intersection(((sp - 2) & 65535, (sp - 1) & 65535))}
    assert exchange_sp == {sp for address in flags for sp in ((address - 1) & 65535, address)}
    assert push_sp == {sp for address in flags for sp in ((address + 1) & 65535, (address + 2) & 65535)}
    assert len(exchange_sp) == len(push_sp) == 92 and not exchange_sp.intersection(push_sp)

    # Положительный CPU-контроль, настоящий EX из DrawCenteredItem с намеренно подставленным SP в Flags.
    memory = [0] * 65536
    entry = entries[4]
    original = disk[entry['offset']:entry['offset'] + entry['length']]
    memory[0x6000:0x6000 + len(original)] = original
    assert memory[0xC2F7] == 0xE3 and memory[0xF101] == 0x80
    before = bytes(memory)
    cpu = Simulator(memory, {'PC': 0xC2F7, 'SP': 0xF101, 'HL': 0x0008, 'AF': 0xA544})
    cpu.run()
    expected = bytearray(before)
    expected[0xF101:0xF103] = b'\x08\x00'
    assert bytes(memory) == expected and cpu.registers[SP] == 0xF101
    assert cpu.registers[PC] == 0xC2F8 and cpu.registers[0:2] == [0xA5, 0x44]
    assert cpu.registers[6:8] == [before[0xF102], before[0xF101]]
    return dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), Flags_addresses=sorted(flags),
        original_EX_SP_HL_sites=exchanges, stack_pointer_values_checked_per_operation=65536,
        EX_SP_HL_forbidden_SP=sorted(exchange_sp), PUSH_CALL_RST_forbidden_SP=sorted(push_sp),
        PUSH_CALL_RST_formula_applies_only_when_the_instruction_writes_a_stack_word=True,
        instruction_level_positive_control=dict(PC=0xC2F7, SP=0xF101, HL=8,
            old_Flags=0x80, new_Flags=8, full_64K_expected_memory_matched=True,
            SP_and_AF_preserved=True, original_instruction_executed=True),
        complete_DrawCenteredItem_called=False, SP_deliberately_points_into_Flags=True,
        routine_preconditions_and_normal_caller_reachability_proved=False,
        flat_station_memory_model=True, Flags_physical_bank=0, hardware_paging_executed=False,
        global_station_SP_bound_proved=False, flag_bit3_global_invariance_proved=False,
        CPU_execution=True, assembly_executed=False, native_execution=False)


def inspect_station_frames():
    """Наблюдение настоящего станционного потока при явно заданном внешнем SP."""
    from collections import Counter
    from TraceFlight import main as trace

    evidence = inspect()
    relative = inspect_relative_frames()
    entry_names = {row['entry']: row['name'] for row in relative['profiles']}
    relative_sites = {site['PC']: (row['name'], site['SP_minus_entry_SP'])
                      for row in relative['profiles'] for site in row['EX_SP_HL_offsets']}
    entry_sp = {}
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entry = next(row for row in manifest['entries'] if row['slot'] == 4)
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    station_payload = (ROOT / 'Tools/Disasm/Extracted/Active/04_STATIONF.C.bin').read_bytes()
    assert station_payload == disk[entry['offset']:entry['offset'] + entry['length']]
    flags = evidence['Flags_addresses']
    exchanges = {row['address'] for row in evidence['original_EX_SP_HL_sites']}
    minimum, maximum, samples = 65536, 0, 0
    visits = {}
    irq_entries = Counter()
    page_ranges = {}

    def observe(frame, memory, registers):
        nonlocal minimum, maximum, samples
        sp, pc = registers[SP], registers[PC]
        minimum, maximum = min(minimum, sp), max(maximum, sp)
        samples += 1
        page = memory.o7ffd & 7
        page_range = page_ranges.setdefault(page, dict(minimum=sp, maximum=sp, samples=0))
        page_range['minimum'] = min(page_range['minimum'], sp)
        page_range['maximum'] = max(page_range['maximum'], sp)
        page_range['samples'] += 1
        # Проверка физических Flags банка 0 независимо от текущей страницы окна C000.
        assert not any(memory.banks[0][address - 0xC000] & 8 for address in flags), (frame, pc, sp)
        if page == 0 and pc in entry_names:
            entry_sp[entry_names[pc]] = sp
        if page == 0 and pc in exchanges:
            owner, offsets = relative_sites[pc]
            assert owner in entry_sp
            difference = (sp - entry_sp[owner]) & 65535
            assert difference in {offset & 65535 for offset in offsets}
            row = visits.setdefault(pc, dict(count=0, SP_values=set(), entry_SP_values=set()))
            row['count'] += 1
            row['SP_values'].add(sp)
            row['entry_SP_values'].add(entry_sp[owner])
            assert not set((sp, (sp + 1) & 65535)).intersection(flags)
        if pc == 0x9AEA:
            irq_entries[sp] += 1

    flight = trace(['--region', 'station', '--frames', '8'], save_reports=False,
                   instruction_observer=observe)
    assert flight['reason'] == 'requested_frame_entries' and flight['frame_entries'] == 8
    assert visits and samples > 0 and minimum >= 2 and page_ranges[0]['maximum'] + 2 < min(flags), dict(
        visits={pc:row['count'] for pc,row in visits.items()}, samples=samples,
        minimum=minimum,maximum=maximum,irq_entries=dict(irq_entries),page_ranges=page_ranges)
    return dict(passed=True, original_disk_sha256=evidence['original_disk_sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        trace_driver_sha256=sha256((ROOT/'Tools/Disasm/Research/TraceFlight.py').read_bytes()).hexdigest(),
        initial_station_payload_sha256=sha256(station_payload).hexdigest(),
        prepared_initial_PC=0x6300, prepared_external_SP=0x5FFF,
        external_SP_is_not_an_original_game_constant=True, frame_entries=8, complete_inter_entry_loops=7,
        instruction_observer_samples=samples, minimum_observed_SP=minimum, maximum_observed_SP=maximum,
        observed_SP_ranges_by_selected_page={str(page): row for page,row in sorted(page_ranges.items())},
        original_EX_sites_observed=[dict(PC=pc,count=row['count'],SP_values=sorted(row['SP_values']),
                                        entry_SP_values=sorted(row['entry_SP_values']))
                                   for pc,row in sorted(visits.items())],
        observed_EX_offsets_match_own_CFG_proof=True,
        ISR_entry_SP_counts={f'{sp:04X}': count for sp,count in sorted(irq_entries.items())},
        all_sampled_physical_bank0_Flags_bit3_values_zero=True,
        sampling_scope='instruction observer boundaries, not a memory bus write trace',
        observed_stack_words_disjoint_from_bank0_Flags=True, flight_report=flight,
        original_game_all_caller_SP_values_proved=False,
        original_bit3_global_invariance_proved=False, neutral_input_ports=True,
        TR_DOS_stubbed=True, original_BASIC_interpreter_not_executed=True,
        CPU_execution=True, assembly_executed=False, native_execution=False)


def inspect_relative_frames():
    """Смещения собственного SP при нормальном возврате CALL, без раскрытия детей."""
    import re

    reports = ROOT / 'Tools/Disasm/Reports'
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    region = next(row for row in json.loads(flow_bytes) if row['name'] == 'Station')
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    profiles = []
    for name in ('DrawCenteredItem', 'DrawCaptionItem', 'RegisterAndFillItem', 'TrackItemGeometry', 'ResizeGeometry'):
        function = next(row for row in functions if row['region'] == 'Station' and row['name'] == name)
        rows = [row for row in region['instructions'] if row['slot'] == function['slot']
                and function['offset'] <= row['offset'] < function['end_offset']]
        code = {row['address']: row for row in rows}
        cursor = function['offset']
        for row in rows:
            raw = bytes.fromhex(row['hex'])
            assert row['offset'] == cursor
            start = entries[row['slot']]['offset'] + cursor
            assert disk[start:start + len(raw)] == raw
            cursor += len(raw)
        assert cursor == function['end_offset']

        # Обход собственных ветвей, возвращающийся CALL сохраняет SP вызывающего, внешние хвосты не раскрываются.
        pending = [(function['address'], 0)]
        visited = set()
        exchanges = {}
        calls = set()
        while pending:
            pc, delta = pending.pop()
            if pc not in code or (pc, delta) in visited:
                continue
            assert abs(delta) <= 128 and len(visited) < 4096, (name, pc, delta)
            visited.add((pc, delta))
            row = code[pc]
            operation = row['operation']
            next_pc = pc + len(bytes.fromhex(row['hex']))
            assert not operation.startswith(('LD SP,', 'INC SP', 'DEC SP', 'RST '))
            if operation == 'EX (SP),HL':
                assert row['hex'].lower() == 'e3'
                exchanges.setdefault(pc, set()).add(delta)
            if operation.startswith('PUSH '):
                delta -= 2
            elif operation.startswith('POP '):
                delta += 2
            if operation.startswith('CALL '):
                target = int(operation.rsplit('#', 1)[1], 16)
                assert target not in code
                calls.add(target)
            if operation in ('RET', 'RETI', 'RETN') or operation.startswith('JP ('):
                continue
            branch = re.fullmatch(r'(JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]{4})', operation)
            if branch:
                pending.append((int(branch[3], 16), delta))
                if branch[1] != 'DJNZ' and branch[2] is None:
                    continue
            pending.append((next_pc, delta))
        assert exchanges
        profiles.append(dict(name=name, path=function['path'], entry=function['address'],
            original_instructions_checked=len(rows), own_CFG_states=len(visited),
            external_called_targets=sorted(calls),
            EX_SP_HL_offsets=[dict(PC=pc,SP_minus_entry_SP=sorted(deltas))
                              for pc,deltas in sorted(exchanges.items())]))
    assert sum(len(profile['EX_SP_HL_offsets']) for profile in profiles) == 13
    return dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        function_registry_sha256=sha256(functions_bytes).hexdigest(), profiles=profiles,
        relative_offsets_are_modulo_65536=True,
        normal_returning_CALL_preserves_caller_SP_required=True,
        external_reentry_into_own_middle_excluded=True, IRQ_NMI_and_external_code_mutation_excluded=True,
        external_tail_continuations_and_child_stack_writes_analyzed=False,
        all_branches_overapproximated_without_value_guards=True,
        absolute_caller_SP_or_global_Flags_invariance_proved=False,
        CPU_execution=False, assembly_executed=False)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--station-frames', action='store_true')
    modes.add_argument('--relative-frames', action='store_true')
    args = parser.parse_args()
    result = inspect_relative_frames() if args.relative_frames else inspect_station_frames() if args.station_frames else inspect()
    name = ('FlagRelativeStackFramesInspection.json' if args.relative_frames else
            'StationFlagStackTraceVerification.json' if args.station_frames else 'FlagStackAliasesInspection.json')
    (ROOT / 'Tools/Disasm/Reports' / name).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if args.relative_frames:
        print(json.dumps(result['profiles']))
    elif args.station_frames:
        print(json.dumps({key:result[key] for key in ('passed','instruction_observer_samples',
            'minimum_observed_SP','maximum_observed_SP','ISR_entry_SP_counts','original_EX_sites_observed')}))
    else:
        print(json.dumps(dict(passed=True, exchange_sites=13, EX_forbidden_SP=92,
                             PUSH_forbidden_SP=92, original_EX_positive_control=True)))
