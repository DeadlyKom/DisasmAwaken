"""Числовая граница локальной глубины исходных моделей при единичной сцене.

Связанный разбор и ограничения: Docs/PreviewModelGroups.md.
Не запускает сборку, генераторы исходников или эмуляцию игры.
"""
from pathlib import Path
import hashlib
import json

from Analyze import payload
from PreviewModelGroups import records
from PreviewModelMatrixOracle import product, corrected, signed, matrix
from PreviewMatrixComposeOracle import compose
from PreviewVertexGroupOracle import byte_combinations, rotate

ROOT = Path(__file__).resolve().parents[3]


def inspect_zoom_domain(raw, local_bound):
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import get_registers, PC, SP, H, L, F
    from CheckPreviewTransform import INPUTS, COEFFICIENTS, OUTPUTS

    memory = bytearray(65536)
    memory[0xC000:0xC000+len(raw)] = raw
    memory[0x7FFE:0x8000] = bytes([255,63])
    simulator = Simulator(memory)
    initial = get_registers({'SP':0x7FFE, 'IY':0x3FFF}, None, False)
    read = lambda address: int.from_bytes(memory[address:address+2], 'little')

    def store(address, value):
        memory[address:address+2] = value.to_bytes(2, 'little')

    def run(entry, step=0):
        simulator.registers[:] = initial
        r = simulator.registers
        r[PC], r[H], r[L] = entry, step >> 8, step & 255
        for count in range(4096):
            if r[PC] == 0x3FFF:
                return count
            simulator.run()
        raise AssertionError(('Не достигнуто продолжение', hex(entry), hex(r[PC])))

    # Поиск замкнутого множества значений из исходного слова посредством обоих шагов.
    origin = int.from_bytes(raw[0xDC4:0xDC6], 'little')
    assert origin == 1500 and raw[0xDC0:0xDC4] == bytes(4)
    reached, pending = {origin}, [origin]
    zoom_calls = rejected = zoom_steps = 0
    while pending:
        before = pending.pop()
        for step in (32, 65504):
            store(0xCDC4, before)
            zoom_steps += run(0xE0B5, step)
            value = (before+step) & 65535
            expected = value if 512 <= value <= 4095 else before
            actual = read(0xCDC4)
            assert actual == expected and simulator.registers[SP] == 0x8000
            rejected += actual == before
            zoom_calls += 1
            if actual not in reached:
                reached.add(actual)
                pending.append(actual)
    assert reached == set(range(540, 4093, 32))

    # Проверка реального преобразования каждой позиции при фиксированной единичной сцене.
    depths, transform_steps = [], 0
    for zoom in sorted(reached):
        for address,value in zip(INPUTS, (0,0,zoom)):
            store(address, value)
        for row, addresses in enumerate(COEFFICIENTS):
            for column,address in enumerate(addresses):
                memory[address] = 127 if row == column else 0
        transform_steps += run(0xEB7E)
        result = [read(address) for address in OUTPUTS]
        assert result == [0,0,zoom*127//128] and not simulator.registers[F] & 4
        depths.append(result[2])

    # Расчёт положительного нижнего предела знаменателя и максимальной разности проекций.
    minimum_depth = min(depths)-local_bound*4
    assert minimum_depth == 31
    axis_bound = 128*4
    projection_bound = axis_bound*256//minimum_depth
    difference_bound = 2*projection_bound
    assert difference_bound == 8456 and difference_bound < 32768
    return dict(initial_third=origin, allowed_steps=[32,-32], reachable_count=len(reached),
                reachable_min=min(reached), reachable_max=max(reached), residue_modulo32=origin%32,
                cpu_zoom_calls=zoom_calls, rejected_boundary_calls=rejected,
                cpu_zoom_instructions=zoom_steps, cpu_transform_calls=len(depths),
                cpu_transform_instructions=transform_steps, transformed_depth_min=min(depths),
                transformed_depth_max=max(depths), exponent3_final_depth_min=minimum_depth,
                exponent3_axis_absolute_bound=axis_bound,
                projection_absolute_displacement_bound=projection_bound,
                same_centre_projection_difference_bound=difference_bound,
                assumptions=['Запись начинается исходными First=Second=0, Third=1500',
                             'Третье слово меняется только через E0B5 с шагами +32 и -32',
                             'Матрица сцены diag(127,127,127), исходная геометрия моделей сохранена',
                             'Перспектива сравнивается с общим центром без переполнения знакового слова'],
                exclusions=['Отсутствие остальных прямых, косвенных и растровых писателей не доказано',
                            'Полный станционный callback, IRQ, проекция и клиппинг в этой CPU-серии не исполняются'])


def inspect():
    # Проверка происхождения всего исследуемого банка по каталогу оригинального TRD.
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    digest = hashlib.sha256(disk).hexdigest()
    assert len(disk) == 655360
    assert digest == '55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    header = disk[6 * 16:7 * 16]
    start = (header[15] * 16 + header[14]) * 256
    raw = payload(6)
    assert raw == disk[start:start + header[13] * 256]
    sine = raw[0x400:0x500]
    assert raw[0x300:0x400] == bytes(min(i, 255-i)**2//127 for i in range(256))

    # Проверка точного отличия RLC от удвоения знакового байта.
    for value in range(256):
        assert rotate(value) == (2*signed(value) + int(signed(value) < 0)) & 255
    algebra_cases = 0
    # Проверка восьми формул, их зависимость от третьего слагаемого только линейная.
    for u in range(256):
        for v in range(256):
            a, b = signed(u), signed(v)
            eu, ev = int(a < 0), int(b < 0)
            for w in (0, 127, 128, 255):
                c = signed(w)
                formulas = {0:a+b+c, 1:-a+b+c-eu, 3:-a-b+c-eu-ev,
                            2:a-b+c-ev, 5:-a+b-c+ev, 4:a+b-c+eu+ev,
                            6:a-b-c+eu, 7:-a-b-c}
                assert byte_combinations(u, v, w) == {i:x & 255 for i,x in formulas.items()}
                assert all(abs(x) <= abs(a)+abs(b)+abs(c)+2 for x in formulas.values())
                algebra_cases += 1

    # Чтение всех 22 физических указателей с сохранением повторяющихся моделей.
    models = {records(raw, i)['pointer']:records(raw, i) for i in range(0, 44, 2)}
    assert {m['exponent'] for m in models.values()} == {2, 3}
    large = [m for m in models.values() if m['exponent'] == 3]
    assert len(large) == 1 and large[0]['pointer'] == 0xF3AB

    # Расчёт надмножества вклада двух нулевых коэффициентов третьей строки сцены.
    zero = {product(0, b)[0] for b in range(256)}
    partials = {corrected(a, b)[0] for a in zero for b in zero}
    composed = {a:{corrected(product(127, a)[0], p)[0] for p in partials}
                for a in range(256)}
    factors = {f for m in large for _,data in m['groups'] for f in data[1:]}
    bounds = {(a,f):max(abs(signed(product(c,f)[0])) for c in composed[a])
              for a in range(256) for f in factors}
    maximum, witness, group_cases = -1, None, 0
    # Расчёт границы для всех пар первого и третьего углов, второй включён надмножеством.
    for first in range(256):
        for third in range(256):
            c3 = sine[(third+64) & 255]
            row = ((-sine[third]) & 255,
                   product(c3, sine[(first+64) & 255])[0],
                   product(c3, sine[first])[0])
            for model in large:
                for address, (_,a,b,c) in model['groups']:
                    # Расчёт в физическом порядке столбцов 1, 3, 2 поставщика глубины.
                    bound = bounds[row[0],a]+bounds[row[2],b]+bounds[row[1],c]+2
                    if bound > maximum:
                        maximum = bound
                        witness = dict(first=first, third=third, group=address,
                                       parameters=[a,b,c], model_row=list(row))
                    group_cases += 1
    assert maximum == 126

    # Проверка отдельной одноосной ветви, включая четыре прямые перестановки столбцов.
    scene = ((127,0,0), (0,127,0), (0,0,127))
    shortcut_max, shortcut_vertices = 0, 0
    for second in range(256):
        m = matrix((0,second,0), 1, sine)['values']
        output = compose(scene, (m[:3],m[3:6],m[6:]), 1, second)['output'][2]
        for model in large:
            for _,(mask,a,b,c) in model['groups']:
                u,v,w = (product(output[0],a)[0], product(output[2],b)[0], product(output[1],c)[0])
                values = byte_combinations(u,v,w)
                chosen = ([values[0]] if mask == 1 else
                          [values[0],(-values[0]) & 255] if mask == 129 else
                          [values[i] for i in range(8) if mask & (1 << i)])
                shortcut_max = max(shortcut_max, *(abs(signed(x)) for x in chosen))
                shortcut_vertices += len(chosen)
    assert shortcut_max <= maximum
    return dict(original_disk_sha256=digest, bank=4, slot=6,
                bank_sha256=hashlib.sha256(raw).hexdigest(), pointer_count=22,
                unique_models=len(models), exponent3_model=0xF3AB,
                scene_matrix=[list(row) for row in scene],
                zero_product_values=sorted(map(signed,zero)),
                zero_partial_values=sorted(map(signed,partials)),
                rotate_identity_cases=256, combination_algebra_cases=algebra_cases,
                general_angle_pairs=65536, general_group_bounds=group_cases,
                general_conservative_absolute_byte_bound=maximum,
                bound_witness=witness, shortcut_angles=256,
                shortcut_vertices=shortcut_vertices, shortcut_maximum_absolute_byte=shortcut_max,
                exponent3_scaled_absolute_bound=maximum*4,
                exponent2_universal_scaled_absolute_bound=128*2,
                conditional_zoom_projection=inspect_zoom_domain(raw, maximum),
                limitations=['Граница локальной глубины числовая, CPU исполняется только для изменения координаты и мирового преобразования',
                             'Сцена строго diag(127,127,127), прочие матрицы не охвачены',
                             'Мировая глубина установлена условно, все писатели zoom и нормальная достижимость не доказаны',
                             'Граница 126 консервативна, достижение равенства не доказано',
                             'Проекция, клиппинг, заливка, IRQ, сборка и нативная игра не проверяются'])


if __name__ == '__main__':
    result = inspect()
    path = ROOT / 'Tools/Disasm/Reports/PreviewModelDepthBoundInspection.json'
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False))
