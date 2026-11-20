"""Развёрнутые LDI снимка экрана и сохранение связанных индексов при восьми отображениях.

Документация: ../../../Docs/MoveDrawItem.md#развёрнутый-перенос-экрана
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckActionParameterActivation import RecordedBanks
from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers
from CheckRowHighlight import make_context
from CheckScreenUpdate import put


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {e['slot']: e for e in manifest['entries']}
    allocation_hashes = {}
    for slot in (4, 7):
        entry = entries[slot]
        raw = (ROOT / (entry['path'] + '.sectors.bin')).read_bytes()
        assert raw == disk[entry['offset']:entry['offset'] + entry['allocated_length']]
        allocation_hashes[str(slot)] = sha256(raw).hexdigest()
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    station = {r['address']: r for g in flow if g['name'] == 'Station' for r in g['instructions']}
    boot = [r for g in flow if g['name'] == 'StationBoot' for r in g['instructions'] if 0x4254 <= r['address'] < 0x4278]
    prefix = [station[pc]['operation'] for pc in (0xA4AC, 0xA4AF, 0xA4B2)]
    assert prefix == ['LD HL,#4000', 'LD DE,#C000', 'LD BC,#1B00']
    loop = [station[pc] for pc in range(0xA4B5, 0xA6B5, 2)]
    assert len(loop) == 256 and all(r['operation'] == 'LDI' and r['hex'] == 'eda0' for r in loop)
    assert station[0xA6B5]['operation'] == 'JP PE,#A4B5'
    checked = boot + [station[pc] for pc in (0xA4AC, 0xA4AF, 0xA4B2, 0xA6B5)] + loop
    for row in checked:
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
    modified_bytes = (reports / 'ModifiedCode.json').read_bytes()
    assert not [r for r in json.loads(modified_bytes) if r.get('target_region', r['region']) == 'Station'
                and r['target'] < 0xA6B8 and r['target'] + r['size'] > 0xA4AC]
    binding_bytes = (reports / 'StationBootBoundItemIndicesVerification.json').read_bytes()
    items = json.loads(binding_bytes)['bound_draw_handlers']
    assert len(items) == 46
    _, _, banks = make_context()
    memory = RecordedBanks(banks=[bytearray(b) for b in banks], out7ffd=0x10)
    for row in boot:
        put(memory, row['address'], bytes.fromhex(row['hex']))
    cpu = Simulator(memory, config={'fast_ldir': False, 'fast_djnz': False})
    # Исполнение настоящего восстановления геометрии и связывания 46 индексов.
    cpu.registers[:] = get_registers(dict(PC=0x4254, SP=0xBFFE, IY=0x5C3A), None, False)
    for _ in range(3000):
        if cpu.registers[PC] == 0x4278:
            break
        cpu.run()
    else:
        raise AssertionError('binding_limit')
    for item in items:
        assert memory[item['operand']:item['operand'] + 2] == [item['index'], 0]
    for row in [station[pc] for pc in (0xA4AC, 0xA4AF, 0xA4B2, 0xA6B5)] + loop:
        raw = bytes.fromhex(row['hex'])
        assert bytes(memory[row['address']:row['address'] + len(raw)]) == raw
    baseline = [bytes(b) for b in memory.banks]
    fields = {(5 if item['operand'] < 0x8000 else 2, (item['operand'] + i) & 0x3FFF)
              for item in items for i in range(2)}
    assert len(fields) == 92
    # Полное адресное исключение индексов для любого верхнего банка.
    for bank in range(8):
        assert not fields.intersection((bank, offset) for offset in range(6912))
    cases = []
    # Проверка 27 проходов, включая само-копирование при отображении банка 5.
    for bank in range(8):
        for pattern in range(3):
            for flags in (0, 255):
                memory.recording = False
                for number in range(8):
                    memory.banks[number][:] = baseline[number]
                memory.out7ffd(0x10 | bank)
                screen = bytes(6912) if pattern == 0 else bytes([255]) * 6912 if pattern == 1 else bytes(
                    (i * 73 + (i >> 5) * 19) & 255 for i in range(6912))
                memory.banks[5][:6912] = screen
                expected = [bytearray(b) for b in memory.banks]
                expected[bank][:6912] = screen
                seed = (bank * 37 + flags + pattern) & 255
                cpu.registers[:] = get_registers(dict(PC=0xA4AC, SP=0xBFFE, AF=0x1700 | flags, R=seed), None, False)
                memory.writes = []
                memory.recording = True
                rounds = 0
                for _ in range(7100):
                    pc = cpu.registers[PC]
                    if pc == 0xA6B8:
                        break
                    if pc == 0xA4B5:
                        assert cpu.registers[2] * 256 + cpu.registers[3] == 6912 - 256 * rounds
                        rounds += 1
                    cpu.run()
                else:
                    raise AssertionError(('copy_limit', bank, pattern, flags))
                memory.recording = False
                r = cpu.registers
                assert rounds == 27 and r[2:8] == [0, 0, 0xDB, 0, 0x5B, 0]
                last_sum = (0x17 + screen[-1]) & 255
                expected_f = (flags & 0xC1) | (last_sum & 8) | ((last_sum & 2) << 4)
                assert r[:2] == [0x17, expected_f] and r[SP] == 0xBFFE
                assert r[15] == (seed & 128) | ((seed + 13854) & 127)
                assert memory.writes == [(bank, i, value) for i, value in enumerate(screen)]
                assert all(bytes(a) == bytes(b) for a, b in zip(memory.banks, expected))
                assert all(memory[e['operand']:e['operand'] + 2] == [e['index'], 0] for e in items)
                cases.append(dict(upper_bank=bank, pattern=pattern, initial_F=flags, blocks=rounds, byte_writes=6912))
    fixed_bytes = (reports / 'StationFixedBlockIndexWritesInspection.json').read_bytes()
    fixed = json.loads(fixed_bytes)
    assert fixed['passed'] and fixed['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    covered = {(r['region'], r['PC']) for r in fixed['fixed_LDIR_sites']} | {('Station', r['address']) for r in loop}
    remaining = [r for r in fixed['block_inventory'] if (r['region'], r['PC']) not in covered]
    assert len(covered) == 279 and len(remaining) == 17
    helpers = ('CheckRowHighlight.py', 'CheckActionParameterActivation.py', 'CheckScreenUpdate.py')
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(), modified_code_sha256=sha256(modified_bytes).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_allocation_sha256=allocation_hashes,
        helper_source_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
                              for name in helpers},
        boot_binding_report_sha256=sha256(binding_bytes).hexdigest(),
        fixed_block_report_sha256=sha256(fixed_bytes).hexdigest(), cases=cases, copy_CPU_cases=len(cases),
        original_binding_executed=True, actual_256_LDI_sites=256, repeated_blocks=27,
        fixed_copy_bytes=6912, suffix_M1=13854, full_eight_bank_RAM_and_ordered_writes_checked=True,
        bound_indices_preserved_in_all_8_upper_bank_profiles=True,
        raw_suffix_entry=0xA4AC, stop_before_SuspendPointer_call=0xA6B8,
        full_BeginScreenUpdate_page_selection_and_pointer_restore_executed=False,
        fixed_and_screen_copy_sites_accounted_for=279, remaining_block_sites=remaining,
        other_block_or_nonblock_writers_exhausted=False, whole_station_list_invariant_proved=False,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'ScreenCopyBoundIndicesVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, copy_CPU_cases=len(cases), LDI_sites=256, remaining_block_sites=17)))


if __name__ == '__main__':
    check()
