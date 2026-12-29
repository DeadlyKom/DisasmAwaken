"""Внутренние 30 байтов строк, ограничение высотой буфера и чередование рисунка."""
FUNCTIONS = {
    0xD208:('FillInteriorRowsUp','Заливка внутренних 30 байтов строк вверх с ограничением верхним краем'),
    0xD211:('FillInteriorRowsDown','Заливка внутренних 30 байтов строк вниз с ограничением нижним краем'),
    0xD57B:('PrepareInteriorSpan','Подготовка полной внутренней маски и общие входы заливки строк')}
LOCAL = {0xD58A:'FillRowsUp',0xD595:'FillRowsDown',0xD59E:'PrepareRows',0xD5B7:'FillRow',0xD605:'RestoreFrame'}
LABELS = {('Controls',address):name for address,name in LOCAL.items()}
RENAMES = {'Controls.Unknown'+format(address,'04X')+'.Entry':'Controls.'+value[0]+'.Entry' for address,value in FUNCTIONS.items()}
RENAMES.update({'Controls.UnknownD57B.Point'+format(address,'04X'):'Controls.PrepareInteriorSpan.'+name for address,name in LOCAL.items()})
CONTINUATIONS = {}
CONTRACTS = {('Controls',0xD57B):(
    ['HL задаёт L как младший байт текущего адреса, DE задаёт сохраняемый D',
     'банк 1 выбран, на CPU-стеке внешний возврат, IRQ не вмешиваются'],
    ['HL и D сохраняются, E=(входной L AND E0) OR 01, BC=00FF',
     'AF содержит A=E и F логического OR, H, N и Carry сброшены, Z сброшен',
     "HL', DE', BC', AF', IX и IY, I, IM и IFF сохраняются, SP=входной SP+2, R получает девять M1"],
    ['E, BC, AF, R'],
    ['чтение Mode не влияет на выход начального входа, последующие AND и OR полностью заменяют F',
     'FillRowsUp и FillRowsDown являются отдельными внутренними входами, их полный договор приведён в ControlsInteriorRows.md',
     'внутренние входы принимают A=0..95, B как количество строк, IXL как рисунок и IXH как XOR-чередование',
     'через FillRowsUp или FillRowsDown все 30 косвенных записей ограничены столбцами 1..30 растра 8000..8BFF, отдельно меняются D5B5..D5B6, D600..D601 и рамка SP-6..SP-1',
     'внутренние входы сохраняют входные AF, DE и BC на CPU-стеке, требуют ещё шесть байтов, меняют HL и IXL',
     'PrepareRows требует HL=3880 для движения вверх либо HL=308C вниз и уже записанный RowStep',
     'FillRow является внутренней петлёй с сохранённой рамкой, RestoreFrame потребляет SavedBC, SavedAF, SavedDE и возврат'])}
for address,upward in ((0xD208,True),(0xD211,False)):
    CONTRACTS['Controls',address] = (
        ['HL и DE входного положения не задают, DE сохраняется',
         'BC задаёт B=0..255 как число строк, исходный C заменяется строкой A',
         'AF задаёт A=0..95 как первую строку, входные флаги заменяются AND Mode',
         'IX задаёт IXL как рисунок заполнения и IXH как XOR двух чередующихся рисунков',
         'банк 1 выбран, код, буфер 8000..8BFF и CPU-стек доступны для записи и не перекрываются',
         'на CPU-стеке внешний возврат, ещё шесть байтов нужны для SavedDE, SavedAF, SavedBC, IRQ не вмешиваются'],
        ['число заполненных строк n=min(B, '+('A+1' if upward else '96-A')+'), в каждой меняются только столбцы 1..30',
         'HL=8000+32*входной A+31'+('-32*n' if upward else '+32*n')+', DE сохраняется, BC=входной B:входной A',
         'AF содержит входную строку A и F от AND Mode, Z относится к Mode, а не к байту возвращаемого A',

         "HL', DE', BC', AF' сохраняются, IXH сохраняется, IXL меняется на входной IXL XOR IXH только при нечётном n",
         'IY, I, IM и IFF сохраняются, SP=входной SP+2',
         'при B=0 R получает '+('29' if upward else '28')+' M1, иначе '+('30' if upward else '29')+'+75*n минус один при остановке по краю'],
        ['HL, BC, AF, IXL, RowStep, BoundaryLimit, BoundaryBranch, шесть байтов CPU-стека, внутренние столбцы строк, R'],
        ['при B=0 буфер и IXL не меняются, операнды и сохранённая рамка всё равно записываются',
         'после последней строки IXL переключается даже при немедленном выходе по границе',
         'верхняя граница задаётся CP 80 и JR C, нижняя CP 8C и JR NC, это изменение кода, не только числа',
         'полоса использует линейный растр по 32 байта, преобразование в нелинейный экран выполняется отдельно'])
for _contract in CONTRACTS.values():
    _contract[3].append('рамка внутренних FillRowsUp/FillRowsDown описана FInteriorRowsFrame, от текущего SP после трёх PUSH идут SavedBC, SavedAF, SavedDE и CallerReturn')

COMMENTS = {
    0xD208:(['сохранение номера первой строки в C до чтения Mode для исходного набора F'],None),
    0xD20C:(['проверка нулевого Mode для возврата его Z после заливки'],None),
    0xD211:(['сохранение номера первой строки в C перед чтением Mode'],None),
    0xD215:(['проверка нулевого Mode, последующий LD A,C сохраняет эти F'],None),
    0xD57B:(['чтение Mode не определяет выход этого входа, F заменяется расчётом полной внутренней маски'],None),
    0xD57F:(['вычисление младшего адреса первого внутреннего столбца из адреса строки'],None),
    0xD585:(['подготовка полных масок C=FF и B=0 для отсутствующего правого ограничителя'],None),
    0xD58A:(['-----------------------------------------','Заливка строк вверх или вниз с изменением предела и кода перехода','-----------------------------------------',
        'выбор RowStep=-32 для движения к предыдущей строке'],None),
    0xD58D:(['обновление существующего операнда RowStep'],None),
    0xD590:(['подготовка двух байтов границы, LOW=80 для CP, HIGH=38 как код JR C'],None),
    0xD595:(['выбор RowStep=32 для движения к следующей строке'],None),
    0xD598:(['обновление существующего операнда RowStep'],None),
    0xD59B:(['подготовка двух байтов границы, LOW=8C для CP, HIGH=30 как код JR NC'],None),
    0xD59E:(['обновление BoundaryLimit и самого кода BoundaryBranch одним словом'],None),
    0xD5A1:(['сохранение DE и номера строки с F от AND Mode в шестибайтовой рамке'],None),
    0xD5A3:(['вычисление адреса правого крайнего столбца как 8000+32*A+31'],None),
    0xD5AF:(['сохранение количества строк B и заменённого номером строки C'],None),
    0xD5B0:(['проверка нулевого количества без изменения B, пара DEC и INC сохраняет исходный счётчик'],None),
    0xD5B2:([], 'переход, если количество строк B равно нулю, восстановить рамку в RestoreFrame'),
    0xD5B7:(['сохранение правого столбца в C и выбор рисунка строки из IXL'],None),
    0xD5BA:(['заполнение столбцов 30..1 развёрнутой цепочкой, крайние столбцы 0 и 31 остаются нетронутыми'],None),
    0xD5F6:(['вычисление правого крайнего столбца следующей строки с выбранным RowStep'],None),
    0xD5F8:(['вычисление рисунка следующей строки как IXL XOR IXH, выполняется и после последней записи'],None),
    0xD5FE:(['проверка выхода за край растра, BoundaryLimit и BoundaryBranch изменены направлением'],None),
    0xD601:([], 'переход, если достигнут край, после настройки вверх условие H<80, вниз условие H>=8C'),
    0xD603:(['проверка оставшегося количества строк после прохода, не пересёкшего край'],None),
    0xD605:(['восстановление SavedBC, SavedAF и SavedDE, вычисленные HL и IXL сохраняются'],None),
    0xD608:(['-----------------------------------------'],None)}


def name_operands(region,function_address,operation):
    if region == 'Controls' and function_address in FUNCTIONS:
        if function_address == 0xD57B:
            operation = {
                'AND #E0': 'AND InteriorRows.RowLowMask',
                'OR #01': 'OR InteriorRows.FirstColumn',
                'LD HL, #FFE0': 'LD HL, -ScreenConst.ByteColumns',
                'LD HL, #0020': 'LD HL, ScreenConst.ByteColumns',
                'LD DE, #0020': 'LD DE, ScreenConst.ByteColumns',
                'LD HL, #3880': 'LD HL, 256 * InteriorRows.ExitAbove + HIGH(FlightViewport.Base)',
                'LD HL, #308C': 'LD HL, 256 * InteriorRows.ExitBelow + HIGH(ActionWorkBufferConst.BufferEnd)',
                'LD H, #04': 'LD H, InteriorRows.RowBaseHigh',
                'LD DE, #001F': 'LD DE, ScreenConst.ColumnMask',
            }.get(operation,operation)
        for address,name in ((0xD18C,'Mode'),(0xD5B5,'RowStep'),(0xD600,'BoundaryLimit')):
            operation = operation.replace('(#'+format(address,'04X')+')','(@ControlsInteriorRowsState.'+name+')')
    return operation
