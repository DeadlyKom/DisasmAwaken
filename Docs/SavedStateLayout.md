# Физические состояния SAVE

Файлы SAVE0..SAVE5 содержат по 512 байтов. Их адрес загрузки
определяется инструкциями [загрузчика](../Source/Station/HandleLoadSlotAction.asm)
и [записи](../Source/Station/HandleSaveSlotAction.asm), это #983B..#9A3A.
Параметр каталога #6000 эти обработчики не используют.

SAVE0..SAVE4 отличаются от исходного блока STATIONF только байтом +3,
то есть FStationBcdCounter.Low. Значения SAVE0..SAVE4 равны #15, #17,
#19, #22 и #25. В STATIONF этот байт равен #10. SAVE5 целиком нулевой.
Нулевой SAVE5 сохраняется в исходном виде, пригодность такого состояния
для игры не установлена. В том числе его границы списков равны нулю,
а не исходному #80. Нормализация либо исправление не выполняются.
Пять видимых позиций при обычном наведении используют файлы SAVE0..SAVE4.
[Сопоставление позиций](SaveSlots.md#соответствие-видимых-позиций-файлам)

## Четыре неизвестных байта и соответствующие адреса ACTION

| Смещение SAVE | Адрес станции | Адрес после переноса в ACTION | STATIONF и SAVE0..SAVE4 | SAVE5 | Исходный ACTION на диске |
| --- | --- | --- | --- | --- | --- |
| #0C9 | #9904 | #9C86 | #50 | #00 | #00 |
| #0CA | #9905 | #9C87 | #FF | #00 | #00 |
| #0CC | #9907 | #9C89 | #00 | #00 | #64 |
| #0CE | #9909 | #9C8B | #00 | #00 | #00 |

Между этими байтами находятся уже разобранные счётчик перехода по
+CB и измеренное расстояние по +CD. Поэтому четыре неизвестных байта
не образуют непрерывный четырёхбайтовый диапазон. Во всех шести SAVE
они сохранены тремя бинарными ресурсами, два байта +C9..+CA и по
одному байту +CC и +CE. Их исходные значения сверены непосредственно
с соответствующими секторами оригинального TRD.

Колонка исходного ACTION описывает дисковый файл до восстановления
состояния станции. После переноса из #983B через #4000 в #9BBD
соответствующие байты получают значения текущего станционного блока,
а не сохраняют эти дисковые инициализаторы. При возврате на станцию
все четыре смещения также входят в первые 481 восстанавливаемый байт.
[Перенос и обратный путь](ActionContextTail.md).

В архивной раскладке #9C89 является вторым байтом SPEED, #9C8B —
старшим байтом DALNO. Совпадение архивных объявлений с исходным ACTION
не доказывает ту же текущую роль у станционных #9907 и #9909.
[Архивные подписи и действующий гиперпереход](ActionArchivedBodyContext.md#пара-speed-и-слово-dalno).
Станционные условные читатели и писатели установлены отдельно через
вычисляемые индексы количеств LANG и продолжение печати за пределами
14 строк. [Точные индексы, значения и присваивания](SecondaryContextAliases.md).
Эти обращения не делают байты штатными дополнительными количествами
и не устанавливают их независимое исходное назначение. Они остаются
в реестре неразобранных диапазонов, свободным местом не объявляются.

## Покрытие состояния

В каждом файле 479 байтов оформлены структурами, 29 байтов
составляют физический хвост переноса, 4 байта остаются в неизвестных
диапазонах. Поля Unknown внутри известных
структур сохраняют неизвестный смысл. Размер и порядок всех полей
следуют из уже разобранных потребителей станции, новых адресов нет.
Для четырёх неизвестных байтов подтверждён перенос в ACTION и обратно.
Исходный торговый сценарий при событиях 3, 4, 7 и 8 читает некоторые
из них только при заранее подставленных индексах скимера за границей
ценового списка. [Перенос](ActionContextTail.md#перенос-тела-news-и-соседних-байтов)
· [Проверка чтений](SecondaryContextAliases.md#исходный-торговый-сценарий)

При явно заданных индексах LANG может записать все четыре байта
через писатель количеств. Запись и обратное чтение через ROM TR-DOS
сохраняют эти значения во всех шести файлах.
[Условия и границы проверки](SecondaryContextAliases.md#явное-присваивание-и-сохранение)

| Смещение SAVE | Длина | Поля станции |
| --- | --- | --- |
| #000 | 4 | [StationTimer.asm](../Source/Station/Data/StationTimer.asm) |
| #004 | 5 | [CurrentSignature.asm](../Source/Station/Data/CurrentSignature.asm) |
| #009 | 5 | [SelectedMapKey.asm](../Source/Station/Data/SelectedMapKey.asm) |
| #00E | 9 | [PlayerSaveHeader.asm](../Source/Station/Data/PlayerSaveHeader.asm) |
| #017 | 60 | [OwnedCargoRows.asm](../Source/Station/Data/OwnedCargoRows.asm) |
| #053 | 30 | [EquipmentQuantityCodes.asm](../Source/Station/Data/EquipmentQuantityCodes.asm) |
| #071 | 4 | [PrimaryQuantityTail.asm](../Source/Station/Data/PrimaryQuantityTail.asm) |
| #075 | 16 | [MissionOffer.asm](../Source/Station/Data/MissionOffer.asm) |
| #085 | 6 | [NewsTransfer.asm](../Source/Station/Data/NewsTransfer.asm) |
| #08B | 48 | [OrderCompatibleSlots.asm](../Source/Station/Data/OrderCompatibleSlots.asm) |
| #0BB | 14 | [SecondaryQuantities.asm](../Source/Station/Data/SecondaryQuantities.asm) |
| #0C9 | 2 | [Unclassified3904_3906.bin](../Source/Resources/04_STATIONF/Unclassified3904_3906.bin) |
| #0CB | 1 | [TransitionCounter.asm](../Source/Station/Data/TransitionCounter.asm) |
| #0CC | 1 | [Unclassified3907_3908.bin](../Source/Resources/04_STATIONF/Unclassified3907_3908.bin) |
| #0CD | 1 | [MeasuredDistance.asm](../Source/Station/Data/MeasuredDistance.asm) |
| #0CE | 1 | [Unclassified3909_390A.bin](../Source/Resources/04_STATIONF/Unclassified3909_390A.bin) |
| #0CF | 102 | [StoredMapPoints.asm](../Source/Station/Data/StoredMapPoints.asm) |
| #135 | 11 | [StoredMapOrder.asm](../Source/Station/Data/StoredMapOrder.asm) |
| #140 | 40 | [MapAuxiliaryPoints.asm](../Source/Station/Data/MapAuxiliaryPoints.asm) |
| #168 | 11 | [MapAuxiliaryCodes.asm](../Source/Station/Data/MapAuxiliaryCodes.asm) |
| #173 | 8 | [InterfaceChoices.asm](../Source/Station/Data/InterfaceChoices.asm) |
| #17B | 12 | [PointerKeys.asm](../Source/Station/Data/PointerKeys.asm) |
| #187 | 6 | [InterfaceColors.asm](../Source/Station/Data/InterfaceColors.asm) |
| #18D | 86 | [ControlOptions.asm](../Source/Station/Data/ControlOptions.asm) |
| #1E3 | 29 | [InitialTransferTrailer.bin](../Source/Station/Resources/InitialTransferTrailer.bin) |

Последние два байта `ControlOptions` по `#1E1..#1E2` образуют
`FScriptResourceSelection`. В станционной RAM это счётчики ресурса LANG
по `#9A1C..#9A1D`. При возврате из ACTION они, как и следующие 29 байтов,
остаются значениями свежего STATIONF. [Потребители](StationScriptFields.md)

Хвост +1E3..+1FF входит в двухсекторные операции SAVE. При переходе в
ACTION он попадает в 9DA0..9DBC. При возврате к станции загрузчик
восстанавливает только первые 481 байт состояния, поэтому свежий STATIONF
сохраняет свой хвост. В модели в него предварительно записали
отличимый набор из 29 байтов и сверили его после вылета, 64 полётных
кадров и на границе обратного переноса. В образе все семь хвостов
сохранены в исходном виде. Назначение отдельных байтов не установлено.
[Проверка](../Tools/Disasm/Reports/StationSaveTransferTrailerVerification.json).

Физические подключения:

- [SAVE1](../Source/Files/11_SAVE1.inc)
- [SAVE2](../Source/Files/12_SAVE2.inc)
- [SAVE3](../Source/Files/13_SAVE3.inc)
- [SAVE4](../Source/Files/14_SAVE4.inc)
- [SAVE5](../Source/Files/15_SAVE5.inc)
- [SAVE0](../Source/Files/16_SAVE0.inc)

[Проверка](../Tools/Disasm/Research/CheckSavedStateLayout.py) сравнивает все
шесть оригинальных файлов и поля существующих структур, обычная статическая
сверка исходников повторно проверяет каждый опубликованный байт.
Это не проверка дисковой аппаратуры, запуска игры или сборки.
