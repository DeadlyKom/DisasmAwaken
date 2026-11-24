"""Фиксированные и экранные блочные записи относительно физического PeriodicCall."""
from hashlib import sha256
import inspect as python_inspect
import json
from pathlib import Path

import InspectInterfaceFlagAccessors as domains

ROOT = Path(__file__).resolve().parents[3]
TARGET = {0x9A89, 0x9A8A}
ALIASES = {0xDA89, 0xDA8A}


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code = {group['name']: {row['address']: row for row in group['instructions']} for group in flow}
    evidence_bytes = (reports / 'StationFixedBlockIndexWritesInspection.json').read_bytes()
    evidence = json.loads(evidence_bytes)
    assert evidence['passed'] and evidence['original_disk_sha256'] == manifest['sha256']
    assert evidence['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert evidence['source_script_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/InspectStationFixedBlockIndexWrites.py').read_bytes()).hexdigest()
    for name, key in (('Functions.json', 'functions_sha256'), ('ModifiedCode.json', 'modified_code_sha256')):
        assert evidence[key] == sha256((reports / name).read_bytes()).hexdigest()
    checked = set()

    def verify(phase, row):
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        checked.add((phase, row['address']))

    def operations(phase, low, high):
        result = []
        pc = low
        while pc < high:
            row = code[phase][pc]
            verify(phase, row)
            result.append(row['operation'])
            pc += len(bytes.fromhex(row['hex']))
        assert pc == high
        return result

    # Прямой вход селектора сохраняет HL/DE и отправляет 17 в 7FFD, если аппаратная блокировка снята.
    assert operations('Station', 0x639F, 0x63AA) == ['PUSH BC', 'LD (#6306),A',
        'LD BC,#7FFD', 'OUT (C),A', 'POP BC', 'RET']
    assert operations('StationBoot', 0x4012, 0x4023) == ['LD A,#17', 'CALL #639F',
        'LD HL,#C000', 'LD DE,#C001', 'LD BC,#1AFF', 'LD (HL),L', 'LDIR']
    assert operations('Station', 0x7E63, 0x7E77) == ['DI', 'LD A,#1F', 'LD BC,#7FFD',
        'OUT (C),A', 'LD HL,#D800', 'LD DE,#D801', 'LD BC,#02FF', 'LD (HL),L', 'LDIR']
    assert operations('Station', 0xA1DC, 0xA1EC) == ['LD A,#17', 'CALL #639F',
        'LD HL,#5800', 'LD DE,#D800', 'LD BC,#0300', 'LDIR']
    bank7_fixed = {('StationBoot', 0x4021), ('Station', 0x7E75), ('Station', 0xA1EA)}
    covered = set()
    fixed = []
    assert len(evidence['fixed_LDIR_sites']) == 23
    for item in evidence['fixed_LDIR_sites']:
        phase, pc = item['region'], item['PC']
        assert code[phase][pc]['operation'] == 'LDIR'
        for address in (pc, item['DE_setup'], item['BC_setup']):
            verify(phase, code[phase][address])
        assert code[phase][item['DE_setup']]['operation'] == f"LD DE,#{item['destination']:04X}"
        assert code[phase][item['BC_setup']]['operation'] == f"LD BC,#{item['length']:04X}"
        first, last = item['destination'], item['end_exclusive']
        assert 0 < item['length'] < 65536
        assert last == first + item['length'] <= 65536
        assert not any(first <= address < last for address in TARGET)
        alias_overlap = any(first <= address < last for address in ALIASES)
        if alias_overlap:
            assert (phase, pc) in bank7_fixed and 0xC000 <= first < last <= 65536
        covered.add((phase, pc))
        fixed.append(dict(item, numeric_upper_alias_overlap=alias_overlap,
            destination_bank_required=7 if alias_overlap else None,
            PeriodicCall_physical_bank2_excluded=True))
    # Все 256 LDI экранного ядра повторяются 27 раз при сохранном BC и неизменных opcode.
    assert operations('Station', 0xA4A7, 0xA4B5) == ['LD A,#17', 'CALL #639F',
        'LD HL,#4000', 'LD DE,#C000', 'LD BC,#1B00']
    assert operations('Station', 0xA4B5, 0xA6B5) == ['LDI'] * 256
    assert operations('Station', 0xA6B5, 0xA6B8) == ['JP PE,#A4B5']
    screen_sites = set(range(0xA4B5, 0xA6B5, 2))
    remaining = 0x1B00
    destination = 0xC000
    rounds = 0
    addresses = []
    while remaining:
        for _ in range(256):
            assert remaining > 0
            addresses.append(destination)
            destination += 1
            remaining -= 1
        rounds += 1
    assert rounds == 27 and addresses == list(range(0xC000, 0xDB00))
    assert not covered.intersection({('Station', pc) for pc in screen_sites})
    covered.update(('Station', pc) for pc in screen_sites)
    inventory = {(row['region'], row['PC']) for row in evidence['block_inventory']}
    assert len(inventory) == 296 and covered <= inventory and len(covered) == 279
    initial_covered = set(covered)
    additional = []

    def retained_report(name, script, scalar_inputs=None):
        raw = (reports / name).read_bytes()
        data = json.loads(raw)
        assert data['passed'] and data['original_disk_sha256'] == manifest['sha256']
        assert data['source_script_sha256'] == sha256((ROOT / 'Tools/Disasm/Research' / script).read_bytes()).hexdigest()
        if 'control_flow_sha256' in data:
            assert data['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
        for child, digest in data.get('input_report_sha256', {}).items():
            assert sha256((reports / child).read_bytes()).hexdigest() == digest
        for key, child in (scalar_inputs or {}).items():
            assert data[key] == sha256((reports / child).read_bytes()).hexdigest()
        return data, sha256(raw).hexdigest()

    def add_domain(name, digest, sites, intervals, conditions, output_bank=None):
        keys = {('Station', pc) for pc in sites}
        assert keys and keys <= inventory and not covered.intersection(keys)
        for low, high in intervals:
            assert 0x4000 <= low <= high <= 65535
            assert not any(low <= address <= high for address in TARGET)
            if any(low <= address <= high for address in ALIASES):
                assert output_bank is not None and output_bank != 2
        for _, pc in keys:
            verify('Station', code['Station'][pc])
        covered.update(keys)
        additional.append(dict(report=name, report_sha256=digest, sites=sorted(sites),
            destination_intervals_inclusive=intervals, output_bank_if_required=output_bank,
            assumptions=conditions))

    name = 'SecondaryBlockIndexWritesInspection.json'
    data, digest = retained_report(name, 'InspectSecondaryBlockIndexWrites.py')
    add_domain(name, digest, data['newly_covered_block_sites'], [data['list_destination_envelope']], data['preconditions'])
    name = 'RebuildBlockIndexWritesInspection.json'
    data, digest = retained_report(name, 'InspectRebuildBlockIndexWrites.py')
    add_domain(name, digest, data['newly_covered_block_sites'],
        [[data['required_head_operand'], data['LDIR_maximum_destination']]], data['preconditions'])
    name = 'ListShiftBoundIndicesInspection.json'
    data, digest = retained_report(name, 'InspectListShiftBoundIndices.py')
    add_domain(name, digest, data['newly_covered_block_sites'], [data['destination_envelope']], data['preconditions'])
    name = 'PointerBlockIndexWritesVerification.json'
    data, digest = retained_report(name, 'CheckPointerBlockIndexWrites.py', dict(
        boot_binding_report_sha256='StationBootBoundItemIndicesVerification.json',
        screen_copy_report_sha256='ScreenCopyBoundIndicesVerification.json'))
    assert data['valid_X_0_255_Y_0_191_and_saved_state_required'] and data['normal_shape_and_zero_owner_fixture']
    pointer = domains.pointer_destination_domains(code['Station'])
    assert data['saved_destination_range'] == pointer['saved_destination_interval']
    assert data['restore_destination_range'] == pointer['restored_destination_interval']
    add_domain(name, digest, data['save_LDI_sites'] + data['restore_LDI_sites'],
        [data['saved_destination_range'], data['restore_destination_range']], pointer['assumptions'])
    name = 'WindowIconBoundIndicesVerification.json'
    data, digest = retained_report(name, 'CheckWindowIconBoundIndices.py', dict(
        binding_report_sha256='StationBootBoundItemIndicesVerification.json',
        previous_block_report_sha256='SecondaryBlockIndexWritesInspection.json'))
    assert data['X_0_27_Y_0_19_required'] and data['BC_zero_and_source_9000_fixture']
    icon = domains.icon_destination_domains(code['Station'])
    assert data['destination_envelope'] == icon['destination_interval']
    add_domain(name, digest, data['newly_covered_block_sites'], [data['destination_envelope']], icon['assumptions'])
    name = 'BackdropUnpackBoundIndicesVerification.json'
    data, digest = retained_report(name, 'CheckBackdropUnpackBoundIndices.py', dict(
        screens_report_sha256='Screens.json', binding_report_sha256='StationBootBoundItemIndicesVerification.json',
        previous_block_report_sha256='ListShiftBoundIndicesInspection.json'))
    assert data['source_and_output_C000_required'] and data['original_16_backdrop_streams_only']
    assert data['CPU_upper_bank'] == 3
    add_domain(name, digest, data['newly_covered_block_sites'], [data['block_destination_envelope']],
        ['Only 16 original backdrop streams with source and output beginning at C000',
         'CPU upper bank remains 3, substituted disk read and no IRQ in retained profiles',
         'Arbitrary streams, destinations and indirect entries are not exhausted'], output_bank=3)
    assert len(additional) == 6 and len(covered - initial_covered) == 17
    assert covered == inventory
    pending = sorted(inventory - covered)
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        fixed_evidence_sha256=sha256(evidence_bytes).hexdigest(), target_bank=2,
        fixed_window_targets=sorted(TARGET), bank2_upper_aliases=sorted(ALIASES),
        fixed_LDIR_sites=fixed, screen_copy=dict(sites=sorted(screen_sites), destination_bank=7,
            destination_interval=[0xC000, 0xDAFF], bytes=6912, rounds=27),
        checked_original_instruction_positions=len(checked), block_site_inventory=296,
        conditionally_excluded_count=len(covered), fixed_and_screen_site_count=len(initial_covered),
        additional_conditional_domains=additional, reused_CPU_evidence_reexecuted=False,
        current_pointer_and_icon_domain_functions_sha256=sha256(('\n'.join(
            python_inspect.getsource(function) for function in
            (domains.pointer_destination_domains, domains.icon_destination_domains))).encode('utf-8')).hexdigest(),
        conditionally_excluded_sites=[dict(phase=phase, PC=pc) for phase, pc in sorted(covered)],
        remaining_count=len(pending), remaining_sites=[dict(phase=phase, PC=pc) for phase, pc in pending],
        assumptions=['Для фиксированной группы исходные установки DE/BC и opcode сохранны',
                     'Для fresh_original_source_required выполняется условие свежего исходного кода',
                     'Для банковых исключений аппаратная блокировка 7FFD снята, выполняется проверенный префикс',
                     'Во время экранного копирования сохраняются BC, указатели и выбранный банк 7',
                     'Для дополнительных групп действуют их отдельно сохранённые адресные договоры',
                     'IRQ/NMI или внешние писатели не меняют код, регистры либо порт в рассматриваемых участках'],
        dynamic_setup_mutations_retained_per_fixed_site=True,
        arbitrary_indirect_entries_and_unregistered_mutations_exhausted=False,
        all_block_sites_conditionally_accounted_for=not pending,
        stack_generated_and_other_context_writers_exhausted=False,
        global_PeriodicCall_value_invariant_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    report = inspect()
    (ROOT / 'Tools/Disasm/Reports/PeriodicBlockWriteDomainsInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('PeriodicCall: все 296 блочных позиций учтены с исходными предусловиями, включая банки 7 и 3.')
