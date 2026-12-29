"""Физический снимок 24 байтов рабочего состояния дуги, исходные ненулевые значения сохранены."""
DATA = 'Source/Map/Data/ArcWorkspace.asm'
FIELDS = (
    ('AbsY', 1, 'младший байт модуля смещения Y до расчёта'),
    ('AbsX', 1, 'младший байт модуля смещения X до расчёта'),
    ('QuadrantCode', 1, 'исходный код RDS, сохраняется до первого расчёта квадранта, затем заменяется целиком'),
    ('Radius', 1, 'исходный радиус 40 в единицах растра'),
    ('OffsetY', 1, 'рабочее смещение Y от диспетчера дуги'),
    ('OffsetX', 1, 'рабочее смещение X от диспетчера дуги'),
    ('RowY', 1, 'исходная относительная строка перед расчётом края'),
    ('CenterX', 1, 'центр симметричной подготовки двух краёв'),
    ('StartY', 1, 'результат корня для усечённого начала дуги'),
    ('RasterStack', 2, 'сохранённый указатель кадра растрового вызова'),
    ('SqrtTarget', 2, 'рабочая разность квадратов для корня'),
    ('LeftMask', 1, 'сохранённый B подготовителя правого края'),
    ('RasterDown', 1, 'нулевое исходное направление вверх'),
    ('UpperRow', 2, 'включённая верхняя строка до настройки окна'),
    ('LowerRow', 2, 'исключённая нижняя строка до настройки окна'),
    ('MaxY', 1, 'нижняя координата окна после его настройки'),
    ('ReferenceX', 1, 'опорный X для подготовки края'),
    ('HalfY', 1, 'половина Y с исходным переносом от HalfX-2'),
    ('HalfXLimit', 1, 'половина X для предела горизонтального счётчика'),
    ('HalfXSquare', 1, 'половина X для расчёта квадратов и корней'),
)
ORIGINAL = bytes.fromhex('00 00 0f 28 00 00 00 00 00 00 00 00 00 00 00 00 40 00 58 00 00 00 00 00')
RASTER_FIELDS = frozenset(('RasterStack', 'SqrtTarget', 'LeftMask', 'RasterDown', 'UpperRow', 'LowerRow'))


def render(source):
    if source[0x1FAB:0x1FC3] != ORIGINAL:
        raise ValueError('Изменён исходный снимок рабочего состояния дуги')
    values = []
    field_assertions = []
    symbols = {'MapArcWork.State': 0xDFAB}
    cursor = 0
    for index, (field, width, note) in enumerate(FIELDS):
        symbols[f'MapArcWork.State.{field}'] = 0xDFAB + cursor
        value = int.from_bytes(ORIGINAL[cursor:cursor + width], 'little')
        comma = ',' if index + 1 < len(FIELDS) else ''
        literal = f'                    #{value:0{width * 2}X}{comma}'
        values.append(literal.ljust(80) + f'; {field}, {note}')
        namespace = 'MapState' if field in RASTER_FIELDS else 'MapArcState'
        field_assertions.append(f'                assert {namespace}.{field} == State.{field}')
        cursor += width
    assert cursor == 24
    lines = [
        '                module MapArcWork',
        '                ; документация [поля и исходные значения состояния дуги](../../../Docs/ArcWorkspace.md)',
        '                assert $ == #DFAB',
        '                ; два младших бита QuadrantCode задают признаки знака, DrawMapScene заменяет весь байт значением 0..3',
        '                ; повторная загрузка KARTA [возвращает исходную пару](../../../Docs/ArcWorkspace.md#восстановление-исходной-пары-из-karta) #0F и #28 в банк 1',
        '                ; история [сравнения с глубиной в STARHIDE](../../../Docs/ArcWorkspace.md#сравнения-с-глубиной-в-раннем-starhide) описывает прежнее употребление битов 2 и 3',
        '                ; в текущем коде старшие биты влияют на [остаточный AF](../../../Docs/ArcWorkspace.md#раздельное-влияние-старших-битов-на-af)',
        'State:'.ljust(16) + 'FMapArcWorkspace {',
        *values,
        '                }',
        '                ; проверка адресных имён всех полей физического экземпляра',
        *field_assertions,
        '                assert $ == #DFC3',
        '                endmodule',
    ]
    return {DATA: '\n'.join(lines) + '\n'}, symbols
