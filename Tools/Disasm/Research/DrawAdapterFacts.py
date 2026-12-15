"""Подтверждённые двухинструкционные обёртки DrawCenteredItem с изменяемым индексом."""

ENTRIES = (
    (30, 0x7A15),
    (28, 0x7A55),
    (29, 0x7A82),
    (9, 0x7A9E),
    (2, 0x7AB4),
    (3, 0x7B0B),
    (37, 0x7B25),
    (36, 0x7B40),
    (21, 0x7B51),
    (14, 0x7C7E),
    (15, 0x7CB6),
    (18, 0x7CF8),
    (17, 0x7D24),
    (16, 0x7D53),
    (35, 0x7D77),
    (4, 0x7D99),
    (5, 0x7DB5),
    (6, 0x7DE1),
    (7, 0x7E19),
    (8, 0x7F11),
    (33, 0xAA4F),
)

FUNCTIONS = {}
CONTRACTS = {}
COMMENTS = {}
DOCUMENTS = {}
for index, address in ENTRIES:
    name = f"DrawItem{index:02d}"
    FUNCTIONS[address] = (name, f"Обёртка рисования элемента {index} через изменяемый индекс и DrawCenteredItem")
    CONTRACTS['Station', address] = (
        [f"DrawItemState.Index{index:02d} содержит актуальный индекс, исходный загрузчик записывает {index}",
         f"DrawItemState.Opcode{index:02d} равен #21 для работы либо #C9 для отключения",
         "при активном коде в окне #C000 выбрана страница станционного кода, действует полный договор DrawCenteredItem",
         "на CPU-стеке находится адрес возврата вызывающей стороны"],
        [f"при активном коде HL - индекс из DrawItemState.Index{index:02d}, DE и BC сохранены",
         "при активном коде AF - A=#C3, F от последнего текстового прохода общего рисователя",
         "при отключённом коде обычный RET сохраняет регистры кроме R и флаги, включая исходный HL",
         "bitmap, карта владельцев, текстовое окно и рабочие регистры определяются DrawCenteredItem",
         "до хвостового входа SP исходный, после обычного RET рисователя либо отключённого Entry SP входному+2"],
        ["HL, AF, L', AF', R",
         "при активном коде bitmap, TextWindow, ItemIndex, DirtyCells, CellSpanSkip, операнды текста и растра",
         "временные слова CPU-стека FCenteredItemFrame и дочерних процедур, сама обёртка до JP RAM не пишет",
         "при отключённом Entry меняется только R, RAM не записывается"],
        ["до перехода в общий рисователь сама обёртка меняет HL и R, флаги и стек не изменяет",
         "непосредственное слово LD HL первоначально равно нулю в дисковом образе, это изменяемый код",
         "DisableDrawList пишет в первый байт RET, EnableDrawList восстанавливает именно LD HL, nn без изменения слова индекса",
         "индекс записывается исходным циклом #4257..#4275 по DrawHandler+1, поле TextIndex записи не меняется",
         "JP передаёт исходный адрес возврата общему рисователю, дополнительного CALL здесь нет",
         "собственные LD HL и JP дают 2 M1, отключённый RET даёт 1 M1, вклад рисователя считается отдельно",
         "H', DE', BC', IX, IY, I, IM и IFF сохраняются по договору DrawCenteredItem"])
    COMMENTS[address] = ([f"активный Opcode{index:02d} читает индекс Index{index:02d}, временный RET отключает весь обработчик"], None)
    DOCUMENTS['Station', address] = ('DrawAdapters', 'инициализируемая обёртка рисования')


# Подпись исходного Item08 проверена в CenteredItemTexts, индекс остаётся изменяемым.
FUNCTIONS[0x7F11]=('DrawLaunchButton','Рисование кнопки вылета через изменяемый индекс и DrawCenteredItem')
CONTRACTS['Station',0x7F11][3].append('исходная запись Item08 с TextIndex=09 выбирает подпись Вылет, сама обёртка читает изменяемый Index08, а не константу 8')


# Подпись и обработчик исходного Item09 относятся к интерактивной помощи.
FUNCTIONS[0x7A9E]=('DrawHelpButton','Рисование кнопки интерактивной помощи через изменяемый индекс и DrawCenteredItem')
CONTRACTS['Station',0x7A9E][3].append('исходная запись Item09 с TextIndex=15 выбирает знак вопроса и пояснение интерактивной помощи, Index09 остаётся изменяемым')


# Исходный Item02 выбирает галактические новости по подписи и обработчику.
FUNCTIONS[0x7AB4]=('DrawGalaxyNewsButton','Рисование кнопки галактических новостей через изменяемый индекс и DrawCenteredItem')
CONTRACTS['Station',0x7AB4][3].append('исходная запись Item02 с TextIndex=01 выбирает подпись Новости, обработчик InstallGalaxyNewsCallback, Index02 остаётся изменяемым')


# Исходный Item03 выбирает галактическую карту по подписи и обработчику.
FUNCTIONS[0x7B0B]=('DrawGalaxyMapButton','Рисование кнопки галактической карты через изменяемый индекс и DrawCenteredItem')
CONTRACTS['Station',0x7B0B][3].append('исходная запись Item03 с TextIndex=02 выбирает подпись Карта, обработчик InstallMapPanelsCallback, Index03 остаётся изменяемым')


# Исходный Item04 открывает панели контракта через HandleContractsControl.
FUNCTIONS[0x7D99]=('DrawContractPanelsButton','Рисование кнопки открытия панелей контракта через изменяемый индекс и DrawCenteredItem')
CONTRACTS['Station',0x7D99][3].append('исходная запись Item04 с TextIndex=03 выбирает подпись Контракт и HandleContractsControl, Index04 остаётся изменяемым')


# Исходный Item05 выбирает товарные панели через HandleTradeControl.
FUNCTIONS[0x7DB5]=('DrawTradePanelsButton','Рисование кнопки открытия товарных панелей через изменяемый индекс и DrawCenteredItem')
CONTRACTS['Station',0x7DB5][3].append('исходная запись Item05 с TextIndex=04 выбирает подпись Товар и HandleTradeControl, Index05 остаётся изменяемым')


# Исходный Item06 выбирает панели оснащения через HandleEquipmentControl.
FUNCTIONS[0x7DE1]=('DrawEquipmentPanelsButton','Рисование кнопки оснащения корабля через изменяемый индекс и DrawCenteredItem')
CONTRACTS['Station',0x7DE1][3].append('исходная запись Item06 с TextIndex=05 выбирает подпись Оснащение корабля и HandleEquipmentControl, Index06 остаётся изменяемым')


# Исходный Item14 имеет подпись стирания маршрута и обработчик очистки B.
FUNCTIONS[0x7C7E]=('DrawClearRouteButton','Рисование кнопки стирания маршрута через изменяемый индекс и DrawCenteredItem')
CONTRACTS['Station',0x7C7E][3].append('исходная запись Item14 с TextIndex=#10 выбирает Стереть маршрут, HandleSecondaryClear готовит очистку B, Index14 остаётся изменяемым')


# Исходный Item15 перебирает сохранённые точки A через HandleStoredPointCycle.
FUNCTIONS[0x7CB6]=('DrawStoredPointCycleButton','Рисование кнопки перебора звёзд памяти через изменяемый индекс и DrawCenteredItem')
CONTRACTS['Station',0x7CB6][3].append('исходная запись Item15 с TextIndex=#11 выбирает Листать звезды, HandleStoredPointCycle готовит цикл выбора A, Index15 изменяемый')


# Исходный Item16 связывает позицию маршрута с выбором курсора списка B.
FUNCTIONS[0x7D53]=('DrawRoutePositionButton','Рисование кнопки позиции маршрута через изменяемый индекс и DrawCenteredItem')
CONTRACTS['Station',0x7D53][3].append('исходная запись Item16 с TextIndex=#12 выбирает Позиция, HandleSecondaryCursor готовит выбор курсора B, Index16 изменяемый')


# Исходный Item17 связывает подпись Центр с HandleCurrentMapCenter.
FUNCTIONS[0x7D24]=('DrawCurrentMapCenterButton','Рисование кнопки центрирования карты по текущей звезде через изменяемый индекс и DrawCenteredItem')
CONTRACTS['Station',0x7D24][3].append('исходная запись Item17 с TextIndex=#13 выбирает Центр, HandleCurrentMapCenter готовит центрирование текущего ключа, Index17 изменяемый')


# Исходный Item30 подтверждает сделку с выбранной моделью через отложенный callback.
FUNCTIONS[0x7A15]=('DrawShipTradeConfirmButton','Рисование кнопки подтверждения сделки с моделью через изменяемый индекс и DrawCenteredItem')
CONTRACTS['Station',0x7A15][3].append('исходная запись Item30 с TextIndex=#16 выбирает Сделка, InstallShipTradeCallback готовит ConfirmShipModelTrade, Index30 изменяемый')


# Исходный Item33 обновляет предложение миссии через отложенный callback.
FUNCTIONS[0xAA4F]=('DrawNewMissionOfferButton','Рисование кнопки нового предложения миссии через изменяемый индекс и DrawCenteredItem')
CONTRACTS['Station',0xAA4F][3].append('исходная запись Item33 с TextIndex=06 выбирает Новая миссия, InstallMissionOfferCallback готовит RefreshMissionOfferPanels, Index33 изменяемый')


def name_operands(region, address, operation):
    if region == 'Station' and address in FUNCTIONS:
        return operation.replace('JP #C2DF', 'JP @Station.DrawCenteredItem.Entry')
    return operation
