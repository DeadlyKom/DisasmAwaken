"""Чтения дополнительных кодов при открытии карты после исходной ROM-загрузки.

Документация: ../../../Docs/AuxiliaryMapPoints.md#чтения-при-достигнутом-открытии-карты
"""
from collections import Counter
from contextlib import contextmanager, redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path

import CheckStationMapStackOrigin as parent
from skoolkit.simutils import B, C, D, E, H, L, PC, SP


ROOT = Path(__file__).resolve().parents[3]


def inspect(*, fill_route=False):
    reports = ROOT / 'Tools/Disasm/Reports'
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code = {row['address']: row for region in flow if region['name'] == 'Map'
            for row in region['instructions']}
    symbols = json.loads((reports / 'Symbols.json').read_bytes())
    reader = symbols['Map.DrawMapScene.Entry.ReadAuxCode']
    assert code[reader]['operation'] == 'LD A,(HL)'
    extra = set(range(0x997B, 0x99AF))
    captured = []
    original_watch = parent.watch_addresses
    original_loader = parent.check_intro_transition
    marker_entry = symbols['Map.XorMapPointMarker.Entry']
    origin_high, origin_low = 0x6302, 0x6300
    prefix = [row['operation'] for pc,row in code.items() if marker_entry<=pc<0xC255]
    assert 'LD HL,(#6302)' in prefix and 'LD DE,(#6300)' in prefix
    marker_calls = []
    in_auxiliary = False
    marker_active = None
    game_cpu = None
    route_frames = []

    def loader(*args, **kwargs):
        original_probe = kwargs['cpu_probe']

        def probe(cpu):
            nonlocal game_cpu
            game_cpu = cpu
            original_probe(cpu)
            for opcode, operation in enumerate(tuple(cpu.opcodes)):
                def execute(operation=operation):
                    nonlocal in_auxiliary, marker_active
                    pc, stack = cpu.registers[PC], cpu.registers[SP]
                    in_map = pc >= 0xC000 and cpu.memory.o7ffd & 7 == 1
                    if in_map and pc == reader and (cpu.registers[H] << 8 | cpu.registers[L]) == 0x99A3:
                        in_auxiliary = True
                    if in_map and pc == symbols['Map.DrawMapScene.Entry.BeginSecondary']:
                        in_auxiliary = False
                    if in_map and in_auxiliary and pc == marker_entry:
                        # Снимок экрана не меняет память и не подменяет рисование маркера.
                        assert marker_active is None
                        marker_active = dict(entry_SP=stack,
                            return_address=cpu.memory[stack]+256*cpu.memory[stack+1],
                            FirstWord=cpu.registers[D]*256+cpu.registers[E],
                            SecondWord=cpu.registers[B]*256+cpu.registers[C],
                            resource=cpu.registers[H]*256+cpu.registers[L],
                            OriginX=cpu.memory[origin_high]*256+cpu.memory[origin_low],
                            OriginY=cpu.memory[origin_high+1]*256+cpu.memory[origin_low+1],
                            before=bytes(cpu.memory.banks[5][:6912]))
                    operation()
                    if marker_active is not None and cpu.registers[PC] == marker_active['return_address'] and cpu.registers[SP] == marker_active['entry_SP']+2:
                        # Сравнение полного bitmap и атрибутов сразу после настоящего возврата.
                        after = bytes(cpu.memory.banks[5][:6912])
                        before = marker_active.pop('before')
                        assert in_map and code[pc]['operation'].startswith('RET')
                        raw = bytes.fromhex(code[pc]['hex'])
                        assert bytes(cpu.memory[pc:pc+len(raw)]) == raw
                        marker_calls.append(dict(**marker_active,return_PC=pc,
                            return_operation=code[pc]['operation'],
                            returned_HL=cpu.registers[H]*256+cpu.registers[L],
                            returned_DE=cpu.registers[D]*256+cpu.registers[E],
                            screen_before_sha256=sha256(before).hexdigest(),
                            screen_after_sha256=sha256(after).hexdigest(),
                            changed_screen_bytes=sum(a!=b for a,b in zip(before,after))))
                        marker_active = None
                cpu.opcodes[opcode] = execute

        kwargs['cpu_probe'] = probe
        return original_loader(*args, **kwargs)

    @contextmanager
    def observed(cpu, addresses, upper_bank):
        # Расширение только наблюдаемых адресов, исходный наблюдатель получает прежний список.
        selected = set(addresses)
        banks = dict(upper_bank) if isinstance(upper_bank, dict) else dict.fromkeys(selected, upper_bank)
        banks.update(dict.fromkeys(extra, 2))
        filtered = []
        with original_watch(cpu, banks, banks) as accesses:
            yield filtered
        filtered.extend(row for row in accesses if row[1] in selected)
        relevant = [row for row in accesses if row[1] in extra]
        if fill_route and cpu is game_cpu:
            route_frames.append(dict(stage=len(route_frames)+1,
                accesses=relevant, bytes_after=list(cpu.memory[0x997B:0x99AF])))
        if relevant:
            captured.append(dict(accesses=relevant,
                bytes_after=list(cpu.memory[0x997B:0x99AF])))

    parent_report_name = ('StationMapRouteCapacityVerification.json' if fill_route else
                          'StationMapStackOriginVerification.json')
    parent_report = reports / parent_report_name
    previous_parent = parent_report.read_bytes()
    parent.watch_addresses = observed
    parent.check_intro_transition = loader
    try:
        with redirect_stdout(io.StringIO()):
            reached = parent.check(add_route_point=fill_route, second_route_point=fill_route,
                                   fill_route=fill_route, publish=False)
    finally:
        parent.watch_addresses = original_watch
        parent.check_intro_transition = original_loader
    # Сравниваются результаты исполнения, идентификаторы скрипта и символов
    # могут измениться при оформлении исходников.
    metadata = {'producer_sha256', 'symbols_sha256'}
    baseline = json.loads(previous_parent)
    current = json.loads(json.dumps(reached))
    assert {key: value for key, value in current.items() if key not in metadata} == {
        key: value for key, value in baseline.items() if key not in metadata}
    assert parent_report.read_bytes() == previous_parent
    events = [row for frame in captured for row in frame['accesses']]
    reads = Counter(address for mode, address, pc in events if mode == 'read' and pc == reader)
    writes = [row for row in events if row[0] == 'write']
    assert not writes, writes
    expected = list(range(0x99A3, 0x99AF))
    assert sorted(reads) == expected, sorted(reads)
    assert len(set(reads.values())) == 1
    passes = reads[expected[0]]
    final = captured[-1]['bytes_after']
    codes = final[0x99A3 - 0x997B:]
    assert codes == [0, 0, *([1] * 8), 0, 0x81], codes
    # Подсчёт только реальных чтений четырёхбайтовых ключей, не комментариев и снимков.
    key_reads = Counter(address for mode, address, pc in events
        if mode == 'read' and address < 0x99A3 and 0xC000 <= pc < 0xC200)
    assert sorted(key_reads)==list(range(0x9983,0x99A3))
    assert all(count==passes for count in key_reads.values())
    assert final[8:40]==[0]*32
    assert all(frame['bytes_after']==final for frame in captured)
    assert len(marker_calls)==8*passes and marker_active is None
    assert all(row['FirstWord']==row['SecondWord']==0 and
        row['resource']==symbols['MapMarkerSprites.ActiveAux.Phase0'] for row in marker_calls)
    # Проверка точной причины раннего выхода по полным относительным координатам.
    for row in marker_calls:
        assert row['returned_DE']==(-row['OriginX']-3)&0xFFFF
        assert row['returned_HL']==(-row['OriginY']-3)&0xFFFF
        assert row['returned_DE']>>8 or row['returned_HL']>>8
        assert row['return_PC']==0xC255 and row['return_operation']=='RET NZ'
        assert row['changed_screen_bytes']==0
    route_observation = {}
    if fill_route:
        controls = parent.observer_controls((ROOT / reached['basic_rom']).read_bytes(),
                                           dict.fromkeys(extra, 2))
        assert all(profile['observed_reads'] == profile['observed_writes'] == len(extra)
                   for profile in controls['profiles'])
        assert len(route_frames) == len(reached['input_frames']) == 132
        assert all(frame['bytes_after'] == final for frame in route_frames)
        assert [row['count'] for row in reached['capacity_additions']] == list(range(3, 11))
        denied = reached['capacity_limit_attempt']
        assert denied['stage'] == 129 and denied['ten_records_terminator_and_layout_unchanged']
        assert route_frames[128]['stage'] == denied['stage']
        assert not route_frames[128]['accesses']
        renders = Counter(row['stage'] for row in reached['observed_entries'] if row['name'] == 'DrawMapScene')
        observed_passes = {frame['stage']: count for frame in route_frames
                           if (count := sum(mode == 'read' and address == 0x99A3 and pc == reader
                                            for mode, address, pc in frame['accesses']))}
        assert observed_passes == renders and sum(observed_passes.values()) == passes == 31
        route_observation = dict(stage_count=len(route_frames), map_draw_passes=observed_passes,
            filled_route_records=10, denied_addition_stage=denied['stage'],
            denied_addition_touched_auxiliary_fields=False,
            auxiliary_fields_remained_identical_after_every_input_stage=True,
            auxiliary_address_observer_controls=controls)
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        parent_script_sha256=sha256(Path(parent.__file__).read_bytes()).hexdigest(),
        parent_report=parent_report_name, reached_route_capacity=route_observation,
        parent_report_sha256=sha256(previous_parent).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_disk_sha256=sha256((ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest(),
        code_reader_PC=reader, observed_auxiliary_passes=passes,
        code_reads=[dict(address=address,value=codes[address-0x99A3],count=reads[address]) for address in expected],
        key_byte_reads=[dict(address=address,count=count) for address,count in sorted(key_reads.items())],
        all_observed_accesses=[dict(mode=mode,address=address,PC=pc,count=count)
            for (mode,address,pc),count in sorted(Counter(events).items())],
        final_keys_and_codes=final, writes_in_watched_frames=writes,
        reached_marker_calls=marker_calls,
        source_station_frames=reached['baseline_station_frames'],
        mouse_frames=len(reached['input_frames']),
        memory_registers_stack_and_scene_not_assigned=True,
        original_parent_report_byte_identical=True,
        observed_code_behaviour_not_individual_gameplay_role_proof=True,
        all_other_writers_or_gameplay_paths_excluded=False,
        CPU_execution=True, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fill-route', action='store_true')
    args = parser.parse_args()
    result = inspect(fill_route=args.fill_route)
    report_name = ('ReachedRouteAuxiliaryMapCodesVerification.json' if args.fill_route else
                   'ReachedAuxiliaryMapCodesVerification.json')
    (ROOT / 'Tools/Disasm/Reports' / report_name).write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,passes=result['observed_auxiliary_passes'],
        codes=result['code_reads'],keys=result['key_byte_reads'])))
