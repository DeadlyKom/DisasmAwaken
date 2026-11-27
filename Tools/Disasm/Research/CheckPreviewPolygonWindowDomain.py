"""Достаточная область пиксельных записей для контура в окне 111 на 71.

Документация и ограничения: Docs/PreviewPolygonFill.md.
"""
from pathlib import Path
import hashlib
import json

from Analyze import payload
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers, PC
from PreviewEdgeRasterOracle import address

ROOT = Path(__file__).resolve().parents[3]


def inspect(*, read_domains=False, write=True):
    # Проверка исходного банкового образа и всех команд заливки до числового исследования.
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    digest = hashlib.sha256(disk).hexdigest()
    assert len(disk) == 655360
    assert digest == '55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    raw = payload(6)
    header = disk[96:112]
    base = (header[15]*16+header[14])*256
    assert raw == disk[base:base+header[13]*256]
    flow = json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    code = {r['address']:r for region in flow if region['name'] == 'D3D'
            for r in region['instructions'] if 0xD1C0 <= r['address'] < 0xD518}
    for pc,row in code.items():
        data = bytes.fromhex(row['hex'])
        assert raw[row['offset']:row['offset']+len(data)] == data
    inventory = json.loads((ROOT/'Tools/Disasm/Reports/PreviewClipSeenFlagStoreDomainInspection.json').read_bytes())
    sites = [r['pc'] for name in ('WritePreviewPolygonSpan','StepPreviewPolygonRow')
             for r in inventory['explicit_indirect_or_block_write_inventory'][name]]
    assert len(sites) == 34 and all(code[pc]['operation'] == 'LD (BC),A' for pc in sites)

    # Проверка свойства округления для всех допустимых наклонов и высот ребра окна.
    rounding_cases = 0
    for height in range(1,72):
        for delta in range(-111,112):
            step = -((-delta)//height) if delta else 1
            for t in range(height):
                current = (delta*t+height//2)//height
                following = (delta*(t+1)+height//2)//height
                assert min(0,delta) <= following <= max(0,delta)
                assert current+step-following in (0,1)
                rounding_cases += 1
    # Расчёт Carry упакованного шага, исходные пиксельные координаты не нормализуются.
    packed_cases = 0
    for phase in range(8):
        for left in range(112):
            for following_integer in range(113):
                step = following_integer-left
                for mode in range(5):
                    packed = phase*8192+left*32+mode*2
                    increment = (0x2000+32*step) & 65535
                    assert (packed+increment > 65535) == (phase == 7)
                    packed_cases += 1

    # Проверка исходного перехода экранной строки для обеих сторон Carry и всех C.
    expected_kernel = {0xD20F:'ADD IX,BC',0xD212:'INC B',0xD213:'JP NC,#D220',
                       0xD217:'ADD A,#20',0xD21A:'JR C,#D220',0xD21D:'SUB #08',0xD21F:'LD B,A'}
    assert all(code[pc]['operation'] == op for pc,op in expected_kernel.items())
    memory = bytearray(65536)
    memory[0xC000:0xC000+len(raw)] = raw
    cpu = Simulator(memory)
    cpu_cases = 0
    for b in (0x39,0x40,0x57,0x9E):
        for c in range(256):
            for phase in (6,7):
                cpu.registers[:] = get_registers({'BC':b*256+c,'HL':0xC000,
                                                  '^BC':0x2000,'IX':phase*8192+52*32},None,False)
                r = cpu.registers
                r[PC] = 0xD207
                for _ in range(20):
                    if r[PC] == 0xD220:
                        break
                    cpu.run()
                else:
                    raise AssertionError('Не достигнута дробная поправка')
                carry = phase == 7
                new_c = (c+32) & 255 if carry else c
                new_b = b+1-(8 if carry and c+32 < 256 else 0)
                assert r[2]*256+r[3] == new_b*256+new_c
                cpu_cases += 1

    # Проверка исходного диапазона старших адресов строк при вертикально помещённом окне.
    starts = {address(origin+row,0) >> 8 for origin in range(121) for row in range(72)}
    assert min(starts) == 0x40 and max(starts) == 0x57
    # Расчёт безопасных пределов B для каждого префикса, максимум 71 продвижение.
    lower,upper = 0x100,-1
    for b in starts:
        for phase in range(8):
            for n in range(72):
                carries = (phase+n)//8
                low = b+n-8*carries
                high = b+n
                assert 0 <= low <= high < 256
                lower,upper = min(lower,low),max(upper,high)
    assert (lower,upper) == (0x39,0x9E)
    result = dict(passed=True,original_disk_sha256=digest,
                  original_polygon_instructions_checked=len(code),pixel_store_sites=sorted(sites),
                  edge_rounding_cases=rounding_cases,packed_carry_cases=packed_cases,
                  real_CPU_row_kernel_cases=cpu_cases,initial_B_domain_inclusive=[0x40,0x57],
                  B_domain_inclusive=[lower,upper],pixel_address_domain_inclusive=[lower*256,upper*256+255],
                  maximum_row_advances=71,carry_period=8,
                  all_pixel_stores_preserve_B=True,
                  assumptions=['Вход через FillPreviewPolygon, исходные инструкции и режимы 0..4 сохранены',
                               'Обходящийся контур с восходящими цепочками, координаты X=0..111 и Y=0..71',
                               'Левые шаги и округление соответствуют доказанному алгоритму рёбер',
                               'Подготовлена исходная таблица строк с вертикальным началом 0..120',
                               'Помощники выбора рёбер сохраняют экранный BC по своему контракту',
                               'Внешние записи, IRQ и неявный CPU-стек не меняют код, контур и рабочее состояние'],
                  limitations=['Достаточная область для окна, не произвольный байтовый контур',
                               'Целый FillPreviewPolygon в этой серии не исполняется',
                               'Часть ранних развёрнутых входов недостижима при ширине 111, все 34 PC перечислены для полноты',
                               'Не доказывается нахождение всех пикселей в bitmap или правильность изображения',
                               'Не доказаны штатная достижимость предпосылок, все результаты клиппинга, сборка и нативная игра'])
    if read_domains:
        # Проверка, что между чтением пикселя и его записью экранный BC не меняется.
        read_store = {0xD202: 0xD206, 0xD261: 0xD265, 0xD276: 0xD279}
        for first, last in read_store.items():
            assert code[first]['operation'] == 'LD A,(BC)' and code[last]['operation'] == 'LD (BC),A'
            for pc in sorted(pc for pc in code if first < pc < last):
                assert code[pc]['operation'] in ('AND (HL)', 'OR (HL)', 'INC L', 'AND E', 'OR L')
        result.update(producer_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            control_flow_sha256=hashlib.sha256((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()).hexdigest(),
            pixel_read_to_store={f'{pc:04X}': store for pc,store in read_store.items()},
            pixel_read_address_domain_inclusive=[lower*256,upper*256+255],
            no_BC_change_or_branch_between_pixel_read_and_store=True)
    if write:
        name = 'PreviewPolygonReadWindowDomainInspection.json' if read_domains else 'PreviewPolygonWindowDomainInspection.json'
        (ROOT/'Tools/Disasm/Reports'/name).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return result


if __name__ == '__main__':
    result = inspect()
    print(json.dumps({k:v for k,v in result.items() if k not in ('pixel_store_sites','assumptions','limitations')},ensure_ascii=False))
