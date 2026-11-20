"""Числовое изображение очереди от входных узлов, без исполнения Z80.

Документация: ../../../Docs/PreviewQueueRender.md
"""
import struct

from PreviewModelMatrixOracle import matrix, TARGETS
from PreviewMatrixComposeOracle import compose, SCENE, MODEL
from PreviewModelWalkOracle import walk
from PreviewVertexClassOracle import classify
from PreviewFaceStreamOracle import render as inside
from PreviewClippedFaceOracle import render as clipped
from PreviewEdgeRasterOracle import raster as edge_at_origin
from PreviewPolygonOracle import raster_at_origin


def render(memory, profile, decisions, origin=(0, 0)):
    """Входная память до EEF1 и исходная очередь, начало колонок округляется вниз до байта."""
    raw = bytes(memory[0xC000:0x10000])
    bitmap = bytes(memory[0x4000:0x6000])
    shifted = (dict(polygon_raster=lambda source, points, mode: raster_at_origin(source, points, mode, origin),
                    edge_raster=lambda source, first, second, mode: edge_at_origin(
                        source, first, second, mode, (origin[0], origin[1] // 8 * 8)))
               if origin != (0, 0) else {})
    projected = bytearray(memory[0xC5F0:0xC700])
    scene = [[memory[address] for address in row] for row in SCENE]
    sine = raw[0x400:0x500]
    head = memory[0xCF02]
    seen = set()
    nodes = []
    events = []
    face_flag = memory[0xC27B]

    def word(address):
        return memory[address] + 256 * memory[address + 1]

    while head != 1:
        if head in seen:
            raise ValueError('Циклическая очередь не имеет конечного bitmap')
        seen.add(head)
        values = struct.unpack('<6B4H', bytes(memory[0xC700 + head:0xC70E + head]))
        following, flags, model_offset, *rest = values
        angles = tuple(rest[:3])
        first, second, depth, _ = rest[3:]
        # Расчёт матрицы объекта и композиции из входных данных, не из рабочих операндов CPU.
        object_matrix = matrix(angles, flags, sine)
        by_address = dict(zip(TARGETS, object_matrix['values']))
        model = [[by_address[address] for address in row] for row in MODEL]
        coefficients = compose(scene, model, flags, angles[1])['output']
        projection = walk(raw, model_offset, 0xD896, coefficients,
                          angles[1], memory[0xC201], (depth, second, first),
                          (word(0xDAE7), word(0xDBA5)), projected)
        projected = bytearray(projection['buffer'])
        # Классификация выполняется численно до выбора рисователя.
        classified = classify(projected[16:272], projection['offset'],
                              memory[0xDF7F], memory[0xDF64])
        vertices = classified['buffer']
        projected[16:272] = vertices
        accumulated = classified['accumulator']
        renderer = ('zero' if accumulated == 0 else
                    'outside' if (accumulated ^ 255) & 0xF0 else
                    'clipped' if accumulated & 15 else 'inside')
        node = dict(offset=head, model_offset=model_offset, angles=angles,
                    vertex_count=projection['vertices'], classifier=accumulated,
                    renderer=renderer)
        nodes.append(node)
        if renderer in ('inside', 'clipped'):
            start = projection['hl'] - 0xC000
            stream = raw[start:]
            if renderer == 'inside':
                # Начальные регистры влияют на возвращаемый контекст оракула, здесь сравнивается только изображение.
                result = inside(bitmap, stream, vertices, face_flag, [0] * 28, **shifted)
            else:
                # Формирование полных знаковых координат для независимого отсечения.
                def signed(value):
                    return value - 65536 if value & 32768 else value
                points = {offset: (signed(vertices[offset] + 256 * vertices[(offset + 1) & 255]),
                                   signed(vertices[(offset + 2) & 255] + 256 * vertices[(offset + 3) & 255]))
                          for offset in range(0, 256, 5)}
                result = clipped(bitmap, stream, vertices, points, face_flag, profile, decisions, **shifted)
            bitmap = result['bitmap']
            face_flag = result['face_flag']
            events += result['events']
        head = following
    return dict(bitmap=bitmap[:6144], graphics_memory=bitmap, projected=bytes(projected), nodes=nodes,
                events=events, face_flag=face_flag)


def frame(memory, accumulator, profile, decisions, origin=(0, 0)):
    """Кадр E07F от исходного списка объектов до заключительного переключения граней."""
    from PreviewQueueOracle import build
    from CheckPreviewFaceFill import QUADS, TRIANGLES

    state = bytearray(memory)
    old = state[0xCDC7:0xCDCA]
    angles = ((8, (old[1] + 2) & 255, 0) if accumulator == 1 else
              tuple((value + step) & 255 for value, step in zip(old, (1, 2, 3))))
    state[0xCDC7:0xCDCA] = angles
    # Чтение физических записей с исходным шагом 64 до специального конечного слова.
    records = []
    pointer = 0xCDC0
    while pointer + 10 <= len(state):
        first = int.from_bytes(state[pointer:pointer + 2], 'little')
        if first >> 8 == 0x80 and first & 0x80:
            break
        values = struct.unpack('<3H4B', state[pointer:pointer + 10])
        records.append((values[:3], values[3], values[4:]))
        pointer += 64
    else:
        raise ValueError('Не найден исходный конец списка объектов')
    # Расчёт очереди из исходных координат и старших байтов физической матрицы сцены.
    scene = [[state[0xC20D + 2 * (3 * column + row)] for column in range(3)]
             for row in range(3)]
    initial_params = tuple(state[0xC21E:0xC220]) + (state[0xC202],)
    built = build(bytes(state[0xC000:]), records, scene, bytes(state[0xC700:0xC800]),
                  initial_params=initial_params)
    state[0xC700:0xC800] = built['pool']
    state[0xCF02] = built['head']
    state[0xCF03] = built['free']
    for row in range(3):
        for column in range(3):
            value = scene[row][column]
            state[SCENE[row][column]] = 129 if value == 128 else value
    drawn = render(state, profile, decisions, origin=origin)
    # Расчёт заключительной широковещательной замены по двум исходным опорным заголовкам.
    headers = {address: memory[0xF0F0] ^ 0x60 for address in QUADS}
    headers.update({address: memory[0xF2B7] ^ 0x60 for address in TRIANGLES})
    return dict(**drawn, angles=angles, object_records=len(records), queue=built,
                final_headers=headers)
