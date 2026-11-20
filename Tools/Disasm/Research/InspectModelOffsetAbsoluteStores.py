"""Абсолютные LD в поля ModelOffset и ModelByteOffset, с проверкой байтов TRD.

Документация: ../../../Docs/ActionObjectStreamStorage.md
"""
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
WIDTHS = dict(A=1, HL=2, DE=2, BC=2, IX=2, IY=2, SP=2)


def overlaps(operation, targets):
    match = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|HL|DE|BC|IX|IY|SP)', operation)
    if not match:
        return []
    start = int(match[1], 16)
    return [(index, (start + index) & 65535) for index in range(WIDTHS[match[2]])
            if (start + index) & 65535 in targets]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert hashlib.sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow = json.loads((reports / 'ControlFlow.json').read_bytes())
    symbols = json.loads((reports / 'Symbols.json').read_bytes())
    targets = {value: name for name, value in symbols.items()
               if name.startswith('ActionObjectRecords.') and name.endswith('.ModelOffset')}
    assert symbols['ActionSpecialRecord.Value.ModelOffset'] == 0xA786
    targets[0xA786] = 'ActionSpecialRecord.Value.ModelOffset'
    assert set(targets) == {0xA106 + 64 * index for index in range(27)}
    targets[0x9B8E] = 'ActionRenderHeader.Value.ModelByteOffset'
    struct = (ROOT / 'Includes/Structs/Include.inc').read_text(encoding='utf-8')
    record_prefix = struct.split('struct FActionRecord\n', 1)[1].split('ends', 1)[0]
    declarations = [line.split(';', 1)[0].strip() for line in record_prefix.splitlines()
                    if line.split(';', 1)[0].strip()]
    assert declarations[:2] == ['Components      FActionComponents', 'ModelOffset     db #00']
    assert 'assert FActionComponents == #06' in struct
    assert 'assert FRenderHeaderState.ModelByteOffset == 1' in struct
    # Проверка второго байта словной записи для каждого адреса цели.
    for address in targets:
        assert overlaps(f'LD (#{address - 1:04X}),HL', targets) == [(1, address)]
        assert overlaps(f'LD (#{address:04X}),A', targets) == [(0, address)]
        assert not overlaps(f'LD (#{address - 2:04X}),HL', targets)
    hits = []
    checked = 0
    for region in flow:
        for row in region['instructions']:
            raw = bytes.fromhex(row['hex'])
            physical = entries[row['slot']]['offset'] + row['offset']
            assert disk[physical:physical + len(raw)] == raw
            checked += 1
            for byte, target in overlaps(row['operation'], targets):
                hits.append(dict(region=region['name'], address=row['address'], operation=row['operation'],
                    slot=row['slot'], file_offset=row['offset'], disk_offset=physical,
                    original_hex=row['hex'], target=target, target_name=targets[target],
                    byte_in_store=byte, fixed_bank_2_address=True,
                    registered_region_uses_ACTION_layout=region['name'] == 'Action'))
    assert [(row['region'], row['address'], row['target']) for row in hits] == [
        ('Station', 0x9BD1, 0xA106), ('Station', 0xA414, 0xA446),
        ('Action', 0xE12A, 0x9B8E), ('Action', 0xE1AF, 0x9B8E),
        ('Action', 0xE4BB, 0x9B8E)]
    station = {row['address']: row for region in flow if region['name'] == 'Station'
               for row in region['instructions']}
    chain = struct.split('struct FWindowReturnChain\n', 1)[1].split('ends', 1)[0]
    chain_words = re.findall(r'^(\w+)\s+dw\b', chain, re.M)
    assert chain_words.index('Row2') * 2 == 4
    chain_source = ROOT / 'Source/Station/Data/WindowFillChain.asm'
    assert 'assert $ == #A102' in chain_source.read_text(encoding='utf-8')
    assert symbols['Station.FillWindowBody.Scan2'] == 0xA0A8
    assert station[0x9BCE]['operation'] == 'LD HL,#A0A8'
    assert station[0x9BD1]['operation'] == 'LD (#A106),HL'
    assert station[0xA445]['hex'] == '3e00'
    modified_path = reports / 'ModifiedCode.json'
    modified = json.loads(modified_path.read_bytes())
    saved_y = [row for row in modified if row.get('region') == 'Station'
               and row.get('writer') == 0xA414 and row.get('target') == 0xA446]
    assert len(saved_y) == 1
    assert saved_y[0]['target_instruction'] == 0xA445 and saved_y[0]['target_slot'] == 4
    station_roles = [dict(writer=0x9BD1, target=0xA106,
        field='WindowFillChain.State.Row2', field_offset=4, value=0xA0A8,
        value_symbol='Station.FillWindowBody.Scan2', source='Source/Station/Interrupt.asm'),
        dict(writer=0xA414, target=0xA446, field='TextWindow.SavedYHigh',
        target_instruction=0xA445, target_operation=station[0xA445]['operation'],
        source=saved_y[0]['path'], target_source=saved_y[0]['target_path'])]
    assert [station[pc]['operation'] for pc in (0x7E92, 0x7E93, 0x7E95, 0x7E97)] == [
        'DI', 'IM 1', 'LD A,#3F', 'LD I,A']
    exit_code = {row['address']: row for region in flow if region['name'] == 'StationExit'
                 for row in region['instructions']}
    after_load = [0x4236, 0x4237, 0x423A, 0x423D, 0x4240, 0x4242, 0x4245]
    assert [exit_code[pc]['operation'] for pc in after_load] == [
        'DI', 'LD HL,#4000', 'LD DE,#9BBD', 'LD BC,#0200', 'LDIR',
        'LD SP,#6000', 'JP #6000']
    assert not any(0x9BBD <= address < 0x9DBD for address in targets)
    action = entries[17]
    assert action['length'] == 0xA000
    initial_target_bytes = [dict(address=address, value=disk[action['offset'] + address - 0x6000])
                            for address in sorted(targets)]
    assert all(row['value'] & 1 == 0 for row in initial_target_bytes)
    transition = dict(preparation_instruction_addresses=[0x7E92, 0x7E93, 0x7E95, 0x7E97],
        preparation_operations=['DI', 'IM 1', 'LD A,#3F', 'LD I,A'],
        AfterLoad_instruction_addresses=after_load, restored_context_start=0x9BBD,
        restored_context_end_exclusive=0x9DBD, restored_context_hits_targets=False,
        successful_full_ACTION_load_range=[0x6000, 0x10000],
        initial_target_bytes_after_full_file_load=initial_target_bytes,
        all_initial_target_bytes_even=True, successful_full_file_load_is_precondition=True,
        TRDOS_internal_IM_IFF_history_proved=False, subsequent_runtime_writers_exhausted=False)
    result = dict(passed=True, checked_registered_instructions=checked,
        targets=[dict(address=address, name=name) for address, name in sorted(targets.items())],
        absolute_LD_hits=hits, word_overlap_positive_controls=len(targets),
        disk_sha256=manifest['sha256'],
        script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=hashlib.sha256((reports / 'ControlFlow.json').read_bytes()).hexdigest(),
        symbols_sha256=hashlib.sha256((reports / 'Symbols.json').read_bytes()).hexdigest(),
        modified_code_sha256=hashlib.sha256(modified_path.read_bytes()).hexdigest(),
        station_target_roles=station_roles,
        transition_static_boundaries=transition,
        station_and_ACTION_execution_contexts_distinguished=True,
        complete_station_to_ACTION_load_and_IRQ_order_proved=False,
        indirect_indexed_block_stack_and_generated_writers_exhausted=False,
        global_even_ModelOffset_invariant_proved=False,
        assembly_executed=False, native_execution=False)
    (reports / 'ModelOffsetAbsoluteStoresInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Проверено {checked} инструкций, {len(targets)} целей, {len(hits)} абсолютных совпадений')
    return result


if __name__ == '__main__':
    inspect()
