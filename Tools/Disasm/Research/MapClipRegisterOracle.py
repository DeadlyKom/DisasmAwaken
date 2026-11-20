"""Регистры диспетчера через исходный граф вызовов и независимую арифметику.

Документация: ../../../Docs/MapPointChain.md
Область модели, нулевые минимумы, BlockCode=0/1, ненулевые допустимые делители.
"""
import re
from DescribeClipDecisions import PRODUCT, APPEND, DIFFERENCE, CORNERS
from CheckSignedDivision import expected as divide_expected
from CheckSignedMultiply import sbc16_flags
from CheckWorldSignature import logical_flags
from CheckGlyphRenderer import compare_flags
from CheckClipIntersections import inc_flags
from PreviewFaceProductOracle import product
from CheckClipGeometry import classify


def dispatch_context(first, second, profile, seen, alt_af, cases, operations,
                     swap_inside=True, initial_af=None, initial_de=0xD4DD, block=1,
                     initial_hl=None, initial_bc=0x36C9, initial_ix=0x2468):
    c1, c2 = classify(first, profile), classify(second, profile)
    if swap_inside and c1 == 0:
        first, second, c1, c2 = second, first, c2, c1
    x1, y1 = first
    x2, y2 = second
    max_x, max_y, _, _ = profile
    factors = {'Top': (y1, x1 - x2), 'Bottom': (y1 - max_y, x1 - x2),
               'Left': (y1 - y2, x1), 'Right': (y1 - y2, x1 - max_x)}
    products = {side: product(left & 65535, right & 65535)
                for side, (left, right) in factors.items()}
    pc = cases[c1, c2]['entry']
    a, flags = ((c1 << 4) | c2, logical_flags((c1 << 4) | c2)) if initial_af is None else initial_af
    de, size = initial_de, 0
    hl, bc, ix = pc if initial_hl is None else initial_hl, initial_bc, initial_ix
    stack = []

    def compute_product(side):
        nonlocal a, flags, hl, de, bc, ix
        # Расчёт регистра BC перед умножением по последнему вычитанию производителя.
        mul_bc = {'Top': 0, 'Bottom': max_y, 'Left': y2 & 65535, 'Right': y2 & 65535}[side]
        left, right = factors[side]
        item = product(left & 65535, right & 65535, initial_bc=mul_bc, initial_ix=ix)
        a, flags = item['af']
        hl, de, bc, ix = item['hl'], item['de'], item['bc'], item['ix']

    def result(special=False):
        # Расчёт внешнего результата, обычный хвост снимает DE, специальный сохраняет его.
        return dict(af=(0xD4, 0x81) if special else (size, compare_flags(size, 4)),
                    de=de if special else 0xD4DD, hl=0xD5B0 if special else hl,
                    bc=0xD3 if special else bc, ix=ix, alt_af=alt_af, seen=seen,
                    output_size=size, exit='special' if special else 'normal')

    for _ in range(150):
        primitive = True
        if pc in PRODUCT:
            compute_product(PRODUCT[pc])
        elif pc in DIFFERENCE:
            left, right = (products[side]['result'] for side in DIFFERENCE[pc])
            flags = sbc16_flags(left >> 16, right >> 16, int((left & 65535) < (right & 65535)))
            hl = ((left - right) & 0xFFFFFFFF) >> 16
            bc = right >> 16
        elif pc in APPEND:
            side = APPEND[pc]
            if pc in (0xD95E, 0xD9A9, 0xD9F4, 0xDA52):
                compute_product(side)
            # Расчёт результата деления, Carry до EX AF определяет альтернативный F.
            raw = products[side]['result']
            number = raw - 0x100000000 if raw & 0x80000000 else raw
            horizontal = side in ('Top', 'Bottom')
            left, right = (y2, y1) if horizontal else (x2, x1)
            divisor_word = (left - right) & 65535
            divisor = divisor_word - 65536 if divisor_word & 32768 else divisor_word
            quotient, _, alt_flags, bc, _, quotient_ix = divide_expected(number, divisor,
                int((left & 65535) < (right & 65535)), flags & 1, bc)
            ix = (ix & 0xFF00) | (quotient_ix & 255)
            alt_af = (quotient & 255, alt_flags)
            origin = x1 if horizontal else y1
            coordinate = (quotient + origin) & 65535
            negative = bool(coordinate & 32768)
            low = coordinate & 255
            if horizontal:
                projected = 0 if negative else max_x if coordinate >> 8 else low
                de = (origin & 65535) if negative else (origin & 0xFF00) | projected
                carry = 0
            else:
                normal = not negative and low < 192
                projected = low if normal else 0 if negative else max_y
                de = (projected << 8) | (origin & 255) if normal else origin & 65535
                carry = int(normal)
            flags = inc_flags((size + 1) & 255, carry)
            size = a = (size + 2) & 255
            hl = 0xF900 | size
        elif pc in CORNERS:
            # Расчёт запроса угла, ненулевой BlockCode подавляет запись и сбрасывает Carry через AND.
            if block:
                a, flags = block, logical_flags(block)
            else:
                x, y = ((max_x, max_y), (0, max_y), (max_x, 0), (0, 0))[CORNERS[pc]]
                de = (y << 8) | x
                flags = inc_flags((size + 1) & 255, 0)
                size = a = (size + 2) & 255
                hl = 0xF900 | size
        elif pc in (0xDB2C, 0xDB37):
            left, right = (x2, x1) if pc == 0xDB2C else (y2, y1)
            de = right & 65535
            hl = (left - right) & 65535
            flags = sbc16_flags(left & 65535, right & 65535, 0)
        elif pc == 0xDB42:
            de = ((y2 & 255) << 8) | (x2 & 255)
            flags = inc_flags((size + 1) & 255, flags & 1)
            size = a = (size + 2) & 255
            hl = 0xF900 | size
        elif pc == 0xDB59:
            assert not stack
            return result(special=True)
        else:
            primitive = False
        if primitive:
            if not stack:
                return result()
            pc = stack.pop()
            continue
        row = operations[pc]
        operation = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        if operation == 'RET':
            if not stack:
                return result()
            pc = stack.pop()
            continue
        branch = re.fullmatch(r'(JP|CALL) (?:(M|P|NZ),)?#([0-9A-F]+)', operation)
        if branch:
            kind, condition, target = branch.groups()
            # Проверка смысловых S/Z после арифметического примитива или BIT.
            taken = condition is None or (bool(flags & 128) if condition == 'M'
                else not flags & 128 if condition == 'P' else not flags & 64)
            if taken:
                if kind == 'CALL':
                    stack.append(following)
                pc = int(target, 16)
            else:
                pc = following
            continue
        bit = re.fullmatch(r'(BIT|SET) ([0-3]),\(HL\)', operation)
        if bit:
            kind, index = bit.groups()
            if kind == 'SET':
                seen |= 1 << int(index)
            else:
                flags = (flags & 1) | 0x10 | (0 if seen & (1 << int(index)) else 0x44)
        else:
            assert operation == 'LD HL,#DE39', (hex(pc), operation)
            hl = 0xDE39
        pc = following
    raise AssertionError('Не завершён смысловой путь обработчика отсечения')
