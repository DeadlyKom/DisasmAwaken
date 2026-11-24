"""Абсолютные записи в WideTargetIndex, физические банки и исходное заполнение.

Документация: ../../../Docs/ActionWideVectorState.md#абсолютные-записи-в-индекс-и-смена-фазы
"""
from hashlib import sha256
import inspect as python_inspect
import json
from pathlib import Path

from InspectModelOffsetAbsoluteStores import overlaps
from VerifySources import structure_symbols

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    structures = structure_symbols()
    assert structures['FACTIONRECORD'] == 0x40
    assert structures['FACTIONRECORD.WIDETARGETINDEX'] == 0x26
    symbols_bytes = (reports / 'Symbols.json').read_bytes()
    symbols = json.loads(symbols_bytes)
    targets, initial = {}, []
    # Проверка физических полей всех 26 исходных экземпляров, включая запись-маркер.
    for index in range(26):
        name = f'ActionObjectRecords.Record{index:02X}' if index < 25 else 'ActionObjectRecords.EndMarker'
        base = symbols[name]
        assert base == 0xA100 + index * 0x40
        address = base + 0x26
        value = disk[entries[17]['offset'] + address - 0x6000]
        assert value == 0
        targets[address] = name + '.WideTargetIndex'
        initial.append(dict(address=address, value=value))
    aliases = {address + 0x4000: name for address, name in targets.items()}
    # Контроль словной записи, начинающейся за байт до каждого поля.
    for span in (targets, aliases):
        for address in span:
            assert overlaps(f'LD (#{address - 1:04X}),HL', span) == [(1, address)]
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    hits, checked = [], 0
    for group in json.loads(flow_bytes):
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            checked += 1
            for window, span in (('fixed', targets), ('upper', aliases)):
                for byte, address in overlaps(row['operation'], span):
                    hits.append(dict(phase=group['name'], PC=row['address'], operation=row['operation'],
                        window=window, touched_address=address, byte_in_store=byte))
    fixed = [row for row in hits if row['window'] == 'fixed']
    upper = [row for row in hits if row['window'] == 'upper']
    assert [(row['phase'], row['PC'], row['touched_address']) for row in fixed] == [
        ('Station', pc, 0xA266) for pc in
        (0x6927, 0x6991, 0x6A09, 0x6A98, 0x6B17, 0x701A, 0x71AD, 0x7371, 0x75C7)]
    assert [(row['phase'], row['PC'], row['touched_address']) for row in upper] == [
        ('Map', 0xDFCC, 0xE426), ('Music', 0xE6BC, 0xE2A6), ('Music', 0xE6D9, 0xE2A6)]
    for row in upper:
        row.update(original_execution_bank=1 if row['phase'] == 'Map' else 3,
                   alias_requires_upper_bank=2, qualified_original_phase_hits_bank2=False)
    # Проверка сохранённого опыта полной загрузки ACTION, не новая эмуляция DOS.
    load_path = reports / 'StationExitInterfaceOverwriteVerification.json'
    load = json.loads(load_path.read_bytes())
    assert load['passed'] and load['original_disk_sha256'] == manifest['sha256']
    assert load['producer_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/CheckStationExitInterfaceOverwrite.py').read_bytes()).hexdigest()
    assert load['physical_ACTION_allocation_compared'] and load['actual_ROM_executed']
    assert not load['DOS_calls_substituted'] and not load['ACTION_entry_executed']
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        overlap_classifier_sha256=sha256(python_inspect.getsource(overlaps).encode()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        symbols_sha256=sha256(symbols_bytes).hexdigest(),
        structs_sha256=sha256((ROOT / 'Includes/Structs/Include.inc').read_bytes()).hexdigest(),
        original_instructions_checked=checked, physical_target_bank=2,
        targets=initial, word_overlap_positive_controls=52,
        fixed_absolute_candidates=fixed, upper_alias_candidates=upper,
        flight_phase_absolute_LD_matches=[],
        station_matches_are_same_RAM_in_another_program_phase=True,
        successful_full_ACTION_load_resets_all_26_indices=True,
        load_report_sha256=sha256(load_path.read_bytes()).hexdigest(), retained_DOS_model_reexecuted=False,
        successful_original_file_load_and_qualified_bank_context_required=True,
        indirect_block_stack_generated_and_alternative_entry_writers_exhausted=False,
        global_WideTargetIndex_domain_proved=False, global_record_tail_nonuse_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/WideTargetAbsoluteStoresInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('WideTargetIndex: 26 zero initial fields, 9 station overlaps, 3 upper aliases, no flight-phase absolute LD matches')
