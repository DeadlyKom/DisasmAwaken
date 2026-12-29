"""Выбор ветки чтения CODE по #5CF9 при пяти обращениях к службе #0E.

Документация: ../../../Docs/ActionNewsOrdersAndJumpCost.md#режим-чтения-code
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckMusic import Simulator, get_registers, PC, SP
from skoolkit.simutils import C


ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'


def check():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    slots = {item['slot']: item for item in manifest['entries']}
    source = (REPORTS / 'ControlFlow.json').read_bytes()
    rom = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    rom_hash = sha256(rom).hexdigest()
    original = (REPORTS / 'TRDOSActionFileRequestVerification.json').read_bytes()
    load = json.loads(original)
    assert load['passed'] and load['dos_rom_sha256'] == rom_hash
    assert load['original_disk_sha256'] == manifest['sha256']
    assert load['control_flow_sha256'] == sha256(source).hexdigest()
    assert load['game_filename_copy_executed'] and load['original_header_preparation_and_sector_reader_executed']
    assert len(load['profiles']) == 2
    for profile in load['profiles']:
        assert [entry['read_flag'] for entry in profile['CODE_preparation_inputs']] == [0]
        visited = {entry['pc'] for entry in profile['visited_instruction_contexts']
                   if entry['rom_sha256'] == rom_hash}
        assert {0x195C, 0x195F, 0x1961, 0x1E3D, 0x3FEC} <= visited
        assert 0x1964 not in visited

    # Проверка разных физических копий кода, включая два загрузчика с переходом через JP.
    sites = []
    for region in json.loads(source):
        code = {row['address']: row for row in region['instructions']}
        for address, row in code.items():
            if row['operation'] != 'LD (#5CF9),A':
                continue
            ram = bytearray(65536)
            pc = address - 1
            assert code[pc]['operation'] == 'XOR A'
            for _ in range(6):
                ins = code[pc]
                assert ins['slot'] == row['slot']
                data = bytes.fromhex(ins['hex'])
                start = slots[ins['slot']]['offset'] + ins['offset']
                assert disk[start:start + len(data)] == data
                ram[pc:pc + len(data)] = data
                pc += len(data)
                if ins['operation'] in ('CALL #3D13', 'JP #3D13'):
                    break
            else:
                raise AssertionError((region['name'], address))
            ram[0x5CF9] = 0xFF
            cpu = Simulator(ram)
            cpu.registers[:] = get_registers(dict(PC=address-1, SP=0xBFFE, AF=0xFF00), None, False)
            for _ in range(6):
                cpu.run()
                if cpu.registers[PC] == 0x3D13:
                    break
            assert cpu.registers[PC] == 0x3D13 and ram[0x5CF9] == 0
            assert cpu.registers[C] == 0x0E
            sites.append(dict(region=region['name'], slot=row['slot'], offset=row['offset'],
                              address=address, dispatch=ins['operation'], stack=cpu.registers[SP]))
    assert {(s['region'], s['address']) for s in sites} == {
        ('StationExit', 0x422E), ('Action', 0x422C), ('Controls', 0x4025),
        ('Controls', 0x4217), ('StationFinalExit', 0x4050)}

    # Раздельный вход в ветку чтения, значения #01..#FF являются контрольными.
    assert rom[0x195C:0x196A] == bytes.fromhex('3A F9 5C FE FF C2 3D 1E ED 53 F4 5C 0E 00')
    ram = bytearray(65536)
    ram[:0x4000] = rom
    cpu = Simulator(ram)
    outcomes = Counter()
    for flag in range(256):
        cpu.registers[:] = get_registers(dict(PC=0x195C, DE=0x3911, BC=0x4242), None, False)
        ram[0x5CF9] = flag
        ram[0x5CF4:0x5CF6] = b'\xAA\x55'
        for pc in (0x195C, 0x195F, 0x1961):
            assert cpu.registers[PC] == pc
            cpu.run()
        outcomes[cpu.registers[PC]] += 1
        if flag == 0xFF:
            assert cpu.registers[PC] == 0x1964
            cpu.run()
            cpu.run()
            assert cpu.registers[PC] == 0x196A and cpu.registers[C] == 0
            assert ram[0x5CF4:0x5CF6] == b'\x11\x39'
        else:
            assert cpu.registers[PC] == 0x1E3D
            assert ram[0x5CF4:0x5CF6] == b'\xAA\x55'
    assert outcomes == {0x1E3D: 255, 0x1964: 1}
    result = dict(passed=True, original_disk_sha256=manifest['sha256'], dos_rom_sha256=rom_hash,
                  control_flow_sha256=sha256(source).hexdigest(), producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  file_request_sha256=sha256(original).hexdigest(), game_prefixes=sites, checked_CODE_profiles=2,
                  branch_1E3D=outcomes[0x1E3D], branch_1964=outcomes[0x1964],
                  read_branch_and_prefix_tested_separately=True, other_DOS_services_or_versions_proved=False,
                  assembly_executed=False, native_execution=False)
    (REPORTS / 'TrDosLoadModeVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Запросы CODE:', len(sites), 'Значения флага:', sum(outcomes.values()))


if __name__ == '__main__':
    check()
