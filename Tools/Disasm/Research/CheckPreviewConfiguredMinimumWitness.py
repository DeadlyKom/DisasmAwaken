"""Ненулевые минимумы E011, настоящий DF46 и полный E171 на одном контуре.

Документация ../../../Docs/PreviewClipPolygon.md#контур-ниже-настроенных-минимумов
"""
from hashlib import sha256
import json
from pathlib import Path

from Analyze import payload
from CheckIntro import ROOT
from CheckMusic import Simulator, get_registers, PC, SP
from CheckPreviewCoordinateMultiply import Memory


def main():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {e['slot']: e for e in manifest['entries']}
    raw = payload(6)
    e = entries[6]
    assert raw == disk[e['offset']:e['offset'] + e['allocated_length']]
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    modified_bytes = (reports / 'ModifiedCode.json').read_bytes()
    code = {r['address']: r for g in json.loads(flow_bytes) if g['name'] == 'D3D'
            for r in g['instructions']}
    for row in code.values():
        b = bytes.fromhex(row['hex'])
        assert raw[row['offset']:row['offset'] + len(b)] == b
    mutable = {r['target'] + i for r in json.loads(modified_bytes)
               if r.get('target_region') == 'D3D' for i in range(r['size'])}
    points = ((0, 0), (1, 0), (0, 1))
    output = bytes(v for point in points for v in point)
    profiles = []
    for min_column, min_row in ((0, 0), (2, 0), (0, 2), (2, 2), (16, 24), (239, 175)):
        memory = Memory([0] * 65536)
        memory[0xC000:0xC000 + len(raw)] = raw
        memory[0x7FFE:0x8000] = bytes.fromhex('FF3F')
        memory[0x8CF0:0x8CF3] = bytes((0, 5, 10))
        for i, (column, line) in enumerate(points):
            memory[0xC600 + 5*i:0xC605 + 5*i] = (column.to_bytes(2, 'little') +
                line.to_bytes(2, 'little') + b'\xA7')
        # NextOffset включает четыре байта служебного сдвига классификатора.
        memory[0xD90D] = 3*5 + 4
        memory[0xC7FF:0xC901] = [0xA7] * 258
        memory[0xC24F], memory[0xC250], memory[0xC22B] = 255, 255, 255
        cpu = Simulator(memory)
        cpu.registers[:] = get_registers(dict(SP=0x7FFE, HL=0xAFEF,
            DE=(min_row << 8) | min_column, BC=0x1357, AF=0xA55A,
            IX=0x2468, IY=0x5C3A), None, False)
        patched = {}
        phases = []
        for name, entry in (('configure', 0xE011), ('classify', 0xDF46), ('polygon', 0xE171)):
            # Подготовка аргументов внешнего вызова, коды и углы между фазами не заменяются.
            cpu.registers[PC], cpu.registers[SP] = entry, 0x7FFE
            if name == 'polygon':
                cpu.registers[6:8] = [0x8C, 0xF0]
                cpu.registers[2:4] = [3, 0x37]
            memory.writes, memory.recording = [], True
            for steps in range(10000):
                pc = cpu.registers[PC]
                if pc == 0x3FFF:break
                row = code[pc]
                # Проверка исполняемых байтов, включая ранее записанные операнды настройки.
                for i, original in enumerate(bytes.fromhex(row['hex'])):
                    address = pc + i
                    actual = memory[address]
                    if actual != original:
                        assert address in mutable and patched.get(address) == actual, (pc, address)
                before = len(memory.writes)
                cpu.run()
                for address, value in memory.writes[before:]:
                    assert isinstance(address, int)
                    patched[address] = value
            else:raise AssertionError(('Нет возврата', name, min_column, min_row))
            memory.recording = False
            assert cpu.registers[SP] == 0x8000
            phases.append(dict(name=name, entry=entry, instructions=steps, writes=len(memory.writes)))
            if name == 'configure':
                assert bytes(memory[0xE7BA:0xE7BC]) == bytes((min_column, min_row))
                assert (memory[0xDF64], memory[0xDF7F]) == (240, 176)
            if name == 'classify':
                assert [memory[0xC604 + 5*i] for i in range(3)] == [0xF0] * 3
        assert bytes(memory[0xC800:0xC806]) == output
        assert bytes(memory[0xC806:0xC900]) == b'\xA7' * 250
        assert memory[0xC7FF] == memory[0xC900] == 0xA7
        assert (memory[0xC22B], memory[0xC24F], memory[0xC250]) == (6, 0, 0)
        assert (cpu.registers[6]*256 + cpu.registers[7], cpu.registers[2],
                cpu.registers[3], cpu.registers[0], cpu.registers[1]) == (0x8CF3, 0, 0x37, 6, 0x42)
        outside = [list(p) for p in points if p[0] < min_column or p[1] < min_row]
        assert len(outside) == (0 if (min_column, min_row) == (0, 0) else 3)
        profiles.append(dict(min_column=min_column, min_row=min_row, max_column=239, max_row=175,
            input_points=points, original_classifier_codes=[0xF0]*3,
            accepted_output_hex=output.hex(), output_points_below_configured_minimum=outside,
            final_AF=0x0642, SeenFlags_from_FF_to_00=True, BlockCode_from_FF_to_00=True,
            phases=phases, all_calls_complete=True))
    report = dict(passed=True, profiles=profiles, cases=len(profiles),
        original_disk_sha256=manifest['sha256'], D3D_sha256=sha256(raw).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), modified_code_sha256=sha256(modified_bytes).hexdigest(),
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        D3D_allocated_bytes=len(raw), sector_tail_included=True,
        original_instructions_compared=len(code), patched_operands_checked_against_observed_writes=True,
        projection_coordinates_prepared=True, classifier_codes_not_substituted=True,
        RenderPreviewClippedFaces_executed=False, arbitrary_nonzero_minimum_contract_proved=False,
        scope='Шесть настроек одного треугольника. Настоящие ConfigurePreviewClip, ClassifyPreviewVertices и ClipPreviewPolygon выполнены до полного RET. Полный потоковый рисователь, проекция, IRQ и нативная игра не исполнялись. Точность всех регистров и T не заявляется.',
        assembly_executed=False, native_execution=False, IRQ_executed=False)
    (reports / 'PreviewConfiguredMinimumWitnessVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, cases=len(profiles), nonzero_minimum_acceptance_witnesses=5,
                         output=output.hex()), ensure_ascii=False))
    return report


if __name__ == '__main__':main()
