"""База IY распределителя эффектов при входе через полётный диспетчер банка 3.

Документация: ../../../Docs/ActionWideVectorState.md#база-voxel-при-вызове-из-action
"""
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    code = {group['name']: {row['address']: row for row in group['instructions']} for group in json.loads(flow_bytes)}
    census_bytes = (reports / 'WideTargetIndexedStoresInspection.json').read_bytes()
    census = json.loads(census_bytes)
    assert census['passed'] and census['original_disk_sha256'] == manifest['sha256']
    assert census['producer_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/InspectWideTargetIndexedStores.py').read_bytes()).hexdigest()
    assert census['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    pool_bytes = (reports / 'WideTargetControlBasesInspection.json').read_bytes()
    pool = json.loads(pool_bytes)
    assert pool['passed'] and pool['original_disk_sha256'] == manifest['sha256']
    assert pool['producer_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/InspectWideTargetControlBases.py').read_bytes()).hexdigest()
    assert pool['indexed_census_sha256'] == sha256(census_bytes).hexdigest()
    assert pool['effect_terminal_address'] == 0xA82C and pool['original_effect_terminal_value'] == 255
    checked = []

    def verify(phase, pc):
        row = code[phase][pc]
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        checked.append(dict(phase=phase, PC=pc, operation=row['operation']))
        return row

    def sequence(phase, pc, operations):
        for operation in operations:
            row = verify(phase, pc)
            assert row['operation'] == operation
            pc += len(bytes.fromhex(row['hex']))

    # Проверка фактического назначения IY после выбора банка и до косвенной передачи управления.
    sequence('Action', 0x6CEF, ["EX AF,AF'", 'LD E,A', 'LD A,#13', 'CALL #AB1B',
        'LD A,E', 'LD IY,#A783', 'LD DE,#6D00', 'PUSH DE', 'JP (HL)'])
    # Проверка сохранения IY всеми настроечными префиксами четырёх публичных входов.
    prefixes = [row for pc, row in code['Voxel'].items() if 0xEC00 <= pc < 0xEC33]
    assert prefixes
    for row in prefixes:
        verify('Voxel', row['address'])
        assert not row['operation'].startswith(('LD IY', 'ADD IY', 'INC IY', 'DEC IY', 'POP IY', 'EX (SP),IY', 'CALL ', 'RST '))
    sequence('Voxel', 0xEC33, ['LD BC,#0012', 'ADD IY,BC', 'LD A,(IY+#07)',
        'AND A', 'RET M', 'JR NZ,#EC36', 'EXX'])
    sites = [row for row in census['sites'] if row['phase'] == 'Voxel']
    assert len(sites) == 18 and {row['signed_displacement'] for row in sites} == set(range(18))
    body = [row for pc, row in code['Voxel'].items() if 0xEC3F <= pc < 0xEC7F]
    for row in body:
        verify('Voxel', row['address'])
        assert not row['operation'].startswith(('LD IY', 'ADD IY', 'INC IY', 'DEC IY', 'POP IY', 'EX (SP),IY', 'CALL ', 'RST '))
    assert code['Voxel'][0xEC7E]['operation'] == 'RET'
    # Расчёт всех выбранных слотов до сохранного отрицательного State, значения записываемых полей адрес не меняют.
    targets = set(census['fixed_and_upper_alias_targets'])
    bases = [0xA795 + 18 * index for index in range(8)]
    selections = []
    for index, base in enumerate(bases):
        addresses = [base + offset for offset in range(18)]
        assert not targets.intersection(addresses)
        selections.append(dict(slot=index, IY=base, destination_interval=[base, base + 17]))
    assert 0xA783 + 9 * 18 + 7 == pool['effect_terminal_address']
    # Проверка другого смысла того же числового входа EC0E в загрузчике.
    sequence('ActionBoot', 0x42A0, ['LD A,#19', 'CALL #AB1B', 'CALL #EC0E'])
    symbols_bytes = (reports / 'Symbols.json').read_bytes()
    symbols = json.loads(symbols_bytes)
    assert symbols['Controls.InitializeTextWindow.Entry'] == symbols['Voxel.ConfigureSmallEffect.Entry'] == 0xEC0E
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        indexed_census_sha256=sha256(census_bytes).hexdigest(), effect_pool_report_sha256=sha256(pool_bytes).hexdigest(),
        symbols_sha256=sha256(symbols_bytes).hexdigest(), checked_original_instructions=checked,
        callback_dispatcher=0x6CEF, seeded_IY=0xA783, required_original_Voxel_bank=3,
        qualified_indexed_store_positions=sites, count=18, selected_slots=selections,
        full_destination_interval=[0xA795, 0xA824], negative_terminal_State=0xA82C,
        terminal_failure_has_no_record_writes=True,
        boot_EC0E_numeric_match=dict(PC=0x42A5, selected_page=0x19, required_bank=1,
            target='Controls.InitializeTextWindow', not_Voxel_allocator=True),
        assumptions=['Normal Action dispatcher entry with a target among the four original effect-creation entries',
                     'Unlocked paging selects bank 3 and original code remains accessible',
                     'State at A82C remains negative, each earlier State may be zero, positive or negative',
                     'No code/stack/IRQ corruption, input State and stored data may have any byte values'],
        arbitrary_direct_Voxel_entries_or_other_incoming_IY_covered=False,
        all_other_index_bases_or_global_WideTargetIndex_domain_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/WideTargetVoxelBasesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('WideTargetIndex: 18 Voxel stores target the effect pool for the original bank-3 dispatcher context')
