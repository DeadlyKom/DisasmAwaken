"""Сертификат геометрических порядков путей клиппинга, без сборки.

Доказательство и условия: Docs/PreviewClipPolygon.md.
"""
from pathlib import Path
from itertools import product
from collections import Counter
import hashlib
import json

ROOT = Path(__file__).resolve().parents[3]


def weak_orders(size):
    # Создание всех слабых порядков с обязательным 0<1 для концов отрезка.
    for ranks in product(range(size), repeat=size):
        if ranks[0] < ranks[1] and set(ranks) == set(range(max(ranks)+1)):
            yield ranks


def axis_code(value, low, high, sign, below, above):
    if (value < low if sign > 0 else value > low):
        return below
    if (value > high if sign > 0 else value < high):
        return above
    return 0


def inspect():
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    digest = hashlib.sha256(disk).hexdigest()
    assert len(disk) == 655360
    assert digest == '55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    decision_bytes = (ROOT/'Tools/Disasm/Reports/PreviewClipDecisionPaths.json').read_bytes()
    decision_hash = hashlib.sha256(decision_bytes).hexdigest()
    assert decision_hash == 'fbf53e2da92b7a8a3af1567b718d50f16c980bc1646dd279a9e9e0e53683c711'
    decisions = json.loads(decision_bytes)
    cases = {(c['first'],c['second']):c for c in decisions['cases']}
    assert len(cases) == 81
    flow = json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    original = next(r['instructions'] for r in flow if r['name'] == 'D3D')
    # Проверка физического кода перед использованием ранее разобранного реестра путей.
    for row in original:
        header = disk[row['slot']*16:(row['slot']+1)*16]
        offset = (header[15]*16+header[14])*256+row['offset']
        raw = bytes.fromhex(row['hex'])
        assert disk[offset:offset+len(raw)] == raw
    coverage = set()
    counts, actions = Counter(), Counter()

    def check(kind, ca, cb, sx, sy, products, admissible):
        case = cases[ca,cb]
        for seen in range(16):
            def matches(condition):
                flag, code, taken = condition
                if flag[0] == 'seen':
                    answer = bool((seen | flag[2]) & (1 << flag[1]))
                else:
                    value = (sx if flag[1] == 'X' else sy) if flag[0] == 'delta' else products[flag[1]]-products[flag[2]]
                    answer = value < 0 if code == 'M' else value >= 0
                return answer == taken
            chosen = [(i,p) for i,p in enumerate(case['paths']) if all(matches(c) for c in p['conditions'])]
            assert len(chosen) == 1
            index,path = chosen[0]
            coverage.add((ca,cb,index));counts[kind] += 1
            for action in path['actions']:
                actions[action[0]] += 1
                if action[0] == 'second':
                    assert cb == 0, (kind,ca,cb,index,action)
                elif action[0] == 'intersection':
                    assert admissible(action[1]), (kind,ca,cb,index,action)
                else:
                    assert action[0] in ('mark','corner')

    # Проверка непараллельных осей через порядок t0,t1,tLeft,tRight,tTop,tBottom.
    for z,o,left,right,top,bottom in weak_orders(6):
        if left == right or top == bottom:
            continue
        sx,sy = (1 if left < right else -1),(1 if top < bottom else -1)
        code = lambda q: axis_code(q,left,right,sx,2,1) | axis_code(q,top,bottom,sy,8,4)
        ranks = dict(Left=left,Right=right,Top=top,Bottom=bottom)
        values = {side:rank*sx*sy for side,rank in ranks.items()}
        def admissible(side):
            interval = (left,right) if side in ('Top','Bottom') else (top,bottom)
            return min(interval) <= ranks[side] <= max(interval)
        check('nonparallel',code(z),code(o),sx,sy,values,admissible)

    # Проверка горизонтальных и вертикальных рёбер, включая совпадение с границей окна.
    for z,o,low,high in weak_orders(4):
        if low == high:
            continue
        sign = 1 if low < high else -1
        for y in (-1,0,1,71,72):
            yc = 8 if y < 0 else 4 if y > 71 else 0
            values = dict(Top=-y*sign,Bottom=(71-y)*sign,Left=0,Right=0)
            check('horizontal',axis_code(z,low,high,sign,2,1)|yc,
                  axis_code(o,low,high,sign,2,1)|yc,sign,0,values,
                  lambda side: side in ('Left','Right') and 0 <= y <= 71)
        for x in (-1,0,1,111,112):
            xc = 2 if x < 0 else 1 if x > 111 else 0
            values = dict(Top=0,Bottom=0,Left=-x*sign,Right=(111-x)*sign)
            check('vertical',axis_code(z,low,high,sign,8,4)|xc,
                  axis_code(o,low,high,sign,8,4)|xc,0,sign,values,
                  lambda side: side in ('Top','Bottom') and 0 <= x <= 111)
    for x in (-1,0,1,111,112):
        for y in (-1,0,1,71,72):
            code = (2 if x < 0 else 1 if x > 111 else 0) | (8 if y < 0 else 4 if y > 71 else 0)
            check('point',code,code,0,0,dict.fromkeys(('Top','Bottom','Left','Right'),0),lambda side:False)
    all_paths = {(c['first'],c['second'],i) for c in cases.values() for i in range(len(c['paths']))}
    assert coverage == all_paths and len(coverage) == 241

    # Проверка тождества исходного делителя с дополнением до единицы, включая точное деление.
    division_cases = 0
    for number in range(-512,513):
        for denominator in range(-64,65):
            if not denominator:
                continue
            unsigned = -number-1 if number < 0 else number
            quotient = unsigned//abs(denominator)
            if (number < 0) != (denominator < 0):
                quotient = -quotient-1
            expected = number//denominator-int(denominator < 0 and number % denominator == 0)
            assert quotient == expected
            division_cases += 1
    result = dict(passed=True,original_disk_sha256=digest,original_D3D_instructions_checked=len(original),
                  decision_report_sha256=decision_hash,table_cases=81,table_paths=241,
                  all_paths_covered=True,finite_order_profiles=dict(counts),actions_checked=dict(actions),
                  signed_division_identity_cases=division_cases,
                  division_identity='q=floor(N/d)-int(d<0 and N divisible by d)',
                  geometric_intersections_within_other_axis=True,second_actions_only_for_inside_endpoint=True,
                  assumptions=['Окно X=0..111 и Y=0..71, исходные таблица путей и команды сохранены',
                               'Коды точек соответствуют точной классификации этих границ',
                               'Разности координат помещаются в знаковое слово без оборачивания',
                               'Произведения и их разности помещаются в знаковые 32 бита, множитель не равен 8000',
                               'Ненулевые выбранные знаменатели и модуль частного меньше 65536',
                               'Нет знакового переполнения итогового слова координаты, сторонних записей и вмешательства IRQ'],
                  conclusion='Каждая записанная пара находится в окне после исходного округления и упаковки',
                  limitations=['Композиционный геометрический сертификат на основе ранее разобранных путей, Z80 в этой серии не исполняется',
                               'Модель делителя использует ранее проверенный арифметический контракт',
                               'Не доказывается штатное достижение предпосылок, порядок выпуклого контура, отсутствие оборачивания счётчика C8 или сохранность CPU-стека',
                               'Сборка и нативная игра не выполнялись'])
    (ROOT/'Tools/Disasm/Reports/PreviewClipWindowOrdersInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return result


if __name__ == '__main__':
    result = inspect()
    print(json.dumps({key:result[key] for key in ('table_cases','table_paths','finite_order_profiles','signed_division_identity_cases')},ensure_ascii=False))
