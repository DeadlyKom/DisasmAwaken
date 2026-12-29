"""Полный локальный договор классификации трёх прямоугольников по H и L."""
FUNCTIONS = {0x6E2B: ('ClassifyCoordinateRegion', 'Классификация пары H,L по трём непересекающимся прямоугольникам с кодом 3 вне них')}
LOCAL = {0x6E3E: 'CheckSecond', 0x6E51: 'CheckThird'}
LABELS = {('Action', address): name for address, name in LOCAL.items()}
CONTINUATIONS = {}
RENAMES = {'Action.Unknown6E2B.Entry': 'Action.ClassifyCoordinateRegion.Entry',
           'Action.Unknown6E2B.Point6E3E': 'Action.ClassifyCoordinateRegion.CheckSecond',
           'Action.Unknown6E2B.Point6E51': 'Action.ClassifyCoordinateRegion.CheckThird'}
CONTRACTS = {('Action', 0x6E2B): (
    ['HL задаёт независимые байтовые координаты H и L, DE и BC сохраняются, входной AF не влияет на результат',
     'ядро ACTION перенесено из файлового смещения 023D в RAM 6000, на CPU-стеке внешний возврат, IRQ не вмешиваются'],
    ['HL, DE и BC сохраняются, A содержит числовой код области 0, 1, 2 или 3',
     'код 0 при 4A<=H<4E и 36<=L<3A, код 1 при 47<=H<4A и 34<=L<38',
     'код 2 при 47<=H<4A и 38<=L<3B, во всех остальных случаях код 3',
     'F соответствует последнему CP выбранного пути, загрузка кода в A флаги не меняет, Z не проверяет возвращаемый код',
     "HL', DE', BC', AF', IX, IY, I, IM и IFF сохраняются, SP=входной SP+2",
     'R получает от 10 до 32 M1 по выбранным границам, точные варианты описаны в документации'],
    ['AF, R'],
    ['области не пересекаются, сравнения беззнаковые, верхние границы исключены',
     'код является числовым результатом, независимые флаговые биты ему не приписываются',
     'RAM, порты и код не записываются, дополнительная рамка CPU-стека не создаётся',
     'коды совпадают с политическими областями KARTA, применение в BuildSeededIndices описано отдельно'])}
COMMENTS = {
    0x6E2B: (['проверка нижней границы H первой области'], None),
    0x6E2E: ([], 'переход, если H меньше HMiddle, проверить вторую область'),
    0x6E30: (['проверка исключённой верхней границы H первой области'], None),
    0x6E32: ([], 'переход, если H не меньше HUpper, проверить вторую область'),
    0x6E34: (['проверка нижней границы L первой области'], None),
    0x6E37: ([], 'переход, если L меньше LInset, проверить вторую область'),
    0x6E39: (['проверка исключённой верхней границы L первой области, код загружается без изменения F'], None),
    0x6E3D: ([], 'выход, если L меньше LInsetEnd при уже проверенных остальных границах, вернуть Federation'),
    0x6E3E: (['проверка нижней границы H второй области'], None),
    0x6E41: ([], 'переход, если H меньше HLower, проверить третью область'),
    0x6E43: (['проверка исключённой верхней границы H второй области'], None),
    0x6E45: ([], 'переход, если H не меньше HMiddle, проверить третью область'),
    0x6E47: (['проверка нижней границы L второй области'], None),
    0x6E4A: ([], 'переход, если L меньше LLower, проверить третью область'),
    0x6E4C: (['проверка исключённой верхней границы L второй области'], None),
    0x6E50: ([], 'выход, если L меньше LMiddle при уже проверенных остальных границах, вернуть Confederation'),
    0x6E51: (['проверка нижней границы H третьей области, вне неё возвращается FreeLands'], None),
    0x6E56: ([], 'выход, если H меньше HLower, вернуть FreeLands'),
    0x6E57: (['проверка исключённой верхней границы H третьей области'], None),
    0x6E5C: ([], 'выход, если H не меньше HMiddle, вернуть FreeLands'),
    0x6E5D: (['проверка нижней границы L третьей области'], None),
    0x6E62: ([], 'выход, если L меньше LMiddle, вернуть FreeLands'),
    0x6E63: (['проверка исключённой верхней границы L третьей области'], None),
    0x6E68: ([], 'выход, если L меньше LUpper при уже проверенных остальных границах, вернуть Commonwealth'),
    0x6E69: (['выбор FreeLands после отказа всех трёх областей, F от последнего CP сохраняется'], None),
}


def name_operands(region, function_address, operation):
    if region=='Action' and function_address==0x6E2B:
        for value, name in ((0x47,'HLower'),(0x4A,'HMiddle'),(0x4E,'HUpper'),
                            (0x34,'LLower'),(0x36,'LInset'),(0x38,'LMiddle'),
                            (0x3A,'LInsetEnd'),(0x3B,'LUpper')):
            operation = operation.replace('CP #'+format(value,'02X'), 'CP @ActionRegionTypeConst.'+name)
        for value, name in ((0,'Federation'),(1,'Confederation'),(2,'Commonwealth'),(3,'FreeLands')):
            operation = operation.replace('LD A, #'+format(value,'02X'), 'LD A, @ActionRegionTypeConst.'+name)
    return operation
