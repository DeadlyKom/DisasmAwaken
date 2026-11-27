"""Геометрия исходных граней после настоящего преобразования в подготовленных ориентациях.

Документация: ../../../Docs/ActionModelPackets.md#выборочная-проверка-экранной-выпуклости
"""
from collections import Counter
from hashlib import sha256
import json

from CheckIntro import ROOT
from CheckActionParameterActivation import RecordedBanks, flat_action, Simulator, get_registers, PC, SP
from CheckActionRenderMatrix import OUTPUT
from CheckScreenUpdate import PortTrace


def convexity(points):
    """Все вершины по одну сторону каждого направленного ребра, целочисленно и без эпсилон."""
    signs = set()
    for i,(y0,x0) in enumerate(points):
        y1,x1 = points[(i+1)%len(points)]
        for y,x in points:
            cross = (x1-x0)*(y-y0)-(y1-y0)*(x-x0)
            if cross:
                signs.add(1 if cross > 0 else -1)
    return 'degenerate' if not signs else 'convex' if len(signs) == 1 else 'nonconvex'


def inspect(*, on_face=None, on_model=None, write_report=True):
    reports = ROOT/'Tools/Disasm/Reports'
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(r for r in manifest['entries'] if r['slot'] == 24)
    data = (ROOT/'Tools/Disasm/Extracted/Active/24_OBJECT3D.C.bin').read_bytes()
    assert len(data) == entry['length'] and data == disk[entry['offset']:entry['offset']+len(data)]
    action_entry = next(r for r in manifest['entries'] if r['slot'] == 17)
    action = (ROOT/'Tools/Disasm/Extracted/Active/17_ACTION.C.bin').read_bytes()
    assert action == disk[action_entry['offset']:action_entry['offset']+action_entry['length']]
    main = json.loads((reports/'ActionModelPacketsVerification.json').read_bytes())
    tail = json.loads((reports/'ActionModelTailVerification.json').read_bytes())
    packets = sorted(main['packets']+tail['packets'],key=lambda p:p['offset'])
    assert len(packets) == 102
    source_map = json.loads((reports/'SourceMap.json').read_bytes())
    flat = flat_action()
    assert bytes(flat[0x6000:0x7F8F]) == action[0x23D:0x21CC]
    assert bytes(flat[0x7F8F:0x10000]) == action[0x1F8F:]
    matrices = (((127,0,0),(0,127,0),(0,0,127)),
                ((0,127,0),(0,0,127),(127,0,0)),
                ((0,0,127),(127,0,0),(0,127,0)))
    counts = Counter()
    witnesses = []
    profiles = 0
    for packet in packets:
        start,end = packet['offset'],packet['end']
        paths = sorted({r['path'] for r in source_map if r['slot'] == 24
                        and r['offset'] <= start < r['offset']+r['length']})
        assert paths
        cursor = start+2
        while data[cursor]:
            cursor += 4
        cursor += 1
        faces = []
        while data[cursor]:
            header = data[cursor]
            n = header&15
            assert n > 0
            if not header&128:
                faces.append((cursor,list(data[cursor+1:cursor+1+n])))
            cursor += n+1
        assert cursor+1 == end
        for matrix_index,matrix in enumerate(matrices):
            banks = [bytearray(0x4000) for _ in range(8)]
            banks[5],banks[2],banks[0] = bytearray(flat[0x4000:0x8000]),bytearray(flat[0x8000:0xC000]),bytearray(flat[0xC000:])
            banks[4][:len(data)] = data
            memory = RecordedBanks(banks=banks,out7ffd=0x10)
            index = packet.get('pointer_indices',[0])[0]
            tail_pointer_prepared = 'pointer_indices' not in packet
            if tail_pointer_prepared:
                memory[0x9E00],memory[0x9E01] = start&255,0xC0+(start>>8)
            memory[0x9B8E] = index
            for row in range(3):
                for column in range(3):
                    memory[OUTPUT[row][column]] = matrix[row][column]
            for address,value in ((0xD7A2,3000),(0xD7C4,0),(0xD9B6,0)):
                memory[address],memory[address+1] = value&255,value>>8
            memory[0xBFFE],memory[0xBFFF] = 0xFF,0x3F
            cpu = Simulator(memory,{'PC':0xD5C9,'SP':0xBFFE,'HL':0x1357})
            ports = PortTrace(cpu)
            cpu.set_tracer(ports)
            for steps in range(100000):
                if cpu.registers[PC] == 0x3FFF:
                    break
                cpu.run()
            else:
                raise AssertionError(('Преобразование не вернулось',start,matrix_index))
            assert cpu.registers[SP] == 0xC000 and memory.o7ffd == 0x10
            assert ports.writes == [(0x7FFD,0x14),(0x7FFD,0x10)]
            next_offset = memory[0xD699]
            assert next_offset >= 4 and (next_offset-4)%5 == 0
            generated_count = (next_offset-4)//5
            all_inside = all(memory[0x8E00+5*i+1] == 0 and memory[0x8E00+5*i+3] == 0
                             and memory[0x8E00+5*i+2] <= 95 for i in range(generated_count))
            if on_model is not None:
                on_model(memory, cpu, dict(model_offset=start, matrix_index=matrix_index,
                    generated_vertex_count=generated_count, all_generated_points_inside_window=all_inside))
            for record_offset,indices in faces:
                points = []
                for offset in indices:
                    address = 0x8E00+offset
                    x = memory[address]+256*memory[address+1]
                    y = memory[address+2]+256*memory[address+3]
                    points.append((y,x))
                if not all(0 <= y <= 95 and 0 <= x <= 255 for y,x in points):
                    counts['face_outside_window_or_rejected_point'] += 1
                    continue
                status = convexity(points)
                # Проверка допуска настоящим CheckFaceOrientation, математический знак его не подменяет.
                header = 0x9F1C+record_offset-start
                memory[0xBFFE],memory[0xBFFF] = 0xFF,0x3F
                cpu.registers[:] = get_registers({'PC':0xDFB6,'SP':0xBFFE,'HL':header,
                    'AF':len(indices)*256,'BC':len(indices)*256},None,False)
                for orientation_steps in range(2000):
                    if cpu.registers[PC] == 0x3FFF:
                        break
                    cpu.run()
                else:
                    raise AssertionError(('Проверка ориентации не вернулась',start,record_offset))
                assert cpu.registers[SP] == 0xC000
                accepted = bool(cpu.registers[1]&128)
                counts[status+('_accepted' if accepted else '_rejected')] += 1
                if on_face is not None:
                    on_face(memory, dict(model_offset=start, matrix_index=matrix_index,
                        face_offset=record_offset, header=data[record_offset], indices=indices,
                        points=points, status=status, accepted=accepted,
                        original_pointer_index=index, tail_pointer_prepared=tail_pointer_prepared))
                if status == 'nonconvex' and accepted and len(witnesses) < 12:
                    witnesses.append(dict(model_offset=start,model_sources=paths,matrix_index=matrix_index,
                        face_offset=record_offset,header=data[record_offset],indices=indices,points=points,
                        orientation_AF=cpu.registers[0]*256+cpu.registers[1],
                        original_pointer_index=index,tail_pointer_prepared=tail_pointer_prepared,
                        generated_vertex_count=generated_count,all_generated_points_inside_window=all_inside))
            profiles += 1
    result = dict(passed=True,original_disk_sha256=manifest['sha256'],model_count=len(packets),
        original_ACTION_bytes_and_common_relocation_checked=True,
        profiles=profiles,matrices=matrices,prepared_base=[3000,0,0],counts=dict(counts),
        accepted_nonconvex_witnesses=witnesses,
        limitations=['Заданы три матрицы коэффициентов и базы, штатные писатели этих состояний не исполняются',
                    'Для семи дополнительных моделей подготовлен указатель по 9E00',
                    'Проверены только грани с уже внутренними экранными точками, отсечение не исполняется',
                    'Квантизация исходного алгоритма сохранена, идеальная непрерывная 3D-геометрия не подставляется',
                    'Критерий convex проверяет полуплоскости рёбер, простота обхода при совпадении точек отдельно не устанавливается',
                    'Рисование грани, все ориентации, IRQ и нативный игровой путь не проверены'],
        assembly_executed=False,native_execution=False)
    if write_report:
        (reports/'ActionModelFaceConvexityInspection.json').write_text(
            json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return result


if __name__ == '__main__':
    result = inspect()
    print(json.dumps(dict(profiles=result['profiles'],counts=result['counts']),ensure_ascii=False))
