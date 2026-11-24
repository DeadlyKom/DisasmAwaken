"""Фиксированные базы индексных писателей загрузчика и Controls.

Документация: ../../../Docs/ActionWideVectorState.md#базы-индексных-записей-загрузчика-и-controls
"""
from hashlib import sha256
import json
from pathlib import Path
from VerifySources import structure_symbols

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code = {group['name']: {row['address']: row for row in group['instructions']} for group in flow}
    census_bytes = (reports / 'WideTargetIndexedStoresInspection.json').read_bytes()
    census = json.loads(census_bytes)
    assert census['passed'] and census['original_disk_sha256'] == manifest['sha256']
    assert census['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert census['producer_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/InspectWideTargetIndexedStores.py').read_bytes()).hexdigest()
    targets = set(census['fixed_and_upper_alias_targets'])
    checked = set()

    def sequence(phase, pc, operations):
        for operation in operations:
            row = code[phase][pc]
            assert row['operation'] == operation, (phase, pc, row['operation'])
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            checked.add((phase, pc))
            pc += len(raw)

    # Проверка постоянной страницы результата, INC IXL не переносится в IXH.
    sequence('ActionBoot', 0x4355, ['LD IX,#9300', 'LD HL,#0000'])
    sequence('ActionBoot', 0x4362, ['LD (IX+#00),A'])
    sequence('ActionBoot', 0x438A, ['INC IXL', 'JR NZ,#435C', 'RET'])
    page = set(range(0x9300, 0x9400))
    assert not targets.intersection(page)
    # Проверка полного цикла сброса объектов, шаг всегда сохраняет выравнивание IY на 64.
    sequence('Controls', 0xDDAF, ['LD IY,#A0C0', 'LD DE,#0040', 'ADD IY,DE',
        'LD A,(IY+#00)', 'CP #80', 'JR NZ,#DDC4', 'CP (IY+#01)', 'JR Z,#DDD2',
        'LD (IY+#00),#00', 'LD (IY+#01),#80', 'LD (IY+#18),#FF', 'JR #DDB6'])
    reset = {(base + offset) & 65535 for base in range(0, 65536, 64) for offset in (0, 1, 0x18)}
    assert not targets.intersection(reset)
    # Проверка фиксированного начала и независимого пятнадцатибайтового счётчика коэффициентов.
    sequence('Controls', 0xDE39, ['LD IX,#9BA4', 'LD A,#0F', "EX AF,AF'"])
    sequence('Controls', 0xDE69, ['LD (IX+#00),A', 'INC DE', 'INC IX', 'INC HL',
        'INC HL', 'INC HL', 'INC HL', "EX AF,AF'", 'DEC A', 'JP NZ,#DE3F'])
    coefficients = set(range(0x9BA4, 0x9BB3))
    assert not targets.intersection(coefficients)
    # Проверка тридцати наборов четырёх операндов с шагом двадцать байтов.
    sequence('Controls', 0xEC1F, ['LD IX,#ED19', 'LD BC,#0014', 'LD HL,#5074',
        'LD DE,#5060', 'LD A,#1E', 'ADD IX,BC', 'LD (IX+#00),L',
        'LD (IX+#01),H', 'LD (IX+#0A),E', 'LD (IX+#0B),D', "EX AF,AF'"])
    sequence('Controls', 0xEC51, ["EX AF,AF'", 'DEC A', 'JR NZ,#EC2E', 'RET'])
    text = {0xED19 + 20 * index + offset for index in range(1, 31) for offset in (0, 1, 10, 11)}
    assert len(text) == 120 and not targets.intersection(text)
    # Проверка физической границы списка эффектов и отрицательного состояния до записи.
    structures = structure_symbols()
    assert structures['FVISUALEFFECT'] == 18 and structures['FVISUALEFFECT.STATE'] == 7
    symbols_bytes = (reports / 'Symbols.json').read_bytes()
    symbols = json.loads(symbols_bytes)
    states = []
    for index in range(8):
        base = symbols['ActionVisualEffects.Effect' + str(index)]
        assert base == 0xA795 + 18 * index
        address = base + 7
        assert disk[entries[17]['offset'] + address - 0x6000] == 0
        states.append(address)
    terminal = symbols['ActionVisualEffects.EndMarker'] + 7
    assert terminal == 0xA82C and disk[entries[17]['offset'] + terminal - 0x6000] == 0xFF
    sequence('Controls', 0xDDD2, ['LD IX,#A783', 'LD DE,#0012', 'ADD IX,DE',
        'LD A,(IX+#07)', 'AND A', 'JP M,#DDE8', 'LD (IX+#07),#00', 'JR #DDD9'])
    effect_profiles = []
    # Расчёт всех мест первого отрицательного State, неотрицательные значения имеют один путь записи нуля.
    for first_negative in range(9):
        destinations = states[:first_negative]
        read_end = states[first_negative] if first_negative < 8 else terminal
        assert not targets.intersection(destinations)
        effect_profiles.append(dict(first_negative_slot=first_negative,
            write_addresses=destinations, final_read_address=read_end,
            writes_negative_terminal=False))
    # Проверка отсутствия других мест изменения индексных баз внутри рассматриваемых циклов.
    for phase, start, end, register, expected in (
        ('ActionBoot', 0x4355, 0x438F, 'IX', ['LD IX,#9300', 'INC IXL']),
        ('Controls', 0xDE39, 0xDE78, 'IX', ['LD IX,#9BA4', 'INC IX']),
        ('Controls', 0xEC1F, 0xEC56, 'IX', ['LD IX,#ED19', 'ADD IX,BC'])):
        rows = [row for pc, row in code[phase].items() if start <= pc < end]
        assert not any(row['operation'].startswith(('CALL ', 'RST ')) for row in rows)
        mutations = [row['operation'] for row in rows if row['operation'].startswith(
            ('LD ' + register, 'INC ' + register, 'DEC ' + register, 'ADD ' + register, 'POP ' + register, 'EX (SP),' + register))]
        assert mutations == expected
        for row in rows:
            sequence(phase, row['address'], [row['operation']])
    groups = [dict(name='exponential_page', phase='ActionBoot', sites=[0x4362], destinations=sorted(page)),
        dict(name='reset_aligned_objects', phase='Controls', sites=[0xDDC4, 0xDDC8, 0xDDCC],
             destination_residues=[0, 1, 24], all_aligned_base_values=1024),
        dict(name='parameter_coefficients', phase='Controls', sites=[0xDE69], destinations=sorted(coefficients)),
        dict(name='text_scroll_operands', phase='Controls', sites=[0xEC30, 0xEC33, 0xEC36, 0xEC39], destinations=sorted(text)),
        dict(name='bounded_effect_states', phase='Controls', sites=[0xDDE2], destinations=states,
             preserved_negative_terminal_required=terminal)]
    covered = {(group['phase'], pc) for group in groups for pc in group['sites']}
    scope = {(row['phase'], row['PC']) for row in census['sites'] if row['phase'] in ('ActionBoot', 'Controls')}
    assert len(covered) == 10 and scope == covered
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        indexed_census_sha256=sha256(census_bytes).hexdigest(), original_instruction_positions_checked=len(checked),
        symbols_sha256=sha256(symbols_bytes).hexdigest(),
        target_bank=2, fixed_and_upper_alias_targets=sorted(targets), groups=groups,
        indexed_positions_in_selected_phases=10, conditionally_disjoint_positions=10,
        effect_first_negative_profiles=effect_profiles, effect_terminal_address=terminal,
        original_effect_terminal_value=0xFF, remaining_positions=[],
        assumptions=['Normal entry through checked setup, preserved code and no IRQ or external register corruption',
                     'Original EXX/AF exchange context and fixed counters, no arbitrary internal entries',
                     'Effect State at A82C remains negative, the eight earlier State bytes may have any sign'],
        normal_completion_of_all_numeric_loops_proved=False,
        all_other_index_bases_or_global_WideTargetIndex_domain_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/WideTargetControlBasesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('WideTargetIndex: concrete conditional destination domains for all 10 ActionBoot/Controls indexed writes')
