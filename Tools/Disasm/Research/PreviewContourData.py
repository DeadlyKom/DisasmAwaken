"""Физические пары исходного рабочего контура D3D по C800..C8FF."""
from PreviewSceneTables import parse, render as render_records

TABLES = (
    ('PreviewContourPoints', 'Source/D3D/Data/PreviewContourPoints.asm',
     0x0800, 0x0900, 'FClipOutputPoint',
     (('X', 1, 'колонка точки контура в пикселях'),
      ('Y', 1, 'строка точки контура в пикселях')),
     tuple('Point'+str(index).zfill(3) for index in range(128))),
)


def render(source, table):
    text, labels = render_records(source, table)
    return text.replace(
        '[подготовка и обход объектов](../../../Docs/PreviewQueueBuild.md)',
        '[пары выходного контура и оборачивание страницы](../../../Docs/PreviewClipPolygon.md#выходной-буфер)'), labels
