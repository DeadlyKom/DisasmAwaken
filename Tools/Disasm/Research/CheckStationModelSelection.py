"""Штатный выбор пяти доступных моделей мышью после загрузки через ROM.

Документация: ../../../Docs/ShipModelActions.md#выбор-пяти-строк-через-штатный-ввод
Собственный просмотр: ../../../Docs/ModelTradeMode.md#просмотр-собственного-корабля-через-кнопку-продажи
"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import argparse
import contextlib
import io
import json
from pathlib import Path

from CheckAwakenBasicRun import BasicReadPorts
from CheckBootBankFileReads import check_intro_transition, watch_addresses
from CheckMusic import PC, SP
from PreviewSceneTables import MODEL_NAMES, TABLES, parse as parse_scene_table
from skoolkit.simutils import H, L

ROOT = Path(__file__).resolve().parents[3]


def inspect(*, owned_view=False):
    reports = ROOT/'Tools/Disasm/Reports'
    source_path = reports/'StationPreviewMouseStackVerification.json'
    source_bytes = source_path.read_bytes()
    source = json.loads(source_bytes)
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    disk_hash = sha256(disk).hexdigest()
    assert source['passed'] and source['disk_sha256'] == disk_hash
    assert source['script_sha256'] == sha256((Path(__file__).parent/'CheckStationPreviewStackOrigin.py').read_bytes()).hexdigest()
    assert source['loader_harness_sha256'] == sha256((Path(__file__).parent/'CheckBootBankFileReads.py').read_bytes()).hexdigest()
    assert source['input_resource_watch_controls']['addresses'] == 735
    assert source['input_resource_watch_controls']['unchanged_value_writes_detected']
    assert source['input_resource_watch_controls']['other_bank_excluded']
    headers = frozenset(source['input_watched_primitive_headers'])
    assert len(headers) == 223
    watched = frozenset(range(0xC000, 0xC200)) | headers
    allowed_writers = {(event['address'], event['PC']) for frame in source['input_resource_access_frames']
                       for event in frame['primitive_header_writes']}
    assert len(allowed_writers) == 13
    table = next(value for value in TABLES if value[0] == 'PreviewModelPointers')
    pointer_source = (ROOT/table[1]).read_bytes()
    pointers, _ = parse_scene_table(pointer_source.decode('utf-8'), table)
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    allocation = next(value for value in manifest['entries'] if value['slot'] == 6)
    assert disk_hash == manifest['sha256']
    assert pointers == disk[allocation['offset']+table[2]:allocation['offset']+table[3]]
    assert sum(width for name, width, description in table[5]) == 4
    basic = (ROOT/source['basic_rom']).read_bytes()
    dos = (ROOT/source['trdos_rom']).read_bytes()
    assert sha256(basic).hexdigest() == source['basic_rom_sha256']
    assert sha256(dos).hexdigest() == source['trdos_rom_sha256']
    frames, choices, renders, selected = [], [], [], []
    geometry_reads = []
    trade_entry = next(row['address'] for row in json.loads((reports/'Functions.json').read_bytes())
        if row['region'] == 'Station' and row['name'] == 'ConfirmShipModelTrade')
    owned_result = None
    fill_modes = Counter()
    active, stage, steps = False, 0, 0

    def probe(cpu):
        for opcode, operation in enumerate(tuple(cpu.opcodes)):
            def execute(operation=operation):
                nonlocal steps
                if active:
                    steps += 1
                    assert steps < 4000000, ('frame_limit', stage, cpu.registers[PC])
                    pc, memory = cpu.registers[PC], cpu.memory
                    bank = 5 if pc < 0x8000 else 2 if pc < 0xC000 else memory.o7ffd & 7
                    assert not 0x3D00 <= pc < 0x3E00, ('unexpected_DOS', stage, pc)
                    assert not (bank == 5 and pc == trade_entry), ('unexpected_trade_confirmation', stage)
                    if bank == 5 and pc == 0x67AA:
                        choices.append(dict(stage=stage, hover=memory[0x67D7],
                            previous_row=memory.banks[4][0x2146], SP=cpu.registers[SP]))
                    if bank == 4 and pc == 0xE07F:
                        renders.append(dict(stage=stage, model=memory[0xCDC6],
                            row=memory[0xE146], base=memory[0xE148], SP=cpu.registers[SP]))
                    if bank == 4 and pc == 0xD41B:
                        fill_modes[memory[0xCDC6], memory[0xC23B]] += 1
                    if bank == 4 and pc == 0xED3F:
                        assert memory[pc] == 0xE1
                operation()
                if active and bank == 4 and pc == 0xED3F:
                    # Наблюдение сразу после настоящего POP HL, до возможной доставки IRQ.
                    model, offset = memory[0xCDC6], memory[0xCEFB]
                    pointer = cpu.registers[H]*256+cpu.registers[L]
                    assert model in range(0, 44, 4) and offset in (model, model+2)
                    assert cpu.registers[SP] == 0xD000+offset+2
                    expected = int.from_bytes(pointers[offset:offset+2], 'little')
                    assert pointer == expected
                    geometry_reads.append(dict(stage=stage, model=model,
                        pointer_offset=offset, geometry=pointer, SP=cpu.registers[SP]))
            cpu.opcodes[opcode] = execute

    def select(cpu, ports, basic_rom, dos_rom, set_rom, *, mark_context):
        nonlocal active, stage, steps, owned_result
        assert not mark_context
        memory = cpu.memory

        class Mouse(BasicReadPorts):
            x, y, buttons = 48, 168, 255

            def read_port(self, registers, port, offset=0):
                if registers[PC] >= 0x4000:
                    if port == 0xFADF:
                        return self.buttons
                    if port == 0xFBDF:
                        return self.x
                    if port == 0xFFDF:
                        return self.y
                return super().read_port(registers, port, offset)

        mouse = Mouse(memory)
        for key, value in vars(ports).items():
            if key != 'memory':
                setattr(mouse, key, deepcopy(value))
        cpu.set_tracer(mouse)
        initial_reads = len(mouse.attempts)
        masks = bytes(memory.banks[4][:512])
        active = True

        def frame(buttons):
            nonlocal stage, steps
            stage += 1
            mouse.buttons, steps = buttons, 0
            with watch_addresses(cpu, watched, 4) as accesses:
                cpu.run(0x9A81, 0x9A81, interrupts=True)
            assert cpu.registers[SP] == 0x5FFF and memory.o7ffd == 0x10
            assert bytes(memory.banks[4][:512]) == masks
            reads = [address for mode, address, pc in accesses if mode == 'read' and address < 0xC200]
            writes = [(address, pc) for mode, address, pc in accesses if mode == 'write']
            assert all(pair in allowed_writers for pair in writes), writes
            assert len(writes) == 13*sum(value['stage'] == stage for value in renders)
            extra = sum(address % 16 >= 10 for address in reads)
            assert extra == 0
            result = dict(stage=stage, mouse=[mouse.x, mouse.y, buttons],
                pointer=list(memory[0x6307:0x6309]), hover=memory[0x67D7],
                selector=memory[0x6906],
                owned_mode=memory[0x79DD], ship_index=memory[0x9849],
                row=memory.banks[4][0x2146], base=memory.banks[4][0x2148],
                model=memory.banks[4][0xDC6], SP=cpu.registers[SP],
                mask_reads=len(reads), extra_mask_reads=extra, header_writes=len(writes))
            frames.append(result)
            assert result['selector'] == 0
            return result

        def move_pointer(target):
            current = tuple(memory[0x6307:0x6309])
            assert all((a-b)%2 == 0 for a, b in zip(target, current))
            mouse.x = (mouse.x+(target[0]-current[0])//2)&255
            mouse.y = (mouse.y-(target[1]-current[1])//2)&255

        # Открытие корабельных панелей, исходный обработчик сам ставит callback.
        for buttons in (255, 253, 255, 255, 255, 255):
            frame(buttons)
        key = memory[0x67E1]+256*memory[0x67E2]
        item = (0xF0FD+16*key)&65535
        x, y, width, height = memory[item:item+4]
        assert key == 25 and (x, y, width, height) == (0, 0, 8, 10)
        rows, inset = memory[0x67D2], memory[0x67D1]
        assert rows == 5 and inset == 27 and frames[-1]['base'] == 1
        for row in range(rows):
            # Координаты вычисляются по реально восстановленной геометрии.
            target = (8*x+24, 8*y+inset+1+8*row)
            move_pointer(target)
            first_choice, first_render = len(choices), len(renders)
            for buttons in (255, 253, 255, 255, 253, 255, 255, 255):
                frame(buttons)
            assert tuple(frames[-1]['pointer']) == target
            applied = choices[first_choice:]
            assert len(applied) == 1 and applied[0]['hover'] == row, applied
            assert frames[-1]['row'] == row
            model = 4*(frames[-1]['base']+row)
            assert model in (4, 8, 12, 16, 20) and frames[-1]['model'] == model
            following = [value for value in renders[first_render:]
                         if value['stage'] > applied[0]['stage'] and value['model'] == model]
            assert following, (row, applied, renders[first_render:])
            selected.append(dict(row=row, base=frames[-1]['base'], model=model, name=MODEL_NAMES[model//4],
                pointer=list(target), apply_stage=applied[0]['stage'],
                next_render_stage=following[0]['stage']))
        if owned_view:
            # Кнопка меняет только режим панели, подтверждение сделки не нажимается.
            index = memory[0x7A56]+256*memory[0x7A57]
            address = (0xF0FD+16*index)&65535
            bx, by, bw, bh = memory[address:address+4]
            assert index == 28 and (bx, by, bw, bh) == (0, 10, 5, 2)
            target = (8*bx+4*bw, 8*by+4*bh)
            move_pointer(target)
            old_ship, first_render = memory[0x9849], len(renders)
            assert old_ship != 255
            for buttons in (255, 253, 255, 255, 255, 255):
                frame(buttons)
            assert tuple(frames[-1]['pointer']) == target
            assert frames[-1]['owned_mode'] == 1 and frames[-1]['ship_index'] == old_ship
            assert frames[-1]['row'] == 0 and frames[-1]['base'] == old_ship
            assert frames[-1]['model'] == 4*old_ship
            matches = [value for value in renders[first_render:] if value['stage'] > 48 and value['model'] == 4*old_ship]
            assert matches
            owned_result = dict(button_index=index, pointer=list(target), ship_index=old_ship,
                model=4*old_ship, name=MODEL_NAMES[old_ship], final_owned_mode=1,
                first_owned_render_stage=matches[0]['stage'], ship_index_unchanged=True)
        active = False
        assert len(mouse.attempts) == initial_reads
        return dict(PC=cpu.registers[PC], SP=cpu.registers[SP], page=memory.o7ffd)

    with contextlib.redirect_stdout(io.StringIO()):
        boot = check_intro_transition(basic, dos, 0, mark_context=False,
            cpu_probe=probe, flight_check=select)
    assert boot['completed_station_frames'] == 7 and len(frames) == (52 if owned_view else 46)
    assert len(selected) == len(choices) == 5
    assert {value['model'] for value in selected} == {4, 8, 12, 16, 20}
    assert all(mode <= 4 for model, mode in fill_modes)
    assert {model for model, mode in fill_modes} == {4, 8, 12, 16, 20} | ({owned_result['model']} if owned_view else set())
    assert len(geometry_reads) == len(renders)
    ship_geometry = sorted({int.from_bytes(pointers[i:i+2], 'little') for i in range(0, 28, 2)})
    observed_geometry = sorted({value['geometry'] for value in geometry_reads})
    if owned_view:
        assert observed_geometry == ship_geometry and len(ship_geometry) == 6
    report = dict(passed=True, original_disk_sha256=disk_hash,
        script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        resource_observer_report=source_path.relative_to(ROOT).as_posix(),
        resource_observer_report_sha256=sha256(source_bytes).hexdigest(),
        pointer_source=table[1], pointer_source_sha256=sha256(pointer_source).hexdigest(),
        pointer_schema_sha256=sha256((Path(__file__).parent/'PreviewSceneTables.py').read_bytes()).hexdigest(),
        baseline_station_frames=7, input_frames=frames, selected=selected,
        owned_view=owned_result, trade_confirmation_reached=False,
        choice_entries=choices, preview_frame_entries=renders,
        geometry_pointer_reads=geometry_reads, original_ship_geometry_pointers=ship_geometry,
        observed_geometry_pointers=observed_geometry,
        all_original_ship_geometry_pointers_observed=observed_geometry == ship_geometry,
        fill_modes=[dict(model=model, mode=mode, calls=count)
                    for (model, mode), count in sorted(fill_modes.items())],
        resource_totals=dict(mask_reads=sum(row['mask_reads'] for row in frames),
            extra_mask_reads=0, mask_writes=0, header_writes=sum(row['header_writes'] for row in frames)),
        only_mouse_ports_changed=True, game_RAM_or_registers_assigned=False,
        selector_zero_at_all_input_frame_returns=True,
        trdos_calls_substituted=False, interrupts_enabled_in_station_run=True,
        all_eleven_models_or_other_markets_proved=False,
        all_IRQ_schedules_or_mask_unusedness_proved=False,
        CPU_execution=True, assembly_executed=False, native_execution=False)
    report_name = 'StationOwnedPreviewVerification.json' if owned_view else 'StationModelSelectionVerification.json'
    (reports/report_name).write_text(
        json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, input_frames=len(frames), selected=selected,
        preview_frames=len(renders), owned_view=owned_result, resources=report['resource_totals'])))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--owned-view', action='store_true')
    inspect(owned_view=parser.parse_args().owned_view)
