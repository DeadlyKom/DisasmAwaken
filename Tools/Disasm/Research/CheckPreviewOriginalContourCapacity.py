"""Верхняя граница размера C8 для физических граней исходных моделей.

Документация: Docs/PreviewClipPolygon.md.
"""
from pathlib import Path
from collections import Counter
import hashlib
import json

from Analyze import payload
from PreviewModelGroups import records

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    # Проверка происхождения геометрии непосредственно по каталогу оригинального диска.
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    digest = hashlib.sha256(disk).hexdigest()
    assert len(disk) == 655360
    assert digest == '55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    header = disk[96:112]
    base = (header[15]*16+header[14])*256
    raw = payload(6)
    assert raw == disk[base:base+header[13]*256]
    flow = json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    code = {r['address']:r for region in flow if region['name'] == 'D3D' for r in region['instructions']}
    for row in code.values():
        data = bytes.fromhex(row['hex'])
        assert row['slot'] == 6 and raw[row['offset']:row['offset']+len(data)] == data
    # Проверка обнуления и замкнутого счётчика исходного диспетчера.
    certificate = {0xE171:'XOR A',0xE175:'LD (#C22B),A',0xE1DD:'LD DE,#E1E2',
                   0xE1E0:'PUSH DE',0xE1E1:'JP (HL)',0xE1E2:'POP BC',0xE1E3:'DJNZ #E19B'}
    assert all(code[pc]['operation'] == op for pc,op in certificate.items())

    # Чтение всех физических потоков, общие адреса учитываются один раз.
    headers = {}
    streams = set()
    for model_offset in range(0,44,2):
        pointer = records(raw,model_offset)['terminator']+1
        streams.add(pointer)
        while True:
            offset = pointer-0xC000
            assert 0 <= offset < len(raw)
            value = raw[offset]
            if value == 0:
                break
            count = value & 15
            assert count and offset+1+count < len(raw)
            item = dict(address=pointer,header=value,count=count,
                        kind='polyline' if value & 128 else 'face')
            if pointer in headers:
                assert headers[pointer] == item
            headers[pointer] = item
            pointer += 1+count
    faces = [r for r in headers.values() if r['kind'] == 'face']
    lines = [r for r in headers.values() if r['kind'] == 'polyline']
    assert len(headers) == 223 and len(faces) == 219 and len(lines) == 4
    assert min(r['count'] for r in faces) == 3 and max(r['count'] for r in faces) == 6
    assert all(r['count'] == 2 for r in lines)

    # Расчёт максимума действий, каждое добавляет не больше одной пары байтов.
    decision_bytes = (ROOT/'Tools/Disasm/Reports/PreviewClipDecisionPaths.json').read_bytes()
    decision_hash = hashlib.sha256(decision_bytes).hexdigest()
    assert decision_hash == 'fbf53e2da92b7a8a3af1567b718d50f16c980bc1646dd279a9e9e0e53683c711'
    decisions = json.loads(decision_bytes)
    counts = Counter()
    for case in decisions['cases']:
        for path in case['paths']:
            assert all(a[0] in ('mark','corner','intersection','second') for a in path['actions'])
            counts[sum(a[0] != 'mark' for a in path['actions'])] += 1
    maximum = max(counts)
    assert maximum == 4 and sum(counts.values()) == 241
    # Расчёт границы каждого префикса, оборачивание не может скрыть больший размер.
    for face in faces:
        for processed in range(face['count']+1):
            assert processed*maximum*2 < 256
    original_bytes = max(r['count'] for r in faces)*maximum*2
    generic_bytes = 15*maximum*2
    assert original_bytes == 48 and generic_bytes == 120
    result = dict(passed=True,original_disk_sha256=digest,original_D3D_instructions_checked=len(code),
                  unique_model_streams=len(streams),physical_records=len(headers),
                  physical_faces=len(faces),physical_polylines=len(lines),
                  physical_face_vertex_count_histogram=dict(Counter(r['count'] for r in faces)),
                  decision_report_sha256=decision_hash,paths=241,
                  per_path_point_count_histogram=dict(counts),maximum_appended_points_per_edge=maximum,
                  maximum_original_face_input_vertices=6,maximum_original_output_points=24,
                  maximum_original_output_bytes=original_bytes,
                  original_output_write_domain_inclusive=[0xC800,0xC800+original_bytes-1],
                  generic_15_vertex_output_bytes_bound=generic_bytes,
                  reset_and_loop_certificate=[dict(pc=pc,operation=op) for pc,op in certificate.items()],
                  records=[headers[a] for a in sorted(headers)],
                  assumptions=['Исходные заголовки и таблица путей не изменены',
                               'RenderPreviewClippedFaces передаёт B из младшей тетрады заголовка',
                               'ComputePreviewFaceOrientation сохраняет BC, CollectPreviewFaceCodes восстанавливает B по их контрактам',
                               'Каждое действие second, intersection или corner добавляет не больше одной точки',
                               'Обработчики соблюдают обычный либо специальный контракт возврата диспетчера',
                               'Стек, ByteCount и исполняемый код не повреждаются сторонними писателями или IRQ'],
                  conclusion='Для исходных граней каждый префикс вывода занимает не больше 48 байтов, ByteCount не оборачивается',
                  limitations=['Статическое композиционное доказательство, новые CPU-прогоны не выполнялись',
                               'Не устанавливаются выпуклость и порядок итогового контура или сохранность стека',
                               'Произвольный B, изменённые ресурсы, все игровые писатели, сборка и нативная игра не охвачены'])
    (ROOT/'Tools/Disasm/Reports/PreviewOriginalContourCapacityInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return result


if __name__ == '__main__':
    result = inspect()
    print(json.dumps({k:result[k] for k in ('physical_faces','physical_face_vertex_count_histogram',
                                          'maximum_original_output_bytes','generic_15_vertex_output_bytes_bound')},ensure_ascii=False))
