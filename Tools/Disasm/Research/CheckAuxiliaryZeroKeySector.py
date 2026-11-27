"""Нулевые дополнительные ключи и отсутствие соответствующей точки в секторе карты.

Документация: ../../../Docs/AuxiliaryMapPoints.md#нулевой-ключ-и-сгенерированные-точки-сектора
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckMapSectorTables import reference
from CheckWorldSignature import signature
from CheckRowHighlight import make_context
from CheckMusic import Simulator, get_registers, PC, SP
from CheckIntro import ROOT


def main():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    contexts = []
    # Проверка всех физических контекстов, восемь кодов SAVE5 тоже сохраняются нулями.
    for slot in (4, 11, 12, 13, 14, 15, 16):
        offset = entries[slot]['offset'] + (0x383B if slot == 4 else 0)
        raw = disk[offset:offset + 512]
        keys = raw[0x148:0x168]
        codes = raw[0x16A:0x172]
        assert keys == bytes(32)
        assert codes == (bytes(8) if slot == 15 else bytes([1]) * 8)
        contexts.append(dict(slot=slot, context_disk_offset=offset,
            zero_key_slots=list(range(2, 10)), key_bytes_hex=keys.hex(), code_bytes_hex=codes.hex()))
    _, _, banks = make_context()
    memory = bytearray(65536)
    for origin, bank in ((0x4000, 5), (0x8000, 2), (0xC000, 1)):
        memory[origin:origin + 16384] = bytes(banks[bank])
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    code = {row['address']: row for group in json.loads(flow_bytes) for row in group['instructions']
            if group['name'] == 'Map'
            or group['name'] == 'Station' and 0xA9F3 <= row['address'] < 0xAA1D}
    cpu = Simulator(memory)
    initial = get_registers({'SP': 0x7FFE, 'HL': 0xF200, 'DE': 0x247A, 'BC': 0x36C9,
        'IX': 0x2468, 'IY': 0x5C3A, '^DE': 0}, None, False)
    visited = set()

    def run(entry):
        memory[0x7FFE:0x8000] = b'\xFF\x3F'
        cpu.registers[PC] = entry
        for steps in range(20000):
            pc = cpu.registers[PC]
            if pc == 0x3FFF:
                assert cpu.registers[SP] == 0x8000
                return steps
            row = code[pc]
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert bytes(memory[pc:pc + len(raw)]) == raw == disk[offset:offset + len(raw)]
            visited.add(pc)
            cpu.run()
        raise AssertionError('Не завершён исходный вычислитель ключа')

    # Исполнение настоящего построителя сектора с нулевыми старшими координатами.
    cpu.registers[:] = initial
    sector_steps = run(0xC474)
    sector = bytes(memory[0xF200:0xF300])
    expected, *_ = reference(0, 0)
    assert sector == expected
    pairs = [list(sector[index:index + 2]) for index in range(0, 256, 2)]
    assert [0, 0] not in pairs
    variants = []
    # Проверка всех возможных пятых байтов, которых в четырёхбайтовом ключе маркера нет.
    for variant in range(256):
        cpu.registers[:] = get_registers({'SP': 0x7FFE, 'HL': 0, 'DE': 0,
            'BC': 0x36C9, 'A': variant, 'IX': 0x2468, 'IY': 0x5C3A}, None, False)
        steps = run(0xC9B9)
        r = cpu.registers
        result = signature(0, 0, variant)
        assert r[0] == result['planet_count'] == 0 and r[1] == 0x44
        assert (r[6], r[7], r[4], r[5]) == (4, result['level'], 3, result['economy'])
        assert (r[2], r[3]) == (0x36, 0xC9)
        variants.append(dict(variant=variant, planets=0, level=r[7], economy=r[5], instructions=steps))
    name_bytes = (reports / 'CharacterSystemNameCompatibilityVerification.json').read_bytes()
    names = json.loads(name_bytes)
    assert names['passed'] and names['original_disk_sha256'] == manifest['sha256']
    assert names['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert names['producer_sha256'] == sha256(
        (Path(__file__).parent / 'CheckCharacterSystemNameCompatibility.py').read_bytes()).hexdigest()
    assert names['zero_key_name'] == 'Алфа-0/0-А'
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        helper_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
                       for name in ('CheckMapSectorTables.py', 'CheckWorldSignature.py')},
        physical_contexts=contexts, sector_high_coordinates=[0, 0], sector_pairs=pairs,
        sector_CPU_instructions=sector_steps, zero_low_coordinate_pair_present=False,
        sector_bytes_match_independent_recurrence=True, signature_variants=variants,
        all_256_variants_have_zero_planets=True, political_region=3,
        generated_zero_key_name=names['zero_key_name'], name_report_sha256=sha256(name_bytes).hexdigest(),
        executed_instruction_sites_physically_verified=len(visited),
        missing_generated_star_point_is_not_proof_of_absent_character=True,
        unknown_marker_entities_established=False, marker_slots_globally_unused_proved=False,
        CPU_execution=True, IRQ_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'AuxiliaryZeroKeySectorVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', 'utf-8')
    print(json.dumps(dict(passed=True, physical_contexts=len(contexts), sector_points=len(pairs),
        zero_point_present=False, signature_variants=len(variants)), ensure_ascii=False))


if __name__ == '__main__':
    main()
