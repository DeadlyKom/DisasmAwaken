"""Договор фазового обновления тела, панели и списка широких векторов."""
WIDE_MOTION_OPERANDS = {
    0x688A: 'ControlsParameterTablesState.SeedIndex',
    0x68D4: 'ActionBodyMotionState.WideStepX',
    0x68FC: 'ActionBodyMotionState.WideStepY',
    0x6924: 'ActionBodyMotionState.WideStepDepth',
}
FUNCTIONS = {0x6780: ('UpdateBodyMotion', 'Фазовое обновление рабочего вектора, запросов панели и широких целей')}
LOCAL = {
    0x679B: 'SubtractMotion', 0x67AC: 'SubtractX', 0x67CA: 'SubtractY', 0x67E8: 'SubtractDepth',
    0x6806: 'SaveMidX', 0x6811: 'CompareMidY', 0x6815: 'ReadMidDepth', 0x681F: 'CompareDepth',
    0x6823: 'ScaleGauge', 0x682E: 'SaveGauge', 0x6857: 'RequestGauge',
    0x685F: 'ClearGauge', 0x686C: 'CheckBias', 0x6879: 'SaveBias', 0x687C: 'CheckMode',
    0x688A: 'MoveWideList', 0x689F: 'StoreStepX', 0x68B2: 'StoreStepY', 0x68C5: 'StoreStepDepth',
    0x68CD: 'MoveWideRecord', 0x68DF: 'MoveWideX', 0x6907: 'MoveWideY', 0x692F: 'MoveWideDepth',
    0x6962: 'SaveWideGauge', 0x696B: 'ClearWideGauge', 0x6978: 'CompareIndex',
}
LABELS = {('Action', address): name for address, name in LOCAL.items()}
RENAMES = {'Action.Unknown6780.Entry': 'Action.UpdateBodyMotion.Entry'}
RENAMES.update({f'Action.Unknown6780.Point{address:04X}': 'Action.UpdateBodyMotion.' + name
                for address, name in LOCAL.items()})
CONTRACTS = {('Action', 0x6780): (
    ['PhaseWord и FirstMode задают фазу обработки тела, активные слова смещения и рабочий вектор доступны',
     'SeedIndex задаёт число широких записей, для всех указанных записей доступна RAM',
     'выбран банк 0, стек доступен для генератора и поиска, IRQ не вмешиваются'],
    ['чётная фаза пропускает обработку тела, нечётная выбирает обработку по FirstMode',
     'последовательное вычитание может частично изменить вектор до перехода на TransitionBodyMode',
     'после оценки вектора изменяются запросы панели и порог либо счётчик, по достигнутому пути',
     'MoveWideList смещает широкие записи и обновляет вторую пару операндов индикатора'],
    ['HL, DE, BC, AF, HL\', DE\', BC\', AF\', IY, R, фазовые операнды, векторы и 12*N байтов от ActionWideVectors.Vector00 при N=SeedIndex>0, панель, состояние потока и временные слова стека'],
    ['формулы и граничные проверки всех участков приведены в документации',
     'от MoveWideList до #6950 при N>0 выполняется 46+Z+N*(85+S) выборок M1, Z число нулевых частных до замены, S число отрицательных шагов',
     'при N=0 MoveWideList возвращает AF=#0044 за три M1, остальные общие регистры сохраняются, SP увеличивается на два',
     'сквозной вход проверен при нулевом широком списке, хвост широкого списка отдельно при длине от нуля до шести',
     'широкий цикл не ограничивает N шестью, при счётчике 128 в подготовленном станционном контексте ShipIndex меняется 06 на 05, SkimmerIndex сохраняет FF',
     'Проверка [исходные индексы и широкий счётчик](../../Docs/ActionTransferredPlayerFields.md#счётчик-128-с-подготовленным-станционным-контекстом)',
     'при сохранённом счётчике 128 в семи последовательных кадрах модели ShipIndex проходит от 06 до FF, заём последнего шага меняет SkimmerIndex с FF на FE',
     'Проверка [последовательные кадры и заём](../../Docs/ActionTransferredPlayerFields.md#семь-последовательных-кадров-и-заём-в-индекс-скиммера)'],
)}
NOTES = {
    0x6780: 'Расчёт очередной фазы из изменяемого слова.',
    0x679B: 'Вычитание знакового смещения из первой 24-битной компоненты.',
    0x67B9: 'Вычитание смещения из второй компоненты.',
    0x67D7: 'Вычитание смещения из третьей компоненты.',
    0x67F5: 'Оценка свёрнутых старших байтов для выбора ветки панели.',
    0x67FC: 'Расчёт трёх модулей средних байтов и их максимума.',
    0x6823: 'Преобразование максимума в значение четвёртой шкалы.',
    0x6836: 'Проверка блокировки пополнения счётчика.',
    0x683B: 'Вращение фазы пополнения и проверка её младшего бита.',
    0x6844: 'Выбор байта и проверка кандидата счётчика относительно лимита.',
    0x685F: 'Сброс значения четвёртой шкалы с запросом перерисовки.',
    0x686C: 'Проверка порога пересчёта SpawnLowLimit.',
    0x6873: 'Расчёт нового SpawnLowLimit с изменяемой базой SpawnBiasBase и насыщением FF.',
    0x687C: 'Проверка необходимости смены режима тела.',
    0x688A: 'Проверка длины списка широких векторов.',
    0x688F: 'Расчёт шага X как знаковой четверти с заменой нуля единицей.',
    0x68A2: 'Расчёт шага Y по тому же правилу.',
    0x68B5: 'Расчёт шага глубины по тому же правилу.',
    0x68CD: 'Смещение всех трёх знаковых 32-битных компонент записи.',
    0x6950: 'Поиск близкого вектора после смещения списка.',
    0x6953: 'проверка, что все три компоненты первой допущенной записи лежат от -65536 до 65535',
    0x6957: 'расчёт уровня из младшего байта свёрнутого среднего слова третьей компоненты, все старшие байты равны нулю',
}
BRANCHES = {
    0x678A: 'исходная фаза чётная, обработать только широкий список',
    0x6796: 'режим 1 ожидает случайного слова',
    0x6799: 'режим 2 требует предварительного уменьшения старших слов',
    0x67A9: 'смещение X неотрицательно и его знаковое расширение равно нулю',
    0x67B3: 'первая компонента переполнилась после записи младшего слова',
    0x67C7: 'смещение Y неотрицательно и его знаковое расширение равно нулю',
    0x67D1: 'вторая компонента переполнилась после записи младшего слова',
    0x67E5: 'смещение глубины неотрицательно и его знаковое расширение равно нулю',
    0x67EF: 'третья компонента переполнилась после записи младшего слова',
    0x67FA: 'максимум свёрнутых старших байтов ненулевой',
    0x6802: 'первая компонента неотрицательна',
    0x680D: 'вторая компонента неотрицательна',
    0x6812: 'модуль среднего байта Y меньше текущего максимума',
    0x681B: 'третья компонента неотрицательна',
    0x6820: 'модуль среднего байта глубины меньше текущего максимума',
    0x682A: 'значение шкалы меньше #2F',
    0x6841: 'прежний младший бит фазы пополнения равен нулю',
    0x6850: 'кандидат счётчика превышает лимит',
    0x6863: 'прежнее значение четвёртой шкалы равно нулю',
    0x686F: 'максимум ниже #1C и пересчитывать порог не нужно',
    0x6875: 'сумма порога с поправкой помещается в байт',
    0x687F: 'максимум ниже #40',
    0x6887: 'режим отличается от 2 и максимум требует перехода',
    0x689C: 'первый шаг уже ненулевой',
    0x68AF: 'второй шаг уже ненулевой',
    0x68C2: 'третий шаг уже ненулевой',
    0x68DC: 'шаг X неотрицателен',
    0x6904: 'шаг Y неотрицателен',
    0x692C: 'шаг глубины неотрицателен',
    0x694D: 'остались записи для смещения',
    0x6955: 'поиск вернул ненулевой байт L',
    0x695E: 'значение индикатора меньше #2F',
    0x696F: 'прежнее значение индикатора равно нулю',
}
COMMENTS = {address: ([note], None) for address, note in NOTES.items()}
COMMENTS.update({address: ([], 'переход, если ' + condition) for address, condition in BRANCHES.items()})
COMMENTS.update({0x683A: ([], 'выход, если байт блокировки равен #FF'),
                 0x688D: ([], 'выход, если широкий список пуст')})


def name_operands(region, address, operation):
    if region != 'Action' or address != 0x6780:
        return operation
    operation = operation.replace('IY+#', 'IY + #')
    aliases = {
        '6682': 'ActionPanelGaugesState.Temperature', '667D': 'ActionPanelGaugesState.FourthRequest',
        '6693': 'ActionPanelGaugesState.PlanetProximity', '668E': 'ActionPanelGaugesState.FifthRequest',
        '9BD2': 'ActionFlightTonnage.Value.Used',
        '6781': 'ActionBodyMotionState.PhaseWord', '9B81': 'ActionGlyphIndicatorState.Control.FirstMode',
        '68D5': 'ActionBodyMotionState.WideStepX', '68FD': 'ActionBodyMotionState.WideStepY',
        '6925': 'ActionBodyMotionState.WideStepDepth', '7B6B': 'ActionApplyParametersState.SpawnLowLimit',
        'E5B3': 'ActionScaledVectorState.Component0', 'E5D2': 'ActionScaledVectorState.Component1',
        'E5ED': 'ActionScaledVectorState.Component2',
    }
    for index in range(3):
        base = 0x9B6F + 3 * index
        for offset, field in ((0, 'LowWord'), (1, 'LowWord + 1'), (2, 'High')):
            aliases[f'{base + offset:04X}'] = f'ActionStarPosition.Value.Component{index}.{field}'
        for byte in range(4):
            operation = operation.replace(f'(IY + #{index * 4 + byte:02X})',
                                          f'(IY + @FActionWideVector.Component{index}.Byte{byte})')
    for operand, alias in aliases.items():
        operation = operation.replace(f'(#{operand})', f'(@{alias})')
    return operation.replace('LD IY, #9B27', 'LD IY, @ActionWideVectors.Vector00')
