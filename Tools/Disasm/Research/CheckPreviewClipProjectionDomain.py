"""Связь ограниченной проекции с арифметическими условиями клиппинга.

Документация и ограничения: Docs/PreviewClipPolygon.md.
"""
from pathlib import Path
import hashlib
import json

from Analyze import payload
from CheckPreviewModelDepthBound import inspect as inspect_depth
from CheckPreviewClipWindowOrders import inspect as inspect_orders
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers, PC

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    # Проверка свежести обоих зависимых выводов по текущим исследовательским алгоритмам.
    depth = inspect_depth()
    orders = inspect_orders()
    assert depth['original_disk_sha256'] == orders['original_disk_sha256']
    saved_path = ROOT/'Tools/Disasm/Reports/PreviewModelDepthBoundInspection.json'
    saved = saved_path.read_bytes()
    assert json.loads(saved) == depth
    domain = depth['conditional_zoom_projection']
    displacement = domain['projection_absolute_displacement_bound']
    difference = domain['same_centre_projection_difference_bound']
    assert displacement == 4228 and difference == 8456

    # Проверка настоящей настройки центров, старшие байты берутся из оригинала.
    raw = payload(6)
    assert raw[0x1AE8] == raw[0x1BA6] == 0
    memory = bytearray(65536)
    memory[0xC000:0xC000+len(raw)] = raw
    memory[0x7FFE:0x8000] = bytes([255,63])
    cpu = Simulator(memory)
    cpu.registers[:] = get_registers({'SP':0x7FFE,'HL':0x476F,'DE':0},None,False)
    cpu.registers[PC] = 0xE011
    for steps in range(64):
        if cpu.registers[PC] == 0x3FFF:
            break
        cpu.run()
    else:
        raise AssertionError('Настройщик границ не вернулся')
    centres = [int.from_bytes(memory[a:a+2],'little') for a in (0xDAE7,0xDBA5)]
    assert centres == [36,56]

    # Расчёт консервативной границы координат, общей для обеих экранных осей.
    point_bound = displacement+max(centres)
    side_distance = point_bound+111
    numerator_bound = side_distance*difference
    product_difference_bound = numerator_bound*2
    assert point_bound == 4284 and side_distance == 4395
    assert point_bound < 32768 and difference < 32768
    assert side_distance < 32768 and numerator_bound < 2**31
    assert product_difference_bound < 2**31
    # Расчёт допустимого частного после геометрического выбора стороны пересечения.
    quotient_magnitude_bound = side_distance
    restored_quotient_bound = quotient_magnitude_bound+1
    addition_bound = point_bound+restored_quotient_bound
    assert quotient_magnitude_bound < 65536 and restored_quotient_bound < 32768
    assert addition_bound < 32768
    # Удаление уже выведенного условия отсутствия переполнения из внешних предпосылок.
    context_assumptions = [a for a in domain['assumptions']
                           if a != 'Перспектива сравнивается с общим центром без переполнения знакового слова']
    assert len(context_assumptions) == len(domain['assumptions'])-1
    result = dict(passed=True,original_disk_sha256=depth['original_disk_sha256'],
                  dependency_depth_report_sha256=hashlib.sha256(saved).hexdigest(),
                  depth_report_recomputed_and_compared=True,order_certificate_recomputed=True,
                  centres_by_physical_operand=[dict(address=a,word=v) for a,v in zip((0xDAE7,0xDBA5),centres)],
                  configure_entry=0xE011,configure_HL=0x476F,configure_CPU_instructions=steps,
                  projection_displacement_bound=displacement,coordinate_absolute_bound=point_bound,
                  coordinate_difference_absolute_bound=difference,
                  distance_from_window_side_absolute_bound=side_distance,
                  signed_product_absolute_bound=numerator_bound,
                  signed_product_difference_absolute_bound=product_difference_bound,
                  unsigned_division_magnitude_bound=quotient_magnitude_bound,
                  restored_signed_quotient_absolute_bound=restored_quotient_bound,
                  coordinate_addition_absolute_bound=addition_bound,
                  zero_denominator_excluded_by_geometric_order_certificate=True,
                  multiplier_8000_excluded_by_bounds=True,
                  perspective_centre_signed_overflow_excluded_by_bound=True,
                  assumptions=context_assumptions+[
                      'Обе точки каждой оси используют общие слова центров, настроенные E011',
                      'Старшие байты центров DAE8 и DBA6 сохраняют исходные нули',
                      'Окно настроено как 111 на 71, коды точек соответствуют координатам',
                      'Таблица путей, рабочие кэши и арифметический код не изменены сторонними записями',
                      'Соблюдаются контракты арифметических помощников и исключено вмешательство IRQ'],
                  conclusion='При условном контексте исходной проекции выполнены арифметические предпосылки сертификата клиппинга',
                  limitations=['Совместный нативный кадр не исполняется, доказательства компонуются по контрактам',
                               'Повторены CPU-проверки изменения глубины и преобразования, новая CPU-серия исполняет только настройщик границ',
                               'Все внешние писатели, стек, выпуклый порядок и счётчик выходного контура не доказаны',
                               'Сборка и нативная игра не выполнялись'])
    (ROOT/'Tools/Disasm/Reports/PreviewClipProjectionDomainInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return result


if __name__ == '__main__':
    result = inspect()
    print(json.dumps({k:v for k,v in result.items() if k.endswith('_bound')},ensure_ascii=False))
