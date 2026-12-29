# Исходные текстовые потоки панелей станции

Из STATIONF выделены 5015 байтов с установленными текстовыми потребителями. Адреса ниже относятся к банку станции 0. Исходная CP866, ошибки написания, CR, LF и прочие байты сохранены. UTF-8 расшифровка служит только для чтения и не участвует в сборке.

| Адреса CPU | Байтов | Ресурс | Разметка | Потребитель |
|---|---|---|---|---|
| CE19..D1B9 | 929 | [QueuedMessages.asm](../Source/Station/Data/QueuedMessages.asm) | Начальный LF и 17 сообщений до LF | [DrawQueuedMessagePanel](../Source/Station/DrawQueuedMessagePanel.asm) |
| D1BA..DE52 | 3225 | [EquipmentDescriptions.asm](../Source/Station/Data/EquipmentDescriptions.asm) | Начальный LF и 34 описания до LF | [UpdateEquipmentInfo](../Source/Station/UpdateEquipmentInfo.asm) |
| DE53..DE8E | 60 | [SaveSlotLabels.asm](../Source/Station/Data/SaveSlotLabels.asm) | Пять подписей, четыре CR, конечный LF | [DrawSaveSlotPanel](../Source/Station/DrawSaveSlotPanel.asm) |
| DE8F..DECA | 60 | [LoadSlotLabels.asm](../Source/Station/Data/LoadSlotLabels.asm) | Пять подписей, четыре CR, конечный LF | [DrawLoadSlotPanel](../Source/Station/DrawLoadSlotPanel.asm) |
| DECB..DF3B | 113 | [EnvironmentLabels.asm](../Source/Station/Data/EnvironmentLabels.asm) | Начальный CR, 13 подписей, конечный LF | [PrintEnvironmentRows](../Source/Station/PrintEnvironmentRows.asm) |
| DF3C..E0E3 | 424 | [GameSettingsLabels.asm](../Source/Station/Data/GameSettingsLabels.asm) | Начальный CR, 43 подписи, включая пустые по смыслу строки из пробела, конечный LF | [PrintGameSettingsRows](../Source/Station/PrintGameSettingsRows.asm) |
| E262..E32D | 204 | [DecodedMessages.asm](../Source/Station/Data/DecodedMessages.asm) | Начальный LF и два сообщения до LF | [PrintDecodedMessage](../Source/Station/PrintDecodedMessage.asm) |

## Выбор строки по адресу

У пяти списков переменной длины первая метка Entry стоит на разделителе.
[Поиск LF](../Source/Station/SkipLfRecords.asm) пропускает индекс плюс один
перевод строки. Возвращённый HL указывает на начало сообщения. Поэтому
внутренние CR в уведомлениях о штрафах меняют строку на экране без
изменения номера уведомления. В настройках начальный разделитель CR,
последний LF завершает весь поток. У окон записи и чтения первая подпись
начинается с буквы, эти два списка печатаются с первого байта.

[Проверка исходников](../Tools/Disasm/VerifySources.py) связывает
109 отдельных меток с [фактическими адресами HL](../Tools/Disasm/Reports/StationPhysicalTextSelectorsVerification.json)
после исполнения поиска. Срезы CP866 в пяти модулях включают только
печатную часть. Пробелы в пустых подписях, CR и LF заданы явно.
Вместе с десятью строками выбора позиции учтены все 5015 байтов.

Нумерация описаний начинается с нуля. В таблице оснащения индексам
30, 31 и 32 соответствуют один, один и два пробела. У записи 33 осталась
первая часть описания топлива МРП. Имя товара с индексом 33 из этого
совпадения не следует. При печати списка абонентов первый LF по #E262
[завершает предыдущую таблицу](StationDetachedText.md).

## Строки выбора позиции

Обе панели передают в [PrintText](../Source/Station/PrintText.asm) указатель
на первую подпись. В каждом из двух списков пять физических экземпляров
[FSlotMenuRow](../Includes/Structs/Include.inc). Первые десять байтов задают
текст с пробелом, следующий байт задаёт видимую цифру. Код #0D после
четырёх первых цифр переводит курсор на следующую строку. Код #0A после
последней цифры завершает всю печать. Шаг в 12 байтов следует из длины
этих подписей. Рисователь не умножает индекс на 12.

| Экран | Файл | Адрес подписи записи | Адрес подписи чтения |
| --- | --- | --- | --- |
| 1 | SAVE0 | #DE53 | #DE8F |
| 2 | SAVE1 | #DE5F | #DE9B |
| 3 | SAVE2 | #DE6B | #DEA7 |
| 4 | SAVE3 | #DE77 | #DEB3 |
| 5 | SAVE4 | #DE83 | #DEBF |

Цифру [ключа файла](SaveSlots.md) задаёт индекс строки от нуля.
Видимая пятёрка не открывает SAVE5. Для контроля исходной CP866
[проверка](../Tools/Disasm/VerifySources.py) сравнивает экземпляры с
[потоком записи](../Source/Station/Resources/SaveSlotLabels.bin),
[потоком чтения](../Source/Station/Resources/LoadSlotLabels.bin)
и оригинальным STATIONF.

## Исходные потоки

[Реестр](../Tools/Disasm/Reports/StationPanelTextLayout.json) содержит адрес, длину и точные байты текста каждой записи в читаемом представлении. [Полная расшифровка](../Tools/Disasm/Research/Evidence/StationPanelTexts.txt), [описание диапазонов](../Tools/Disasm/Research/StationPanelTextResources.py), [проверенная публикация](../Tools/Disasm/Research/ClassifyStationPanelTextResources.py). Физический порядок задаёт [04_STATIONF.inc](../Source/Files/04_STATIONF.inc).

В описании оснащения по D8C9 находится исходный байт 15, он не заменён ожидаемой буквой. PrintText обрабатывает отдельно коды меньше семи и CR, поэтому 15 проходит по пути глифа. Назначение изображения этого глифа не выводится из похожести фразы.

Граница списка не заменяет проверку игрового селектора. Процедуры поиска LF не ограничивают произвольный индекс числом записей. Для всех 17 уведомлений выполняется отдельная модель исходного вывода с независимым расчётом bitmap. Модель оснащения выполняет 408 проверок поиска и подсчёта строк всех 34 физических описаний. Полный вывод, прокрутка и игровые ветви выбора имеют собственные границы проверки, наличие 34 записей не означает проверки каждого игрового сценария. Два сообщения расшифровки имеют отдельную модель. Подписи и их вывод описаны в [SettingsRowPanels](SettingsRowPanels.md), [SaveLoadPanels](SaveSlots.md), [DecodedMessage](DecodedMessage.md), [MessagePanels](MessagePanels.md) и [EquipmentInfo](EquipmentInfo.md).

Соседние E0E4..E261 содержат [строки абонентов и систем](StationDetachedText.md).
Их формат установлен, потребитель в игре пока неизвестен.

Числовые CALL DB00, DB05, DB08 и E0xx из других банков не являются обращениями к этим текстам. Они исключены из доказательства назначения. Сборка, аппаратные прерывания и нативный игровой процесс этой классификацией не проверяются.

[Заголовки и подписи интерфейса](StationInterfaceTextResources.md) выделены отдельно с сохранением общих LF соседних потоков.
