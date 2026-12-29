"""Инициализация хвоста создаваемой записи перед диспетчером класса."""
FUNCTIONS = {0x7DD4: ('FinishSpawnRecord', 'Заполнение параметров новой записи и передача диспетчеру класса')}
LOCAL = {0x7DD8: 'InitParameters', 0x7E0F: 'StoreLimit', 0x7E42: 'CheckClassSix',
         0x7E5D: 'StoreState', 0x7E7A: 'StoreReuse', 0x7E89: 'ReadHeader', 0x7E97: 'StoreScale'}
LABELS = {('Action', address): name for address, name in LOCAL.items()}
RENAMES = {'Action.Unknown7DD4.Entry': 'Action.FinishSpawnRecord.Entry'}
RENAMES.update({f'Action.Unknown7DD4.Point{address:04X}': 'Action.FinishSpawnRecord.' + name
                for address, name in LOCAL.items()})
CONTRACTS = {('Action', 0x7DD4): (
    ['IX указывает создаваемую запись, класс, модель и начальное состояние уже заданы',
     'доступны потоки случайных слов 12, 13 и состояние потока 3, OBJECT3D находится в странице 4',
     'SpawnField11, SpawnValueMask и SpawnValueCap являются изменяемыми операндами, ApplyParameterSet задаёт их полями 0E, 0C и 0D',
     'запись и потоки не перекрывают код и стек, SP вне сменяемого окна, доступны шесть байтов ниже SP, порт 7FFD не заблокирован, IRQ не вмешиваются'],
    ['Entry обнуляет байт 07, InitParameters заполняет поля по классу, потоку и R',
     'ReadHeader может вызываться отдельно, байт 25 получает 1 при показателе 4, иначе 2',
     'передача в DispatchRecordClass без нового возврата, настоящий SP сохранён, выбрана страница 0',
     "на границе перед первой командой DispatchRecordClass сохраняются D, B, AF', IX, IY, I, IM и IFF, дальнейшие выходы принадлежат обработчику класса"],
    ['HL, DE, BC, AF, HL\', DE\', BC\', R, поля записи, потоки, шесть байтов временных кадров CPU-стека и 7FFD'],
    ['пересечение масок #55 и #2A равно нулю, поле 11 на основном пути получает SpawnField11, исходно 20',
     'кандидат поля 13 равен L OR SpawnValueMask, при кандидате не меньше SpawnValueCap записывается cap-1 по модулю 256',
     'исходные mask=32 и cap=64 дают min(99, L OR 32), изменяемый cap=00 даёт FF, класс 8 позже заменяет поле 13 на F0',
     'проверки классов #06 и #07 используют тот же A, переход к .StoreState обходит четыре специальные записи',
     'у классов #06 и #07 после диспетчера остаётся значение SpawnField11, дальнейшие состояния в эту проверку не входят',
     '[пять путей до внешнего RET](../../Docs/ActionSpawnRecordFinish.md#параметр-11-после-диспетчера-нло)'],
)}
COMMENTS = {
    0x7DD4: (['Сброс первого байта смещения перед инициализацией.'], None),
    0x7DD8: (['Продвижение потока 12, непересекающиеся маски оставляют изменяемый SpawnField11.'], None),
    0x7DE3: (['Подстановка SpawnField11, исходно 20, поле 0E ApplyParameterSet меняет операнд.'], None),
    0x7E01: (['Получение параметров из потока 13 и проверка верхней границы.'], None),
    0x7E06: (['Расчёт кандидата через SpawnValueMask и чтение SpawnValueCap, исходно 32 и 64.'], None),
    0x7E0B: ([], 'переход, если кандидат меньше текущего SpawnValueCap, сохранить кандидата'),
    0x7E26: ([], 'переход, если класс отличается от #08, сохранить общие поля'),
    0x7E47: ([], 'переход, если класс отличается от #06'),
    0x7E4B: ([], 'переход, если тот же класс отличается от #07, после предыдущей проверки переход всегда выполняется'),
    0x7E5D: (['Сохранение начального состояния и выбор байта повторного использования по R.'], None),
    0x7E70: ([], 'переход, если класс отличается от #08, оставить исходную выборку'),
    0x7E76: ([], 'переход, если бит 6 второго чтения R сброшен, оставить исходную выборку'),
    0x7E89: (['Чтение заголовка модели для выбора записываемого масштаба.'], None),
    0x7E94: ([], 'переход, если показатель отличается от 4, записать 2'),
}


def name_operands(region, address, operation):
    if region != 'Action' or address != 0x7DD4:
        return operation
    fields = {'0B': 'LinkedIndex', '0C': 'LinkFlags', '0F': 'Phase2OrTarget', '12': 'ClassCode', '18': 'ReuseByte'}
    for offset in ('06', '07', '08', '09', '0A', '0D', '0E', '10', '11', '13',
                   '14', '15', '16', '17', '20', '21', '22', '24', '25'):
        fields[offset] = KNOWN.get(int(offset, 16), ('Unknown' + offset,))[0]
    for offset, name in fields.items():
        operation = operation.replace('IX+#' + offset, 'IX + @FActionRecord.' + name)
    operation = operation.replace('SET 2, C', 'SET @ActionReuseConst.SpawnBlockBit, C')
    return operation.replace('(#EBDB)', '(@ActionRandomStreams.Stream3.LowWord)').replace(
        '(#EBDD)', '(@ActionRandomStreams.Stream3.FoldByte)')

from ActionObjectRecords import KNOWN
