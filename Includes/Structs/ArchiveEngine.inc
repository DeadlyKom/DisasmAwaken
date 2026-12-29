                ; структуры сцены, кадров, ввода и прерываний архивного ENGINE
                struct FArchiveEngineIrqStack
AtmOutputEntry  dw #0000                                                        ; адрес команды OUT, снимаемый RET по #3D30
AtmAFOrReturn   dw #0000                                                        ; AF до CPL, затем адрес возврата из ПЗУ TR-DOS
PagingHLOrAF    dw #0000                                                        ; HL для селектора ATM-2 или AF для Scorpion
PagingSavedBC   dw #0000                                                        ; BC, сохраняемый переходником выбора страницы
NestedReturn    dw #0000                                                        ; адрес возврата вложенного вызова
ServiceReturn   dw #0000                                                        ; адрес возврата в основной обработчик IRQ
AltAF           dw #0000                                                        ; сохранённое альтернативное AF
AltBC           dw #0000                                                        ; сохранённое альтернативное BC
AltDE           dw #0000                                                        ; сохранённое альтернативное DE
AltHL           dw #0000                                                        ; сохранённое альтернативное HL
SavedAF         dw #0000                                                        ; сохранённое основное AF
SavedBC         dw #0000                                                        ; сохранённое основное BC
SavedDE         dw #0000                                                        ; сохранённое основное DE
SavedHL         dw #0000                                                        ; сохранённое основное HL
SavedIX         dw #0000                                                        ; сохранённый указатель IX
                ends
                assert FArchiveEngineIrqStack == #1E
                assert FArchiveEngineIrqStack.AtmAFOrReturn == #02
                assert FArchiveEngineIrqStack.PagingSavedBC == #06
                assert FArchiveEngineIrqStack.ServiceReturn == #0A
                assert FArchiveEngineIrqStack.SavedIX == #1C

                struct FArchiveEngineTimer
Seconds         db #00                                                          ; оставшееся время, две десятичные цифры BCD
Ticks           db #00                                                          ; остаток кадров до уменьшения времени
                ends
                assert FArchiveEngineTimer == 2
                assert FArchiveEngineTimer.Ticks == 1

                struct FArchiveEnginePagingState
CurrentCode     db #00                                                          ; последний логический код страницы, без преобразования для порта
IrqSavedCode    db #00                                                          ; код страницы до вывода экранных индикаторов в IRQ
                ends
                assert FArchiveEnginePagingState == 2
                assert FArchiveEnginePagingState.IrqSavedCode == 1

                struct FArchiveEngineSpritePages
Bd0             db #00                                                          ; код страницы масок BD0
Bd1             db #00                                                          ; код страницы масок BD1
Bd2             db #00                                                          ; код страницы масок BD2
Bd3             db #00                                                          ; код страницы масок BD3
                ends
                assert FArchiveEngineSpritePages == 4

                struct FArchiveEngineModeTargets
Pentagon        dw #0000                                                        ; адрес селектора для режима меню 0
Scorpion        dw #0000                                                        ; адрес селектора для режима меню 1
Atm             dw #0000                                                        ; адрес селектора для режима меню 2
                ends
                assert FArchiveEngineModeTargets == 6

                struct FArchiveEngineMeters
LeftTarget      db #00                                                          ; заданная ширина левого заполнения в пикселях
RightTarget     db #00                                                          ; заданная ширина правого заполнения в пикселях
LeftShown       db #00                                                          ; число уже добавленных левых столбцов
RightShown      db #00                                                          ; число уже добавленных правых столбцов
LeftCursor      dw #0000                                                        ; адрес верхнего пикселя левого столбца
RightCursor     dw #0000                                                        ; адрес верхнего пикселя правого столбца
LeftMask        db #00                                                          ; однобитовая маска текущего столбца слева
RightMask       db #00                                                          ; однобитовая маска текущего столбца справа
                ends
                assert FArchiveEngineMeters == #0A
                assert FArchiveEngineMeters.LeftCursor == 4
                assert FArchiveEngineMeters.RightCursor == 6

                ; архивный формат ENGINE демо Mortal Kombat II 0.2, его обращения проверяются отдельно от основного графа Awaken.
                ; контекст [сохранившиеся файлы отдельного демо](../../Docs/ResourceSemanticLimits.md#контекст-архивного-engine).
                ; документация [границы обращений к состоянию сцены](../../Docs/Scene1PixelPairs.md)
                struct FArchiveEngineScene
RowBytes        dw #0000                                                        ; полный шаг между строками рабочего растра
SourceWidth     dw #0000                                                        ; полезная ширина строки в байтах для расчёта начального положения окна
MaxHorizontal   dw #0000                                                        ; правый предел, потребитель читает младший байт
SourceRows      dw #0000                                                        ; 203 строки scene1po, загрузка и вывод не используют это число, при выходе за BAR оба байта могут служить парой маски и рисунка
MaxVertical     dw #0000                                                        ; верхний предел вертикального смещения, читается младший байт
VerticalOffset  db #00                                                          ; текущее смещение начала окна в строках
VerticalGap     db #00                                                          ; пропуск после смещения строки, при выходе за BAR служит рисунком в паре с VerticalOffset
ViewColumn      dw #0000                                                        ; адрес первого столбца окна в нулевой строке
SpriteYBias     db #00                                                          ; прибавка к Y записи бойца при адресации рабочего растра
MeterGapSource  dw #0000                                                        ; начало первой строки области индикаторов в текущем кадре
                ends
                assert FArchiveEngineScene == #11
                assert FArchiveEngineScene.RowBytes == #00
                assert FArchiveEngineScene.SourceWidth == #02
                assert FArchiveEngineScene.MaxHorizontal == #04
                assert FArchiveEngineScene.SourceRows == #06
                assert FArchiveEngineScene.MaxVertical == #08
                assert FArchiveEngineScene.VerticalOffset == #0A
                assert FArchiveEngineScene.VerticalGap == #0B
                assert FArchiveEngineScene.ViewColumn == #0C
                assert FArchiveEngineScene.SpriteYBias == #0E
                assert FArchiveEngineScene.MeterGapSource == #0F

                struct FArchiveTimerAddress
Background      dw #0000                                                        ; адрес левой цифры и её сохранённого фона в сцене
                ends
                assert FArchiveTimerAddress == 2

                struct FArchiveFighterWord
Low             db #00                                                          ; младший байт слова
High            db #00                                                          ; старший байт слова
                ends
                assert FArchiveFighterWord == 2

                struct FArchiveFighterKey
Port            dw #0000                                                        ; полный адрес порта клавиатуры
Mask            db #00                                                          ; нажатие даёт нулевой результат AND
                ends
                assert FArchiveFighterKey == 3

                ; WidthGap и HeightGap не используются для размеров, при выходе за BAR могут попасть в поток пикселей.
                ; архивный формат бойца ENGINE демо Mortal Kombat II 0.2, данные принадлежат этой отдельной программе.
                ; контекст [сохранившиеся файлы отдельного демо](../../Docs/ResourceSemanticLimits.md#контекст-архивного-engine).
                ; [семь байтов сцены и бойцов](../../Docs/ArchiveEngineAnimation.md#семь-байтов-сцены-и-бойцов) проверены вместе с восстановлением фона.
                ; PreviousWidth по #07 и PreviousHeight по #09 сохраняются побайтно в обеих ветвях DrawFighter.
                ; восстановление фона читает эти два байта отдельно, WidthGap и HeightGap этими операциями не захватываются.
                ; соседство с размерами не доказывает формат слов, объединение полей в DW не выполняется.
                ; документация [выход пиксельного потока в запись бойца](../../Docs/ArchiveEngineAnimation.md#граница-исполнения-ошибочного-рисователя)
                struct FArchiveEngineFighter
Side            db #00                                                          ; ноль для прямого кадра, ненулевой для зеркального
FrameSource     FArchiveFighterWord                                             ; адрес масок и рисунка в окне страницы BD
FrameDest       FArchiveFighterWord                                             ; адрес первого байта рисования в рабочей сцене
Request         db #00                                                          ; запрошенный номер действия
LoadedAction    db #FF                                                          ; загруженное действие, FF заставляет загрузить первое
                ; восстановление фона использует однобайтовые размеры, [сверка соседних полей](../../Docs/FighterAssets.md#поля-рядом-с-размерами-при-прыжках).
                ; [восстановление фона](../../Docs/Scene1PixelPairs.md#договор-отдельного-восстановления-прямоугольника) проверено со всеми значениями соседних байтов.
                ; при одиночном вводе оба соседних поля сохраняются без обращений в проверенных кадрах
                ; [парное исполнение после ROM-загрузки](../../Docs/FighterAssets.md#соседние-поля-размеров-при-одиночном-вводе)
PreviousWidth   db #00                                                          ; ширина предыдущего кадра в байтах
WidthGap        db #00                                                          ; пропуск после ширины, при чтении от #00FF служит рисунком у первого бойца и маской у второго
PreviousHeight  db #00                                                          ; высота предыдущего кадра в строках
HeightGap       db #00                                                          ; пропуск после высоты, при чтении от #00FF служит рисунком у первого бойца и маской у второго
PreviousAddress FArchiveFighterWord                                             ; адрес предыдущего кадра, сохранённый при рисовании
BarBase         FArchiveFighterWord                                             ; начало таблицы указателей BAR этого бойца
StepIndex       db #00                                                          ; индекс шага в текущем действии
StepTicks       db #00                                                          ; оставшиеся кадры текущего шага
FrameWidth      db #00                                                          ; ширина текущего кадра в байтах
FrameHeight     db #00                                                          ; высота текущего кадра в строках
PreviousMirror  db #00                                                          ; сторона, с которой был нарисован предыдущий кадр
PositionX       db #00                                                          ; базовый горизонтальный столбец бойца
PositionY       db #00                                                          ; базовая вертикальная строка бойца
PreviousY       db #00                                                          ; DrawY предыдущего кадра до прибавки SpriteYBias
SpriteBank      db #00                                                          ; индекс файла BD, 0..3
StepCount       db #00                                                          ; число шагов текущего действия
Steps           FArchiveFighterWord                                             ; адрес первой записи шага
DrawX           db #00                                                          ; горизонтальный столбец с учётом поправки кадра
DrawY           db #00                                                          ; вертикальная строка с учётом поправки кадра
                ; разряды 7..0 после загрузки из BAR, 0 R 0 0 0 0 0 0, маска R=#40
                ; биты маски #BF копируются из RepeatFlags без проверки, на выбор следующего шага не влияют
                ; при выходе за границы группы [рисователь](../../Docs/ArchiveEngineAnimation.md#actionflags-в-рисователе) может прочитать весь байт как маску или рисунок
ActionFlags     db #00                                                          ; флаг, бит 6 включает повтор с RepeatStep, ноль выбирает NextAction
Primary0        FArchiveFighterKey                                              ; прямая сторона, бит 0
Primary1        FArchiveFighterKey                                              ; прямая сторона, бит 1
Primary2        FArchiveFighterKey                                              ; прямая сторона, бит 2
Primary3        FArchiveFighterKey                                              ; прямая сторона, бит 3
Primary4        FArchiveFighterKey                                              ; прямая сторона, бит 4
Mirror0         FArchiveFighterKey                                              ; зеркальная сторона, бит 0
Mirror1         FArchiveFighterKey                                              ; зеркальная сторона, бит 1
Mirror2         FArchiveFighterKey                                              ; зеркальная сторона, бит 2
Mirror3         FArchiveFighterKey                                              ; зеркальная сторона, бит 3
Mirror4         FArchiveFighterKey                                              ; зеркальная сторона, бит 4
Extra0          FArchiveFighterKey                                              ; дополнительная группа, бит 0
Extra1          FArchiveFighterKey                                              ; дополнительная группа, бит 1
Extra2          FArchiveFighterKey                                              ; дополнительная группа, бит 2
Extra3          FArchiveFighterKey                                              ; дополнительная группа, бит 3
RepeatStep      db #00                                                          ; шаг повторения при установленном бите 6
PrimaryBits     db #00                                                          ; накопленные нажатия основной группы
ExtraBits       db #00                                                          ; накопленные нажатия дополнительной группы
Rules           FArchiveFighterWord                                             ; таблица правил перехода, индексируется действием
FramePending    db #00                                                          ; ненулевое значение требует применить шаг по текущему индексу
PreviousExtra   db #00                                                          ; последний обработанный набор дополнительных клавиш
NextAction      db #00                                                          ; действие после завершения неповторяющейся группы
MoveX           FArchiveFighterWord                                             ; знаковое горизонтальное смещение текущего шага
TurnPending     db #00                                                          ; отложенное переключение стороны при смене действия
                ends
                assert FArchiveEngineFighter == #53
                assert FArchiveEngineFighter.Primary0 == #1E
                assert FArchiveEngineFighter.Mirror0 == #2D
                assert FArchiveEngineFighter.Extra0 == #3C
                assert FArchiveEngineFighter.MoveX == #50

                ; динамическая рамка боковых входов, память не выделяется
                ; [сохранённый MoveY и внешний возврат](../../Docs/ArchiveEngineAnimation.md#рамка-боковых-входов-и-полный-возврат)
                struct FArchiveFighterClampFrame
SavedMoveY      dw #0000                                                        ; указатель на слово MoveY, ранее сохранённый ApplyFighterStep через PUSH HL
CallerReturn    dw #0000                                                        ; внешний возврат всего ApplyFighterStep, отдельного возврата ClampAtLeft/Right нет
                ends
                assert FArchiveFighterClampFrame == #04
                assert FArchiveFighterClampFrame.SavedMoveY == 0
                assert FArchiveFighterClampFrame.CallerReturn == 2

                struct FArchiveInputRulePointer
Target          dw #0000                                                        ; адрес блока правил для данного запроса
                ends
                assert FArchiveInputRulePointer == 2

                struct FArchiveInputRuleCount
Count           db #00                                                          ; число пятибайтовых записей в блоке
                ends
                assert FArchiveInputRuleCount == 1

                struct FArchiveInputRule
PrimaryMask     db #00                                                          ; маска основной группы
PrimaryValue    db #00                                                          ; ожидаемый результат AND основной группы
ExtraMask       db #00                                                          ; маска дополнительной группы
ExtraValue      db #00                                                          ; ожидаемый результат AND дополнительной группы
Action          db #00                                                          ; новый запрос при двух совпадениях
                ends
                assert FArchiveInputRule == 5
