"""Полная заливка принятых невыпуклых граней исходных модельных потоков.

Документация: ../../../Docs/ActionModelPackets.md#заливка-принятых-невыпуклых-контуров
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckActionModelFaceConvexity import inspect
from CheckActionParameterActivation import RecordedBanks, Simulator, get_registers, PC, SP
from CheckIntro import ROOT


def main():
    results, parent_results = [], []
    model_snapshot = {}
    parent_done = set()
    parent_contours, parent_rows = {}, {}
    reports = ROOT / 'Tools/Disasm/Reports'
    previous = (reports / 'ActionModelFaceConvexityInspection.json').read_bytes()
    flow_raw = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_raw)
    instruction_rows = {row['address']: row for region in flow if region['name'] == 'Action'
                        for row in region['instructions']}
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entries = {row['slot']: row for row in manifest['entries']}
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    checked = 0
    for row in instruction_rows.values():
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        checked += 1

    def capture_model(memory, cpu, profile):
        # Снимок снят сразу после TransformObjectVertices, до отдельной проверки граней.
        model_snapshot.clear()
        model_snapshot.update(profile=profile, banks=[bytearray(bank) for bank in memory.banks],
                              registers=cpu.registers.copy())

    def parent_renderer(face):
        profile = model_snapshot['profile']
        key = (face['model_offset'], face['matrix_index'])
        assert key == (profile['model_offset'], profile['matrix_index'])
        wanted_points = [tuple(point) for point in face['points']]
        if key in parent_done:
            matched = any(row['points'] == wanted_points for row in parent_contours[key])
            parent_rows[key]['matched_accepted_nonconvex_faces'] += int(matched)
            parent_rows[key]['accepted_nonconvex_faces_not_drawn'] += int(not matched)
            return
        parent_done.add(key)
        memory = RecordedBanks(banks=[bytearray(bank) for bank in model_snapshot['banks']], out7ffd=0x10)
        cpu = Simulator(memory)
        cpu.registers[:] = model_snapshot['registers']
        # Продолжение исходного родителя после TransformObjectVertices, до классификации и выбора рисователя.
        cpu.registers[PC], cpu.registers[SP] = 0xE4E4, 0xBFFE
        assert memory[0xBFFE:0xC000] == [0xFF, 0x3F]
        entry_HL = cpu.registers[6] * 256 + cpu.registers[7]
        memory.writes = []
        memory.recording = True
        fills, extra, pixels, outside = [], [], Counter(), []
        renderer_entries = []
        classified_AF = None
        for operations in range(500000):
            pc = cpu.registers[PC]
            if pc == 0xE4FD:
                break
            assert pc in instruction_rows, (profile, hex(pc))
            if pc == 0xE4E7:
                classified_AF = cpu.registers[0] * 256 + cpu.registers[1]
            if pc in (0xDD23, 0xDBBD) and (not renderer_entries or renderer_entries[-1] != pc):
                renderer_entries.append(pc)
            if pc == 0xD511:
                count = memory[0x9BA3] // 2
                contour = [(memory[0x9001 + 2 * index], memory[0x9000 + 2 * index]) for index in range(count)]
                fills.append(dict(points=contour, mode=memory[0xD560]))
            if pc == 0xD1C0:
                extra.append(dict(BC=cpu.registers[2] * 256 + cpu.registers[3], A=cpu.registers[0]))
            before = len(memory.writes)
            cpu.run()
            if instruction_rows[pc]['operation'] == 'LD (BC),A' and 0xD1C0 <= pc < 0xD268:
                written = memory.writes[before:]
                assert len(written) == 1
                bank, offset, value = written[0]
                address = offset + (0x8000 if bank == 2 else 0x4000 if bank == 5 else 0xC000)
                pixels[address] += 1
                if not 0x8000 <= address < 0x8C00:
                    outside.append(dict(PC=pc, address=address, value=value))
        else:
            raise AssertionError(('Родитель не вернулся', profile, cpu.registers[PC]))
        assert cpu.registers[SP] == 0xBFFE and classified_AF is not None
        matched = any(row['points'] == wanted_points for row in fills)
        parent_contours[key] = fills
        row = dict(**profile, entry_HL=entry_HL, instructions=operations,
            final_PC=cpu.registers[PC], final_SP=cpu.registers[SP],
            classified_AF=classified_AF, renderer_entries=renderer_entries,
            fills_count=len(fills), fill_mode_counts=dict(Counter(item['mode'] for item in fills)),
            contour_sequence_sha256=sha256(json.dumps(fills, sort_keys=True).encode()).hexdigest(),
            matched_accepted_nonconvex_faces=int(matched), accepted_nonconvex_faces_not_drawn=int(not matched),
            extra_D1C0_entries=extra, pixel_stores=sum(pixels.values()),
            pixel_address_interval=[min(pixels), max(pixels)] if pixels else None,
            pixel_stores_outside_bitmap=outside)
        parent_results.append(row)
        parent_rows[key] = row

    def fill_face(source, face):
        if face['status'] != 'nonconvex' or not face['accepted']:
            return
        parent_renderer(face)
        # Снимок сохраняет фактический результат исходного преобразования модели.
        memory = RecordedBanks(banks=[bytearray(bank) for bank in source.banks], out7ffd=0x10)
        points = face['points']
        for index, (row, column) in enumerate(points):
            memory[0x9000 + 2 * index] = column
            memory[0x9001 + 2 * index] = row
        memory[0x9BA3] = 2 * len(points)
        mode = (face['header'] >> 4) & 7
        memory[0xD560] = mode
        memory[0xBFFE], memory[0xBFFF] = 0xFF, 0x3F
        cpu = Simulator(memory)
        cpu.registers[:] = get_registers(dict(PC=0xD511, SP=0xBFFE,
            HL=0x1357, DE=0x2468, BC=0x369C, IX=0xABCD, IY=0x5C3A), None, False)
        memory.writes = []
        memory.recording = True
        pixels, extra_entries, widths, outside = Counter(), [], Counter(), []
        visited = set()
        for operations in range(200000):
            pc = cpu.registers[PC]
            if pc == 0x3FFF:
                break
            assert pc in instruction_rows, (face, hex(pc))
            visited.add(pc)
            if pc == 0xD1C0:
                extra_entries.append(dict(BC=cpu.registers[2] * 256 + cpu.registers[3], A=cpu.registers[0]))
            if pc == 0xD243:
                target = memory[pc + 1] + 256 * memory[pc + 2]
                widths[target] += 1
            before = len(memory.writes)
            cpu.run()
            if instruction_rows[pc]['operation'] == 'LD (BC),A' and 0xD1C0 <= pc < 0xD268:
                writes = memory.writes[before:]
                assert len(writes) == 1
                bank, offset, value = writes[0]
                address = offset + (0x8000 if bank == 2 else 0x4000 if bank == 5 else 0xC000)
                pixels[address] += 1
                if not 0x8000 <= address < 0x8C00:
                    outside.append(dict(PC=pc, address=address, value=value))
        else:
            raise AssertionError(('Заполнитель не вернулся за лимит', face, cpu.registers[PC]))
        assert cpu.registers[SP] == 0xC000
        memory.recording = False
        results.append(dict(**face, mode=mode, instructions=operations,
            final_PC=cpu.registers[PC], final_SP=cpu.registers[SP],
            extra_D1C0_entries=extra_entries,
            computed_span_targets={f'{key:04X}': value for key, value in sorted(widths.items())},
            pixel_stores=sum(pixels.values()),
            pixel_address_interval=[min(pixels), max(pixels)] if pixels else None,
            pixel_stores_outside_bitmap=outside,
            visited_instruction_positions=len(visited)))

    parent = inspect(on_face=fill_face, on_model=capture_model, write_report=False)
    assert json.loads(json.dumps(parent)) == json.loads(previous)
    assert (reports / 'ActionModelFaceConvexityInspection.json').read_bytes() == previous
    assert len(results) == parent['counts']['nonconvex_accepted'] == 41
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_raw).hexdigest(),
        helper_sha256={name: sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
            for name in ('CheckActionModelFaceConvexity.py', 'CheckActionParameterActivation.py')},
        original_Action_instruction_positions_physically_checked=checked,
        unchanged_parent_result_sha256=sha256(previous).hexdigest(),
        cases=len(results), results=results,
        classified_parent_cases=len(parent_results), classified_parent_results=parent_results,
        extra_D1C0_entries=sum(len(row['extra_D1C0_entries']) for row in results),
        outside_bitmap_stores=sum(len(row['pixel_stores_outside_bitmap']) for row in results),
        actual_original_transform_and_orientation_executed=True,
        contour_transfer_to_9000_and_external_CPU_frame_prepared=True,
        full_parent_uses_original_transformed_stream_and_point_buffer=True,
        full_parent_contour_not_prepared=True,
        native_game_state_not_executed=True,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'ActionNonconvexFaceFillVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: result[key] for key in ('passed', 'cases', 'extra_D1C0_entries', 'outside_bitmap_stores')}))


if __name__ == '__main__':
    main()
