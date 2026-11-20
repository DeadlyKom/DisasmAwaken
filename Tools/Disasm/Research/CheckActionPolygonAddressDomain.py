"""Условная область адресов заливки и лишний Carry у Second=255.

Документация: ../../../Docs/ActionPolygonFillRows.md#область-пиксельных-адресов
"""
from hashlib import sha256
import json

from CheckIntro import ROOT
from CheckActionParameterActivation import flat_action, RecordedBanks, Simulator, get_registers, PC, SP


def inspect():
    reports = ROOT/'Tools/Disasm/Reports'
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {r['slot']:r for r in manifest['entries']}
    flow = json.loads((reports/'ControlFlow.json').read_bytes())
    code = {r['address']:r for reg in flow if reg['name'] == 'Action'
            for r in reg['instructions'] if 0xD1C0 <= r['address'] < 0xD5C9}
    for row in code.values():
        raw = bytes.fromhex(row['hex'])
        start = entries[row['slot']]['offset']+row['offset']
        assert disk[start:start+len(raw)] == raw
    expected_kernel = {0xD20D:'ADD IX,BC',0xD20F:'JR C,#D25D',0xD218:'ADD IX,SP',
                       0xD25D:'EXX',0xD25E:'INC B',0xD25F:'EXX',0xD260:'JP #D211'}
    assert all(code[pc]['operation'] == op for pc,op in expected_kernel.items())
    flat = flat_action()
    # Проверка исходных масок, от которых зависит отсутствие изменения при схлопнувшемся размахе.
    for parity in range(2):
        for phase in range(8):
            for mode in range(5):
                for right in (False,True):
                    address = 0x8C00+parity*256+phase*32+2*mode+16*right
                    preserve = 255>>phase if right else (255<<(8-phase))&255
                    assert flat[address] == preserve
                    start = entries[17]['offset']+address-0x6000
                    assert disk[start] == preserve
    rounding_cases = 0
    possible_excess_steps = 0
    for height in range(1,96):
        for delta in range(-255,256):
            step = -((-delta)//height) if delta else 1
            assert -255 <= step <= 255
            for t in range(height):
                current = (delta*t+height//2)//height
                following = (delta*(t+1)+height//2)//height
                assert min(0,delta) <= current <= max(0,delta)
                assert min(0,delta) <= following <= max(0,delta)
                assert current+step-following in (0,1)
                if delta >= 0:
                    assert following >= current
                # Поиск единственного начального X, при котором некорректированная сумма равна 256.
                initial_x = 256-current-step
                if max(0,-delta) <= initial_x <= min(255,255-delta):
                    assert initial_x+following == 255 and delta >= 0 and step > 0
                    possible_excess_steps += 1
                rounding_cases += 1
    packed_cases = 0
    for phase in range(8):
        for current in range(256):
            for uncorrected in range(257):
                step = uncorrected-current
                if not -255 <= step <= 255:
                    continue
                for mode in range(5):
                    packed = phase*8192+current*32+2*mode
                    increment = 8192+32*step
                    assert 0 < increment < 65536
                    carry = packed+increment > 65535
                    assert carry == (phase == 7 or (phase == 6 and uncorrected == 256))
                    packed_cases += 1
    # Проверка сохранения любого старого пиксельного байта при левой границе 255.
    unchanged_cases = 0
    for parity in range(2):
        for mode in range(5):
            left = 0x8C00+parity*256+7*32+2*mode
            for right_x in range(248,256):
                right = 0x8C00+parity*256+(right_x&7)*32+2*mode+16
                preserve = flat[left]|flat[right]
                assert preserve == 255
                for old in range(256):
                    assert (old&preserve)|((255^preserve)&flat[right+1]) == old
                    unchanged_cases += 1
    assert possible_excess_steps > 0
    # Расчёт верхней оценки B, разрешающей лишний Carry в каждой фазе 6.
    high_byte_bound = 0x80
    high_byte_cases = 0
    for low in range(96):
        for high in range(low+1,96):
            b = 0x80+low//8
            extras = 0
            for row in range(low,high):
                assert b == 0x80+row//8+extras
                high_byte_bound = max(high_byte_bound,b)
                if row & 7 == 7:
                    b += 1
                if row & 7 == 6:
                    b += 1
                    extras += 1
                assert b < 256
                high_byte_cases += 1
    assert high_byte_bound == 0x96
    # Исполнение исходного узкого треугольника, который даёт лишние переносы и неизменённые записи вне буфера.
    pixel_sites = {pc for pc,r in code.items() if pc < 0xD268 and r['operation'] == 'LD (BC),A'}
    assert len(pixel_sites) == 34
    witness = []
    vertices = ((0,254),(0,255),(95,255))
    for mode in range(5):
        banks = [bytearray(0x4000) for _ in range(8)]
        banks[5],banks[2],banks[0] = bytearray(flat[0x4000:0x8000]),bytearray(flat[0x8000:0xC000]),bytearray(flat[0xC000:])
        memory = RecordedBanks(banks=banks,out7ffd=0x10)
        memory.banks[2][:3072] = bytes([0x55])*3072
        for i,(y,x) in enumerate(vertices):
            memory[0x9000+2*i],memory[0x9001+2*i] = x,y
        memory[0x9BA3],memory[0xD560] = 6,mode
        memory[0xBFFE],memory[0xBFFF] = 0xFF,0x3F
        cpu = Simulator(memory,{'PC':0xD511,'SP':0xBFFE,'HL':0x1357})
        maximum = 0
        outside = 0
        for count in range(200000):
            r = cpu.registers
            if r[PC] == 0x3FFF:
                break
            if r[PC] in pixel_sites:
                address = r[2]*256+r[3]
                old = memory[address]
                maximum = max(maximum,address)
                assert 0x8000 <= address < (high_byte_bound+1)*256
                cpu.run()
                if address >= 0x8C00:
                    assert memory[address] == old
                    outside += 1
            else:
                cpu.run()
        else:
            raise AssertionError(('Треугольник не вернулся',mode,r[PC]))
        assert r[SP] == 0xC000 and memory.o7ffd == 0x10 and outside > 0
        witness.append(dict(mode=mode,maximum_pixel_store_address=maximum,
            outside_buffer_unchanged_store_attempts=outside,CPU_instructions=count))
    report = dict(passed=True,original_disk_sha256=manifest['sha256'],
        original_instruction_sites_checked=len(code),rounding_cases=rounding_cases,
        possible_excess_step_profiles=possible_excess_steps,packed_carry_cases=packed_cases,
        unchanged_pixel_cases=unchanged_cases,
        ordinary_carry_phase=7,extra_carry_phase=6,extra_carry_requires_uncorrected_X=256,
        extra_carry_requires_corrected_X=255,extra_carry_requires_nonnegative_edge_delta=True,
        coordinate_limits=dict(First=[0,95],Second=[0,255]),
        high_byte_bound_cases=high_byte_cases,conservative_pixel_address_range=[0x8000,(high_byte_bound+1)*256],
        derived_changed_pixel_address_range=[0x8000,0x8C00],
        derivation=['Целый шаг до коррекции равен следующей границе либо следующей границе плюс один',
                    'Лишний Carry возможен только перед фазой 7 при исправленной левой границе 255',
                    'При неубывающих наклонах левой цепочки после этого все её границы остаются 255',
                    'Левая граница 255 при правой 0..255 даёт пропуск либо неизменённую запись',
                    'До первого лишнего Carry старший адрес строки соответствует обычному буферу',
                    'Неизменённые записи после лишнего Carry сохраняют также таблицы и список вершин'],
        original_CPU_witness=dict(vertices=vertices,profiles=witness,interrupts_executed=False),
        limitations=['Неубывающие наклоны левой цепочки являются условием, соответствующим выпуклому контуру',
                    'Не доказывается выпуклость каждого игрового контура и происхождение исходных координат',
                    'Нужны исходные таблицы, допустимая самомодификация, отсутствие внешних писателей и IRQ',
                    'Числовой инвариант дополнен пятью CPU-профилями одного треугольника, все контуры не исполнены',
                    'Диапазоны задаются с исключённой верхней границей, стековые и прямые записи операндов считаются отдельно'],
        assembly_executed=False,native_execution=False)
    (reports/'ActionPolygonAddressDomainInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return report


if __name__ == '__main__':
    result = inspect()
    print(json.dumps({k:result[k] for k in ('rounding_cases','packed_carry_cases','unchanged_pixel_cases')},ensure_ascii=False))
