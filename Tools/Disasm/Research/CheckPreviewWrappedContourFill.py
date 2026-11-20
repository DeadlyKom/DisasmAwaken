"""Настоящий выход клиппера с X=255 и его последующая заливка.

Документация: ../../../Docs/PreviewClipIntersections.md#заливка-принятого-контура-с-x255
"""
from hashlib import sha256
import json

from ProbePreviewPolygon import ROOT, context
from PreviewPolygonOracle import literal_mask_writes
from CheckPreviewPolygon import PolygonRefresh
from skoolkit.simutils import PC, SP


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 6)
    raw = disk[entry['offset']:entry['offset'] + entry['length']]
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    code = next(group['instructions'] for group in json.loads(flow_bytes) if group['name'] == 'D3D')
    for row in code:
        instruction = bytes.fromhex(row['hex'])
        assert raw[row['offset']:row['offset'] + len(instruction)] == instruction

    memory, cpu, initial = context()
    assert bytes(memory[0xC000:0xC200]) == raw[:512]
    cpu.registers[:] = initial
    cpu.registers[6:8], cpu.registers[4:6] = [71, 111], [0, 0]
    cpu.run(start=0xE011, stop=0x3FFF)
    prepared = memory.copy()
    vertices = ((-32512, -32512), (0, 766), (50, 30))
    contour_bytes = [19, 0, 255, 0, 184, 71, 47, 71, 50, 30]
    contour = list(zip(contour_bytes[1::2], contour_bytes[::2]))
    profiles = []

    def enter(address):
        # Подготовка только обычной внешней рамки возврата, прочие регистры сохраняются.
        memory[0x7FFE:0x8000] = [255, 63]
        cpu.registers[SP], cpu.registers[PC] = 0x7FFE, address

    def run_bounded(limit=100000):
        for steps in range(limit):
            if cpu.registers[PC] == 0x3FFF:
                assert cpu.registers[SP] == 0x8000
                return steps
            cpu.run()
        raise AssertionError(('Превышен предел инструкций', cpu.registers[PC]))

    for mode in range(5):
        memory.recording = False
        memory[:] = prepared
        cpu.registers[:] = initial
        memory[0xC23B] = mode
        # Подготовка трёх проецированных вершин без подстановки результата клиппера.
        for index, point in enumerate(vertices):
            memory[0xC600 + 5 * index:0xC605 + 5 * index] = list(
                b''.join((value & 65535).to_bytes(2, 'little') for value in point)) + [0]
        memory[0xD90D] = 19
        enter(0xDF46)
        classifier_steps = run_bounded()
        assert [memory[0xC604 + 5 * i] for i in range(3)] == [0x5A, 0xB4, 0xF0]
        memory[0xB000:0xB003] = [0, 5, 10]
        cpu.registers[6:8], cpu.registers[2] = [0xB0, 0], 3
        enter(0xE171)
        clip_steps = run_bounded()
        assert not cpu.registers[1] & 1
        assert memory[0xC22B] == 10 and memory[0xC800:0xC80A] == contour_bytes

        # Независимый адресный растр берётся от фактически полученного контура.
        expected, expected_writes = literal_mask_writes(memory, contour, mode, raw[:512])
        enter(0xD41B)
        refresh = PolygonRefresh(memory)
        refresh.start(cpu.registers[15])
        pixel_writes = []
        memory.writes = []
        memory.recording = True
        for steps in range(100000):
            pc = cpu.registers[PC]
            if pc == 0x3FFF:
                break
            if memory[pc] == 0x02:
                pixel_writes.append((cpu.registers[2] * 256 + cpu.registers[3], cpu.registers[0]))
            refresh.before(cpu.registers)
            cpu.run()
            refresh.after(cpu.registers)
        else:
            raise AssertionError('Заливка не вернулась')
        memory.recording = False
        refresh.finish(memory, cpu.registers)
        assert cpu.registers[SP] == 0x8000
        assert pixel_writes == expected_writes
        assert all(0x4000 <= address < 0xC000 for address, _ in pixel_writes)
        assert all(memory[address] == expected[address] for address in {p for p, _ in pixel_writes})
        assert bytes(memory[0xC000:0xC200]) == raw[:512]
        assert memory[0xC800:0xC80A] == contour_bytes
        profiles.append(dict(mode=mode, classifier_instructions=classifier_steps,
            clip_instructions=clip_steps, fill_instructions=steps,
            pixel_writes=len(pixel_writes), pixel_address_range=[min(p for p, _ in pixel_writes),
                max(p for p, _ in pixel_writes)], banked_pixel_writes=0,
            exact_pixel_write_order_and_values_match_independent_address_oracle=True,
            original_mask_pages_and_accepted_contour_preserved=True,
            normal_returns=True))

    report = dict(passed=True, original_disk_sha256=manifest['sha256'], D3D_sha256=sha256(raw).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), original_instructions_checked=len(code),
        input_vertices_column_row=vertices, configured_maximum_column_row=[111, 71],
        classifier_outcodes=[0x5A, 0xB4, 0xF0], accepted_contour_column_row_bytes=contour_bytes,
        original_line_table_builder_executed=True, resulting_line_table_origin=[0, 0],
        profiles=profiles, memory_between_classifier_clipper_and_filler_retained=True,
        register_frames_reset_between_stages=False, ordinary_return_frame_prepared_for_each_stage=True,
        projected_vertices_are_prepared_not_an_original_model_trace=True,
        all_accepted_contours_preserve_mask_pages_proved=False,
        global_extra_mask_field_role_proved=False, full_scene_or_model_projection_executed=False,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'PreviewWrappedContourFillVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, modes=len(profiles), profiles=profiles), ensure_ascii=False))


if __name__ == '__main__':
    check()
