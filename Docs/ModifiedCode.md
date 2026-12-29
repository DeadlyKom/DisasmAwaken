# Изменяемые инструкции

Это зарегистрированные записи внутрь размеченных инструкций, включая
отдельно доказанные косвенные и межмодульные цели. Они включают сохранение SP, операнды и переключаемые
ветви. Не перечисляют все косвенные записи и генерируемые области.

При [показе купленного корабля за границей списка](PreviewPrices.md#семь-разделителей-в-командах-d3d)
найдены семь условных целей в операндах банка 4. В разделе
conditional_code_writes [отчёта](../Tools/Disasm/Reports/CheckShipTradeLateRow.json)
зарегистрированы 14 записей с адресами и смещениями в TRD. По #E101
игра меняет #0D на #0A, по #E10D восстанавливает #0D. Выбор цели
зависит от числа CR перед выбранной строкой. Изменённые команды
между этими двумя записями не исполнялись. Проверка требует
подготовленного момента IM2 и отдельных входов после покупки.

При [возврате из IM2 через начало ПЗУ](PreviewQueueBuild.md#шесть-пар-записей-вместо-вывода-шрифта)
зафиксированы ещё шесть условных записей в команды D3D. Рисователь
станции из банка 2 меняет пары по #D1FA, #D2FA и #D3FA банка 4.
Адреса писателей, исходные команды и физические смещения находятся
в ship_catalogue.zero_model.conditional_writes того же отчёта.
Эти записи сохраняются до выхода на #0000.

При [потере границы списка кандидатов](ActionCandidateList.md#поиск-после-потери-маркера)
адрес писателя ACTION #E9F8 задаёт HL. Для четырёх подготовленных
кадров с Y=64 в разделе `conditional_code_writes`
[реестра наблюдений](../Tools/Disasm/Reports/St11CandidateScanVerification.json)
сохранены 22 разных адреса внутри 16 инструкций в банке 2. Поле cases
указывает номера опытов с нуля. В каждом из них #E9F8 пишет #FF только
в часть этих позиций. При Y=65 до поиска дело не доходит. В отдельном
[разборе изменённых переходов](ActionCandidateList.md#возврат-в-изменённый-код)
прослежены возврат на #A85C и чтение изменённого операнда #D1FF как команды.

Для RowOperand D3D по E146 зарегистрирована также исходная запись
ResetShipPanelSelection по 7E4A. После выбора банка 4 она задаёт ноль,
не меняя одноимённые данные банка 0. [Проверка и регистрация](ControlPanelGroups.md#регистрация-сброса-строки-d3d).

Для ScrollState.RenderCall по #A265 проверяется полнота девяти прямых
записей LD (#A265),HL в коде станции. Добавлены ранее пропущенные
писатели #6927 из HandleModelDescriptionClick и #701A из HandleTradePanelClick.
Предшествующие LD HL задают соответственно #6952 и #708E, исходные
байты обеих пар команд и изменяемого CALL #0000 сверены с TRD.
Удаление одного писателя из копии реестра отвергается проверкой.
Исправлены регистрация и описание, инструкции игры не менялись.

Общая сверка прямых LD (nn),A/HL/DE/BC/SP/IX/IY обнаружила ещё
26 пропущенных писателей фиксированных окон, 23 в Station и 3 в Action.
Для каждой новой записи сверены дисковые байты писателя и цели,
принадлежность текущим процедурам, размер записываемого операнда и
физическое размещение в SourceMap. Адреса обоих концов находятся
в фиксированных окнах #4000..#BFFF, банк 5 ниже #8000 и банк 2 выше.
Код процедур не изменён, добавлены только записи реестра и таблицы.

Проверка теперь сопоставляет с реестром все 438 таких прямых пар,
начальный адрес записи которых лежит внутри зарегистрированной
инструкции той же области. Пропуск писателя отвергается контрольной
проверкой на копии реестра. Это отдельная проверка полноты данного
класса записей, она не заменяет анализ косвенных и межмодульных записей.

[Кандидаты банкового окна](../Tools/Disasm/Reports/DirectCodeWriteCandidates.json)
содержали 79 числовых совпадений перед завершающей банковой квалификацией. Они не добавляются автоматически
в доказанную самомодификацию: для них требуется проверить выбранный
банк и физического владельца адреса. Писатель может менять данные
другого банка по тому же CPU-адресу. Сохранены хеши исходного диска,
реестра и ControlFlow, сборка и исполнение CPU этим проходом не выполняются.

Дополнительно квалифицированы 23 пропущенных писателя Music в том же
MUZ1 банка 3. Их физический источник и цель относятся к записи 10,
размер и байты каждой записи сверены с оригиналом и SourceMap.
Они настраивают операнды каналов A/B и две позиции декодирования C.
Все исходники музыкальных процедур сохранены побайтно.

Квалификация требует обычного входного контекста Music: оригинальный
MUZ1 загружен по #DB00 в банк 3, выбран этот банк, прерывания не
меняют страницу во время работы. Загрузчик выбирает #13 перед
чтением MUZ1 и инициализацией, станционный ISR выбирает банк 3
перед PlayFrame. Эти условия описаны в [интерфейсе музыки](Music.md).
Реестр не утверждает, что произвольный вход по тем же CPU-адресам
с другим банком выполняет данный код. Для новых записей явно заданы
writer_bank=3, target_bank=3, дисковые смещения и целевой исходник.

Проверка полноты теперь отдельно обнаруживает пропуск прямого писателя
внутри этого музыкального контекста. Контрольное удаление #DE4E
из копии реестра отвергается, оставшиеся после этой музыкальной серии 215 банковых кандидатов
по-прежнему не считаются доказанной самомодификацией автоматически.

Следующая серия добавила 136 писателей, у которых исходная инструкция
LD и целевая инструкция принадлежат верхнему окну одного загруженного
модуля: 88 в Map, 35 в D3D, 10 в Action и 3 в Station. Для всех
проверены физические байты, файлы-владельцы и диапазоны SourceMap,
запись целиком помещается в указанную целевую инструкцию.

| Контекст исходного модуля | Дисковая запись | Банк верхнего окна |
|---|---:|---:|
| Station | 4 | 0 |
| Map, KARTA | 7 | 1 |
| Action | 17 | 0 |
| D3D | 6 | 4 |
| Music, MUZ1 | 10 | 3 |
| Controls, CONTROL0 и CONTROL | 22, 23 | 1 |
| Text, LANG | 5 | 6 |
| Voxel, VOXAL0 и VOXAL | 20, 21 | 3 |
| Help | 8 | 7 |
| ThreeD, условное отображение 3DPART как ACTION | 19 | 0 |

Это условия исполнения соответствующего исходного модуля. Когда
инструкция LD уже выбрана из его верхнего окна, запись по другому
адресу этого окна относится к тому же выбранному банку. LD сама
страницу не переключает, прерывание между её машинными циклами
не исполняется. Наличие копии похожих байтов в другом банке не
переносит на неё данную привязку, для иной копии нужен свой контекст.

В этой серии проверка полноты учитывала 811 таких пар в пяти контекстах,
контрольное удаление писателя Map #C390 обнаруживается. В новых
записях явно указаны writer_bank, target_bank, дисковые смещения и
целевой исходник. Все файлы процедур до и после регистрации совпали
побайтно. Вход в произвольный банк, косвенные адреса и оставшиеся
79 кандидатов этой серией не объявляются разобранными.

Завершающая квалификация разобрала эти 79 совпадений. Для 69 из них
исходный участок UpdateFrame по #A981..#AA89 выбирает банк 4,
изменяет байты заголовков граней OBJECT3D и возвращает банк 0.
Все 80 записей участка уже находятся в
[реестре данных банка 4](../Tools/Disasm/Reports/ActionBank4DataWrites.json),
из них только 69 численно совпадают с адресами инструкций ACTION
банка 0. Они не являются записью в эти инструкции. Общая проверка
теперь использует это доказанное исключение и сверяет физические
байты самого квалифицирующего участка.

Остальные десять записей добавлены в реестр самомодификации:

| Писатели | Банки писателя и цели | Основание |
|---|---|---|
| Station #A1D6 | 2 → 0 | Запись TopOffset при входе ScrollWindowRows до переключения страницы |
| Action #6D18, #6D26, #6D32 | 5 → 0 | Выходы ApplyObjectOffsetVector при выбранном ACTION банка 0 |
| Action #A885 | 2 → 0 | UpdateFrame после выбора страницы #10 и возврата рисователей |
| Action #AF7A, #AFB3, #AFEC | 2 → 0 | Последовательные выходы ComputePatchedVector по его договору банка 0 |
| Action #EA60, #EA6C | 0 → 5 | AllocateLargeEffect пишет фиксированные операнды ядра |

В новых записях сохранено основание банковой квалификации, исходные
байты писателя и цели, физические смещения и существующие пути.
Контрольное удаление писателя #6D18 отвергается проверкой.
В DirectCodeWriteCandidates теперь нет неразобранных совпадений
проверенного класса прямых записей внутри той же области, отдельно
сохранены 69 исключённых совпадений с данными. Это не утверждение
полноты косвенных записей, межмодульных целей или всего смыслового
разбора игры. Исходники процедур и образ TRD не изменены.

[Проверка путей реестра](../Tools/Disasm/Research/CheckModifiedCodePaths.py)
сверяет 1624 записи, существование указанных исходников и физические
смещения всех 1624 писателей и целей. У 41 записи смещения были
дополнены ранее, теперь привязаны и остальные 1014 целевых файлов
по реальным инструкциям и SourceMap. Конфликтов с прежними значениями нет.
Выбранный во время исполнения банк из этого соответствия не выводится,
исходные банковые поля сохранены. У каждой записи явно указаны
writer_slot, writer_offset, target_slot, target_offset и target_path.
Такая проверка не устанавливает
все косвенные записи. При согласовании имён исправлены 16 устаревших
путей, адреса записей и исходные инструкции сохранены. Контрольная
подстановка существующего, но неверного целевого файла отвергается без
изменения файлов проекта. Сборка и нативное исполнение не выполняются.

Дополнительно проверяется принадлежность каждого писателя текущей
процедуре и оригинальные дисковые байты 1617 различных инструкций.
Неверная привязка писателя 706D исправлена на UpdateTradeRowHover,
инструкция LD (7068),A не менялась. Отдельная подстановка существующего,
но неверного файла писателя отвергается в памяти.

У 18 записей двухбайтовое изменение пересекает границу инструкций,
например заменяет пару NOP. Для них target_instruction_spans содержит
все затрагиваемые инструкции с адресами, дисковыми смещениями, байтами
и операциями. Первичная target_instruction сохраняет прежнее значение,
она больше не является единственным описанием такого диапазона.
Пропуск составного описания и подмена физического смещения писателя
обнаруживаются отдельными контрольными проверками без изменения реестра
на диске. При дополнении метаданных все прежние поля сохранены,
исходники процедур совпали побайтно, сборка не запускалась.

В банковых полях дополнены 325 писателей и 319 целей фиксированных
окон. В принятой карте памяти Spectrum 128 область #4000..#7FFF
относится к банку 5, #8000..#BFFF к банку 2 независимо от выбранной
верхней страницы. Все ранее записанные значения совпали с этой
привязкой и сохранены. Подмена банка фиксированной цели на 4
отвергается отдельной проверкой реестра.

После этой серии незаполненными оставались 622 writer_bank и 623 target_bank,
все относятся к верхнему окну. Их нельзя заполнить по одному
CPU-адресу, для них сохраняется отдельная задача проверки контекста
загруженного модуля. Эти числовые итоги относятся к полям метаданных,
не к количеству неразобранных процедур игры. Физические файлы и
смещения всех 1624 записей уже определены, код не изменялся.

Следующая проверка дополнила все 622 writer_bank верхних модулей
и 582 target_bank для целей в том же верхнем окне. Таблица контекстов
выше расширена CONTROL, LANG, VOXAL, HELP и условным 3DPART.
Существующие значения, включая прежний условный контекст ThreeD
банка 0, сохранены. Такая привязка не является подтверждением
нативной загрузки отдельного 3DPART.

После этой серии у всех 1624 записей определён банк писателя, у 1583
определён банк цели. Осталась 41 цель, записываемая из фиксированной
RAM в верхнее окно, для них нужна проверка текущей страницы перед
записью. Банк такой цели не выводится только из имени области.
Проверка отвергает подмену банка писателя LANG с 6 на 0 независимо
от правильности его физического файла. Исходники игры не изменены.

Для оставшейся 41 цели подтверждён банк 0 при штатных условиях входа.
35 записей относятся к ACTION, шесть к станции. У ActivateParameterSet
проверены исходные LD A,#10, CALL #AB1B и CALL #AC5D перед обнулением
курсоров. PrepareFrameRaster вызывается из трёх позиций верхнего
станционного кода #C0A4, #C3AB и #C439. Его тело не вызывает других
процедур и не выполняет портовых записей, поэтому банк 0 сохраняется
до изменения LeftCode/RightCode. DispatchInterfaceEvent требует
станционный банк 0 на входе.

У записей ACTION основание задано договорами входов и штатной
вызывающей цепочкой банка 0: обновление движения, обработчики ввода,
AY-запросы, обновление кадра и обмен слов коэффициентов. Эти условия
сохранены в target_bank_basis, они не подменяются утверждением о
любом произвольном входе с другой страницей. Подмена банка цели
UpdateMotionFromControls с 0 на 1 отвергается проверкой. Отдельно
проверяются десять ранее квалифицированных направленных записей.

Текущий реестр содержит банки писателя и цели для всех 1624 записей.
Физические смещения, файлы и первоначальные значения сохранены,
проверки соответствия контекстам проходят. Полнота этих аннотаций
не означает исчерпания всех косвенных писателей, доказательства
любого игрового пути или завершения всего дизассемблера. Исходники
игры и TRD не изменялись, сборка и нативный запуск не выполнялись.

Девять косвенных записей BuildParameterTables через HL меняют операнды
выбора классов 0..8 по 7B97+6*i. Писатели находятся по DE88 и DE93
в банке 1, цели в фиксированном банке 5. [Алгоритм и модели](ControlsParameterTables.md).

[Дополнение физических целей](../Tools/Disasm/Research/CompleteExplicitMutationTargets.py)
сохраняет отдельный кандидат и исходную версию реестра, затем проверяет,
что все прежние поля каждой записи остались буквально неизменными.

Две записи C2CF и C2DA обёртки DrawCenteredWithoutOwner меняют одно и то же
слово C2F9 внутри `CALL` по C2F8. Первая ставит адрес C2DE с пустым RET,
вторая восстанавливает BEAE после рисования. Ещё восемь станционных
записей относятся к прокрутке, строке и перерисовке второго списка оснащения.
[Обёртка](DrawCenteredWithoutOwner.md), [второй список](SecondaryEquipmentRows.md).

| Регион | Запись из | Адрес записи | Исходная инструкция | Исходник |
| --- | --- | --- | --- | --- |
| Action | #605F | #ECF6 | `LD HL,#0000` | [ShowNoiseBeforeReload.asm](../Source/Action/ShowNoiseBeforeReload.asm) |
| Action | #60BB | #ECA9 | `LD HL,#0000` | [CreateMissileForTarget.asm](../Source/Action/CreateMissileForTarget.asm) |
| Action | #60E8 | #612E | `LD (IY+#13),#00` | [CreateLinkedMissileRecord.asm](../Source/Action/CreateLinkedMissileRecord.asm) |
| Action | #614C | #669F | `LD A,#00` | [RefreshFlightPanel.asm](../Source/Action/RefreshFlightPanel.asm) |
| Action | #614F | #666B | `LD A,#00` | [RefreshFlightPanel.asm](../Source/Action/RefreshFlightPanel.asm) |
| Action | #6152 | #664A | `LD A,#00` | [RefreshFlightPanel.asm](../Source/Action/RefreshFlightPanel.asm) |
| Action | #6155 | #668E | `LD A,#00` | [RefreshFlightPanel.asm](../Source/Action/RefreshFlightPanel.asm) |
| Action | #6158 | #667D | `LD A,#00` | [RefreshFlightPanel.asm](../Source/Action/RefreshFlightPanel.asm) |
| Action | #615B | #665C | `LD A,#00` | [RefreshFlightPanel.asm](../Source/Action/RefreshFlightPanel.asm) |
| Action | #6373 | #635C | `LD HL,#0000` | [ApplyPendingRecordLink.asm](../Source/Action/ApplyPendingRecordLink.asm) |
| Action | #6379 | #ECA9 | `LD HL,#0000` | [ApplyPendingRecordLink.asm](../Source/Action/ApplyPendingRecordLink.asm) |
| Action | #63BA | #63B7 | `LD A,#00` | [RequestPairedAimLines.asm](../Source/Action/RequestPairedAimLines.asm) |
| Action | #63C6 | #A8BC | `LD A,#00` | [RequestPairedAimLines.asm](../Source/Action/RequestPairedAimLines.asm) |
| Action | #63CB | #666B | `LD A,#00` | [RequestPairedAimLines.asm](../Source/Action/RequestPairedAimLines.asm) |
| Action | #63CF | #E310 | `LD A,#01` | [RequestPairedAimLines.asm](../Source/Action/RequestPairedAimLines.asm) |
| Action | #63D5 | #ECA9 | `LD HL,#0000` | [RequestPairedAimLines.asm](../Source/Action/RequestPairedAimLines.asm) |
| Action | #63E0 | #DE0F | `ADD A,#00` | [RequestPairedAimLines.asm](../Source/Action/RequestPairedAimLines.asm) |
| Action | #6658 | #664A | `LD A,#00` | [UpdatePanelGauges.asm](../Source/Action/UpdatePanelGauges.asm) |
| Action | #6679 | #666B | `LD A,#00` | [UpdatePanelGauges.asm](../Source/Action/UpdatePanelGauges.asm) |
| Action | #668A | #667D | `LD A,#00` | [UpdatePanelGauges.asm](../Source/Action/UpdatePanelGauges.asm) |
| Action | #669B | #668E | `LD A,#00` | [UpdatePanelGauges.asm](../Source/Action/UpdatePanelGauges.asm) |
| Action | #66A4 | #669F | `LD A,#00` | [UpdatePanelGauges.asm](../Source/Action/UpdatePanelGauges.asm) |
| Action | #673F | #7B6B | `CP #FD` | [TransitionBodyMode.asm](../Source/Action/TransitionBodyMode.asm) |
| Action | #6787 | #6781 | `LD HL,#8000` | [UpdateBodyMotion.asm](../Source/Action/UpdateBodyMotion.asm) |
| Action | #678F | #6781 | `LD HL,#8000` | [UpdateBodyMotion.asm](../Source/Action/UpdateBodyMotion.asm) |
| Action | #682E | #6682 | `LD A,#00` | [UpdateBodyMotion.asm](../Source/Action/UpdateBodyMotion.asm) |
| Action | #6833 | #667D | `LD A,#00` | [UpdateBodyMotion.asm](../Source/Action/UpdateBodyMotion.asm) |
| Action | #683E | #683C | `LD A,#80` | [UpdateBodyMotion.asm](../Source/Action/UpdateBodyMotion.asm) |
| Action | #6859 | #665C | `LD A,#00` | [UpdateBodyMotion.asm](../Source/Action/UpdateBodyMotion.asm) |
| Action | #6865 | #667D | `LD A,#00` | [UpdateBodyMotion.asm](../Source/Action/UpdateBodyMotion.asm) |
| Action | #6869 | #6682 | `LD A,#00` | [UpdateBodyMotion.asm](../Source/Action/UpdateBodyMotion.asm) |
| Action | #6879 | #7B6B | `CP #FD` | [UpdateBodyMotion.asm](../Source/Action/UpdateBodyMotion.asm) |
| Action | #689F | #68D5 | `LD DE,#0000` | [UpdateBodyMotion.asm](../Source/Action/UpdateBodyMotion.asm) |
| Action | #68B2 | #68FD | `LD DE,#0000` | [UpdateBodyMotion.asm](../Source/Action/UpdateBodyMotion.asm) |
| Action | #68C5 | #6925 | `LD DE,#0000` | [UpdateBodyMotion.asm](../Source/Action/UpdateBodyMotion.asm) |
| Action | #6962 | #6693 | `LD A,#00` | [UpdateBodyMotion.asm](../Source/Action/UpdateBodyMotion.asm) |
| Action | #6967 | #668E | `LD A,#00` | [UpdateBodyMotion.asm](../Source/Action/UpdateBodyMotion.asm) |
| Action | #6971 | #668E | `LD A,#00` | [UpdateBodyMotion.asm](../Source/Action/UpdateBodyMotion.asm) |
| Action | #6975 | #6693 | `LD A,#00` | [UpdateBodyMotion.asm](../Source/Action/UpdateBodyMotion.asm) |
| Action | #6A89 | #AF48 | `LD DE,#0000` | [PrepareBodyTransform.asm](../Source/Action/PrepareBodyTransform.asm) |
| Action | #6A8F | #AF56 | `LD DE,#0000` | [PrepareBodyTransform.asm](../Source/Action/PrepareBodyTransform.asm) |
| Action | #6A95 | #AF69 | `LD DE,#0000` | [PrepareBodyTransform.asm](../Source/Action/PrepareBodyTransform.asm) |
| Action | #6A98 | #6AAE | `LD SP,#0000` | [PrepareBodyTransform.asm](../Source/Action/PrepareBodyTransform.asm) |
| Action | #6C1C | #AF48 | `LD DE,#0000` | [TransformWorkComponents.asm](../Source/Action/TransformWorkComponents.asm) |
| Action | #6C22 | #AF56 | `LD DE,#0000` | [TransformWorkComponents.asm](../Source/Action/TransformWorkComponents.asm) |
| Action | #6C28 | #AF69 | `LD DE,#0000` | [TransformWorkComponents.asm](../Source/Action/TransformWorkComponents.asm) |
| Action | #6C2B | #6C41 | `LD SP,#0000` | [TransformWorkComponents.asm](../Source/Action/TransformWorkComponents.asm) |
| Action | #6C97 | #AF48 | `LD DE,#0000` | [UpdateThirdGlyphVector.asm](../Source/Action/UpdateThirdGlyphVector.asm) |
| Action | #6C9D | #AF56 | `LD DE,#0000` | [UpdateThirdGlyphVector.asm](../Source/Action/UpdateThirdGlyphVector.asm) |
| Action | #6CA3 | #AF69 | `LD DE,#0000` | [UpdateThirdGlyphVector.asm](../Source/Action/UpdateThirdGlyphVector.asm) |
| Action | #6CA6 | #6CB2 | `LD SP,#0000` | [UpdateThirdGlyphVector.asm](../Source/Action/UpdateThirdGlyphVector.asm) |
| Action | #6D18 | #E5B0 | `LD HL,#0000` | [ApplyObjectOffsetVector.asm](../Source/Action/ApplyObjectOffsetVector.asm) |
| Action | #6D26 | #E5CF | `LD HL,#0000` | [ApplyObjectOffsetVector.asm](../Source/Action/ApplyObjectOffsetVector.asm) |
| Action | #6D32 | #E5EA | `LD HL,#0000` | [ApplyObjectOffsetVector.asm](../Source/Action/ApplyObjectOffsetVector.asm) |
| Action | #6D42 | #6D39 | `LD A,#00` | [UpdateVisualEffects.asm](../Source/Action/UpdateVisualEffects.asm) |
| Action | #6D45 | #6D3D | `LD A,#00` | [UpdateVisualEffects.asm](../Source/Action/UpdateVisualEffects.asm) |
| Action | #6D61 | #AF69 | `LD DE,#0000` | [UpdateVisualEffects.asm](../Source/Action/UpdateVisualEffects.asm) |
| Action | #6D77 | #AF48 | `LD DE,#0000` | [UpdateVisualEffects.asm](../Source/Action/UpdateVisualEffects.asm) |
| Action | #6D8D | #AF56 | `LD DE,#0000` | [UpdateVisualEffects.asm](../Source/Action/UpdateVisualEffects.asm) |
| Action | #6DC6 | #6DD2 | `LD SP,#0000` | [UpdateVisualEffects.asm](../Source/Action/UpdateVisualEffects.asm) |
| Action | #6E82 | #E5B3 | `LD DE,#0000` | [UpdateMotionFromControls.asm](../Source/Action/UpdateMotionFromControls.asm) |
| Action | #6E95 | #E5D2 | `LD DE,#0000` | [UpdateMotionFromControls.asm](../Source/Action/UpdateMotionFromControls.asm) |
| Action | #6EA8 | #E5ED | `LD DE,#0000` | [UpdateMotionFromControls.asm](../Source/Action/UpdateMotionFromControls.asm) |
| Action | #6EB0 | #669F | `LD A,#00` | [StepNearZeroWord.asm](../Source/Action/StepNearZeroWord.asm) |
| Action | #6EDA | #6EAD | `LD A,#00` | [StepNearZeroWord.asm](../Source/Action/StepNearZeroWord.asm) |
| Action | #6EE0 | #6EAD | `LD A,#00` | [ReverseScaledVector.asm](../Source/Action/ReverseScaledVector.asm) |
| Action | #6EED | #E5B3 | `LD DE,#0000` | [ReverseScaledVector.asm](../Source/Action/ReverseScaledVector.asm) |
| Action | #6EFA | #E5ED | `LD DE,#0000` | [ReverseScaledVector.asm](../Source/Action/ReverseScaledVector.asm) |
| Action | #6F07 | #E5D2 | `LD DE,#0000` | [ReverseScaledVector.asm](../Source/Action/ReverseScaledVector.asm) |
| Action | #6F5A | #6F59 | `LD C,#00` | [LatchControlsAndDecay.asm](../Source/Action/LatchControlsAndDecay.asm) |
| Action | #6F68 | #7693 | `LD DE,#0088` | [LatchControlsAndDecay.asm](../Source/Action/LatchControlsAndDecay.asm) |
| Action | #6F73 | #669F | `LD A,#00` | [LatchControlsAndDecay.asm](../Source/Action/LatchControlsAndDecay.asm) |
| Action | #6F77 | #6F56 | `LD A,#00` | [LatchControlsAndDecay.asm](../Source/Action/LatchControlsAndDecay.asm) |
| Action | #6F7F | #6F7B | `LD A,#00` | [LatchControlsAndDecay.asm](../Source/Action/LatchControlsAndDecay.asm) |
| Action | #6F86 | #7736 | `LD A,#00` | [LatchControlsAndDecay.asm](../Source/Action/LatchControlsAndDecay.asm) |
| Action | #6F89 | #7713 | `LD A,#00` | [LatchControlsAndDecay.asm](../Source/Action/LatchControlsAndDecay.asm) |
| Action | #6F8F | #6F8D | `LD A,#92` | [LatchControlsAndDecay.asm](../Source/Action/LatchControlsAndDecay.asm) |
| Action | #6FB4 | #6FB0 | `LD A,#00` | [LatchControlsAndDecay.asm](../Source/Action/LatchControlsAndDecay.asm) |
| Action | #6FBB | #7759 | `LD A,#00` | [LatchControlsAndDecay.asm](../Source/Action/LatchControlsAndDecay.asm) |
| Action | #6FBE | #777C | `LD A,#00` | [LatchControlsAndDecay.asm](../Source/Action/LatchControlsAndDecay.asm) |
| Action | #6FC4 | #6FC2 | `LD A,#92` | [LatchControlsAndDecay.asm](../Source/Action/LatchControlsAndDecay.asm) |
| Action | #6FE9 | #6FE5 | `LD A,#00` | [LatchControlsAndDecay.asm](../Source/Action/LatchControlsAndDecay.asm) |
| Action | #6FEF | #76CD | `LD A,#00` | [LatchControlsAndDecay.asm](../Source/Action/LatchControlsAndDecay.asm) |
| Action | #6FF2 | #76F0 | `LD A,#00` | [LatchControlsAndDecay.asm](../Source/Action/LatchControlsAndDecay.asm) |
| Action | #6FF8 | #6FF6 | `LD A,#92` | [LatchControlsAndDecay.asm](../Source/Action/LatchControlsAndDecay.asm) |
| Action | #7060 | #ECA9 | `LD HL,#0000` | [CompleteMissileLaunch.asm](../Source/Action/CompleteMissileLaunch.asm) |
| Action | #70A9 | #A85F | `LD A,#00` | [CheckMissileLaunch.asm](../Source/Action/CheckMissileLaunch.asm) |
| Action | #7235 | #A85F | `LD A,#00` | [ActivateAntimissileSystem.asm](../Source/Action/ActivateAntimissileSystem.asm) |
| Action | #7243 | #ECA9 | `LD HL,#0000` | [ActivateAntimissileSystem.asm](../Source/Action/ActivateAntimissileSystem.asm) |
| Action | #729B | #D9B6 | `LD BC,#0000` | [ActivateAntimissileSystem.asm](../Source/Action/ActivateAntimissileSystem.asm) |
| Action | #729F | #AF48 | `LD DE,#0000` | [ActivateAntimissileSystem.asm](../Source/Action/ActivateAntimissileSystem.asm) |
| Action | #72A3 | #AF56 | `LD DE,#0000` | [ActivateAntimissileSystem.asm](../Source/Action/ActivateAntimissileSystem.asm) |
| Action | #72A7 | #AF69 | `LD DE,#0000` | [ActivateAntimissileSystem.asm](../Source/Action/ActivateAntimissileSystem.asm) |
| Action | #72AE | #D7C4 | `LD BC,#0000` | [ActivateAntimissileSystem.asm](../Source/Action/ActivateAntimissileSystem.asm) |
| Action | #72B4 | #D7A2 | `LD DE,#0000` | [ActivateAntimissileSystem.asm](../Source/Action/ActivateAntimissileSystem.asm) |
| Action | #72C5 | #A85F | `LD A,#00` | [ClearMissileTargets.asm](../Source/Action/ClearMissileTargets.asm) |
| Action | #72CB | #ECA9 | `LD HL,#0000` | [ClearMissileTargets.asm](../Source/Action/ClearMissileTargets.asm) |
| Action | #72EA | #ECA9 | `LD HL,#0000` | [ToggleTargetRequest.asm](../Source/Action/ToggleTargetRequest.asm) |
| Action | #72EF | #A85F | `LD A,#00` | [ToggleTargetRequest.asm](../Source/Action/ToggleTargetRequest.asm) |
| Action | #72F7 | #AA8E | `LD A,#00` | [ToggleTargetRequest.asm](../Source/Action/ToggleTargetRequest.asm) |
| Action | #7344 | #73A4 | `LD SP,#0000` | [RequestAimOrCollectTarget.asm](../Source/Action/RequestAimOrCollectTarget.asm) |
| Action | #7411 | #ECA9 | `LD HL,#0000` | [RequestAimOrCollectTarget.asm](../Source/Action/RequestAimOrCollectTarget.asm) |
| Action | #7440 | #A85F | `LD A,#00` | [ToggleTractorMode.asm](../Source/Action/ToggleTractorMode.asm) |
| Action | #744B | #ECA9 | `LD HL,#0000` | [ToggleTractorMode.asm](../Source/Action/ToggleTractorMode.asm) |
| Action | #7453 | #7318 | `LD A,#00` | [ToggleTractorMode.asm](../Source/Action/ToggleTractorMode.asm) |
| Action | #7487 | #A85F | `LD A,#00` | [CycleTargetOverlayMode.asm](../Source/Action/CycleTargetOverlayMode.asm) |
| Action | #7499 | #AA9A | `LD A,#00` | [CycleTargetOverlayMode.asm](../Source/Action/CycleTargetOverlayMode.asm) |
| Action | #749F | #ECA9 | `LD HL,#0000` | [CycleTargetOverlayMode.asm](../Source/Action/CycleTargetOverlayMode.asm) |
| Action | #74AB | #6F56 | `LD A,#00` | [RequestBoost.asm](../Source/Action/RequestBoost.asm) |
| Action | #750F | #750D | `LD A,#00` | [AdvanceBoost.asm](../Source/Action/AdvanceBoost.asm) |
| Action | #7519 | #7515 | `LD A,#00` | [AdvanceBoost.asm](../Source/Action/AdvanceBoost.asm) |
| Action | #7528 | #665C | `LD A,#00` | [AdvanceBoost.asm](../Source/Action/AdvanceBoost.asm) |
| Action | #752E | #752C | `LD A,#11` | [AdvanceBoost.asm](../Source/Action/AdvanceBoost.asm) |
| Action | #7536 | #7534 | `LD A,#88` | [AdvanceBoost.asm](../Source/Action/AdvanceBoost.asm) |
| Action | #753F | #7693 | `LD DE,#0088` | [AdvanceBoost.asm](../Source/Action/AdvanceBoost.asm) |
| Action | #7553 | #A85F | `LD A,#00` | [ToggleFreeFlightMode.asm](../Source/Action/ToggleFreeFlightMode.asm) |
| Action | #7568 | #ECA9 | `LD HL,#0000` | [ToggleFreeFlightMode.asm](../Source/Action/ToggleFreeFlightMode.asm) |
| Action | #7588 | #6E72 | `LD A,(#CBD8)` | [ToggleFreeFlightMode.asm](../Source/Action/ToggleFreeFlightMode.asm) |
| Action | #759C | #ECA9 | `LD HL,#0000` | [EjectCargo.asm](../Source/Action/EjectCargo.asm) |
| Action | #75A1 | #A85F | `LD A,#00` | [EjectCargo.asm](../Source/Action/EjectCargo.asm) |
| Action | #75D7 | #ECA9 | `LD HL,#0000` | [EjectMine.asm](../Source/Action/EjectMine.asm) |
| Action | #75DC | #A85F | `LD A,#00` | [EjectMine.asm](../Source/Action/EjectMine.asm) |
| Action | #760E | #ECA9 | `LD HL,#0000` | [RequestStationReturn.asm](../Source/Action/RequestStationReturn.asm) |
| Action | #7613 | #A85F | `LD A,#00` | [RequestStationReturn.asm](../Source/Action/RequestStationReturn.asm) |
| Action | #7632 | #ECA9 | `LD HL,#0000` | [ToggleViewDirection.asm](../Source/Action/ToggleViewDirection.asm) |
| Action | #7637 | #A85F | `LD A,#00` | [ToggleViewDirection.asm](../Source/Action/ToggleViewDirection.asm) |
| Action | #7649 | #6E75 | `NOP` | [ToggleViewDirection.asm](../Source/Action/ToggleViewDirection.asm) |
| Action | #764C | #6E88 | `NOP` | [ToggleViewDirection.asm](../Source/Action/ToggleViewDirection.asm) |
| Action | #764F | #6E9B | `NOP` | [ToggleViewDirection.asm](../Source/Action/ToggleViewDirection.asm) |
| Action | #7666 | #6E75 | `NOP` | [ToggleViewDirection.asm](../Source/Action/ToggleViewDirection.asm) |
| Action | #7669 | #6E88 | `NOP` | [ToggleViewDirection.asm](../Source/Action/ToggleViewDirection.asm) |
| Action | #766C | #6E9B | `NOP` | [ToggleViewDirection.asm](../Source/Action/ToggleViewDirection.asm) |
| Action | #769F | #669F | `LD A,#00` | [IncreaseGaugeWord.asm](../Source/Action/IncreaseGaugeWord.asm) |
| Action | #76C3 | #669F | `LD A,#00` | [DecreaseGaugeWord.asm](../Source/Action/DecreaseGaugeWord.asm) |
| Action | #76C9 | #6FE5 | `LD A,#00` | [RequestTurnNegative.asm](../Source/Action/RequestTurnNegative.asm) |
| Action | #76D0 | #76CD | `LD A,#00` | [RequestTurnNegative.asm](../Source/Action/RequestTurnNegative.asm) |
| Action | #76D5 | #76F0 | `LD A,#00` | [RequestTurnNegative.asm](../Source/Action/RequestTurnNegative.asm) |
| Action | #76EC | #6FE5 | `LD A,#00` | [RequestTurnPositive.asm](../Source/Action/RequestTurnPositive.asm) |
| Action | #76F3 | #76F0 | `LD A,#00` | [RequestTurnPositive.asm](../Source/Action/RequestTurnPositive.asm) |
| Action | #76F8 | #76CD | `LD A,#00` | [RequestTurnPositive.asm](../Source/Action/RequestTurnPositive.asm) |
| Action | #770F | #6F7B | `LD A,#00` | [RequestXNegative.asm](../Source/Action/RequestXNegative.asm) |
| Action | #7716 | #7713 | `LD A,#00` | [RequestXNegative.asm](../Source/Action/RequestXNegative.asm) |
| Action | #771B | #7736 | `LD A,#00` | [RequestXNegative.asm](../Source/Action/RequestXNegative.asm) |
| Action | #7732 | #6F7B | `LD A,#00` | [RequestXPositive.asm](../Source/Action/RequestXPositive.asm) |
| Action | #7739 | #7736 | `LD A,#00` | [RequestXPositive.asm](../Source/Action/RequestXPositive.asm) |
| Action | #773E | #7713 | `LD A,#00` | [RequestXPositive.asm](../Source/Action/RequestXPositive.asm) |
| Action | #7755 | #6FB0 | `LD A,#00` | [RequestYNegative.asm](../Source/Action/RequestYNegative.asm) |
| Action | #775C | #7759 | `LD A,#00` | [RequestYNegative.asm](../Source/Action/RequestYNegative.asm) |
| Action | #7761 | #777C | `LD A,#00` | [RequestYNegative.asm](../Source/Action/RequestYNegative.asm) |
| Action | #7778 | #6FB0 | `LD A,#00` | [RequestYPositive.asm](../Source/Action/RequestYPositive.asm) |
| Action | #777F | #777C | `LD A,#00` | [RequestYPositive.asm](../Source/Action/RequestYPositive.asm) |
| Action | #7784 | #7759 | `LD A,#00` | [RequestYPositive.asm](../Source/Action/RequestYPositive.asm) |
| Action | #7876 | #792E | `LD (IY+#18),#10` | [SpawnAlternate.asm](../Source/Action/SpawnAlternate.asm) |
| Action | #792F | #792E | `LD (IY+#18),#10` | [SpawnAlternate.asm](../Source/Action/SpawnAlternate.asm) |
| Action | #794B | #799C | `LD DE,#0000` | [SpawnAlternate.asm](../Source/Action/SpawnAlternate.asm) |
| Action | #79A8 | #7B61 | `LD A,#00` | [SpawnAlternate.asm](../Source/Action/SpawnAlternate.asm) |
| Action | #79B4 | #7B61 | `LD A,#00` | [SpawnAlternate.asm](../Source/Action/SpawnAlternate.asm) |
| Action | #79C0 | #79DE | `ADD A,#00` | [SpawnAlternate.asm](../Source/Action/SpawnAlternate.asm) |
| Action | #79C9 | #7A6A | `LD (IX+#12),#00` | [SpawnAlternate.asm](../Source/Action/SpawnAlternate.asm) |
| Action | #7A25 | #6D39 | `LD A,#00` | [SpawnAlternate.asm](../Source/Action/SpawnAlternate.asm) |
| Action | #7A31 | #6D3D | `LD A,#00` | [SpawnAlternate.asm](../Source/Action/SpawnAlternate.asm) |
| Action | #7B5B | #7B59 | `LD A,#80` | [ScheduleSpawn.asm](../Source/Action/ScheduleSpawn.asm) |
| Action | #7C5F | #6D39 | `LD A,#00` | [ScheduleSpawn.asm](../Source/Action/ScheduleSpawn.asm) |
| Action | #7C6B | #6D3D | `LD A,#00` | [ScheduleSpawn.asm](../Source/Action/ScheduleSpawn.asm) |
| Action | #7EC3 | #7F0F | `LD DE,#0000` | [StepRecordTowardWideVector.asm](../Source/Action/StepRecordTowardWideVector.asm) |
| Action | #7EC7 | #7F12 | `LD HL,#0000` | [StepRecordTowardWideVector.asm](../Source/Action/StepRecordTowardWideVector.asm) |
| Action | #7ED6 | #7F23 | `LD DE,#0000` | [StepRecordTowardWideVector.asm](../Source/Action/StepRecordTowardWideVector.asm) |
| Action | #7EDA | #7F26 | `LD HL,#0000` | [StepRecordTowardWideVector.asm](../Source/Action/StepRecordTowardWideVector.asm) |
| Action | #7EE9 | #7F37 | `LD DE,#0000` | [StepRecordTowardWideVector.asm](../Source/Action/StepRecordTowardWideVector.asm) |
| Action | #7EED | #7F3A | `LD HL,#0000` | [StepRecordTowardWideVector.asm](../Source/Action/StepRecordTowardWideVector.asm) |
| Action | #A864 | #A85F | `LD A,#00` | [UpdateFrame.asm](../Source/Action/UpdateFrame.asm) |
| Action | #A885 | #E310 | `LD A,#01` | [UpdateFrame.asm](../Source/Action/UpdateFrame.asm) |
| Action | #A89F | #E507 | `LD A,#00` | [UpdateFrame.asm](../Source/Action/UpdateFrame.asm) |
| Action | #A8AF | #664A | `LD A,#00` | [UpdateFrame.asm](../Source/Action/UpdateFrame.asm) |
| Action | #A8B6 | #A8B3 | `LD A,#00` | [UpdateFrame.asm](../Source/Action/UpdateFrame.asm) |
| Action | #A8C2 | #A8BC | `LD A,#00` | [UpdateFrame.asm](../Source/Action/UpdateFrame.asm) |
| Action | #A8C5 | #666B | `LD A,#00` | [UpdateFrame.asm](../Source/Action/UpdateFrame.asm) |
| Action | #A8FA | #ECA9 | `LD HL,#0000` | [UpdateFrame.asm](../Source/Action/UpdateFrame.asm) |
| Action | #A925 | #664A | `LD A,#00` | [UpdateFrame.asm](../Source/Action/UpdateFrame.asm) |
| Action | #A92F | #A92D | `LD A,#80` | [UpdateFrame.asm](../Source/Action/UpdateFrame.asm) |
| Action | #A939 | #ECF6 | `LD HL,#0000` | [UpdateFrame.asm](../Source/Action/UpdateFrame.asm) |
| Action | #A962 | #664A | `LD A,#00` | [UpdateFrame.asm](../Source/Action/UpdateFrame.asm) |
| Action | #A969 | #A966 | `LD A,#00` | [UpdateFrame.asm](../Source/Action/UpdateFrame.asm) |
| Action | #A97B | #664A | `LD A,#00` | [UpdateFrame.asm](../Source/Action/UpdateFrame.asm) |
| Action | #AC4F | #ECA9 | `LD HL,#0000` | [ActivateParameterSet.asm](../Source/Action/ActivateParameterSet.asm) |
| Action | #AC52 | #ECF6 | `LD HL,#0000` | [ActivateParameterSet.asm](../Source/Action/ActivateParameterSet.asm) |
| Action | #AC61 | #F79C | `LD C,#0A` | [ApplyParameterSet.asm](../Source/Action/ApplyParameterSet.asm) |
| Action | #AC68 | #F798 | `LD C,#0A` | [ApplyParameterSet.asm](../Source/Action/ApplyParameterSet.asm) |
| Action | #AC6D | #A968 | `ADD A,#50` | [ApplyParameterSet.asm](../Source/Action/ApplyParameterSet.asm) |
| Action | #AC72 | #63B9 | `ADD A,#32` | [ApplyParameterSet.asm](../Source/Action/ApplyParameterSet.asm) |
| Action | #AC77 | #A8B5 | `ADD A,#14` | [ApplyParameterSet.asm](../Source/Action/ApplyParameterSet.asm) |
| Action | #AC7C | #7B6B | `CP #FD` | [ApplyParameterSet.asm](../Source/Action/ApplyParameterSet.asm) |
| Action | #AC7F | #6874 | `ADD A,#00` | [ApplyParameterSet.asm](../Source/Action/ApplyParameterSet.asm) |
| Action | #AC84 | #6615 | `CP #70` | [ApplyParameterSet.asm](../Source/Action/ApplyParameterSet.asm) |
| Action | #AC89 | #E6E7 | `CP #A0` | [ApplyParameterSet.asm](../Source/Action/ApplyParameterSet.asm) |
| Action | #AC8E | #E823 | `CP #4A` | [ApplyParameterSet.asm](../Source/Action/ApplyParameterSet.asm) |
| Action | #AC93 | #65E5 | `CP #06` | [ApplyParameterSet.asm](../Source/Action/ApplyParameterSet.asm) |
| Action | #AC98 | #79A4 | `CP #F2` | [ApplyParameterSet.asm](../Source/Action/ApplyParameterSet.asm) |
| Action | #AC9D | #7E07 | `OR #32` | [ApplyParameterSet.asm](../Source/Action/ApplyParameterSet.asm) |
| Action | #ACA2 | #7E09 | `LD H,#64` | [ApplyParameterSet.asm](../Source/Action/ApplyParameterSet.asm) |
| Action | #ACA7 | #7DE4 | `OR #20` | [ApplyParameterSet.asm](../Source/Action/ApplyParameterSet.asm) |
| Action | #ACEE | #AF48 | `LD DE,#0000` | [TransformVectorTransposed.asm](../Source/Action/TransformVectorTransposed.asm) |
| Action | #ACF1 | #AF56 | `LD DE,#0000` | [TransformVectorTransposed.asm](../Source/Action/TransformVectorTransposed.asm) |
| Action | #ACF5 | #AF69 | `LD DE,#0000` | [TransformVectorTransposed.asm](../Source/Action/TransformVectorTransposed.asm) |
| Action | #ACFC | #AD08 | `LD SP,#0000` | [TransformVectorTransposed.asm](../Source/Action/TransformVectorTransposed.asm) |
| Action | #AD24 | #CB54 | `LD A,#00` | [SwapCodePatchWords.asm](../Source/Action/SwapCodePatchWords.asm) |
| Action | #AD27 | #CB8B | `LD A,#00` | [SwapCodePatchWords.asm](../Source/Action/SwapCodePatchWords.asm) |
| Action | #AD32 | #CB6F | `LD A,#00` | [SwapCodePatchWords.asm](../Source/Action/SwapCodePatchWords.asm) |
| Action | #AD35 | #CBD8 | `LD A,#00` | [SwapCodePatchWords.asm](../Source/Action/SwapCodePatchWords.asm) |
| Action | #AD40 | #CBBC | `LD A,#00` | [SwapCodePatchWords.asm](../Source/Action/SwapCodePatchWords.asm) |
| Action | #AD43 | #CBEE | `LD A,#00` | [SwapCodePatchWords.asm](../Source/Action/SwapCodePatchWords.asm) |
| Action | #AF10 | #AF14 | `JR NZ,#AF13` | [DivideScaledLogarithmic.asm](../Source/Action/DivideScaledLogarithmic.asm) |
| Action | #AF2B | #AF2F | `JR NZ,#AF2E` | [DivideScaledLogarithmic.asm](../Source/Action/DivideScaledLogarithmic.asm) |
| Action | #AF43 | #AFF1 | `LD IX,#0000` | [ComputePatchedVector.asm](../Source/Action/ComputePatchedVector.asm) |
| Action | #AF7A | #D9B6 | `LD BC,#0000` | [ComputePatchedVector.asm](../Source/Action/ComputePatchedVector.asm) |
| Action | #AFB3 | #D7C4 | `LD BC,#0000` | [ComputePatchedVector.asm](../Source/Action/ComputePatchedVector.asm) |
| Action | #AFEC | #D7A2 | `LD DE,#0000` | [ComputePatchedVector.asm](../Source/Action/ComputePatchedVector.asm) |
| Action | #B075 | #6D0E | `LD A,#00` | [BuildObjectOffsetCoefficients.asm](../Source/Action/BuildObjectOffsetCoefficients.asm) |
| Action | #B0AD | #6D1C | `LD A,#00` | [BuildObjectOffsetCoefficients.asm](../Source/Action/BuildObjectOffsetCoefficients.asm) |
| Action | #B0E5 | #6D2A | `LD A,#00` | [BuildObjectOffsetCoefficients.asm](../Source/Action/BuildObjectOffsetCoefficients.asm) |
| Action | #C9AC | #CB38 | `LD B,#00` | [BuildRenderCoefficients.asm](../Source/Action/BuildRenderCoefficients.asm) |
| Action | #C9AF | #CC29 | `LD D,#00` | [BuildRenderCoefficients.asm](../Source/Action/BuildRenderCoefficients.asm) |
| Action | #C9B4 | #CC25 | `LD B,#00` | [BuildRenderCoefficients.asm](../Source/Action/BuildRenderCoefficients.asm) |
| Action | #C9B9 | #CB3C | `LD D,#00` | [BuildRenderCoefficients.asm](../Source/Action/BuildRenderCoefficients.asm) |
| Action | #C9BD | #CD22 | `LD B,#00` | [BuildRenderCoefficients.asm](../Source/Action/BuildRenderCoefficients.asm) |
| Action | #C9C0 | #CB3A | `LD C,#00` | [BuildRenderCoefficients.asm](../Source/Action/BuildRenderCoefficients.asm) |
| Action | #C9C3 | #CC27 | `LD C,#00` | [BuildRenderCoefficients.asm](../Source/Action/BuildRenderCoefficients.asm) |
| Action | #C9C6 | #CD26 | `LD D,#00` | [BuildRenderCoefficients.asm](../Source/Action/BuildRenderCoefficients.asm) |
| Action | #C9CB | #CD24 | `LD C,#00` | [BuildRenderCoefficients.asm](../Source/Action/BuildRenderCoefficients.asm) |
| Action | #C9F0 | #CD22 | `LD B,#00` | [BuildRenderCoefficients.asm](../Source/Action/BuildRenderCoefficients.asm) |
| Action | #CA0A | #CB38 | `LD B,#00` | [BuildRenderCoefficients.asm](../Source/Action/BuildRenderCoefficients.asm) |
| Action | #CA1D | #CC25 | `LD B,#00` | [BuildRenderCoefficients.asm](../Source/Action/BuildRenderCoefficients.asm) |
| Action | #CA55 | #CB3A | `LD C,#00` | [BuildRenderCoefficients.asm](../Source/Action/BuildRenderCoefficients.asm) |
| Action | #CA66 | #CD24 | `LD C,#00` | [BuildRenderCoefficients.asm](../Source/Action/BuildRenderCoefficients.asm) |
| Action | #CA9E | #CC27 | `LD C,#00` | [BuildRenderCoefficients.asm](../Source/Action/BuildRenderCoefficients.asm) |
| Action | #CAD6 | #CB3C | `LD D,#00` | [BuildRenderCoefficients.asm](../Source/Action/BuildRenderCoefficients.asm) |
| Action | #CAE7 | #CD26 | `LD D,#00` | [BuildRenderCoefficients.asm](../Source/Action/BuildRenderCoefficients.asm) |
| Action | #CB1F | #CC29 | `LD D,#00` | [BuildRenderCoefficients.asm](../Source/Action/BuildRenderCoefficients.asm) |
| Action | #CB87 | #D5FC | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CBD4 | #D62F | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CC21 | #D662 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CC77 | #D61E | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CCC7 | #D651 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CD17 | #D684 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CD6E | #D60D | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CDB8 | #D640 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CE02 | #D673 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CE09 | #D60D | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CE0F | #D640 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CE15 | #D673 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CE1C | #D60D | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CE22 | #D640 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CE28 | #D673 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CE3A | #D5FC | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CE40 | #D62F | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CE46 | #D662 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CE4E | #D61E | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CE56 | #D651 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CE5E | #D684 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CE65 | #D5FC | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CE6B | #D62F | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CE71 | #D662 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CE77 | #D61E | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CE7D | #D651 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CE83 | #D684 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CE8C | #D5FC | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CE94 | #D62F | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CE9C | #D662 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CEA2 | #D61E | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CEA8 | #D651 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CEAE | #D684 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CEB7 | #D5FC | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CEBF | #D62F | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CEC7 | #D662 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CECF | #D61E | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CED7 | #D651 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #CEDF | #D684 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/Action/ComposeRenderMatrix.asm) |
| Action | #D10A | #D129 | `LD SP,#0000` | [ClearWorkBuffer.asm](../Source/Action/ClearWorkBuffer.asm) |
| Action | #D239 | #D244 | `JP #D100` | [PolygonFillRows.asm](../Source/Action/PolygonFillRows.asm) |
| Action | #D284 | #D275 | `LD HL,#0000` | [UpdatePolygonLeftEdge.asm](../Source/Action/UpdatePolygonLeftEdge.asm) |
| Action | #D288 | #D217 | `ADD A,#00` | [UpdatePolygonLeftEdge.asm](../Source/Action/UpdatePolygonLeftEdge.asm) |
| Action | #D290 | #D4C4 | `LD E,#00` | [UpdatePolygonLeftEdge.asm](../Source/Action/UpdatePolygonLeftEdge.asm) |
| Action | #D2DF | #D213 | `SUB #00` | [UpdatePolygonLeftEdge.asm](../Source/Action/UpdatePolygonLeftEdge.asm) |
| Action | #D2FC | #D213 | `SUB #00` | [UpdatePolygonLeftEdge.asm](../Source/Action/UpdatePolygonLeftEdge.asm) |
| Action | #D31C | #D213 | `SUB #00` | [UpdatePolygonLeftEdge.asm](../Source/Action/UpdatePolygonLeftEdge.asm) |
| Action | #D36B | #D213 | `SUB #00` | [UpdatePolygonLeftEdge.asm](../Source/Action/UpdatePolygonLeftEdge.asm) |
| Action | #D38D | #D22A | `CP #00` | [UpdatePolygonLeftEdge.asm](../Source/Action/UpdatePolygonLeftEdge.asm) |
| Action | #D392 | #D22C | `JR NC,#D263` | [UpdatePolygonLeftEdge.asm](../Source/Action/UpdatePolygonLeftEdge.asm) |
| Action | #D399 | #D213 | `SUB #00` | [UpdatePolygonLeftEdge.asm](../Source/Action/UpdatePolygonLeftEdge.asm) |
| Action | #D3C2 | #D3B0 | `LD HL,#0000` | [UpdatePolygonRightEdge.asm](../Source/Action/UpdatePolygonRightEdge.asm) |
| Action | #D3C6 | #D223 | `ADD A,#00` | [UpdatePolygonRightEdge.asm](../Source/Action/UpdatePolygonRightEdge.asm) |
| Action | #D3CF | #D387 | `LD L,#00` | [UpdatePolygonRightEdge.asm](../Source/Action/UpdatePolygonRightEdge.asm) |
| Action | #D41E | #D21F | `SUB #00` | [UpdatePolygonRightEdge.asm](../Source/Action/UpdatePolygonRightEdge.asm) |
| Action | #D43A | #D21F | `SUB #00` | [UpdatePolygonRightEdge.asm](../Source/Action/UpdatePolygonRightEdge.asm) |
| Action | #D459 | #D21F | `SUB #00` | [UpdatePolygonRightEdge.asm](../Source/Action/UpdatePolygonRightEdge.asm) |
| Action | #D4A6 | #D21F | `SUB #00` | [UpdatePolygonRightEdge.asm](../Source/Action/UpdatePolygonRightEdge.asm) |
| Action | #D4D0 | #D22A | `CP #00` | [SelectPolygonRowLimit.asm](../Source/Action/SelectPolygonRowLimit.asm) |
| Action | #D4D5 | #D22C | `JR NC,#D263` | [SelectPolygonRowLimit.asm](../Source/Action/SelectPolygonRowLimit.asm) |
| Action | #D4DF | #D22A | `CP #00` | [SelectPolygonRowLimit.asm](../Source/Action/SelectPolygonRowLimit.asm) |
| Action | #D4E4 | #D22C | `JR NC,#D263` | [SelectPolygonRowLimit.asm](../Source/Action/SelectPolygonRowLimit.asm) |
| Action | #D4EA | #D22A | `CP #00` | [SelectPolygonRowLimit.asm](../Source/Action/SelectPolygonRowLimit.asm) |
| Action | #D4EF | #D22C | `JR NC,#D263` | [SelectPolygonRowLimit.asm](../Source/Action/SelectPolygonRowLimit.asm) |
| Action | #D4F5 | #D21F | `SUB #00` | [SetShortNegativeRightStep.asm](../Source/Action/SetShortNegativeRightStep.asm) |
| Action | #D517 | #D3B7 | `CP #00` | [PreparePolygonFill.asm](../Source/Action/PreparePolygonFill.asm) |
| Action | #D537 | #D4C2 | `LD L,#00` | [PreparePolygonFill.asm](../Source/Action/PreparePolygonFill.asm) |
| Action | #D53B | #D4C4 | `LD E,#00` | [PreparePolygonFill.asm](../Source/Action/PreparePolygonFill.asm) |
| Action | #D53E | #D387 | `LD L,#00` | [PreparePolygonFill.asm](../Source/Action/PreparePolygonFill.asm) |
| Action | #D54C | #D275 | `LD HL,#0000` | [PreparePolygonFill.asm](../Source/Action/PreparePolygonFill.asm) |
| Action | #D55C | #D3B0 | `LD HL,#0000` | [PreparePolygonFill.asm](../Source/Action/PreparePolygonFill.asm) |
| Action | #D56A | #D1FF | `XOR #00` | [PreparePolygonFill.asm](../Source/Action/PreparePolygonFill.asm) |
| Action | #D56D | #D258 | `XOR #00` | [PreparePolygonFill.asm](../Source/Action/PreparePolygonFill.asm) |
| Action | #D5AA | #D264 | `LD SP,#0000` | [PreparePolygonFill.asm](../Source/Action/PreparePolygonFill.asm) |
| Action | #D5BA | #D22A | `CP #00` | [PreparePolygonFill.asm](../Source/Action/PreparePolygonFill.asm) |
| Action | #D5BF | #D22C | `JR NC,#D263` | [PreparePolygonFill.asm](../Source/Action/PreparePolygonFill.asm) |
| Action | #D5D5 | #D699 | `LD SP,#8E00` | [TransformObjectVertices.asm](../Source/Action/TransformObjectVertices.asm) |
| Action | #D5DB | #D7AC | `JR #D7AB` | [TransformObjectVertices.asm](../Source/Action/TransformObjectVertices.asm) |
| Action | #D5DE | #D7C7 | `JR #D7C6` | [TransformObjectVertices.asm](../Source/Action/TransformObjectVertices.asm) |
| Action | #D5E1 | #D9B9 | `JR #D9B8` | [TransformObjectVertices.asm](../Source/Action/TransformObjectVertices.asm) |
| Action | #D609 | #D69D | `LD BC,#0000` | [PrepareRenderVertexProducts.asm](../Source/Action/PrepareRenderVertexProducts.asm) |
| Action | #D61A | #D6A0 | `LD DE,#0000` | [PrepareRenderVertexProducts.asm](../Source/Action/PrepareRenderVertexProducts.asm) |
| Action | #D62B | #D6A3 | `LD HL,#0000` | [PrepareRenderVertexProducts.asm](../Source/Action/PrepareRenderVertexProducts.asm) |
| Action | #D63C | #D69C | `LD BC,#0000` | [PrepareRenderVertexProducts.asm](../Source/Action/PrepareRenderVertexProducts.asm) |
| Action | #D64D | #D69F | `LD DE,#0000` | [PrepareRenderVertexProducts.asm](../Source/Action/PrepareRenderVertexProducts.asm) |
| Action | #D65E | #D6A2 | `LD HL,#0000` | [PrepareRenderVertexProducts.asm](../Source/Action/PrepareRenderVertexProducts.asm) |
| Action | #D66F | #D6E2 | `LD DE,#0000` | [PrepareRenderVertexProducts.asm](../Source/Action/PrepareRenderVertexProducts.asm) |
| Action | #D680 | #D6E1 | `LD DE,#0000` | [PrepareRenderVertexProducts.asm](../Source/Action/PrepareRenderVertexProducts.asm) |
| Action | #D691 | #D6DF | `LD A,#00` | [PrepareRenderVertexProducts.asm](../Source/Action/PrepareRenderVertexProducts.asm) |
| Action | #D694 | #D79D | `LD SP,#0000` | [ProjectRenderVertexGroup.asm](../Source/Action/ProjectRenderVertexGroup.asm) |
| Action | #D6A6 | #D706 | `LD DE,#0000` | [ProjectRenderVertexGroup.asm](../Source/Action/ProjectRenderVertexGroup.asm) |
| Action | #D6B4 | #D73A | `LD DE,#0000` | [ProjectRenderVertexGroup.asm](../Source/Action/ProjectRenderVertexGroup.asm) |
| Action | #D6BA | #D747 | `LD DE,#0000` | [ProjectRenderVertexGroup.asm](../Source/Action/ProjectRenderVertexGroup.asm) |
| Action | #D6BE | #D756 | `LD DE,#0000` | [ProjectRenderVertexGroup.asm](../Source/Action/ProjectRenderVertexGroup.asm) |
| Action | #D6C9 | #D77B | `LD DE,#0000` | [ProjectRenderVertexGroup.asm](../Source/Action/ProjectRenderVertexGroup.asm) |
| Action | #D6CD | #D788 | `LD DE,#0000` | [ProjectRenderVertexGroup.asm](../Source/Action/ProjectRenderVertexGroup.asm) |
| Action | #D6D3 | #D761 | `LD DE,#0000` | [ProjectRenderVertexGroup.asm](../Source/Action/ProjectRenderVertexGroup.asm) |
| Action | #D6D9 | #D76E | `LD DE,#0000` | [ProjectRenderVertexGroup.asm](../Source/Action/ProjectRenderVertexGroup.asm) |
| Action | #D6F6 | #D77E | `LD A,#00` | [ProjectRenderVertexGroup.asm](../Source/Action/ProjectRenderVertexGroup.asm) |
| Action | #D6FA | #D78B | `LD A,#00` | [ProjectRenderVertexGroup.asm](../Source/Action/ProjectRenderVertexGroup.asm) |
| Action | #D6FE | #D764 | `LD A,#00` | [ProjectRenderVertexGroup.asm](../Source/Action/ProjectRenderVertexGroup.asm) |
| Action | #D702 | #D771 | `LD A,#00` | [ProjectRenderVertexGroup.asm](../Source/Action/ProjectRenderVertexGroup.asm) |
| Action | #D799 | #D699 | `LD SP,#8E00` | [ProjectRenderVertexGroup.asm](../Source/Action/ProjectRenderVertexGroup.asm) |
| Action | #D7D0 | #D9C3 | `LD DE,#0000` | [ProjectRenderVertex.asm](../Source/Action/ProjectRenderVertex.asm) |
| Action | #DBE2 | #D560 | `LD A,#00` | [RenderClippedRecords.asm](../Source/Action/RenderClippedRecords.asm) |
| Action | #DC52 | #DE0F | `ADD A,#00` | [RenderClippedRecords.asm](../Source/Action/RenderClippedRecords.asm) |
| Action | #DD3E | #D560 | `LD A,#00` | [RenderInsideRecords.asm](../Source/Action/RenderInsideRecords.asm) |
| Action | #DDA0 | #DE0F | `ADD A,#00` | [RenderInsideRecords.asm](../Source/Action/RenderInsideRecords.asm) |
| Action | #DDFC | #DEED | `LD SP,#0000` | [DrawLinearLine.asm](../Source/Action/DrawLinearLine.asm) |
| Action | #DE35 | #DE3F | `NOP` | [DrawLinearLine.asm](../Source/Action/DrawLinearLine.asm) |
| Action | #DE3B | #DE42 | `JR C,#DE4F` | [DrawLinearLine.asm](../Source/Action/DrawLinearLine.asm) |
| Action | #DE68 | #DE72 | `NOP` | [DrawLinearLine.asm](../Source/Action/DrawLinearLine.asm) |
| Action | #DE6E | #DE7C | `JR C,#DE84` | [DrawLinearLine.asm](../Source/Action/DrawLinearLine.asm) |
| Action | #DE99 | #DEA3 | `NOP` | [DrawLinearLine.asm](../Source/Action/DrawLinearLine.asm) |
| Action | #DE9F | #DEA6 | `JR C,#DEB3` | [DrawLinearLine.asm](../Source/Action/DrawLinearLine.asm) |
| Action | #DECC | #DED6 | `NOP` | [DrawLinearLine.asm](../Source/Action/DrawLinearLine.asm) |
| Action | #DED2 | #DEE0 | `JR C,#DEE8` | [DrawLinearLine.asm](../Source/Action/DrawLinearLine.asm) |
| Action | #DFCF | #DFE4 | `LD SP,#0000` | [CheckFaceOrientation.asm](../Source/Action/CheckFaceOrientation.asm) |
| Action | #E048 | #E021 | `LD A,#00` | [RenderSceneFrame.asm](../Source/Action/RenderSceneFrame.asm) |
| Action | #E04B | #ED83 | `LD A,#00` | [RenderSceneFrame.asm](../Source/Action/RenderSceneFrame.asm) |
| Action | #E065 | #CB3E | `LD A,#00` | [RenderSceneFrame.asm](../Source/Action/RenderSceneFrame.asm) |
| Action | #E070 | #CB8B | `LD A,#00` | [RenderSceneFrame.asm](../Source/Action/RenderSceneFrame.asm) |
| Action | #E07B | #CBD8 | `LD A,#00` | [RenderSceneFrame.asm](../Source/Action/RenderSceneFrame.asm) |
| Action | #E086 | #CB54 | `LD A,#00` | [RenderSceneFrame.asm](../Source/Action/RenderSceneFrame.asm) |
| Action | #E091 | #CBA1 | `LD A,#00` | [RenderSceneFrame.asm](../Source/Action/RenderSceneFrame.asm) |
| Action | #E09C | #CBEE | `LD A,#00` | [RenderSceneFrame.asm](../Source/Action/RenderSceneFrame.asm) |
| Action | #E0A7 | #CB6F | `LD A,#00` | [RenderSceneFrame.asm](../Source/Action/RenderSceneFrame.asm) |
| Action | #E0B2 | #CBBC | `LD A,#00` | [RenderSceneFrame.asm](../Source/Action/RenderSceneFrame.asm) |
| Action | #E0BD | #CC09 | `LD A,#00` | [RenderSceneFrame.asm](../Source/Action/RenderSceneFrame.asm) |
| Action | #E0D7 | #E4A7 | `LD SP,#0000` | [RenderSceneFrame.asm](../Source/Action/RenderSceneFrame.asm) |
| Action | #E101 | #AF48 | `LD DE,#0000` | [RenderSceneFrame.asm](../Source/Action/RenderSceneFrame.asm) |
| Action | #E113 | #AF56 | `LD DE,#0000` | [RenderSceneFrame.asm](../Source/Action/RenderSceneFrame.asm) |
| Action | #E125 | #AF69 | `LD DE,#0000` | [RenderSceneFrame.asm](../Source/Action/RenderSceneFrame.asm) |
| Action | #E19D | #ED83 | `LD A,#00` | [RenderSceneFrame.asm](../Source/Action/RenderSceneFrame.asm) |
| Action | #E1BC | #E1C8 | `JR #E1C7` | [PrepareProjectionScale.asm](../Source/Action/PrepareProjectionScale.asm) |
| Action | #E1BF | #E232 | `JR #E231` | [PrepareProjectionScale.asm](../Source/Action/PrepareProjectionScale.asm) |
| Action | #E1C2 | #E26B | `JR #E26A` | [PrepareProjectionScale.asm](../Source/Action/PrepareProjectionScale.asm) |
| Action | #E1CE | #E2C5 | `LD HL,#0000` | [PrepareProjectionScale.asm](../Source/Action/PrepareProjectionScale.asm) |
| Action | #E2D1 | #E331 | `LD HL,#0000` | [PrepareProjectedBounds.asm](../Source/Action/PrepareProjectedBounds.asm) |
| Action | #E2E1 | #E33A | `LD DE,#0000` | [PrepareProjectedBounds.asm](../Source/Action/PrepareProjectedBounds.asm) |
| Action | #E2EF | #E372 | `LD BC,#0000` | [PrepareProjectedBounds.asm](../Source/Action/PrepareProjectedBounds.asm) |
| Action | #E30C | #E375 | `LD DE,#0000` | [PrepareProjectedBounds.asm](../Source/Action/PrepareProjectedBounds.asm) |
| Action | #E362 | #E310 | `LD A,#01` | [CaptureProjectedRecord.asm](../Source/Action/CaptureProjectedRecord.asm) |
| Action | #E366 | #635C | `LD HL,#0000` | [CaptureProjectedRecord.asm](../Source/Action/CaptureProjectedRecord.asm) |
| Action | #E3C2 | #E021 | `LD A,#00` | [FollowProjectedTarget.asm](../Source/Action/FollowProjectedTarget.asm) |
| Action | #E3CC | #AA8E | `LD A,#00` | [FollowProjectedTarget.asm](../Source/Action/FollowProjectedTarget.asm) |
| Action | #E3D2 | #ECA9 | `LD HL,#0000` | [FollowProjectedTarget.asm](../Source/Action/FollowProjectedTarget.asm) |
| Action | #E3ED | #ECA9 | `LD HL,#0000` | [FollowProjectedTarget.asm](../Source/Action/FollowProjectedTarget.asm) |
| Action | #E4B2 | #E4D6 | `LD SP,#0000` | [ReadRenderQueue.asm](../Source/Action/ReadRenderQueue.asm) |
| Action | #E4C8 | #D9B6 | `LD BC,#0000` | [ReadRenderQueue.asm](../Source/Action/ReadRenderQueue.asm) |
| Action | #E4CC | #D7C4 | `LD BC,#0000` | [ReadRenderQueue.asm](../Source/Action/ReadRenderQueue.asm) |
| Action | #E4D1 | #D7A2 | `LD DE,#0000` | [ReadRenderQueue.asm](../Source/Action/ReadRenderQueue.asm) |
| Action | #E54D | #E507 | `LD A,#00` | [ReverseCloseRecordState.asm](../Source/Action/ReverseCloseRecordState.asm) |
| Action | #E55C | #E605 | `LD SP,#0000` | [PrepareRecordScale.asm](../Source/Action/PrepareRecordScale.asm) |
| Action | #E56A | #E68C | `LD HL,#0000` | [PrepareRecordScale.asm](../Source/Action/PrepareRecordScale.asm) |
| Action | #E571 | #E5B3 | `LD DE,#0000` | [PrepareRecordScale.asm](../Source/Action/PrepareRecordScale.asm) |
| Action | #E577 | #E692 | `LD HL,#0000` | [PrepareRecordScale.asm](../Source/Action/PrepareRecordScale.asm) |
| Action | #E57E | #E5D2 | `LD DE,#0000` | [PrepareRecordScale.asm](../Source/Action/PrepareRecordScale.asm) |
| Action | #E584 | #E698 | `LD HL,#0000` | [PrepareRecordScale.asm](../Source/Action/PrepareRecordScale.asm) |
| Action | #E58B | #E5ED | `LD DE,#0000` | [PrepareRecordScale.asm](../Source/Action/PrepareRecordScale.asm) |
| Action | #E59A | #E59E | `JR #E59D` | [PrepareRecordScale.asm](../Source/Action/PrepareRecordScale.asm) |
| Action | #E63E | #E644 | `LD A,#00` | [UpdateRecordComponents.asm](../Source/Action/UpdateRecordComponents.asm) |
| Action | #E64B | #E644 | `LD A,#00` | [UpdateRecordComponents.asm](../Source/Action/UpdateRecordComponents.asm) |
| Action | #E68E | #E5B3 | `LD DE,#0000` | [RestoreHalvedOffsets.asm](../Source/Action/RestoreHalvedOffsets.asm) |
| Action | #E694 | #E5D2 | `LD DE,#0000` | [RestoreHalvedOffsets.asm](../Source/Action/RestoreHalvedOffsets.asm) |
| Action | #E69A | #E5ED | `LD DE,#0000` | [RestoreHalvedOffsets.asm](../Source/Action/RestoreHalvedOffsets.asm) |
| Action | #E770 | #E796 | `LD IY,#0000` | [PrepareLinkedRecordContext.asm](../Source/Action/PrepareLinkedRecordContext.asm) |
| Action | #E77E | #F1ED | `LD DE,#0000` | [PrepareLinkedRecordContext.asm](../Source/Action/PrepareLinkedRecordContext.asm) |
| Action | #E787 | #F1F0 | `LD BC,#0000` | [PrepareLinkedRecordContext.asm](../Source/Action/PrepareLinkedRecordContext.asm) |
| Action | #E790 | #F1FE | `LD BC,#0000` | [PrepareLinkedRecordContext.asm](../Source/Action/PrepareLinkedRecordContext.asm) |
| Action | #E7A2 | #D9B6 | `LD BC,#0000` | [LoadLinkedRecordVectors.asm](../Source/Action/LoadLinkedRecordVectors.asm) |
| Action | #E7A6 | #AF48 | `LD DE,#0000` | [LoadLinkedRecordVectors.asm](../Source/Action/LoadLinkedRecordVectors.asm) |
| Action | #E7AA | #AF56 | `LD DE,#0000` | [LoadLinkedRecordVectors.asm](../Source/Action/LoadLinkedRecordVectors.asm) |
| Action | #E7AE | #AF69 | `LD DE,#0000` | [LoadLinkedRecordVectors.asm](../Source/Action/LoadLinkedRecordVectors.asm) |
| Action | #E7B5 | #D7C4 | `LD BC,#0000` | [LoadLinkedRecordVectors.asm](../Source/Action/LoadLinkedRecordVectors.asm) |
| Action | #E7BB | #D7A2 | `LD DE,#0000` | [LoadLinkedRecordVectors.asm](../Source/Action/LoadLinkedRecordVectors.asm) |
| Action | #E7D3 | #AF48 | `LD DE,#0000` | [LoadLinkedRecordVectors.asm](../Source/Action/LoadLinkedRecordVectors.asm) |
| Action | #E7DC | #AF56 | `LD DE,#0000` | [LoadLinkedRecordVectors.asm](../Source/Action/LoadLinkedRecordVectors.asm) |
| Action | #E7E5 | #AF69 | `LD DE,#0000` | [LoadLinkedRecordVectors.asm](../Source/Action/LoadLinkedRecordVectors.asm) |
| Action | #E7EC | #D9B6 | `LD BC,#0000` | [LoadLinkedRecordVectors.asm](../Source/Action/LoadLinkedRecordVectors.asm) |
| Action | #E7F6 | #D7C4 | `LD BC,#0000` | [LoadLinkedRecordVectors.asm](../Source/Action/LoadLinkedRecordVectors.asm) |
| Action | #E7FF | #D7A2 | `LD DE,#0000` | [LoadLinkedRecordVectors.asm](../Source/Action/LoadLinkedRecordVectors.asm) |
| Action | #E870 | #E8F1 | `LD (IY+#0A),#02` | [SpawnLinkedClass9Records.asm](../Source/Action/SpawnLinkedClass9Records.asm) |
| Action | #E9C4 | #E9E7 | `CP #FF` | [FindNearestListedRecord.asm](../Source/Action/FindNearestListedRecord.asm) |
| Action | #E9EA | #E9E7 | `CP #FF` | [FindNearestListedRecord.asm](../Source/Action/FindNearestListedRecord.asm) |
| Action | #E9F0 | #E9FE | `LD A,#00` | [FindNearestListedRecord.asm](../Source/Action/FindNearestListedRecord.asm) |
| Action | #EA34 | #EAC4 | `OR #A0` | [PrepareLargeEffect.asm](../Source/Action/PrepareLargeEffect.asm) |
| Action | #EA60 | #6D39 | `LD A,#00` | [AllocateLargeEffect.asm](../Source/Action/AllocateLargeEffect.asm) |
| Action | #EA6C | #6D3D | `LD A,#00` | [AllocateLargeEffect.asm](../Source/Action/AllocateLargeEffect.asm) |
| Action | #EAE3 | #ECF6 | `LD HL,#0000` | [AllocateLargeEffect.asm](../Source/Action/AllocateLargeEffect.asm) |
| Action | #ECDD | #ECA9 | `LD HL,#0000` | [UpdateAyEffects.asm](../Source/Action/UpdateAyEffects.asm) |
| Action | #ECE4 | #ECAA | `LD HL,#0000` | [UpdateAyEffects.asm](../Source/Action/UpdateAyEffects.asm) |
| Action | #ED2E | #ECF6 | `LD HL,#0000` | [UpdateAyEffects.asm](../Source/Action/UpdateAyEffects.asm) |
| Action | #ED35 | #ECF7 | `LD HL,#0000` | [UpdateAyEffects.asm](../Source/Action/UpdateAyEffects.asm) |
| Action | #EFBF | #EFBD | `LD A,#11` | [AdvanceObjectPhaseWait.asm](../Source/Action/AdvanceObjectPhaseWait.asm) |
| Action | #F093 | #F09D | `CP #28` | [UpdateNearVectorPhase.asm](../Source/Action/UpdateNearVectorPhase.asm) |
| Action | #F101 | #B045 | `LD A,#00` | [PrepareObjectOffsetTransform.asm](../Source/Action/PrepareObjectOffsetTransform.asm) |
| Action | #F109 | #B04F | `LD A,#00` | [PrepareObjectOffsetTransform.asm](../Source/Action/PrepareObjectOffsetTransform.asm) |
| Action | #F10F | #B05C | `LD A,#00` | [PrepareObjectOffsetTransform.asm](../Source/Action/PrepareObjectOffsetTransform.asm) |
| Action | #F3F5 | #F3F1 | `LD A,#0A` | [SpawnPeriodicClass3Record.asm](../Source/Action/SpawnPeriodicClass3Record.asm) |
| Action | #F49F | #F49D | `LD A,#92` | [SweepClass17AndPrepareSpawn.asm](../Source/Action/SweepClass17AndPrepareSpawn.asm) |
| Action | #F575 | #E5B0 | `LD HL,#0000` | [ResetRecordUpdateBases.asm](../Source/Action/ResetRecordUpdateBases.asm) |
| Action | #F578 | #E5CF | `LD HL,#0000` | [ResetRecordUpdateBases.asm](../Source/Action/ResetRecordUpdateBases.asm) |
| Action | #F57B | #E5EA | `LD HL,#0000` | [ResetRecordUpdateBases.asm](../Source/Action/ResetRecordUpdateBases.asm) |
| Action | #F611 | #E5B0 | `LD HL,#0000` | [ApproachTargetRecordAndResolve.asm](../Source/Action/ApproachTargetRecordAndResolve.asm) |
| Action | #F614 | #E5CF | `LD HL,#0000` | [ApproachTargetRecordAndResolve.asm](../Source/Action/ApproachTargetRecordAndResolve.asm) |
| Action | #F617 | #E5EA | `LD HL,#0000` | [ApproachTargetRecordAndResolve.asm](../Source/Action/ApproachTargetRecordAndResolve.asm) |
| Action | #F694 | #E5B0 | `LD HL,#0000` | [ResetIdleRecordBases.asm](../Source/Action/ResetIdleRecordBases.asm) |
| Action | #F697 | #E5CF | `LD HL,#0000` | [ResetIdleRecordBases.asm](../Source/Action/ResetIdleRecordBases.asm) |
| Action | #F69A | #E5EA | `LD HL,#0000` | [ResetIdleRecordBases.asm](../Source/Action/ResetIdleRecordBases.asm) |
| Action | #F6D3 | #B045 | `LD A,#00` | [ApplyRecordLocalOffsets.asm](../Source/Action/ApplyRecordLocalOffsets.asm) |
| Action | #F6DB | #B04F | `LD A,#00` | [ApplyRecordLocalOffsets.asm](../Source/Action/ApplyRecordLocalOffsets.asm) |
| Action | #F6E1 | #B05C | `LD A,#00` | [ApplyRecordLocalOffsets.asm](../Source/Action/ApplyRecordLocalOffsets.asm) |
| Action | #F711 | #6D39 | `LD A,#00` | [StartSmallRecordEffect.asm](../Source/Action/StartSmallRecordEffect.asm) |
| Action | #F71D | #6D3D | `LD A,#00` | [StartSmallRecordEffect.asm](../Source/Action/StartSmallRecordEffect.asm) |
| ActionBoot | #4267 | #5E20 | `LD DE,#0000` | [InitializeFlight.asm](../Source/ActionBoot/InitializeFlight.asm) |
| ActionBoot | #426A | #5E23 | `LD B,#00` | [InitializeFlight.asm](../Source/ActionBoot/InitializeFlight.asm) |
| ActionBoot | #434C | #AA9A | `LD A,#00` | [InitializeRandomStates.asm](../Source/ActionBoot/InitializeRandomStates.asm) |
| ActionBoot | #4351 | #A8BC | `LD A,#00` | [InitializeRandomStates.asm](../Source/ActionBoot/InitializeRandomStates.asm) |
| Controls | #C882 | #CA8A | `LD SP,#0000` | [CopyScreenRows.asm](../Source/Controls/CopyScreenRows.asm) |
| Controls | #C886 | #CA84 | `LD A,#00` | [CopyScreenRows.asm](../Source/Controls/CopyScreenRows.asm) |
| Controls | #CAAD | #CA8F | `LD BC,#0000` | [NextBufferRandom.asm](../Source/Controls/NextBufferRandom.asm) |
| Controls | #CC47 | #CE1E | `LD C,#00` | [UpdateBufferPoints.asm](../Source/Controls/UpdateBufferPoints.asm) |
| Controls | #CC4A | #CE65 | `LD C,#00` | [UpdateBufferPoints.asm](../Source/Controls/UpdateBufferPoints.asm) |
| Controls | #CC50 | #CCD2 | `LD E,#00` | [UpdateBufferPoints.asm](../Source/Controls/UpdateBufferPoints.asm) |
| Controls | #CC55 | #CD9D | `LD E,#00` | [UpdateBufferPoints.asm](../Source/Controls/UpdateBufferPoints.asm) |
| Controls | #CC5D | #CC7E | `LD E,#00` | [UpdateBufferPoints.asm](../Source/Controls/UpdateBufferPoints.asm) |
| Controls | #CC60 | #CD49 | `LD E,#00` | [UpdateBufferPoints.asm](../Source/Controls/UpdateBufferPoints.asm) |
| Controls | #CC6F | #CD31 | `CALL #CE16` | [UpdateBufferPoints.asm](../Source/Controls/UpdateBufferPoints.asm) |
| Controls | #CC72 | #CDFC | `CALL #CE16` | [UpdateBufferPoints.asm](../Source/Controls/UpdateBufferPoints.asm) |
| Controls | #CD3F | #CE0B | `LD (HL),#00` | [UpdateBufferPoints.asm](../Source/Controls/UpdateBufferPoints.asm) |
| Controls | #CE1A | #CE17 | `LD A,#00` | [RespawnPointIndexPos.asm](../Source/Controls/RespawnPointIndexPos.asm) |
| Controls | #CE61 | #CE5E | `LD A,#00` | [RespawnPointIndexNeg.asm](../Source/Controls/RespawnPointIndexNeg.asm) |
| Controls | #CEAE | #CEB4 | `JR #CEB3` | [FillEvenSpan.asm](../Source/Controls/FillEvenSpan.asm) |
| Controls | #CEFA | #D240 | `LD IX,#0000` | [ProjectAndDrawBody.asm](../Source/Controls/ProjectAndDrawBody.asm) |
| Controls | #D58D | #D5B5 | `LD DE,#0020` | [PrepareInteriorSpan.asm](../Source/Controls/PrepareInteriorSpan.asm) |
| Controls | #D598 | #D5B5 | `LD DE,#0020` | [PrepareInteriorSpan.asm](../Source/Controls/PrepareInteriorSpan.asm) |
| Controls | #D59E | #D600 | `CP #00` | [PrepareInteriorSpan.asm](../Source/Controls/PrepareInteriorSpan.asm) |
| Controls | #D66B | #D672 | `LD A,#00` | [CircleRasterCore.asm](../Source/Controls/CircleRasterCore.asm) |
| Controls | #D6FE | #D705 | `LD A,#00` | [CircleRasterCore.asm](../Source/Controls/CircleRasterCore.asm) |
| Controls | #D70A | #D716 | `JR #D727` | [CircleRasterCore.asm](../Source/Controls/CircleRasterCore.asm) |
| Controls | #D76B | #D772 | `LD A,#00` | [LeftClippedCircleCore.asm](../Source/Controls/LeftClippedCircleCore.asm) |
| Controls | #D7F6 | #D7FD | `LD A,#00` | [LeftClippedCircleCore.asm](../Source/Controls/LeftClippedCircleCore.asm) |
| Controls | #D802 | #D80E | `JR #D80D` | [LeftClippedCircleCore.asm](../Source/Controls/LeftClippedCircleCore.asm) |
| Controls | #D865 | #D86C | `LD A,#00` | [RightClippedCircleCore.asm](../Source/Controls/RightClippedCircleCore.asm) |
| Controls | #D8E8 | #D8EF | `LD A,#00` | [RightClippedCircleCore.asm](../Source/Controls/RightClippedCircleCore.asm) |
| Controls | #D8F4 | #D900 | `JR #D8FF` | [RightClippedCircleCore.asm](../Source/Controls/RightClippedCircleCore.asm) |
| Controls | #DA7C | #DA83 | `LD A,#00` | [DrawSmallBody.asm](../Source/Controls/DrawSmallBody.asm) |
| Controls | #DAE0 | #5E33 | `LD SP,#0000` | [RunTemporaryModule.asm](../Source/Controls/RunTemporaryModule.asm) |
| Controls | #DE07 | #7B60 | `LD A,#00` | [ResetFlightContext.asm](../Source/Controls/ResetFlightContext.asm) |
| Controls | #DE1D | #688B | `LD A,#00` | [BuildParameterTables.asm](../Source/Controls/BuildParameterTables.asm) |
| Controls | #E021 | #E089 | `LD SP,#0000` | [UpdateGlyphIndicators.asm](../Source/Controls/UpdateGlyphIndicators.asm) |
| Controls | #E295 | #E48F | `LD SP,#0000` | [DrawRadar.asm](../Source/Controls/DrawRadar.asm) |
| Controls | #E2B2 | #E2B0 | `LD L,#00` | [DrawRadar.asm](../Source/Controls/DrawRadar.asm) |
| Controls | #E2C1 | #E2BC | `LD A,#00` | [DrawRadar.asm](../Source/Controls/DrawRadar.asm) |
| Controls | #E2C4 | #E471 | `LD A,#00` | [DrawRadar.asm](../Source/Controls/DrawRadar.asm) |
| Controls | #E47E | #E471 | `LD A,#00` | [DrawRadar.asm](../Source/Controls/DrawRadar.asm) |
| Controls | #EC11 | #ECA3 | `LD HL,#0000` | [InitializeTextWindow.asm](../Source/Controls/InitializeTextWindow.asm) |
| Controls | #EC17 | #ECAA | `LD HL,#0000` | [InitializeTextWindow.asm](../Source/Controls/InitializeTextWindow.asm) |
| Controls | #EC1C | #EC5D | `LD HL,#EC80` | [InitializeTextWindow.asm](../Source/Controls/InitializeTextWindow.asm) |
| Controls | #EC7B | #EC5D | `LD HL,#EC80` | [QueueTextItem.asm](../Source/Controls/QueueTextItem.asm) |
| Controls | #ECAE | #ECAA | `LD HL,#0000` | [ConsumeTextQueue.asm](../Source/Controls/ConsumeTextQueue.asm) |
| Controls | #ECC5 | #EFD6 | `LD C,#00` | [ConsumeTextQueue.asm](../Source/Controls/ConsumeTextQueue.asm) |
| Controls | #ECD4 | #ECA3 | `LD HL,#0000` | [ConsumeTextQueue.asm](../Source/Controls/ConsumeTextQueue.asm) |
| Controls | #ECE5 | #ECA3 | `LD HL,#0000` | [ConsumeTextQueue.asm](../Source/Controls/ConsumeTextQueue.asm) |
| Controls | #ECEA | #EFD6 | `LD C,#00` | [ConsumeTextQueue.asm](../Source/Controls/ConsumeTextQueue.asm) |
| Controls | #ED28 | #EFC1 | `LD SP,#0000` | [ScrollTextWindow.asm](../Source/Controls/ScrollTextWindow.asm) |
| Controls | #EFEE | #EFD6 | `LD C,#00` | [PrintTextGlyph.asm](../Source/Controls/PrintTextGlyph.asm) |
| Controls | #F110 | #F10E | `LD A,#80` | [TickBcdCounter.asm](../Source/Controls/TickBcdCounter.asm) |
| D3D | #D247 | #D239 | `LD A,#00` | [StepPreviewPolygonRow.asm](../Source/D3D/StepPreviewPolygonRow.asm) |
| D3D | #D2A0 | #D290 | `LD HL,#0000` | [UpdatePreviewLeftEdge.asm](../Source/D3D/UpdatePreviewLeftEdge.asm) |
| D3D | #D2A4 | #D227 | `ADD A,#00` | [UpdatePreviewLeftEdge.asm](../Source/D3D/UpdatePreviewLeftEdge.asm) |
| D3D | #D2AD | #D23F | `CP #00` | [UpdatePreviewLeftEdge.asm](../Source/D3D/UpdatePreviewLeftEdge.asm) |
| D3D | #D2C7 | #D223 | `SUB #00` | [UpdatePreviewLeftEdge.asm](../Source/D3D/UpdatePreviewLeftEdge.asm) |
| D3D | #D2E4 | #D223 | `SUB #00` | [UpdatePreviewLeftEdge.asm](../Source/D3D/UpdatePreviewLeftEdge.asm) |
| D3D | #D304 | #D223 | `SUB #00` | [UpdatePreviewLeftEdge.asm](../Source/D3D/UpdatePreviewLeftEdge.asm) |
| D3D | #D31E | #D223 | `SUB #00` | [UpdatePreviewLeftEdge.asm](../Source/D3D/UpdatePreviewLeftEdge.asm) |
| D3D | #D33C | #D223 | `SUB #00` | [UpdatePreviewLeftEdge.asm](../Source/D3D/UpdatePreviewLeftEdge.asm) |
| D3D | #D354 | #D239 | `LD A,#00` | [UpdatePreviewRightEdge.asm](../Source/D3D/UpdatePreviewRightEdge.asm) |
| D3D | #D36A | #D358 | `LD HL,#0000` | [UpdatePreviewRightEdge.asm](../Source/D3D/UpdatePreviewRightEdge.asm) |
| D3D | #D36E | #D233 | `ADD A,#00` | [UpdatePreviewRightEdge.asm](../Source/D3D/UpdatePreviewRightEdge.asm) |
| D3D | #D377 | #D243 | `CP #00` | [UpdatePreviewRightEdge.asm](../Source/D3D/UpdatePreviewRightEdge.asm) |
| D3D | #D391 | #D22F | `SUB #00` | [UpdatePreviewRightEdge.asm](../Source/D3D/UpdatePreviewRightEdge.asm) |
| D3D | #D3AD | #D22F | `SUB #00` | [UpdatePreviewRightEdge.asm](../Source/D3D/UpdatePreviewRightEdge.asm) |
| D3D | #D3CC | #D22F | `SUB #00` | [UpdatePreviewRightEdge.asm](../Source/D3D/UpdatePreviewRightEdge.asm) |
| D3D | #D3E3 | #D22F | `SUB #00` | [UpdatePreviewRightEdge.asm](../Source/D3D/UpdatePreviewRightEdge.asm) |
| D3D | #D401 | #D22F | `SUB #00` | [UpdatePreviewRightEdge.asm](../Source/D3D/UpdatePreviewRightEdge.asm) |
| D3D | #D421 | #D35F | `CP #00` | [FillPreviewPolygon.asm](../Source/D3D/FillPreviewPolygon.asm) |
| D3D | #D442 | #D23B | `CP #00` | [FillPreviewPolygon.asm](../Source/D3D/FillPreviewPolygon.asm) |
| D3D | #D446 | #D23F | `CP #00` | [FillPreviewPolygon.asm](../Source/D3D/FillPreviewPolygon.asm) |
| D3D | #D449 | #D243 | `CP #00` | [FillPreviewPolygon.asm](../Source/D3D/FillPreviewPolygon.asm) |
| D3D | #D457 | #D290 | `LD HL,#0000` | [FillPreviewPolygon.asm](../Source/D3D/FillPreviewPolygon.asm) |
| D3D | #D467 | #D358 | `LD HL,#0000` | [FillPreviewPolygon.asm](../Source/D3D/FillPreviewPolygon.asm) |
| D3D | #D476 | #D20C | `XOR #00` | [FillPreviewPolygon.asm](../Source/D3D/FillPreviewPolygon.asm) |
| D3D | #D484 | #D257 | `ADD A,#00` | [FillPreviewPolygon.asm](../Source/D3D/FillPreviewPolygon.asm) |
| D3D | #D4A2 | #D4C7 | `OR #00` | [FillPreviewPolygon.asm](../Source/D3D/FillPreviewPolygon.asm) |
| D3D | #D4D5 | #D27E | `LD SP,#0000` | [FillPreviewPolygon.asm](../Source/D3D/FillPreviewPolygon.asm) |
| D3D | #D595 | #D8C1 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D5C7 | #D8D9 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D5F9 | #D8F1 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D634 | #D8D1 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D669 | #D8E9 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D69E | #D901 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D6DA | #D8C9 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D709 | #D8E1 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D738 | #D8F9 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D73F | #D8C9 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D745 | #D8E1 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D74B | #D8F9 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D752 | #D8C9 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D758 | #D8E1 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D75E | #D8F9 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D770 | #D8C1 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D776 | #D8D9 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D77C | #D8F1 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D784 | #D8D1 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D78C | #D8E9 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D794 | #D901 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D79B | #D8C1 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D7A1 | #D8D9 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D7A7 | #D8F1 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D7AD | #D8D1 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D7B3 | #D8E9 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D7B9 | #D901 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D7C2 | #D8C1 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D7CA | #D8D9 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D7D2 | #D8F1 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D7D8 | #D8D1 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D7DE | #D8E9 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D7E4 | #D901 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D7ED | #D8C1 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D7F5 | #D8D9 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D7FD | #D8F1 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D805 | #D8D1 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D80D | #D8E9 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D815 | #D901 | `LD A,#00` | [ComposePreviewMatrix.asm](../Source/D3D/ComposePreviewMatrix.asm) |
| D3D | #D828 | #D861 | `LD A,#00` | [ProjectPlanarModelGroups.asm](../Source/D3D/ProjectPlanarModelGroups.asm) |
| D3D | #D82B | #D87B | `LD A,#00` | [ProjectPlanarModelGroups.asm](../Source/D3D/ProjectPlanarModelGroups.asm) |
| D3D | #D830 | #D869 | `LD A,#00` | [ProjectPlanarModelGroups.asm](../Source/D3D/ProjectPlanarModelGroups.asm) |
| D3D | #D833 | #D871 | `LD A,#00` | [ProjectPlanarModelGroups.asm](../Source/D3D/ProjectPlanarModelGroups.asm) |
| D3D | #D842 | #D90D | `LD SP,#C600` | [ProjectPlanarModelGroups.asm](../Source/D3D/ProjectPlanarModelGroups.asm) |
| D3D | #D865 | #D911 | `LD BC,#0000` | [ProjectPlanarVertexGroup.asm](../Source/D3D/ProjectPlanarVertexGroup.asm) |
| D3D | #D86D | #D917 | `LD HL,#0000` | [ProjectPlanarVertexGroup.asm](../Source/D3D/ProjectPlanarVertexGroup.asm) |
| D3D | #D877 | #D956 | `LD DE,#0000` | [ProjectPlanarVertexGroup.asm](../Source/D3D/ProjectPlanarVertexGroup.asm) |
| D3D | #D87F | #D953 | `LD A,#00` | [ProjectPlanarVertexGroup.asm](../Source/D3D/ProjectPlanarVertexGroup.asm) |
| D3D | #D883 | #D913 | `LD DE,#0000` | [ProjectPlanarVertexGroup.asm](../Source/D3D/ProjectPlanarVertexGroup.asm) |
| D3D | #D887 | #D914 | `LD DE,#0000` | [ProjectPlanarVertexGroup.asm](../Source/D3D/ProjectPlanarVertexGroup.asm) |
| D3D | #D88A | #D910 | `LD BC,#0000` | [ProjectPlanarVertexGroup.asm](../Source/D3D/ProjectPlanarVertexGroup.asm) |
| D3D | #D88D | #D916 | `LD HL,#0000` | [ProjectPlanarVertexGroup.asm](../Source/D3D/ProjectPlanarVertexGroup.asm) |
| D3D | #D890 | #D955 | `LD DE,#0000` | [ProjectPlanarVertexGroup.asm](../Source/D3D/ProjectPlanarVertexGroup.asm) |
| D3D | #D8A2 | #D90D | `LD SP,#C600` | [ProjectPreviewModelGroups.asm](../Source/D3D/ProjectPreviewModelGroups.asm) |
| D3D | #D8C5 | #D911 | `LD BC,#0000` | [PreparePreviewVertexProducts.asm](../Source/D3D/PreparePreviewVertexProducts.asm) |
| D3D | #D8CD | #D914 | `LD DE,#0000` | [PreparePreviewVertexProducts.asm](../Source/D3D/PreparePreviewVertexProducts.asm) |
| D3D | #D8D5 | #D917 | `LD HL,#0000` | [PreparePreviewVertexProducts.asm](../Source/D3D/PreparePreviewVertexProducts.asm) |
| D3D | #D8DD | #D910 | `LD BC,#0000` | [PreparePreviewVertexProducts.asm](../Source/D3D/PreparePreviewVertexProducts.asm) |
| D3D | #D8E5 | #D913 | `LD DE,#0000` | [PreparePreviewVertexProducts.asm](../Source/D3D/PreparePreviewVertexProducts.asm) |
| D3D | #D8ED | #D916 | `LD HL,#0000` | [PreparePreviewVertexProducts.asm](../Source/D3D/PreparePreviewVertexProducts.asm) |
| D3D | #D8F5 | #D956 | `LD DE,#0000` | [PreparePreviewVertexProducts.asm](../Source/D3D/PreparePreviewVertexProducts.asm) |
| D3D | #D8FD | #D955 | `LD DE,#0000` | [PreparePreviewVertexProducts.asm](../Source/D3D/PreparePreviewVertexProducts.asm) |
| D3D | #D905 | #D953 | `LD A,#00` | [PreparePreviewVertexProducts.asm](../Source/D3D/PreparePreviewVertexProducts.asm) |
| D3D | #D908 | #DA11 | `LD SP,#0000` | [ProjectPreviewVertexGroup.asm](../Source/D3D/ProjectPreviewVertexGroup.asm) |
| D3D | #D91A | #D97A | `LD DE,#0000` | [ProjectPreviewVertexGroup.asm](../Source/D3D/ProjectPreviewVertexGroup.asm) |
| D3D | #D928 | #D9AE | `LD DE,#0000` | [ProjectPreviewVertexGroup.asm](../Source/D3D/ProjectPreviewVertexGroup.asm) |
| D3D | #D92E | #D9BB | `LD DE,#0000` | [ProjectPreviewVertexGroup.asm](../Source/D3D/ProjectPreviewVertexGroup.asm) |
| D3D | #D932 | #D9CA | `LD DE,#0000` | [ProjectPreviewVertexGroup.asm](../Source/D3D/ProjectPreviewVertexGroup.asm) |
| D3D | #D93D | #D9EF | `LD DE,#0000` | [ProjectPreviewVertexGroup.asm](../Source/D3D/ProjectPreviewVertexGroup.asm) |
| D3D | #D941 | #D9FC | `LD DE,#0000` | [ProjectPreviewVertexGroup.asm](../Source/D3D/ProjectPreviewVertexGroup.asm) |
| D3D | #D947 | #D9D5 | `LD DE,#0000` | [ProjectPreviewVertexGroup.asm](../Source/D3D/ProjectPreviewVertexGroup.asm) |
| D3D | #D94D | #D9E2 | `LD DE,#0000` | [ProjectPreviewVertexGroup.asm](../Source/D3D/ProjectPreviewVertexGroup.asm) |
| D3D | #D96A | #D9F2 | `LD A,#00` | [ProjectPreviewVertexGroup.asm](../Source/D3D/ProjectPreviewVertexGroup.asm) |
| D3D | #D96E | #D9FF | `LD A,#00` | [ProjectPreviewVertexGroup.asm](../Source/D3D/ProjectPreviewVertexGroup.asm) |
| D3D | #D972 | #D9D8 | `LD A,#00` | [ProjectPreviewVertexGroup.asm](../Source/D3D/ProjectPreviewVertexGroup.asm) |
| D3D | #D976 | #D9E5 | `LD A,#00` | [ProjectPreviewVertexGroup.asm](../Source/D3D/ProjectPreviewVertexGroup.asm) |
| D3D | #DA0D | #D90D | `LD SP,#C600` | [ProjectPreviewVertexGroup.asm](../Source/D3D/ProjectPreviewVertexGroup.asm) |
| D3D | #DBA8 | #DBB6 | `LD HL,#0000` | [ProjectPreviewVertex.asm](../Source/D3D/ProjectPreviewVertex.asm) |
| D3D | #DBB2 | #DBC0 | `LD (#0000),BC` | [ProjectPreviewVertex.asm](../Source/D3D/ProjectPreviewVertex.asm) |
| D3D | #DBDF | #DA20 | `JR #DA1F` | [ConfigurePreviewProjectionScale.asm](../Source/D3D/ConfigurePreviewProjectionScale.asm) |
| D3D | #DBE2 | #DA3B | `JR #DA3A` | [ConfigurePreviewProjectionScale.asm](../Source/D3D/ConfigurePreviewProjectionScale.asm) |
| D3D | #DBE5 | #DAF9 | `JR #DAF8` | [ConfigurePreviewProjectionScale.asm](../Source/D3D/ConfigurePreviewProjectionScale.asm) |
| D3D | #DC7E | #DE34 | `ADD A,#00` | [RenderPreviewClippedFaces.asm](../Source/D3D/RenderPreviewClippedFaces.asm) |
| D3D | #DDCC | #DE34 | `ADD A,#00` | [RenderPreviewInsideFaces.asm](../Source/D3D/RenderPreviewInsideFaces.asm) |
| D3D | #DE5C | #DE66 | `NOP` | [RasterizePreviewEdge.asm](../Source/D3D/RasterizePreviewEdge.asm) |
| D3D | #DE62 | #DE69 | `JR C,#DE74` | [RasterizePreviewEdge.asm](../Source/D3D/RasterizePreviewEdge.asm) |
| D3D | #DE9B | #DEA5 | `NOP` | [RasterizePreviewEdge.asm](../Source/D3D/RasterizePreviewEdge.asm) |
| D3D | #DEA1 | #DEBF | `JR C,#DEC5` | [RasterizePreviewEdge.asm](../Source/D3D/RasterizePreviewEdge.asm) |
| D3D | #DED8 | #DEE2 | `NOP` | [RasterizePreviewEdge.asm](../Source/D3D/RasterizePreviewEdge.asm) |
| D3D | #DEDE | #DEE5 | `JR C,#DEF0` | [RasterizePreviewEdge.asm](../Source/D3D/RasterizePreviewEdge.asm) |
| D3D | #DF17 | #DF21 | `NOP` | [RasterizePreviewEdge.asm](../Source/D3D/RasterizePreviewEdge.asm) |
| D3D | #DF1D | #DF3B | `JR C,#DF41` | [RasterizePreviewEdge.asm](../Source/D3D/RasterizePreviewEdge.asm) |
| D3D | #E015 | #DAE7 | `LD BC,#0000` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E01C | #DBA5 | `LD DE,#0000` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E01F | #E7DB | `LD DE,#0000` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E022 | #E7BA | `LD DE,#0000` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E029 | #E7D0 | `LD DE,#0000` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E02C | #E7C5 | `LD DE,#00FF` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E031 | #E613 | `LD BC,#0000` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E034 | #E6E0 | `LD (HL),#00` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E037 | #E6F3 | `LD (HL),#00` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E03A | #E72E | `LD (HL),#00` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E03D | #E78B | `LD (HL),#00` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E041 | #DF7F | `CP #FF` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E045 | #E5F4 | `LD BC,#0000` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E048 | #E695 | `LD (HL),#00` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E04B | #E6A8 | `LD (HL),#00` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E04E | #E73F | `LD (HL),#00` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E051 | #E79C | `LD (HL),#00` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E055 | #E646 | `LD BC,#00FF` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E058 | #E69D | `LD L,#FF` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E05B | #E6E8 | `LD L,#FF` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E05E | #E788 | `LD (HL),#FF` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E061 | #E799 | `LD (HL),#FF` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E064 | #E7AB | `LD (HL),#FF` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E068 | #DF64 | `CP #FF` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E06C | #E627 | `LD BC,#0000` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E06F | #E692 | `LD (HL),#00` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E072 | #E6DD | `LD (HL),#00` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E075 | #E72B | `LD (HL),#00` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E078 | #E73C | `LD (HL),#00` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E07B | #E74E | `LD (HL),#00` | [ConfigurePreviewClip.asm](../Source/D3D/ConfigurePreviewClip.asm) |
| D3D | #E106 | #E148 | `ADD A,#00` | [DrawPreviewPrices.asm](../Source/D3D/DrawPreviewPrices.asm) |
| D3D | #E111 | #E148 | `ADD A,#00` | [DrawPreviewPrices.asm](../Source/D3D/DrawPreviewPrices.asm) |
| D3D | #EB10 | #EB7C | `JP #0000` | [MultiplyPreviewCoordinate.asm](../Source/D3D/MultiplyPreviewCoordinate.asm) |
| D3D | #EBB1 | #DAF6 | `LD BC,#0000` | [TransformPreviewCoords.asm](../Source/D3D/TransformPreviewCoords.asm) |
| D3D | #EBEA | #DA38 | `LD BC,#0000` | [TransformPreviewCoords.asm](../Source/D3D/TransformPreviewCoords.asm) |
| D3D | #EC23 | #DA16 | `LD DE,#0000` | [TransformPreviewCoords.asm](../Source/D3D/TransformPreviewCoords.asm) |
| D3D | #EC3C | #D567 | `LD A,#00` | [BuildPreviewQueue.asm](../Source/D3D/BuildPreviewQueue.asm) |
| D3D | #EC47 | #D599 | `LD A,#00` | [BuildPreviewQueue.asm](../Source/D3D/BuildPreviewQueue.asm) |
| D3D | #EC52 | #D5CB | `LD A,#00` | [BuildPreviewQueue.asm](../Source/D3D/BuildPreviewQueue.asm) |
| D3D | #EC5D | #D574 | `LD A,#00` | [BuildPreviewQueue.asm](../Source/D3D/BuildPreviewQueue.asm) |
| D3D | #EC68 | #D5A6 | `LD A,#00` | [BuildPreviewQueue.asm](../Source/D3D/BuildPreviewQueue.asm) |
| D3D | #EC73 | #D5D8 | `LD A,#00` | [BuildPreviewQueue.asm](../Source/D3D/BuildPreviewQueue.asm) |
| D3D | #EC7E | #D586 | `LD A,#00` | [BuildPreviewQueue.asm](../Source/D3D/BuildPreviewQueue.asm) |
| D3D | #EC89 | #D5B8 | `LD A,#00` | [BuildPreviewQueue.asm](../Source/D3D/BuildPreviewQueue.asm) |
| D3D | #EC94 | #D5EA | `LD A,#00` | [BuildPreviewQueue.asm](../Source/D3D/BuildPreviewQueue.asm) |
| D3D | #ECA3 | #EEEF | `LD SP,#0000` | [BuildPreviewQueue.asm](../Source/D3D/BuildPreviewQueue.asm) |
| D3D | #ECC6 | #EB7F | `LD DE,#0000` | [BuildPreviewQueue.asm](../Source/D3D/BuildPreviewQueue.asm) |
| D3D | #ECD8 | #EB8D | `LD DE,#0000` | [BuildPreviewQueue.asm](../Source/D3D/BuildPreviewQueue.asm) |
| D3D | #ECEA | #EBA0 | `LD DE,#0000` | [BuildPreviewQueue.asm](../Source/D3D/BuildPreviewQueue.asm) |
| D3D | #ED4F | #ED5C | `JR #ED5B` | [BuildPreviewQueue.asm](../Source/D3D/BuildPreviewQueue.asm) |
| D3D | #ED52 | #EDC4 | `JR #EDC3` | [BuildPreviewQueue.asm](../Source/D3D/BuildPreviewQueue.asm) |
| D3D | #ED55 | #EDFD | `JR #EDFC` | [BuildPreviewQueue.asm](../Source/D3D/BuildPreviewQueue.asm) |
| D3D | #EF14 | #DAF6 | `LD BC,#0000` | [RenderPreviewQueue.asm](../Source/D3D/RenderPreviewQueue.asm) |
| D3D | #EF1C | #DA38 | `LD BC,#0000` | [RenderPreviewQueue.asm](../Source/D3D/RenderPreviewQueue.asm) |
| D3D | #EF24 | #DA16 | `LD DE,#0000` | [RenderPreviewQueue.asm](../Source/D3D/RenderPreviewQueue.asm) |
| D3D | #EF2C | #EB8D | `LD DE,#0000` | [RenderPreviewQueue.asm](../Source/D3D/RenderPreviewQueue.asm) |
| D3D | #EF6F | #D561 | `LD B,#00` | [BuildPreviewModelMatrix.asm](../Source/D3D/BuildPreviewModelMatrix.asm) |
| D3D | #EF72 | #D601 | `LD D,#00` | [BuildPreviewModelMatrix.asm](../Source/D3D/BuildPreviewModelMatrix.asm) |
| D3D | #EF77 | #D5FD | `LD B,#00` | [BuildPreviewModelMatrix.asm](../Source/D3D/BuildPreviewModelMatrix.asm) |
| D3D | #EF7C | #D565 | `LD D,#00` | [BuildPreviewModelMatrix.asm](../Source/D3D/BuildPreviewModelMatrix.asm) |
| D3D | #EF80 | #D6A9 | `LD B,#00` | [BuildPreviewModelMatrix.asm](../Source/D3D/BuildPreviewModelMatrix.asm) |
| D3D | #EF83 | #D563 | `LD C,#00` | [BuildPreviewModelMatrix.asm](../Source/D3D/BuildPreviewModelMatrix.asm) |
| D3D | #EF86 | #D5FF | `LD C,#00` | [BuildPreviewModelMatrix.asm](../Source/D3D/BuildPreviewModelMatrix.asm) |
| D3D | #EF89 | #D6AD | `LD D,#00` | [BuildPreviewModelMatrix.asm](../Source/D3D/BuildPreviewModelMatrix.asm) |
| D3D | #EF8E | #D6AB | `LD C,#00` | [BuildPreviewModelMatrix.asm](../Source/D3D/BuildPreviewModelMatrix.asm) |
| D3D | #EFB3 | #D6A9 | `LD B,#00` | [BuildPreviewModelMatrix.asm](../Source/D3D/BuildPreviewModelMatrix.asm) |
| D3D | #EFC4 | #D561 | `LD B,#00` | [BuildPreviewModelMatrix.asm](../Source/D3D/BuildPreviewModelMatrix.asm) |
| D3D | #EFCE | #D5FD | `LD B,#00` | [BuildPreviewModelMatrix.asm](../Source/D3D/BuildPreviewModelMatrix.asm) |
| D3D | #EFEB | #D563 | `LD C,#00` | [BuildPreviewModelMatrix.asm](../Source/D3D/BuildPreviewModelMatrix.asm) |
| D3D | #EFF3 | #D6AB | `LD C,#00` | [BuildPreviewModelMatrix.asm](../Source/D3D/BuildPreviewModelMatrix.asm) |
| D3D | #F010 | #D5FF | `LD C,#00` | [BuildPreviewModelMatrix.asm](../Source/D3D/BuildPreviewModelMatrix.asm) |
| D3D | #F02D | #D565 | `LD D,#00` | [BuildPreviewModelMatrix.asm](../Source/D3D/BuildPreviewModelMatrix.asm) |
| D3D | #F035 | #D6AD | `LD D,#00` | [BuildPreviewModelMatrix.asm](../Source/D3D/BuildPreviewModelMatrix.asm) |
| D3D | #F052 | #D601 | `LD D,#00` | [BuildPreviewModelMatrix.asm](../Source/D3D/BuildPreviewModelMatrix.asm) |
| Final | #60A3 | #6173 | `LD A,#00` | [InitializeFinal.asm](../Source/Final/InitializeFinal.asm) |
| Final | #60B3 | #6173 | `LD A,#00` | [InitializeFinal.asm](../Source/Final/InitializeFinal.asm) |
| Final | #6144 | #60D4 | `LD A,#01` | [ReadSpeedKeys.asm](../Source/Final/ReadSpeedKeys.asm) |
| Final | #61B8 | #6235 | `LD HL,#627D` | [PrepareFrame.asm](../Source/Final/PrepareFrame.asm) |
| Final | #61BE | #6238 | `LD BC,#0017` | [PrepareFrame.asm](../Source/Final/PrepareFrame.asm) |
| Help | #DB57 | #DB01 | `LD A,#00` | [SelectText.asm](../Source/Help/SelectText.asm) |
| Intro | #66B0 | #66EC | `LD BC,#8000` | [DrawScrolledTexture.asm](../Source/Intro/DrawScrolledTexture.asm) |
| Intro | #66BB | #66ED | `LD BC,#8000` | [DrawScrolledTexture.asm](../Source/Intro/DrawScrolledTexture.asm) |
| Intro | #66C4 | #66D4 | `LD HL,#CD40` | [DrawScrolledTexture.asm](../Source/Intro/DrawScrolledTexture.asm) |
| Intro | #66CD | #66D5 | `LD HL,#CD40` | [DrawScrolledTexture.asm](../Source/Intro/DrawScrolledTexture.asm) |
| Intro | #66E2 | #66F8 | `LD SP,#3131` | [SampleTextureRows.asm](../Source/Intro/SampleTextureRows.asm) |
| Intro | #6763 | #6786 | `LD HL,#2121` | [BuildTextureLookup.asm](../Source/Intro/BuildTextureLookup.asm) |
| Intro | #6766 | #678E | `LD IYL,A` | [BuildTextureLookup.asm](../Source/Intro/BuildTextureLookup.asm) |
| Intro | #676F | #6793 | `LD DE,#0000` | [BuildTextureLookup.asm](../Source/Intro/BuildTextureLookup.asm) |
| Intro | #6775 | #679E | `LD HL,#4000` | [BuildTextureLookup.asm](../Source/Intro/BuildTextureLookup.asm) |
| Intro | #678A | #6786 | `LD HL,#2121` | [BuildTextureLookup.asm](../Source/Intro/BuildTextureLookup.asm) |
| Intro | #6799 | #6793 | `LD DE,#0000` | [BuildTextureLookup.asm](../Source/Intro/BuildTextureLookup.asm) |
| Intro | #67A1 | #679E | `LD HL,#4000` | [BuildTextureLookup.asm](../Source/Intro/BuildTextureLookup.asm) |
| Intro | #67F5 | #67F2 | `LD A,#00` | [PresentInterlacedFrame.asm](../Source/Intro/PresentInterlacedFrame.asm) |
| Intro | #67FF | #6839 | `NOP` | [PresentInterlacedFrame.asm](../Source/Intro/PresentInterlacedFrame.asm) |
| Intro | #6827 | #6831 | `LD SP,#3131` | [ScatterTextureToScreen.asm](../Source/Intro/ScatterTextureToScreen.asm) |
| Intro | #682A | #68A1 | `LD SP,#3131` | [ScatterTextureToScreen.asm](../Source/Intro/ScatterTextureToScreen.asm) |
| Intro | #6835 | #6831 | `LD SP,#3131` | [ScatterTextureToScreen.asm](../Source/Intro/ScatterTextureToScreen.asm) |
| Intro | #68A4 | #692A | `LD SP,#3131` | [RunAttributeWriter.asm](../Source/Intro/RunAttributeWriter.asm) |
| Intro | #6A2C | #6A47 | `LD SP,#3131` | [AdvanceParameters.asm](../Source/Intro/AdvanceParameters.asm) |
| Intro | #6A4B | #6A5E | `CALL #CDCD` | [RunTimedEffect.asm](../Source/Intro/RunTimedEffect.asm) |
| Intro | #6B12 | #67FE | `LD H,#14` | [InitializeColumnEffect.asm](../Source/Intro/InitializeColumnEffect.asm) |
| Intro | #6BB4 | #6BBD | `LD SP,#3131` | [RenderLookupTexture.asm](../Source/Intro/RenderLookupTexture.asm) |
| Intro | #6BE3 | #6BF3 | `LD SP,#3131` | [RunTextureSampler.asm](../Source/Intro/RunTextureSampler.asm) |
| Intro | #6BFC | #6BA2 | `LD HL,#9400` | [AdvanceTexturePhases.asm](../Source/Intro/AdvanceTexturePhases.asm) |
| Intro | #6C05 | #6BA6 | `LD BC,#9500` | [AdvanceTexturePhases.asm](../Source/Intro/AdvanceTexturePhases.asm) |
| Intro | #6C0E | #6BA9 | `LD HL,#9600` | [AdvanceTexturePhases.asm](../Source/Intro/AdvanceTexturePhases.asm) |
| Intro | #6C17 | #6C12 | `LD HL,#6400` | [AdvanceTexturePhases.asm](../Source/Intro/AdvanceTexturePhases.asm) |
| Intro | #6C1D | #6BAC | `LD DE,#9700` | [AdvanceTexturePhases.asm](../Source/Intro/AdvanceTexturePhases.asm) |
| Intro | #6C27 | #6C22 | `LD A,#A1` | [AdvanceTextureScale.asm](../Source/Intro/AdvanceTextureScale.asm) |
| Intro | #6C35 | #6C2E | `LD A,#00` | [AdvanceTextureScale.asm](../Source/Intro/AdvanceTextureScale.asm) |
| Intro | #6C46 | #6C3F | `LD A,#00` | [AdvanceTextureScale.asm](../Source/Intro/AdvanceTextureScale.asm) |
| Intro | #6C5E | #6BB2 | `LD HL,#2121` | [SelectTexturePointerRow.asm](../Source/Intro/SelectTexturePointerRow.asm) |
| Intro | #6D43 | #6D40 | `LD A,#80` | [InitializeLookupEffect.asm](../Source/Intro/InitializeLookupEffect.asm) |
| Intro | #6DB9 | #6BDA | `CALL #6BE3` | [BuildMirroredTexture.asm](../Source/Intro/BuildMirroredTexture.asm) |
| Intro | #6DC2 | #6BA2 | `LD HL,#9400` | [BuildMirroredTexture.asm](../Source/Intro/BuildMirroredTexture.asm) |
| Intro | #6DC5 | #6BA6 | `LD BC,#9500` | [BuildMirroredTexture.asm](../Source/Intro/BuildMirroredTexture.asm) |
| Intro | #6DC8 | #6BA9 | `LD HL,#9600` | [BuildMirroredTexture.asm](../Source/Intro/BuildMirroredTexture.asm) |
| Intro | #6DCB | #6BAC | `LD DE,#9700` | [BuildMirroredTexture.asm](../Source/Intro/BuildMirroredTexture.asm) |
| Map | #C000 | #DFC4 | `LD A,#00` | [DrawMapScene.asm](../Source/Map/DrawMapScene.asm) |
| Map | #C14C | #C22E | `LD SP,#0000` | [DrawMapScene.asm](../Source/Map/DrawMapScene.asm) |
| Map | #C158 | #C18B | `CP #D0` | [DrawMapScene.asm](../Source/Map/DrawMapScene.asm) |
| Map | #C15B | #C1E4 | `CP #D0` | [DrawMapScene.asm](../Source/Map/DrawMapScene.asm) |
| Map | #C161 | #C211 | `CP #31` | [DrawMapScene.asm](../Source/Map/DrawMapScene.asm) |
| Map | #C164 | #C1B6 | `CP #31` | [DrawMapScene.asm](../Source/Map/DrawMapScene.asm) |
| Map | #C16A | #C174 | `LD BC,#8070` | [DrawMapScene.asm](../Source/Map/DrawMapScene.asm) |
| Map | #C170 | #C1D1 | `LD BC,#8091` | [DrawMapScene.asm](../Source/Map/DrawMapScene.asm) |
| Map | #C390 | #C3D0 | `LD DE,#FFFF` | [SelectNearestVisiblePoint.asm](../Source/Map/SelectNearestVisiblePoint.asm) |
| Map | #C3D8 | #C3D0 | `LD DE,#FFFF` | [SelectNearestVisiblePoint.asm](../Source/Map/SelectNearestVisiblePoint.asm) |
| Map | #C3DD | #C3E8 | `LD HL,#0000` | [SelectNearestVisiblePoint.asm](../Source/Map/SelectNearestVisiblePoint.asm) |
| Map | #C4E6 | #C5B6 | `LD SP,#0000` | [BuildVisibleMapPoints.asm](../Source/Map/BuildVisibleMapPoints.asm) |
| Map | #C4F5 | #C52B | `CP #D0` | [BuildVisibleMapPoints.asm](../Source/Map/BuildVisibleMapPoints.asm) |
| Map | #C4F8 | #C590 | `CP #D0` | [BuildVisibleMapPoints.asm](../Source/Map/BuildVisibleMapPoints.asm) |
| Map | #C4FE | #C5CA | `CP #31` | [BuildVisibleMapPoints.asm](../Source/Map/BuildVisibleMapPoints.asm) |
| Map | #C501 | #C55C | `CP #31` | [BuildVisibleMapPoints.asm](../Source/Map/BuildVisibleMapPoints.asm) |
| Map | #C507 | #C511 | `LD BC,#8170` | [BuildVisibleMapPoints.asm](../Source/Map/BuildVisibleMapPoints.asm) |
| Map | #C50D | #C579 | `LD BC,#8191` | [BuildVisibleMapPoints.asm](../Source/Map/BuildVisibleMapPoints.asm) |
| Map | #C5FF | #C668 | `LD DE,#FFFF` | [SelectNearestMapVariant.asm](../Source/Map/SelectNearestMapVariant.asm) |
| Map | #C671 | #C668 | `LD DE,#FFFF` | [UpdateMapDistanceMinimum.asm](../Source/Map/UpdateMapDistanceMinimum.asm) |
| Map | #C677 | #C7B6 | `LD A,#00` | [DrawVariantCluster.asm](../Source/Map/DrawVariantCluster.asm) |
| Map | #C6C6 | #C845 | `LD HL,#0000` | [AnimateVariant0.asm](../Source/Map/AnimateVariant0.asm) |
| Map | #C6D9 | #C6CA | `LD HL,#CAF7` | [AnimateVariant0.asm](../Source/Map/AnimateVariant0.asm) |
| Map | #C6E3 | #C845 | `LD HL,#0000` | [AnimateVariant1.asm](../Source/Map/AnimateVariant1.asm) |
| Map | #C6F6 | #C6E7 | `LD HL,#CA9A` | [AnimateVariant1.asm](../Source/Map/AnimateVariant1.asm) |
| Map | #C700 | #C845 | `LD HL,#0000` | [AnimateVariant2.asm](../Source/Map/AnimateVariant2.asm) |
| Map | #C713 | #C704 | `LD HL,#CA51` | [AnimateVariant2.asm](../Source/Map/AnimateVariant2.asm) |
| Map | #C71D | #C845 | `LD HL,#0000` | [AnimateVariant3.asm](../Source/Map/AnimateVariant3.asm) |
| Map | #C730 | #C721 | `LD HL,#CB74` | [AnimateVariant3.asm](../Source/Map/AnimateVariant3.asm) |
| Map | #C73A | #C845 | `LD HL,#0000` | [AnimateVariant4.asm](../Source/Map/AnimateVariant4.asm) |
| Map | #C74D | #C73E | `LD HL,#CC1D` | [AnimateVariant4.asm](../Source/Map/AnimateVariant4.asm) |
| Map | #C757 | #C845 | `LD HL,#0000` | [AnimateVariant5.asm](../Source/Map/AnimateVariant5.asm) |
| Map | #C76A | #C75B | `LD HL,#CC52` | [AnimateVariant5.asm](../Source/Map/AnimateVariant5.asm) |
| Map | #C779 | #C777 | `LD A,#CC` | [SelectBlinkingVariant.asm](../Source/Map/SelectBlinkingVariant.asm) |
| Map | #C782 | #C7B6 | `LD A,#00` | [PrepareVariantResources.asm](../Source/Map/PrepareVariantResources.asm) |
| Map | #C788 | #C6C1 | `LD HL,#0000` | [PrepareVariantResources.asm](../Source/Map/PrepareVariantResources.asm) |
| Map | #C790 | #C6DE | `LD HL,#0000` | [PrepareVariantResources.asm](../Source/Map/PrepareVariantResources.asm) |
| Map | #C798 | #C6FB | `LD HL,#0000` | [PrepareVariantResources.asm](../Source/Map/PrepareVariantResources.asm) |
| Map | #C7A0 | #C718 | `LD HL,#0000` | [PrepareVariantResources.asm](../Source/Map/PrepareVariantResources.asm) |
| Map | #C7A8 | #C735 | `LD HL,#0000` | [PrepareVariantResources.asm](../Source/Map/PrepareVariantResources.asm) |
| Map | #C7B0 | #C752 | `LD HL,#0000` | [PrepareVariantResources.asm](../Source/Map/PrepareVariantResources.asm) |
| Map | #C7E6 | #C817 | `LD A,#00` | [SelectVariantResource.asm](../Source/Map/SelectVariantResource.asm) |
| Map | #C90D | #C91D | `JR #C91E` | [XorSelectionBand.asm](../Source/Map/XorSelectionBand.asm) |
| Map | #D0C3 | #DAD7 | `LD DE,#FFFF` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D0C6 | #DAB6 | `LD DE,#0000` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D0CD | #DACC | `LD DE,#FF00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D0D0 | #DAC1 | `LD DE,#00FF` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D0D5 | #D90D | `LD BC,#00FF` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D0D8 | #D9DA | `LD (HL),#FF` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D0DB | #D9ED | `LD (HL),#FF` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D0DE | #DA29 | `LD (HL),#FF` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D0E1 | #DA87 | `LD (HL),#FF` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D0E5 | #D468 | `CP #FF` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D0E9 | #D8EE | `LD BC,#0000` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D0EC | #D98F | `LD (HL),#00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D0EF | #D9A2 | `LD (HL),#00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D0F2 | #DA3A | `LD (HL),#00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D0F5 | #DA98 | `LD (HL),#00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D0F9 | #D940 | `LD BC,#00FF` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D0FC | #D997 | `LD L,#FF` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D0FF | #D9E2 | `LD L,#FF` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D102 | #DA84 | `LD (HL),#FF` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D105 | #DA95 | `LD (HL),#FF` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D108 | #DAA7 | `LD (HL),#FF` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D10C | #D44D | `CP #FF` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D110 | #D921 | `LD BC,#0000` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D113 | #D98C | `LD (HL),#00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D116 | #D9D7 | `LD (HL),#00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D119 | #DA26 | `LD (HL),#00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D11C | #DA37 | `LD (HL),#00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D11F | #DA49 | `LD (HL),#00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D128 | #E0ED | `LD C,#00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D12B | #E112 | `LD C,#00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D130 | #E078 | `SUB #F0` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D133 | #E1DB | `ADD A,#F8` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D138 | #E109 | `ADD A,#00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D13E | #E00A | `CP #00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D141 | #E017 | `CP #00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D144 | #E021 | `CP #00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D147 | #E071 | `SUB #00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D14A | #E1BA | `SUB #00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D14D | #E089 | `ADD A,#00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D150 | #E1F3 | `ADD A,#00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D153 | #E07E | `ADD A,#00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D156 | #E1E8 | `ADD A,#00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D15F | #E0E4 | `ADD A,#00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D164 | #E173 | `SUB #00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D167 | #E22A | `SUB #00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D16A | #E0C3 | `SUB #00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D172 | #E006 | `CP #00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D175 | #E094 | `SUB #00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D178 | #E1BE | `SUB #00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D194 | #E11A | `OR #01` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D197 | #E273 | `OR #01` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D19A | #E5DC | `OR #01` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D19F | #E0F5 | `OR #1E` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D1A2 | #E25B | `OR #1E` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D1A5 | #E5EE | `OR #00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D1A8 | #E62C | `OR #00` | [SetupMapRasterWindow.asm](../Source/Map/SetupMapRasterWindow.asm) |
| Map | #D21F | #D306 | `ADD A,#00` | [DrawMapPointChain.asm](../Source/Map/DrawMapPointChain.asm) |
| Map | #D32E | #D338 | `NOP` | [RasterizeMapLine.asm](../Source/Map/RasterizeMapLine.asm) |
| Map | #D334 | #D33B | `JR C,#D346` | [RasterizeMapLine.asm](../Source/Map/RasterizeMapLine.asm) |
| Map | #D36D | #D377 | `NOP` | [RasterizeMapLine.asm](../Source/Map/RasterizeMapLine.asm) |
| Map | #D373 | #D391 | `JR C,#D397` | [RasterizeMapLine.asm](../Source/Map/RasterizeMapLine.asm) |
| Map | #D3AA | #D3B4 | `NOP` | [RasterizeMapLine.asm](../Source/Map/RasterizeMapLine.asm) |
| Map | #D3B0 | #D3B7 | `JR C,#D3C2` | [RasterizeMapLine.asm](../Source/Map/RasterizeMapLine.asm) |
| Map | #D3E9 | #D3F3 | `NOP` | [RasterizeMapLine.asm](../Source/Map/RasterizeMapLine.asm) |
| Map | #D3EF | #D40D | `JR C,#D413` | [RasterizeMapLine.asm](../Source/Map/RasterizeMapLine.asm) |
| Map | #DFCC | #E426 | `JR C,#E42B` | [DrawClippedMapArc.asm](../Source/Map/DrawClippedMapArc.asm) |
| Map | #DFCF | #E438 | `JR C,#E43E` | [DrawClippedMapArc.asm](../Source/Map/DrawClippedMapArc.asm) |
| Map | #DFD2 | #E44F | `JR C,#E454` | [DrawClippedMapArc.asm](../Source/Map/DrawClippedMapArc.asm) |
| Map | #DFD5 | #E460 | `JR C,#E466` | [DrawClippedMapArc.asm](../Source/Map/DrawClippedMapArc.asm) |
| Music | #DB0B | #DB4D | `LD SP,#0000` | [InitializeModule.asm](../Source/Music/InitializeModule.asm) |
| Music | #DB0F | #DFAE | `LD BC,#0000` | [InitializeModule.asm](../Source/Music/InitializeModule.asm) |
| Music | #DB1A | #DF62 | `LD A,#03` | [InitializeModule.asm](../Source/Music/InitializeModule.asm) |
| Music | #DB1F | #DF98 | `LD HL,#E7C9` | [InitializeModule.asm](../Source/Music/InitializeModule.asm) |
| Music | #DB25 | #DF9F | `LD HL,#E7C9` | [InitializeModule.asm](../Source/Music/InitializeModule.asm) |
| Music | #DB2A | #DFA7 | `LD HL,#0000` | [InitializeModule.asm](../Source/Music/InitializeModule.asm) |
| Music | #DB43 | #E037 | `OR #00` | [InitializeModule.asm](../Source/Music/InitializeModule.asm) |
| Music | #DB46 | #E136 | `OR #00` | [InitializeModule.asm](../Source/Music/InitializeModule.asm) |
| Music | #DB49 | #E235 | `OR #00` | [InitializeModule.asm](../Source/Music/InitializeModule.asm) |
| Music | #DB52 | #E078 | `LD SP,#0000` | [InitializeModule.asm](../Source/Music/InitializeModule.asm) |
| Music | #DB55 | #E178 | `LD SP,#0000` | [InitializeModule.asm](../Source/Music/InitializeModule.asm) |
| Music | #DB58 | #E276 | `LD SP,#0000` | [InitializeModule.asm](../Source/Music/InitializeModule.asm) |
| Music | #DB5B | #DE52 | `LD HL,#0000` | [InitializeModule.asm](../Source/Music/InitializeModule.asm) |
| Music | #DB5E | #DEE0 | `LD HL,#0000` | [InitializeModule.asm](../Source/Music/InitializeModule.asm) |
| Music | #DB61 | #E1F5 | `LD SP,#0000` | [InitializeModule.asm](../Source/Music/InitializeModule.asm) |
| Music | #DB64 | #DF89 | `LD DE,#DC10` | [InitializeModule.asm](../Source/Music/InitializeModule.asm) |
| Music | #DB69 | #DE5D | `LD A,#00` | [InitializeModule.asm](../Source/Music/InitializeModule.asm) |
| Music | #DB6C | #DEEB | `LD A,#00` | [InitializeModule.asm](../Source/Music/InitializeModule.asm) |
| Music | #DB6F | #E22B | `ADD A,#00` | [InitializeModule.asm](../Source/Music/InitializeModule.asm) |
| Music | #DB73 | #DFEF | `LD A,#FF` | [InitializeModule.asm](../Source/Music/InitializeModule.asm) |
| Music | #DB76 | #E1EE | `LD A,#FF` | [InitializeModule.asm](../Source/Music/InitializeModule.asm) |
| Music | #DB79 | #E0EE | `LD A,#FF` | [InitializeModule.asm](../Source/Music/InitializeModule.asm) |
| Music | #DB8E | #DF74 | `LD A,#00` | [ReadEnvelopeSlide.asm](../Source/Music/ReadEnvelopeSlide.asm) |
| Music | #DB97 | #DF6E | `LD HL,#0000` | [ReadEnvelopeSlide.asm](../Source/Music/ReadEnvelopeSlide.asm) |
| Music | #DB9C | #DF6B | `JR #DF7F` | [ReadEnvelopeSlide.asm](../Source/Music/ReadEnvelopeSlide.asm) |
| Music | #DDD2 | #DE97 | `LD A,#00` | [SetGateTimingA.asm](../Source/Music/SetGateTimingA.asm) |
| Music | #DDD7 | #DE9F | `LD A,#00` | [SetGateTimingA.asm](../Source/Music/SetGateTimingA.asm) |
| Music | #DDDC | #DE90 | `JR #DEA3` | [SetGateTimingA.asm](../Source/Music/SetGateTimingA.asm) |
| Music | #DDF2 | #DF25 | `LD A,#00` | [SetGateTimingB.asm](../Source/Music/SetGateTimingB.asm) |
| Music | #DDF7 | #DF2D | `LD A,#00` | [SetGateTimingB.asm](../Source/Music/SetGateTimingB.asm) |
| Music | #DDFC | #DF1E | `JR #DF31` | [SetGateTimingB.asm](../Source/Music/SetGateTimingB.asm) |
| Music | #DE12 | #E2E7 | `LD A,#00` | [SetGateTimingC.asm](../Source/Music/SetGateTimingC.asm) |
| Music | #DE15 | #E2D5 | `LD A,#00` | [SetGateTimingC.asm](../Source/Music/SetGateTimingC.asm) |
| Music | #DE1A | #E2E3 | `LD A,#00` | [SetGateTimingC.asm](../Source/Music/SetGateTimingC.asm) |
| Music | #DE25 | #DE1F | `JP #DFE3` | [TickDispatch.asm](../Source/Music/TickDispatch.asm) |
| Music | #DE2E | #E098 | `LD BC,#0000` | [TickDispatch.asm](../Source/Music/TickDispatch.asm) |
| Music | #DE33 | #DFFA | `LD A,#00` | [TickDispatch.asm](../Source/Music/TickDispatch.asm) |
| Music | #DE36 | #E03E | `LD A,#00` | [TickDispatch.asm](../Source/Music/TickDispatch.asm) |
| Music | #DE39 | #E055 | `ADD A,#00` | [TickDispatch.asm](../Source/Music/TickDispatch.asm) |
| Music | #DE3C | #E07C | `LD A,#00` | [TickDispatch.asm](../Source/Music/TickDispatch.asm) |
| Music | #DE3F | #E09F | `LD A,#00` | [TickDispatch.asm](../Source/Music/TickDispatch.asm) |
| Music | #DE42 | #E0D7 | `LD A,#00` | [TickDispatch.asm](../Source/Music/TickDispatch.asm) |
| Music | #DE45 | #E06C | `LD HL,#0000` | [TickDispatch.asm](../Source/Music/TickDispatch.asm) |
| Music | #DE49 | #DFEF | `LD A,#FF` | [TickDispatch.asm](../Source/Music/TickDispatch.asm) |
| Music | #DE4E | #E0BB | `CP #00` | [TickDispatch.asm](../Source/Music/TickDispatch.asm) |
| Music | #DE54 | #DFF6 | `LD SP,#0000` | [TickDispatch.asm](../Source/Music/TickDispatch.asm) |
| Music | #DE59 | #E011 | `LD A,#00` | [TickDispatch.asm](../Source/Music/TickDispatch.asm) |
| Music | #DE5E | #E02D | `ADD A,#00` | [TickDispatch.asm](../Source/Music/TickDispatch.asm) |
| Music | #DE64 | #E07C | `LD A,#00` | [TickDispatch.asm](../Source/Music/TickDispatch.asm) |
| Music | #DE6A | #E078 | `LD SP,#0000` | [TickDispatch.asm](../Source/Music/TickDispatch.asm) |
| Music | #DE6F | #E037 | `OR #00` | [TickDispatch.asm](../Source/Music/TickDispatch.asm) |
| Music | #DE76 | #E0B3 | `LD A,#00` | [TickDispatch.asm](../Source/Music/TickDispatch.asm) |
| Music | #DE7B | #E09F | `LD A,#00` | [TickDispatch.asm](../Source/Music/TickDispatch.asm) |
| Music | #DE7E | #E0CE | `LD A,#00` | [TickDispatch.asm](../Source/Music/TickDispatch.asm) |
| Music | #DE84 | #E0A8 | `LD HL,#0000` | [TickDispatch.asm](../Source/Music/TickDispatch.asm) |
| Music | #DE89 | #E0AF | `JR #E0CD` | [TickDispatch.asm](../Source/Music/TickDispatch.asm) |
| Music | #DE8D | #E0D7 | `LD A,#00` | [TickDispatch.asm](../Source/Music/TickDispatch.asm) |
| Music | #DE93 | #DE90 | `JR #DEA3` | [StageGateAndSampleA.asm](../Source/Music/StageGateAndSampleA.asm) |
| Music | #DE98 | #E0E9 | `LD A,#00` | [StageGateAndSampleA.asm](../Source/Music/StageGateAndSampleA.asm) |
| Music | #DE9B | #E0D7 | `LD A,#00` | [StageGateAndSampleA.asm](../Source/Music/StageGateAndSampleA.asm) |
| Music | #DEA0 | #E0E5 | `LD A,#00` | [StageGateAndSampleA.asm](../Source/Music/StageGateAndSampleA.asm) |
| Music | #DEA7 | #DFFA | `LD A,#00` | [StageGateAndSampleA.asm](../Source/Music/StageGateAndSampleA.asm) |
| Music | #DEAB | #DEA3 | `JR #DEAE` | [StageGateAndSampleA.asm](../Source/Music/StageGateAndSampleA.asm) |
| Music | #DEB2 | #E07C | `LD A,#00` | [StageOrnamentA.asm](../Source/Music/StageOrnamentA.asm) |
| Music | #DEB6 | #DEAE | `JR #DEB9` | [StageOrnamentA.asm](../Source/Music/StageOrnamentA.asm) |
| Music | #DEBC | #E198 | `LD BC,#0000` | [StageChannelBRow.asm](../Source/Music/StageChannelBRow.asm) |
| Music | #DEC1 | #E0F9 | `LD A,#00` | [StageChannelBRow.asm](../Source/Music/StageChannelBRow.asm) |
| Music | #DEC4 | #E13D | `LD A,#00` | [StageChannelBRow.asm](../Source/Music/StageChannelBRow.asm) |
| Music | #DEC7 | #E154 | `ADD A,#00` | [StageChannelBRow.asm](../Source/Music/StageChannelBRow.asm) |
| Music | #DECA | #E17C | `LD A,#00` | [StageChannelBRow.asm](../Source/Music/StageChannelBRow.asm) |
| Music | #DECD | #E19F | `LD A,#00` | [StageChannelBRow.asm](../Source/Music/StageChannelBRow.asm) |
| Music | #DED0 | #E1D7 | `LD A,#00` | [StageChannelBRow.asm](../Source/Music/StageChannelBRow.asm) |
| Music | #DED3 | #E16C | `LD HL,#0000` | [StageChannelBRow.asm](../Source/Music/StageChannelBRow.asm) |
| Music | #DED7 | #E0EE | `LD A,#FF` | [StageChannelBRow.asm](../Source/Music/StageChannelBRow.asm) |
| Music | #DEDC | #E1BB | `CP #00` | [StageChannelBRow.asm](../Source/Music/StageChannelBRow.asm) |
| Music | #DEE2 | #E0F5 | `LD SP,#0000` | [StageChannelBRow.asm](../Source/Music/StageChannelBRow.asm) |
| Music | #DEE7 | #E110 | `LD A,#00` | [StageChannelBRow.asm](../Source/Music/StageChannelBRow.asm) |
| Music | #DEEC | #E12C | `ADD A,#00` | [StageChannelBRow.asm](../Source/Music/StageChannelBRow.asm) |
| Music | #DEF2 | #E17C | `LD A,#00` | [StageChannelBRow.asm](../Source/Music/StageChannelBRow.asm) |
| Music | #DEF8 | #E178 | `LD SP,#0000` | [StageChannelBRow.asm](../Source/Music/StageChannelBRow.asm) |
| Music | #DEFD | #E136 | `OR #00` | [StageChannelBRow.asm](../Source/Music/StageChannelBRow.asm) |
| Music | #DF04 | #E1B3 | `LD A,#00` | [StageChannelBRow.asm](../Source/Music/StageChannelBRow.asm) |
| Music | #DF09 | #E19F | `LD A,#00` | [StageChannelBRow.asm](../Source/Music/StageChannelBRow.asm) |
| Music | #DF0C | #E1CE | `LD A,#00` | [StageChannelBRow.asm](../Source/Music/StageChannelBRow.asm) |
| Music | #DF12 | #E1A8 | `LD HL,#0000` | [StageChannelBRow.asm](../Source/Music/StageChannelBRow.asm) |
| Music | #DF17 | #E1AF | `JR #E1CD` | [StageChannelBRow.asm](../Source/Music/StageChannelBRow.asm) |
| Music | #DF1B | #E1D7 | `LD A,#00` | [StageChannelBRow.asm](../Source/Music/StageChannelBRow.asm) |
| Music | #DF21 | #DF1E | `JR #DF31` | [StageGateB.asm](../Source/Music/StageGateB.asm) |
| Music | #DF26 | #E1E9 | `LD A,#00` | [StageGateB.asm](../Source/Music/StageGateB.asm) |
| Music | #DF29 | #E1D7 | `LD A,#00` | [StageGateB.asm](../Source/Music/StageGateB.asm) |
| Music | #DF2E | #E1E5 | `LD A,#00` | [StageGateB.asm](../Source/Music/StageGateB.asm) |
| Music | #DF35 | #E0F9 | `LD A,#00` | [StageSampleB.asm](../Source/Music/StageSampleB.asm) |
| Music | #DF39 | #DF31 | `JR #DF3C` | [StageSampleB.asm](../Source/Music/StageSampleB.asm) |
| Music | #DF40 | #E17C | `LD A,#00` | [StageOrnamentB.asm](../Source/Music/StageOrnamentB.asm) |
| Music | #DF44 | #DF3C | `JR #DF47` | [StageOrnamentB.asm](../Source/Music/StageOrnamentB.asm) |
| Music | #DF52 | #E2F1 | `LD HL,#0000` | [StageEnvelopeAndNoise.asm](../Source/Music/StageEnvelopeAndNoise.asm) |
| Music | #DF58 | #DF48 | `LD A,#00` | [StageEnvelopeAndNoise.asm](../Source/Music/StageEnvelopeAndNoise.asm) |
| Music | #DF5B | #E2EE | `LD DE,#0000` | [StageEnvelopeAndNoise.asm](../Source/Music/StageEnvelopeAndNoise.asm) |
| Music | #DF5E | #E2FA | `LD A,#00` | [StageEnvelopeAndNoise.asm](../Source/Music/StageEnvelopeAndNoise.asm) |
| Music | #DF63 | #E37D | `LD A,#03` | [StageEnvelopeAndNoise.asm](../Source/Music/StageEnvelopeAndNoise.asm) |
| Music | #DF70 | #E302 | `LD HL,#0000` | [CommitEnvelopeSlide.asm](../Source/Music/CommitEnvelopeSlide.asm) |
| Music | #DF75 | #E2FA | `LD A,#00` | [CommitEnvelopeSlide.asm](../Source/Music/CommitEnvelopeSlide.asm) |
| Music | #DF78 | #E309 | `LD A,#00` | [CommitEnvelopeSlide.asm](../Source/Music/CommitEnvelopeSlide.asm) |
| Music | #DF7C | #DF6B | `JR #DF7F` | [CommitEnvelopeSlide.asm](../Source/Music/CommitEnvelopeSlide.asm) |
| Music | #DF8F | #DF67 | `LD A,#00` | [AdvancePatternA.asm](../Source/Music/AdvancePatternA.asm) |
| Music | #DF93 | #DFBD | `LD SP,#0000` | [AdvancePatternA.asm](../Source/Music/AdvancePatternA.asm) |
| Music | #DFA3 | #DF98 | `LD HL,#E7C9` | [AdvancePatternA.asm](../Source/Music/AdvancePatternA.asm) |
| Music | #DFB4 | #E393 | `LD DE,#0000` | [AdvancePatternA.asm](../Source/Music/AdvancePatternA.asm) |
| Music | #DFB9 | #E3C4 | `LD DE,#0000` | [AdvancePatternA.asm](../Source/Music/AdvancePatternA.asm) |
| Music | #DFC4 | #DF89 | `LD DE,#DC10` | [AdvancePatternA.asm](../Source/Music/AdvancePatternA.asm) |
| Music | #DFD3 | #DE2E | `LD (#E098),HL` | [AdvancePatternA.asm](../Source/Music/AdvancePatternA.asm) |
| Music | #DFD8 | #DE61 | `JR #DE72` | [AdvancePatternA.asm](../Source/Music/AdvancePatternA.asm) |
| Music | #DFDC | #DE31 | `JR #DE5C` | [AdvancePatternA.asm](../Source/Music/AdvancePatternA.asm) |
| Music | #DFE0 | #DE72 | `JR #DE90` | [AdvancePatternA.asm](../Source/Music/AdvancePatternA.asm) |
| Music | #DFEA | #E30E | `LD SP,#0000` | [RenderChannelA.asm](../Source/Music/RenderChannelA.asm) |
| Music | #E001 | #DFFA | `LD A,#00` | [RenderChannelA.asm](../Source/Music/RenderChannelA.asm) |
| Music | #E01F | #E011 | `LD A,#00` | [RenderChannelA.asm](../Source/Music/RenderChannelA.asm) |
| Music | #E044 | #E03E | `LD A,#00` | [RenderChannelA.asm](../Source/Music/RenderChannelA.asm) |
| Music | #E05A | #E055 | `ADD A,#00` | [RenderChannelA.asm](../Source/Music/RenderChannelA.asm) |
| Music | #E073 | #E06C | `LD HL,#0000` | [RenderChannelA.asm](../Source/Music/RenderChannelA.asm) |
| Music | #E083 | #E07C | `LD A,#00` | [RenderChannelA.asm](../Source/Music/RenderChannelA.asm) |
| Music | #E0AB | #E098 | `LD BC,#0000` | [RenderChannelA.asm](../Source/Music/RenderChannelA.asm) |
| Music | #E0C3 | #E0BB | `CP #00` | [RenderChannelA.asm](../Source/Music/RenderChannelA.asm) |
| Music | #E0C8 | #E098 | `LD BC,#0000` | [RenderChannelA.asm](../Source/Music/RenderChannelA.asm) |
| Music | #E0CF | #E09F | `LD A,#00` | [FinishChannelA.asm](../Source/Music/FinishChannelA.asm) |
| Music | #E0EA | #E0D7 | `LD A,#00` | [FinishChannelA.asm](../Source/Music/FinishChannelA.asm) |
| Music | #E100 | #E0F9 | `LD A,#00` | [RenderChannelB.asm](../Source/Music/RenderChannelB.asm) |
| Music | #E11E | #E110 | `LD A,#00` | [RenderChannelB.asm](../Source/Music/RenderChannelB.asm) |
| Music | #E143 | #E13D | `LD A,#00` | [RenderChannelB.asm](../Source/Music/RenderChannelB.asm) |
| Music | #E159 | #E154 | `ADD A,#00` | [RenderChannelB.asm](../Source/Music/RenderChannelB.asm) |
| Music | #E173 | #E16C | `LD HL,#0000` | [RenderChannelB.asm](../Source/Music/RenderChannelB.asm) |
| Music | #E183 | #E17C | `LD A,#00` | [RenderChannelB.asm](../Source/Music/RenderChannelB.asm) |
| Music | #E1AB | #E198 | `LD BC,#0000` | [RenderChannelB.asm](../Source/Music/RenderChannelB.asm) |
| Music | #E1C3 | #E1BB | `CP #00` | [RenderChannelB.asm](../Source/Music/RenderChannelB.asm) |
| Music | #E1C8 | #E198 | `LD BC,#0000` | [RenderChannelB.asm](../Source/Music/RenderChannelB.asm) |
| Music | #E1CF | #E19F | `LD A,#00` | [FinishChannelB.asm](../Source/Music/FinishChannelB.asm) |
| Music | #E1EA | #E1D7 | `LD A,#00` | [FinishChannelB.asm](../Source/Music/FinishChannelB.asm) |
| Music | #E200 | #E1F9 | `LD A,#00` | [RenderChannelC.asm](../Source/Music/RenderChannelC.asm) |
| Music | #E21D | #E20F | `LD A,#00` | [RenderChannelC.asm](../Source/Music/RenderChannelC.asm) |
| Music | #E242 | #E23C | `LD A,#00` | [RenderChannelC.asm](../Source/Music/RenderChannelC.asm) |
| Music | #E258 | #E253 | `ADD A,#00` | [RenderChannelC.asm](../Source/Music/RenderChannelC.asm) |
| Music | #E271 | #E26A | `LD HL,#0000` | [RenderChannelC.asm](../Source/Music/RenderChannelC.asm) |
| Music | #E281 | #E27A | `LD A,#00` | [RenderChannelC.asm](../Source/Music/RenderChannelC.asm) |
| Music | #E2A9 | #E296 | `LD BC,#0000` | [RenderChannelC.asm](../Source/Music/RenderChannelC.asm) |
| Music | #E2C1 | #E2B9 | `CP #00` | [RenderChannelC.asm](../Source/Music/RenderChannelC.asm) |
| Music | #E2C6 | #E296 | `LD BC,#0000` | [RenderChannelC.asm](../Source/Music/RenderChannelC.asm) |
| Music | #E2CD | #E29D | `LD A,#00` | [FinishChannelC.asm](../Source/Music/FinishChannelC.asm) |
| Music | #E2E8 | #E2D5 | `LD A,#00` | [FinishChannelC.asm](../Source/Music/FinishChannelC.asm) |
| Music | #E305 | #E2EE | `LD DE,#0000` | [OutputAyFrame.asm](../Source/Music/OutputAyFrame.asm) |
| Music | #E30A | #E2FA | `LD A,#00` | [OutputAyFrame.asm](../Source/Music/OutputAyFrame.asm) |
| Music | #E341 | #DFE9 | `LD IX,#0000` | [OutputAyFrame.asm](../Source/Music/OutputAyFrame.asm) |
| Music | #E37F | #E37D | `LD A,#03` | [AdvancePatternBC.asm](../Source/Music/AdvancePatternBC.asm) |
| Music | #E39A | #E393 | `LD DE,#0000` | [AdvancePatternBC.asm](../Source/Music/AdvancePatternBC.asm) |
| Music | #E3A9 | #DEBC | `LD (#E198),HL` | [AdvancePatternBC.asm](../Source/Music/AdvancePatternBC.asm) |
| Music | #E3AE | #DEEF | `JR #DF00` | [AdvancePatternBC.asm](../Source/Music/AdvancePatternBC.asm) |
| Music | #E3B2 | #DEBF | `JR #DEEA` | [AdvancePatternBC.asm](../Source/Music/AdvancePatternBC.asm) |
| Music | #E3B6 | #DF00 | `JR #DF1E` | [AdvancePatternBC.asm](../Source/Music/AdvancePatternBC.asm) |
| Music | #E3BB | #DE1F | `JP #DFE3` | [AdvancePatternBC.asm](../Source/Music/AdvancePatternBC.asm) |
| Music | #E3CB | #E3C4 | `LD DE,#0000` | [AdvancePatternBC.asm](../Source/Music/AdvancePatternBC.asm) |
| Music | #E3D8 | #E296 | `LD BC,#0000` | [AdvancePatternBC.asm](../Source/Music/AdvancePatternBC.asm) |
| Music | #E3DC | #DE4D | `LD A,#00` | [PatternCommandsA.asm](../Source/Music/PatternCommandsA.asm) |
| Music | #E3EA | #DE5D | `LD A,#00` | [PatternCommandsA.asm](../Source/Music/PatternCommandsA.asm) |
| Music | #E3F1 | #DE48 | `CPL` | [PatternCommandsA.asm](../Source/Music/PatternCommandsA.asm) |
| Music | #E3FE | #DFC9 | `LD A,#00` | [PatternCommandsA.asm](../Source/Music/PatternCommandsA.asm) |
| Music | #E404 | #DF48 | `LD A,#00` | [PatternCommandsA.asm](../Source/Music/PatternCommandsA.asm) |
| Music | #E409 | #DF51 | `LD HL,#0000` | [PatternCommandsA.asm](../Source/Music/PatternCommandsA.asm) |
| Music | #E40E | #DF50 | `LD HL,#0000` | [PatternCommandsA.asm](../Source/Music/PatternCommandsA.asm) |
| Music | #E413 | #DE6E | `LD A,#00` | [PatternCommandsA.asm](../Source/Music/PatternCommandsA.asm) |
| Music | #E422 | #DE68 | `LD HL,#0000` | [PatternCommandsA.asm](../Source/Music/PatternCommandsA.asm) |
| Music | #E427 | #DE6E | `LD A,#00` | [PatternCommandsA.asm](../Source/Music/PatternCommandsA.asm) |
| Music | #E435 | #DE52 | `LD HL,#0000` | [PatternCommandsA.asm](../Source/Music/PatternCommandsA.asm) |
| Music | #E464 | #DF48 | `LD A,#00` | [DecodePatternA.asm](../Source/Music/DecodePatternA.asm) |
| Music | #E469 | #DF51 | `LD HL,#0000` | [DecodePatternA.asm](../Source/Music/DecodePatternA.asm) |
| Music | #E46E | #DF50 | `LD HL,#0000` | [DecodePatternA.asm](../Source/Music/DecodePatternA.asm) |
| Music | #E480 | #DE68 | `LD HL,#0000` | [DecodePatternA.asm](../Source/Music/DecodePatternA.asm) |
| Music | #E489 | #DEDB | `LD A,#00` | [PatternCommandsB.asm](../Source/Music/PatternCommandsB.asm) |
| Music | #E497 | #DEEB | `LD A,#00` | [PatternCommandsB.asm](../Source/Music/PatternCommandsB.asm) |
| Music | #E49E | #DED6 | `CPL` | [PatternCommandsB.asm](../Source/Music/PatternCommandsB.asm) |
| Music | #E4AB | #E39F | `LD A,#00` | [PatternCommandsB.asm](../Source/Music/PatternCommandsB.asm) |
| Music | #E4B1 | #DF48 | `LD A,#00` | [PatternCommandsB.asm](../Source/Music/PatternCommandsB.asm) |
| Music | #E4B6 | #DF51 | `LD HL,#0000` | [PatternCommandsB.asm](../Source/Music/PatternCommandsB.asm) |
| Music | #E4BB | #DF50 | `LD HL,#0000` | [PatternCommandsB.asm](../Source/Music/PatternCommandsB.asm) |
| Music | #E4C0 | #DEFC | `LD A,#00` | [PatternCommandsB.asm](../Source/Music/PatternCommandsB.asm) |
| Music | #E4CF | #DEF6 | `LD HL,#0000` | [PatternCommandsB.asm](../Source/Music/PatternCommandsB.asm) |
| Music | #E4D4 | #DEFC | `LD A,#00` | [PatternCommandsB.asm](../Source/Music/PatternCommandsB.asm) |
| Music | #E4E2 | #DEE0 | `LD HL,#0000` | [PatternCommandsB.asm](../Source/Music/PatternCommandsB.asm) |
| Music | #E511 | #DF67 | `LD A,#00` | [DecodePatternB.asm](../Source/Music/DecodePatternB.asm) |
| Music | #E518 | #DF48 | `LD A,#00` | [DecodePatternB.asm](../Source/Music/DecodePatternB.asm) |
| Music | #E51D | #DF51 | `LD HL,#0000` | [DecodePatternB.asm](../Source/Music/DecodePatternB.asm) |
| Music | #E522 | #DF50 | `LD HL,#0000` | [DecodePatternB.asm](../Source/Music/DecodePatternB.asm) |
| Music | #E534 | #DEF6 | `LD HL,#0000` | [DecodePatternB.asm](../Source/Music/DecodePatternB.asm) |
| Music | #E543 | #E22B | `ADD A,#00` | [PatternCommandsC.asm](../Source/Music/PatternCommandsC.asm) |
| Music | #E548 | #E2D5 | `LD A,#00` | [PatternCommandsC.asm](../Source/Music/PatternCommandsC.asm) |
| Music | #E54C | #E1EE | `LD A,#FF` | [PatternCommandsC.asm](../Source/Music/PatternCommandsC.asm) |
| Music | #E550 | #DF48 | `LD A,#00` | [PatternCommandsC.asm](../Source/Music/PatternCommandsC.asm) |
| Music | #E555 | #DF51 | `LD HL,#0000` | [PatternCommandsC.asm](../Source/Music/PatternCommandsC.asm) |
| Music | #E55A | #DF50 | `LD HL,#0000` | [PatternCommandsC.asm](../Source/Music/PatternCommandsC.asm) |
| Music | #E55F | #E235 | `OR #00` | [PatternCommandsC.asm](../Source/Music/PatternCommandsC.asm) |
| Music | #E56B | #E276 | `LD SP,#0000` | [PatternCommandsC.asm](../Source/Music/PatternCommandsC.asm) |
| Music | #E570 | #E235 | `OR #00` | [PatternCommandsC.asm](../Source/Music/PatternCommandsC.asm) |
| Music | #E574 | #E27A | `LD A,#00` | [PatternCommandsC.asm](../Source/Music/PatternCommandsC.asm) |
| Music | #E57F | #E1F5 | `LD SP,#0000` | [PatternCommandsC.asm](../Source/Music/PatternCommandsC.asm) |
| Music | #E5AD | #E6EC | `LD (HL),#00` | [DecodePatternC.asm](../Source/Music/DecodePatternC.asm) |
| Music | #E5B8 | #E3D0 | `LD A,#00` | [DecodePatternC.asm](../Source/Music/DecodePatternC.asm) |
| Music | #E5C0 | #DF48 | `LD A,#00` | [DecodePatternC.asm](../Source/Music/DecodePatternC.asm) |
| Music | #E5C5 | #DF51 | `LD HL,#0000` | [DecodePatternC.asm](../Source/Music/DecodePatternC.asm) |
| Music | #E5CA | #DF50 | `LD HL,#0000` | [DecodePatternC.asm](../Source/Music/DecodePatternC.asm) |
| Music | #E5DC | #E276 | `LD SP,#0000` | [DecodePatternC.asm](../Source/Music/DecodePatternC.asm) |
| Music | #E5E1 | #E27A | `LD A,#00` | [DecodePatternC.asm](../Source/Music/DecodePatternC.asm) |
| Music | #E5E6 | #E2B9 | `CP #00` | [DecodePatternC.asm](../Source/Music/DecodePatternC.asm) |
| Music | #E5EC | #E1F9 | `LD A,#00` | [DecodePatternC.asm](../Source/Music/DecodePatternC.asm) |
| Music | #E5EF | #E23C | `LD A,#00` | [DecodePatternC.asm](../Source/Music/DecodePatternC.asm) |
| Music | #E5F2 | #E253 | `ADD A,#00` | [DecodePatternC.asm](../Source/Music/DecodePatternC.asm) |
| Music | #E5F5 | #E27A | `LD A,#00` | [DecodePatternC.asm](../Source/Music/DecodePatternC.asm) |
| Music | #E5F8 | #E29D | `LD A,#00` | [DecodePatternC.asm](../Source/Music/DecodePatternC.asm) |
| Music | #E5FB | #E1EE | `LD A,#FF` | [DecodePatternC.asm](../Source/Music/DecodePatternC.asm) |
| Music | #E5FE | #E2D5 | `LD A,#00` | [DecodePatternC.asm](../Source/Music/DecodePatternC.asm) |
| Music | #E601 | #E26A | `LD HL,#0000` | [DecodePatternC.asm](../Source/Music/DecodePatternC.asm) |
| Music | #E606 | #E20F | `LD A,#00` | [DecodePatternC.asm](../Source/Music/DecodePatternC.asm) |
| Music | #E60E | #DE7A | `LD A,#00` | [SetToneSlideA.asm](../Source/Music/SetToneSlideA.asm) |
| Music | #E617 | #DE82 | `LD HL,#0000` | [SetToneSlideA.asm](../Source/Music/SetToneSlideA.asm) |
| Music | #E61C | #DE88 | `LD A,#00` | [SetToneSlideA.asm](../Source/Music/SetToneSlideA.asm) |
| Music | #E625 | #DE7A | `LD A,#00` | [SetTonePortamentoA.asm](../Source/Music/SetTonePortamentoA.asm) |
| Music | #E630 | #DE82 | `LD HL,#0000` | [SetTonePortamentoA.asm](../Source/Music/SetTonePortamentoA.asm) |
| Music | #E635 | #DE88 | `LD A,#00` | [SetTonePortamentoA.asm](../Source/Music/SetTonePortamentoA.asm) |
| Music | #E63C | #DE75 | `LD A,#00` | [SetTonePortamentoA.asm](../Source/Music/SetTonePortamentoA.asm) |
| Music | #E642 | #DE4D | `LD A,#00` | [SetTonePortamentoA.asm](../Source/Music/SetTonePortamentoA.asm) |
| Music | #E649 | #DEA6 | `LD A,#00` | [SetSamplePositionA.asm](../Source/Music/SetSamplePositionA.asm) |
| Music | #E64E | #DEA3 | `JR #DEAE` | [SetSamplePositionA.asm](../Source/Music/SetSamplePositionA.asm) |
| Music | #E654 | #DEB1 | `LD A,#00` | [SetOrnamentPositionA.asm](../Source/Music/SetOrnamentPositionA.asm) |
| Music | #E659 | #DEAE | `JR #DEB9` | [SetOrnamentPositionA.asm](../Source/Music/SetOrnamentPositionA.asm) |
| Music | #E65F | #DF08 | `LD A,#00` | [SetToneSlideB.asm](../Source/Music/SetToneSlideB.asm) |
| Music | #E668 | #DF10 | `LD HL,#0000` | [SetToneSlideB.asm](../Source/Music/SetToneSlideB.asm) |
| Music | #E66D | #DF16 | `LD A,#00` | [SetToneSlideB.asm](../Source/Music/SetToneSlideB.asm) |
| Music | #E676 | #DF08 | `LD A,#00` | [SetTonePortamentoB.asm](../Source/Music/SetTonePortamentoB.asm) |
| Music | #E681 | #DF10 | `LD HL,#0000` | [SetTonePortamentoB.asm](../Source/Music/SetTonePortamentoB.asm) |
| Music | #E686 | #DF16 | `LD A,#00` | [SetTonePortamentoB.asm](../Source/Music/SetTonePortamentoB.asm) |
| Music | #E68D | #DF03 | `LD A,#00` | [SetTonePortamentoB.asm](../Source/Music/SetTonePortamentoB.asm) |
| Music | #E693 | #DEDB | `LD A,#00` | [SetTonePortamentoB.asm](../Source/Music/SetTonePortamentoB.asm) |
| Music | #E69A | #DF34 | `LD A,#00` | [SetSamplePositionB.asm](../Source/Music/SetSamplePositionB.asm) |
| Music | #E69F | #DF31 | `JR #DF3C` | [SetSamplePositionB.asm](../Source/Music/SetSamplePositionB.asm) |
| Music | #E6A5 | #DF3F | `LD A,#00` | [SetOrnamentPositionB.asm](../Source/Music/SetOrnamentPositionB.asm) |
| Music | #E6AA | #DF3C | `JR #DF47` | [SetOrnamentPositionB.asm](../Source/Music/SetOrnamentPositionB.asm) |
| Music | #E6B0 | #E29D | `LD A,#00` | [SetToneSlideC.asm](../Source/Music/SetToneSlideC.asm) |
| Music | #E6B3 | #E2CC | `LD A,#00` | [SetToneSlideC.asm](../Source/Music/SetToneSlideC.asm) |
| Music | #E6BC | #E2A6 | `LD HL,#0000` | [SetToneSlideC.asm](../Source/Music/SetToneSlideC.asm) |
| Music | #E6C1 | #E2AD | `JR #E2CB` | [SetToneSlideC.asm](../Source/Music/SetToneSlideC.asm) |
| Music | #E6C5 | #E2D5 | `LD A,#00` | [SetToneSlideC.asm](../Source/Music/SetToneSlideC.asm) |
| Music | #E6CB | #E29D | `LD A,#00` | [SetTonePortamentoC.asm](../Source/Music/SetTonePortamentoC.asm) |
| Music | #E6CE | #E2CC | `LD A,#00` | [SetTonePortamentoC.asm](../Source/Music/SetTonePortamentoC.asm) |
| Music | #E6D9 | #E2A6 | `LD HL,#0000` | [SetTonePortamentoC.asm](../Source/Music/SetTonePortamentoC.asm) |
| Music | #E6DE | #E2D5 | `LD A,#00` | [SetTonePortamentoC.asm](../Source/Music/SetTonePortamentoC.asm) |
| Music | #E6E1 | #E2AD | `JR #E2CB` | [SetTonePortamentoC.asm](../Source/Music/SetTonePortamentoC.asm) |
| Music | #E6E8 | #E2B1 | `LD A,#00` | [SetTonePortamentoC.asm](../Source/Music/SetTonePortamentoC.asm) |
| Music | #E6EB | #E2B9 | `CP #00` | [SetTonePortamentoC.asm](../Source/Music/SetTonePortamentoC.asm) |
| Music | #E6F0 | #E1F9 | `LD A,#00` | [SetSamplePositionC.asm](../Source/Music/SetSamplePositionC.asm) |
| Music | #E6F6 | #E27A | `LD A,#00` | [SetOrnamentPositionC.asm](../Source/Music/SetOrnamentPositionC.asm) |
| Music | #E6FC | #DF62 | `LD A,#03` | [SetRowTempo.asm](../Source/Music/SetRowTempo.asm) |
| Station | #63CB | #9B16 | `LD A,#00` | [SuspendPointer.asm](../Source/Station/SuspendPointer.asm) |
| Station | #63E0 | #9B16 | `LD A,#00` | [ResumePointer.asm](../Source/Station/ResumePointer.asm) |
| Station | #63E7 | #9B16 | `LD A,#00` | [ResumePointer.asm](../Source/Station/ResumePointer.asm) |
| Station | #6465 | #64B3 | `LD DE,#0000` | [DrawPointer.asm](../Source/Station/DrawPointer.asm) |
| Station | #648B | #9A8D | `LD IX,#0000` | [DrawPointer.asm](../Source/Station/DrawPointer.asm) |
| Station | #648F | #9A90 | `CALL #9A58` | [DrawPointer.asm](../Source/Station/DrawPointer.asm) |
| Station | #6496 | #64B3 | `LD DE,#0000` | [DrawPointer.asm](../Source/Station/DrawPointer.asm) |
| Station | #64C2 | #6550 | `LD DE,#0000` | [DrawPointer.asm](../Source/Station/DrawPointer.asm) |
| Station | #64DA | #6501 | `LD B,#08` | [DrawPointer.asm](../Source/Station/DrawPointer.asm) |
| Station | #64FD | #6548 | `LD A,#00` | [DrawPointer.asm](../Source/Station/DrawPointer.asm) |
| Station | #654C | #6548 | `LD A,#00` | [RestorePointer.asm](../Source/Station/RestorePointer.asm) |
| Station | #6597 | #65D1 | `RL (IX+#05)` | [ConfigureMouseButtons.asm](../Source/Station/ConfigureMouseButtons.asm) |
| Station | #659C | #65CC | `RL (IX+#00)` | [ConfigureMouseButtons.asm](../Source/Station/ConfigureMouseButtons.asm) |
| Station | #65A2 | #65C7 | `JR #658E` | [ConfigureMouseButtons.asm](../Source/Station/ConfigureMouseButtons.asm) |
| Station | #6783 | #9A89 | `CALL #9A58` | [DropShipDetailPanels.asm](../Source/Station/DropShipDetailPanels.asm) |
| Station | #67B9 | #E146 | `LD A,#00` | [ShipModelChoice.asm](../Source/Station/ShipModelChoice.asm) |
| Station | #67C4 | #6933 | `LD HL,#0000` | [ShipModelChoice.asm](../Source/Station/ShipModelChoice.asm) |
| Station | #67CC | #68EB | `LD A,#00` | [ShipModelChoice.asm](../Source/Station/ShipModelChoice.asm) |
| Station | #67DC | #67D7 | `LD A,#FF` | [UpdateShipListHover.asm](../Source/Station/UpdateShipListHover.asm) |
| Station | #67E7 | #BD26 | `LD A,#00` | [DrawModelListPanel.asm](../Source/Station/DrawModelListPanel.asm) |
| Station | #67EC | #67D7 | `LD A,#FF` | [DrawModelListPanel.asm](../Source/Station/DrawModelListPanel.asm) |
| Station | #67F1 | #BD73 | `LD A,#00` | [DrawModelListPanel.asm](../Source/Station/DrawModelListPanel.asm) |
| Station | #6833 | #67D2 | `LD DE,#1E1B` | [DrawModelListPanel.asm](../Source/Station/DrawModelListPanel.asm) |
| Station | #6849 | #9A89 | `CALL #9A58` | [HandleModelPreviewClick.asm](../Source/Station/HandleModelPreviewClick.asm) |
| Station | #6891 | #9A89 | `CALL #9A58` | [DrawShipPreview.asm](../Source/Station/DrawShipPreview.asm) |
| Station | #68D1 | #68EB | `LD A,#00` | [RefreshShipPanels.asm](../Source/Station/RefreshShipPanels.asm) |
| Station | #6927 | #A265 | `CALL #0000` | [HandleModelDescriptionClick.asm](../Source/Station/HandleModelDescriptionClick.asm) |
| Station | #692D | #A235 | `LD DE,#0000` | [HandleModelDescriptionClick.asm](../Source/Station/HandleModelDescriptionClick.asm) |
| Station | #6938 | #6933 | `LD HL,#0000` | [HandleModelDescriptionClick.asm](../Source/Station/HandleModelDescriptionClick.asm) |
| Station | #6973 | #692B | `LD HL,#0000` | [CountModelDescriptionRows.asm](../Source/Station/CountModelDescriptionRows.asm) |
| Station | #6991 | #A265 | `CALL #0000` | [HandleHelpTextAction.asm](../Source/Station/HandleHelpTextAction.asm) |
| Station | #6997 | #A235 | `LD DE,#0000` | [HandleHelpTextAction.asm](../Source/Station/HandleHelpTextAction.asm) |
| Station | #69A2 | #699D | `LD HL,#0000` | [HandleHelpTextAction.asm](../Source/Station/HandleHelpTextAction.asm) |
| Station | #69BA | #BD26 | `LD A,#00` | [IndexHelpText.asm](../Source/Station/IndexHelpText.asm) |
| Station | #69CA | #6995 | `LD HL,#0000` | [IndexHelpText.asm](../Source/Station/IndexHelpText.asm) |
| Station | #6A03 | #6A52 | `LD A,#FF` | [HandleHelpContentsAction.asm](../Source/Station/HandleHelpContentsAction.asm) |
| Station | #6A09 | #A265 | `CALL #0000` | [HandleHelpContentsAction.asm](../Source/Station/HandleHelpContentsAction.asm) |
| Station | #6A0F | #A235 | `LD DE,#0000` | [HandleHelpContentsAction.asm](../Source/Station/HandleHelpContentsAction.asm) |
| Station | #6A1A | #6A15 | `LD HL,#0000` | [HandleHelpContentsAction.asm](../Source/Station/HandleHelpContentsAction.asm) |
| Station | #6A28 | #699D | `LD HL,#0000` | [HandleHelpContentsAction.asm](../Source/Station/HandleHelpContentsAction.asm) |
| Station | #6A57 | #6A52 | `LD A,#FF` | [UpdateIndexListHover.asm](../Source/Station/UpdateIndexListHover.asm) |
| Station | #6A63 | #6A52 | `LD A,#FF` | [DrawHelpContents.asm](../Source/Station/DrawHelpContents.asm) |
| Station | #6A7A | #6A4D | `LD DE,#1E0B` | [DrawHelpContents.asm](../Source/Station/DrawHelpContents.asm) |
| Station | #6A7F | #BD26 | `LD A,#00` | [DisableTextWrap.asm](../Source/Station/DisableTextWrap.asm) |
| Station | #6A98 | #A265 | `CALL #0000` | [HandleEquipmentInfoAction.asm](../Source/Station/HandleEquipmentInfoAction.asm) |
| Station | #6A9E | #A235 | `LD DE,#0000` | [HandleEquipmentInfoAction.asm](../Source/Station/HandleEquipmentInfoAction.asm) |
| Station | #6AA9 | #6AA4 | `LD HL,#0000` | [HandleEquipmentInfoAction.asm](../Source/Station/HandleEquipmentInfoAction.asm) |
| Station | #6AC8 | #BD26 | `LD A,#00` | [UpdateEquipmentInfo.asm](../Source/Station/UpdateEquipmentInfo.asm) |
| Station | #6AD3 | #6AE0 | `LD HL,#0000` | [UpdateEquipmentInfo.asm](../Source/Station/UpdateEquipmentInfo.asm) |
| Station | #6AD9 | #6A9C | `LD HL,#0000` | [UpdateEquipmentInfo.asm](../Source/Station/UpdateEquipmentInfo.asm) |
| Station | #6B11 | #6B95 | `LD A,#FF` | [HandleEnvironmentAction.asm](../Source/Station/HandleEnvironmentAction.asm) |
| Station | #6B17 | #A265 | `CALL #0000` | [HandleEnvironmentAction.asm](../Source/Station/HandleEnvironmentAction.asm) |
| Station | #6B1D | #A235 | `LD DE,#0000` | [HandleEnvironmentAction.asm](../Source/Station/HandleEnvironmentAction.asm) |
| Station | #6B28 | #6B23 | `LD HL,#0000` | [HandleEnvironmentAction.asm](../Source/Station/HandleEnvironmentAction.asm) |
| Station | #6B9A | #6B95 | `LD A,#FF` | [UpdateEnvironmentHover.asm](../Source/Station/UpdateEnvironmentHover.asm) |
| Station | #6BAD | #6B95 | `LD A,#FF` | [DrawEnvironmentPanel.asm](../Source/Station/DrawEnvironmentPanel.asm) |
| Station | #6BBA | #6B90 | `LD DE,#1E0B` | [DrawEnvironmentPanel.asm](../Source/Station/DrawEnvironmentPanel.asm) |
| Station | #6C01 | #BD26 | `LD A,#00` | [SetupEnvironmentText.asm](../Source/Station/SetupEnvironmentText.asm) |
| Station | #6C06 | #BD73 | `LD A,#00` | [SetupEnvironmentText.asm](../Source/Station/SetupEnvironmentText.asm) |
| Station | #6C6A | #9A89 | `CALL #9A58` | [HandleMapPanelEvent.asm](../Source/Station/HandleMapPanelEvent.asm) |
| Station | #6CF7 | #6D7B | `LD A,#00` | [PanMapView.asm](../Source/Station/PanMapView.asm) |
| Station | #6DA1 | #6D75 | `LD A,#00` | [DrawMapPanelContents.asm](../Source/Station/DrawMapPanelContents.asm) |
| Station | #6DA4 | #6D90 | `LD A,#00` | [DrawMapPanelContents.asm](../Source/Station/DrawMapPanelContents.asm) |
| Station | #6DB6 | #6D7B | `LD A,#00` | [DrawMapPanel.asm](../Source/Station/DrawMapPanel.asm) |
| Station | #6DB9 | #6D75 | `LD A,#00` | [DrawMapPanel.asm](../Source/Station/DrawMapPanel.asm) |
| Station | #6DBC | #6D90 | `LD A,#00` | [DrawMapPanel.asm](../Source/Station/DrawMapPanel.asm) |
| Station | #6DDC | #BD26 | `LD A,#00` | [DrawDecodedMessagePanel.asm](../Source/Station/DrawDecodedMessagePanel.asm) |
| Station | #6F30 | #6F54 | `LD A,#FF` | [ProcessMissionAction.asm](../Source/Station/ProcessMissionAction.asm) |
| Station | #6F59 | #6F54 | `LD A,#FF` | [UpdateMissionRowHover.asm](../Source/Station/UpdateMissionRowHover.asm) |
| Station | #6FCD | #6F54 | `LD A,#FF` | [DrawMissionOfferName.asm](../Source/Station/DrawMissionOfferName.asm) |
| Station | #6FD1 | #BD26 | `LD A,#00` | [DrawMissionOfferName.asm](../Source/Station/DrawMissionOfferName.asm) |
| Station | #7014 | #7068 | `LD A,#FF` | [HandleTradePanelClick.asm](../Source/Station/HandleTradePanelClick.asm) |
| Station | #701A | #A265 | `CALL #0000` | [HandleTradePanelClick.asm](../Source/Station/HandleTradePanelClick.asm) |
| Station | #7020 | #A235 | `LD DE,#0000` | [HandleTradePanelClick.asm](../Source/Station/HandleTradePanelClick.asm) |
| Station | #702B | #7026 | `LD HL,#0000` | [HandleTradePanelClick.asm](../Source/Station/HandleTradePanelClick.asm) |
| Station | #706D | #7068 | `LD A,#FF` | [UpdateTradeRowHover.asm](../Source/Station/UpdateTradeRowHover.asm) |
| Station | #707C | #7068 | `LD A,#FF` | [DrawTradePanel.asm](../Source/Station/DrawTradePanel.asm) |
| Station | #7092 | #7063 | `LD DE,#1E23` | [DrawTradePanel.asm](../Source/Station/DrawTradePanel.asm) |
| Station | #7155 | #BD26 | `LD A,#00` | [SetMarketTextColumns.asm](../Source/Station/SetMarketTextColumns.asm) |
| Station | #715A | #BD73 | `LD A,#00` | [SetMarketTextColumns.asm](../Source/Station/SetMarketTextColumns.asm) |
| Station | #715F | #BD7E | `LD A,#00` | [SetMarketTextColumns.asm](../Source/Station/SetMarketTextColumns.asm) |
| Station | #7164 | #BD89 | `LD A,#00` | [SetMarketTextColumns.asm](../Source/Station/SetMarketTextColumns.asm) |
| Station | #7169 | #BD94 | `LD A,#00` | [SetMarketTextColumns.asm](../Source/Station/SetMarketTextColumns.asm) |
| Station | #716E | #BD9F | `LD A,#00` | [SetMarketTextColumns.asm](../Source/Station/SetMarketTextColumns.asm) |
| Station | #71A7 | #7217 | `LD A,#FF` | [HandleEquipmentListAction.asm](../Source/Station/HandleEquipmentListAction.asm) |
| Station | #71AD | #A265 | `CALL #0000` | [HandleEquipmentListAction.asm](../Source/Station/HandleEquipmentListAction.asm) |
| Station | #71B3 | #A235 | `LD DE,#0000` | [HandleEquipmentListAction.asm](../Source/Station/HandleEquipmentListAction.asm) |
| Station | #71BE | #71B9 | `LD HL,#0000` | [HandleEquipmentListAction.asm](../Source/Station/HandleEquipmentListAction.asm) |
| Station | #71D5 | #6ACC | `LD A,#00` | [HandleEquipmentListAction.asm](../Source/Station/HandleEquipmentListAction.asm) |
| Station | #71DB | #6AA4 | `LD HL,#0000` | [HandleEquipmentListAction.asm](../Source/Station/HandleEquipmentListAction.asm) |
| Station | #721C | #7217 | `LD A,#FF` | [UpdateEquipmentHover.asm](../Source/Station/UpdateEquipmentHover.asm) |
| Station | #722F | #7217 | `LD A,#FF` | [DrawEquipmentList.asm](../Source/Station/DrawEquipmentList.asm) |
| Station | #7248 | #7212 | `LD DE,#1E1B` | [DrawEquipmentList.asm](../Source/Station/DrawEquipmentList.asm) |
| Station | #728C | #7306 | `LD A,#00` | [PrintEquipmentRows.asm](../Source/Station/PrintEquipmentRows.asm) |
| Station | #7340 | #BD26 | `LD A,#00` | [SetupEquipmentColumns.asm](../Source/Station/SetupEquipmentColumns.asm) |
| Station | #7345 | #BD73 | `LD A,#00` | [SetupEquipmentColumns.asm](../Source/Station/SetupEquipmentColumns.asm) |
| Station | #734A | #BD7E | `LD A,#00` | [SetupEquipmentColumns.asm](../Source/Station/SetupEquipmentColumns.asm) |
| Station | #734F | #BD89 | `LD A,#00` | [SetupEquipmentColumns.asm](../Source/Station/SetupEquipmentColumns.asm) |
| Station | #7354 | #BD94 | `LD A,#00` | [SetupEquipmentColumns.asm](../Source/Station/SetupEquipmentColumns.asm) |
| Station | #735B | #72DD | `LD A,#00` | [SetupEquipmentColumns.asm](../Source/Station/SetupEquipmentColumns.asm) |
| Station | #736B | #73D8 | `LD DE,#73DE` | [ScrollSecondaryRows.asm](../Source/Station/ScrollSecondaryRows.asm) |
| Station | #7371 | #A265 | `CALL #0000` | [ScrollSecondaryRows.asm](../Source/Station/ScrollSecondaryRows.asm) |
| Station | #7377 | #A235 | `LD DE,#0000` | [ScrollSecondaryRows.asm](../Source/Station/ScrollSecondaryRows.asm) |
| Station | #7382 | #737D | `LD HL,#0000` | [ScrollSecondaryRows.asm](../Source/Station/ScrollSecondaryRows.asm) |
| Station | #739B | #6ACC | `LD A,#00` | [SelectSecondaryRow.asm](../Source/Station/SelectSecondaryRow.asm) |
| Station | #73A1 | #6AA4 | `LD HL,#0000` | [SelectSecondaryRow.asm](../Source/Station/SelectSecondaryRow.asm) |
| Station | #73E9 | #73D8 | `LD DE,#73DE` | [DrawSecondaryList.asm](../Source/Station/DrawSecondaryList.asm) |
| Station | #73FF | #73D9 | `LD DE,#73DE` | [DrawSecondaryList.asm](../Source/Station/DrawSecondaryList.asm) |
| Station | #7430 | #7471 | `LD A,#00` | [HandleSaveSlotAction.asm](../Source/Station/HandleSaveSlotAction.asm) |
| Station | #748E | #7489 | `LD A,#FF` | [UpdateToPositionHover.asm](../Source/Station/UpdateToPositionHover.asm) |
| Station | #749A | #7489 | `LD A,#FF` | [DrawSaveSlotPanel.asm](../Source/Station/DrawSaveSlotPanel.asm) |
| Station | #749E | #BD26 | `LD A,#00` | [DrawSaveSlotPanel.asm](../Source/Station/DrawSaveSlotPanel.asm) |
| Station | #74C2 | #74FF | `LD A,#00` | [HandleLoadSlotAction.asm](../Source/Station/HandleLoadSlotAction.asm) |
| Station | #7517 | #7512 | `LD A,#FF` | [UpdateFromPositionHover.asm](../Source/Station/UpdateFromPositionHover.asm) |
| Station | #7523 | #7512 | `LD A,#FF` | [DrawLoadSlotPanel.asm](../Source/Station/DrawLoadSlotPanel.asm) |
| Station | #7527 | #BD26 | `LD A,#00` | [DrawLoadSlotPanel.asm](../Source/Station/DrawLoadSlotPanel.asm) |
| Station | #757F | #757A | `LD A,#FF` | [HoverContextMenu.asm](../Source/Station/HoverContextMenu.asm) |
| Station | #758B | #757A | `LD A,#FF` | [DrawContextMenu.asm](../Source/Station/DrawContextMenu.asm) |
| Station | #7590 | #BD26 | `LD A,#00` | [DrawContextMenu.asm](../Source/Station/DrawContextMenu.asm) |
| Station | #75C1 | #7627 | `LD A,#FF` | [HandleGameSettingsAction.asm](../Source/Station/HandleGameSettingsAction.asm) |
| Station | #75C7 | #A265 | `CALL #0000` | [HandleGameSettingsAction.asm](../Source/Station/HandleGameSettingsAction.asm) |
| Station | #75CD | #A235 | `LD DE,#0000` | [HandleGameSettingsAction.asm](../Source/Station/HandleGameSettingsAction.asm) |
| Station | #75D8 | #75D3 | `LD HL,#0000` | [HandleGameSettingsAction.asm](../Source/Station/HandleGameSettingsAction.asm) |
| Station | #762C | #7627 | `LD A,#FF` | [UpdateGameSettingsHover.asm](../Source/Station/UpdateGameSettingsHover.asm) |
| Station | #763F | #7627 | `LD A,#FF` | [DrawGameSettings.asm](../Source/Station/DrawGameSettings.asm) |
| Station | #764C | #7622 | `LD DE,#1E0B` | [DrawGameSettings.asm](../Source/Station/DrawGameSettings.asm) |
| Station | #766D | #BD26 | `LD A,#00` | [SetupGameSettingsText.asm](../Source/Station/SetupGameSettingsText.asm) |
| Station | #7672 | #BD73 | `LD A,#00` | [SetupGameSettingsText.asm](../Source/Station/SetupGameSettingsText.asm) |
| Station | #7696 | #BD26 | `LD A,#00` | [DrawSystemInfoPanel.asm](../Source/Station/DrawSystemInfoPanel.asm) |
| Station | #784B | #9A89 | `CALL #9A58` | [HandleSystemMapAction.asm](../Source/Station/HandleSystemMapAction.asm) |
| Station | #78A6 | #9A89 | `CALL #9A58` | [DrawVariantPanel.asm](../Source/Station/DrawVariantPanel.asm) |
| Station | #78C3 | #78D7 | `LD A,#00` | [RefreshVariantPanel.asm](../Source/Station/RefreshVariantPanel.asm) |
| Station | #78DE | #78DC | `LD A,#80` | [UpdateVariantPanel.asm](../Source/Station/UpdateVariantPanel.asm) |
| Station | #792B | #7942 | `LD A,#00` | [UpdateVariantPanel.asm](../Source/Station/UpdateVariantPanel.asm) |
| Station | #795D | #BD26 | `LD A,#00` | [DrawWelcomePanel.asm](../Source/Station/DrawWelcomePanel.asm) |
| Station | #79D4 | #E146 | `LD A,#00` | [ConfirmShipModelTrade.asm](../Source/Station/ConfirmShipModelTrade.asm) |
| Station | #7A11 | #9E78 | `LD A,#00` | [ConfirmShipModelTrade.asm](../Source/Station/ConfirmShipModelTrade.asm) |
| Station | #7A2B | #E146 | `LD A,#00` | [SelectSaleMode.asm](../Source/Station/SelectSaleMode.asm) |
| Station | #7A35 | #68EB | `LD A,#00` | [SelectSaleMode.asm](../Source/Station/SelectSaleMode.asm) |
| Station | #7A4E | #79DD | `LD A,#00` | [SelectSaleMode.asm](../Source/Station/SelectSaleMode.asm) |
| Station | #7A6B | #E146 | `LD A,#00` | [SelectPurchaseMode.asm](../Source/Station/SelectPurchaseMode.asm) |
| Station | #7A75 | #68EB | `LD A,#00` | [SelectPurchaseMode.asm](../Source/Station/SelectPurchaseMode.asm) |
| Station | #7A79 | #79DD | `LD A,#00` | [SelectPurchaseMode.asm](../Source/Station/SelectPurchaseMode.asm) |
| Station | #7AC6 | #78D7 | `LD A,#00` | [OpenMapPanelGroup.asm](../Source/Station/OpenMapPanelGroup.asm) |
| Station | #7B1C | #71EC | `LD A,#00` | [SelectEquipmentPurchase.asm](../Source/Station/SelectEquipmentPurchase.asm) |
| Station | #7B37 | #71EC | `LD A,#00` | [SelectEquipmentSale.asm](../Source/Station/SelectEquipmentSale.asm) |
| Station | #7B63 | #78D7 | `LD A,#00` | [ToggleStoredMapPoint.asm](../Source/Station/ToggleStoredMapPoint.asm) |
| Station | #7BC2 | #78D7 | `LD A,#00` | [ToggleSecondaryMapPoint.asm](../Source/Station/ToggleSecondaryMapPoint.asm) |
| Station | #7C66 | #78D7 | `LD A,#00` | [ClearSecondaryMapPoints.asm](../Source/Station/ClearSecondaryMapPoints.asm) |
| Station | #7C90 | #78D7 | `LD A,#00` | [CycleStoredMapPoint.asm](../Source/Station/CycleStoredMapPoint.asm) |
| Station | #7CA9 | #7C99 | `LD HL,#990A` | [CycleStoredMapPoint.asm](../Source/Station/CycleStoredMapPoint.asm) |
| Station | #7CDB | #7CCC | `LD HL,#99A3` | [CenterContractMap.asm](../Source/Station/CenterContractMap.asm) |
| Station | #7D0A | #78D7 | `LD A,#00` | [CenterCurrentMapPoint.asm](../Source/Station/CenterCurrentMapPoint.asm) |
| Station | #7D36 | #78D7 | `LD A,#00` | [SelectSecondaryListCursor.asm](../Source/Station/SelectSecondaryListCursor.asm) |
| Station | #7D73 | #7068 | `LD A,#FF` | [SellCurrentCargo.asm](../Source/Station/SellCurrentCargo.asm) |
| Station | #7DC6 | #6ACC | `LD A,#00` | [OpenEquipmentPanels.asm](../Source/Station/OpenEquipmentPanels.asm) |
| Station | #7E1F | #6906 | `LD A,#00` | [ResetShipPanelSelection.asm](../Source/Station/ResetShipPanelSelection.asm) |
| Station | #7E24 | #68EB | `LD A,#00` | [ResetShipPanelSelection.asm](../Source/Station/ResetShipPanelSelection.asm) |
| Station | #7E29 | #67D7 | `LD A,#FF` | [ResetShipPanelSelection.asm](../Source/Station/ResetShipPanelSelection.asm) |
| Station | #7E2D | #79DD | `LD A,#00` | [ResetShipPanelSelection.asm](../Source/Station/ResetShipPanelSelection.asm) |
| Station | #7F3A | #BD26 | `LD A,#00` | [DrawPlayerStatus.asm](../Source/Station/DrawPlayerStatus.asm) |
| Station | #9A5A | #9AB7 | `LD A,#00` | [MainLoop.asm](../Source/Station/MainLoop.asm) |
| Station | #9A5D | #9A99 | `LD A,#00` | [MainLoop.asm](../Source/Station/MainLoop.asm) |
| Station | #9A62 | #A9A9 | `AND #80` | [MainLoop.asm](../Source/Station/MainLoop.asm) |
| Station | #9A69 | #A9A9 | `AND #80` | [MainLoop.asm](../Source/Station/MainLoop.asm) |
| Station | #9A95 | #9A90 | `CALL #9A58` | [MainLoop.asm](../Source/Station/MainLoop.asm) |
| Station | #9A9E | #9A99 | `LD A,#00` | [MainLoop.asm](../Source/Station/MainLoop.asm) |
| Station | #9AA1 | #9A82 | `LD A,#00` | [MainLoop.asm](../Source/Station/MainLoop.asm) |
| Station | #9ABC | #9AB7 | `LD A,#00` | [MainLoop.asm](../Source/Station/MainLoop.asm) |
| Station | #9AD2 | #9AD0 | `LD D,#00` | [MainLoop.asm](../Source/Station/MainLoop.asm) |
| Station | #9AEB | #9C0D | `LD SP,#0000` | [Interrupt.asm](../Source/Station/Interrupt.asm) |
| Station | #9B29 | #9B62 | `CP #00` | [Interrupt.asm](../Source/Station/Interrupt.asm) |
| Station | #9B37 | #9B72 | `LD A,#00` | [Interrupt.asm](../Source/Station/Interrupt.asm) |
| Station | #9B63 | #9B62 | `CP #00` | [Interrupt.asm](../Source/Station/Interrupt.asm) |
| Station | #9B80 | #9B7E | `LD A,#32` | [Interrupt.asm](../Source/Station/Interrupt.asm) |
| Station | #9B87 | #9B7E | `LD A,#32` | [Interrupt.asm](../Source/Station/Interrupt.asm) |
| Station | #9B98 | #9A99 | `LD A,#00` | [Interrupt.asm](../Source/Station/Interrupt.asm) |
| Station | #9BC1 | #9C0D | `LD SP,#0000` | [Interrupt.asm](../Source/Station/Interrupt.asm) |
| Station | #9BC4 | #9C11 | `JP #0000` | [Interrupt.asm](../Source/Station/Interrupt.asm) |
| Station | #9C91 | #9D48 | `LD C,#00` | [RebuildInterface.asm](../Source/Station/RebuildInterface.asm) |
| Station | #9C96 | #9A82 | `LD A,#00` | [RebuildInterface.asm](../Source/Station/RebuildInterface.asm) |
| Station | #9DC1 | #9E31 | `LD HL,#FFF0` | [DispatchInterfaceEvent.asm](../Source/Station/DispatchInterfaceEvent.asm) |
| Station | #9DDC | #9E31 | `LD HL,#FFF0` | [DispatchInterfaceEvent.asm](../Source/Station/DispatchInterfaceEvent.asm) |
| Station | #9DF8 | #CA20 | `LD A,#00` | [DispatchInterfaceEvent.asm](../Source/Station/DispatchInterfaceEvent.asm) |
| Station | #9E13 | #9CAA | `LD A,#00` | [DispatchInterfaceEvent.asm](../Source/Station/DispatchInterfaceEvent.asm) |
| Station | #9E16 | #9A82 | `LD A,#00` | [DispatchInterfaceEvent.asm](../Source/Station/DispatchInterfaceEvent.asm) |
| Station | #9E87 | #9E78 | `LD A,#00` | [CloseActiveItem.asm](../Source/Station/CloseActiveItem.asm) |
| Station | #9E90 | #9E8B | `CALL #9A58` | [CloseActiveItem.asm](../Source/Station/CloseActiveItem.asm) |
| Station | #A098 | #A0A3 | `LD A,#FF` | [FillWindowBody.asm](../Source/Station/FillWindowBody.asm) |
| Station | #A09B | #A0C1 | `LD SP,#0000` | [FillWindowBody.asm](../Source/Station/FillWindowBody.asm) |
| Station | #A1D6 | #C6E3 | `ADD A,#00` | [ScrollWindowRows.asm](../Source/Station/ScrollWindowRows.asm) |
| Station | #A1F9 | #A25E | `LD A,#00` | [ScrollWindowRows.asm](../Source/Station/ScrollWindowRows.asm) |
| Station | #A383 | #A397 | `LD A,#0A` | [SkipCrRecords.asm](../Source/Station/SkipCrRecords.asm) |
| Station | #A38C | #A397 | `LD A,#0A` | [SkipCrRecords.asm](../Source/Station/SkipCrRecords.asm) |
| Station | #A402 | #A437 | `LD A,#00` | [SaveTextWindow.asm](../Source/Station/SaveTextWindow.asm) |
| Station | #A408 | #A43C | `LD A,#00` | [SaveTextWindow.asm](../Source/Station/SaveTextWindow.asm) |
| Station | #A40E | #A441 | `LD A,#00` | [SaveTextWindow.asm](../Source/Station/SaveTextWindow.asm) |
| Station | #A414 | #A446 | `LD A,#00` | [SaveTextWindow.asm](../Source/Station/SaveTextWindow.asm) |
| Station | #A41A | #A44B | `LD A,#00` | [SaveTextWindow.asm](../Source/Station/SaveTextWindow.asm) |
| Station | #A420 | #A450 | `LD A,#00` | [SaveTextWindow.asm](../Source/Station/SaveTextWindow.asm) |
| Station | #A426 | #A45A | `LD A,#00` | [SaveTextWindow.asm](../Source/Station/SaveTextWindow.asm) |
| Station | #A42C | #A45F | `LD A,#00` | [SaveTextWindow.asm](../Source/Station/SaveTextWindow.asm) |
| Station | #A432 | #A455 | `LD A,#00` | [SaveTextWindow.asm](../Source/Station/SaveTextWindow.asm) |
| Station | #A438 | #AEBB | `LD A,#00` | [RestoreTextWindow.asm](../Source/Station/RestoreTextWindow.asm) |
| Station | #A43D | #AEC7 | `LD A,#00` | [RestoreTextWindow.asm](../Source/Station/RestoreTextWindow.asm) |
| Station | #A442 | #AEBF | `LD A,#00` | [RestoreTextWindow.asm](../Source/Station/RestoreTextWindow.asm) |
| Station | #A447 | #AECB | `LD A,#00` | [RestoreTextWindow.asm](../Source/Station/RestoreTextWindow.asm) |
| Station | #A44C | #AEB3 | `CP #00` | [RestoreTextWindow.asm](../Source/Station/RestoreTextWindow.asm) |
| Station | #A451 | #AEAB | `CP #00` | [RestoreTextWindow.asm](../Source/Station/RestoreTextWindow.asm) |
| Station | #A456 | #BD26 | `LD A,#00` | [RestoreTextWindow.asm](../Source/Station/RestoreTextWindow.asm) |
| Station | #A4A4 | #9B16 | `LD A,#00` | [BeginScreenUpdate.asm](../Source/Station/BeginScreenUpdate.asm) |
| Station | #A6F3 | #BD26 | `LD A,#00` | [DrawStationCounter.asm](../Source/Station/DrawStationCounter.asm) |
| Station | #A773 | #9A89 | `CALL #9A58` | [HideAllItems.asm](../Source/Station/HideAllItems.asm) |
| Station | #A778 | #9CAA | `LD A,#00` | [HideAllItems.asm](../Source/Station/HideAllItems.asm) |
| Station | #A784 | #9A89 | `CALL #9A58` | [CloseAllItems.asm](../Source/Station/CloseAllItems.asm) |
| Station | #A860 | #6E91 | `LD A,#00` | [QueueTextRow.asm](../Source/Station/QueueTextRow.asm) |
| Station | #A925 | #A999 | `LD A,#00` | [GenerateMarket.asm](../Source/Station/GenerateMarket.asm) |
| Station | #A929 | #A967 | `LD A,#00` | [GenerateMarket.asm](../Source/Station/GenerateMarket.asm) |
| Station | #AA69 | #9A89 | `CALL #9A58` | [HandleMissionGroupAction.asm](../Source/Station/HandleMissionGroupAction.asm) |
| Station | #AD3D | #AED5 | `LD L,B` | [SkipJustifyRow.asm](../Source/Station/SkipJustifyRow.asm) |
| Station | #AD43 | #AED6 | `LD C,B` | [SkipJustifyRow.asm](../Source/Station/SkipJustifyRow.asm) |
| Station | #AD4A | #AD4E | `LD C,#00` | [SkipJustifyRow.asm](../Source/Station/SkipJustifyRow.asm) |
| Station | #AD9C | #AED5 | `LD L,B` | [SkipJustifyRow.asm](../Source/Station/SkipJustifyRow.asm) |
| Station | #ADA2 | #AED6 | `LD C,B` | [SkipJustifyRow.asm](../Source/Station/SkipJustifyRow.asm) |
| Station | #ADD6 | #ADDA | `LD C,#00` | [PrintJustified.asm](../Source/Station/PrintJustified.asm) |
| Station | #AF04 | #AF0A | `JP #0000` | [DrawGlyph.asm](../Source/Station/DrawGlyph.asm) |
| Station | #BF00 | #BF08 | `JR #BF09` | [RegisterItemCells.asm](../Source/Station/RegisterItemCells.asm) |
| Station | #BF51 | #C17C | `LD (HL),D` | [PrepareFrameRaster.asm](../Source/Station/PrepareFrameRaster.asm) |
| Station | #BF56 | #C1BC | `LD (HL),C` | [PrepareFrameRaster.asm](../Source/Station/PrepareFrameRaster.asm) |
| Station | #BF67 | #C17C | `LD (HL),D` | [PrepareFrameRaster.asm](../Source/Station/PrepareFrameRaster.asm) |
| Station | #BF6A | #C17D | `INC L` | [PrepareFrameRaster.asm](../Source/Station/PrepareFrameRaster.asm) |
| Station | #BF83 | #C1BC | `LD (HL),C` | [PrepareFrameRaster.asm](../Source/Station/PrepareFrameRaster.asm) |
| Station | #C052 | #AEBB | `LD A,#00` | [SetupTextWindow.asm](../Source/Station/SetupTextWindow.asm) |
| Station | #C056 | #AEBF | `LD A,#00` | [SetupTextWindow.asm](../Source/Station/SetupTextWindow.asm) |
| Station | #C06D | #AEC7 | `LD A,#00` | [SetupTextWindow.asm](../Source/Station/SetupTextWindow.asm) |
| Station | #C071 | #AECB | `LD A,#00` | [SetupTextWindow.asm](../Source/Station/SetupTextWindow.asm) |
| Station | #C078 | #AEB3 | `CP #00` | [SetupTextWindow.asm](../Source/Station/SetupTextWindow.asm) |
| Station | #C07F | #AEAB | `CP #00` | [SetupTextWindow.asm](../Source/Station/SetupTextWindow.asm) |
| Station | #C09C | #C0CA | `CALL #C1C0` | [DrawBandFrame.asm](../Source/Station/DrawBandFrame.asm) |
| Station | #C0AB | #C17F | `JR #C180` | [DrawBandFrame.asm](../Source/Station/DrawBandFrame.asm) |
| Station | #C24F | #AEBB | `LD A,#00` | [SetupInsetTextWindow.asm](../Source/Station/SetupInsetTextWindow.asm) |
| Station | #C253 | #AEBF | `LD A,#00` | [SetupInsetTextWindow.asm](../Source/Station/SetupInsetTextWindow.asm) |
| Station | #C26C | #AEC7 | `LD A,#00` | [SetupInsetTextWindow.asm](../Source/Station/SetupInsetTextWindow.asm) |
| Station | #C270 | #AECB | `LD A,#00` | [SetupInsetTextWindow.asm](../Source/Station/SetupInsetTextWindow.asm) |
| Station | #C279 | #AEB3 | `CP #00` | [SetupInsetTextWindow.asm](../Source/Station/SetupInsetTextWindow.asm) |
| Station | #C282 | #AEAB | `CP #00` | [SetupInsetTextWindow.asm](../Source/Station/SetupInsetTextWindow.asm) |
| Station | #C2B0 | #BD26 | `LD A,#00` | [DrawCaptionItem.asm](../Source/Station/DrawCaptionItem.asm) |
| Station | #C2CF | #C2F9 | `CALL #BEAE` | [DrawCenteredWithoutOwner.asm](../Source/Station/DrawCenteredWithoutOwner.asm) |
| Station | #C2DA | #C2F9 | `CALL #BEAE` | [DrawCenteredWithoutOwner.asm](../Source/Station/DrawCenteredWithoutOwner.asm) |
| Station | #C2E5 | #BD26 | `LD A,#00` | [DrawCenteredItem.asm](../Source/Station/DrawCenteredItem.asm) |
| Station | #C30C | #BD4F | `JP #BD08` | [DrawCenteredItem.asm](../Source/Station/DrawCenteredItem.asm) |
| Station | #C343 | #BD4F | `JP #BD08` | [CenterItemLine.asm](../Source/Station/CenterItemLine.asm) |
| Station | #C366 | #AEBB | `LD A,#00` | [SetupCenterText.asm](../Source/Station/SetupCenterText.asm) |
| Station | #C36A | #AEBF | `LD A,#00` | [SetupCenterText.asm](../Source/Station/SetupCenterText.asm) |
| Station | #C383 | #AEC7 | `LD A,#00` | [SetupCenterText.asm](../Source/Station/SetupCenterText.asm) |
| Station | #C387 | #AECB | `LD A,#00` | [SetupCenterText.asm](../Source/Station/SetupCenterText.asm) |
| Station | #C390 | #AEB3 | `CP #00` | [SetupCenterText.asm](../Source/Station/SetupCenterText.asm) |
| Station | #C399 | #AEAB | `CP #00` | [SetupCenterText.asm](../Source/Station/SetupCenterText.asm) |
| Station | #C3B2 | #C17F | `JR #C180` | [DrawFrameType.asm](../Source/Station/DrawFrameType.asm) |
| Station | #C440 | #C17F | `JR #C180` | [DrawInsetFrame.asm](../Source/Station/DrawInsetFrame.asm) |
| Station | #C526 | #C5F5 | `LD B,#80` | [XorRectOutline.asm](../Source/Station/XorRectOutline.asm) |
| Station | #C536 | #C5F5 | `LD B,#80` | [XorRectOutline.asm](../Source/Station/XorRectOutline.asm) |
| Station | #C56C | #C570 | `JR #C571` | [XorOutlineRow.asm](../Source/Station/XorOutlineRow.asm) |
| Station | #C643 | #C658 | `JR #C659` | [FillRectangle.asm](../Source/Station/FillRectangle.asm) |
| Station | #C64F | #C656 | `LD A,#00` | [FillRectangle.asm](../Source/Station/FillRectangle.asm) |
| Station | #C731 | #C754 | `JR #C755` | [ClearScrollWindowBody.asm](../Source/Station/ClearScrollWindowBody.asm) |
| Station | #C734 | #C7AE | `JR #C7AF` | [ClearScrollWindowBody.asm](../Source/Station/ClearScrollWindowBody.asm) |
| Station | #C737 | #C80B | `JR #C80C` | [ClearScrollWindowBody.asm](../Source/Station/ClearScrollWindowBody.asm) |
| Station | #C878 | #9A82 | `LD A,#00` | [DropItemDraw.asm](../Source/Station/DropItemDraw.asm) |
| Station | #C887 | #C9BF | `CP #01` | [TrackItemGeometry.asm](../Source/Station/TrackItemGeometry.asm) |
| Station | #C88A | #CADF | `CP #01` | [TrackItemGeometry.asm](../Source/Station/TrackItemGeometry.asm) |
| Station | #C8C3 | #CAAC | `CP #03` | [TrackItemGeometry.asm](../Source/Station/TrackItemGeometry.asm) |
| Station | #C8C6 | #CAB1 | `LD H,#03` | [TrackItemGeometry.asm](../Source/Station/TrackItemGeometry.asm) |
| Station | #C8C9 | #CA77 | `CP #03` | [TrackItemGeometry.asm](../Source/Station/TrackItemGeometry.asm) |
| Station | #C8CC | #CA7C | `LD L,#03` | [TrackItemGeometry.asm](../Source/Station/TrackItemGeometry.asm) |
| Station | #C93D | #C9B1 | `LD BC,#0000` | [TrackItemGeometry.asm](../Source/Station/TrackItemGeometry.asm) |
| Station | #C941 | #C9B4 | `LD DE,#0000` | [TrackItemGeometry.asm](../Source/Station/TrackItemGeometry.asm) |
| Station | #CA05 | #9A82 | `LD A,#00` | [FinishGeometry.asm](../Source/Station/FinishGeometry.asm) |
| Station | #CA2C | #C9B1 | `LD BC,#0000` | [ResizeGeometry.asm](../Source/Station/ResizeGeometry.asm) |
| Station | #CA30 | #C9B4 | `LD DE,#0000` | [ResizeGeometry.asm](../Source/Station/ResizeGeometry.asm) |
| Station | #CBAA | #9A82 | `LD A,#00` | [RestoreItemBounds.asm](../Source/Station/RestoreItemBounds.asm) |
| Station | #CBE5 | #CC17 | `SCF` | [RepaintAndTrack.asm](../Source/Station/RepaintAndTrack.asm) |
| Station | #CBEE | #CC17 | `SCF` | [RepaintAndFlag.asm](../Source/Station/RepaintAndFlag.asm) |
| Station | #CC21 | #CCA4 | `LD HL,#0000` | [ActivateInterfaceCallback.asm](../Source/Station/ActivateInterfaceCallback.asm) |
| Station | #CC31 | #9A82 | `LD A,#00` | [ToggleItemBounds.asm](../Source/Station/ToggleItemBounds.asm) |
| Station | #CC8C | #9E8B | `CALL #9A58` | [ActivateItem.asm](../Source/Station/ActivateItem.asm) |
| Station | #CC94 | #9E78 | `LD A,#00` | [ActivateItem.asm](../Source/Station/ActivateItem.asm) |
| Station | #CC97 | #9E7E | `LD DE,#0000` | [ActivateItem.asm](../Source/Station/ActivateItem.asm) |
| Station | #CCA6 | #9E8B | `CALL #9A58` | [ActivateItem.asm](../Source/Station/ActivateItem.asm) |
| Station | #CCB8 | #C0F2 | `CALL #C1C0` | [SetBandFillMode.asm](../Source/Station/SetBandFillMode.asm) |
| Station | #CCBF | #C13E | `CALL #C1ED` | [SetBandFillMode.asm](../Source/Station/SetBandFillMode.asm) |
| Station | #CCC3 | #C0F8 | `CALL #C1ED` | [SetBandFillMode.asm](../Source/Station/SetBandFillMode.asm) |
| Station | #CCC7 | #C0FF | `CALL #C1C0` | [SetBandFillMode.asm](../Source/Station/SetBandFillMode.asm) |
| Station | #CCCB | #C144 | `CALL #C1C0` | [SetBandFillMode.asm](../Source/Station/SetBandFillMode.asm) |
| Station | #CCCF | #C095 | `LD HL,#C1C0` | [SetBandFillMode.asm](../Source/Station/SetBandFillMode.asm) |
| Station | #CCD7 | #C0FF | `CALL #C1C0` | [ResetBandMode.asm](../Source/Station/ResetBandMode.asm) |
| Station | #CCDB | #C144 | `CALL #C1C0` | [ResetBandMode.asm](../Source/Station/ResetBandMode.asm) |
| Station | #CCDF | #C095 | `LD HL,#C1C0` | [ResetBandMode.asm](../Source/Station/ResetBandMode.asm) |
| Station | #CCE3 | #C0F2 | `CALL #C1C0` | [ResetBandMode.asm](../Source/Station/ResetBandMode.asm) |
| Station | #CCEA | #C13E | `CALL #C1ED` | [ResetBandMode.asm](../Source/Station/ResetBandMode.asm) |
| Station | #CCEE | #C0F8 | `CALL #C1ED` | [ResetBandMode.asm](../Source/Station/ResetBandMode.asm) |
| StationBoot | #400F | #9E78 | `LD A,#00` | [InitializeStation.asm](../Source/StationBoot/InitializeStation.asm) |
| StationBoot | #41B4 | #9CA6 | `LD HL,#F3DE` | [StartStation.asm](../Source/StationBoot/StartStation.asm) |
| StationBoot | #41E6 | #6307 | `LD BC,#02FF` | [StartStation.asm](../Source/StationBoot/StartStation.asm) |
| StationBoot | #41EB | #66CF | `LD D,#00` | [StartStation.asm](../Source/StationBoot/StartStation.asm) |
| StationBoot | #41F0 | #66D1 | `LD A,#00` | [StartStation.asm](../Source/StationBoot/StartStation.asm) |
| StationBoot | #41F5 | #6501 | `LD B,#08` | [StartStation.asm](../Source/StationBoot/StartStation.asm) |
| StationBoot | #41FA | #66CD | `LD E,#01` | [StartStation.asm](../Source/StationBoot/StartStation.asm) |
| StationBoot | #4200 | #6550 | `LD DE,#0000` | [StartStation.asm](../Source/StationBoot/StartStation.asm) |
| StationBoot | #4206 | #64B3 | `LD DE,#0000` | [StartStation.asm](../Source/StationBoot/StartStation.asm) |
| StationBoot | #421A | #6639 | `LD A,#00` | [StartStation.asm](../Source/StationBoot/StartStation.asm) |
| StationBoot | #423B | #65A8 | `LD A,#00` | [StartStation.asm](../Source/StationBoot/StartStation.asm) |
| StationBoot | #423F | #9CAA | `LD A,#00` | [StartStation.asm](../Source/StationBoot/StartStation.asm) |
| StationBoot | #428C | #6304 | `LD DE,#5801` | [StartStation.asm](../Source/StationBoot/StartStation.asm) |
| StationBoot | #42A6 | #9B62 | `CP #00` | [StartStation.asm](../Source/StationBoot/StartStation.asm) |
| StationBoot | #42AC | #6309 | `LD (HL),L` | [StartStation.asm](../Source/StationBoot/StartStation.asm) |
| Text | #C004 | #C01C | `LD SP,#0000` | [RunMarketScript.asm](../Source/Text/RunMarketScript.asm) |
| Text | #C009 | #C028 | `LD A,#00` | [RunMarketScript.asm](../Source/Text/RunMarketScript.asm) |
| Text | #C0EE | #C028 | `LD A,#00` | [QueueTextAndStopAtLine.asm](../Source/Text/QueueTextAndStopAtLine.asm) |
| Text | #C4F4 | #C509 | `LD A,#00` | [CheckThresholdSet30.asm](../Source/Text/CheckThresholdSet30.asm) |
| Text | #C59B | #C509 | `LD A,#00` | [CheckThresholdSet14.asm](../Source/Text/CheckThresholdSet14.asm) |
| Text | #C689 | #C697 | `LD HL,#0000` | [PushCargo7BitWriter.asm](../Source/Text/PushCargo7BitWriter.asm) |
| Text | #C68C | #C69A | `LD A,#00` | [PushCargo7BitWriter.asm](../Source/Text/PushCargo7BitWriter.asm) |
| Text | #C6BF | #C6CD | `LD HL,#0000` | [PushEquipmentQuantityWriter.asm](../Source/Text/PushEquipmentQuantityWriter.asm) |
| Text | #C6C2 | #C6D0 | `LD A,#00` | [PushEquipmentQuantityWriter.asm](../Source/Text/PushEquipmentQuantityWriter.asm) |
| Text | #C7EE | #C804 | `JP #0000` | [ParseFieldSuffix.asm](../Source/Text/ParseFieldSuffix.asm) |
| Text | #C849 | #C856 | `LD B,#00` | [FindDelimitedRecord.asm](../Source/Text/FindDelimitedRecord.asm) |
| Text | #C84D | #C862 | `LD B,#00` | [FindDelimitedRecord.asm](../Source/Text/FindDelimitedRecord.asm) |
| Text | #C874 | #C884 | `LD HL,#0000` | [ComputeWeightedLoad.asm](../Source/Text/ComputeWeightedLoad.asm) |
| Text | #C8B7 | #C8BF | `ADD A,#00` | [ComputeWeightedLoad.asm](../Source/Text/ComputeWeightedLoad.asm) |
| Text | #C8D9 | #C8E1 | `ADD A,#00` | [ComputeWeightedLoad.asm](../Source/Text/ComputeWeightedLoad.asm) |
| ThreeD | #C9AC | #CB38 | `LD B,#00` | [BuildRenderCoefficients.asm](../Source/ThreeD/BuildRenderCoefficients.asm) |
| ThreeD | #C9AF | #CC29 | `LD D,#00` | [BuildRenderCoefficients.asm](../Source/ThreeD/BuildRenderCoefficients.asm) |
| ThreeD | #C9B4 | #CC25 | `LD B,#00` | [BuildRenderCoefficients.asm](../Source/ThreeD/BuildRenderCoefficients.asm) |
| ThreeD | #C9B9 | #CB3C | `LD D,#00` | [BuildRenderCoefficients.asm](../Source/ThreeD/BuildRenderCoefficients.asm) |
| ThreeD | #C9BD | #CD22 | `LD B,#00` | [BuildRenderCoefficients.asm](../Source/ThreeD/BuildRenderCoefficients.asm) |
| ThreeD | #C9C0 | #CB3A | `LD C,#00` | [BuildRenderCoefficients.asm](../Source/ThreeD/BuildRenderCoefficients.asm) |
| ThreeD | #C9C3 | #CC27 | `LD C,#00` | [BuildRenderCoefficients.asm](../Source/ThreeD/BuildRenderCoefficients.asm) |
| ThreeD | #C9C6 | #CD26 | `LD D,#00` | [BuildRenderCoefficients.asm](../Source/ThreeD/BuildRenderCoefficients.asm) |
| ThreeD | #C9CB | #CD24 | `LD C,#00` | [BuildRenderCoefficients.asm](../Source/ThreeD/BuildRenderCoefficients.asm) |
| ThreeD | #C9F0 | #CD22 | `LD B,#00` | [BuildRenderCoefficients.asm](../Source/ThreeD/BuildRenderCoefficients.asm) |
| ThreeD | #CA0A | #CB38 | `LD B,#00` | [BuildRenderCoefficients.asm](../Source/ThreeD/BuildRenderCoefficients.asm) |
| ThreeD | #CA1D | #CC25 | `LD B,#00` | [BuildRenderCoefficients.asm](../Source/ThreeD/BuildRenderCoefficients.asm) |
| ThreeD | #CA55 | #CB3A | `LD C,#00` | [BuildRenderCoefficients.asm](../Source/ThreeD/BuildRenderCoefficients.asm) |
| ThreeD | #CA66 | #CD24 | `LD C,#00` | [BuildRenderCoefficients.asm](../Source/ThreeD/BuildRenderCoefficients.asm) |
| ThreeD | #CA9E | #CC27 | `LD C,#00` | [BuildRenderCoefficients.asm](../Source/ThreeD/BuildRenderCoefficients.asm) |
| ThreeD | #CAD6 | #CB3C | `LD D,#00` | [BuildRenderCoefficients.asm](../Source/ThreeD/BuildRenderCoefficients.asm) |
| ThreeD | #CAE7 | #CD26 | `LD D,#00` | [BuildRenderCoefficients.asm](../Source/ThreeD/BuildRenderCoefficients.asm) |
| ThreeD | #CB1F | #CC29 | `LD D,#00` | [BuildRenderCoefficients.asm](../Source/ThreeD/BuildRenderCoefficients.asm) |
| ThreeD | #CB87 | #D5FC | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CBD4 | #D62F | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CC21 | #D662 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CC77 | #D61E | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CCC7 | #D651 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CD17 | #D684 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CD6E | #D60D | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CDB8 | #D640 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CE02 | #D673 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CE09 | #D60D | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CE0F | #D640 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CE15 | #D673 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CE1C | #D60D | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CE22 | #D640 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CE28 | #D673 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CE3A | #D5FC | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CE40 | #D62F | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CE46 | #D662 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CE4E | #D61E | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CE56 | #D651 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CE5E | #D684 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CE65 | #D5FC | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CE6B | #D62F | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CE71 | #D662 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CE77 | #D61E | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CE7D | #D651 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CE83 | #D684 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CE8C | #D5FC | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CE94 | #D62F | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CE9C | #D662 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CEA2 | #D61E | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CEA8 | #D651 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CEAE | #D684 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CEB7 | #D5FC | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CEBF | #D62F | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CEC7 | #D662 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CECF | #D61E | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CED7 | #D651 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #CEDF | #D684 | `LD A,#00` | [ComposeRenderMatrix.asm](../Source/ThreeD/ComposeRenderMatrix.asm) |
| ThreeD | #D10A | #D129 | `LD SP,#0000` | [ClearWorkBuffer.asm](../Source/ThreeD/ClearWorkBuffer.asm) |
| ThreeD | #D239 | #D244 | `JP #D100` | [PolygonFillRows.asm](../Source/ThreeD/PolygonFillRows.asm) |
| ThreeD | #D284 | #D275 | `LD HL,#0000` | [UpdatePolygonLeftEdge.asm](../Source/ThreeD/UpdatePolygonLeftEdge.asm) |
| ThreeD | #D288 | #D217 | `ADD A,#00` | [UpdatePolygonLeftEdge.asm](../Source/ThreeD/UpdatePolygonLeftEdge.asm) |
| ThreeD | #D290 | #D4C4 | `LD E,#00` | [UpdatePolygonLeftEdge.asm](../Source/ThreeD/UpdatePolygonLeftEdge.asm) |
| ThreeD | #D2DF | #D213 | `SUB #00` | [UpdatePolygonLeftEdge.asm](../Source/ThreeD/UpdatePolygonLeftEdge.asm) |
| ThreeD | #D2FC | #D213 | `SUB #00` | [UpdatePolygonLeftEdge.asm](../Source/ThreeD/UpdatePolygonLeftEdge.asm) |
| ThreeD | #D31C | #D213 | `SUB #00` | [UpdatePolygonLeftEdge.asm](../Source/ThreeD/UpdatePolygonLeftEdge.asm) |
| ThreeD | #D36B | #D213 | `SUB #00` | [UpdatePolygonLeftEdge.asm](../Source/ThreeD/UpdatePolygonLeftEdge.asm) |
| ThreeD | #D38D | #D22A | `CP #00` | [UpdatePolygonLeftEdge.asm](../Source/ThreeD/UpdatePolygonLeftEdge.asm) |
| ThreeD | #D392 | #D22C | `JR NC,#D263` | [UpdatePolygonLeftEdge.asm](../Source/ThreeD/UpdatePolygonLeftEdge.asm) |
| ThreeD | #D399 | #D213 | `SUB #00` | [UpdatePolygonLeftEdge.asm](../Source/ThreeD/UpdatePolygonLeftEdge.asm) |
| ThreeD | #D3C2 | #D3B0 | `LD HL,#0000` | [UpdatePolygonRightEdge.asm](../Source/ThreeD/UpdatePolygonRightEdge.asm) |
| ThreeD | #D3C6 | #D223 | `ADD A,#00` | [UpdatePolygonRightEdge.asm](../Source/ThreeD/UpdatePolygonRightEdge.asm) |
| ThreeD | #D3CF | #D387 | `LD L,#00` | [UpdatePolygonRightEdge.asm](../Source/ThreeD/UpdatePolygonRightEdge.asm) |
| ThreeD | #D41E | #D21F | `SUB #00` | [UpdatePolygonRightEdge.asm](../Source/ThreeD/UpdatePolygonRightEdge.asm) |
| ThreeD | #D43A | #D21F | `SUB #00` | [UpdatePolygonRightEdge.asm](../Source/ThreeD/UpdatePolygonRightEdge.asm) |
| ThreeD | #D459 | #D21F | `SUB #00` | [UpdatePolygonRightEdge.asm](../Source/ThreeD/UpdatePolygonRightEdge.asm) |
| ThreeD | #D4A6 | #D21F | `SUB #00` | [UpdatePolygonRightEdge.asm](../Source/ThreeD/UpdatePolygonRightEdge.asm) |
| ThreeD | #D4D0 | #D22A | `CP #00` | [SelectPolygonRowLimit.asm](../Source/ThreeD/SelectPolygonRowLimit.asm) |
| ThreeD | #D4D5 | #D22C | `JR NC,#D263` | [SelectPolygonRowLimit.asm](../Source/ThreeD/SelectPolygonRowLimit.asm) |
| ThreeD | #D4DF | #D22A | `CP #00` | [SelectPolygonRowLimit.asm](../Source/ThreeD/SelectPolygonRowLimit.asm) |
| ThreeD | #D4E4 | #D22C | `JR NC,#D263` | [SelectPolygonRowLimit.asm](../Source/ThreeD/SelectPolygonRowLimit.asm) |
| ThreeD | #D4EA | #D22A | `CP #00` | [SelectPolygonRowLimit.asm](../Source/ThreeD/SelectPolygonRowLimit.asm) |
| ThreeD | #D4EF | #D22C | `JR NC,#D263` | [SelectPolygonRowLimit.asm](../Source/ThreeD/SelectPolygonRowLimit.asm) |
| ThreeD | #D4F5 | #D21F | `SUB #00` | [SetShortNegativeRightStep.asm](../Source/ThreeD/SetShortNegativeRightStep.asm) |
| ThreeD | #D517 | #D3B7 | `CP #00` | [PreparePolygonFill.asm](../Source/ThreeD/PreparePolygonFill.asm) |
| ThreeD | #D537 | #D4C2 | `LD L,#00` | [PreparePolygonFill.asm](../Source/ThreeD/PreparePolygonFill.asm) |
| ThreeD | #D53B | #D4C4 | `LD E,#00` | [PreparePolygonFill.asm](../Source/ThreeD/PreparePolygonFill.asm) |
| ThreeD | #D53E | #D387 | `LD L,#00` | [PreparePolygonFill.asm](../Source/ThreeD/PreparePolygonFill.asm) |
| ThreeD | #D54C | #D275 | `LD HL,#0000` | [PreparePolygonFill.asm](../Source/ThreeD/PreparePolygonFill.asm) |
| ThreeD | #D55C | #D3B0 | `LD HL,#0000` | [PreparePolygonFill.asm](../Source/ThreeD/PreparePolygonFill.asm) |
| ThreeD | #D56A | #D1FF | `XOR #00` | [PreparePolygonFill.asm](../Source/ThreeD/PreparePolygonFill.asm) |
| ThreeD | #D56D | #D258 | `XOR #00` | [PreparePolygonFill.asm](../Source/ThreeD/PreparePolygonFill.asm) |
| ThreeD | #D5AA | #D264 | `LD SP,#0000` | [PreparePolygonFill.asm](../Source/ThreeD/PreparePolygonFill.asm) |
| ThreeD | #D5BA | #D22A | `CP #00` | [PreparePolygonFill.asm](../Source/ThreeD/PreparePolygonFill.asm) |
| ThreeD | #D5BF | #D22C | `JR NC,#D263` | [PreparePolygonFill.asm](../Source/ThreeD/PreparePolygonFill.asm) |
| ThreeD | #D5D5 | #D699 | `LD SP,#8E00` | [TransformObjectVertices.asm](../Source/ThreeD/TransformObjectVertices.asm) |
| ThreeD | #D5DB | #D7AC | `JR #D7AB` | [TransformObjectVertices.asm](../Source/ThreeD/TransformObjectVertices.asm) |
| ThreeD | #D5DE | #D7C7 | `JR #D7C6` | [TransformObjectVertices.asm](../Source/ThreeD/TransformObjectVertices.asm) |
| ThreeD | #D5E1 | #D9B9 | `JR #D9B8` | [TransformObjectVertices.asm](../Source/ThreeD/TransformObjectVertices.asm) |
| ThreeD | #D609 | #D69D | `LD BC,#0000` | [PrepareRenderVertexProducts.asm](../Source/ThreeD/PrepareRenderVertexProducts.asm) |
| ThreeD | #D61A | #D6A0 | `LD DE,#0000` | [PrepareRenderVertexProducts.asm](../Source/ThreeD/PrepareRenderVertexProducts.asm) |
| ThreeD | #D62B | #D6A3 | `LD HL,#0000` | [PrepareRenderVertexProducts.asm](../Source/ThreeD/PrepareRenderVertexProducts.asm) |
| ThreeD | #D63C | #D69C | `LD BC,#0000` | [PrepareRenderVertexProducts.asm](../Source/ThreeD/PrepareRenderVertexProducts.asm) |
| ThreeD | #D64D | #D69F | `LD DE,#0000` | [PrepareRenderVertexProducts.asm](../Source/ThreeD/PrepareRenderVertexProducts.asm) |
| ThreeD | #D65E | #D6A2 | `LD HL,#0000` | [PrepareRenderVertexProducts.asm](../Source/ThreeD/PrepareRenderVertexProducts.asm) |
| ThreeD | #D66F | #D6E2 | `LD DE,#0000` | [PrepareRenderVertexProducts.asm](../Source/ThreeD/PrepareRenderVertexProducts.asm) |
| ThreeD | #D680 | #D6E1 | `LD DE,#0000` | [PrepareRenderVertexProducts.asm](../Source/ThreeD/PrepareRenderVertexProducts.asm) |
| ThreeD | #D691 | #D6DF | `LD A,#00` | [PrepareRenderVertexProducts.asm](../Source/ThreeD/PrepareRenderVertexProducts.asm) |
| ThreeD | #D694 | #D79D | `LD SP,#0000` | [ProjectRenderVertexGroup.asm](../Source/ThreeD/ProjectRenderVertexGroup.asm) |
| ThreeD | #D6A6 | #D706 | `LD DE,#0000` | [ProjectRenderVertexGroup.asm](../Source/ThreeD/ProjectRenderVertexGroup.asm) |
| ThreeD | #D6B4 | #D73A | `LD DE,#0000` | [ProjectRenderVertexGroup.asm](../Source/ThreeD/ProjectRenderVertexGroup.asm) |
| ThreeD | #D6BA | #D747 | `LD DE,#0000` | [ProjectRenderVertexGroup.asm](../Source/ThreeD/ProjectRenderVertexGroup.asm) |
| ThreeD | #D6BE | #D756 | `LD DE,#0000` | [ProjectRenderVertexGroup.asm](../Source/ThreeD/ProjectRenderVertexGroup.asm) |
| ThreeD | #D6C9 | #D77B | `LD DE,#0000` | [ProjectRenderVertexGroup.asm](../Source/ThreeD/ProjectRenderVertexGroup.asm) |
| ThreeD | #D6CD | #D788 | `LD DE,#0000` | [ProjectRenderVertexGroup.asm](../Source/ThreeD/ProjectRenderVertexGroup.asm) |
| ThreeD | #D6D3 | #D761 | `LD DE,#0000` | [ProjectRenderVertexGroup.asm](../Source/ThreeD/ProjectRenderVertexGroup.asm) |
| ThreeD | #D6D9 | #D76E | `LD DE,#0000` | [ProjectRenderVertexGroup.asm](../Source/ThreeD/ProjectRenderVertexGroup.asm) |
| ThreeD | #D6F6 | #D77E | `LD A,#00` | [ProjectRenderVertexGroup.asm](../Source/ThreeD/ProjectRenderVertexGroup.asm) |
| ThreeD | #D6FA | #D78B | `LD A,#00` | [ProjectRenderVertexGroup.asm](../Source/ThreeD/ProjectRenderVertexGroup.asm) |
| ThreeD | #D6FE | #D764 | `LD A,#00` | [ProjectRenderVertexGroup.asm](../Source/ThreeD/ProjectRenderVertexGroup.asm) |
| ThreeD | #D702 | #D771 | `LD A,#00` | [ProjectRenderVertexGroup.asm](../Source/ThreeD/ProjectRenderVertexGroup.asm) |
| ThreeD | #D799 | #D699 | `LD SP,#8E00` | [ProjectRenderVertexGroup.asm](../Source/ThreeD/ProjectRenderVertexGroup.asm) |
| ThreeD | #D7D0 | #D9C3 | `LD DE,#0000` | [ProjectRenderVertex.asm](../Source/ThreeD/ProjectRenderVertex.asm) |
| ThreeD | #DBE2 | #D560 | `LD A,#00` | [RenderClippedRecords.asm](../Source/ThreeD/RenderClippedRecords.asm) |
| ThreeD | #DC52 | #DE0F | `ADD A,#00` | [RenderClippedRecords.asm](../Source/ThreeD/RenderClippedRecords.asm) |
| ThreeD | #DD3E | #D560 | `LD A,#00` | [RenderInsideRecords.asm](../Source/ThreeD/RenderInsideRecords.asm) |
| ThreeD | #DDA0 | #DE0F | `ADD A,#00` | [RenderInsideRecords.asm](../Source/ThreeD/RenderInsideRecords.asm) |
| ThreeD | #DDFC | #DEED | `LD SP,#0000` | [DrawLinearLine.asm](../Source/ThreeD/DrawLinearLine.asm) |
| ThreeD | #DE35 | #DE3F | `NOP` | [DrawLinearLine.asm](../Source/ThreeD/DrawLinearLine.asm) |
| ThreeD | #DE3B | #DE42 | `JR C,#DE4F` | [DrawLinearLine.asm](../Source/ThreeD/DrawLinearLine.asm) |
| ThreeD | #DE68 | #DE72 | `NOP` | [DrawLinearLine.asm](../Source/ThreeD/DrawLinearLine.asm) |
| ThreeD | #DE6E | #DE7C | `JR C,#DE84` | [DrawLinearLine.asm](../Source/ThreeD/DrawLinearLine.asm) |
| ThreeD | #DE99 | #DEA3 | `NOP` | [DrawLinearLine.asm](../Source/ThreeD/DrawLinearLine.asm) |
| ThreeD | #DE9F | #DEA6 | `JR C,#DEB3` | [DrawLinearLine.asm](../Source/ThreeD/DrawLinearLine.asm) |
| ThreeD | #DECC | #DED6 | `NOP` | [DrawLinearLine.asm](../Source/ThreeD/DrawLinearLine.asm) |
| ThreeD | #DED2 | #DEE0 | `JR C,#DEE8` | [DrawLinearLine.asm](../Source/ThreeD/DrawLinearLine.asm) |
| ThreeD | #DFCF | #DFE4 | `LD SP,#0000` | [CheckFaceOrientation.asm](../Source/ThreeD/CheckFaceOrientation.asm) |
| Voxel | #E50A | #E7AF | `LD HL,#0000` | [RotateBasisVectors.asm](../Source/Voxel/RotateBasisVectors.asm) |
| Voxel | #E510 | #E801 | `LD HL,#0000` | [RotateBasisVectors.asm](../Source/Voxel/RotateBasisVectors.asm) |
| Voxel | #E516 | #E853 | `LD HL,#0000` | [RotateBasisVectors.asm](../Source/Voxel/RotateBasisVectors.asm) |
| Voxel | #E51C | #E67B | `LD HL,#0000` | [RotateBasisVectors.asm](../Source/Voxel/RotateBasisVectors.asm) |
| Voxel | #E522 | #E6CD | `LD HL,#0000` | [RotateBasisVectors.asm](../Source/Voxel/RotateBasisVectors.asm) |
| Voxel | #E528 | #E71F | `LD HL,#0000` | [RotateBasisVectors.asm](../Source/Voxel/RotateBasisVectors.asm) |
| Voxel | #E566 | #E7AF | `LD HL,#0000` | [RotateBasisVectors.asm](../Source/Voxel/RotateBasisVectors.asm) |
| Voxel | #E58F | #E67B | `LD HL,#0000` | [RotateBasisVectors.asm](../Source/Voxel/RotateBasisVectors.asm) |
| Voxel | #E5B8 | #E801 | `LD HL,#0000` | [RotateBasisVectors.asm](../Source/Voxel/RotateBasisVectors.asm) |
| Voxel | #E5E1 | #E6CD | `LD HL,#0000` | [RotateBasisVectors.asm](../Source/Voxel/RotateBasisVectors.asm) |
| Voxel | #E60A | #E853 | `LD HL,#0000` | [RotateBasisVectors.asm](../Source/Voxel/RotateBasisVectors.asm) |
| Voxel | #E633 | #E71F | `LD HL,#0000` | [RotateBasisVectors.asm](../Source/Voxel/RotateBasisVectors.asm) |
| Voxel | #E640 | #E7BA | `LD HL,#0000` | [RotateBasisVectors.asm](../Source/Voxel/RotateBasisVectors.asm) |
| Voxel | #E646 | #E80C | `LD HL,#0000` | [RotateBasisVectors.asm](../Source/Voxel/RotateBasisVectors.asm) |
| Voxel | #E64C | #E85E | `LD HL,#0000` | [RotateBasisVectors.asm](../Source/Voxel/RotateBasisVectors.asm) |
| Voxel | #E6C5 | #E7BA | `LD HL,#0000` | [RotateBasisVectors.asm](../Source/Voxel/RotateBasisVectors.asm) |
| Voxel | #E717 | #E80C | `LD HL,#0000` | [RotateBasisVectors.asm](../Source/Voxel/RotateBasisVectors.asm) |
| Voxel | #E769 | #E85E | `LD HL,#0000` | [RotateBasisVectors.asm](../Source/Voxel/RotateBasisVectors.asm) |
| Voxel | #E8C1 | #E913 | `LD A,#00` | [SignedSeededProduct.asm](../Source/Voxel/SignedSeededProduct.asm) |
| Voxel | #EC06 | #EC5A | `LD (IY+#06),#00` | [CreateSmallEffect.asm](../Source/Voxel/CreateSmallEffect.asm) |
| Voxel | #EC0B | #EC7D | `LD (IY+#11),#00` | [CreateSmallEffect.asm](../Source/Voxel/CreateSmallEffect.asm) |
| Voxel | #EC10 | #EC79 | `LD (IY+#10),#00` | [ConfigureSmallEffect.asm](../Source/Voxel/ConfigureSmallEffect.asm) |
| Voxel | #EC15 | #EC6C | `LD A,#00` | [ConfigureSmallEffect.asm](../Source/Voxel/ConfigureSmallEffect.asm) |
| Voxel | #EC21 | #EC5A | `LD (IY+#06),#00` | [CreateLargeEffect.asm](../Source/Voxel/CreateLargeEffect.asm) |
| Voxel | #EC26 | #EC7D | `LD (IY+#11),#00` | [CreateLargeEffect.asm](../Source/Voxel/CreateLargeEffect.asm) |
| Voxel | #EC2B | #EC79 | `LD (IY+#10),#00` | [CreateLargeEffect.asm](../Source/Voxel/CreateLargeEffect.asm) |
| Voxel | #EC30 | #EC6C | `LD A,#00` | [CreateLargeEffect.asm](../Source/Voxel/CreateLargeEffect.asm) |
| Voxel | #EC86 | #ED7E | `LD A,#00` | [ClipSprite.asm](../Source/Voxel/ClipSprite.asm) |
| Voxel | #EC89 | #EC9D | `LD HL,#0000` | [ClipSprite.asm](../Source/Voxel/ClipSprite.asm) |
| Voxel | #EC8C | #ECD2 | `LD HL,#0000` | [ClipSprite.asm](../Source/Voxel/ClipSprite.asm) |
| Voxel | #ECB3 | #ED7E | `LD A,#00` | [ClipSprite.asm](../Source/Voxel/ClipSprite.asm) |
| Voxel | #ED23 | #EE17 | `LD A,#00` | [ClipSprite.asm](../Source/Voxel/ClipSprite.asm) |
| Voxel | #ED30 | #EE4A | `JR NC,#EE53` | [ClipSprite.asm](../Source/Voxel/ClipSprite.asm) |
| Voxel | #EDD3 | #F92A | `LD SP,#0000` | [ClipSprite.asm](../Source/Voxel/ClipSprite.asm) |
| Voxel | #EDD7 | #F910 | `ADD A,#00` | [ClipSprite.asm](../Source/Voxel/ClipSprite.asm) |
| Voxel | #EE13 | #F918 | `ADC A,#00` | [ClipSprite.asm](../Source/Voxel/ClipSprite.asm) |
| Voxel | #EE27 | #F8B5 | `AND #0F` | [ClipSprite.asm](../Source/Voxel/ClipSprite.asm) |
| Voxel | #EE2A | #F8DB | `AND #0F` | [ClipSprite.asm](../Source/Voxel/ClipSprite.asm) |
| Voxel | #EE47 | #F921 | `LD HL,#0000` | [ClipSprite.asm](../Source/Voxel/ClipSprite.asm) |
| Voxel | #EE53 | #EE78 | `JP #0000` | [ClipSprite.asm](../Source/Voxel/ClipSprite.asm) |
| Voxel | #EE67 | #F905 | `SET 5,C` | [ClipSprite.asm](../Source/Voxel/ClipSprite.asm) |
| Voxel | #EE6B | #F907 | `LD H,#00` | [ClipSprite.asm](../Source/Voxel/ClipSprite.asm) |
| Voxel | #FA3E | #F9FA | `JR #F9F9` | [DrawProjectedEffect.asm](../Source/Voxel/DrawProjectedEffect.asm) |
| Voxel | #FA41 | #FA1D | `JR #FA1C` | [DrawProjectedEffect.asm](../Source/Voxel/DrawProjectedEffect.asm) |
| Voxel | #FA4A | #FA67 | `LD HL,#0000` | [DrawProjectedEffect.asm](../Source/Voxel/DrawProjectedEffect.asm) |
| Voxel | #FA4D | #FA6D | `LD BC,#0000` | [DrawProjectedEffect.asm](../Source/Voxel/DrawProjectedEffect.asm) |
| Voxel | #FA51 | #FA6A | `LD DE,#0000` | [DrawProjectedEffect.asm](../Source/Voxel/DrawProjectedEffect.asm) |
| Controls | #DE88 | #7B97 | `CP #0A` | [BuildParameterTables.asm](../Source/Controls/BuildParameterTables.asm) |
| Controls | #DE93 | #7B9D | `CP #43` | [BuildParameterTables.asm](../Source/Controls/BuildParameterTables.asm) |
| Controls | #DE93 | #7BA3 | `CP #50` | [BuildParameterTables.asm](../Source/Controls/BuildParameterTables.asm) |
| Controls | #DE93 | #7BA9 | `CP #50` | [BuildParameterTables.asm](../Source/Controls/BuildParameterTables.asm) |
| Controls | #DE93 | #7BAF | `CP #5A` | [BuildParameterTables.asm](../Source/Controls/BuildParameterTables.asm) |
| Controls | #DE93 | #7BB5 | `CP #5E` | [BuildParameterTables.asm](../Source/Controls/BuildParameterTables.asm) |
| Controls | #DE93 | #7BBB | `CP #63` | [BuildParameterTables.asm](../Source/Controls/BuildParameterTables.asm) |
| Controls | #DE93 | #7BC1 | `CP #6B` | [BuildParameterTables.asm](../Source/Controls/BuildParameterTables.asm) |
| Controls | #DE93 | #7BC7 | `CP #70` | [BuildParameterTables.asm](../Source/Controls/BuildParameterTables.asm) |
| Station | #7E4A | #E146 | `LD A,#00` | [ResetShipPanelSelection.asm](../Source/Station/ResetShipPanelSelection.asm) |

Записи 4267, 426A и DAE0 совпадают с адресами операндов старой копии CONTROL. Физические цели в таблице указывают на дисковые байты этой условной копии. Для 4267 и 426A подтверждена штатная запись по адресам, но в проверенных профилях в RAM там нет опкодов старого загрузчика. Запись DE07 меняет опкод планировщика ACTION, а писатели 79A8 и 79B4 меняют только соседний байт 7B61. [Старая копия](ControlsLegacyLoadChain.md), [исполнение опкодов](ActionSpawnSchedule.md).

Запись DE1D из банка 1 меняет операнд 688B общего ядра ACTION в фиксированном банке 5. Исходные байты целевой команды находятся в ACTION по смещению 0AC7, операнд по 0AC8, после переноса ядра. Цель находится в [UpdateBodyMotion.asm](../Source/Action/UpdateBodyMotion.asm), числовой индекс и проверка цепочки описаны в [ControlsParameterTables](ControlsParameterTables.md).

[ApplyParameterSet](ActionApplyParameters.md) записывает 15 целевых байтов, все они являются доказанными непосредственными операндами. В реестре уточнены физические банки и файловые смещения целей. Поле 01 читается без записи, поле 06 изменяет два операнда. Порядок выбора банка и аппаратная блокировка описаны в [ActionParameterActivation](ActionParameterActivation.md).

[UpdateGlyphIndicators](ControlsGlyphIndicators.md) записывает входной SP в операнд E089 команды LD SP,nn по E088 банка 1. Во время очистки SP направляется в пиксели, затем сохранённый операнд действительно восстанавливает рамку. Проверка охватывает записи операнда, 64 байта очистки и временные возвраты CALL.

## Между загрузчиком и кодом станции

В [16 профилях запуска](StationBootstrap.md#записи-загрузчика-в-операнды-станции)
проверены 12 межмодульных записей в 15 байтов. Шесть диапазонов
уже имели других писателей, добавились шесть новых диапазонов и семь
разных байтов. У всех 12 писателей источник лежит в копии загрузчика
по #4000. В диапазоне #6322..#7F8B нужен адрес уже перенесённого ядра.
Верхние 16 Кбайт в этот набор не входят.

## Запись слова на границе команд

В основной таблице показана команда, в которую попадает **первый** байт.
У 18 записей по 14 адресам второй байт попадает в следующую инструкцию.
Здесь исходные байты даны в порядке возрастания адресов.

| Приёмник | Адрес | До записи | Что меняется |
| --- | --- | --- | --- |
| [Смена вида](../Source/Action/UpdateMotionFromControls.asm) | #6E75, #6E88, #6E9B | 00 00 | [Два варианта](../Source/Action/ToggleViewDirection.asm) каждой пары выбирают NOP NOP или ED 44, то есть NEG |
| [Коэффициенты матрицы](../Source/Action/ComposeRenderMatrix.asm) | #CB54, #CB8B, #CB6F, #CBD8, #CBBC, #CBEE | 00 CB | [Обмен](../Source/Action/SwapCodePatchWords.asm) захватывает операнд LD A,n и префикс SRA A. Оба слова содержат CB, поэтому при обмене исходных пар сдвиг сохраняется |
| [Граница заливки](../Source/Controls/PrepareInteriorSpan.asm) | #D600 | 00 30 | Запись #3880 выбирает CP #80 и JR C, запись #308C даёт CP #8C и JR NC. Смещение перехода по #D602 сохраняется |
| [Чередование строк](../Source/Intro/ScatterTextureToScreen.asm) | #6839 | 00 00 | По #67FF второй NOP может стать INC D |
| [Рисование знака](../Source/Station/DrawGlyph.asm) | #AED6 | 48 26 | [Пропуск строки](../Source/Station/SkipJustifyRow.asm) дописывает адрес JP с началом по #AED5, затем возвращает LD C,B и код LD H,n |
| [Левая граница](../Source/Station/DrawSpanRow.asm) | #C17C | 72 2C | По #BF51 восстанавливаются запись D и шаг L. При уходе за левый край #BF67 и #BF6A по одному заменяют их на NOP |
| [Загрузчик](../Source/StationBoot/RelocateBootstrap.asm) | #6309 | 75 ED | LD (HL),L и префикс LDIR после их исполнения занимают два байта указателя SecondaryPointState.Cursor |

В последней строке [StartStation](../Source/StationBoot/StartStation.asm)
исполняется из копии в банке 5. До #9A59 [модель с ROM](../Tools/Disasm/Research/CheckStationRelayOrigin.py)
зафиксировала одну выборку #75 по #6309 и 767 выборок #ED по #630A
при очистке атрибутов. После этого #42AC записал #3D и #99. Байты
#6309..#630B стали 3D 99 B0. Повторной выборки прежней команды до
указанной границы нет. [События переноса](../Tools/Disasm/Reports/StationRelayOriginVerification.json).

[Статическая сверка](../Tools/Disasm/VerifySources.py) берёт из реестра
смещение команды внутри конкретного файла. Для 1 626 прямых записей
проверены именованный адрес, ширина регистра и байты назначения в команде.
Для 13 связей через HL проверены инструкции и перечни известных целей.
У каждой записи на границе дополнительно сверены следующий адрес, банк
и два исходных байта. [Итог](../Tools/Disasm/Reports/SourceVerification.json)
включает 955 физических диапазонов и 1 218 разных байтов. Повторные
записи по одним адресам учитываются один раз в числе байтов. Полнота
списка косвенных обращений и выполнение всех записей в игре этим не доказаны.

## Изменяемые переходы проекции ACTION

Записи #D5DB, #D5DE и #D5E1 обновляют смещения JR в банке 0. В подготовленных
кадрах чтение модели по нечётному индексу позволяет попасть на
[второй байт SLL L](ActionArchivedFileEnd.md#уменьшение-байтов-через-второй-байт-sll-l)
либо на [RET с рабочим SP](ActionArchivedFileEnd.md#переход-через-стек-вершин).
Опкоды переходов остаются #18. Сами три последовательности CB 35 и RET
не изменяются. У них появляются дополнительные пути входа.

## Полные слова обмена AD1D

[SwapCodePatchWords](../Source/Action/SwapCodePatchWords.asm) содержит шесть двухбайтовых записей, AD24→CB54, AD27→CB8B, AD32→CB6F, AD35→CBD8, AD40→CBBC, AD43→CBEE. Каждая изменяет операнд LD A,n и следующий префикс CB. [Границы и проверка](ActionPatchSwap.md) описывают оба байта каждого слова, замена на обмен только операндов не выполняется.

## Сохранение компонентов и SP в ACEA

[TransformVectorTransposed](../Source/Action/TransformVectorTransposed.asm) записывает входные слова, ACEE→AF48, ACF1→AF56, ACF5→AF69, и настоящий SP, ACFC→AD08. Все записи двухбайтовые, относятся к существующим операндам. [Рамка и продолжение](ActionVectorWrapper.md) описаны отдельно.

## Параметр записи и звук в 60AE

[CreateMissileForTarget](../Source/Action/CreateMissileForTarget.asm) записывает слово потока канала A, 60BB→ECA9 в банке 0, и байт параметра, 60E8→612E. Последний является непосредственным байтом LD (IY+EffectReserve),n. [Три пути и банковый контекст](ActionMissileCreation.md) описаны отдельно.

## Общий хвост запуска ракет

[CompleteMissileLaunch](../Source/Action/CompleteMissileLaunch.asm) записывает слово потока AY-канала A, 7060→ECA9 в банке 0. При потерянной цели CreateMissileForTarget повторяет ту же запись. [Порядок и отказы](ActionMissileRequests.md) описаны отдельно.

## ReverseScaledVector

[ReverseScaledVector](../Source/Action/ReverseScaledVector.asm) обновляет существующие операнды в фиксированном банке 5 и банке 0 ACTION.

- 6EE0→6EAD, один байт допуска StepNearZeroWord, инструкция по 6EAC.
- 6EED→E5B3, слово Component0, инструкция по E5B2.
- 6EFA→E5ED, слово Component2, инструкция по E5EC.
- 6F07→E5D2, слово Component1, инструкция по E5D1.

[Алгоритм, порядок записей и ограничения](ActionVectorReverse.md) описаны отдельно. SpeedWord по A78F является обычным состоянием, не изменяемым кодом.

## Код запрета близкой записи

Операнд E507 принадлежит [DispatchCloseRecord](../Source/Action/DispatchCloseRecord.asm). Установлены писатели.

- [A89F](../Source/Action/UpdateFrame.asm)→E507, один байт.
- [E54D](../Source/Action/ReverseCloseRecordState.asm)→E507, один байт.

[Уменьшение кода и различия входов](ActionCloseRecord.md) описаны отдельно.

## Писатели сопровождения и назначения цели

[FollowProjectedTarget](ActionAimFollow.md) записывает CompanionMask по E3C2, снимает Request по E3CC и дважды выбирает CursorA по E3D2 и E3ED. Все четыре писателя зарегистрированы с исходными размерами операндов, новые области RAM не выделяются. AbsoluteX и AbsoluteY остаются изменяемыми операндами LD BC,nn и LD DE,nn, которые заполняет PrepareProjectedBounds.

## Сохранение стеков чтения очереди

[ReadRenderQueue](ActionRenderQueueControl.md) использует SavedEntrySP по E4A7, записанный прологом UnknownE020, и SavedNodeSP по E4D6, который обновляет LoadNode по E4B2. Оба поля являются исходными двухбайтовыми операндами LD SP,nn. LoadNode сохраняет слово указателя узла на CPU-стеке, затем восстанавливает именно адрес этого слова перед CALL UpdateAyEffects. Изменяемые операнды и банковый контекст не являются новой выделенной памятью.

## Уточнение банковых записей кадра

[Блок A981..AA89](ActionBank4Writes.md) пишет OBJECT3D в банке 4, код ACTION банка 0 по совпадающим адресам не изменяется. 41 ошибочных связей исключены из таблицы инструкций, все 80 фактических записей сохранены в [отдельном банковом реестре](../Tools/Disasm/Reports/ActionBank4DataWrites.json).

## Девять коэффициентов ACTION

[BuildRenderCoefficients](ActionRenderCoefficients.md) имеет 18 прямых писателей девяти раздельных байтов Coeff11..Coeff33. Писатель и цель находятся в банке 0, записи OBJECT3D банка 4 по совпадающим адресам выделены в отдельный реестр. Новая непрерывная область матрицы не создаётся.

## Выходные коэффициенты композиции ACTION

[ComposeRenderMatrix](ActionRenderMatrix.md) содержит 39 прямых писателей девяти исходных операндов LD A,n банка 0. Целевые инструкции остаются в неразобранном диапазоне, их границы подтверждены линейным продолжением от непосредственного CALL D5C9. Назначение всей следующей процедуры этим не считается доказанным.

| Цель | Писатели банка 0 |
|---|---|
| D5FC | CB87, CE3A, CE65, CE8C, CEB7 |
| D60D | CD6E, CE09, CE1C |
| D61E | CC77, CE4E, CE77, CEA2, CECF |
| D62F | CBD4, CE40, CE6B, CE94, CEBF |
| D640 | CDB8, CE0F, CE22 |
| D651 | CCC7, CE56, CE7D, CEA8, CED7 |
| D662 | CC21, CE46, CE71, CE9C, CEC7 |
| D673 | CE02, CE15, CE28 |
| D684 | CD17, CE5E, CE83, CEAE, CEDF |

## ProjectRenderVertex

[ProjectRenderVertex](../Source/Action/ProjectRenderVertex.asm) обновляет следующие существующие операнды в контексте своего договора.

- D7D0→D9C3, 2 байт, инструкция по D9C2.

[Алгоритм и ограничения](./ActionPerspective.md) описаны отдельно.

## ProjectRenderVertexGroup

[ProjectRenderVertexGroup](../Source/Action/ProjectRenderVertexGroup.asm) обновляет следующие существующие операнды в контексте своего договора.

- D694→D79D, 2 байт, инструкция по D79C.
- D6A6→D706, 2 байт, инструкция по D705.
- D6B4→D73A, 2 байт, инструкция по D739.
- D6BA→D747, 2 байт, инструкция по D746.
- D6BE→D756, 2 байт, инструкция по D755.
- D6C9→D77B, 2 байт, инструкция по D77A.
- D6CD→D788, 2 байт, инструкция по D787.
- D6D3→D761, 2 байт, инструкция по D760.
- D6D9→D76E, 2 байт, инструкция по D76D.
- D6F6→D77E, 1 байт, инструкция по D77D.
- D6FA→D78B, 1 байт, инструкция по D78A.
- D6FE→D764, 1 байт, инструкция по D763.
- D702→D771, 1 байт, инструкция по D770.
- D799→D699, 1 байт, инструкция по D698.

[Алгоритм и ограничения](./ActionVertexGroup.md) описаны отдельно.

## PrepareRenderVertexProducts

[PrepareRenderVertexProducts](../Source/Action/PrepareRenderVertexProducts.asm) обновляет следующие существующие операнды в контексте своего договора.

- D609→D69D, 1 байт, инструкция по D69B.
- D61A→D6A0, 1 байт, инструкция по D69E.
- D62B→D6A3, 1 байт, инструкция по D6A1.
- D63C→D69C, 1 байт, инструкция по D69B.
- D64D→D69F, 1 байт, инструкция по D69E.
- D65E→D6A2, 1 байт, инструкция по D6A1.
- D66F→D6E2, 1 байт, инструкция по D6E0.
- D680→D6E1, 1 байт, инструкция по D6E0.
- D691→D6DF, 1 байт, инструкция по D6DE.

[Алгоритм и ограничения](./ActionVertexProducts.md) описаны отдельно.

## TransformObjectVertices

[TransformObjectVertices](../Source/Action/TransformObjectVertices.asm) обновляет следующие существующие операнды в контексте своего договора.

- D5D5→D699, 1 байт, инструкция по D698.

[Алгоритм и ограничения](./ActionObjectVertices.md) описаны отдельно.

## CheckFaceOrientation

[CheckFaceOrientation](../Source/Action/CheckFaceOrientation.asm) обновляет следующие существующие операнды в контексте своего договора.

- DFCF→DFE4, 2 байт, инструкция по DFE3.

[Алгоритм и ограничения](./ActionFaceOrientation.md) описаны отдельно.

## DrawLinearLine

[DrawLinearLine](../Source/Action/DrawLinearLine.asm) обновляет следующие существующие операнды в контексте своего договора.

- DDFC→DEED, 2 байт, инструкция по DEEC.

[Алгоритм и ограничения](./ActionLineRaster.md) описаны отдельно.

## Opcode четырёх ядер DrawLinearLine

[Растеризатор](ActionLineRaster.md) пишет первые байты инструкций, не только операнды. Контекст всех записей ACTION банка 0.

| Писатель | Цель | Исполняемые значения |
| --- | --- | --- |
| DE35 | DE3F | A1 AND C, B1 OR C, A9 XOR C |
| DE3B | DE42 | 30 JR NC, 38 JR C |
| DE68 | DE72 | A1 AND C, B1 OR C, A9 XOR C |
| DE6E | DE7C | 30 JR NC, 38 JR C |
| DE99 | DEA3 | A1 AND C, B1 OR C, A9 XOR C |
| DE9F | DEA6 | 30 JR NC, 38 JR C |
| DECC | DED6 | A1 AND C, B1 OR C, A9 XOR C |
| DED2 | DEE0 | 30 JR NC, 38 JR C |

Исходные NOP и исходные JR C сохраняются в собираемом образе. SavedSP по DEED записывает DDFC. Показатель MaskOffset по DE0F подготавливает вызывающий код, это отдельная запись вне растеризатора.

## Подготовители режима линии ACTION

Писатели DC52 и DDA0 банка 0 сохраняют 10 либо 18 в операнде DE0F инструкции ADD A,nn по DE0E. DC4E и DD9C обновляют рабочие байты PixelOpcode/BranchOpcode по 8D4E/8D4F. Поле заголовка 5..4 выбирает AND, OR либо XOR, значения 10 и 11 оба дают XOR. [Договоры подготовителей](ActionLineRaster.md) проверены на всех 256 заголовках и счётчиках 2..15. Родительские процедуры пока остаются в неразобранном бинарном диапазоне, этот статус в реестре писателей сохранён.

## PreparePolygonFill

[PreparePolygonFill](../Source/Action/PreparePolygonFill.asm) обновляет следующие существующие операнды в контексте своего договора.

- D517→D3B7, 1 байт, инструкция по D3B6.
- D537→D4C2, 1 байт, инструкция по D4C1.
- D53B→D4C4, 1 байт, инструкция по D4C3.
- D53E→D387, 1 байт, инструкция по D386.
- D54C→D275, 2 байт, инструкция по D274.
- D55C→D3B0, 2 байт, инструкция по D3AF.
- D56A→D1FF, 1 байт, инструкция по D1FE.
- D56D→D258, 1 байт, инструкция по D257.
- D5AA→D264, 2 байт, инструкция по D263.
- D5BA→D22A, 1 байт, инструкция по D229.
- D5BF→D22C, 1 байт, инструкция по D22B.

[Алгоритм и ограничения](./ActionPolygonPreparation.md) описаны отдельно.

## SelectPolygonRowLimit

[SelectPolygonRowLimit](../Source/Action/SelectPolygonRowLimit.asm) обновляет следующие существующие операнды в контексте своего договора.

- D4D0→D22A, 1 байт, инструкция по D229.
- D4D5→D22C, 1 байт, инструкция по D22B.
- D4DF→D22A, 1 байт, инструкция по D229.
- D4E4→D22C, 1 байт, инструкция по D22B.
- D4EA→D22A, 1 байт, инструкция по D229.
- D4EF→D22C, 1 байт, инструкция по D22B.

[Алгоритм и ограничения](./ActionPolygonRowSelection.md) описаны отдельно.

## UpdatePolygonLeftEdge

[UpdatePolygonLeftEdge](../Source/Action/UpdatePolygonLeftEdge.asm) обновляет следующие существующие операнды в контексте своего договора.

- D284→D275, 2 байт, инструкция по D274.
- D288→D217, 1 байт, инструкция по D216.
- D290→D4C4, 1 байт, инструкция по D4C3.
- D2DF→D213, 1 байт, инструкция по D212.
- D2FC→D213, 1 байт, инструкция по D212.
- D31C→D213, 1 байт, инструкция по D212.
- D36B→D213, 1 байт, инструкция по D212.
- D399→D213, 1 байт, инструкция по D212.
- D38D→D22A, 1 байт, инструкция по D229.
- D392→D22C, 1 байт, инструкция по D22B.

[Алгоритм и ограничения](./ActionPolygonLeftEdge.md) описаны отдельно.

## SetShortNegativeRightStep

[SetShortNegativeRightStep](../Source/Action/SetShortNegativeRightStep.asm) обновляет следующие существующие операнды в контексте своего договора.

- D4F5→D21F, 1 байт, инструкция по D21E.

[Алгоритм и ограничения](./ActionPolygonRightShortStep.md) описаны отдельно.

## UpdatePolygonRightEdge

[UpdatePolygonRightEdge](../Source/Action/UpdatePolygonRightEdge.asm) обновляет следующие существующие операнды в контексте своего договора.

- D3C2→D3B0, 2 байт, инструкция по D3AF.
- D3C6→D223, 1 байт, инструкция по D222.
- D3CF→D387, 1 байт, инструкция по D386.
- D41E→D21F, 1 байт, инструкция по D21E.
- D43A→D21F, 1 байт, инструкция по D21E.
- D459→D21F, 1 байт, инструкция по D21E.
- D4A6→D21F, 1 байт, инструкция по D21E.

[Алгоритм и ограничения](./ActionPolygonRightEdge.md) описаны отдельно.

## PolygonFillRows

[PolygonFillRows](../Source/Action/PolygonFillRows.asm) обновляет следующие существующие операнды в контексте своего договора.

- D239→D244, 1 байт, инструкция по D243.

[Алгоритм и ограничения](./ActionPolygonFillRows.md) описаны отдельно.

## RenderInsideRecords

[RenderInsideRecords](../Source/Action/RenderInsideRecords.asm) обновляет следующие существующие операнды в контексте своего договора.

- DD3E→D560, 1 байт, инструкция по D55F.

[Алгоритм и ограничения](./ActionPacketRenderer.md) описаны отдельно.

## RenderClippedRecords

[RenderClippedRecords](../Source/Action/RenderClippedRecords.asm) обновляет следующие существующие операнды в контексте своего договора.

- DBE2→D560, 1 байт, инструкция по D55F.

[Алгоритм и ограничения](./ActionClippedPacketRenderer.md) описаны отдельно.

## RequestTurnNegative

[RequestTurnNegative](../Source/Action/RequestTurnNegative.asm) обновляет следующие существующие операнды в контексте своего договора.

- 76C9→6FE5, 1 байт, инструкция по 6FE4.
- 76D0→76CD, 1 байт, инструкция по 76CC.
- 76D5→76F0, 1 байт, инструкция по 76EF.

[Алгоритм и ограничения](./ActionKeyTurnNegative.md) описаны отдельно.

## RequestTurnPositive

[RequestTurnPositive](../Source/Action/RequestTurnPositive.asm) обновляет следующие существующие операнды в контексте своего договора.

- 76EC→6FE5, 1 байт, инструкция по 6FE4.
- 76F3→76F0, 1 байт, инструкция по 76EF.
- 76F8→76CD, 1 байт, инструкция по 76CC.

[Алгоритм и ограничения](./ActionKeyTurnPositive.md) описаны отдельно.

## RequestXNegative

[RequestXNegative](../Source/Action/RequestXNegative.asm) обновляет следующие существующие операнды в контексте своего договора.

- 770F→6F7B, 1 байт, инструкция по 6F7A.
- 7716→7713, 1 байт, инструкция по 7712.
- 771B→7736, 1 байт, инструкция по 7735.

[Алгоритм и ограничения](./ActionKeyXNegative.md) описаны отдельно.

## RequestXPositive

[RequestXPositive](../Source/Action/RequestXPositive.asm) обновляет следующие существующие операнды в контексте своего договора.

- 7732→6F7B, 1 байт, инструкция по 6F7A.
- 7739→7736, 1 байт, инструкция по 7735.
- 773E→7713, 1 байт, инструкция по 7712.

[Алгоритм и ограничения](./ActionKeyXPositive.md) описаны отдельно.

## RequestYNegative

[RequestYNegative](../Source/Action/RequestYNegative.asm) обновляет следующие существующие операнды в контексте своего договора.

- 7755→6FB0, 1 байт, инструкция по 6FAF.
- 775C→7759, 1 байт, инструкция по 7758.
- 7761→777C, 1 байт, инструкция по 777B.

[Алгоритм и ограничения](./ActionKeyYNegative.md) описаны отдельно.

## RequestYPositive

[RequestYPositive](../Source/Action/RequestYPositive.asm) обновляет следующие существующие операнды в контексте своего договора.

- 7778→6FB0, 1 байт, инструкция по 6FAF.
- 777F→777C, 1 байт, инструкция по 777B.
- 7784→7759, 1 байт, инструкция по 7758.

[Алгоритм и ограничения](./ActionKeyYPositive.md) описаны отдельно.

## IncreaseGaugeWord

[IncreaseGaugeWord](../Source/Action/IncreaseGaugeWord.asm) обновляет следующие существующие операнды в контексте своего договора.

- 769F→669F, 1 байт, инструкция по 669E.

[Алгоритм и ограничения](./ActionKeyGaugeIncrease.md) описаны отдельно.

## DecreaseGaugeWord

[DecreaseGaugeWord](../Source/Action/DecreaseGaugeWord.asm) обновляет следующие существующие операнды в контексте своего договора.

- 76C3→669F, 1 байт, инструкция по 669E.

[Алгоритм и ограничения](./ActionKeyGaugeDecrease.md) описаны отдельно.

## AdvanceObjectPhaseWait

[AdvanceObjectPhaseWait](../Source/Action/AdvanceObjectPhaseWait.asm) обновляет следующие существующие операнды в контексте своего договора.

- EFBF→EFBD, 1 байт, инструкция по EFBC.

[Алгоритм и ограничения](./ActionObjectPhaseWait.md) описаны отдельно.

## PrepareObjectOffsetTransform

[PrepareObjectOffsetTransform](../Source/Action/PrepareObjectOffsetTransform.asm) обновляет следующие существующие операнды в контексте своего договора.

- F101→B045, 1 байт, инструкция по B044.
- F109→B04F, 1 байт, инструкция по B04E.
- F10F→B05C, 1 байт, инструкция по B05B.

[Алгоритм и ограничения](./ActionObjectOffsetTransfer.md) описаны отдельно.

## BuildObjectOffsetCoefficients

[BuildObjectOffsetCoefficients](../Source/Action/BuildObjectOffsetCoefficients.asm) обновляет следующие существующие операнды в контексте своего договора.

- B075→6D0E, 1 байт, инструкция по 6D0D.
- B0AD→6D1C, 1 байт, инструкция по 6D1B.
- B0E5→6D2A, 1 байт, инструкция по 6D29.

[Алгоритм и ограничения](./ActionObjectOffsetCoefficients.md) описаны отдельно.

## FindNearestListedRecord

[FindNearestListedRecord](../Source/Action/FindNearestListedRecord.asm) обновляет следующие существующие операнды в контексте своего договора.

- E9C4→E9E7, 1 байт, инструкция по E9E6.
- E9EA→E9E7, 1 байт, инструкция по E9E6.
- E9F0→E9FE, 1 байт, инструкция по E9FD.

[Алгоритм и ограничения](./ActionNearestCandidate.md) описаны отдельно.

## UpdateNearVectorPhase

[UpdateNearVectorPhase](../Source/Action/UpdateNearVectorPhase.asm) обновляет следующие существующие операнды в контексте своего договора.

- F093→F09D, 1 байт, инструкция по F09C.

[Алгоритм и ограничения](./ActionNearPhase.md) описаны отдельно.

## ResetIdleRecordBases

[ResetIdleRecordBases](../Source/Action/ResetIdleRecordBases.asm) обновляет следующие существующие операнды в контексте своего договора.

- F694→E5B0, 2 байт, инструкция по E5AF.
- F697→E5CF, 2 байт, инструкция по E5CE.
- F69A→E5EA, 2 байт, инструкция по E5E9.

[Алгоритм и ограничения](./ActionIdleBaseReset.md) описаны отдельно.

## ApplyRecordLocalOffsets

[ApplyRecordLocalOffsets](../Source/Action/ApplyRecordLocalOffsets.asm) обновляет следующие существующие операнды в контексте своего договора.

- F6D3→B045, 1 байт, инструкция по B044.
- F6DB→B04F, 1 байт, инструкция по B04E.
- F6E1→B05C, 1 байт, инструкция по B05B.

[Алгоритм и ограничения](./ActionLocalOffsets.md) описаны отдельно.

## PrepareLinkedRecordContext

[PrepareLinkedRecordContext](../Source/Action/PrepareLinkedRecordContext.asm) обновляет следующие существующие операнды в контексте своего договора.

- E770→E796, 2 байт, инструкция по E794.
- E77E→F1ED, 2 байт, инструкция по F1EC.
- E787→F1F0, 2 байт, инструкция по F1EF.
- E790→F1FE, 2 байт, инструкция по F1FD.

[Алгоритм и ограничения](./ActionLinkedContext.md) описаны отдельно.

## LoadLinkedRecordVectors

[LoadLinkedRecordVectors](../Source/Action/LoadLinkedRecordVectors.asm) обновляет следующие существующие операнды в контексте своего договора.

- E7A6→AF48, 2 байт, инструкция по AF47.
- E7AA→AF56, 2 байт, инструкция по AF55.
- E7AE→AF69, 2 байт, инструкция по AF68.
- E7D3→AF48, 2 байт, инструкция по AF47.
- E7DC→AF56, 2 байт, инструкция по AF55.
- E7E5→AF69, 2 байт, инструкция по AF68.

[Алгоритм и ограничения](./ActionLinkedVectors.md) описаны отдельно.

## SpawnLinkedClass9Records

[SpawnLinkedClass9Records](../Source/Action/SpawnLinkedClass9Records.asm) обновляет следующие существующие операнды в контексте своего договора.

- E870→E8F1, 1 байт, инструкция по E8EE.

[Алгоритм и ограничения](./ActionChildSpawn.md) описаны отдельно.

## SpawnPeriodicClass3Record

[SpawnPeriodicClass3Record](../Source/Action/SpawnPeriodicClass3Record.asm) обновляет следующие существующие операнды в контексте своего договора.

- F3F5→F3F1, 1 байт, инструкция по F3F0.

[Алгоритм и ограничения](./ActionPeriodicClass3State.md) описаны отдельно.

## StartSmallRecordEffect

[StartSmallRecordEffect](../Source/Action/StartSmallRecordEffect.asm) обновляет следующие существующие операнды в контексте своего договора.

- F711→6D39, 1 байт, инструкция по 6D38.
- F71D→6D3D, 1 байт, инструкция по 6D3C.

[Алгоритм и ограничения](./ActionSmallEffectState.md) описаны отдельно.

## SweepClass17AndPrepareSpawn

[SweepClass17AndPrepareSpawn](../Source/Action/SweepClass17AndPrepareSpawn.asm) обновляет следующие существующие операнды в контексте своего договора.

- F49F→F49D, 1 байт, инструкция по F49C.

[Алгоритм и ограничения](./ActionClass17Sweep.md) описаны отдельно.

Писатель 60E8 и операнд 612E теперь находятся в [CreateLinkedMissileRecord](../Source/Action/CreateLinkedMissileRecord.asm), физические адреса перенесённого банка 5 сохранены.

## ApproachTargetRecordAndResolve

[ApproachTargetRecordAndResolve](../Source/Action/ApproachTargetRecordAndResolve.asm) обновляет следующие существующие операнды в контексте своего договора.

- F611→E5B0, 2 байт, инструкция по E5AF.
- F614→E5CF, 2 байт, инструкция по E5CE.
- F617→E5EA, 2 байт, инструкция по E5E9.

[Алгоритм и ограничения](./ActionArrivalState.md) описаны отдельно.

## RequestPairedAimLines

[RequestPairedAimLines](../Source/Action/RequestPairedAimLines.asm) обновляет следующие существующие операнды в контексте своего договора.

- 63BA→63B7, 1 байт, инструкция по 63B6.
- 63C6→A8BC, 1 байт, инструкция по A8BB.
- 63CB→666B, 1 байт, инструкция по 666A.
- 63CF→E310, 1 байт, инструкция по E30F.
- 63D5→ECA9, 2 байт, инструкция по ECA8.
- 63E0→DE0F, 1 байт, инструкция по DE0E.

[Алгоритм и ограничения](./ActionPairedAimLines.md) описаны отдельно.

## Клавиатурные команды захватов и наведения

[ClearMissileTargets](../Source/Action/ClearMissileTargets.asm) записывает CommandDelay по A85F и поток CursorA по ECA9. [ToggleTargetRequest](../Source/Action/ToggleTargetRequest.asm) записывает те же два операнда и Request по AA8E. Все пять писателей привязаны к физическим файлам и смещениям своих целей. Банк 0 требуется до первой записи потока AY, переключение на очередь происходит позже. [Договоры команд](ActionTargetCommands.md).

## Режим отображения целей

[CycleTargetOverlayMode](../Source/Action/CycleTargetOverlayMode.asm) пишет CommandDelay по A85F, Mode по AA9A и CursorA по ECA9. Все три писателя привязаны к физическим инструкциям, операнд Mode принадлежит UpdateFrame. [Цикл, переполнение и договор](ActionOverlayModeCommand.md).

При загрузке ACTION от #6000 инструкции `LD A, n` по #AA99 и #A8BB
уже лежат в фиксированном банке 2. Перенос ядра в #6000..#7F8E их
сохраняет. Затем [InitializeFlight](../Source/ActionBoot/InitializeFlight.asm)
вызывает [InitializeRandomStates](../Source/ActionBoot/InitializeRandomStates.asm)
из фиксированного банка 5. По #434C процедура устанавливает Mode=#01,
по #4351 устанавливает LaserReserve=#2E. В реестре записаны обе записи
загрузчика в операнды [UpdateFrame](../Source/Action/UpdateFrame.asm).

## Команда силового луча

[ToggleTractorMode](../Source/Action/ToggleTractorMode.asm) записывает CommandDelay по A85F, CursorA по ECA9 и Mode по 7318. Последний операнд принадлежит [RequestAimOrCollectTarget](../Source/Action/RequestAimOrCollectTarget.asm), его физический диапазон явно указан в реестре самомодификации. [Переход в общий хвост наведения](ActionTractorModeCommand.md).

## Команда свободного полёта

[ToggleFreeFlightMode](../Source/Action/ToggleFreeFlightMode.asm) пишет CommandDelay по A85F, CursorA по ECA9 и существующий опкод ScaleMotion по 6E72. Последний переключается между 3A и C9, остальные байты инструкции не меняются. [Договор команды](ActionFreeFlightCommand.md) и [ограничения потребителя](ActionMotionVectorTail.md).

## Возврат к станции и выброс

[RequestStationReturn](../Source/Action/RequestStationReturn.asm) записывает CursorA по ECA9 и CommandDelay по A85F до проверки оборудования, затем передаёт управление банковому подготовителю. [EjectCargo](../Source/Action/EjectCargo.asm) и [EjectMine](../Source/Action/EjectMine.asm) также записывают оба операнда до проверки наличия выбрасываемого содержимого. Все шесть писателей привязаны к физическим инструкциям. [Возврат](ActionStationReturnCommand.md), [выброс](ActionEjectCommands.md).

## Три пары направления вида

[ToggleViewDirection](../Source/Action/ToggleViewDirection.asm) имеет шесть писателей двухбайтовых пар по 6E75, 6E88 и 6E9B, три записывают 0000, три ED44. Каждая запись охватывает две исходные NOP и создаёт две NOP либо одну NEG, это явно отмечено в реестре. Ещё два писателя задают CommandDelay и CursorA. [Создание пар](ActionViewDirectionCommand.md), [их исполнение](ActionMotionVectorTail.md).

## Стек данных притягиваемой записи

[RequestAimOrCollectTarget](../Source/Action/RequestAimOrCollectTarget.asm) по 7344 сохраняет обычный SP в собственный операнд RestoreStack по 73A4 до временной установки SP в запись объекта. По 7411 записывается CursorA по ECA9 только после принятого сбора. [Рамка, IRQ и пути отказа](ActionTractorCollect.md).
