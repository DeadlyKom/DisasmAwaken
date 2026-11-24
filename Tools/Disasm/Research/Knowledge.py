"""Ручная разметка подтверждённых механизмов, не участвует в сборке."""

# Принятая классификация использования хранится отдельно от доказательства достижимости.
FUNCTION_USAGE = {
    ('Controls', 0xD227): {
        'status': 'unused_in_current_version',
        'basis': 'user_accepted_classification_after_reference_search',
        'reason': 'в исследованном графе текущей версии вход не используется, алгоритм и исходные байты сохранены',
        'reference_report': 'Tools/Disasm/Reports/BodyPrimaryReferencesInspection.json',
        'contract_scope': 'standalone_entry_and_shared_large_circle_tail',
        'global_unreachability_proved': False,
        'native_execution_proved': False,
    },
    ('Controls', 0xDADE): {
        'status': 'unused_in_current_version',
        'basis': 'user_classification',
        'reason': 'штатный вызов не найден, по указанию пользователя блок помечен как неиспользуемый',
        'reference_report': 'Tools/Disasm/Reports/ControlsTemporaryModuleReferenceAudit.json',
        'global_unreachability_proved': False,
        'contract_scope': 'direct_entry_prefix_and_hypothetical_relocated_algorithm',
        'direct_entry_prefix_end': 0xDAEB,
        'direct_entry_prefix_bytes': 13,
        'relocated_execution_proof_is_fixture': True,
        'current_full_module_native_execution_proved': False,
        'current_temporary_payload_interface_proved': False,
    },
    ('Station', 0x63AA): {
        'status': 'unused_in_current_version',
        'basis': 'user_accepted_classification_after_reference_search',
        'reason': 'вход не используется в исследованном графе текущей станции, двухсловный контракт и исходные байты сохранены',
        'reference_report': 'Tools/Disasm/Reports/StopMusicVerification.json',
        'contract_scope': 'standalone_exit_with_explicit_two_word_input_frame',
        'global_unreachability_proved': False,
        'stack_word_origin_proved': False,
        'stack_word_output_role_proved': True,
    },
}

# Отсоединённая группа имеет внутренние переходы, но не имеет внешних входов в исследованном графе вступления.
FUNCTION_USAGE.update({('IntroUnpack', address): {
    'status': 'unused_in_current_version',
    'basis': 'user_accepted_classification_after_reference_search',
    'reason': 'отсоединённая группа не используется установленными путями вступления, внутренние переходы и алгоритмы сохранены',
    'reference_report': 'Tools/Disasm/Reports/IntroDetachedTailVerification.json',
    'usage_group': 'relocated_intro_screen_tail',
    'contract_scope': 'conditional_standalone_entry_and_internal_group_transfers',
    'global_unreachability_proved': False,
    'current_native_use_proved': False,
} for address in (0x7494,0x7497,0x74CD,0x74D8,0x74E4,0x74EC)})

# Имя файла и описание задаются по исходному коду, неизвестное не переименовывается в гипотезу.
FUNCTIONS = {
    "Map": {
        0xE57E: ("PreviousRasterRow", "Переход на предыдущую строку Spectrum с проверкой верхней границы и нелокальным завершением растрового вызова"),
        0xE5AC: ("NextRasterRow", "Переход на следующую строку Spectrum с проверкой нижней границы и нелокальным завершением растрового вызова"),
        0xE666: ("ResetRasterDown", "Сброс альтернативного состояния растрового обхода и выбор движения вниз"),
        0xE674: ("ResetRasterUp", "Сброс альтернативного состояния растрового обхода и выбор движения вверх"),
        0xE65D: ("LookupSquare", "Чтение квадрата A из двух раздельных страниц младших и старших байтов с сохранением Carry"),
        0xE554: ("SqrtSquareDiff", "Поразрядный целочисленный корень из 16-битной разности D в квадрате, A в квадрате и входного Carry"),
    },
    "Basic": {
        0x5D41: ("ReadIntroSectors", "Чтение 44 физических секторов через TR-DOS с возвратом на #6500"),
    },
    "Intro": {
        0x661E: ("DrawFinalTextureFrame", "Настройка смещения и параметров последнего текстурного эффекта вступления"),
        0x6638: ("BuildAlternatingTexture", "Построение текстуры с чередованием исходного байта и байта, уменьшенного в четыре раза, копия в банк 6"),
        0x66A3: ("DrawScrolledTexture", "Обновление двух смещений modulo 64, выбор строки текстуры и вывод двух половин кадра"),
        0x66E2: ("SampleTextureRows", "Выборка 16 строк текстуры через генерируемый обработчик в #7E00 и временный SP"),
        0x66F3: ("NextSampledRow", "Продолжение генерируемого обработчика, переход к следующей строке и восстановление SP"),
        0x66FB: ("InitializeScrolledTexture", "Создание 64 развёрнутых выборок по шаблону #6722, подготовка текстуры и экранной раскладки"),
        0x6729: ("ExpandTextureRows", "Добавление IXL к 4096 байтам банка 4 и четырёхкратное повторение каждой 64-байтовой строки"),
        0x6757: ("CopyTextureToBank", "Копирование #4000 байт из #8000 в окно текущего банка #C000"),
        0x6763: ("BuildTextureLookup", "Построение двухбайтовой таблицы выборок по координатам из #6400 и заполнение её пропусков"),
        0x67F1: ("PresentInterlacedFrame", "Чередование двух раскладок, синхронизация с кадром и перенос данных текстуры в экран"),
        0x6827: ("ScatterTextureToScreen", "Копирование 38 строк по 32 байта, адреса источников берутся из временного стека"),
        0x68A4: ("RunAttributeWriter", "Выполнение 32 генерируемых пар POP HL и LD (nn),HL с восстановлением SP"),
        0x692D: ("BuildAttributeWriter", "Создание развёрнутого писателя, таблицы выборок и двух таблиц экранных атрибутов"),
        0x6964: ("CombineAttributeNibbles", "Объединение восьми младших полубайтов HL с восемью старшими полубайтами BC в 64 атрибута DE"),
        0x6983: ("PresentAttributes", "Ожидание кадра, выбор таблицы #60C0 либо #61C0 и вызов генерируемого писателя"),
        0x69A3: ("BuildPairedPointers", "Запись A пар одинаковых указателей в соседние страницы с шагом BC по значению"),
        0x6AC1: ("InitializeColumnEffect", "Создание обработчика #D000, таблиц выбора столбцов и суммированной текстуры для эффекта"),
        0x6B93: ("DrawLookupTextureFrame", "Ожидание кадра, обновление масштаба и фаз перед формированием текстурного кадра"),
        0x6B9C: ("RenderLookupTexture", "Подготовка табличных фаз, исполнение #9900 и перенос результата через генерируемый код #A800"),
        0x6BBC: ("PresentLookupTexture", "Восстановление SP после #A800, две серии выборок и общий вывод кадра"),
        0x6BE3: ("RunTextureSampler", "Запуск развёрнутого обработчика #9100 со стеком указателей источников"),
        0x6BED: ("NextTextureSampleRow", "Продолжение после #9100, следующий столбец BC и строка источников до восстановления SP"),
        0x6BF6: ("AdvanceTexturePhases", "Обновление трёх фаз и четвёртого смещения по таблице #6400 в операндах текстурного обработчика"),
        0x6C21: ("AdvanceTextureScale", "Начальное нарастание масштаба и последующий циклический выбор из таблицы #6C62"),
        0x6C53: ("SelectTexturePointerRow", "Выбор строки #F000 + 16*A для генерируемого переноса #A800"),
        0x6C9C: ("InitializeLookupEffect", "Создание трёх развёрнутых обработчиков, фазовых таблиц и строк значений выборки"),
        0x6D6A: ("BuildPhaseTable", "Выборки исходной страницы с шагом C и делением на четыре до конца страницы приёмника"),
        0x6500: ("InitializeIntro", "Перенос завершающего загрузчика, вывод экрана и создание таблиц вступления"),
        0x65B7: ("LoadStation", "Переносимая завершающая стадия, поиск STATIONF.C и чтение #C0 секторов"),
        0x69B6: ("BuildScreenTables", "Построение таблиц адресов экранных строк и зеркальной половины таблицы"),
        0x69FE: ("WriteJump", "Создание JP nn с адресом из DE, HL указывает старший байт операнда"),
        0x6A05: ("WriteIndexJump", "Создание инструкции JP (IX) в генерируемом коде"),
        0x6A0B: ("SelectIntroPage", "Выбор страницы 1 с записью #11 в порт #7FFD"),
        0x6A0D: ("SelectMemoryPage", "Запись A в порт #7FFD, BC получает номер порта"),
        0x6A13: ("WaitInterrupt", "Разрешение прерываний, ожидание HALT и повторный запрет прерываний"),
        0x6A17: ("FillForward", "Заполнение области через начальный байт A и перекрывающееся копирование LDIR"),
        0x6A1E: ("RepeatPattern", "Повторение образца длиной C байт B раз в область DE"),
        0x6A2C: ("AdvanceParameters", "Обновление двух первых слов шестибайтового состояния через временный стек, третье слово сохраняется"),
        0x6A4B: ("RunTimedEffect", "Повторение обработчика HL в течение BC шагов с проверкой клавиши Space"),
        0x6A67: ("FillBitmap", "Заполнение 128 экранных строк байтом C с учётом адресации Spectrum"),
        0x6D8D: ("BuildIntroTexture", "Преобразование текстуры и копирование #1300 байт в страницу 4"),
        0x6DB6: ("BuildMirroredTexture", "Построение отражённой текстуры и перенос результата в страницу 4"),
    },
    "IntroTemplates": {
        0x6722: ("ScrolledSample", "Семибайтовый образец выборки, 64 копии исполняются по адресу #7E00"),
        0x6B5A: ("ColumnSample", "25-байтовый образец выборки и семи вертикальных записей, 64 копии по адресу #D000"),
        0x6D78: ("PointerSample", "Шестибайтовый образец косвенной выборки, 64 копии по адресу #9100"),
        0x6D7E: ("PhaseSum", "15-байтовый образец суммы четырёх таблиц, 256 копий по адресу #9900"),
    },
    "IntroUnpack": {
        0x6E31: ("UnpackScreen", "Распаковка экранного потока после переноса из #8931 в #6E31"),
    },
    "StationBoot": {
        0x4070: ("StartStation", "Загрузка банков карты, музыки, справки, 3D и языка, выбор фона, настройка устройств и запуск цикла станции"),
        0x6300: ("RelocateBootstrap", "Очистка атрибутов и перенос #02B5 байт загрузчика в #4000"),
        0x4000: ("InitializeStation", "Перенос ядра из #65CE в #6322 и очистка экрана банка 7"),
    },
    "Station": {
        0xBDA6: ("MeasureTextRun", "Измерение пиксельной ширины текста до CR, LF или разделителя B с продвижением HL"),
        0xBDCA: ("MeasureTextRunSaved", "Измерение пиксельной ширины текста до CR, LF или разделителя B с сохранением HL"),
        0xBFAD: ("RegisterAndFillItem", "Регистрация видимых знакомест элемента и заливка его bitmap с возвратом указателя Flags"),
        0xBEAE: ("RegisterItemCells", "Замена регистрации элемента индексной парой и заполнение видимого прямоугольника кодом владельца"),
        0x9DA6: ("GetCellOwner", "Получение адреса и байта владельца знакоместа по координатам строки и колонки"),
        0x9D96: ("GetPointerOwner", "Преобразование пиксельных координат указателя в знакоместо и чтение его владельца"),
        0xBE91: ("InvalidateItemIndex", "Поиск первой совпавшей индексной пары и запись #FF в её старший байт"),
        0xC233: ("SetupInsetTextWindow", "Настройка внутреннего текстового окна с пиксельными отступами и начальным курсором X=1"),
        0xBFF5: ("FillItemBitmap", "Чтение геометрии интерфейсного элемента, настройка текстового окна и заполнение видимой части bitmap"),
        0xC000: ("FinishItemFill", "Продолжение заполнения интерфейсного элемента, чтение высоты и отсечение прямоугольника"),
        0xC039: ("SetupTextWindow", "Настройка пиксельных размеров и знакового начала текстового окна по координатам знакомест"),
        0xA3FF: ("SaveTextWindow", "Сохранение девяти байтов текстового окна в операндах одноместного восстановителя"),
        0xA436: ("RestoreTextWindow", "Восстановление девяти байтов текстового окна из изменяемых операндов LD A"),
        0x9EED: ("GetItemField", "Вычисление адреса поля шестнадцатибайтовой записи станционного интерфейса"),
        0xC626: ("FillRectangle", "Заполнение прямоугольника знакомест нулевыми или единичными пикселями без отсечения"),
        0xC093: ("DrawBandFrame", "Рисование рамки с выбираемой верхней полосой и горизонтальным разделителем"),
        0xC0C9: ("FinishBandFrame", "Продолжение верхней полосы, средние строки и замыкание нижнего края рамки"),
        0xC436: ("DrawInsetFrame", "Рисование рамки с заполненными верхней и нижней строками, внутренними скосами и пустой серединой"),
        0xBF4E: ("PrepareFrameRaster", "Настройка кодов краёв, обрезка внутренней ширины и табличное вычисление адреса рамки"),
        0xC17B: ("DrawSpanRow", "Запись левого края, заданного числа средних байтов и правого края с переходом на следующую пиксельную строку"),
        0xC165: ("AdvanceClipRow", "Продвижение знакового счётчика строки рамки с проверкой 24 видимых строк знакомест"),
        0xC16F: ("NextCharRow", "Коррекция экранного адреса при переходе после восьми пиксельных строк к следующей строке знакомест"),
        0xC1C0: ("SetOutlinePattern", "Выбор нулевой середины и одиночных боковых пикселей с подавлением краёв по AF'"),
        0xC1CF: ("SetCutoutPattern", "Выбор заполненной середины и краёв с раздельными пропусками по AF'"),
        0xC1DE: ("SetSixBitPattern", "Выбор заполненной середины и шести средних пикселей крайних байтов по AF'"),
        0xC1ED: ("ClearSpanPattern", "Подготовка нулевых байтов левого края, середины и правого края полосы"),
        0xC1F2: ("SetInsetPattern", "Выбор заполненной середины и краёв с двумя внешними пропусками по AF'"),
        0xC21F: ("FillSpanPattern", "Подготовка заполненных байтов левого края, середины и правого края полосы"),
        0xC224: ("SetOutlineCopy", "Исходная копия выбора нулевой середины и одиночных боковых пикселей по AF'"),
        0x6322: ("BuildSpriteLineTable", "Построение адресов строк спрайта с обработкой смещения внутри знакоместа"),
        0x6364: ("ToggleScreenOperands", "Переключение экранной области изменением старших байтов операндов рисования"),
        0x6396: ("SelectRamBank", "Объединение старших пяти битов теневого #7FFD со всем входным A и запись результата в порт"),
        0x639F: ("SelectMemoryPage", "Сохранение теневого #7FFD и переключение страницы с сохранением BC"),
        0x63AA: ("StopMusic", "Остановка музыкального модуля в странице 3 и восстановление IM 1"),
        0x63F1: ("TestMotionParameters", "Объединение четырёх слов параметров в признак нулевого движения"),
        0x9A58: ("EmptyCallback", "Исходный RET для временно отключённых обратных вызовов"),
        0x9A59: ("MainLoop", "Цикл станции, интерпретатор событий, ожидание кадра и обработка пользовательских действий"),
        0x9AEA: ("Interrupt", "Обработчик IM 2, сохранение регистров, обслуживание кадра и музыкального банка"),
        0x9D25: ("RestoreBackground", "Восстановление фона по карте #8600 из восьмибайтовых знакомест банка 3 и атрибутов #D800"),
        0x9C77: ("RebuildInterface", "Очистка рабочих таблиц, упорядочение списка элементов и вызов обработчиков перерисовки"),
        0x9DBA: ("DispatchInterfaceEvent", "Выбор элемента по таблице попадания и переход к его обработчику события"),
        0x9EC4: ("ClearWorkspace", "Обнуление #0300 байт рабочей области начиная с #8600"),
        0x9ED7: ("ResetIndexTable", "Заполнение #0080 байт таблицы #8500 значением #FF"),
        0x9EEB: ("IndexRecord", "Получение адреса шестнадцатибайтовой записи по индексу HL"),
        0x9EFF: ("UnpackResource", "Распаковка ресурса с заголовком, переносом упакованного потока и обработкой ссылок"),
        0xCBA9: ("RestoreInterfaceBounds", "Восстановление X, Y, Width и Height элемента из сохранённых полей +8..+11"),
        0xCC21: ("ActivateInterfaceCallback", "Подготовка элемента и установка изменяемого обработчика обратного вызова"),
    },
    "Text": {
        0xC900: ("GetEquipIndex", "Сложение выбранной строки и смещения списка оснащения, байтовый индекс возвращается в BC"),
        0xC918: ("GetCargoIndex", "Сложение выбранной строки и смещения списка товаров, байтовый индекс возвращается в BC"),
        0xC79C: ("EmitOperator", "Поиск символа бинарной операции и запись адреса её обработчика по альтернативному HL"),
        0xC825: ("CallExpression", "Извлечение левого операнда, обработчика и правого операнда из стека выражений с возвратом результата через PushExpressionWord"),
        0xC6EA: ("ReadDecimal5", "Чтение от одной до пяти ASCII-цифр, десятичное число в HL по модулю 65536"),
        0xC000: ("RunMarketScript", "Выполнение сценария торговли из #CA8F с сохранением исходного SP"),
        0xC00C: ("NextCommand", "Возврат к сохранённому стеку и чтение следующей команды сценария"),
        0xC01B: ("SkipLine", "Пропуск строки до CR и обработка признака завершения"),
        0xC039: ("TestExpression", "Разбор условного выражения после символа вопроса и пропуск невыбранного блока"),
        0xC090: ("ApplyAddFieldOperation", "Выбор режима операции плюс и вызов обработчика выбранного поля сценария"),
        0xC09C: ("ApplyRemoveFieldOperation", "Выбор режима операции минус и вызов обработчика выбранного поля сценария"),
        0xC09F: ("AssignValue", "Разбор присваивания и вызов обработчика выбранного поля"),
        0xC0E7: ("FinishScript", "Завершение интерпретатора с восстановлением первоначального SP"),
        0xC7B6: ("DispatchUnaryField", "Выбор обработчика поля по семи трёхбайтовым записям таблицы #CA4F"),
        0xC7C3: ("DispatchWriteField", "Выбор обработчика записи по семи записям таблицы #CA3A"),
        0xC7D0: ("DispatchReadField", "Выбор обработчика чтения по 36 записям таблицы #C980"),
        0xC7DA: ("DispatchToken", "Поиск токена и косвенная передача управления на адрес из таблицы"),
        0xC7E3: ("FindToken", "Поиск A в B трёхбайтовых записях со смещением на три от HL"),
        0xC7EE: ("ParseFieldSuffix", "Разбор цифрового индекса и суффикса поля, выход через изменяемый переход"),
        0xC1B5: ("ReadCredits", "Чтение кредитов из #984E и помещение слова в стек выражений"),
        0xC057: ("ApplyCondition", "Обработка разделителя условия, продолжение или пропуск блока по значению выражения"),
        0xC080: ("ApplyInverseCondition", "Обработка обратной ветви условия по слову в стеке выражений"),
        0xC0D5: ("BeginBlock", "Обработка открывающей фигурной скобки с переходом к следующей команде"),
        0xC0D8: ("EndBlock", "Обработка закрывающей фигурной скобки с переходом к следующей команде"),
        0xC0DB: ("RecomputeTonnage", "Расчёт занятой грузоподъёмности и сохранение результата в #9850"),
        0xC1B9: ("PushExpressionWord", "Запись DE по указателю HL альтернативного набора и продвижение стека выражений"),
        0xC252: ("PushTrue", "Помещение значения один в стек выражений"),
        0xC257: ("PushFalse", "Помещение нулевого значения в стек выражений"),
        0xC25B: ("ReadEventCode", "Чтение номера события из #983A и помещение в стек выражений"),
        0xC3D5: ("CompareEqual", "Сравнение DE и BC на равенство, логический результат возвращается в DE"),
        0xC3DF: ("MultiplyWithChecks", "Двоичное умножение DE и BC с проверками переноса после сдвигов, часть переполнений сложения не выявляется"),
        0xC488: ("AddSaturated", "Сложение DE и BC с ограничением результата сверху значением #FFFF"),
        0xC491: ("SubtractSaturated", "Вычитание BC из DE с ограничением результата снизу нулём"),
        0xC49C: ("CompareLess", "Беззнаковая проверка DE меньше BC, результат ноль или один в DE"),
        0xC4A6: ("CompareGreater", "Беззнаковая проверка DE больше BC, результат ноль или один в DE"),
        0xC4B1: ("CompareNotGreater", "Беззнаковая проверка DE не больше BC, результат ноль или один в DE"),
        0xC4BC: ("CompareNotLess", "Беззнаковая проверка DE не меньше BC, результат ноль или один в DE"),
        0xC4C6: ("AndWords", "Побитовое AND двух слов DE и BC с результатом в DE"),
        0xC4CD: ("OrWords", "Побитовое OR двух слов DE и BC с результатом в DE"),
        0xC4D4: ("CopyRightOperand", "Возврат правого операнда BC в DE"),
    },
    "Help": {
        0xDB00: ("IndexTextLines", "Создание таблицы указателей максимум на 1024 строки текста"),
        0xDB42: ("PrintIndexedLine", "Получение указателя по индексу HL и передача непустой строки процедуре печати"),
        0xDB57: ("SelectText", "Изменение номера текста в непосредственном операнде инициализатора"),
        0xDB5B: ('PrintCrRecordAndRows', "Печать выбранного CR-заголовка и возврат байтового числа занятых строк в A'"),
    },
    "Music": {
        0xE6AE: ("SetToneSlideC", "Чтение задержки и шага скольжения тона C, настройка изменяемых операндов и отключение счётчика чередования"),
        0xDB00: ("Initialize", "Начальный вход проигрывателя с адресом модуля #E700"),
        0xDB05: ("PlayFrame", "Кадровый вход проигрывателя, переход к изменяемому диспетчеру #DE1F"),
        0xDB08: ("Stop", "Остановка звука обнулением регистров AY с номерами 13..0"),
        0xDB0A: ("InitializeModule", "Чтение заголовка и относительных указателей PT3, сброс внутренних состояний и регистров AY"),
        0xDB7C: ("ClearAyRegisters", "Запись нуля во все 14 музыкальных регистров AY через порты #FFFD и #BFFD"),
        0xDDCA: ("ReadGateTimingA", "Чтение двух длительностей переключения канала A из потока паттерна"),
        0xDDD2: ("SetGateTimingA", "Настройка двух длительностей канала A и замена JR в #DE90 на LD B,n"),
        0xDE0A: ("ReadGateTimingC", "Чтение двух длительностей переключения канала C из потока паттерна"),
        0xDE12: ("SetGateTimingC", "Установка счётчика и длительностей чередования включённого и выключенного состояния канала C"),
        0xDE1F: ("TickDispatch", "Изменяемый вход музыкального тика, исходный JP выбирает синтез без обновления строки паттерна"),
        0xDF7F: ("AdvancePatternA", "Обновление счётчика нот канала A, перехода позиции и трёх указателей паттернов"),
        0xDFE3: ("RenderChannelA", "Начало кадрового синтеза канала A, сэмпл, орнамент, тон, шум и амплитуда"),
    },
    "ActionBoot": {
        0x42AB: ("GetFileLocation", "Поиск девятибайтового имени, чтение заголовка каталога и возврат числа секторов и начального положения"),
        0x42C6: ("LoadFileToBank", "Загрузка выбранного файла по адресу #C000 в уже подключённый банк"),
        0x42C9: ("LoadFileAtAddress", "Загрузка выбранного файла по адресу HL через TR-DOS, A=3 и C=#0E"),
        0x4306: ("InitializeRandomStates", "Начальное заполнение слов состояний от регистра R и повторных вызовов обработчика #EB72"),
        0x6000: ("RelocateBootstrap", "Подготовка экранов и перенос #01FA байт загрузчика в #4200"),
        0x4200: ("InitializeFlight", "Перенос ядра в #6000, загрузка графических банков и запуск полётного режима"),
        0x4355: ("BuildProjectionTable", "Создание таблицы в #9300 с вычислением через сдвиги и сложение"),
        0x438F: ("BuildReciprocalTable", "Создание двух страниц таблицы через двоичное деление"),
        0x43CF: ("BuildBitmapTables", "Создание таблиц строк и битовых масок для рисования"),
    },
    "Action": {
        0xA82D: ("StartFlight", "Вывод панели из страницы 6 и инициализация полётного режима"),
        0xA859: ("MainLoop", "Повторение процедуры полётного кадра"),
        0xA85E: ("UpdateFrame", "Обработка таймеров, управления, визуальных модулей и игровых объектов"),
        0xAB1B: ("SelectMemoryPage", "Запись A в #7FFD с сохранением BC"),
        0xAB23: ("UnpackResource", "Полётная копия распаковщика ресурсов с обработкой ссылок"),
        0xC000: ("DispatchEdges", "Выбор вершин и обработчика ребра по раздельной таблице младших и старших байтов"),
        0xF729: ("UpdateObjects", "Обход записей по #40 байт от #A100 с ограничителем #80 и обновление состояний"),
    },
    "ThreeD": {
        0xC000: ("DispatchEdges", "Перебор индексов вершин и вызов обработчиков из таблиц #CF00 и #D000"),
        0xC071: ("NextEdge", "Возврат косвенного обработчика и продолжение перебора рёбер"),
        0xD10A: ("ClearWorkBuffer", "Заполнение #0C00 байт до #8C00 значением #FF через стек с восстановлением SP"),
        0xD12C: ("MultiplySignedScaled", "Знаковое умножение с масштабом 1/128 для коэффициента от -127 до 127, выход через JP (IX)"),
    },
    "Voxel": {
        0xE500: ("RotateBasisVectors", "Последовательное преобразование трёх векторов ориентации #9B00..#9B11 по углам #9B14, #9B12 и #9B13"),
        0xE8A1: ("SignedSeededProduct", "Знаковое табличное произведение с использованием входного IY как младшей части накопителя"),
        0xEC0E: ("ConfigureSmallEffect", "Общий хвост малого эффекта, настройка параметров #0C и #0D перед поиском свободной записи"),
        0xF931: ("Multiply7BitWord", "Умножение младших семи битов A на BC с результатом HL modulo #10000"),
        0xF957: ("Divide7BitFixed", "Деление младших семи битов A на E с восемью дробными битами, подтверждённый делитель 1..128"),
        0xF9E9: ("ProjectEffectPoint", "Проекция точки эффекта с двумя знаковыми поправками"),
        0xFA3A: ("DrawProjectedEffect", "Проекция двух углов эффекта и передача прямоугольника на отсечение"),
        0xEC00: ("CreateSmallEffect", "Инициализация эффекта с ресурсом #D800 и параметрами #0C, #0C, #0D"),
        0xEC1B: ("CreateLargeEffect", "Инициализация эффекта с ресурсом #C400 и параметрами #14, #14, #08"),
        0xEC33: ("AllocateEffect", "Поиск свободной записи #12 байт по знаку и нулевому признаку в поле +7"),
        0xEC7F: ("ClipSprite", "Отсечение прямоугольника по горизонтали 64 и вертикали 24 с расчётом краевых смещений"),
    },
    "Controls": {
        0xDADE: ("RunTemporaryModule", "Неиспользуемый блок сохранения памяти, распаковки временного модуля и восстановления полётного кода"),
    },
    "Final": {
        0x6123: ("ReadSpeedKeys", "Изменение счётчика задержки клавишами Q и A с границами 0..100"),
        0x6148: ("HaltFinal", "Выбор страниц и режима IM 0, очистка атрибутов теневого экрана и остановка через DI и HALT"),
        0x61DF: ("BuildDisplayChain", "Создание 24 групп по восемь bitmap-строк и полосе атрибутов с двумя местами вставки синхронизации"),
        0x620E: ("EmitBitmapLine", "Копирование 52-байтового образца переноса строки и обновление четырёх адресов SP"),
        0x6234: ("EmitAttributeRow", "Копирование 23-байтового образца атрибутов и переход к следующему 32-байтовому ряду"),
        0x6296: ("NextBitmapLine", "Переход к следующей пиксельной строке в экранной раскладке Spectrum"),
        0x6000: ("InitializeFinal", "Подготовка трёх экранных банков, таблицы IM 2 и финальной анимации"),
        0x616C: ("Interrupt", "Обработчик прерывания финальной сцены"),
        0x6196: ("PrepareFrame", "Подготовка изменяемой цепочки команд финальной анимации"),
    },
    "FinalTemplates": {
        0x6247: ("BitmapLine", "52-байтовый образец переноса 32 байтов строки через два набора регистров и временный SP"),
        0x627D: ("AttributeRow", "23-байтовый образец заполнения 32 атрибутов байтом из альтернативного A"),
    },
}

REGIONS = {
    "Basic": "машинный запуск внутри BASIC",
    "Intro": "инициализация и эффекты вступления",
    "IntroTemplates": "образцы кода, копируемые и изменяемые при подготовке эффектов вступления",
    "IntroUnpack": "перенесённый распаковщик экрана",
    "StationBoot": "перенос и загрузка станции",
    "Station": "ядро станции и общие экранные процедуры",
    "Text": "интерпретатор языка торговли",
    "Map": "карта звёздных систем",
    "Help": "индексация и печать справочного текста",
    "Music": "музыкальный проигрыватель и модуль",
    "ActionBoot": "загрузка полётного режима",
    "Action": "полётное ядро и его исходная страница 0",
    "ThreeD": "диспетчер и обработчики рёбер",
    "Voxel": "записи и рисование эффектов файла VOXAL, не доказательство воксельного алгоритма",
    "Controls": "временный модуль управления с сохранением банков",
    "Final": "финальная экранная анимация",
    "FinalTemplates": "образцы создаваемого кода bitmap и атрибутов финальной сцены",
}

from GlyphFacts import FUNCTIONS as GLYPH_FUNCTIONS
FUNCTIONS['Station'].update(GLYPH_FUNCTIONS)

from NumberFacts import FUNCTIONS as NUMBER_FUNCTIONS
FUNCTIONS['Station'].update(NUMBER_FUNCTIONS)

from TextStreamFacts import FUNCTIONS as STREAM_FUNCTIONS
FUNCTIONS['Station'].update(STREAM_FUNCTIONS)

from WordFacts import FUNCTIONS as WORD_FUNCTIONS
FUNCTIONS['Station'].update(WORD_FUNCTIONS)

from JustifyFacts import FUNCTIONS as JUSTIFY_FUNCTIONS
FUNCTIONS['Station'].update(JUSTIFY_FUNCTIONS)

from TextSelectFacts import FUNCTIONS as SELECT_FUNCTIONS
FUNCTIONS['Station'].update(SELECT_FUNCTIONS)

from PaginationFacts import FUNCTIONS as PAGINATION_FUNCTIONS
FUNCTIONS['Station'].update(PAGINATION_FUNCTIONS)

from InnerFrameFacts import FUNCTIONS as INNER_FUNCTIONS
FUNCTIONS['Station'].update(INNER_FUNCTIONS)

from CenteredItemFacts import FUNCTIONS as CENTERED_FUNCTIONS
FUNCTIONS['Station'].update(CENTERED_FUNCTIONS)

from CaptionItemFacts import FUNCTIONS as CAPTION_FUNCTIONS
FUNCTIONS['Station'].update(CAPTION_FUNCTIONS)

from DrawAdapterFacts import FUNCTIONS as ADAPTER_FUNCTIONS
FUNCTIONS['Station'].update(ADAPTER_FUNCTIONS)

from ItemRectFacts import FUNCTIONS as RECT_FUNCTIONS
FUNCTIONS['Station'].update(RECT_FUNCTIONS)

from BandModeFacts import FUNCTIONS as BAND_MODE_FUNCTIONS
FUNCTIONS['Station'].update(BAND_MODE_FUNCTIONS)

from DrawListFacts import FUNCTIONS as DRAW_LIST_FUNCTIONS
FUNCTIONS['Station'].update(DRAW_LIST_FUNCTIONS)

from MoveDrawFacts import FUNCTIONS as MOVE_DRAW_FUNCTIONS
FUNCTIONS['Station'].update(MOVE_DRAW_FUNCTIONS)

from BoundsFacts import FUNCTIONS as BOUNDS_FUNCTIONS
FUNCTIONS['Station'].update(BOUNDS_FUNCTIONS)

from PointerFacts import FUNCTIONS as POINTER_FUNCTIONS
FUNCTIONS["Station"].update(POINTER_FUNCTIONS)

from ToggleFacts import FUNCTIONS as TOGGLE_FUNCTIONS
FUNCTIONS["Station"].update(TOGGLE_FUNCTIONS)

from InterfaceStateFacts import FUNCTIONS as INTERFACE_STATE_FUNCTIONS
FUNCTIONS["Station"].update(INTERFACE_STATE_FUNCTIONS)

from CloseItemFacts import FUNCTIONS as CLOSE_FUNCTIONS
FUNCTIONS["Station"].update(CLOSE_FUNCTIONS)

from ActiveItemFacts import FUNCTIONS as ACTIVE_FUNCTIONS
FUNCTIONS["Station"].update(ACTIVE_FUNCTIONS)

from BoundsToggleFacts import FUNCTIONS as BOUNDS_TOGGLE_FUNCTIONS
FUNCTIONS["Station"].update(BOUNDS_TOGGLE_FUNCTIONS)

from XorOutlineFacts import FUNCTIONS as XOR_OUTLINE_FUNCTIONS
FUNCTIONS["Station"].update(XOR_OUTLINE_FUNCTIONS)

from RemoveDrawFacts import FUNCTIONS as REMOVE_DRAW_FUNCTIONS
FUNCTIONS["Station"].update(REMOVE_DRAW_FUNCTIONS)

from TrackGeometryFacts import FUNCTIONS as TRACK_FUNCTIONS
FUNCTIONS["Station"].update(TRACK_FUNCTIONS)

from ScreenUpdateFacts import FUNCTIONS as SCREEN_UPDATE_FUNCTIONS
FUNCTIONS["Station"].update(SCREEN_UPDATE_FUNCTIONS)

from InterfaceActionFacts import FUNCTIONS as INTERFACE_ACTION_FUNCTIONS
FUNCTIONS["Station"].update(INTERFACE_ACTION_FUNCTIONS)

from RepaintChainFacts import FUNCTIONS as REPAINT_FUNCTIONS
FUNCTIONS["Station"].update(REPAINT_FUNCTIONS)

from MouseInputFacts import FUNCTIONS as MOUSE_FUNCTIONS
FUNCTIONS["Station"].update(MOUSE_FUNCTIONS)

from PointerInputFacts import FUNCTIONS as POINTER_INPUT_FUNCTIONS
FUNCTIONS["Station"].update(POINTER_INPUT_FUNCTIONS)

from StationInterruptFacts import FUNCTIONS as STATION_IRQ_FUNCTIONS
FUNCTIONS["Station"].update(STATION_IRQ_FUNCTIONS)

from WindowGraphicsFacts import FUNCTIONS as WINDOW_GRAPHICS_FUNCTIONS
FUNCTIONS["Station"].update(WINDOW_GRAPHICS_FUNCTIONS)

from MatrixKeyFacts import FUNCTIONS as MATRIX_KEY_FUNCTIONS
FUNCTIONS["Station"].update(MATRIX_KEY_FUNCTIONS)

from SettingsLabelFacts import FUNCTIONS as SETTINGS_LABEL_FUNCTIONS
FUNCTIONS["Station"].update(SETTINGS_LABEL_FUNCTIONS)

from PopupFacts import FUNCTIONS as POPUP_FUNCTIONS
FUNCTIONS["Station"].update(POPUP_FUNCTIONS)

from RowSelectionFacts import FUNCTIONS as ROW_SELECTION_FUNCTIONS
FUNCTIONS["Station"].update(ROW_SELECTION_FUNCTIONS)

from SelectionBandFacts import FUNCTIONS as SELECTION_BAND_FUNCTIONS
FUNCTIONS["Map"].update(SELECTION_BAND_FUNCTIONS)

from RowHighlightFacts import FUNCTIONS as ROW_HIGHLIGHT_FUNCTIONS
FUNCTIONS["Station"].update(ROW_HIGHLIGHT_FUNCTIONS)

from RowHoverFacts import FUNCTIONS as ROW_HOVER_FUNCTIONS
FUNCTIONS["Station"].update(ROW_HOVER_FUNCTIONS)

from ContextMenuDrawFacts import FUNCTIONS as CONTEXT_MENU_DRAW_FUNCTIONS
FUNCTIONS["Station"].update(CONTEXT_MENU_DRAW_FUNCTIONS)

from MenuCommandFacts import FUNCTIONS as MENU_COMMAND_FUNCTIONS
FUNCTIONS["Station"].update(MENU_COMMAND_FUNCTIONS)

from BackgroundFacts import FUNCTIONS as BACKGROUND_FUNCTIONS
FUNCTIONS["Station"].update(BACKGROUND_FUNCTIONS)

from RebuildFacts import FUNCTIONS as REBUILD_FUNCTIONS
FUNCTIONS["Station"].update(REBUILD_FUNCTIONS)

from EventDispatchFacts import FUNCTIONS as EVENT_DISPATCH_FUNCTIONS
FUNCTIONS["Station"].update(EVENT_DISPATCH_FUNCTIONS)

from RandomStateFacts import FUNCTIONS as RANDOM_STATE_FUNCTIONS
FUNCTIONS["Station"].update(RANDOM_STATE_FUNCTIONS)

from WorldSignatureFacts import FUNCTIONS as SIGNATURE_FUNCTIONS, MAP_FUNCTIONS as SIGNATURE_MAP_FUNCTIONS
FUNCTIONS["Station"].update(SIGNATURE_FUNCTIONS)
FUNCTIONS["Map"].update(SIGNATURE_MAP_FUNCTIONS)

from MarketFacts import FUNCTIONS as MARKET_FUNCTIONS
FUNCTIONS["Station"].update(MARKET_FUNCTIONS)

from MarketAccessFacts import FUNCTIONS as MARKET_ACCESS_FUNCTIONS
FUNCTIONS["Text"].update(MARKET_ACCESS_FUNCTIONS)

from FieldSuffixFacts import FUNCTIONS as FIELD_SUFFIX_FUNCTIONS
FUNCTIONS["Text"].update(FIELD_SUFFIX_FUNCTIONS)

from WeightedLoadFacts import FUNCTIONS as WEIGHTED_LOAD_FUNCTIONS
FUNCTIONS["Text"].update(WEIGHTED_LOAD_FUNCTIONS)

from MarketFieldFacts import FUNCTIONS as MARKET_FIELD_FUNCTIONS
FUNCTIONS["Text"].update(MARKET_FIELD_FUNCTIONS)

from DelimitedRecordFacts import FUNCTIONS as DELIMITED_RECORD_FUNCTIONS
FUNCTIONS["Text"].update(DELIMITED_RECORD_FUNCTIONS)

from SignatureReturnFacts import FUNCTIONS as SIGNATURE_RETURN_FUNCTIONS
FUNCTIONS["Station"].update(SIGNATURE_RETURN_FUNCTIONS)

from KeyChoiceFacts import FUNCTIONS as KEY_CHOICE_FUNCTIONS
FUNCTIONS["Text"].update(KEY_CHOICE_FUNCTIONS)

from StrideFiveFacts import FUNCTIONS as STRIDE_FIVE_FUNCTIONS
FUNCTIONS["Text"].update(STRIDE_FIVE_FUNCTIONS)

from MembershipFlagsFacts import FUNCTIONS as MEMBERSHIP_FLAGS_FUNCTIONS
FUNCTIONS["Text"].update(MEMBERSHIP_FLAGS_FUNCTIONS)

from ThresholdSetFacts import FUNCTIONS as THRESHOLD_SET_FUNCTIONS
FUNCTIONS["Text"].update(THRESHOLD_SET_FUNCTIONS)

from ActiveNeighborFacts import FUNCTIONS as ACTIVE_NEIGHBOR_FUNCTIONS
FUNCTIONS["Text"].update(ACTIVE_NEIGHBOR_FUNCTIONS)

from CargoFieldFacts import FUNCTIONS as CARGO_FIELD_FUNCTIONS
FUNCTIONS["Text"].update(CARGO_FIELD_FUNCTIONS)

from WeightFieldFacts import FUNCTIONS as WEIGHT_FIELD_FUNCTIONS
FUNCTIONS["Text"].update(WEIGHT_FIELD_FUNCTIONS)

from EntryThresholdFacts import FUNCTIONS as ENTRY_THRESHOLD_FUNCTIONS
FUNCTIONS["Text"].update(ENTRY_THRESHOLD_FUNCTIONS)

from Bank4IndexFacts import FUNCTIONS as BANK4_INDEX_FUNCTIONS
FUNCTIONS["Station"].update(BANK4_INDEX_FUNCTIONS)

from KeyFieldSelectorFacts import FUNCTIONS as KEY_FIELD_SELECTOR_FUNCTIONS
FUNCTIONS["Text"].update(KEY_FIELD_SELECTOR_FUNCTIONS)

from RecordFieldSelectorFacts import FUNCTIONS as RECORD_FIELD_SELECTOR_FUNCTIONS
FUNCTIONS["Text"].update(RECORD_FIELD_SELECTOR_FUNCTIONS)

from ExpressionPushFacts import FUNCTIONS as EXPRESSION_PUSH_FUNCTIONS
FUNCTIONS["Text"].update(EXPRESSION_PUSH_FUNCTIONS)

from MultiplyFacts import FUNCTIONS as MULTIPLY_FUNCTIONS
FUNCTIONS["Text"].update(MULTIPLY_FUNCTIONS)

from NumericFieldFacts import FUNCTIONS as NUMERIC_FIELD_FUNCTIONS
FUNCTIONS["Text"].update(NUMERIC_FIELD_FUNCTIONS)

from ScalarWriterFacts import FUNCTIONS as SCALAR_WRITER_FUNCTIONS
FUNCTIONS["Text"].update(SCALAR_WRITER_FUNCTIONS)

from IndexedWriterFacts import FUNCTIONS as INDEXED_WRITER_FUNCTIONS
FUNCTIONS["Text"].update(INDEXED_WRITER_FUNCTIONS)

from AssignmentPipelineFacts import FUNCTIONS as ASSIGNMENT_PIPELINE_FUNCTIONS
FUNCTIONS["Text"].update(ASSIGNMENT_PIPELINE_FUNCTIONS)

from UnaryModeFacts import FUNCTIONS as UNARY_MODE_FUNCTIONS
FUNCTIONS["Text"].update(UNARY_MODE_FUNCTIONS)

from QueuedTextFacts import STATION_FUNCTIONS as QUEUED_TEXT_STATION_FUNCTIONS, TEXT_FUNCTIONS as QUEUED_TEXT_FUNCTIONS
FUNCTIONS["Station"].update(QUEUED_TEXT_STATION_FUNCTIONS)
FUNCTIONS["Text"].update(QUEUED_TEXT_FUNCTIONS)

from ScriptControlFacts import FUNCTIONS as SCRIPT_CONTROL_FUNCTIONS
FUNCTIONS["Text"].update(SCRIPT_CONTROL_FUNCTIONS)

from ExpressionControlFacts import FUNCTIONS as EXPRESSION_CONTROL_FUNCTIONS
FUNCTIONS["Text"].update(EXPRESSION_CONTROL_FUNCTIONS)

from TonnageCommandFacts import FUNCTIONS as TONNAGE_COMMAND_FUNCTIONS
FUNCTIONS["Text"].update(TONNAGE_COMMAND_FUNCTIONS)

from StationTransitionFacts import STATION_FUNCTIONS as TRANSITION_STATION_FUNCTIONS, TEXT_FUNCTIONS as TRANSITION_TEXT_FUNCTIONS
FUNCTIONS["Station"].update(TRANSITION_STATION_FUNCTIONS)
FUNCTIONS["Text"].update(TRANSITION_TEXT_FUNCTIONS)

from StationExitFacts import FUNCTIONS as STATION_EXIT_FUNCTIONS
FUNCTIONS["StationExit"] = STATION_EXIT_FUNCTIONS
REGIONS["StationExit"] = "перенесённый в 4200 выход станции и загрузка ACTION"

from MainLoopControlFacts import FUNCTIONS as MAIN_LOOP_CONTROL_FUNCTIONS
FUNCTIONS["Station"].update(MAIN_LOOP_CONTROL_FUNCTIONS)

from CounterDrawFacts import FUNCTIONS as COUNTER_DRAW_FUNCTIONS
FUNCTIONS["Station"].update(COUNTER_DRAW_FUNCTIONS)

from SignedMultiplyFacts import FUNCTIONS as SIGNED_MULTIPLY_FUNCTIONS
FUNCTIONS["Map"].update(SIGNED_MULTIPLY_FUNCTIONS)

from SeededRootFacts import FUNCTIONS as SEEDED_ROOT_FUNCTIONS
FUNCTIONS["Map"].update(SEEDED_ROOT_FUNCTIONS)

from SignedDivisionFacts import FUNCTIONS as SIGNED_DIVISION_FUNCTIONS
FUNCTIONS["Map"].update(SIGNED_DIVISION_FUNCTIONS)

from CoordinateDistanceFacts import FUNCTIONS as COORDINATE_DISTANCE_FUNCTIONS
FUNCTIONS["Map"].update(COORDINATE_DISTANCE_FUNCTIONS)

from PlayerRankFacts import FUNCTIONS as PLAYER_RANK_FUNCTIONS
FUNCTIONS["Station"].update(PLAYER_RANK_FUNCTIONS)

from MissionOfferFacts import FUNCTIONS as MISSION_OFFER_FUNCTIONS
FUNCTIONS["Station"].update(MISSION_OFFER_FUNCTIONS)

from SystemNameFacts import FUNCTIONS as SYSTEM_NAME_FUNCTIONS
FUNCTIONS["Map"].update(SYSTEM_NAME_FUNCTIONS)

from MissionHoverFacts import FUNCTIONS as MISSION_HOVER_FUNCTIONS
FUNCTIONS["Station"].update(MISSION_HOVER_FUNCTIONS)

from MissionNameDrawFacts import FUNCTIONS as MISSION_NAME_DRAW_FUNCTIONS
FUNCTIONS["Station"].update(MISSION_NAME_DRAW_FUNCTIONS)

from MissionCompletionFacts import FUNCTIONS as MISSION_COMPLETION_FUNCTIONS
FUNCTIONS["Station"].update(MISSION_COMPLETION_FUNCTIONS)

from StatusDrawFacts import FUNCTIONS as STATUS_DRAW_FUNCTIONS
FUNCTIONS["Station"].update(STATUS_DRAW_FUNCTIONS)

from MissionActionFacts import FUNCTIONS as MISSION_ACTION_FUNCTIONS
FUNCTIONS["Station"].update(MISSION_ACTION_FUNCTIONS)

from StoredMapPointFacts import FUNCTIONS as STORED_MAP_POINT_FUNCTIONS
FUNCTIONS["Map"].update(STORED_MAP_POINT_FUNCTIONS)

from MapViewCenterFacts import FUNCTIONS as MAP_VIEW_CENTER_FUNCTIONS
FUNCTIONS["Map"].update(MAP_VIEW_CENTER_FUNCTIONS)

from VariantLabelFacts import FUNCTIONS as VARIANT_LABEL_FUNCTIONS
FUNCTIONS["Map"].update(VARIANT_LABEL_FUNCTIONS)

from MapSectorTableFacts import FUNCTIONS as MAP_SECTOR_TABLE_FUNCTIONS
FUNCTIONS["Map"].update(MAP_SECTOR_TABLE_FUNCTIONS)

from MapScreenTableFacts import FUNCTIONS as MAP_SCREEN_TABLE_FUNCTIONS
FUNCTIONS["Map"].update(MAP_SCREEN_TABLE_FUNCTIONS)

from MapPointMarkerFacts import FUNCTIONS as MAP_POINT_MARKER_FUNCTIONS
FUNCTIONS["Map"].update(MAP_POINT_MARKER_FUNCTIONS)

from VariantResourceFacts import FUNCTIONS as VARIANT_RESOURCE_FUNCTIONS
FUNCTIONS["Map"].update(VARIANT_RESOURCE_FUNCTIONS)

from SecondaryPointOrderFacts import FUNCTIONS as SECONDARY_POINT_ORDER_FUNCTIONS
FUNCTIONS["Map"].update(SECONDARY_POINT_ORDER_FUNCTIONS)

from RasterPreparationFacts import FUNCTIONS as RASTER_PREPARATION_FUNCTIONS
FUNCTIONS["Map"].update(RASTER_PREPARATION_FUNCTIONS)

from MapPointOutcodeFacts import FUNCTIONS as MAP_POINT_OUTCODE_FUNCTIONS
FUNCTIONS["Map"].update(MAP_POINT_OUTCODE_FUNCTIONS)

from ClipProductFacts import FUNCTIONS as CLIP_PRODUCT_FUNCTIONS
FUNCTIONS["Map"].update(CLIP_PRODUCT_FUNCTIONS)

from ClipIntersectionFacts import FUNCTIONS as CLIP_INTERSECTION_FUNCTIONS
FUNCTIONS["Map"].update(CLIP_INTERSECTION_FUNCTIONS)

from ClipTailFacts import FUNCTIONS as CLIP_TAIL_FUNCTIONS
FUNCTIONS["Map"].update(CLIP_TAIL_FUNCTIONS)

from ArcPreparationFacts import FUNCTIONS as ARC_PREPARATION_FUNCTIONS
FUNCTIONS["Map"].update(ARC_PREPARATION_FUNCTIONS)

from MapLineFacts import FUNCTIONS as MAP_LINE_FUNCTIONS
FUNCTIONS["Map"].update(MAP_LINE_FUNCTIONS)

from MapPointChainFacts import FUNCTIONS as MAP_POINT_CHAIN_FUNCTIONS
FUNCTIONS["Map"].update(MAP_POINT_CHAIN_FUNCTIONS)

from ClipCaseFacts import FUNCTIONS as CLIP_ENTRY_FUNCTIONS
FUNCTIONS["Map"].update(CLIP_ENTRY_FUNCTIONS)

from SumSquares8Facts import FUNCTIONS as SUM_SQUARES8_FUNCTIONS
FUNCTIONS["Map"].update(SUM_SQUARES8_FUNCTIONS)

from MapRasterSetupFacts import FUNCTIONS as MAP_RASTER_SETUP_FUNCTIONS
FUNCTIONS["Map"].update(MAP_RASTER_SETUP_FUNCTIONS)

from MapDistanceMinimumFacts import FUNCTIONS as MAP_DISTANCE_MINIMUM_FUNCTIONS
FUNCTIONS["Map"].update(MAP_DISTANCE_MINIMUM_FUNCTIONS)

from NearestMapVariantFacts import FUNCTIONS as NEAREST_MAP_VARIANT_FUNCTIONS
FUNCTIONS["Map"].update(NEAREST_MAP_VARIANT_FUNCTIONS)

from VisibleMapPointsFacts import FUNCTIONS as VISIBLE_MAP_POINTS_FUNCTIONS
FUNCTIONS["Map"].update(VISIBLE_MAP_POINTS_FUNCTIONS)

from NearestVisiblePointFacts import FUNCTIONS as NEAREST_VISIBLE_POINT_FUNCTIONS
FUNCTIONS["Map"].update(NEAREST_VISIBLE_POINT_FUNCTIONS)

from ArcKernelFacts import FUNCTIONS as ARC_KERNEL_FUNCTIONS
FUNCTIONS["Map"].update(ARC_KERNEL_FUNCTIONS)

from ArcDispatcherFacts import FUNCTIONS as ARC_DISPATCHER_FUNCTIONS
FUNCTIONS["Map"].update(ARC_DISPATCHER_FUNCTIONS)

from MapSceneFacts import FUNCTIONS as MAP_SCENE_FUNCTIONS
FUNCTIONS["Map"].update(MAP_SCENE_FUNCTIONS)

from MapClipCasesFacts import FUNCTIONS as MAP_CLIP_CASE_FUNCTIONS
FUNCTIONS["Map"].update(MAP_CLIP_CASE_FUNCTIONS)

from AnimatedVariantFacts import FUNCTIONS as ANIMATED_VARIANT_FUNCTIONS
FUNCTIONS["Map"].update(ANIMATED_VARIANT_FUNCTIONS)

from VariantCountFacts import FUNCTIONS as VARIANT_COUNT_FUNCTIONS
FUNCTIONS["Station"].update(VARIANT_COUNT_FUNCTIONS)

from ItemContourSwitchFacts import FUNCTIONS as ITEM_CONTOUR_SWITCH_FUNCTIONS
FUNCTIONS["Station"].update(ITEM_CONTOUR_SWITCH_FUNCTIONS)

from PeriodicVariantFacts import FUNCTIONS as PERIODIC_VARIANT_FUNCTIONS
FUNCTIONS["Station"].update(PERIODIC_VARIANT_FUNCTIONS)

from MapPanelFacts import FUNCTIONS as MAP_PANEL_FUNCTIONS
FUNCTIONS["Station"].update(MAP_PANEL_FUNCTIONS)

from ItemMoveGuardFacts import FUNCTIONS as ITEM_MOVE_GUARD_FUNCTIONS
FUNCTIONS["Station"].update(ITEM_MOVE_GUARD_FUNCTIONS)

from MapPanFacts import FUNCTIONS as MAP_PAN_FUNCTIONS
FUNCTIONS["Station"].update(MAP_PAN_FUNCTIONS)

from SystemTraitsFacts import FUNCTIONS as SYSTEM_TRAITS_FUNCTIONS
FUNCTIONS["Station"].update(SYSTEM_TRAITS_FUNCTIONS)

from SystemInfoPanelFacts import FUNCTIONS as SYSTEM_INFO_PANEL_FUNCTIONS
FUNCTIONS["Station"].update(SYSTEM_INFO_PANEL_FUNCTIONS)

from MapSelectionPanelFacts import FUNCTIONS as MAP_SELECTION_PANEL_FUNCTIONS
FUNCTIONS["Station"].update(MAP_SELECTION_PANEL_FUNCTIONS)

from MapPanelEventFacts import FUNCTIONS as MAP_PANEL_EVENT_FUNCTIONS
FUNCTIONS["Station"].update(MAP_PANEL_EVENT_FUNCTIONS)

from StoredPointEditFacts import FUNCTIONS as STORED_POINT_EDIT_FUNCTIONS
FUNCTIONS["Station"].update(STORED_POINT_EDIT_FUNCTIONS)

from StoredPointControlFacts import FUNCTIONS as STORED_POINT_CONTROL_FUNCTIONS
FUNCTIONS["Station"].update(STORED_POINT_CONTROL_FUNCTIONS)

from DecodedMessageFacts import FUNCTIONS as DECODED_MESSAGE_FUNCTIONS
FUNCTIONS["Station"].update(DECODED_MESSAGE_FUNCTIONS)

from FinalExitFacts import FUNCTIONS as FINAL_EXIT_FUNCTIONS
FUNCTIONS["StationFinalExit"]=FINAL_EXIT_FUNCTIONS
REGIONS["StationFinalExit"]="перенесённый в 4000 финальный выход станции и запрос FINALF"

from DecodedPanelFacts import FUNCTIONS as DECODED_PANEL_FUNCTIONS
FUNCTIONS["Station"].update(DECODED_PANEL_FUNCTIONS)

from MessagePanelFacts import FUNCTIONS as MESSAGE_PANEL_FUNCTIONS
FUNCTIONS["Station"].update(MESSAGE_PANEL_FUNCTIONS)

from MarketPanelHelperFacts import FUNCTIONS as MARKET_PANEL_HELPER_FUNCTIONS
FUNCTIONS["Station"].update(MARKET_PANEL_HELPER_FUNCTIONS)

from PanelHoverFacts import FUNCTIONS as PANEL_HOVER_FUNCTIONS
FUNCTIONS["Station"].update(PANEL_HOVER_FUNCTIONS)

from TradeNumericColumnFacts import FUNCTIONS as TRADE_NUMERIC_COLUMN_FUNCTIONS
FUNCTIONS["Station"].update(TRADE_NUMERIC_COLUMN_FUNCTIONS)

from SettingsParserFacts import FUNCTIONS as SETTINGS_PARSER_FUNCTIONS
FUNCTIONS["Station"].update(SETTINGS_PARSER_FUNCTIONS)

from ScrollBodyClearFacts import FUNCTIONS as SCROLL_BODY_CLEAR_FUNCTIONS
FUNCTIONS["Station"].update(SCROLL_BODY_CLEAR_FUNCTIONS)

from ScrollWindowFacts import FUNCTIONS as SCROLL_WINDOW_FUNCTIONS
FUNCTIONS["Station"].update(SCROLL_WINDOW_FUNCTIONS)

from TradePanelFacts import FUNCTIONS as TRADE_PANEL_FUNCTIONS
FUNCTIONS["Station"].update(TRADE_PANEL_FUNCTIONS)

from ControlPanelGroupFacts import FUNCTIONS as CONTROL_PANEL_GROUP_FUNCTIONS
FUNCTIONS["Station"].update(CONTROL_PANEL_GROUP_FUNCTIONS)

from D3DClipFacts import FUNCTIONS as D3D_CLIP_FUNCTIONS
FUNCTIONS.setdefault("D3D", {}).update(D3D_CLIP_FUNCTIONS)

from D3DThirdFacts import FUNCTIONS as D3D_THIRD_FUNCTIONS
FUNCTIONS["D3D"].update(D3D_THIRD_FUNCTIONS)

from SpriteLineTableFacts import FUNCTIONS as SPRITE_LINE_TABLE_FUNCTIONS
FUNCTIONS["Station"].update(SPRITE_LINE_TABLE_FUNCTIONS)

from D3DSetupFacts import FUNCTIONS as D3D_SETUP_FUNCTIONS
FUNCTIONS["D3D"].update(D3D_SETUP_FUNCTIONS)

from PreviewFaceFillFacts import FUNCTIONS as PREVIEW_FACE_FILL_FUNCTIONS
FUNCTIONS["Station"].update(PREVIEW_FACE_FILL_FUNCTIONS)

from D3DDescriptionFacts import FUNCTIONS as D3D_DESCRIPTION_FUNCTIONS
FUNCTIONS["D3D"].update(D3D_DESCRIPTION_FUNCTIONS)

from D3DPriceFacts import FUNCTIONS as D3D_PRICE_FUNCTIONS
FUNCTIONS["D3D"].update(D3D_PRICE_FUNCTIONS)

from ModelListPanelFacts import FUNCTIONS as MODEL_LIST_PANEL_FUNCTIONS
FUNCTIONS["Station"].update(MODEL_LIST_PANEL_FUNCTIONS)

from DescriptionBankFacts import FUNCTIONS as DESCRIPTION_BANK_FUNCTIONS
FUNCTIONS["Station"].update(DESCRIPTION_BANK_FUNCTIONS)

from DescriptionPanelFacts import FUNCTIONS as DESCRIPTION_PANEL_FUNCTIONS
FUNCTIONS["Station"].update(DESCRIPTION_PANEL_FUNCTIONS)

from DescriptionActionFacts import FUNCTIONS as DESCRIPTION_ACTION_FUNCTIONS
FUNCTIONS["Station"].update(DESCRIPTION_ACTION_FUNCTIONS)

from PreviewHoverFacts import FUNCTIONS as PREVIEW_HOVER_FUNCTIONS
FUNCTIONS["Station"].update(PREVIEW_HOVER_FUNCTIONS)

from PreviewActionFacts import FUNCTIONS as PREVIEW_ACTION_FUNCTIONS
FUNCTIONS["Station"].update(PREVIEW_ACTION_FUNCTIONS)

from PreviewMultiplyFacts import FUNCTIONS as PREVIEW_MULTIPLY_FUNCTIONS
FUNCTIONS["D3D"].update(PREVIEW_MULTIPLY_FUNCTIONS)

from PreviewTransformFacts import FUNCTIONS as PREVIEW_TRANSFORM_FUNCTIONS
FUNCTIONS["D3D"].update(PREVIEW_TRANSFORM_FUNCTIONS)

from PreviewQueueFacts import FUNCTIONS as PREVIEW_QUEUE_FUNCTIONS
FUNCTIONS["D3D"].update(PREVIEW_QUEUE_FUNCTIONS)

from PreviewLookupProductFacts import FUNCTIONS as PREVIEW_LOOKUP_FUNCTIONS
FUNCTIONS["D3D"].update(PREVIEW_LOOKUP_FUNCTIONS)

from PreviewBoundsFacts import FUNCTIONS as PREVIEW_BOUNDS_FUNCTIONS
FUNCTIONS["D3D"].update(PREVIEW_BOUNDS_FUNCTIONS)

from PreviewQueueBuildFacts import FUNCTIONS as PREVIEW_QUEUE_BUILD_FUNCTIONS
FUNCTIONS["D3D"].update(PREVIEW_QUEUE_BUILD_FUNCTIONS)

from PreviewModelMatrixFacts import FUNCTIONS as PREVIEW_MODEL_MATRIX_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_MODEL_MATRIX_FUNCTIONS)

from PreviewMatrixComposeFacts import FUNCTIONS as PREVIEW_MATRIX_COMPOSE_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_MATRIX_COMPOSE_FUNCTIONS)

from PreviewProjectionScaleFacts import FUNCTIONS as PREVIEW_PROJECTION_SCALE_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_PROJECTION_SCALE_FUNCTIONS)

from PreviewPerspectiveFacts import FUNCTIONS as PREVIEW_PERSPECTIVE_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_PERSPECTIVE_FUNCTIONS)

from PreviewVertexGroupFacts import FUNCTIONS as PREVIEW_VERTEX_GROUP_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_VERTEX_GROUP_FUNCTIONS)

from PreviewVertexProductsFacts import FUNCTIONS as PREVIEW_VERTEX_PRODUCTS_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_VERTEX_PRODUCTS_FUNCTIONS)

from PreviewModelWalkFacts import FUNCTIONS as PREVIEW_MODEL_WALK_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_MODEL_WALK_FUNCTIONS)

from PreviewVertexClassFacts import FUNCTIONS as PREVIEW_VERTEX_CLASS_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_VERTEX_CLASS_FUNCTIONS)

from PreviewFaceMathFacts import FUNCTIONS as PREVIEW_FACE_MATH_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_FACE_MATH_FUNCTIONS)

from PreviewFaceCodesFacts import FUNCTIONS as PREVIEW_FACE_CODES_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_FACE_CODES_FUNCTIONS)

from PreviewEdgeRasterFacts import FUNCTIONS as PREVIEW_EDGE_RASTER_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_EDGE_RASTER_FUNCTIONS)

from PreviewSlopeDivisionFacts import FUNCTIONS as PREVIEW_SLOPE_DIVISION_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_SLOPE_DIVISION_FUNCTIONS)

from PreviewPolygonRowsFacts import FUNCTIONS as PREVIEW_POLYGON_ROWS_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_POLYGON_ROWS_FUNCTIONS)

from PreviewPolygonEdgesFacts import FUNCTIONS as PREVIEW_POLYGON_EDGES_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_POLYGON_EDGES_FUNCTIONS)

from PreviewPolygonPreparationFacts import FUNCTIONS as PREVIEW_POLYGON_PREPARATION_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_POLYGON_PREPARATION_FUNCTIONS)

from PreviewInsideFaceStreamFacts import FUNCTIONS as PREVIEW_INSIDE_FACE_STREAM_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_INSIDE_FACE_STREAM_FUNCTIONS)

from PreviewClipUnwindFacts import FUNCTIONS as PREVIEW_CLIP_UNWIND_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_CLIP_UNWIND_FUNCTIONS)

from PreviewClipTailFacts import FUNCTIONS as PREVIEW_CLIP_TAIL_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_CLIP_TAIL_FUNCTIONS)

from PreviewClipProductDifferenceFacts import FUNCTIONS as PREVIEW_CLIP_PRODUCT_DIFFERENCES_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_CLIP_PRODUCT_DIFFERENCES_FUNCTIONS)

from PreviewClipProductBuilderFacts import FUNCTIONS as PREVIEW_CLIP_PRODUCT_BUILDERS_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_CLIP_PRODUCT_BUILDERS_FUNCTIONS)

from PreviewClipDivisionFacts import FUNCTIONS as PREVIEW_CLIP_DIVISION_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_CLIP_DIVISION_FUNCTIONS)

from PreviewClipIntersectionFacts import FUNCTIONS as PREVIEW_CLIP_INTERSECTIONS_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_CLIP_INTERSECTIONS_FUNCTIONS)

from PreviewClipCaseFacts import FUNCTIONS as PREVIEW_CLIP_CASES_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_CLIP_CASES_FUNCTIONS)

from PreviewClipDispatchFacts import FUNCTIONS as PREVIEW_CLIP_DISPATCH_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_CLIP_DISPATCH_FUNCTIONS)

from PreviewClipPolygonFacts import FUNCTIONS as PREVIEW_CLIP_POLYGON_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_CLIP_POLYGON_FUNCTIONS)

from PreviewClippedFaceStreamFacts import FUNCTIONS as PREVIEW_CLIPPED_FACE_STREAM_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_CLIPPED_FACE_STREAM_FUNCTIONS)

from PreviewQueueRenderFacts import FUNCTIONS as PREVIEW_QUEUE_RENDER_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_QUEUE_RENDER_FUNCTIONS)

from PreviewFrameFacts import FUNCTIONS as PREVIEW_FRAME_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_FRAME_FUNCTIONS)

from ShipPreviewCallbackFacts import FUNCTIONS as SHIP_PREVIEW_CALLBACK_FUNCTIONS
FUNCTIONS['Station'].update(SHIP_PREVIEW_CALLBACK_FUNCTIONS)

from ShipModelActionFacts import FUNCTIONS as SHIPMODELACTIONSSTATION_FUNCTIONS
FUNCTIONS['Station'].update(SHIPMODELACTIONSSTATION_FUNCTIONS)

from HelpTextSelectorFacts import FUNCTIONS as HELP_TEXT_SELECTOR_FUNCTIONS
FUNCTIONS['Help'].update(HELP_TEXT_SELECTOR_FUNCTIONS)

from HelpLineIndexFacts import FUNCTIONS as HELP_LINE_INDEX_FUNCTIONS
FUNCTIONS['Help'].update(HELP_LINE_INDEX_FUNCTIONS)

from HelpTextOutputFacts import FUNCTIONS as HELP_TEXT_OUTPUT_FUNCTIONS
FUNCTIONS['Help'].update(HELP_TEXT_OUTPUT_FUNCTIONS)

from StationHelpCallFacts import FUNCTIONS as STATIONHELPCALLS_FUNCTIONS
FUNCTIONS['Station'].update(STATIONHELPCALLS_FUNCTIONS)

from HelpPanelDrawFacts import FUNCTIONS as HELPPANELDRAWS_FUNCTIONS
FUNCTIONS['Station'].update(HELPPANELDRAWS_FUNCTIONS)

from HelpPanelActionFacts import FUNCTIONS as HELPPANELACTIONS_FUNCTIONS
FUNCTIONS['Station'].update(HELPPANELACTIONS_FUNCTIONS)

from EquipmentInfoFacts import FUNCTIONS as EQUIPMENTINFO_FUNCTIONS
FUNCTIONS['Station'].update(EQUIPMENTINFO_FUNCTIONS)

from KeyLabelFacts import FUNCTIONS as KEYLABEL_FUNCTIONS
FUNCTIONS['Station'].update(KEYLABEL_FUNCTIONS)

from SettingsRowPanelFacts import FUNCTIONS as SETTINGSROWPANELS_FUNCTIONS
FUNCTIONS['Station'].update(SETTINGSROWPANELS_FUNCTIONS)

from SettingsPanelActionFacts import FUNCTIONS as SETTINGSPANELACTIONS_FUNCTIONS
FUNCTIONS['Station'].update(SETTINGSPANELACTIONS_FUNCTIONS)

from PackedWordAndActionReturnFacts import FUNCTIONS as PACKEDWORDANDACTIONRETURN_FUNCTIONS
FUNCTIONS['Station'].update(PACKEDWORDANDACTIONRETURN_FUNCTIONS)

from PassivePanelHoverFacts import FUNCTIONS as PASSIVEPANELHOVERS_FUNCTIONS
FUNCTIONS['Station'].update(PASSIVEPANELHOVERS_FUNCTIONS)

from HelpNewsOpeningFacts import FUNCTIONS as HELPNEWSOPENING_FUNCTIONS
FUNCTIONS['Station'].update(HELPNEWSOPENING_FUNCTIONS)

from ModelTradeModeFacts import FUNCTIONS as MODELTRADEMODE_FUNCTIONS
FUNCTIONS['Station'].update(MODELTRADEMODE_FUNCTIONS)

from EquipmentTradeModeFacts import FUNCTIONS as EQUIPMENTTRADEMODE_FUNCTIONS
FUNCTIONS['Station'].update(EQUIPMENTTRADEMODE_FUNCTIONS)

from EquipmentListSetupFacts import FUNCTIONS as EQUIPMENTLISTSETUP_FUNCTIONS
FUNCTIONS['Station'].update(EQUIPMENTLISTSETUP_FUNCTIONS)

from MapPanelOpeningFacts import FUNCTIONS as MAPPANELOPENING_FUNCTIONS
FUNCTIONS['Station'].update(MAPPANELOPENING_FUNCTIONS)

from WelcomePanelFacts import FUNCTIONS as WELCOMEPANEL_FUNCTIONS
FUNCTIONS['Station'].update(WELCOMEPANEL_FUNCTIONS)

from PassivePanelActionFacts import FUNCTIONS as PASSIVEPANELACTIONS_FUNCTIONS
FUNCTIONS['Station'].update(PASSIVEPANELACTIONS_FUNCTIONS)

from EquipmentListPanelFacts import FUNCTIONS as EQUIPMENTLISTPANELS_FUNCTIONS
FUNCTIONS['Station'].update(EQUIPMENTLISTPANELS_FUNCTIONS)

from EquipmentListHoverFacts import FUNCTIONS as EQUIPMENTLISTHOVER_FUNCTIONS
FUNCTIONS['Station'].update(EQUIPMENTLISTHOVER_FUNCTIONS)

from SaveSlotProtocolFacts import FUNCTIONS as SAVESLOTPROTOCOL_FUNCTIONS
FUNCTIONS['Station'].update(SAVESLOTPROTOCOL_FUNCTIONS)

from SaveSlotPanelFacts import FUNCTIONS as SAVESLOTPANELS_FUNCTIONS
FUNCTIONS['Station'].update(SAVESLOTPANELS_FUNCTIONS)

from SystemMapActionFacts import FUNCTIONS as SYSTEMMAPACTION_FUNCTIONS
FUNCTIONS['Station'].update(SYSTEMMAPACTION_FUNCTIONS)

from ShipTradeActionFacts import FUNCTIONS as SHIPTRADEACTION_FUNCTIONS
FUNCTIONS['Station'].update(SHIPTRADEACTION_FUNCTIONS)

from EquipmentListActionFacts import FUNCTIONS as EQUIPMENTLISTACTION_FUNCTIONS
FUNCTIONS['Station'].update(EQUIPMENTLISTACTION_FUNCTIONS)

from MissionPanelActionFacts import FUNCTIONS as MISSIONPANELACTIONS_FUNCTIONS
FUNCTIONS['Station'].update(MISSIONPANELACTIONS_FUNCTIONS)

from ListHoverAdapterFacts import FUNCTIONS as LISTHOVERADAPTERS_FUNCTIONS
FUNCTIONS['Station'].update(LISTHOVERADAPTERS_FUNCTIONS)

from DeferredActionAdapterFacts import FUNCTIONS as DEFERREDACTIONADAPTERS_FUNCTIONS
FUNCTIONS['Station'].update(DEFERREDACTIONADAPTERS_FUNCTIONS)

from TradeButtonActionFacts import FUNCTIONS as TRADEBUTTONACTIONS_FUNCTIONS
FUNCTIONS['Station'].update(TRADEBUTTONACTIONS_FUNCTIONS)

from FlightButtonFacts import FUNCTIONS as FLIGHTBUTTON_FUNCTIONS
FUNCTIONS['Station'].update(FLIGHTBUTTON_FUNCTIONS)

from ContractMapFacts import FUNCTIONS as CONTRACTMAP_FUNCTIONS
FUNCTIONS['Station'].update(CONTRACTMAP_FUNCTIONS)

from CounterEventFacts import FUNCTIONS as COUNTEREVENT_FUNCTIONS
FUNCTIONS['Station'].update(COUNTEREVENT_FUNCTIONS)

from PanelOpenAdapterFacts import FUNCTIONS as PANELOPENADAPTERS_FUNCTIONS
FUNCTIONS['Station'].update(PANELOPENADAPTERS_FUNCTIONS)

from StopMusicFacts import FUNCTIONS as STOPMUSIC_FUNCTIONS
FUNCTIONS['Station'].update(STOPMUSIC_FUNCTIONS)

from StatusPanelActionFacts import FUNCTIONS as STATUSPANELACTION_FUNCTIONS
FUNCTIONS['Station'].update(STATUSPANELACTION_FUNCTIONS)

from UnpackResourceFacts import FUNCTIONS as UNPACKRESOURCE_FUNCTIONS
FUNCTIONS['Station'].update(UNPACKRESOURCE_FUNCTIONS)

from MainLoopExecutionFacts import FUNCTIONS as MAINLOOPEXECUTION_FUNCTIONS
FUNCTIONS['Station'].update(MAINLOOPEXECUTION_FUNCTIONS)

from MusicEnvelopeStagingFacts import FUNCTIONS as MUSIC_ENVELOPE_FUNCTIONS
FUNCTIONS['Music'].update(MUSIC_ENVELOPE_FUNCTIONS)

from MusicEnvelopeCommandFacts import FUNCTIONS as MUSIC_ENVELOPE_COMMAND_FUNCTIONS
FUNCTIONS['Music'].update(MUSIC_ENVELOPE_COMMAND_FUNCTIONS)

from MusicChannelAStagingFacts import FUNCTIONS as MUSICCHANNELASTAGING_FUNCTIONS
FUNCTIONS['Music'].update(MUSICCHANNELASTAGING_FUNCTIONS)

from MusicChannelBStagingFacts import FUNCTIONS as MUSICCHANNELBSTAGING_FUNCTIONS
FUNCTIONS['Music'].update(MUSICCHANNELBSTAGING_FUNCTIONS)

from MusicChannelBRowFacts import FUNCTIONS as MUSICCHANNELBROW_FUNCTIONS
FUNCTIONS['Music'].update(MUSICCHANNELBROW_FUNCTIONS)

from MusicAyOutputFacts import FUNCTIONS as MUSIC_AY_OUTPUT_FUNCTIONS
FUNCTIONS['Music'].update(MUSIC_AY_OUTPUT_FUNCTIONS)

from MusicEffectFacts import FUNCTIONS as MUSIC_EFFECT_FUNCTIONS
FUNCTIONS['Music'].update(MUSIC_EFFECT_FUNCTIONS)

from MusicSynthesisFacts import FUNCTIONS as MUSIC_SYNTHESIS_FUNCTIONS
FUNCTIONS['Music'].update(MUSIC_SYNTHESIS_FUNCTIONS)

from MusicChannelARowFacts import FUNCTIONS as MUSICCHANNELAROW_FUNCTIONS
FUNCTIONS['Music'].update(MUSICCHANNELAROW_FUNCTIONS)

from MusicPatternFacts import FUNCTIONS as MUSIC_PATTERN_FUNCTIONS
FUNCTIONS['Music'].update(MUSIC_PATTERN_FUNCTIONS)

from MusicAdvanceAFacts import FUNCTIONS as MUSICADVANCEA_FUNCTIONS
FUNCTIONS['Music'].update(MUSICADVANCEA_FUNCTIONS)

from MusicInitializationFacts import FUNCTIONS as MUSIC_INITIALIZATION_FUNCTIONS
FUNCTIONS['Music'].update(MUSIC_INITIALIZATION_FUNCTIONS)

from ControlsTextQueueFacts import FUNCTIONS as CONTROLS_TEXT_QUEUE_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_TEXT_QUEUE_FUNCTIONS)

from ActionTextQueueFacts import FUNCTIONS as ACTION_TEXT_QUEUE_FUNCTIONS
FUNCTIONS['Action'].update({a: value for a, value in ACTION_TEXT_QUEUE_FUNCTIONS.items() if not value[0].startswith('Unknown')})

from ControlsTextDisplayFacts import FUNCTIONS as CONTROLS_TEXT_DISPLAY_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_TEXT_DISPLAY_FUNCTIONS)

from ControlsBcdCounterFacts import FUNCTIONS as CONTROLS_BCD_COUNTER_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_BCD_COUNTER_FUNCTIONS)

from ControlsMarkerFacts import FUNCTIONS as CONTROLS_MARKER_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_MARKER_FUNCTIONS)

from ControlsBufferCopyFacts import FUNCTIONS as CONTROLS_BUFFER_COPY_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_BUFFER_COPY_FUNCTIONS)

from ControlsBufferPointsFacts import FUNCTIONS as CONTROLS_BUFFER_POINTS_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_BUFFER_POINTS_FUNCTIONS)

from ControlsDivisionFacts import FUNCTIONS as CONTROLS_DIVISION_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_DIVISION_FUNCTIONS)

from ControlsSpanMasksFacts import FUNCTIONS as CONTROLS_SPAN_MASKS_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_SPAN_MASKS_FUNCTIONS)

from ControlsPointRespawnFacts import FUNCTIONS as CONTROLS_POINT_RESPAWN_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_POINT_RESPAWN_FUNCTIONS)

from ControlsPointMotionFacts import FUNCTIONS as CONTROLS_POINT_MOTION_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_POINT_MOTION_FUNCTIONS)

from ControlsEvenSpanFacts import FUNCTIONS as CONTROLS_EVEN_SPAN_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_EVEN_SPAN_FUNCTIONS)

from ControlsInteriorRowsFacts import FUNCTIONS as CONTROLS_INTERIOR_ROWS_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_INTERIOR_ROWS_FUNCTIONS)

# Самостоятельные хвосты после RET арифметических входов, исходные адреса сохранены.
FUNCTIONS['Controls'].update({0xD314: ('UnknownD314', 'Unknown, назначение этого фрагмента ещё не установлено'), 0xD633: ('UnknownD633', 'Unknown, назначение этого фрагмента ещё не установлено')})

from ControlsSquaresFacts import FUNCTIONS as CONTROLS_SQUARES_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_SQUARES_FUNCTIONS)

from ControlsRasterStepFacts import FUNCTIONS as CONTROLS_RASTER_STEP_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_RASTER_STEP_FUNCTIONS)

from ControlsComponentCompareFacts import FUNCTIONS as CONTROLS_COMPONENT_COMPARE_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_COMPONENT_COMPARE_FUNCTIONS)

from ControlsSmallMasksFacts import FUNCTIONS as CONTROLS_SMALL_MASKS_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_SMALL_MASKS_FUNCTIONS)

from ControlsSmallBodiesFacts import FUNCTIONS as CONTROLS_SMALL_BODIES_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_SMALL_BODIES_FUNCTIONS)

from ControlsCircleSetupFacts import FUNCTIONS as CONTROLS_CIRCLE_SETUP_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_CIRCLE_SETUP_FUNCTIONS)

# Отдельный вход отсечения после хвостового JP построителя масок, адреса сохранены.
FUNCTIONS['Controls'].update({0xD340: ('UnknownD340', 'Unknown, назначение этого фрагмента ещё не установлено')})

from ControlsCircleSpanFacts import FUNCTIONS as CONTROLS_CIRCLE_SPAN_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_CIRCLE_SPAN_FUNCTIONS)

from ControlsWordRandomFacts import FUNCTIONS as CONTROLS_WORD_RANDOM_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_WORD_RANDOM_FUNCTIONS)

from ActionRegionTypeFacts import FUNCTIONS as ACTION_REGION_TYPE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_REGION_TYPE_FUNCTIONS)

from ControlsSeededParametersFacts import FUNCTIONS as CONTROLS_SEEDED_PARAMETERS_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_SEEDED_PARAMETERS_FUNCTIONS)

from ControlsParameterTablesFacts import FUNCTIONS as CONTROLS_PARAMETER_TABLES_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_PARAMETER_TABLES_FUNCTIONS)

from ActionApplyParametersFacts import FUNCTIONS as ACTION_APPLY_PARAMETERS_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_APPLY_PARAMETERS_FUNCTIONS)

# Самостоятельный вход AC44 после RET AC43, проверены реальные OUT и страницы.
FUNCTIONS['Action'].update({0xAC44: ('UnknownAC44', 'Unknown, назначение этого фрагмента ещё не установлено')})

from ActionParameterActivationFacts import FUNCTIONS as ACTION_PARAMETER_ACTIVATION_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_PARAMETER_ACTIVATION_FUNCTIONS)

from ControlsParameterActivationFacts import FUNCTIONS as CONTROLS_PARAMETER_ACTIVATION_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_PARAMETER_ACTIVATION_FUNCTIONS)

from ControlsThreeRowGlyphFacts import FUNCTIONS as CONTROLS_THREE_ROW_GLYPH_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_THREE_ROW_GLYPH_FUNCTIONS)

from ControlsGlyphIndicatorsFacts import FUNCTIONS as CONTROLS_GLYPH_INDICATORS_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_GLYPH_INDICATORS_FUNCTIONS)

from ControlsSixRowGaugeFacts import FUNCTIONS as CONTROLS_SIX_ROW_GAUGE_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_SIX_ROW_GAUGE_FUNCTIONS)

from ActionGaugeWrapperFacts import FUNCTIONS as ACTION_GAUGE_WRAPPER_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_GAUGE_WRAPPER_FUNCTIONS)

from ActionPreferredByteFacts import FUNCTIONS as ACTION_PREFERRED_BYTE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_PREFERRED_BYTE_FUNCTIONS)

from ActionPanelGaugesFacts import FUNCTIONS as ACTION_PANEL_GAUGES_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_PANEL_GAUGES_FUNCTIONS)

from ActionNearZeroWordFacts import FUNCTIONS as ACTION_NEAR_ZERO_WORD_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_NEAR_ZERO_WORD_FUNCTIONS)

from ActionKeyScanFrameFacts import FUNCTIONS as ACTION_KEY_SCAN_FRAME_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_KEY_SCAN_FRAME_FUNCTIONS)

from ActionIgnoreKeyFacts import FUNCTIONS as ACTION_IGNORE_KEY_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_IGNORE_KEY_FUNCTIONS)

from ActionMissileStockFacts import FUNCTIONS as ACTION_MISSILE_STOCK_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_MISSILE_STOCK_FUNCTIONS)

from ActionMissileLaunchFacts import FUNCTIONS as ACTION_MISSILE_LAUNCH_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_MISSILE_LAUNCH_FUNCTIONS)

from ActionMissileConsumeFacts import FUNCTIONS as ACTION_MISSILE_CONSUME_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_MISSILE_CONSUME_FUNCTIONS)

from ActionTypeDeltaFacts import FUNCTIONS as ACTION_TYPE_DELTA_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_TYPE_DELTA_FUNCTIONS)

from ActionRecordIndexFacts import FUNCTIONS as ACTION_RECORD_INDEX_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RECORD_INDEX_FUNCTIONS)

from ActionRecordSearchFacts import FUNCTIONS as ACTION_RECORD_SEARCH_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RECORD_SEARCH_FUNCTIONS)

from ActionRecordIteratorFacts import FUNCTIONS as ACTION_RECORD_ITERATOR_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RECORD_ITERATOR_FUNCTIONS)

from ActionPatchSwapFacts import FUNCTIONS as ACTION_PATCH_SWAP_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_PATCH_SWAP_FUNCTIONS)

from ActionScaledMultiplyFacts import FUNCTIONS as ACTION_SCALED_MULTIPLY_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_SCALED_MULTIPLY_FUNCTIONS)

from ActionPatchedVectorFacts import FUNCTIONS as ACTION_PATCHED_VECTOR_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_PATCHED_VECTOR_FUNCTIONS)

from ActionVectorWrapperFacts import FUNCTIONS as ACTION_VECTOR_WRAPPER_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_VECTOR_WRAPPER_FUNCTIONS)

from ActionMissileCreationFacts import FUNCTIONS as ACTION_MISSILE_CREATION_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_MISSILE_CREATION_FUNCTIONS)

from ActionMissileRequestsFacts import FUNCTIONS as ACTION_MISSILE_REQUESTS_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_MISSILE_REQUESTS_FUNCTIONS)

from ActionAyEffectsFacts import FUNCTIONS as ACTION_AY_EFFECTS_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_AY_EFFECTS_FUNCTIONS)

from ActionRecordLinkEventFacts import FUNCTIONS as ACTION_RECORD_LINK_EVENT_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RECORD_LINK_EVENT_FUNCTIONS)

from ActionProjectedCaptureFacts import FUNCTIONS as ACTION_PROJECTED_CAPTURE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_PROJECTED_CAPTURE_FUNCTIONS)

from ActionLogarithmTableFacts import FUNCTIONS as ACTION_LOGARITHM_TABLE_FUNCTIONS
FUNCTIONS['ActionBoot'].update(ACTION_LOGARITHM_TABLE_FUNCTIONS)

from ActionExponentialTableFacts import FUNCTIONS as ACTION_EXPONENTIAL_TABLE_FUNCTIONS
FUNCTIONS['ActionBoot'].update(ACTION_EXPONENTIAL_TABLE_FUNCTIONS)

from ActionLogRatioFacts import FUNCTIONS as ACTION_LOG_RATIO_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_LOG_RATIO_FUNCTIONS)

from ActionObjectHeaderFacts import FUNCTIONS as ACTION_OBJECT_HEADER_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_OBJECT_HEADER_FUNCTIONS)

from ActionScaleHeaderFacts import FUNCTIONS as ACTION_SCALE_HEADER_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_SCALE_HEADER_FUNCTIONS)

from ActionProjectedBoundsFacts import FUNCTIONS as ACTION_PROJECTED_BOUNDS_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_PROJECTED_BOUNDS_FUNCTIONS)

from ActionProjectionClipFacts import FUNCTIONS as ACTION_PROJECTION_CLIP_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_PROJECTION_CLIP_FUNCTIONS)

from ActionVectorReverseFacts import FUNCTIONS as ACTION_VECTOR_REVERSE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_VECTOR_REVERSE_FUNCTIONS)

from ActionStationTransferFacts import FUNCTIONS as ACTION_STATION_TRANSFER_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_STATION_TRANSFER_FUNCTIONS)

from ActionCloseRecordFacts import FUNCTIONS as ACTION_CLOSE_RECORD_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLOSE_RECORD_FUNCTIONS)

from ActionCloseBoundsFacts import FUNCTIONS as ACTION_CLOSE_BOUNDS_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLOSE_BOUNDS_FUNCTIONS)

from ActionAimFollowFacts import FUNCTIONS as ACTION_AIM_FOLLOW_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_AIM_FOLLOW_FUNCTIONS)

from ActionRenderQueueInsertFacts import FUNCTIONS as ACTION_RENDER_QUEUE_INSERT_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RENDER_QUEUE_INSERT_FUNCTIONS)

from ActionRenderContinuationFacts import FUNCTIONS as ACTION_RENDER_CONTINUATION_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RENDER_CONTINUATION_FUNCTIONS)

from ActionRenderQueueControlFacts import FUNCTIONS as ACTION_RENDER_QUEUE_CONTROL_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RENDER_QUEUE_CONTROL_FUNCTIONS)

from ActionRenderCoefficientsFacts import FUNCTIONS as ACTION_RENDER_COEFFICIENTS_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RENDER_COEFFICIENTS_FUNCTIONS)

from ActionRenderMatrixFacts import FUNCTIONS as ACTION_RENDER_MATRIX_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RENDER_MATRIX_FUNCTIONS)

from ActionObjectCopyFacts import FUNCTIONS as ACTION_OBJECT_COPY_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_OBJECT_COPY_FUNCTIONS)

from ActionPerspectiveFacts import FUNCTIONS as ACTION_PERSPECTIVE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_PERSPECTIVE_FUNCTIONS)

from ActionVertexGroupFacts import FUNCTIONS as ACTION_VERTEX_GROUP_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_VERTEX_GROUP_FUNCTIONS)

from ActionVertexProductsFacts import FUNCTIONS as ACTION_VERTEX_PRODUCTS_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_VERTEX_PRODUCTS_FUNCTIONS)

from ActionObjectVerticesFacts import FUNCTIONS as ACTION_OBJECT_VERTICES_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_OBJECT_VERTICES_FUNCTIONS)

from ActionVertexAbortFacts import FUNCTIONS as ACTION_VERTEX_ABORT_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_VERTEX_ABORT_FUNCTIONS)

from ActionVertexCodesFacts import FUNCTIONS as ACTION_VERTEX_CODES_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_VERTEX_CODES_FUNCTIONS)

from ActionListedCodesFacts import FUNCTIONS as ACTION_LISTED_CODES_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_LISTED_CODES_FUNCTIONS)

from ActionSignedMultiplyFacts import FUNCTIONS as ACTION_SIGNED_MULTIPLY_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_SIGNED_MULTIPLY_FUNCTIONS)

from ActionFaceOrientationFacts import FUNCTIONS as ACTION_FACE_ORIENTATION_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_FACE_ORIENTATION_FUNCTIONS)

from ActionSignedDivisionFacts import FUNCTIONS as ACTION_SIGNED_DIVISION_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_SIGNED_DIVISION_FUNCTIONS)

from ActionClipProductsFacts import FUNCTIONS as ACTION_CLIP_PRODUCTS_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLIP_PRODUCTS_FUNCTIONS)

from ActionClipIntersectionsFacts import FUNCTIONS as ACTION_CLIP_INTERSECTIONS_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLIP_INTERSECTIONS_FUNCTIONS)

from ActionClipComparisonsFacts import FUNCTIONS as ACTION_CLIP_COMPARISONS_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLIP_COMPARISONS_FUNCTIONS)

from ActionClipPointWritersFacts import FUNCTIONS as ACTION_CLIP_POINT_WRITERS_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLIP_POINT_WRITERS_FUNCTIONS)

from ActionClipCasesFacts import FUNCTIONS as ACTION_CLIP_CASES_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLIP_CASES_FUNCTIONS)

from ActionPolygonFacts import FUNCTIONS as ACTION_POLYGON_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_POLYGON_FUNCTIONS)

from ActionSingleEdgeFacts import FUNCTIONS as ACTION_SINGLE_EDGE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_SINGLE_EDGE_FUNCTIONS)

from ActionLineRasterFacts import FUNCTIONS as ACTION_LINE_RASTER_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_LINE_RASTER_FUNCTIONS)

from ActionPolygonPreparationFacts import FUNCTIONS as ACTION_POLYGON_PREPARATION_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_POLYGON_PREPARATION_FUNCTIONS)

from ActionPolygonRowSelectionFacts import FUNCTIONS as ACTION_POLYGON_ROW_SELECTION_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_POLYGON_ROW_SELECTION_FUNCTIONS)

from ActionPolygonLeftEdgeFacts import FUNCTIONS as ACTION_POLYGON_LEFT_EDGE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_POLYGON_LEFT_EDGE_FUNCTIONS)

from ActionPolygonRightShortStepFacts import FUNCTIONS as ACTION_POLYGON_RIGHT_SHORT_STEP_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_POLYGON_RIGHT_SHORT_STEP_FUNCTIONS)

from ActionPolygonRightEdgeFacts import FUNCTIONS as ACTION_POLYGON_RIGHT_EDGE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_POLYGON_RIGHT_EDGE_FUNCTIONS)

from ActionPolygonFillRowsFacts import FUNCTIONS as ACTION_POLYGON_FILL_ROWS_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_POLYGON_FILL_ROWS_FUNCTIONS)

from ActionPolygonSelectRightFacts import FUNCTIONS as ACTION_POLYGON_SELECT_RIGHT_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_POLYGON_SELECT_RIGHT_FUNCTIONS)

from ActionPolygonWrapLeftFacts import FUNCTIONS as ACTION_POLYGON_WRAP_LEFT_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_POLYGON_WRAP_LEFT_FUNCTIONS)

from ActionPolygonWrapRightFacts import FUNCTIONS as ACTION_POLYGON_WRAP_RIGHT_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_POLYGON_WRAP_RIGHT_FUNCTIONS)

from ActionPolygonWrapLeftTopFacts import FUNCTIONS as ACTION_POLYGON_WRAP_LEFT_TOP_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_POLYGON_WRAP_LEFT_TOP_FUNCTIONS)

from ActionPolygonWrapRightTopFacts import FUNCTIONS as ACTION_POLYGON_WRAP_RIGHT_TOP_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_POLYGON_WRAP_RIGHT_TOP_FUNCTIONS)

from ActionPolygonReturnFacts import FUNCTIONS as ACTION_POLYGON_RETURN_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_POLYGON_RETURN_FUNCTIONS)

from ActionPacketRendererFacts import FUNCTIONS as ACTION_PACKET_RENDERER_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_PACKET_RENDERER_FUNCTIONS)

from ActionClippedPacketRendererFacts import FUNCTIONS as ACTION_CLIPPED_PACKET_RENDERER_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLIPPED_PACKET_RENDERER_FUNCTIONS)

from ActionQueuedObjectFacts import FUNCTIONS as ACTION_QUEUED_OBJECT_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_QUEUED_OBJECT_FUNCTIONS)

from ActionWorkBufferFacts import FUNCTIONS as ACTION_WORK_BUFFER_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_WORK_BUFFER_FUNCTIONS)

from ThreeDOverlayMirrorFacts import FUNCTIONS as THREED_OVERLAY_FUNCTIONS
FUNCTIONS["ThreeD"]=dict(THREED_OVERLAY_FUNCTIONS)

from ActionUnpackFacts import FUNCTIONS as ACTION_UNPACK_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_UNPACK_FUNCTIONS)

from ActionFoldedRandomFacts import FUNCTIONS as ACTION_FOLDED_RANDOM_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_FOLDED_RANDOM_FUNCTIONS)

from ActionRandomClusterFacts import FUNCTIONS as ACTION_RANDOM_CLUSTER_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RANDOM_CLUSTER_FUNCTIONS)

from ActionRecordReuseFacts import FUNCTIONS as ACTION_RECORD_REUSE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RECORD_REUSE_FUNCTIONS)

from ActionOffsetRestoreFacts import FUNCTIONS as ACTION_OFFSET_RESTORE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_OFFSET_RESTORE_FUNCTIONS)

from ActionRecordSelectionFacts import FUNCTIONS as ACTION_RECORD_SELECTION_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RECORD_SELECTION_FUNCTIONS)

from ActionRecordScaleFacts import FUNCTIONS as ACTION_RECORD_SCALE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RECORD_SCALE_FUNCTIONS)

from ActionIYRecordReuseFacts import FUNCTIONS as ACTIONIY_RECORD_REUSE_FUNCTIONS
FUNCTIONS['Action'].update(ACTIONIY_RECORD_REUSE_FUNCTIONS)

from ActionClassReuseFacts import FUNCTIONS as ACTION_CLASS_REUSE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLASS_REUSE_FUNCTIONS)

from ActionRejectRecordFacts import FUNCTIONS as ACTION_REJECT_RECORD_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_REJECT_RECORD_FUNCTIONS)

from ActionRecordWarningReturnFacts import FUNCTIONS as ACTION_RECORD_WARNING_RETURN_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RECORD_WARNING_RETURN_FUNCTIONS)

from ActionRecordUpdateFacts import FUNCTIONS as ACTION_RECORD_UPDATE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RECORD_UPDATE_FUNCTIONS)

from ActionRecordBaseResetFacts import FUNCTIONS as ACTION_RECORD_BASE_RESET_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RECORD_BASE_RESET_FUNCTIONS)

from ActionClass14ReuseFacts import FUNCTIONS as ACTION_CLASS14_REUSE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLASS14_REUSE_FUNCTIONS)

from ActionBankedBufferInitFacts import FUNCTIONS as ACTION_BANKED_BUFFER_INIT_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_BANKED_BUFFER_INIT_FUNCTIONS)

from ActionThirdGlyphPublishFacts import FUNCTIONS as ACTION_THIRD_GLYPH_PUBLISH_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_THIRD_GLYPH_PUBLISH_FUNCTIONS)

from ActionThirdGlyphStackFacts import FUNCTIONS as ACTION_THIRD_GLYPH_STACK_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_THIRD_GLYPH_STACK_FUNCTIONS)

from ActionThirdGlyphVectorFacts import FUNCTIONS as ACTION_THIRD_GLYPH_VECTOR_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_THIRD_GLYPH_VECTOR_FUNCTIONS)

from ActionCachedRootFacts import FUNCTIONS as ACTION_CACHED_ROOT_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CACHED_ROOT_FUNCTIONS)

from ActionComponentEncodingFacts import FUNCTIONS as ACTION_COMPONENT_ENCODING_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_COMPONENT_ENCODING_FUNCTIONS)

from ActionComponentStackFacts import FUNCTIONS as ACTION_COMPONENT_STACK_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_COMPONENT_STACK_FUNCTIONS)

from ActionComponentTransformFacts import FUNCTIONS as ACTION_COMPONENT_TRANSFORM_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_COMPONENT_TRANSFORM_FUNCTIONS)

from ControlsProjectionAlgorithmFacts import FUNCTIONS as CONTROLS_PROJECTION_ALGORITHM_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_PROJECTION_ALGORITHM_FUNCTIONS)

from ControlsProjectionGateFacts import FUNCTIONS as CONTROLS_PROJECTION_GATE_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_PROJECTION_GATE_FUNCTIONS)

from ActionClassDispatchFacts import FUNCTIONS as ACTION_CLASS_DISPATCH_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLASS_DISPATCH_FUNCTIONS)

from ActionLinkOverrideFacts import FUNCTIONS as ACTION_LINK_OVERRIDE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_LINK_OVERRIDE_FUNCTIONS)

from ActionRecordsExcept6And7Facts import FUNCTIONS as ACTION_RECORDS_EXCEPT6_AND7_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RECORDS_EXCEPT6_AND7_FUNCTIONS)

from ActionRecords6Or7Facts import FUNCTIONS as ACTION_RECORDS6_OR7_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RECORDS6_OR7_FUNCTIONS)

from ActionRecords5Or14Facts import FUNCTIONS as ACTION_RECORDS5_OR14_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RECORDS5_OR14_FUNCTIONS)

from ActionRandomFilteredRecordFacts import FUNCTIONS as ACTION_RANDOM_FILTERED_RECORD_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RANDOM_FILTERED_RECORD_FUNCTIONS)

from ActionClass9LinkFacts import FUNCTIONS as ACTION_CLASS9_LINK_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLASS9_LINK_FUNCTIONS)

from ActionIgnoredClassesFacts import FUNCTIONS as ACTION_IGNORED_CLASSES_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_IGNORED_CLASSES_FUNCTIONS)

from ActionClass0LinkFacts import FUNCTIONS as ACTION_CLASS0_LINK_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLASS0_LINK_FUNCTIONS)

from ActionPreferredApplyFacts import FUNCTIONS as ACTION_PREFERRED_APPLY_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_PREFERRED_APPLY_FUNCTIONS)

from ActionPreferredChanceFacts import FUNCTIONS as ACTION_PREFERRED_CHANCE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_PREFERRED_CHANCE_FUNCTIONS)

from ActionPreferredZeroBridgeFacts import FUNCTIONS as ACTION_PREFERRED_ZERO_BRIDGE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_PREFERRED_ZERO_BRIDGE_FUNCTIONS)

from ActionPreferredSevenBridgeFacts import FUNCTIONS as ACTION_PREFERRED_SEVEN_BRIDGE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_PREFERRED_SEVEN_BRIDGE_FUNCTIONS)

from ActionPreferredDispatchFacts import FUNCTIONS as ACTION_PREFERRED_DISPATCH_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_PREFERRED_DISPATCH_FUNCTIONS)

from ActionAbsSigned32Facts import FUNCTIONS as ACTION_ABS_SIGNED32_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_ABS_SIGNED32_FUNCTIONS)

from ActionContextWordPairsFacts import FUNCTIONS as ACTION_CONTEXT_WORD_PAIRS_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CONTEXT_WORD_PAIRS_FUNCTIONS)

from ActionVectorHighMaximumFacts import FUNCTIONS as ACTION_VECTOR_HIGH_MAXIMUM_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_VECTOR_HIGH_MAXIMUM_FUNCTIONS)

from ActionSignedRatioCodeFacts import FUNCTIONS as ACTION_SIGNED_RATIO_CODE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_SIGNED_RATIO_CODE_FUNCTIONS)

from ActionHalfDeltaCodesFacts import FUNCTIONS as ACTION_HALF_DELTA_CODES_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_HALF_DELTA_CODES_FUNCTIONS)

from ActionRecordCodeStepFacts import FUNCTIONS as ACTION_RECORD_CODE_STEP_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RECORD_CODE_STEP_FUNCTIONS)

from ActionClass3LinkCountFacts import FUNCTIONS as ACTION_CLASS3_LINK_COUNT_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLASS3_LINK_COUNT_FUNCTIONS)

from ActionFoldedNearWordsFacts import FUNCTIONS as ACTION_FOLDED_NEAR_WORDS_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_FOLDED_NEAR_WORDS_FUNCTIONS)

from ActionClampVectorWordsFacts import FUNCTIONS as ACTION_CLAMP_VECTOR_WORDS_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLAMP_VECTOR_WORDS_FUNCTIONS)

from ActionWideTargetStepFacts import FUNCTIONS as ACTION_WIDE_TARGET_STEP_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_WIDE_TARGET_STEP_FUNCTIONS)

from ActionNearVectorSearchFacts import FUNCTIONS as ACTION_NEAR_VECTOR_SEARCH_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_NEAR_VECTOR_SEARCH_FUNCTIONS)

from ActionSelectWideTargetFacts import FUNCTIONS as ACTION_SELECT_WIDE_TARGET_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_SELECT_WIDE_TARGET_FUNCTIONS)

from ActionControlDecayFacts import FUNCTIONS as ACTION_CONTROL_DECAY_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CONTROL_DECAY_FUNCTIONS)

from ActionKeyTurnNegativeFacts import FUNCTIONS as ACTION_KEY_TURN_NEGATIVE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_KEY_TURN_NEGATIVE_FUNCTIONS)

from ActionKeyTurnPositiveFacts import FUNCTIONS as ACTION_KEY_TURN_POSITIVE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_KEY_TURN_POSITIVE_FUNCTIONS)

from ActionKeyXNegativeFacts import FUNCTIONS as ACTION_KEYX_NEGATIVE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_KEYX_NEGATIVE_FUNCTIONS)

from ActionKeyXPositiveFacts import FUNCTIONS as ACTION_KEYX_POSITIVE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_KEYX_POSITIVE_FUNCTIONS)

from ActionKeyYNegativeFacts import FUNCTIONS as ACTION_KEYY_NEGATIVE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_KEYY_NEGATIVE_FUNCTIONS)

from ActionKeyYPositiveFacts import FUNCTIONS as ACTION_KEYY_POSITIVE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_KEYY_POSITIVE_FUNCTIONS)

from ActionKeyGaugeIncreaseFacts import FUNCTIONS as ACTION_KEY_GAUGE_INCREASE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_KEY_GAUGE_INCREASE_FUNCTIONS)

from ActionKeyGaugeDecreaseFacts import FUNCTIONS as ACTION_KEY_GAUGE_DECREASE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_KEY_GAUGE_DECREASE_FUNCTIONS)

from ActionBankedCallbackReturnFacts import FUNCTIONS as ACTION_BANKED_CALLBACK_RETURN_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_BANKED_CALLBACK_RETURN_FUNCTIONS)

from ActionBankedCallbackFacts import FUNCTIONS as ACTION_BANKED_CALLBACK_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_BANKED_CALLBACK_FUNCTIONS)

from ControlsCircleInteriorFullFacts import FUNCTIONS as CONTROLS_CIRCLE_INTERIOR_FULL_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_CIRCLE_INTERIOR_FULL_FUNCTIONS)

from ControlsCircleHalfFacts import FUNCTIONS as CONTROLS_CIRCLE_HALF_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_CIRCLE_HALF_FUNCTIONS)

from ControlsStationRelocationFacts import FUNCTIONS as CONTROLS_STATION_RELOCATION_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_STATION_RELOCATION_FUNCTIONS)

from ControlsStationPrepareFacts import FUNCTIONS as CONTROLS_STATION_PREPARE_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_STATION_PREPARE_FUNCTIONS)

from ControlsClippedCircleHalfFacts import FUNCTIONS as CONTROLS_CLIPPED_CIRCLE_HALF_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_CLIPPED_CIRCLE_HALF_FUNCTIONS)

# Левое ядро после отдельного продолжения PUSH-заливки, исходные адреса сохранены.
FUNCTIONS['Controls'].update({0xD73B: ('UnknownD73B', 'Unknown, назначение этого фрагмента ещё не установлено')})

from ControlsCircleKernelsFacts import FUNCTIONS as CONTROLS_CIRCLE_KERNELS_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_CIRCLE_KERNELS_FUNCTIONS)

# Самостоятельный вход 6727 после RET 6726, физическое размещение перенесённого ядра сохранено.
FUNCTIONS['Action'].update({0x6727: ('Unknown6727', 'Unknown, назначение этого фрагмента ещё не установлено')})

from ActionSubtractWorkVectorFacts import FUNCTIONS as ACTION_SUBTRACT_WORK_VECTOR_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_SUBTRACT_WORK_VECTOR_FUNCTIONS)

from ActionRefreshPanelFacts import FUNCTIONS as ACTION_REFRESH_PANEL_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_REFRESH_PANEL_FUNCTIONS)

# Вертикальное сечение после отдельного RET D484, исходные адреса сохранены.
FUNCTIONS['Controls'].update({0xD485: ('UnknownD485', 'Unknown, назначение этого фрагмента ещё не установлено')})

from ControlsVerticalCircleSliceFacts import FUNCTIONS as CONTROLS_VERTICAL_CIRCLE_SLICE_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_VERTICAL_CIRCLE_SLICE_FUNCTIONS)

# Самостоятельный вход после исходной передачи управления, адреса сохранены.
FUNCTIONS['Controls'].update({0xD3DA: ('UnknownD3DA', 'Unknown, назначение этого фрагмента ещё не установлено')})

# Самостоятельный вход после исходной передачи управления, адреса сохранены.
FUNCTIONS['Controls'].update({0xD404: ('UnknownD404', 'Unknown, назначение этого фрагмента ещё не установлено')})

from ControlsHorizontalCircleFacts import FUNCTIONS as CONTROLS_HORIZONTAL_CIRCLE_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_HORIZONTAL_CIRCLE_FUNCTIONS)

from ControlsCornerCircleSliceFacts import FUNCTIONS as CONTROLS_CORNER_CIRCLE_SLICE_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_CORNER_CIRCLE_SLICE_FUNCTIONS)

# Самостоятельный вход после исходной передачи управления, адреса сохранены.
FUNCTIONS['Controls'].update({0xD38C: ('UnknownD38C', 'Unknown, назначение этого фрагмента ещё не установлено')})

from ControlsFullWidthCircleFacts import FUNCTIONS as CONTROLS_FULL_WIDTH_CIRCLE_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_FULL_WIDTH_CIRCLE_FUNCTIONS)

from ControlsLargeCircleFacts import FUNCTIONS as CONTROLS_LARGE_CIRCLE_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_LARGE_CIRCLE_FUNCTIONS)

from ControlsBodyDrawFacts import FUNCTIONS as CONTROLS_BODY_DRAW_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_BODY_DRAW_FUNCTIONS)

from ControlsProjectDrawBodyFacts import FUNCTIONS as CONTROLS_PROJECT_DRAW_BODY_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_PROJECT_DRAW_BODY_FUNCTIONS)

from ActionDrawBankedBodyFacts import FUNCTIONS as ACTION_DRAW_BANKED_BODY_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_DRAW_BANKED_BODY_FUNCTIONS)

from ActionRestoreBodyStackFacts import FUNCTIONS as ACTION_RESTORE_BODY_STACK_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RESTORE_BODY_STACK_FUNCTIONS)

from ActionBodyTransformFacts import FUNCTIONS as ACTION_BODY_TRANSFORM_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_BODY_TRANSFORM_FUNCTIONS)

from ActionObjectOffsetRiseFacts import FUNCTIONS as ACTION_OBJECT_OFFSET_RISE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_OBJECT_OFFSET_RISE_FUNCTIONS)

from ActionObjectOffsetFallFacts import FUNCTIONS as ACTION_OBJECT_OFFSET_FALL_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_OBJECT_OFFSET_FALL_FUNCTIONS)

from ActionObjectPhaseWaitFacts import FUNCTIONS as ACTION_OBJECT_PHASE_WAIT_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_OBJECT_PHASE_WAIT_FUNCTIONS)

from ActionObjectOffsetTransferFacts import FUNCTIONS as ACTION_OBJECT_OFFSET_TRANSFER_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_OBJECT_OFFSET_TRANSFER_FUNCTIONS)

from ActionObjectOffsetVectorFacts import FUNCTIONS as ACTION_OBJECT_OFFSET_VECTOR_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_OBJECT_OFFSET_VECTOR_FUNCTIONS)

from ActionObjectOffsetCoefficientsFacts import FUNCTIONS as ACTION_OBJECT_OFFSET_COEFFICIENTS_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_OBJECT_OFFSET_COEFFICIENTS_FUNCTIONS)

from ActionClass18StateFacts import FUNCTIONS as ACTION_CLASS18_STATE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLASS18_STATE_FUNCTIONS)

from ActionVisualEffectResumeFacts import FUNCTIONS as ACTION_VISUAL_EFFECT_RESUME_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_VISUAL_EFFECT_RESUME_FUNCTIONS)

from ActionWideProjectionLoopFacts import FUNCTIONS as ACTION_WIDE_PROJECTION_LOOP_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_WIDE_PROJECTION_LOOP_FUNCTIONS)

from ActionBankedBasisRotationFacts import FUNCTIONS as ACTION_BANKED_BASIS_ROTATION_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_BANKED_BASIS_ROTATION_FUNCTIONS)

from ActionNonemptyRenderFrameFacts import FUNCTIONS as ACTION_NONEMPTY_RENDER_FRAME_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_NONEMPTY_RENDER_FRAME_FUNCTIONS)

from ActionLargeEffectContinuationFacts import FUNCTIONS as ACTION_LARGE_EFFECT_CONTINUATION_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_LARGE_EFFECT_CONTINUATION_FUNCTIONS)

from ActionLargeEffectEntryFacts import FUNCTIONS as ACTION_LARGE_EFFECT_ENTRY_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_LARGE_EFFECT_ENTRY_FUNCTIONS)

from ActionRecordEffectResumeFacts import FUNCTIONS as ACTION_RECORD_EFFECT_RESUME_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RECORD_EFFECT_RESUME_FUNCTIONS)

from ActionRecordEffectThresholdFacts import FUNCTIONS as ACTION_RECORD_EFFECT_THRESHOLD_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RECORD_EFFECT_THRESHOLD_FUNCTIONS)

from ActionObjectStateReturnFacts import FUNCTIONS as ACTION_OBJECT_STATE_RETURN_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_OBJECT_STATE_RETURN_FUNCTIONS)

from ActionNoiseExitFacts import FUNCTIONS as ACTION_NOISE_EXIT_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_NOISE_EXIT_FUNCTIONS)

from ActionBodyModeTransitionFacts import FUNCTIONS as ACTION_BODY_MODE_TRANSITION_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_BODY_MODE_TRANSITION_FUNCTIONS)

from ActionBodyMotionFacts import FUNCTIONS as ACTION_BODY_MOTION_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_BODY_MOTION_FUNCTIONS)

from ControlsTargetOverlayFacts import FUNCTIONS as CONTROLS_TARGET_OVERLAY_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_TARGET_OVERLAY_FUNCTIONS)

from ActionMotionWithoutKeysFacts import FUNCTIONS as ACTION_MOTION_WITHOUT_KEYS_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_MOTION_WITHOUT_KEYS_FUNCTIONS)

from ControlsRadarLoopFacts import FUNCTIONS as CONTROLS_RADAR_LOOP_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLS_RADAR_LOOP_FUNCTIONS)

from ActionVisualEffectListFacts import FUNCTIONS as ACTION_VISUAL_EFFECT_LIST_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_VISUAL_EFFECT_LIST_FUNCTIONS)

FUNCTIONS['Action'].update({0x7DD4: ('Unknown7DD4', 'Unknown, назначение этого фрагмента ещё не установлено')})

from ActionSpawnRecordFinishFacts import FUNCTIONS as ACTION_SPAWN_RECORD_FINISH_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_SPAWN_RECORD_FINISH_FUNCTIONS)

from ActionSpawnScheduleFacts import FUNCTIONS as ACTION_SPAWN_SCHEDULE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_SPAWN_SCHEDULE_FUNCTIONS)

from ActionOverlayProjectionFacts import FUNCTIONS as ACTION_OVERLAY_PROJECTION_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_OVERLAY_PROJECTION_FUNCTIONS)

from ActionDiagnosticQueueFacts import FUNCTIONS as ACTION_DIAGNOSTIC_QUEUE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_DIAGNOSTIC_QUEUE_FUNCTIONS)

from ActionDeltaRatioFacts import FUNCTIONS as ACTION_DELTA_RATIO_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_DELTA_RATIO_FUNCTIONS)

from ActionDirectDecimalScrollFacts import FUNCTIONS as ACTION_DIRECT_DECIMAL_SCROLL_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_DIRECT_DECIMAL_SCROLL_FUNCTIONS)

from ActionDirectDecimalPlainFacts import FUNCTIONS as ACTION_DIRECT_DECIMAL_PLAIN_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_DIRECT_DECIMAL_PLAIN_FUNCTIONS)

from ActionApproachWordFacts import FUNCTIONS as ACTION_APPROACH_WORD_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_APPROACH_WORD_FUNCTIONS)

from ActionRecordDistanceFacts import FUNCTIONS as ACTION_RECORD_DISTANCE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RECORD_DISTANCE_FUNCTIONS)

from ActionSelectedRecordStepFacts import FUNCTIONS as ACTION_SELECTED_RECORD_STEP_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_SELECTED_RECORD_STEP_FUNCTIONS)

from ActionClass18ProximityFacts import FUNCTIONS as ACTION_CLASS18_PROXIMITY_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLASS18_PROXIMITY_FUNCTIONS)

from ActionSelectClass8Facts import FUNCTIONS as ACTION_SELECT_CLASS8_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_SELECT_CLASS8_FUNCTIONS)

from ActionSelectedRecordProximityFacts import FUNCTIONS as ACTION_SELECTED_RECORD_PROXIMITY_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_SELECTED_RECORD_PROXIMITY_FUNCTIONS)

from ActionClass2LinkFacts import FUNCTIONS as ACTION_CLASS2_LINK_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLASS2_LINK_FUNCTIONS)

from ActionClass5LinkFacts import FUNCTIONS as ACTION_CLASS5_LINK_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLASS5_LINK_FUNCTIONS)

from ActionClass8LinkFacts import FUNCTIONS as ACTION_CLASS8_LINK_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLASS8_LINK_FUNCTIONS)

from ActionClass7LinkFacts import FUNCTIONS as ACTION_CLASS7_LINK_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLASS7_LINK_FUNCTIONS)

from ActionClass6LinkFacts import FUNCTIONS as ACTION_CLASS6_LINK_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLASS6_LINK_FUNCTIONS)

from ActionClass1LinkFacts import FUNCTIONS as ACTION_CLASS1_LINK_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLASS1_LINK_FUNCTIONS)

from ActionClass4LinkFacts import FUNCTIONS as ACTION_CLASS4_LINK_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLASS4_LINK_FUNCTIONS)

from ActionClass3LinkFacts import FUNCTIONS as ACTION_CLASS3_LINK_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLASS3_LINK_FUNCTIONS)

from ActionPhaseTransitionFacts import FUNCTIONS as ACTION_PHASE_TRANSITION_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_PHASE_TRANSITION_FUNCTIONS)

from ActionCandidateClassFacts import FUNCTIONS as ACTION_CANDIDATE_CLASS_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CANDIDATE_CLASS_FUNCTIONS)

from ActionCandidateGateFacts import FUNCTIONS as ACTION_CANDIDATE_GATE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CANDIDATE_GATE_FUNCTIONS)

from ActionNearestCandidateFacts import FUNCTIONS as ACTION_NEAREST_CANDIDATE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_NEAREST_CANDIDATE_FUNCTIONS)

from ActionTargetTransitionFacts import FUNCTIONS as ACTION_TARGET_TRANSITION_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_TARGET_TRANSITION_FUNCTIONS)

from ActionNearPhaseFacts import FUNCTIONS as ACTION_NEAR_PHASE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_NEAR_PHASE_FUNCTIONS)

from ActionPhaseNearStateFacts import FUNCTIONS as ACTION_PHASE_NEAR_STATE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_PHASE_NEAR_STATE_FUNCTIONS)

from ActionLinkedNearStateFacts import FUNCTIONS as ACTION_LINKED_NEAR_STATE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_LINKED_NEAR_STATE_FUNCTIONS)

from ActionTimedDecayStateFacts import FUNCTIONS as ACTION_TIMED_DECAY_STATE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_TIMED_DECAY_STATE_FUNCTIONS)

from ActionIdleBaseResetFacts import FUNCTIONS as ACTION_IDLE_BASE_RESET_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_IDLE_BASE_RESET_FUNCTIONS)

from ActionIdleStateFacts import FUNCTIONS as ACTION_IDLE_STATE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_IDLE_STATE_FUNCTIONS)

from ActionLocalOffsetsFacts import FUNCTIONS as ACTION_LOCAL_OFFSETS_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_LOCAL_OFFSETS_FUNCTIONS)

from ActionFastPhaseStateFacts import FUNCTIONS as ACTION_FAST_PHASE_STATE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_FAST_PHASE_STATE_FUNCTIONS)

from ActionTimedPhaseStateFacts import FUNCTIONS as ACTION_TIMED_PHASE_STATE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_TIMED_PHASE_STATE_FUNCTIONS)

from ActionLinkedContextFacts import FUNCTIONS as ACTION_LINKED_CONTEXT_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_LINKED_CONTEXT_FUNCTIONS)

from ActionLinkedVectorsFacts import FUNCTIONS as ACTION_LINKED_VECTORS_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_LINKED_VECTORS_FUNCTIONS)

from ActionChildSpawnFacts import FUNCTIONS as ACTION_CHILD_SPAWN_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CHILD_SPAWN_FUNCTIONS)

from ActionAcquireLocalStateFacts import FUNCTIONS as ACTION_ACQUIRE_LOCAL_STATE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_ACQUIRE_LOCAL_STATE_FUNCTIONS)

from ActionPeriodicClass3StateFacts import FUNCTIONS as ACTION_PERIODIC_CLASS3_STATE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_PERIODIC_CLASS3_STATE_FUNCTIONS)

from ActionClass8SpawnGateFacts import FUNCTIONS as ACTION_CLASS8_SPAWN_GATE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLASS8_SPAWN_GATE_FUNCTIONS)

from ActionClassRefreshFacts import FUNCTIONS as ACTION_CLASS_REFRESH_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLASS_REFRESH_FUNCTIONS)

from ActionLinkedProximityFacts import FUNCTIONS as ACTION_LINKED_PROXIMITY_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_LINKED_PROXIMITY_FUNCTIONS)

from ActionSmallEffectStateFacts import FUNCTIONS as ACTION_SMALL_EFFECT_STATE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_SMALL_EFFECT_STATE_FUNCTIONS)

from ActionClass17SweepFacts import FUNCTIONS as ACTION_CLASS17_SWEEP_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLASS17_SWEEP_FUNCTIONS)

from ActionClass19SpawnFacts import FUNCTIONS as ACTION_CLASS19_SPAWN_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLASS19_SPAWN_FUNCTIONS)

from ActionWideVectorStateFacts import FUNCTIONS as ACTION_WIDE_VECTOR_STATE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_WIDE_VECTOR_STATE_FUNCTIONS)

from ActionProjectedPairCodesFacts import FUNCTIONS as ACTION_PROJECTED_PAIR_CODES_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_PROJECTED_PAIR_CODES_FUNCTIONS)

from ActionOverlayPairFacts import FUNCTIONS as ACTION_OVERLAY_PAIR_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_OVERLAY_PAIR_FUNCTIONS)

from ActionLinkedOverlayFacts import FUNCTIONS as ACTION_LINKED_OVERLAY_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_LINKED_OVERLAY_FUNCTIONS)

from ActionClass17SpawnFacts import FUNCTIONS as CLASS17_SPAWN_FUNCTIONS
FUNCTIONS['Action'].update(CLASS17_SPAWN_FUNCTIONS)

from ActionSpawnCurrentLinkFacts import FUNCTIONS as ACTION_SPAWN_CURRENT_LINK_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_SPAWN_CURRENT_LINK_FUNCTIONS)

from ActionSpawnWindowFacts import FUNCTIONS as ACTION_SPAWN_WINDOW_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_SPAWN_WINDOW_FUNCTIONS)

from ActionTimedLinkedStateFacts import FUNCTIONS as ACTION_TIMED_LINKED_STATE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_TIMED_LINKED_STATE_FUNCTIONS)

from ActionEnterTimedStateFacts import FUNCTIONS as ACTION_ENTER_TIMED_STATE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_ENTER_TIMED_STATE_FUNCTIONS)

from ActionLinkedMotionGateFacts import FUNCTIONS as ACTION_LINKED_MOTION_GATE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_LINKED_MOTION_GATE_FUNCTIONS)

from ActionRandomPhaseStepFacts import FUNCTIONS as ACTION_RANDOM_PHASE_STEP_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RANDOM_PHASE_STEP_FUNCTIONS)

from ActionSpawnContinueFacts import FUNCTIONS as ACTION_SPAWN_CONTINUE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_SPAWN_CONTINUE_FUNCTIONS)

from ActionLinkedTargetStateFacts import FUNCTIONS as ACTION_LINKED_TARGET_STATE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_LINKED_TARGET_STATE_FUNCTIONS)

from ActionLinkedPhaseStateFacts import FUNCTIONS as ACTION_LINKED_PHASE_STATE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_LINKED_PHASE_STATE_FUNCTIONS)

from ActionArrivalStateFacts import FUNCTIONS as ACTION_ARRIVAL_STATE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_ARRIVAL_STATE_FUNCTIONS)

from ActionPairedAimLinesFacts import FUNCTIONS as ACTION_PAIRED_AIM_LINES_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_PAIRED_AIM_LINES_FUNCTIONS)

from ActionClass20SpawnFacts import FUNCTIONS as ACTION_CLASS20_SPAWN_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_CLASS20_SPAWN_FUNCTIONS)

from ActionRandomClassGateFacts import FUNCTIONS as ACTION_RANDOM_CLASS_GATE_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RANDOM_CLASS_GATE_FUNCTIONS)

from ActionBankedParameterBuildFacts import FUNCTIONS as ACTION_BANKED_PARAMETER_BUILD_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_BANKED_PARAMETER_BUILD_FUNCTIONS)

from ActionTargetCommandsFacts import FUNCTIONS as ACTION_TARGET_COMMANDS_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_TARGET_COMMANDS_FUNCTIONS)

from ActionOverlayModeCommandFacts import FUNCTIONS as ACTIONOVERLAYMODECOMMAND_FUNCTIONS
FUNCTIONS['Action'].update(ACTIONOVERLAYMODECOMMAND_FUNCTIONS)

from ActionTractorModeCommandFacts import FUNCTIONS as ACTIONTRACTORMODECOMMAND_FUNCTIONS
FUNCTIONS['Action'].update(ACTIONTRACTORMODECOMMAND_FUNCTIONS)

from ActionFreeFlightCommandFacts import FUNCTIONS as ACTIONFREEFLIGHTCOMMAND_FUNCTIONS
FUNCTIONS['Action'].update(ACTIONFREEFLIGHTCOMMAND_FUNCTIONS)

from ActionStationReturnCommandFacts import FUNCTIONS as ACTIONSTATIONRETURNCOMMAND_FUNCTIONS
FUNCTIONS['Action'].update(ACTIONSTATIONRETURNCOMMAND_FUNCTIONS)

from ActionEjectCommandsFacts import FUNCTIONS as ACTIONEJECTCOMMANDS_FUNCTIONS
FUNCTIONS['Action'].update(ACTIONEJECTCOMMANDS_FUNCTIONS)

from ActionReverseViewBasisFacts import FUNCTIONS as ACTIONREVERSEVIEWBASIS_FUNCTIONS
FUNCTIONS['Action'].update(ACTIONREVERSEVIEWBASIS_FUNCTIONS)

from ActionViewDirectionCommandFacts import FUNCTIONS as ACTIONVIEWDIRECTIONCOMMAND_FUNCTIONS
FUNCTIONS['Action'].update(ACTIONVIEWDIRECTIONCOMMAND_FUNCTIONS)

from ActionTractorCollectFacts import FUNCTIONS as ACTIONTRACTORCOLLECT_FUNCTIONS
FUNCTIONS['Action'].update(ACTIONTRACTORCOLLECT_FUNCTIONS)

from ActionAntimissileCommandFacts import FUNCTIONS as ACTIONANTIMISSILECOMMAND_FUNCTIONS
FUNCTIONS['Action'].update(ACTIONANTIMISSILECOMMAND_FUNCTIONS)

from ActionBoostCommandFacts import FUNCTIONS as ACTIONBOOSTCOMMAND_FUNCTIONS
FUNCTIONS['Action'].update(ACTIONBOOSTCOMMAND_FUNCTIONS)

from ActionBoostAdvanceFacts import FUNCTIONS as ACTIONBOOSTADVANCE_FUNCTIONS
FUNCTIONS['Action'].update(ACTIONBOOSTADVANCE_FUNCTIONS)

from ActionHyperJumpFacts import FUNCTIONS as ACTIONHYPERJUMP_FUNCTIONS
FUNCTIONS['Action'].update(ACTIONHYPERJUMP_FUNCTIONS)

from ActionHyperJumpPreparationFacts import FUNCTIONS as ACTIONHYPERJUMPPREPARATION_FUNCTIONS
FUNCTIONS['Action'].update(ACTIONHYPERJUMPPREPARATION_FUNCTIONS)

from ActionHyperReloadFacts import FUNCTIONS as ACTIONHYPERRELOAD_FUNCTIONS
FUNCTIONS['Action'].update(ACTIONHYPERRELOAD_FUNCTIONS)

from ControlsDirectStationRelayFacts import FUNCTIONS as CONTROLSDIRECTSTATIONRELAY_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLSDIRECTSTATIONRELAY_FUNCTIONS)

from ControlsStateStationRelayFacts import FUNCTIONS as CONTROLSSTATESTATIONRELAY_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLSSTATESTATIONRELAY_FUNCTIONS)

from ControlsResetFlightContextFacts import FUNCTIONS as CONTROLSRESETFLIGHTCONTEXT_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLSRESETFLIGHTCONTEXT_FUNCTIONS)

from ControlsLegacyLoadChainFacts import FUNCTIONS as CONTROLSLEGACYLOADCHAIN_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLSLEGACYLOADCHAIN_FUNCTIONS)

from SecondaryEquipmentRowsFacts import FUNCTIONS as SECONDARYEQUIPMENTROWS_FUNCTIONS
FUNCTIONS['Station'].update(SECONDARYEQUIPMENTROWS_FUNCTIONS)

from ControlsBodyPrimaryMaskFacts import FUNCTIONS as CONTROLSBODYPRIMARYMASK_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLSBODYPRIMARYMASK_FUNCTIONS)

from DrawCenteredWithoutOwnerFacts import FUNCTIONS as DRAWCENTEREDWITHOUTOWNER_FUNCTIONS
FUNCTIONS['Station'].update(DRAWCENTEREDWITHOUTOWNER_FUNCTIONS)

from ArcHalfLimitInputsFacts import FUNCTIONS as ARCHALFLIMITINPUTS_FUNCTIONS
FUNCTIONS['Map'].update(ARCHALFLIMITINPUTS_FUNCTIONS)

from IntroDetachedTailFacts import FUNCTIONS as INTRODETACHEDTAIL_FUNCTIONS
FUNCTIONS['IntroUnpack'].update(INTRODETACHEDTAIL_FUNCTIONS)

from StationAllFilledBandFacts import FUNCTIONS as STATIONALLFILLEDBAND_FUNCTIONS
FUNCTIONS['Station'].update(STATIONALLFILLEDBAND_FUNCTIONS)

from ActionRandomClassGateEntryFacts import FUNCTIONS as ACTIONRANDOMCLASSGATEENTRY_FUNCTIONS
FUNCTIONS['Action'].update(ACTIONRANDOMCLASSGATEENTRY_FUNCTIONS)

from IntroAttributeCountTailFacts import FUNCTIONS as INTROATTRIBUTECOUNTTAIL_FUNCTIONS
FUNCTIONS['IntroUnpack'].update(INTROATTRIBUTECOUNTTAIL_FUNCTIONS)

from PreviewSquareEntryFacts import FUNCTIONS as PREVIEW_SQUARE_ENTRY_FUNCTIONS
FUNCTIONS['D3D'].update(PREVIEW_SQUARE_ENTRY_FUNCTIONS)

from ActionRecordScaleExtraEntryFacts import FUNCTIONS as ACTION_RECORD_SCALE_EXTRA_ENTRY_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_RECORD_SCALE_EXTRA_ENTRY_FUNCTIONS)

from ControlsEvenSpanPrefixFacts import FUNCTIONS as CONTROLSEVENSPANPREFIX_FUNCTIONS
FUNCTIONS['Controls'].update(CONTROLSEVENSPANPREFIX_FUNCTIONS)

from IntroDetachedUnpackGateFacts import FUNCTIONS as INTRODETACHEDUNPACKGATE_FUNCTIONS
FUNCTIONS['IntroUnpack'].update(INTRODETACHEDUNPACKGATE_FUNCTIONS)

from IntroAttributeScanPrefixFacts import FUNCTIONS as INTROATTRIBUTESCANPREFIX_FUNCTIONS
FUNCTIONS['IntroUnpack'].update(INTROATTRIBUTESCANPREFIX_FUNCTIONS)

from ActionObjectStateReturnOnlyFacts import FUNCTIONS as ACTION_OBJECT_STATE_RETURN_ONLY_FUNCTIONS
FUNCTIONS['Action'].update(ACTION_OBJECT_STATE_RETURN_ONLY_FUNCTIONS)
