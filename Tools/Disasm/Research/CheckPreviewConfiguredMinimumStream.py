"""Полный DBE9 после E011 и DF46, ненулевой минимум и фактический bitmap.

Документация ../../../Docs/PreviewClippedFaceStream.md#растровый-контрпример-ненулевых-минимумов
"""
from hashlib import sha256
import json
from pathlib import Path

from Analyze import payload
from ProbePreviewPolygon import context, ROOT
from PreviewClippedFaceOracle import direct_registers
from PreviewEdgeRasterOracle import address


def main():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(e for e in manifest['entries'] if e['slot'] == 6)
    raw = payload(6)
    assert raw == disk[entry['offset']:entry['offset'] + entry['allocated_length']]
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    modified_bytes = (reports / 'ModifiedCode.json').read_bytes()
    code = {r['address']: r for g in json.loads(flow_bytes) if g['name'] == 'D3D'
            for r in g['instructions']}
    for row in code.values():
        b = bytes.fromhex(row['hex'])
        assert raw[row['offset']:row['offset'] + len(b)] == b
    mutable = {r['target'] + i for r in json.loads(modified_bytes)
               if r.get('target_region') == 'D3D' for i in range(r['size'])}
    points = ((0, 0), (7, 0), (0, 7))
    stream = bytes((3, 0, 5, 10, 0))
    profiles = []
    for minimum in ((0, 0), (16, 24)):
        memory, cpu, initial = context()
        memory.recording = False
        source = bytes(6144)
        memory[0x4000:0x5800] = source
        attributes = bytes(memory[0x5800:0x5B00])
        memory[0x6000:0x6005] = stream
        for i, (column, row) in enumerate(points):
            memory[0xC600 + 5*i:0xC605 + 5*i] = (column.to_bytes(2, 'little') +
                row.to_bytes(2, 'little') + b'\xA7')
        memory[0xD90D] = 19
        memory[0xC27B], memory[0xC23B], memory[0xC22B] = 0xA7, 0x5A, 0xF1
        memory[0xC24F], memory[0xC250] = 0xA7, 0x5A
        cpu.registers[:] = initial
        cpu.registers[6:8] = [175, 239]
        cpu.registers[4:6] = [minimum[1], minimum[0]]
        patched, phases = {}, []
        wanted = None
        for name, pc in (('configure', 0xE011), ('classify', 0xDF46), ('stream', 0xDBE9)):
            # Только внешние аргументы, коды сторон и операнды между фазами не заменяются.
            cpu.registers[24], cpu.registers[12] = pc, 0x7FFE
            if name == 'stream':
                cpu.registers[6:8] = [0x60, 0]
                wanted = direct_registers(cpu.registers, stream, bytes(memory[0xC600:0xC700]), 0xA7, source)
                assert wanted is not None and wanted['reasons'] == ['polygon']
            before_r = cpu.registers[15]
            m1, visited = 0, set()
            memory.writes, memory.recording = [], True
            for steps in range(20000):
                pc = cpu.registers[24]
                if pc == 0x3FFF:break
                row = code[pc]
                # Сверка полных инструкций с диском либо наблюдённой зарегистрированной самомодификацией.
                for i, original in enumerate(bytes.fromhex(row['hex'])):
                    at, actual = pc + i, memory[pc + i]
                    if actual != original:
                        assert at in mutable and patched.get(at) == actual, (pc, at)
                begin = len(memory.writes)
                m1 += 2 if memory[pc] in (0xCB, 0xDD, 0xED, 0xFD) else 1
                cpu.run()
                for at, value in memory.writes[begin:]:
                    assert isinstance(at, int)
                    patched[at] = value
                visited.add(pc)
            else:raise AssertionError(('Нет возврата', name, minimum))
            memory.recording = False
            assert cpu.registers[12] == 0x8000
            assert cpu.registers[15] == (before_r & 128) | ((before_r + m1) & 127)
            phases.append(dict(name=name, instructions=steps, M1=m1, writes=len(memory.writes)))
            if name == 'configure':
                assert bytes(memory[0xE7BA:0xE7BC]) == bytes(minimum)
            if name == 'classify':
                assert [memory[0xC604 + 5*i] for i in range(3)] == [0xF0]*3
            if name == 'stream':
                assert 0xD41B in visited and not {0xE171, 0xEAB6}.intersection(visited)
                assert all(cpu.registers[i] == value for i, value in enumerate(wanted['registers'])
                           if i not in (15, 25))
        assert bytes(memory[0x4000:0x5800]) == wanted['bitmap']
        assert bytes(memory[0x5800:0x5B00]) == attributes
        assert (memory[0xC27B], memory[0xC22B], memory[0xC24F], memory[0xC250]) == (0, 6, 0xA7, 0x5A)
        assert bytes(memory[0xC800:0xC806]) == b'\x00\x00\x07\x00\x00\x07'
        changed_pixels = [(row, col) for row in range(192) for col in range(256)
                          if memory[address(row, col)] & (128 >> (col & 7))]
        assert changed_pixels
        outside = [(row, col) for row, col in changed_pixels
                   if col < minimum[0] or row < minimum[1]]
        assert outside == (changed_pixels if minimum != (0, 0) else [])
        profiles.append(dict(min_column=minimum[0], min_row=minimum[1], max_column=239, max_row=175,
            phases=phases, changed_bitmap_bytes=sum(value != 0 for value in wanted['bitmap']),
            changed_pixels_row_column=changed_pixels, pixels_below_configured_minimum=outside,
            bitmap_sha256=sha256(wanted['bitmap']).hexdigest(),
            fill_executed=True, polygon_or_segment_clipping_executed=False,
            bitmap_and_attributes_compared=True, final_registers_except_R_T_compared=True,
            R_checked_by_per_instruction_M1=True, SeenFlags_unchanged=True, BlockCode_unchanged=True))
    assert profiles[0]['bitmap_sha256'] == profiles[1]['bitmap_sha256']
    dependencies = [Path(__file__), Path(__file__).with_name('ProbePreviewPolygon.py'),
        Path(__file__).with_name('PreviewClippedFaceOracle.py'),
        Path(__file__).with_name('PreviewPolygonOracle.py'),
        Path(__file__).with_name('PreviewFaceOrientationOracle.py')]
    report = dict(passed=True, profiles=profiles, cases=2,
        original_disk_sha256=manifest['sha256'], D3D_allocated_sha256=sha256(raw).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), modified_code_sha256=sha256(modified_bytes).hexdigest(),
        dependency_sha256={p.relative_to(ROOT).as_posix():sha256(p.read_bytes()).hexdigest() for p in dependencies},
        original_D3D_instructions_checked=len(code), classifier_codes_not_substituted=True,
        row_tables_prepared_by_original_6322_in_context_helper=True,
        scope='Два подготовленных профиля. Настоящие E011, DF46, полный DBE9 и полный растеризатор заливки до RET. Проекция вершин и игровой запуск не выполнялись. Это контрпример к гарантии произвольного настроенного окна, не полный договор ненулевых минимумов.',
        assembly_executed=False, native_execution=False, IRQ_executed=False)
    (reports / 'PreviewConfiguredMinimumStreamVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, cases=2, changed_pixels=len(profiles[1]['changed_pixels_row_column']),
                         stream_phases=[p['phases'][-1] for p in profiles]), ensure_ascii=False))
    return report


if __name__ == '__main__':main()
