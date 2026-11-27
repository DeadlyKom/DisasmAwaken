"""Копирование подстановки связи и выбор установленной цели состояния 02."""
FUNCTIONS={0x662B:('CopyRecordLinkOverride','Копирование разрешённого байта подстановки в LinkedIndex и запись кода 02')}
LOCAL={};LABELS={};CONTINUATIONS={}
CONTRACTS={('Action',0x662B):(
    ['HL, DE, BC числовых аргументов не задают, AF задаёт сохраняемый Carry',
     'IX указывает FActionRecord, LinkOverride читается, LinkedIndex и StateCode доступны для записи',
     'CPU-стек содержит внешний возврат, вмешательство IRQ исключено'],
    ['при LinkOverride=FF A=0, F=50 OR входной Carry, запись не изменена',
     'иначе A=LinkOverride, LinkedIndex=A, StateCode=02, F соответствует DEC от (A+1) с исходным Carry',
     "HL, DE, BC, HL', DE', BC', AF', IX, IY сохраняются",
     'SP=входной SP+2, I, IM, IFF и страница сохраняются, CPU-стек не записывается',
     'R получает 4 M1 для FF либо 10 для копирования, его бит 7 сохраняется'],
    ['AF, R, LinkedIndex и StateCode только при разрешённой подстановке'],
    ['пара INC/DEC сохраняет исходный байт, но не входные флаги кроме Carry',
     'разрешённый ноль записывается и возвращает Z, поэтому Z сам по себе не доказывает запрет подстановки',
     'LinkOverride задаёт индекс подстановки связи, конкретная игровая роль связи и состояния зависит от класса',
     'StateCode=02 выбирает HandleLinkedTargetState через таблицу EF50, сам копировщик обработчик не вызывает',
     'наличие целевой записи не проверяется, в LinkedIndex допускается любой байт 00..FE',
     '72192 сценария покрыли все пары байта и входного F, все 26 физических позиций, регистры включая R и восемь банков RAM',
     'точные T, IRQ, сборка и нативный запуск не доказаны'])}
COMMENTS={
    0x662B:(['Чтение исходного байта подстановки, значение FF запрещает изменение записи.'],None),
    0x662E:(['Проверка запрета через оборачивание FF+1, Carry остаётся входным.'],None),
    0x662F:([], 'выход, если исходный LinkOverride равен FF, оставить запись неизменной'),
    0x6630:(['Восстановление исходного разрешённого значения и запись его в существующий LinkedIndex.'],None),
    0x6634:(['Выбор HandleLinkedTargetState через StateCode=02 для следующего диспетчерского входа.'],None)}

def name_operands(region,address,operation):
    if (region,address)!=('Action',0x662B):return operation
    for value,field in ((0x15,'LinkOverride'),(0x0B,'LinkedIndex'),(0x0A,'StateCode')):
        operation=operation.replace('(IX+#'+format(value,'02X')+')','(IX + @FActionRecord.'+field+')')
    return operation
