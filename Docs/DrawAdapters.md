# Инициализируемые обёртки рисования

По исходным байтам и указателям FInterfaceItem найдены 23 обёртки
по шесть байтов, LD HL,nn и JP DrawCenteredItem. Это элементы 2..9,
14..18, 21..23, 28..30, 33, 35..37. Непосредственное слово в исходном
дисковом коде равно нулю. Состав определяется формой кода и
DrawHandler, смысловые переименования функций его не меняют.

## Фактическая инициализация

Исходный участок загрузчика #4257..#4275 перебирает таблицу #F0FD до
первого X=#80. C начинается с нуля, DE=#10 задаёт шаг записи.
Из смещений +12,+13 берётся DrawHandler. По DrawHandler+1 записывается C,
по DrawHandler+2 ноль. Затем C увеличивается, IX продвигается к следующей записи.

Этот цикл заполняет 46 обработчиков. Он изменяет операнд LD HL,nn,
а не поле +5 структуры FInterfaceItem. Поле +5 используется как TextIndex
в общих рисователях, его значения сохраняются во время инициализации.

Для 21 обёртки существуют привязки операндов DrawItemState.IndexNN
в Includes/Variables/Include.inc. Это привязки к существующим байтам кода,
не новые переменные и не выделенная память.

## Договор обёртки

В активном состоянии HL на входе игнорируется. Первое действие загружает индекс из изменяемого
операнда. Вторая инструкция передаёт управление хвостовым JP,
дополнительного адреса возврата не создаётся. До входа общего рисователя
остальные регистры кроме R, флаги и SP сохраняются.

Должна быть выбрана страница станционного кода в окне #C000.
В этом контексте цель #C2DF является [DrawCenteredItem](CenteredItem.md).
Та же числовая цель при другом банке не имеет этого договора.

При полном возврате HL содержит загруженный индекс, DE и BC восстановлены,
A=#C3, F соответствует текстовому выходу общего рисователя. Рабочими
остаются младший L' и AF'. H', DE', BC', IX, IY, I, IM и IFF сохраняются.
Остальные изменения bitmap, карты и текстового окна описаны в CenteredItem.md.

## Проверка

[CheckDrawAdapters.py](../Tools/Disasm/Research/CheckDrawAdapters.py)
восстанавливает настоящий перенос станционного кода из дисковых смещений
#05CE..#2237 по адресам #6322..#7F8B. Затем исполняет исходный цикл
загрузчика и проверяет изменяемые слова всех 46 обработчиков.

Для 23 обёрток проведены 11776 проверок входа в общий рисователь,
включая все 256 входных F и два произвольных прежних HL. Сверяются
переданный индекс, сохранение остальных регистров кроме R, флагов и SP.
Полный рисователь проверен отдельной моделью в CenteredItem.md.
Страница 0 является условием фикстуры, аппаратное переключение банков
и настоящий IRQ здесь не исполняются. Нативный запуск не подтверждён.
Отчёт [DrawAdapterVerification.json](../Tools/Disasm/Reports/DrawAdapterVerification.json).

## Включение и отключение по списку

[DisableDrawList](../Source/Station/DisableDrawList.asm), #9C59,
пишет RET #C9 в первый байт каждого обработчика списка.
[EnableDrawList](../Source/Station/EnableDrawList.asm), #9C68,
восстанавливает LD HL,nn #21. Слово индекса и следующие три байта JP не меняются.
Первые байты 21 установленных обёрток названы DrawItemState.OpcodeNN.

В отключённом состоянии обёртка исполняет один RET. Все регистры кроме R, включая первоначальный HL, сохраняются.
Флаги сохраняются. Общий рисователь не вызывается,
не требуется подготовка его окна. Включение восстанавливает конкретный
код LD HL,nn, произвольный прежний первый байт не сохраняется.

Список состоит из двухбайтовых FDrawListEntry.Handler. Проверяется только
старший байт указателя. Значение 1 завершает обход при любом младшем байте,
поэтому вся область указателей #0100..#01FF воспринимается как ограничитель.
Встроенного лимита 128 записей нет. Список должен достигать ограничителя,
цели должны быть доступны для записи и не перекрывать исполняемый обход,
его список или стек.

Оба обработчика возвращают HL на старший байт ограничителя,
E равен его младшему байту. D содержит старший байт последней цели,
при пустом списке сохраняет прежнее значение. BC сохраняется,
A=0,F=#42 OR входной Carry. Альтернативные и индексные регистры,
I и IFF сохраняются, стек сбалансирован.

[CheckDrawListPatches.py](../Tools/Disasm/Research/CheckDrawListPatches.py)
проверил 134192 случая, все младшие байты ограничителя и входные F
на пустом списке, длины 1..128, 256 и 512. Сравнивается точный набор
записанных адресов. Дополнительно CheckDrawAdapters.py исполняет оба
обработчика на списке настоящих обёрток и проверяет 11776 отключённых
вызовов с проверкой регистров кроме времени, затем восстановление LD HL.
Отчёт [DrawListPatchVerification.json](../Tools/Disasm/Reports/DrawListPatchVerification.json).

## Связанные исходники

| Вход | Процедура |
| --- | --- |
| #7A15 | [Station.DrawShipTradeConfirmButton](../Source/Station/DrawShipTradeConfirmButton.asm) |
| #7A55 | [Station.DrawSaleModeButton](../Source/Station/DrawSaleModeButton.asm) |
| #7A82 | [Station.DrawPurchaseModeButton](../Source/Station/DrawPurchaseModeButton.asm) |
| #7A9E | [Station.DrawHelpButton](../Source/Station/DrawHelpButton.asm) |
| #7AB4 | [Station.DrawGalaxyNewsButton](../Source/Station/DrawGalaxyNewsButton.asm) |
| #7B0B | [Station.DrawGalaxyMapButton](../Source/Station/DrawGalaxyMapButton.asm) |
| #7B25 | [Station.DrawEquipmentPurchase](../Source/Station/DrawEquipmentPurchase.asm) |
| #7B40 | [Station.DrawEquipmentSale](../Source/Station/DrawEquipmentSale.asm) |
| #7B51 | [Station.DrawFlightButton](../Source/Station/DrawFlightButton.asm) |
| #7BA8 | [Station.DrawStoredPointToggle](../Source/Station/DrawStoredPointToggle.asm) |
| #7C1E | [Station.DrawSecondaryPointToggle](../Source/Station/DrawSecondaryPointToggle.asm) |
| #7C7E | [Station.DrawClearRouteButton](../Source/Station/DrawClearRouteButton.asm) |
| #7CB6 | [Station.DrawStoredPointCycleButton](../Source/Station/DrawStoredPointCycleButton.asm) |
| #7CF8 | [Station.DrawContractButton](../Source/Station/DrawContractButton.asm) |
| #7D24 | [Station.DrawCurrentMapCenterButton](../Source/Station/DrawCurrentMapCenterButton.asm) |
| #7D53 | [Station.DrawRoutePositionButton](../Source/Station/DrawRoutePositionButton.asm) |
| #7D77 | [Station.DrawSellControl](../Source/Station/DrawSellControl.asm) |
| #7D99 | [Station.DrawContractPanelsButton](../Source/Station/DrawContractPanelsButton.asm) |
| #7DB5 | [Station.DrawTradePanelsButton](../Source/Station/DrawTradePanelsButton.asm) |
| #7DE1 | [Station.DrawEquipmentPanelsButton](../Source/Station/DrawEquipmentPanelsButton.asm) |
| #7E19 | [Station.DrawShipControl](../Source/Station/DrawShipControl.asm) |
| #7F11 | [Station.DrawLaunchButton](../Source/Station/DrawLaunchButton.asm) |
| #AA4F | [Station.DrawNewMissionOfferButton](../Source/Station/DrawNewMissionOfferButton.asm) |

## R и отсутствие собственных стековых записей

DisableDrawList и EnableDrawList выполняют 12 M1 на каждый
неограничивающий указатель и шесть M1 на конечное чтение, всего
12*N+6. Старший бит R сохраняется, младшие семь меняются по модулю
128. После RET SP увеличен на два, собственного PUSH нет.
RAM-записи ограничены первыми байтами указанных обёрток при
условиях отсутствия перекрытия списка, кода и стека.

[CheckDrawListPatches](../Tools/Disasm/Research/CheckDrawListPatches.py)
прошёл 134192 случая с добавленной проверкой R, прежним точным
набором записей и значениями опкодов. Исходные секторные байты
сверены с физическим TRD. Все совместные входные состояния
не перебраны, IRQ не исполнялись. GetItemFlags дополнительно
наследует два байта сохранённого BC и R из GetItemField,
хотя само поле Flags не читает.


## Точные входы обёрток и R

11776 активных и столько же отключённых входов проверяют все 256
начальных F и R, два прежних HL и ограниченные сочетания I, IM и IFF.
F и R меняются парой, их полное декартово произведение не перебрано.
Все итоговые регистры кроме времени сверены с ожидаемым контекстом,
память между входами не меняется. Активная проверка заканчивается
по C2DF перед общим рисователем, поэтому его вклад сюда не входит.

LD HL и JP дают 2 M1, не пишут RAM и оставляют SP исходным.
Отключённый RET даёт 1 M1, читает внешний возврат и увеличивает SP
на два без записи RAM. На каждом собственном шаге сверены полные
подготовленные байты и изменение R, его бит 7 сохраняется.
Bitmap, TextWindow, ItemIndex, DirtyCells, CellSpanSkip, растровые
и текстовые операнды, временный FCenteredItemFrame относятся к
общему рисователю. Из альтернативного HL меняется младший L',
H' сохраняется. Корректность всего рисунка и полный R рисователя
этот тест не доказывает, нативный игровой запуск не выполняется.

Уточнённые контракты специальных обёрток той же проверенной семьи
содержатся в [DrawFlightButton](../Source/Station/DrawFlightButton.asm),
[DrawContractButton](../Source/Station/DrawContractButton.asm),
[DrawStoredPointToggle](../Source/Station/DrawStoredPointToggle.asm) и
[DrawSecondaryPointToggle](../Source/Station/DrawSecondaryPointToggle.asm).
Их собственный вклад составляет 2 M1 в активном состоянии и 1 M1
при временном RET. Общий рисователь меняет L', сохраняя H',
использует FCenteredItemFrame и временные слова дочерних вызовов.
Обёртки до JP RAM не записывают, отключённый RET также RAM не пишет.

## Кнопка вылета

[DrawLaunchButton](../Source/Station/DrawLaunchButton.asm) связан с исходным Item08, его EventHandler указывает на [PrepareFlightTransition](../Source/Station/PrepareFlightTransition.asm). Поле TextIndex равно 09. Общий рисователь передаёт его в SkipLfRecords, который пропускает A+1 разделителей LF, поэтому выбирается запись «Вылет» с пояснением «Отстыковка от станции. Выход в открытый космос.» из [CenteredItemTexts](../Source/Station/Resources/CenteredItemTexts.bin). Связь проверена по фактическим байтам STATIONF.

Имя обёртки описывает исходное назначение записи. Сам LD HL читает изменяемый Index08, загрузчик записывает туда 8, дисковое слово первоначально равно нулю. Если операнд изменён, применяются общие условия DrawCenteredItem для нового индекса. Opcode08, Index08, исходный номер записи и физические адреса не переименованы и не перенесены.

## Кнопка интерактивной помощи

[DrawHelpButton](../Source/Station/DrawHelpButton.asm) соответствует исходному Item09. TextIndex=15 в шестнадцатеричной записи задаёт 22 прохода LF-поиска SkipLfRecords. Выбранная запись [CenteredItemTexts](../Source/Station/Resources/CenteredItemTexts.bin) начинается знаком «?» и поясняет открытие интерактивной помощи. EventHandler этой записи равен InstallHelpPanelsCallback.Entry по 7A88. Подпись и оба указателя проверены по байтам исходного STATIONF.

Opcode09 и Index09 сохраняют физические имена и адреса. Загрузчик записывает индекс 9, исходное дисковое слово равно нулю. Смысловое имя описывает начальную связь с элементом помощи, общий код по-прежнему использует изменяемый индекс и договор DrawCenteredItem.

## Кнопка галактических новостей

[DrawGalaxyNewsButton](../Source/Station/DrawGalaxyNewsButton.asm) соответствует исходному Item02. TextIndex=01 задаёт два LF-поиска SkipLfRecords и выбирает запись «Новости» с пояснением «Просмотр галактических новостей» в [CenteredItemTexts](../Source/Station/Resources/CenteredItemTexts.bin). EventHandler равен InstallGalaxyNewsCallback.Entry по 7AA4, DrawHandler по 7AB4. Подпись и оба указателя сверены с исходным STATIONF.

Загрузчик записывает в Index02 число 2. Дисковый операнд изначально нулевой, Opcode02 может временно заменяться на RET. Имя описывает исходное назначение записи, при другом подготовленном индексе действует общий договор DrawCenteredItem. Адреса и физические поля исходного элемента сохраняются.

## Кнопка галактической карты

[DrawGalaxyMapButton](../Source/Station/DrawGalaxyMapButton.asm) соответствует исходному Item03. TextIndex=02 задаёт три LF-поиска SkipLfRecords и выбирает запись «Карта» с пояснением «Просмотр галактической карты» в [CenteredItemTexts](../Source/Station/Resources/CenteredItemTexts.bin). EventHandler равен InstallMapPanelsCallback.Entry по 7ABA, DrawHandler по 7B0B. Подпись и оба указателя сверены с исходным STATIONF.

Загрузчик записывает в Index03 число 3, исходный дисковый операнд равен нулю. Opcode03 допускает временный RET. Смысловое имя относится к первоначальной записи кнопки, сам код передаёт изменяемый индекс общему DrawCenteredItem. Отдельное открытие панелей карты выполняется обработчиком действия, оно не приписывается двум инструкциям этой обёртки.

## Кнопка открытия панелей контракта

[DrawContractPanelsButton](../Source/Station/DrawContractPanelsButton.asm) соответствует исходному Item04. TextIndex=03 задаёт четыре LF-поиска SkipLfRecords и выбирает подпись «Контракт» в [CenteredItemTexts](../Source/Station/Resources/CenteredItemTexts.bin). Пояснение этой записи говорит о просмотре предложенных и уже выбранных торговых контрактов. EventHandler по 7D7D равен HandleContractsControl.Entry, DrawHandler по 7D99. Подпись и оба указателя сверены с байтами исходного STATIONF.

Двухинструкционная обёртка рисует запись с изменяемым Index04. Начальное назначение индекса 4 задаёт загрузчик, а подготовку открытия панелей выполняет обработчик действия. Opcode04, Index04, исходное нулевое слово и физический порядок записей сохраняются.

## Кнопка открытия товарных панелей

[DrawTradePanelsButton](../Source/Station/DrawTradePanelsButton.asm) соответствует исходному Item05. TextIndex=04 задаёт пять LF-поисков SkipLfRecords и выбирает подпись «Товар» в [CenteredItemTexts](../Source/Station/Resources/CenteredItemTexts.bin). Подсказка описывает покупку и продажу товаров. EventHandler по 7D9F равен HandleTradeControl.Entry, DrawHandler по 7DB5. Подпись и оба указателя сверены с байтами исходного STATIONF.

Загрузчик записывает в Index05 число 5, исходное дисковое слово равно нулю. Opcode05 допускает временный RET. Рисование использует общий DrawCenteredItem, подготовку открытия панелей выполняет обработчик действия. Смысловое имя связано с исходной записью, изменяемый операнд и адреса сохраняются.

## Кнопка панелей оснащения

[DrawEquipmentPanelsButton](../Source/Station/DrawEquipmentPanelsButton.asm) соответствует исходному Item06. TextIndex=05 задаёт шесть LF-поисков SkipLfRecords. Выбранная запись [CenteredItemTexts](../Source/Station/Resources/CenteredItemTexts.bin) начинается двумя CR-строками «Оснащение» и «корабля», её подсказка описывает покупку и продажу оснащения. EventHandler по 7DBB равен HandleEquipmentControl.Entry, DrawHandler по 7DE1. Подпись и оба указателя сверены с байтами исходного STATIONF.

Загрузчик записывает в Index06 число 6, исходное дисковое слово равно нулю. Opcode06 допускает временный RET. Рисование выполняет общий DrawCenteredItem, подготовку открытия панелей выполняет обработчик действия. Смысловое имя относится к исходной записи, изменяемый индекс и физическое размещение сохраняются.

## Кнопка стирания маршрута

[DrawClearRouteButton](../Source/Station/DrawClearRouteButton.asm) соответствует исходному Item14. TextIndex=#10 задаёт 17 LF-поисков SkipLfRecords и выбирает CR-строки «Стереть» и «маршрут» в [CenteredItemTexts](../Source/Station/Resources/CenteredItemTexts.bin). Подсказка сообщает о полном стирании маршрута. EventHandler по 7C5A равен HandleSecondaryClear.Entry, DrawHandler по 7C7E. Подпись и указатели сверены с исходным STATIONF.

Обработчик действия сохраняет ClearSecondaryMapPoints.Entry в NextCallback перед общим выбором активации. [Очистка списка B](StoredPointEdits.md) исполняется отложенно. Сама обёртка рисует запись через DrawCenteredItem и не очищает маршрут. Загрузчик записывает 14 в Index14, исходное слово нулевое, Opcode14 допускает временный RET. Изменяемый индекс и все физические адреса сохраняются.

## Кнопка перебора звёзд памяти

[DrawStoredPointCycleButton](../Source/Station/DrawStoredPointCycleButton.asm) соответствует исходному Item15. TextIndex=#11 задаёт 18 LF-поисков SkipLfRecords и выбирает CR-строки «Листать» и «звезды» в [CenteredItemTexts](../Source/Station/Resources/CenteredItemTexts.bin). Подсказка описывает переход к следующей звезде в памяти. EventHandler по 7C84 равен HandleStoredPointCycle.Entry, DrawHandler по 7CB6. Подпись и указатели сверены с исходным STATIONF.

HandleStoredPointCycle подготавливает отложенный выбор точки A, [операция перебора](StoredPointEdits.md) выполняется отдельным callback. Обёртка передаёт Index15 общему DrawCenteredItem и рисует элемент. Загрузчик записывает индекс 15, исходный операнд нулевой, Opcode15 может содержать временный RET. Индекс, адреса и порядок физических данных сохраняются.

## Кнопка позиции маршрута

[DrawRoutePositionButton](../Source/Station/DrawRoutePositionButton.asm) соответствует исходному Item16. TextIndex=#12 задаёт 19 LF-поисков SkipLfRecords и выбирает подпись «Позиция» в [CenteredItemTexts](../Source/Station/Resources/CenteredItemTexts.bin). Подсказка описывает перенос точки создания маршрута на текущую звезду при её наличии на линии маршрута. EventHandler по 7D2A равен HandleSecondaryCursor.Entry, DrawHandler по 7D53. Текст и указатели сверены с исходным STATIONF.

Обработчик подготавливает SelectSecondaryListCursor.Entry в NextCallback, [выбор курсора B](StoredPointEdits.md) выполняется отдельной операцией. Обёртка рисует запись через DrawCenteredItem с изменяемым Index16. Загрузчик записывает 16, исходное слово нулевое, Opcode16 допускает временный RET. Адреса и физические поля сохраняются.

## Кнопка центрирования по текущей звезде

[DrawCurrentMapCenterButton](../Source/Station/DrawCurrentMapCenterButton.asm) соответствует исходному Item17. TextIndex=#13 задаёт 20 LF-поисков SkipLfRecords и выбирает подпись «Центр» в [CenteredItemTexts](../Source/Station/Resources/CenteredItemTexts.bin). Подсказка описывает центрирование карты относительно звезды нахождения. EventHandler по 7CFE равен HandleCurrentMapCenter.Entry, DrawHandler по 7D24. Текст и указатели сверены с исходным STATIONF.

[Обработчик действия](StoredPointEdits.md) подготавливает отложенное центрирование текущего ключа. Обёртка выполняет рисование через DrawCenteredItem с изменяемым Index17. Загрузчик записывает индекс 17, исходное дисковое слово нулевое, Opcode17 допускает временный RET. Адреса и физический порядок данных сохраняются.

## Кнопка подтверждения сделки с моделью

[DrawShipTradeConfirmButton](../Source/Station/DrawShipTradeConfirmButton.asm) соответствует исходному Item30. TextIndex=#16 задаёт 23 LF-поиска SkipLfRecords и выбирает подпись «Сделка» в [CenteredItemTexts](../Source/Station/Resources/CenteredItemTexts.bin). EventHandler по 79BD равен InstallShipTradeCallback.Entry, DrawHandler по 7A15. Текст и указатели сверены с исходным STATIONF.

InstallShipTradeCallback сохраняет ConfirmShipModelTrade.Entry в NextCallback. [Подтверждение выбранной модели](ShipTrade.md) исполняет отдельный обработчик. Обёртка рисует запись через DrawCenteredItem с изменяемым Index30. Загрузчик записывает 30, исходный операнд нулевой, Opcode30 может временно содержать RET. Физические адреса и порядок записей сохраняются.

## Кнопка нового предложения миссии

[DrawNewMissionOfferButton](../Source/Station/DrawNewMissionOfferButton.asm) соответствует исходному Item33. TextIndex=06 задаёт семь LF-поисков SkipLfRecords и выбирает CR-строки «Новая» и «миссия» в [CenteredItemTexts](../Source/Station/Resources/CenteredItemTexts.bin). EventHandler по AA33 равен InstallMissionOfferCallback.Entry, DrawHandler по AA4F. Текст и указатели сверены с исходным STATIONF.

InstallMissionOfferCallback подготавливает RefreshMissionOfferPanels.Entry в NextCallback. [Обновление предложения и связанных панелей](MissionPanelActions.md) выполняет отдельный обработчик. Обёртка рисует элемент через DrawCenteredItem с изменяемым Index33. Загрузчик записывает 33, исходное слово нулевое, Opcode33 допускает временный RET. Принятие действующей миссии относится к ProcessMissionAction, адреса и физические поля этой кнопки сохраняются.
