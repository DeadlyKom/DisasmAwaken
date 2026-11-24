"""Цели IX у зарегистрированных прямых входов старого моста 3D2F.

Документация: ../../../Docs/ControlsLegacyLoadChain.md#цели-всех-зарегистрированных-входов-моста
"""
from hashlib import sha256
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    calls, port_calls, checked = [], [], 0
    pattern = re.compile(r'(CALL|JP|JR) (?:(?:NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})$')
    for group in flow:
        for index, row in enumerate(group['instructions']):
            raw = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            checked += 1
            match = pattern.fullmatch(row['operation'])
            if not match:
                continue
            target = int(match[2], 16)
            if not 0x5ED2 <= target < 0x5EDB:
                continue
            assert group['name'] == 'Controls' and row['slot'] == 23
            assert target in (0x5ED2, 0x5ED6)
            assert match[1] == 'CALL'
            if match[2] == '5ED2':
                port_calls.append(dict(PC=row['address'], operation=row['operation']))
                continue
            # Проверка непосредственной загрузки IX, между ней и CALL нет других инструкций.
            previous = group['instructions'][index - 1]
            setter = re.fullmatch(r'LD IX,#([0-9A-F]{4})', previous['operation'])
            assert setter and previous['slot'] == row['slot']
            assert previous['address'] + len(bytes.fromhex(previous['hex'])) == row['address']
            assert previous['offset'] + len(bytes.fromhex(previous['hex'])) == row['offset']
            calls.append(dict(phase=group['name'], PC=row['address'], setter_PC=previous['address'],
                              target=int(setter[1], 16), operation=row['operation']))
    assert checked == 50957
    assert [(row['PC'], row['target']) for row in calls] == [
        (0x5E59, 0x2F55), (0x5E91, 0x3FE5), (0x5EA3, 0x2740), (0x5EC9, 0x2F59)]
    control = next(group for group in flow if group['name'] == 'Controls')
    code = {row['address']: row for row in control['instructions']}
    assert code[0x5ED1]['operation'] == 'RET'
    assert [code[pc]['operation'] for pc in (0x5ED2, 0x5ED6, 0x5ED8)] == [
        'LD IX,#2A53', 'PUSH IX', 'JP #3D2F']
    assert code[0x5ED2]['offset'] + 4 == code[0x5ED6]['offset']
    assert code[0x5ED6]['offset'] + 2 == code[0x5ED8]['offset']
    assert port_calls
    constants = (ROOT / 'Includes/Const/Include.inc').read_bytes()
    section = constants.decode('utf-8-sig').split('module TrDosLegacy', 1)[1].split('endmodule', 1)[0]
    names = {name: int(value, 16) for name, value in re.findall(r'^\s*(\w+)\s+equ\s+#([0-9A-F]+)', section, re.M)}
    expected = {'PortOutput': 0x2A53, 'SeekInitial': 0x2F55, 'ReceiveSector': 0x3FE5,
                'ReadStatus': 0x2740, 'WaitReady': 0x2F59}
    assert all(names[name] == target for name, target in expected.items())
    rom_path = ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'
    rom = rom_path.read_bytes()
    assert sha256(rom).hexdigest() == 'e21d37271d087eab5ef8f88d8f3a58c8c19da1fa857b9790eaa974b231db9e13'
    assert rom[0x3D2F:0x3D31] == b'\x00\xC9'
    assert rom[0x2A53:0x2A56] == b'\xED\x79\xC9'
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        constants_sha256=sha256(constants).hexdigest(), dos_rom_sha256=sha256(rom).hexdigest(),
        original_instructions_checked=checked, direct_bridge_calls=calls,
        sequential_port_output_entry=dict(PC=0x5ED2, bridge_PC=0x5ED6, target=0x2A53,
                                          direct_calls_to_port_output=port_calls),
        distinct_ROM_targets=expected, bridge_ROM_hex=rom[0x3D2F:0x3D31].hex(),
        all_registered_direct_bridge_targets_are_ROM=True,
        original_worker_bytes_and_valid_nonoverlapping_stack_required=True,
        actual_worker_relocation_and_game_reachability_proved=False,
        indirect_generated_or_mid_instruction_entries_exhausted=False,
        sector_coordinates_or_archive_nonuse_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'LegacyDosTargetsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Старый мост: четыре прямых CALL и последовательный вход, пять явных целей ROM.')
    return result


if __name__ == '__main__':
    inspect()
