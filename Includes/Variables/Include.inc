                ifndef _AWAKEN_VARIABLES_
                define _AWAKEN_VARIABLES_

                ; -----------------------------------------
                ; исходные адреса из машинного кода станции, новые области памяти не выделяются
                ; -----------------------------------------
                module StationState
CurrentPage     equ #6306                                                       ; теневая копия полного байта #7FFD
PointerXY       equ #6307                                                       ; байты пиксельных координат указателя, сначала X, затем Y
ItemIndex       equ #8500                                                       ; таблица индексов элементов интерфейса
                assert ItemIndex == StationInitialItemIndex.Pair00.Low
DirtyCells      equ #8600                                                       ; карта 768 знакомест для восстановления фона
Items           equ #F0FD                                                       ; исходные записи FInterfaceItem
DrawList        equ #F3DE                                                       ; список обработчиков с ограничителем #0101
CellSpanSkip    equ #BF08                                                       ; смещение JR развёрнутой записи прямоугольника владельца
                endmodule

                module ScriptTables
ReadAnchor      equ #C980                                                       ; адрес за одной FScriptToken до 36 читателей
WriteAnchor     equ #CA3A                                                       ; адрес за одной FScriptToken до семи писателей
UnaryAnchor     equ #CA4F                                                       ; адрес за одной FScriptToken до семи унарных обработчиков
OperatorAnchor  equ #C95F                                                       ; адрес за одной FScriptToken до бинарных операторов
                endmodule

                module ScriptSelection
EquipmentRow    equ #7217                                                       ; байт выбранной строки списка оснащения
EquipmentBase   equ #71B9                                                       ; слово прокрутки оснащения, сценарий читает только младший байт
CargoRow        equ #7068                                                       ; байт выбранной строки списка товаров
CargoBase       equ #7026                                                       ; слово индекса прокрутки, сценарий читает только младший байт
                endmodule

                module MapState
LeftMask        equ #DFB8                                                       ; временно сохранённая маска левого края в PrepareRightRasterPoint
LastDistance    equ #9908                                                       ; байт результата MeasureCoordinateDistance, включая FF переполнения
                assert LastDistance == StationMeasuredDistance.State.Value
RasterStack     equ #DFB4                                                       ; указатель на существующий стековый FArcReturnFrame внешнего вызова
SqrtTarget      equ #DFB6                                                       ; временная разность квадратов для двоичного поиска корня
RasterDown      equ #DFB9                                                       ; ноль выбирает движение вверх, ненулевой байт движение вниз
UpperRow        equ #DFBA                                                       ; включённая верхняя граница растрового прохода
LowerRow        equ #DFBC                                                       ; исключённая нижняя граница растрового прохода
                endmodule

                module LoaderState
NextIntroBlock  equ #5CF4                                                       ; слово дорожки и сектора, читаемое первым загрузчиком
                endmodule

                ; существующие адреса программы финала
                module FinalFrameState
InterruptJump   equ #BFBF                                                       ; команда JP, все слова вектора IM 2 содержат этот адрес
FrameDelay      equ #60D4                                                       ; начальный счётчик задержки, клавиши Q и A меняют операнд LD A, n
                endmodule

                module IntroState
LookupHL        equ #6BA2                                                       ; младший байт указателя HL табличного преобразования
LookupBCAlt     equ #6BA6                                                       ; младший байт указателя BC альтернативного набора
LookupHLAlt     equ #6BA9                                                       ; младший байт указателя HL альтернативного набора
LookupDEAlt     equ #6BAC                                                       ; младший байт указателя DE альтернативного набора
SampleCursor    equ #6C12                                                       ; слово текущего указателя выборки, младший байт изменяется с шагом три
                endmodule

                module IntroTables
PhaseSamples    equ #6400                                                       ; страница байтов четвёртого параметра текстурной выборки
                endmodule

                module StationRaster
BandDefault     equ #C095                                                       ; слово исходного установщика верхней полосы в LD HL
BandLine11      equ #C0F2                                                       ; слово CALL узора строки 11
BandLine12      equ #C0F8                                                       ; слово CALL разделителя строки 12
BandSides       equ #C0FF                                                       ; слово CALL боковых строк и середины
BandBottom0     equ #C13E                                                       ; слово CALL первой строки нижнего знакоместа
BandBottom1     equ #C144                                                       ; слово CALL следующих четырёх нижних строк
FillMode        equ #99B4                                                       ; бит 0 выбирает нулевое заполнение, остальные биты здесь не используются
RectangleByte   equ #C656                                                       ; байт заполнения в операнде LD A развёрнутого прямоугольника
RectangleSkip   equ #C658                                                       ; смещение JR для пропуска лишних пар записи прямоугольника
BandPattern     equ #C0CA                                                       ; слово адреса установщика узора верхней полосы рамки
LeftCode        equ #C17C                                                       ; пара записи левого края и шага L, либо два NOP
SpanSkip        equ #C17F                                                       ; смещение JR, пропускающее ненужные средние байты полосы
RightCode       equ #C1BC                                                       ; запись правого края, либо NOP
                endmodule

                module TextWindow
CursorX         equ #6320                                                       ; горизонтальная позиция текста относительно окна в пикселях
CursorY         equ #6321                                                       ; вертикальная позиция текста относительно окна в пикселях
OriginXLow      equ #AEBB                                                       ; младший байт горизонтального начала в операнде LD A
OriginXHigh     equ #AEBF                                                       ; байт знакового расширения горизонтального начала
OriginYLow      equ #AEC7                                                       ; младший байт вертикального начала в операнде LD A
OriginYHigh     equ #AECB                                                       ; байт знакового расширения вертикального начала
Width           equ #AEB3                                                       ; ширина текстового окна в операнде сравнения
Height          equ #AEAB                                                       ; высота текстового окна в операнде сравнения
Style           equ #BD26                                                       ; целый байт политики отказа, ноль пропускает строку, ненулевой разрешает перенос
SavedXLow       equ #A437                                                       ; операнд восстановления младшего байта начала X
SavedYLow       equ #A43C                                                       ; операнд восстановления младшего байта начала Y
SavedXHigh      equ #A441                                                       ; операнд восстановления знакового расширения X
SavedYHigh      equ #A446                                                       ; операнд восстановления знакового расширения Y
SavedWidth      equ #A44B                                                       ; операнд восстановления ширины
SavedHeight     equ #A450                                                       ; операнд восстановления высоты
SavedStyle      equ #A455                                                       ; операнд восстановления режима
SavedCursorX    equ #A45A                                                       ; операнд восстановления позиции текста по X
SavedCursorY    equ #A45F                                                       ; операнд восстановления позиции текста по Y
                endmodule

                module GlyphState
DispatchTarget  equ #AF0A                                                       ; слово цели изменяемого JP первого и второго участка глифа
KernelPrefix    equ #AED5                                                       ; три изменяемых байта начала пиксельной части, либо JP успешного выхода
                endmodule

                module TextStreamState
LineEndCode     equ #BD4F                                                       ; код JP продолжения после CR, временно RET для центрирования
Column2X        equ #BD73                                                       ; изменяемый операнд X управляющего кода 2
Column3X        equ #BD7E                                                       ; изменяемый операнд X управляющего кода 3
Column4X        equ #BD89                                                       ; изменяемый операнд X управляющего кода 4
Column5X        equ #BD94                                                       ; изменяемый операнд X управляющего кода 5
Column6X        equ #BD9F                                                       ; изменяемый операнд X управляющего кода 6
                endmodule

                module JustifyState
SkipWidth       equ #AD4E                                                       ; операнд ширины сухого прохода
PrintWidth      equ #ADDA                                                       ; операнд ширины печатающего прохода
                endmodule

                module TextSelectState
Separator       equ #A397                                                       ; изменяемый ограничитель CPIR, обычно LF, временно CR
                endmodule

                module DrawItemState
Index00         equ #7F36                                                       ; изменяемый индекс элемента статуса
Opcode00        equ #7F35                                                       ; первый байт рисователя статуса, LD HL либо временный RET
Index32         equ #AA86                                                       ; изменяемый индекс условий миссии
Opcode32        equ #AA85                                                       ; первый байт рисователя условий миссии, LD HL либо временный RET
Opcode31        equ #6FC5                                                       ; первый байт рамки цели миссии, LD HL либо временный RET
Index31         equ #6FC6                                                       ; изменяемый индекс элемента цели миссии
Opcode01        equ #A6EE                                                       ; первый байт рисователя счётчика, LD HL либо временный RET
Index01         equ #A6EF                                                       ; изменяемый индекс записи счётчика, исходный загрузчик записывает 1
Opcode30        equ #7A15                                                       ; первый байт DrawShipTradeConfirmButton, LD HL либо временный RET
Opcode28        equ #7A55                                                       ; первый байт DrawItem28, LD HL либо временный RET
Opcode29        equ #7A82                                                       ; первый байт DrawItem29, LD HL либо временный RET
Opcode09        equ #7A9E                                                       ; первый байт DrawHelpButton, LD HL либо временный RET
Opcode02        equ #7AB4                                                       ; первый байт DrawGalaxyNewsButton, LD HL либо временный RET
Opcode03        equ #7B0B                                                       ; первый байт DrawGalaxyMapButton, LD HL либо временный RET
Opcode37        equ #7B25                                                       ; первый байт DrawItem37, LD HL либо временный RET
Opcode36        equ #7B40                                                       ; первый байт DrawItem36, LD HL либо временный RET
Opcode21        equ #7B51                                                       ; первый байт DrawItem21, LD HL либо временный RET
Opcode14        equ #7C7E                                                       ; первый байт DrawClearRouteButton, LD HL либо временный RET
Opcode15        equ #7CB6                                                       ; первый байт DrawStoredPointCycleButton, LD HL либо временный RET
Opcode18        equ #7CF8                                                       ; первый байт DrawItem18, LD HL либо временный RET
Opcode17        equ #7D24                                                       ; первый байт DrawCurrentMapCenterButton, LD HL либо временный RET
Opcode16        equ #7D53                                                       ; первый байт DrawRoutePositionButton, LD HL либо временный RET
Opcode35        equ #7D77                                                       ; первый байт DrawItem35, LD HL либо временный RET
Opcode04        equ #7D99                                                       ; первый байт DrawContractPanelsButton, LD HL либо временный RET
Opcode05        equ #7DB5                                                       ; первый байт DrawTradePanelsButton, LD HL либо временный RET
Opcode06        equ #7DE1                                                       ; первый байт DrawEquipmentPanelsButton, LD HL либо временный RET
Opcode07        equ #7E19                                                       ; первый байт DrawItem07, LD HL либо временный RET
Opcode08        equ #7F11                                                       ; первый байт DrawLaunchButton, LD HL либо временный RET
Opcode33        equ #AA4F                                                       ; первый байт DrawNewMissionOfferButton, LD HL либо временный RET
Index30         equ #7A16                                                       ; изменяемое слово индекса обёртки DrawShipTradeConfirmButton
Index28         equ #7A56                                                       ; изменяемое слово индекса DrawSaleModeButton
Index29         equ #7A83                                                       ; изменяемое слово индекса DrawPurchaseModeButton
Index09         equ #7A9F                                                       ; изменяемое слово индекса обёртки DrawHelpButton
Index02         equ #7AB5                                                       ; изменяемое слово индекса обёртки DrawGalaxyNewsButton
Index03         equ #7B0C                                                       ; изменяемое слово индекса обёртки DrawGalaxyMapButton
Index37         equ #7B26                                                       ; изменяемое слово индекса DrawEquipmentPurchase
Index36         equ #7B41                                                       ; изменяемое слово индекса DrawEquipmentSale
Index21         equ #7B52                                                       ; изменяемое слово индекса обёртки DrawItem21
Index12         equ #7BA9                                                       ; изменяемое слово индекса обёртки DrawItem12
Index13         equ #7C1F                                                       ; изменяемое слово индекса обёртки DrawItem13
Index14         equ #7C7F                                                       ; изменяемое слово индекса обёртки DrawClearRouteButton
Index15         equ #7CB7                                                       ; изменяемое слово индекса обёртки DrawStoredPointCycleButton
Index18         equ #7CF9                                                       ; изменяемое слово индекса обёртки DrawItem18
Index17         equ #7D25                                                       ; изменяемое слово индекса обёртки DrawCurrentMapCenterButton
Index16         equ #7D54                                                       ; изменяемое слово индекса обёртки DrawRoutePositionButton
Index35         equ #7D78                                                       ; изменяемое слово индекса обёртки DrawItem35
Index04         equ #7D9A                                                       ; изменяемое слово индекса обёртки DrawContractPanelsButton
Index05         equ #7DB6                                                       ; изменяемое слово индекса обёртки DrawTradePanelsButton
Index06         equ #7DE2                                                       ; изменяемое слово индекса обёртки DrawEquipmentPanelsButton
Index07         equ #7E1A                                                       ; изменяемое слово индекса обёртки DrawItem07
Index08         equ #7F12                                                       ; изменяемое слово индекса обёртки DrawLaunchButton
Index33         equ #AA50                                                       ; изменяемое слово индекса обёртки DrawNewMissionOfferButton
                endmodule

                module DrawListState
HeadOperand     equ #9CA6                                                       ; изменяемая база списка в слове LD HL функции RebuildInterface
                endmodule

                module InterfaceState
EventCode       equ #9839                                                       ; код DispatchInterfaceEvent после DEC A, Rotate в ActivateItem возвращает бит 7 в Carry
                assert EventCode == StationEventCodes.Value.InterfaceCode
HoverItem       equ #9A8D                                                       ; операнд LD IX основного цикла, физическая запись наведённого элемента
HoverCallback   equ #9A90                                                       ; слово CALL основного цикла, EventHandler наведённого элемента
EventEnabled    equ #9A82                                                       ; операнд MainLoop, ноль запрашивает перестроение и запрещает события
                endmodule

                module PointerState
UpdateBlocked   equ #9B16                                                       ; операнд периодического кода, ненулевой байт запрещает вызов UpdatePointer
SpriteBase      equ #64B3                                                       ; слово LD DE в DrawPointer, выбранная страница AND/XOR-масок
VisibleRows     equ #6501                                                       ; операнд LD B в DrawPointer, число строк также читает RestorePointer
RestoredFlag    equ #6548                                                       ; операнд LD A в RestorePointer, ноль означает активный рисунок
BackgroundAddr  equ #6550                                                       ; слово LD DE в RestorePointer, начало сохранённого участка экрана
                endmodule

                module ActiveItemState
Active          equ #9E78                                                       ; операнд LD A закрытия, ноль означает отсутствие активного элемента
Index           equ #9E7E                                                       ; операнд LD DE закрытия, индекс активного элемента
Callback        equ #9E8B                                                       ; операнд CALL закрытия, сбрасывается в EmptyCallback после вызова
NextCallback    equ #CCA4                                                       ; операнд LD HL активации, ранее сохранённый входной callback
                endmodule

                module XorOutlineState
HorizontalSkip  equ #C570                                                       ; смещение JR, выбирающего число байтов горизонтальной XOR-грани
VerticalMask    equ #C5F5                                                       ; операнд LD B вертикальной грани, штатно #80 либо #01
                endmodule

                module TrackState
HoldMove        equ #C9BF                                                       ; операнд CP удержания перемещения, задаётся по входному Z
HoldResize      equ #CADF                                                       ; операнд CP удержания изменения размера
RestoreOrigin   equ #C9B1                                                       ; операнд LD BC с геометрией удаляемого XOR-контура
RestoreSize     equ #C9B4                                                       ; операнд LD DE с размерами удаляемого XOR-контура
FlagsCache      equ #CA20                                                       ; операнд LD A, кэш Flags от DispatchInterfaceEvent
MinWidthTest    equ #CA77                                                       ; операнд CP минимальной ширины
MinWidthValue   equ #CA7C                                                       ; операнд LD L минимальной ширины
MinHeightTest   equ #CAAC                                                       ; операнд CP минимальной высоты
MinHeightValue  equ #CAB1                                                       ; операнд LD H минимальной высоты
                endmodule

                module RepaintState
ExitInstruction equ #CC17                                                       ; изменяемый байт SCF либо AND A в RepaintItemCore
                endmodule

                module MousePollState
Disabled        equ #65A8                                                       ; ненулевой операнд LD A запрещает опрос мыши
SetupJump       equ #65C7                                                       ; исходный двухбайтовый JR настройки либо два NOP
FirstOffset     equ #65CC                                                       ; смещение первого RL (IX+d), 0 либо 5
SecondOffset    equ #65D1                                                       ; смещение второго RL (IX+d), 5 либо 0
                endmodule

                module PointerInputState
JoyDisabled     equ #6639                                                       ; ненулевой операнд LD A запрещает опрос #001F
Step            equ #66CD                                                       ; операнд LD E, StartStation записывает шаг 2 пикселя
MaxY            equ #66CF                                                       ; операнд LD D, предел 191 для положительного Y
MaxX            equ #66D1                                                       ; операнд LD A, предел 255 для положительного X
                endmodule

                module StationIrqState
SavedSP         equ #9C0D                                                       ; операнд LD SP, сначала адрес аппаратного PC, затем SP до IRQ
ReturnPC        equ #9C11                                                       ; операнд финального JP, адрес аппаратного продолжения
ModeOperand     equ #9B62                                                       ; операнд CP музыкальной ветви, немузыкальная ветвь не обновляет текущим режимом
SavedMixer      equ #9B72                                                       ; операнд LD A, сохранённое при глушении значение AY 7
Divider         equ #9B7E                                                       ; операнд LD A, байтовый делитель с перезагрузкой 50
Pulse           equ #9A99                                                       ; операнд MainLoop, перенос низшей BCD-пары на последнем обновлении
MusicMode       equ #99B2                                                       ; целый код режима, значение 81 выбирает музыкальный тик
                endmodule

                module WindowFillState
FillByte        equ #A0A3                                                       ; операнд LD A, байт заполнения тела окна
SavedSP         equ #A0C1                                                       ; операнд LD SP, обычный стек до цепочки возвратов
                endmodule

                module PopupState
PreviousRow     equ #757A                                                       ; операнд HoverContextMenu, #FF нет выделения, иначе возвращённый номер
SkippedIndex    equ #9E31                                                       ; операнд LD HL исключения, Dispatcher пишет выбранный индекс
MenuDrawIndex   equ #7584                                                       ; операнд DrawContextMenu, загрузчик задаёт индекс 40
                endmodule

                module MapHighlightState
WidthSkip       equ #C91D                                                       ; банк 1, операнд JR пропуска 4*(31-B) байтов XOR-ядра
                endmodule

                module MenuCommandState
PeriodicCall    equ #9A89                                                       ; операнд периодического CALL MainLoop, команда скрытия ставит EmptyCallback
Hidden          equ #9CAA                                                       ; операнд LD A в RebuildInterface, 1 запрещает EnableDrawList
                endmodule

                module BackgroundState
ItemAttribute   equ #9D48                                                       ; операнд LD C атрибута действительного владельца, задаётся RebuildInterface
                endmodule

                module SignatureState
WorkKey         equ #631C                                                       ; динамическое представление FSignatureKey в уже существующей памяти загрузчика
                endmodule


                module MarketState
MinorCode       equ #A967                                                       ; операнд LD A категорийной поправки, записывается генератором
MajorCode       equ #A999                                                       ; операнд LD A выбора принудительного маркера
MarkMode        equ #A9A9                                                       ; операнд AND, #80 новый маркер, 0 сохранение прежнего bit7
                endmodule


                module FieldSuffixState
DefaultTarget   equ #C804                                                       ; банк LANG, операнд JP без точки, задаётся входным HL
                endmodule


                module WeightedLoadState
SelectedRow     equ #C884                                                       ; банк LANG, операнд LD HL адреса выбранной строки
FirstWeight     equ #C8BF                                                       ; операнд ADD A веса второго набора
SecondWeight    equ #C8E1                                                       ; операнд ADD A веса третьего набора
                endmodule


                module DelimitedRecordState
GroupCount      equ #C856                                                       ; банк LANG, операнд LD B числа FF, 0 означает 256
RecordCount     equ #C862                                                       ; операнд LD B числа FE, 0 означает 256
                endmodule


                module ThresholdSetState
Limit           equ #C509                                                       ; банк LANG, операнд LD A числового предела текущего ключа
                endmodule


                module PackedWriterState
Target          equ #C697                                                       ; банк LANG, операнд LD HL захваченного адреса
InitialValue    equ #C69A                                                       ; операнд LD A захваченного левого значения
                endmodule

                module EncodedWriterState
Target          equ #C6CD                                                       ; банк LANG, операнд LD HL захваченного адреса
InitialValue    equ #C6D0                                                       ; операнд LD A захваченного левого значения
                endmodule


                module ScriptRuntimeState
SavedSP         equ #C01C                                                       ; операнд LD SP в SkipLine, читается NextCommand и FinishScript
StopAtLine      equ #C028                                                       ; операнд LD A завершения после CR, 0 продолжение, ненулевой байт возврат
                endmodule

                module TextRowState
Row             equ #6E91                                                       ; операнд LD A индекса текста в DrawQueuedMessagePanel
                endmodule

                module MainLoopState
TransitionCode  equ #9AB7                                                       ; операнд LD A, коды 2..128 выбирают BeginTransition после DEC
PreviousAction  equ #9AD0                                                       ; операнд LD D, прошлый объединённый код до записи нового
                endmodule

                module RankState
Score           equ #984C                                                       ; слово счётчика, определяющего печатаемый ранг
                assert Score == PlayerSaveHeader.Entry + FPlayerSaveHeader.RankScore
                endmodule

                module SystemNameState
Buffer          equ #630B                                                       ; имя поверх отработавшего начального bootstrap, до 18 байтов с LF
                endmodule

                module MissionHoverState
Row             equ #6F54                                                       ; операнд LD A в UpdateMissionRowHover, FF без прежнего выделения
                endmodule


                module MissionState
ActiveCode      equ #99A3                                                       ; код 1 разрешает расторжение и проверку завершения миссии
CompletionCode  equ #99A4                                                       ; код 1 запрещает повторную награду, принятие пишет 0
                endmodule


                module PlayerStatusState
Status984B      equ #984B                                                       ; полный числовой полицейский статус, подпись выбирается по старшим трём битам
                endmodule


                include "Map.inc"

                module SystemTraitsText
GovernmentList  equ #EB8D                                                       ; LF перед исходными строками пяти кодов строя
EconomyList     equ #EBC2                                                       ; LF перед исходными строками четырёх типов экономики
                endmodule

                module SystemInfoState
ItemIndex       equ #7690                                                       ; изменяемый индекс FInterfaceItem панели систем
RangeSource     equ #988E                                                       ; исходное слово показанной дальности топлива и геометрии дуги
                endmodule

                module PlayerStatusText
LegalNames      equ #EA3B                                                       ; LF перед четырьмя градациями розыска и строкой прототипа
Fields          equ #EA89                                                       ; общий LF после строки прототипа и перед подписями ST, KR и TN
                endmodule

                module SystemInfoText
Template        equ #EA9B                                                       ; исходные подписи полей панели систем
NoPlanets       equ #EB82                                                       ; исходная фраза Планет нет. до LF
PoliticalAreas  equ #F0B2                                                       ; LF-список четырёх политических областей
                endmodule

                module StoredPointCycle
Cursor          equ #7C99                                                       ; изменяемый операнд LD HL циклического выбора первого списка
                endmodule

                module DecodedPanelState
ItemIndex       equ #6DD5                                                       ; изменяемый индекс FInterfaceItem панели расшифровки
ArtifactCode    equ #98A0                                                       ; код количества X артефакта, строка 18 списка оснащения
                assert ArtifactCode == EquipmentQuantityCodes.Item18
                endmodule

                module QueuedMessageState
ItemIndex       equ #6E8B                                                       ; изменяемый индекс FInterfaceItem уведомления
                endmodule

                module PanelHoverState
ShipsRow        equ #67D7                                                       ; сохранённая строка списка Корабли, FF при отсутствии
IndexRow        equ #6A52                                                       ; сохранённая строка списка Индекс, FF при отсутствии
EnvironmentRow  equ #6B95                                                       ; сохранённая строка установок среды, FF при отсутствии
ToPositionRow   equ #7489                                                       ; сохранённая строка списка В позицию, FF при отсутствии
FromPositionRow equ #7512                                                       ; сохранённая строка списка С позиции, FF при отсутствии
GameSettingsRow equ #7627                                                       ; сохранённая строка установок игры, FF при отсутствии
                endmodule

                module TradeTableText
Header          equ #EBF3                                                       ; исходный заголовок колонок Продажа и Наличие
Names           equ #EC4C                                                       ; исходный CR-список товаров с единицами измерения
                endmodule

                module TradeColumnState
OwnedRows       equ #9852                                                       ; читаемая пара количества и цены для колонки Наличие
                endmodule

                module ClearBodyState
TopOffset       equ #C6E3                                                       ; изменяемая байтовая добавка к младшему OriginY
WholeSkip       equ #C754                                                       ; смещение JR перед записями с обоими боковыми полями
LeftSkip        equ #C7AE                                                       ; смещение JR после отсечения слева
RightSkip       equ #C80B                                                       ; смещение JR после отсечения справа
                endmodule

                module ScrollState
EndLimit        equ #A235                                                       ; изменяемая граница проверки индекса и высоты просмотра
ClearHeight     equ #A25E                                                       ; доступная высота, записанная при входе перед вызовом очистки
RenderCall      equ #A265                                                       ; изменяемое слово CALL рисователя принятого индекса
                endmodule

                module TradePanelState
Opcode          equ #7071                                                       ; первый 21 активного Entry либо C9 отключённого рисователя
ItemIndex       equ #7072                                                       ; изменяемый индекс FInterfaceItem товарной панели
HoverArea       equ #7062                                                       ; слово LD DE, младший отступ и старший запрос строк
HoverRows       equ #7063                                                       ; число начатых строк от рисователя, старший байт HoverArea
                endmodule

                module ScriptCallState
EventCode       equ #983A                                                       ; код события, читаемый торговым ReadEventCode
                assert EventCode == StationEventCodes.Value.ScriptCode
                endmodule

                module EquipmentInfoState
ItemIndex       equ #6AB7                                                       ; слово индекса FInterfaceItem внутри LD HL рисователя документации
SourcePointer   equ #6AE0                                                       ; слово начала выбранной LF-записи внутри LD HL печатателя
LineCount       equ #6A9C                                                       ; полное число сухих визуальных строк внутри LD HL действия
TopRow          equ #6AA4                                                       ; полный индекс прокрутки, печататель использует младший байт
TextIndex       equ #6ACC                                                       ; изменяемый индекс LF-текста описания оснащения
                endmodule

                module SaveSlotState
Buffer          equ #983B                                                       ; существующий блок состояния длиной 512 байтов
FileDigit       equ #7534                                                       ; пятый символ физического FTrDosFileKey по 7530
SaveI           equ #7471                                                       ; операнд восстановления I обработчика записи
LoadI           equ #74FF                                                       ; операнд восстановления I обработчика чтения
SaveIndex       equ #7493                                                       ; изменяемый индекс рисователя пяти позиций записи
LoadIndex       equ #751C                                                       ; изменяемый индекс рисователя пяти позиций чтения
                endmodule

                module TrDosState
ReturnStub      equ #5CC2                                                       ; две команды POP AF и RET, установленные при подготовке полёта
LoadMode        equ #5CF9                                                       ; флаг, #00..#FE задают прямое чтение CODE, #FF выбирает другую ветвь
SearchKeyLength equ #5D06                                                       ; число сравниваемых байтов ключа, 9 включает имя и тип файла
Descriptor      equ #5CDD                                                       ; системный FTrDosEntry, начало имени и каталожного дескриптора
                endmodule

                module EquipmentTradeState
OwnedMode       equ #71EC                                                       ; полный режим, 0 покупка, любое ненулевое значение продажа
                endmodule

                module EquipmentListState
HoverArea       equ #7211                                                       ; слово операнда наведения, младший отступ и старший счётчик строк
KeySize         equ #72DD                                                       ; числовая характеристика L текущего ключа, 1..16
ItemIndex       equ #7228                                                       ; изменяемое слово индекса панели оснащения, штатно 38
RowCount        equ #7212                                                       ; старший байт LD DE наведения, число попыток с маркером 80
ShipOperand     equ #7306                                                       ; текущий тип корабля внутри LD A проверки четырёхбайтового набора
                endmodule

                module EquipmentListData
Prices          equ #9592                                                       ; слова цен, шаг два байта по полному индексу
                assert Prices == EquipmentPrices.Row00.Price
ShipSets        equ #9400                                                       ; четыре байта типов корабля на каждую строку
                assert ShipSets == EquipmentShipTypeSets.Row00.Type0
Weights         equ #95F0                                                       ; пары минимальной модели станции и байтового веса
                assert Weights == EquipmentWeights.Row00.Threshold
Quantities      equ #988E                                                       ; количества с инверсным кодированием и отдельным маркером 80
                endmodule

                module SecondaryEquipmentState
TopRow          equ #737D                                                       ; слово начального индекса в LD HL прокрутки
Row             equ #73D8                                                       ; младший байт LD DE и номер подсвеченной строки
RowCount        equ #73D9                                                       ; старший байт LD DE и число попыток печати
                assert TopRow == Station.ScrollSecondaryRows.ReadTop + 1
                assert Row == Station.TryDrawSecondaryList.Entry + 1
                assert RowCount == Row + 1
                endmodule

                module SecondaryEquipmentData
Quantities      equ #98F6                                                       ; байтовые количества второго набора
                assert Quantities == StationSecondaryQuantities.Item00.Code
                endmodule

                module CenteredItemDrawState
RegisterTarget  equ #C2F9                                                       ; операнд вызова регистрации, временно указывает на пустой RET
                assert RegisterTarget == Station.DrawCenteredItem.RegisterCall + 1
                endmodule

                module IntroTailState
ScanDest        equ #FF01                                                       ; адрес приёмника семи байтов из хвоста вступления
UnpackBody      equ #6E3C                                                       ; вход после получения PC и подготовки смещения потока
WriterTail      equ #68EE                                                       ; исходный NOP, при построении становится записью слова из HL
ProbeOffset     equ #0008                                                       ; смещение читаемого байта относительно выходного HL
ProbeValue      equ #0043                                                       ; значение для условия относительного перехода
PaperSample     equ #8157                                                       ; адрес записи PAPER, после переноса попадает в исходный bitmap
KeyByte         equ #5C08                                                       ; исходный байт ожидания после очистки
                endmodule

                module EquipmentListText
Headings        equ #EE19                                                       ; заголовки Наименование, Кол, Цена, Вес и Уст
Names           equ #EE57                                                       ; CR перед первым наименованием оснащения, имена разделены CR
                endmodule

                module WelcomePanelState
ItemIndex       equ #7956                                                       ; изменяемое слово индекса приветственного окна, штатно 45
                endmodule

                module WelcomeText
ModelLabels     equ #CCF3                                                       ; LF перед шестнадцатью подписями моделей станции
Template        equ #CD82                                                       ; четыре части приветствия с тремя разделителями вставок 01
                endmodule

                module ShipPanelState
PreviewIndex    equ #6878                                                       ; изменяемое слово индекса FInterfaceItem в LD HL рисователя просмотра
Selector        equ #6906                                                       ; 0 корабли, 1 скимеры, при 2..FF станционный и D3D выборы наборов расходятся
PendingRedraw   equ #68EB                                                       ; ненулевой операнд периодического входа запрашивает обновление списка и панелей
OwnedMode       equ #79DD                                                       ; полный режим, 0 покупка, любое ненулевое значение продажа
                endmodule

                module D3DClipState
HalfXLow        equ #DAE7                                                       ; существующий байтовый операнд границы, соседний байт сохраняется
HalfYLow        equ #DBA5                                                       ; существующий байтовый операнд границы, соседний байт сохраняется
MaxCorner       equ #E7DB                                                       ; существующее слово угла, старший X и младший Y
MinCorner       equ #E7BA                                                       ; существующее слово угла, старший X и младший Y
MaxXMinY        equ #E7D0                                                       ; существующее слово угла, старший X и младший Y
MinXMaxY        equ #E7C5                                                       ; существующее слово угла, старший X и младший Y
AfterMaxX       equ #DF7F                                                       ; существующий байтовый операнд границы, соседний байт сохраняется
AfterMaxY       equ #DF64                                                       ; существующий байтовый операнд границы, соседний байт сохраняется
MaxX0           equ #E613                                                       ; существующий байтовый операнд границы, соседний байт сохраняется
MaxX1           equ #E6E0                                                       ; существующий байтовый операнд границы, соседний байт сохраняется
MaxX2           equ #E6F3                                                       ; существующий байтовый операнд границы, соседний байт сохраняется
MaxX3           equ #E72E                                                       ; существующий байтовый операнд границы, соседний байт сохраняется
MaxX4           equ #E78B                                                       ; существующий байтовый операнд границы, соседний байт сохраняется
MinX0           equ #E5F4                                                       ; существующий байтовый операнд границы, соседний байт сохраняется
MinX1           equ #E695                                                       ; существующий байтовый операнд границы, соседний байт сохраняется
MinX2           equ #E6A8                                                       ; существующий байтовый операнд границы, соседний байт сохраняется
MinX3           equ #E73F                                                       ; существующий байтовый операнд границы, соседний байт сохраняется
MinX4           equ #E79C                                                       ; существующий байтовый операнд границы, соседний байт сохраняется
MaxY0           equ #E646                                                       ; существующий байтовый операнд границы, соседний байт сохраняется
MaxY1           equ #E69D                                                       ; существующий байтовый операнд границы, соседний байт сохраняется
MaxY2           equ #E6E8                                                       ; существующий байтовый операнд границы, соседний байт сохраняется
MaxY3           equ #E788                                                       ; существующий байтовый операнд границы, соседний байт сохраняется
MaxY4           equ #E799                                                       ; существующий байтовый операнд границы, соседний байт сохраняется
MaxY5           equ #E7AB                                                       ; существующий байтовый операнд границы, соседний байт сохраняется
MinY0           equ #E627                                                       ; существующий байтовый операнд границы, соседний байт сохраняется
MinY1           equ #E692                                                       ; существующий байтовый операнд границы, соседний байт сохраняется
MinY2           equ #E6DD                                                       ; существующий байтовый операнд границы, соседний байт сохраняется
MinY3           equ #E72B                                                       ; существующий байтовый операнд границы, соседний байт сохраняется
MinY4           equ #E73C                                                       ; существующий байтовый операнд границы, соседний байт сохраняется
MinY5           equ #E74E                                                       ; существующий байтовый операнд границы, соседний байт сохраняется
                endmodule

                module D3DPreviewState
ThirdCoordinate equ #CDC4                                                       ; третья координата во внутренних единицах слова, управление допускает 512..4095
                assert ThirdCoordinate == PreviewObjectHeader.Value.Third
ModelOffset     equ #CDC6                                                       ; байтовое смещение модели в исходной записи просмотра
                assert ModelOffset == PreviewObjectHeader.Value.ModelOffset
RowOperand      equ #E146                                                       ; изменяемый операнд LD A с компонентом строки
BaseOperand     equ #E148                                                       ; изменяемый операнд ADD A со смещением списка
                endmodule

                module PreviewLineTable
RowHigh         equ #C900                                                       ; страница старших байтов 256 адресов строк в текущем банке
RowLow          equ #CA00                                                       ; страница младших байтов адресов строк без начальной колонки
Column          equ #CB00                                                       ; страница 256 байтовых колонок с повтором по восемь
                endmodule

                module PreviewFaceHeaders
Quad0           equ #F0F0                                                       ; существующий байт заголовка грани в банке D3D 4
Quad1           equ #F382                                                       ; существующий байт заголовка грани в банке D3D 4
Quad2           equ #F434                                                       ; существующий байт заголовка грани в банке D3D 4
Quad3           equ #F4C4                                                       ; существующий байт заголовка грани в банке D3D 4
Quad4           equ #F144                                                       ; существующий байт заголовка грани в банке D3D 4
Quad5           equ #F266                                                       ; существующий байт заголовка грани в банке D3D 4
Quad6           equ #F31A                                                       ; существующий байт заголовка грани в банке D3D 4
Triangle0       equ #F2B7                                                       ; существующий байт заголовка грани в банке D3D 4
Triangle1       equ #F544                                                       ; существующий байт заголовка грани в банке D3D 4
Triangle2       equ #F548                                                       ; существующий байт заголовка грани в банке D3D 4
Triangle3       equ #F2BB                                                       ; существующий байт заголовка грани в банке D3D 4
Triangle4       equ #F1BE                                                       ; существующий байт заголовка грани в банке D3D 4
Triangle5       equ #F1DB                                                       ; существующий байт заголовка грани в банке D3D 4
                assert Quad0 == PreviewPrimitivesOrsan.Primitive1B
                assert Quad1 == PreviewPrimitivesKridon.Primitive0A
                assert Quad2 == PreviewPrimitivesAlgol.Primitive16
                assert Quad3 == PreviewPrimitivesProtos.Primitive10
                assert Quad4 == PreviewPrimitivesMemfis.Primitive0D
                assert Quad5 == PreviewPrimitivesBaros.Primitive13
                assert Quad6 == PreviewPrimitivesSofist.Primitive0D
                assert Triangle0 == PreviewPrimitivesFirs.Primitive09
                assert Triangle1 == PreviewPrimitivesFervest.Primitive14
                assert Triangle2 == PreviewPrimitivesFervest.Primitive15
                assert Triangle3 == PreviewPrimitivesFirs.Primitive0A
                assert Triangle4 == PreviewPrimitivesDominion.Primitive0A
                assert Triangle5 == PreviewPrimitivesDominion.Primitive10
                endmodule

                module ModelListState
Opcode          equ #67E0                                                       ; первый байт рисователя, 21 либо отключающий C9
ItemIndex       equ #67E1                                                       ; изменяемый индекс FInterfaceItem панели моделей
HoverRows       equ #67D2                                                       ; вычисленный старший байт LD DE наведения, исходно 30
                endmodule

                module CurrentModels
ShipIndex       equ #9849                                                       ; текущий индекс корабля для собственного ценового просмотра
SkimmerIndex    equ #984A                                                       ; текущий индекс скимера для собственного ценового просмотра
                endmodule

                module ModelDescriptionState
RowCount        equ #692B                                                       ; существующий операнд слова общей границы прокрутки описания
TopRow          equ #6933                                                       ; существующий операнд текущего 16-битного начала прокрутки
Opcode          equ #6945                                                       ; первый байт рисователя описания, 21 либо отключающий C9
ItemIndex       equ #6946                                                       ; изменяемый индекс FInterfaceItem панели описания
                endmodule

                module PreviewMultiplyState
ReturnTarget    equ #EB7C                                                       ; два байта изменяемого JP умножителя, адрес продолжения из входного DE
                endmodule

                module PreviewTransformState
InputFirst      equ #EB7F                                                       ; операнд первой исходной координаты, знаковое слово
InputSecond     equ #EB8D                                                       ; операнд второй исходной координаты, знаковое слово
InputThird      equ #EBA0                                                       ; операнд третьей исходной координаты, знаковое слово
ResultFirst     equ #DAF6                                                       ; рабочее слово принятого результата первой строки
ResultSecond    equ #DA38                                                       ; рабочее слово принятого результата второй строки
ResultThird     equ #DA16                                                       ; рабочее слово принятого результата третьей строки
Coeff11         equ #D567                                                       ; знаковый коэффициент строки 1 при координате 1
Coeff12         equ #D574                                                       ; знаковый коэффициент строки 1 при координате 2
Coeff13         equ #D586                                                       ; знаковый коэффициент строки 1 при координате 3
Coeff21         equ #D599                                                       ; знаковый коэффициент строки 2 при координате 1
Coeff22         equ #D5A6                                                       ; знаковый коэффициент строки 2 при координате 2
Coeff23         equ #D5B8                                                       ; знаковый коэффициент строки 2 при координате 3
Coeff31         equ #D5CB                                                       ; знаковый коэффициент строки 3 при координате 1
Coeff32         equ #D5D8                                                       ; знаковый коэффициент строки 3 при координате 2
Coeff33         equ #D5EA                                                       ; знаковый коэффициент строки 3 при координате 3
                endmodule

                module PreviewQueueState
Head            equ #CF02                                                       ; младший индекс головы активной очереди, 1 обозначает пустую
NextFree        equ #CF03                                                       ; свободный индекс с шагом 14, FC завершает обход объектов
Flags           equ #CEFA                                                       ; флаги подготавливаемого узла, бит 7 участвует в выборе ключа
ModelOffset     equ #CEFB                                                       ; рабочее смещение указателя модели подготавливаемого узла
AngleFirst      equ #C21E                                                       ; первый параметр ориентации подготавливаемого узла
AngleSecond     equ #C21F                                                       ; второй параметр ориентации подготавливаемого узла
AngleThird      equ #C220                                                       ; третий параметр ориентации подготавливаемого узла
                endmodule

                module PreviewBoundsState
FirstSkip       equ #EDC4                                                       ; операнд первого JR масштаба, заранее получает 6-b
SecondSkip      equ #EDFD                                                       ; операнд второго JR масштаба, заранее получает 6-b
                endmodule

                module PreviewQueueBuildState
RomLoop         equ #ED34                                                       ; операнд ADD A, 2 выполняется как LD (BC), A при чтении #AFF3 вместо заголовка
RawFirst        equ #CEFC                                                       ; последняя прочитанная первая координата записи
RawSecond       equ #CEFE                                                       ; последняя прочитанная вторая координата
RawThird        equ #CF00                                                       ; последняя прочитанная третья координата
SavedSP         equ #EEEF                                                       ; операнд LD SP восстановления настоящего CPU-стека
SizeSkip        equ #ED5C                                                       ; операнд первого JR масштаба, получает 6-b
                endmodule

                module PreviewModelMatrixState
Coeff11         equ #D561                                                       ; изменяемый байтовый операнд матрицы модели 11
Coeff21         equ #D563                                                       ; изменяемый байтовый операнд матрицы модели 21
Coeff31         equ #D565                                                       ; изменяемый байтовый операнд матрицы модели 31
Coeff12         equ #D5FD                                                       ; изменяемый байтовый операнд матрицы модели 12
Coeff22         equ #D5FF                                                       ; изменяемый байтовый операнд матрицы модели 22
Coeff32         equ #D601                                                       ; изменяемый байтовый операнд матрицы модели 32
Coeff13         equ #D6A9                                                       ; изменяемый байтовый операнд матрицы модели 13
Coeff23         equ #D6AB                                                       ; изменяемый байтовый операнд матрицы модели 23
Coeff33         equ #D6AD                                                       ; изменяемый байтовый операнд матрицы модели 33
                endmodule

                module PreviewMatrixComposeState
Scene11         equ #D567                                                       ; байтовый операнд сцены или итоговой матрицы 11
Scene12         equ #D574                                                       ; байтовый операнд сцены или итоговой матрицы 12
Scene13         equ #D586                                                       ; байтовый операнд сцены или итоговой матрицы 13
Scene21         equ #D599                                                       ; байтовый операнд сцены или итоговой матрицы 21
Scene22         equ #D5A6                                                       ; байтовый операнд сцены или итоговой матрицы 22
Scene23         equ #D5B8                                                       ; байтовый операнд сцены или итоговой матрицы 23
Scene31         equ #D5CB                                                       ; байтовый операнд сцены или итоговой матрицы 31
Scene32         equ #D5D8                                                       ; байтовый операнд сцены или итоговой матрицы 32
Scene33         equ #D5EA                                                       ; байтовый операнд сцены или итоговой матрицы 33
Coeff11         equ #D8C1                                                       ; байтовый операнд сцены или итоговой матрицы 11
Coeff12         equ #D8D1                                                       ; байтовый операнд сцены или итоговой матрицы 12
Coeff13         equ #D8C9                                                       ; байтовый операнд сцены или итоговой матрицы 13
Coeff21         equ #D8D9                                                       ; байтовый операнд сцены или итоговой матрицы 21
Coeff22         equ #D8E9                                                       ; байтовый операнд сцены или итоговой матрицы 22
Coeff23         equ #D8E1                                                       ; байтовый операнд сцены или итоговой матрицы 23
Coeff31         equ #D8F1                                                       ; байтовый операнд сцены или итоговой матрицы 31
Coeff32         equ #D901                                                       ; байтовый операнд сцены или итоговой матрицы 32
Coeff33         equ #D8F9                                                       ; байтовый операнд сцены или итоговой матрицы 33
                endmodule

                module PreviewProjectionScaleState
DepthSkip       equ #DA20                                                       ; операнд JR масштаба глубины
FirstAxisSkip   equ #DA3B                                                       ; операнд JR масштаба первой проектируемой координаты
SecondAxisSkip  equ #DAF9                                                       ; операнд JR масштаба второй проектируемой координаты
                endmodule

                module PreviewPerspectiveState
SecondOutput    equ #DBB6                                                       ; операнд второго результата перед PUSH HL
PreserveTarget  equ #DBC0                                                       ; операнд адреса повторной записи прежнего слова по входному SP-6
                endmodule

                ; временные разделители DrawPreviewPrices при выходе за ценовой список
                module PreviewPricePatch
InitOffset      equ #D8A3                                                       ; адрес установки NextOffset перед первой группой, индекс корабля 11
SaveOffset      equ #DA0E                                                       ; адрес сохранения NextOffset после группы, индекс корабля 12
ReadOffset      equ #DF4D                                                       ; адрес чтения NextOffset для отсечения, индекс корабля 13
Coeff11High     equ #EC35                                                       ; адрес старшего байта Coeff11, индекс корабля 16
HeadKeyHigh     equ #EE54                                                       ; смещение старшего байта SecondInput от IX, индекс корабля 17
NextKeyHigh     equ #EE86                                                       ; смещение старшего байта SecondInput от IY, индекс корабля 18
                endmodule

                module PreviewVertexGroupState
PackedFirst     equ #D910                                                       ; операнд первой упакованной пары произведений
PackedSecond    equ #D913                                                       ; операнд второй упакованной пары произведений
PackedThird     equ #D916                                                       ; операнд третьей упакованной пары произведений
DepthFirst      equ #D956                                                       ; операнд первого произведения третьей компоненты
DepthSecond     equ #D955                                                       ; операнд второго произведения третьей компоненты
DepthThird      equ #D953                                                       ; операнд третьего произведения третьей компоненты
OffsetTarget    equ #D843                                                       ; младший байт адреса NextOffset в LD (nn), A, при индексе корабля 10 временно получает LF
NextOffset      equ #D90D                                                       ; младший байт LD SP страницы C6, следующий свободный индекс
SavedSP         equ #DA11                                                       ; операнд восстановления CPU-SP после генерации группы
PackedVertex0   equ #D97A                                                       ; операнд двух упакованных осей комбинации 0
PackedVertex1   equ #D9AE                                                       ; операнд двух упакованных осей комбинации 1
PackedVertex3   equ #D9BB                                                       ; операнд двух упакованных осей комбинации 3
PackedVertex2   equ #D9CA                                                       ; операнд двух упакованных осей комбинации 2
PackedVertex5   equ #D9EF                                                       ; операнд двух упакованных осей комбинации 5
PackedVertex4   equ #D9FC                                                       ; операнд двух упакованных осей комбинации 4
PackedVertex6   equ #D9D5                                                       ; операнд двух упакованных осей комбинации 6
PackedVertex7   equ #D9E2                                                       ; операнд двух упакованных осей комбинации 7
DepthVertex5    equ #D9F2                                                       ; операнд третьей компоненты комбинации 5
DepthVertex4    equ #D9FF                                                       ; операнд третьей компоненты комбинации 4
DepthVertex6    equ #D9D8                                                       ; операнд третьей компоненты комбинации 6
DepthVertex7    equ #D9E5                                                       ; операнд третьей компоненты комбинации 7
                endmodule

                module PreviewPlanarProductsState
CosFirst        equ #D861                                                       ; операнд косинуса для первого входного параметра
SinFirst        equ #D869                                                       ; операнд синуса для третьего входного параметра
SinSecond       equ #D871                                                       ; операнд синуса, отрицаемого перед умножением первого параметра
CosSecond       equ #D87B                                                       ; операнд косинуса для третьей компоненты третьего параметра
                endmodule

                module PreviewEdgeRasterState
MaskOffset      equ #DE34                                                       ; операнд младшего адреса таблицы масок, B0 либо B8
LeftFlatOp      equ #DE66                                                       ; изменяемый opcode пиксельной операции ветви LeftFlat
LeftFlatJump    equ #DE69                                                       ; изменяемый opcode границы байта ветви LeftFlat
LeftSteepOp     equ #DEA5                                                       ; изменяемый opcode пиксельной операции ветви LeftSteep
LeftSteepJump   equ #DEBF                                                       ; изменяемый opcode границы байта ветви LeftSteep
RightFlatOp     equ #DEE2                                                       ; изменяемый opcode пиксельной операции ветви RightFlat
RightFlatJump   equ #DEE5                                                       ; изменяемый opcode границы байта ветви RightFlat
RightSteepOp    equ #DF21                                                       ; изменяемый opcode пиксельной операции ветви RightSteep
RightSteepJump  equ #DF3B                                                       ; изменяемый opcode границы байта ветви RightSteep
                endmodule

                module PreviewPolygonState
PatternDelta    equ #D20C                                                       ; операнд XOR для смены шаблона строки
LeftSubtract    equ #D223                                                       ; вычитаемая дробная часть левого шага
LeftHeight      equ #D227                                                       ; восстанавливаемый период левой ошибки
RightSubtract   equ #D22F                                                       ; вычитаемая дробная часть правого шага
RightHeight     equ #D233                                                       ; восстанавливаемый период правой ошибки
CurrentRow      equ #D239                                                       ; операнд загрузки текущей строки контура
LastRow         equ #D23B                                                       ; исключённая нижняя строка всего контура
LeftEndRow      equ #D23F                                                       ; строка смены левого ребра
RightEndRow     equ #D243                                                       ; строка смены правого ребра
ColumnBase      equ #D257                                                       ; операнд начальной байтовой колонки экрана
SavedStack      equ #D27E                                                       ; операнд восстановления CPU-SP перед POP HL и RET
UpdateLeft      equ #D28C                                                       ; существующий вход обновления левой цепочки
SelectRight     equ #D282                                                       ; существующий JP к обновлению правой цепочки
                endmodule

                module PreviewPolygonEdgeState
LeftVertex      equ #D290                                                       ; операнд указателя строкового байта начала левого ребра
RightVertex     equ #D358                                                       ; операнд указателя строкового байта начала правого ребра
LastIndex       equ #D35F                                                       ; операнд последнего нечётного индекса строки контура в странице C8
                endmodule

                module PreviewPolygonPrepState
FirstRowLow     equ #D4C7                                                       ; операнд OR младшего адреса начальной экранной строки
                endmodule

                module HelpTextState
RecordOperand   equ #DB01                                                       ; банк 7, байт номера LF-записи внутри LD A индексатора HELP
                endmodule

                module HelpPanelState
HoverRows       equ #6A4C                                                       ; слово DE обработчика наведения, E отступ, D текущее число видимых строк
TextIndex       equ #69A9                                                       ; слово индекса FInterfaceItem внутри LD HL рисователя текста справки
ContentsIndex   equ #6A5C                                                       ; слово индекса FInterfaceItem внутри LD HL рисователя разделов
TopLine         equ #699D                                                       ; слово верхней визуальной строки внутри LD HL действия панели
ContentsTop     equ #6A15                                                       ; слово верхнего CR-заголовка внутри LD HL действия списка
VisibleTitles   equ #6A4D                                                       ; байт D операнда LD DE обработчика наведения списка разделов
LineCount       equ #6995                                                       ; слово числа строк HELP внутри LD HL действия панели справки
                endmodule

                module EnvironmentPanelState
ItemIndex       equ #6BA6                                                       ; слово индекса FInterfaceItem в LD HL рисователя среды
TopRow          equ #6B23                                                       ; полный индекс начальной подписи и значения в действии среды
RowCount        equ #6B90                                                       ; байт D обработчика наведения, число обработанных значений
HoverRows       equ #6B8F                                                       ; слово DE обработчика наведения, E отступ, D число строк
                endmodule

                module GameSettingsPanelState
ItemIndex       equ #7638                                                       ; слово индекса FInterfaceItem в LD HL рисователя игры
TopRow          equ #75D3                                                       ; полный индекс начальной подписи и значения в действии игры
RowCount        equ #7622                                                       ; байт D обработчика наведения, число обработанных значений
HoverRows       equ #7621                                                       ; слово DE обработчика наведения, E отступ, D число строк
                endmodule


                module ContractMapState
Cursor          equ #7CCC                                                       ; изменяемое слово LD HL выбора контракта, исходно MapAuxiliaryCodes.State
                endmodule


                include "Music.inc"


                ; существующий изменяемый операнд в банке 1, память не выделяется
                module ControlsTextQueueState
WriteCursor     equ #EC5D                                                       ; адрес следующего проверяемого элемента в LD HL, nn
                endmodule


                ; существующие операнды банка 1, память не выделяется
                module ControlsTextDisplayState
ActiveString    equ #ECA3                                                       ; указатель следующего байта активной строки
ReadCursor      equ #ECAA                                                       ; последний прочитанный элемент очереди
TextColumn      equ #EFD6                                                       ; байтовая колонка следующего знака
SavedScrollSP   equ #EFC1                                                       ; входной SP на время экранных POP и PUSH
                endmodule


                ; существующее состояние, память не выделяется
                module ControlsBcdCounterState
RotateGate      equ #F10E                                                       ; сохраняемый вращаемый байт в операнде LD A
LowPairs        equ #9BBF                                                       ; две младшие BCD-пары в порядке L, H
                assert LowPairs == ActionFlightCounter.Value.Low
HighPairs       equ #9BBD                                                       ; две старшие BCD-пары в порядке E, D
                assert HighPairs == ActionFlightCounter.Value.MidHigh
                endmodule


                ; существующее состояние, память не выделяется
                module ControlsMarkerState
Position        equ #9B19                                                       ; положение маркера, смещение по битам в линейном буфере
                endmodule


                ; существующее состояние, память не выделяется
                module ControlsBufferCopyState
SavedStack      equ #CA8A                                                       ; слово SP в исходном LD SP, nn
RemainingPages  equ #CA84                                                       ; счётчик в исходном LD A, nn
                endmodule


                ; существующее состояние, память не выделяется
                module ControlsBufferPointsState
Seed            equ #CA8F                                                       ; слово состояния в исходном операнде LD BC, nn
                endmodule


                ; существующие страницы общей RAM, содержимое строится при загрузке Action
                module BufferBitmapTables
RowHigh         equ #9400                                                       ; 256 исходных байтов соответствующей страницы
RowLow          equ #9500                                                       ; 256 исходных байтов соответствующей страницы
ColumnByte      equ #9600                                                       ; 256 исходных байтов соответствующей страницы
ColumnMask      equ #9700                                                       ; 256 исходных байтов соответствующей страницы
                endmodule


                ; существующее состояние, память не выделяется
                module ControlsSpanMasksState
SavedB          equ #D18A                                                       ; существующий временный байт сохранения B
                endmodule


                ; существующее состояние, память не выделяется
                module ControlsPointRespawnState
PositivePhase   equ #CE17                                                       ; фазовый байт входа при неотрицательном индексе
PositiveStep    equ #CE1E                                                       ; ненулевой шаг входа при неотрицательном индексе
PositiveYOffset equ #CE31                                                       ; смещение Y первой ветви этого входа
NegativePhase   equ #CE5E                                                       ; фазовый байт входа при отрицательном индексе
NegativeStep    equ #CE65                                                       ; ненулевой шаг входа при отрицательном индексе
NegativeYOffset equ #CE78                                                       ; смещение Y первой ветви этого входа
                endmodule


                ; существующее состояние, память не выделяется
                module ControlsPointMotionState
YControl        equ #9B95                                                       ; управление проходом Y
                assert YControl == ActionFlightControls.Value.YControl
XControl        equ #9B96                                                       ; управление проходом X
                assert XControl == ActionFlightControls.Value.XControl
TurnControl     equ #9B97                                                       ; отрицание задаёт индекс синусоиды
                assert TurnControl == ActionFlightControls.Value.TurnControl
YWrapOffset     equ #CB2B                                                       ; исходное нулевое смещение нового Y
XWrapOffset     equ #CBC4                                                       ; исходное нулевое смещение нового X
YCosCoeff       equ #CC7E                                                       ; операнд косинуса для нового Y
XSinCoeff       equ #CCD2                                                       ; операнд синуса для нового Y
XCosCoeff       equ #CD49                                                       ; операнд косинуса для нового X
YNegSinCoeff    equ #CD9D                                                       ; операнд отрицательного синуса для нового X
YRespawnCall    equ #CD31                                                       ; операнд CALL при недопустимом Y
XRespawnCall    equ #CDFC                                                       ; операнд CALL при недопустимом X
TurnYStore      equ #CE0B                                                       ; отложенный новый Y, операнд LD (HL), n
                endmodule


                ; существующее состояние, память не выделяется
                module ControlsEvenSpanState
TailOffset      equ #CEB4                                                       ; изменяемое знаковое смещение JR
Direction       equ #D18B                                                       ; направление строк большого круга, Z установлен при движении вверх
                assert Direction == ControlsCircleWork.Value.Direction
                endmodule


                ; существующее состояние, память не выделяется
                module ControlsInteriorRowsState
Mode            equ #D18C                                                       ; общий байт режима, его нулевое состояние возвращается в Z
RowStep         equ #D5B5                                                       ; операнд LD DE, nn, шаг строки -32 либо 32
BoundaryLimit   equ #D600                                                       ; операнд CP, верхняя либо нижняя граница страницы
BoundaryBranch  equ #D601                                                       ; сам код JR C либо JR NC после проверки границы
                endmodule


                ; существующее состояние, память не выделяется
                module ControlsSquaresState
SquareDiff      equ #D188                                                       ; рабочее слово D*D-A*A-Carry по модулю 65536
                endmodule


                ; существующее состояние, память не выделяется
                module ControlsRasterStepState
SavedSP         equ #D186                                                       ; указатель сохранённого AF и внешнего возврата рисователя
                endmodule


                ; существующее состояние, память не выделяется
                module ControlsSmallBodiesState
Mode            equ #CEF9                                                       ; исходный режим, принимаются только 0..3
                assert Mode == ControlsBodyDrawMode.Value.Mode
Pattern         equ #D240                                                       ; два байта рисунка и XOR-чередования, операнд LD IX, nn
LeftMask        equ #DA83                                                       ; изменяемый операнд старшего байта выровненной маски
                endmodule


                ; существующее состояние, память не выделяется
                module ControlsCircleSetupState
WorkY           equ #D181                                                       ; младший байт исходной рабочей пары Y и X
WorkX           equ #D182                                                       ; старший байт исходной рабочей пары Y и X
CenterY         equ #D183                                                       ; байтовая строка центра в подготовителях края
SectionRadius   equ #D185                                                       ; байт сечения, загружаемый в альтернативный E
                endmodule


                ; существующее состояние, память не выделяется
                module ControlsCircleSpanState
CenterX         equ #D184                                                       ; байтовая горизонтальная координата центра сечения
                endmodule


                ; существующее состояние, память не выделяется
                module ControlsWordRandomState
First           equ #9B15                                                       ; первое слово состояния, получает прежнее Second
Second          equ #9B17                                                       ; второе слово состояния, результат двухсловной рекурсии
                endmodule


                ; существующее состояние, память не выделяется
                module ControlsParameterTablesState
SeedFirst       equ #9BC1                                                       ; первое слово зерна из существующего контекста
                assert SeedFirst == ActionParameterSeeds.Value.SeedFirst
SeedSecond      equ #9BC3                                                       ; второе слово зерна из существующего контекста
                assert SeedSecond == ActionParameterSeeds.Value.SeedSecond
StepControl     equ #9BC5                                                       ; управляющий байт числа шагов генератора
                assert StepControl == ActionParameterSeeds.Value.StepControl
SeedIndex       equ #688B                                                       ; число широких векторов, BuildParameterTables задаёт свёртку 0..6, операнд LD A по 688A
Parameters      equ #9BA4                                                       ; пятнадцать последовательных вычисляемых байтов
                assert Parameters == ActionParameterSet.Value.Link1ABaseLimit
ClassLimits     equ #7B97                                                       ; первый из девяти операндов CP выбора класса ScheduleSpawn, шаг шесть
                endmodule


                ; существующее состояние, память не выделяется
                module ActionApplyParametersState
Link1ABaseLimit equ #F79C                                                       ; поле 00, базовый порог связи 1A, используется при сброшенном бите 3
OtherLinkLimit  equ #F798                                                       ; поле 02, порог CheckRecordEffectThreshold при LinkedIndex, отличном от 1A
RegenPhaseStep  equ #A968                                                       ; поле 03, шаг фазы восстановления первой шкалы, адрес изменяемого операнда A968
PairedLineStep  equ #63B9                                                       ; поле 04, шаг фазового допуска RequestPairedAimLines
ThirdGaugeStep  equ #A8B5                                                       ; поле 05, шаг фазы повышения третьей шкалы, адрес изменяемого операнда A8B5
SpawnLowLimit   equ #7B6B                                                       ; поле 06, начальный порог младшего байта потока 0 в ScheduleSpawn
SpawnBiasBase   equ #6874                                                       ; поле 06, база последующего пересчёта SpawnLowLimit в UpdateBodyMotion
Class0RLimit    equ #6615                                                       ; поле 07, изменяемый операнд CP аппаратного R в ConfigureClass0Link
RandomLowLimit  equ #E6E7                                                       ; поле 08, изменяемый операнд CP младшего байта Stream10 в FindFilteredRecordOrPlayer
LinkedRLimit    equ #E823                                                       ; поле 09, порог R обратной связи в CheckAndToggleLinkedOverlay
Class3RLimit    equ #65E5                                                       ; поле 0A, изменяемый операнд CP аппаратного R в ConfigureClass3Link
SavedLowLimit   equ #79A4                                                       ; поле 0B, нижний предел младшего байта сохранённого слова с верхним байтом 23
SpawnValueMask  equ #7E07                                                       ; поле 0C, маска OR кандидата EffectReserve в обоих создателях, адрес изменяемого операнда 7E07
SpawnValueCap   equ #7E09                                                       ; поле 0D, исключённый верхний предел EffectReserve, ноль даёт FF, адрес изменяемого операнда 7E09
SpawnField11    equ #7DE4                                                       ; поле 0E, значение Unknown11 после непересекающихся случайных масок, адрес изменяемого операнда 7DE4
                endmodule


                ; существующее состояние, память не выделяется
                module ControlsGlyphIndicatorsState
RestoreSP       equ #E089                                                       ; изменяемый операнд LD SP, nn по E088, заполняется входным SP
                endmodule


                ; существующие изменяемые операнды частичного RET-диспетчера, память не выделяется
                module ControlsRasterReturnsState
EntryIndex      equ #E2BC                                                       ; операнд LD A, n по E2BB, после выбора содержит младшую тетраду
RepeatIndex     equ #E471                                                       ; операнд LD A, n по E470, полный последующий алгоритм ещё не разобран
                endmodule


                ; существующее состояние, память не выделяется
                module ActionPanelGaugesState
BlinkPhase      equ #A92D                                                       ; вращаемая маска мигания, разряд 0 включает цвет #35 и запрос потока B
BlinkAttr       equ #5A1C                                                       ; атрибут мигающей ячейки панели, строка 16, столбец 28
ModeAttr        equ #5A1A                                                       ; атрибут режима панели, строка 16, столбец 26
FirstRequest    equ #664A                                                       ; операнд первого LD A, n, ненулевой код запрашивает обновление первой шкалы
SecondRequest   equ #665C                                                       ; операнд второго LD A, n, запрос сохраняется после обновления
ThirdRequest    equ #666B                                                       ; операнд третьего LD A, n, сбрасывается после вывода
FourthRequest   equ #667D                                                       ; операнд четвёртого LD A, n, сбрасывается после вывода
FifthRequest    equ #668E                                                       ; операнд пятого LD A, n, сбрасывается после вывода
SixthRequest    equ #669F                                                       ; операнд шестого LD A, n, сбрасывается перед расчётом значения
Temperature     equ #6682                                                       ; температура при сближении со звездой, операнд LD A, n четвёртой шкалы
PlanetProximity equ #6693                                                       ; показатель сближения с планетой, операнд LD A, n пятой шкалы
FirstValue      equ #A794                                                       ; уровень защиты игрока SHILD, источник первой шкалы
                assert FirstValue == ActionPanelFirstLevel.Value.Value
LaserReserve    equ #A8BC                                                       ; запас команды «Лазер» в делениях третьей шкалы, операнд LD A, n в UpdateFrame
SpeedWord       equ #A78F                                                       ; знаковая скорость, масштабирует вектор движения и задаёт шестую шкалу
                assert SpeedWord == ActionPanelSignedWord.Value.Value
                endmodule


                ; существующее состояние, память не выделяется
                module ActionNearZeroWordState
EnabledCode     equ #6EAD                                                       ; операнд LD A, n, ноль запрещает обработку, ненулевой код допускает
                endmodule


                ; существующий операнд задержки команд, память не выделяется
                module ActionMissileLaunchState
CommandDelay    equ #A85F                                                       ; операнд LD A, n в UpdateFrame, проверка с имеющимся кодом цели записывает 5
                endmodule


                ; существующие слова изменяемого кода банка 0, память не выделяется
                module ActionPatchSwapState
Pair0A          equ #CB8B                                                       ; операнд LD A, n и следующий байт кода, полное слово обмена
Pair0B          equ #CB54                                                       ; операнд LD A, n и следующий байт кода, полное слово обмена
Pair1A          equ #CBD8                                                       ; операнд LD A, n и следующий байт кода, полное слово обмена
Pair1B          equ #CB6F                                                       ; операнд LD A, n и следующий байт кода, полное слово обмена
Pair2A          equ #CBEE                                                       ; операнд LD A, n и следующий байт кода, полное слово обмена
Pair2B          equ #CBBC                                                       ; операнд LD A, n и следующий байт кода, полное слово обмена
                endmodule


                ; разнесённые исходные операнды и выходы, память не выделяется
                module ActionPatchedVectorState
Input0          equ #AF48                                                       ; существующее слово переходного вычислителя
Input1          equ #AF56                                                       ; существующее слово переходного вычислителя
Input2          equ #AF69                                                       ; существующее слово переходного вычислителя
Output0         equ #D9B6                                                       ; существующее слово переходного вычислителя
Output1         equ #D7C4                                                       ; существующее слово переходного вычислителя
Output2         equ #D7A2                                                       ; существующее слово переходного вычислителя
SavedIX         equ #AFF1                                                       ; существующее слово переходного вычислителя
                endmodule

                ; исходные байтовые коэффициенты ACTION банка 0
                module ActionPatchedVectorCoeffs
C00             equ #CB3E                                                       ; signed8, исходный 80 даёт нулевой модуль
C01             equ #CB54                                                       ; signed8, исходный 80 даёт нулевой модуль
C02             equ #CB6F                                                       ; signed8, исходный 80 даёт нулевой модуль
C10             equ #CB8B                                                       ; signed8, исходный 80 даёт нулевой модуль
C11             equ #CBA1                                                       ; signed8, исходный 80 даёт нулевой модуль
C12             equ #CBBC                                                       ; signed8, исходный 80 даёт нулевой модуль
C20             equ #CBD8                                                       ; signed8, исходный 80 даёт нулевой модуль
C21             equ #CBEE                                                       ; signed8, исходный 80 даёт нулевой модуль
C22             equ #CC09                                                       ; signed8, исходный 80 даёт нулевой модуль
                endmodule


                ; существующий операнд восстановления настоящего SP
                module ActionVectorWrapperState
SavedSP         equ #AD08                                                       ; значение SP после PUSH IX и PUSH IY, память не выделяется
                endmodule


                ; существующий непосредственный байт инициализации EffectReserve
                module ActionMissileCreateState
InitParameter   equ #612E                                                       ; четвёртый байт LD (IY+d), n, память не выделяется
                endmodule

                ; исходный операнд AY-потребителя ACTION банка 0
                module ActionAyEffectState
CursorA         equ #ECA9                                                       ; операнд LD HL, nn по ECA8, поток канала A, не Controls банка 1
                endmodule


                ; существующее состояние, память не выделяется
                module ActionAyEffectsState
CursorB         equ #ECF6                                                       ; операнд LD HL, nn по ECF5, поток канала B, банк 0
ChannelCLevel   equ #ED83                                                       ; операнд LD A, n по ED82, исходный байт уровня C до деления на два
                endmodule


                ; существующее состояние, память не выделяется
                module ActionRecordLinkEventState
PendingRecord   equ #635C                                                       ; операнд LD HL, nn по 635B, CaptureProjectedRecord записывает сюда HL'
                endmodule


                ; существующие операнды локальной проверки двух допусков
                module ActionProjectedCaptureState
Gate            equ #E310                                                       ; ненулевой байт запрещает запись результата
Limit           equ #E331                                                       ; беззнаковое слово допуска обеих осей
ProjectedX      equ #E33A                                                       ; слово второй координаты до signed8-поправки
                endmodule


                ; исходные раздельные страницы генерируемого логарифма, память не выделяется
                module ActionLogarithmTable
LowPage         equ #9100                                                       ; младшие байты T[0..255]
HighPage        equ #9200                                                       ; старшие байты T[0..255]
                endmodule


                ; исходные страницы генерируемой таблицы, память не выделяется
                module ActionExponentialTable
Values          equ #9300                                                       ; 256 физических байтов приближённой экспоненты
                endmodule


                ; существующее состояние, память не выделяется
                module ActionLogRatioState
ShiftFraction   equ #AF14                                                       ; изменяемое смещение JR NZ по AF13, обычные значения 0..7
ShiftInteger    equ #AF2F                                                       ; изменяемое смещение JR NZ по AF2E, обычные значения 0..7
                endmodule


                ; существующие операнды масштаба заголовка, память не выделяется
                module ActionScaleHeaderState
SizeSkip        equ #E1C8                                                       ; смещение первого JR, число пропущенных удвоений
FirstAxisSkip   equ #E232                                                       ; смещение следующего JR первой оси
SecondAxisSkip  equ #E26B                                                       ; смещение следующего JR второй оси
ScaledBound     equ #E2C5                                                       ; операнд LD HL, nn, результат масштабирования мантиссы
                endmodule


                ; существующие маска и операнды проекционного отбора, память не выделяется
                module ActionProjectedBoundsState
CompanionMask   equ #E021                                                       ; полный байт маски, AND с Gate, игровой смысл ещё не установлен
AbsoluteX       equ #E372                                                       ; операнд LD BC, nn в E371, модуль отношения X
AbsoluteY       equ #E375                                                       ; операнд LD DE, nn в E374, модуль отношения Y
                endmodule


                ; исходный байт выбора продолжения после граничного отбора
                module ActionProjectionClipState
SkipDetail      equ #6F59                                                       ; 00 допускает E299, полный ненулевой байт переводит E40F
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionScaledVectorState
Component0      equ #E5B3                                                       ; операнд LD DE, nn по E5B2, первая масштабированная компонента
Component1      equ #E5D2                                                       ; операнд LD DE, nn по E5D1, вторая масштабированная компонента
Component2      equ #E5ED                                                       ; операнд LD DE, nn по E5EC, третья масштабированная компонента
                endmodule


                ; исходные байты обработчика близкой записи, память не выделяется
                module ActionCloseRecordState
InhibitCode     equ #E507                                                       ; операнд LD A, n, 00 допускает корневой вход, ненулевой байт запрещает
                endmodule


                ; исходные состояние точки и изменяемый запрос, память не выделяется
                module ActionAimFollowState
Position        equ #9B19                                                       ; два байта X и Y сопровождающей точки
Request         equ #AA8E                                                       ; операнд LD A, n по AA8D, ненулевой запрос назначения цели
                endmodule


                ; существующее состояние, память не выделяется
                module ActionRenderQueueInsertState
Head            equ #9BA1                                                       ; младший байт головы страницы 8F, 01 конец цепочки
                assert Head == ActionRenderQueueCursor.Value.Head
FreeOffset      equ #9BA2                                                       ; свободное смещение с шагом 14, FC буфер исчерпан
                assert FreeOffset == ActionRenderQueueCursor.Value.FreeOffset
HeaderWord0     equ #9B8D                                                       ; снимок ModeBits в low и ModelByteOffset в high, переносится через HeaderWord0 узла очереди
                assert HeaderWord0 == ActionRenderHeader.Value.ModeBits
PhasePair       equ #9B12                                                       ; слово Phase0/Phase1, low и high физической FRenderPhases
Phase2          equ #9B14                                                       ; третий байт физической FRenderPhases
                endmodule


                ; существующее состояние, память не выделяется
                module ActionRenderQueueControlState
SavedEntrySP    equ #E4A7                                                       ; операнд LD SP, nn по E4A6, исходный стек всего обхода
SavedNodeSP     equ #E4D6                                                       ; операнд LD SP, nn по E4D5, стек со словом указателя узла
                endmodule


                ; раздельные существующие операнды коэффициентов и три исходные фазы
                module ActionRenderCoefficientsState
Coeff11         equ #CB38                                                       ; непосредственный байт коэффициента следующего вычислителя
Coeff21         equ #CB3A                                                       ; непосредственный байт коэффициента следующего вычислителя
Coeff31         equ #CB3C                                                       ; непосредственный байт коэффициента следующего вычислителя
Coeff12         equ #CC25                                                       ; непосредственный байт коэффициента следующего вычислителя
Coeff22         equ #CC27                                                       ; непосредственный байт коэффициента следующего вычислителя
Coeff32         equ #CC29                                                       ; непосредственный байт коэффициента следующего вычислителя
Coeff13         equ #CD22                                                       ; непосредственный байт коэффициента следующего вычислителя
Coeff23         equ #CD24                                                       ; непосредственный байт коэффициента следующего вычислителя
Coeff33         equ #CD26                                                       ; непосредственный байт коэффициента следующего вычислителя
                endmodule


                ; существующее состояние, память не выделяется
                module ActionRenderMatrixState
Coeff11         equ #D5FC                                                       ; непосредственный байт LD A, n следующего преобразования
Coeff12         equ #D61E                                                       ; непосредственный байт LD A, n следующего преобразования
Coeff13         equ #D60D                                                       ; непосредственный байт LD A, n следующего преобразования
Coeff21         equ #D62F                                                       ; непосредственный байт LD A, n следующего преобразования
Coeff22         equ #D651                                                       ; непосредственный байт LD A, n следующего преобразования
Coeff23         equ #D640                                                       ; непосредственный байт LD A, n следующего преобразования
Coeff31         equ #D662                                                       ; непосредственный байт LD A, n следующего преобразования
Coeff32         equ #D684                                                       ; непосредственный байт LD A, n следующего преобразования
Coeff33         equ #D673                                                       ; непосредственный байт LD A, n следующего преобразования
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionObjectCopyState
Buffer          equ #9F1C                                                       ; существующий рабочий буфер потока OBJECT3D, не новая область памяти
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionPerspectiveState
DepthDec        equ #D7E6                                                       ; вход в DEC (HL) через второй байт SLL L, JR по #D7AB при показателе #CD
AxisDecNear     equ #D9F5                                                       ; вход в DEC (HL) через второй байт SLL L, JR по #D9B8 при показателе #CB
AxisDecFar      equ #DA32                                                       ; вход в DEC (HL) через второй байт SLL L, JR по #D9B8 при показателе #8E
DepthShiftSkip  equ #D7AC                                                       ; изменяемый JR глубины, допустимое смещение 6-exponent от 0 до 5
FirstShiftSkip  equ #D7C7                                                       ; изменяемый JR первой координаты, тот же показатель масштаба
SecondShiftSkip equ #D9B9                                                       ; изменяемый JR второй координаты, тот же показатель масштаба
SavedDepth      equ #D9C3                                                       ; операнд LD DE, nn перед делением второй координаты
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionVertexGroupState
NextOffset      equ #D699                                                       ; младший байт рабочего SP страницы 8E, сохраняется только младший байт результата
PackedFirst     equ #D69C                                                       ; первая пара локальных координат, младшая первая ось и старшая вторая
PackedSecond    equ #D69F                                                       ; вторая пара локальных координат
PackedThird     equ #D6A2                                                       ; третья пара локальных координат
DepthFirst      equ #D6E2                                                       ; первая локальная компонента глубины
DepthSecond     equ #D6E1                                                       ; вторая локальная компонента глубины
DepthThird      equ #D6DF                                                       ; третья локальная компонента глубины
Corner0         equ #D706                                                       ; пара координат комбинации 0
Corner1         equ #D73A                                                       ; пара координат комбинации 1
Corner3         equ #D747                                                       ; пара координат комбинации 3
Corner2         equ #D756                                                       ; пара координат комбинации 2
Corner5         equ #D77B                                                       ; пара координат комбинации 5
Corner4         equ #D788                                                       ; пара координат комбинации 4
Corner6         equ #D761                                                       ; пара координат комбинации 6
Corner7         equ #D76E                                                       ; пара координат комбинации 7
Depth5          equ #D77E                                                       ; локальная глубина комбинации 5
Depth4          equ #D78B                                                       ; локальная глубина комбинации 4
Depth6          equ #D764                                                       ; локальная глубина комбинации 6
Depth7          equ #D771                                                       ; локальная глубина комбинации 7
SavedSP         equ #D79D                                                       ; исходный CPU-стек с адресом возврата, восстанавливается перед RET
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionObjectVerticesState
ModelByteOffset equ #9B8E                                                       ; байтовое смещение указателя OBJECT3D в исходной таблице 9E00
                assert ModelByteOffset == ActionRenderHeader.Value.ModelByteOffset
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionFaceOrientationState
SavedSP         equ #DFE4                                                       ; операнд восстановления CPU-стека после POP координат из страницы 8E
                endmodule


                ; существующее состояние, память не выделяется


                ; существующее состояние, память не выделяется
                module ActionClipIntersectionsState
OutputSize      equ #9BA3                                                       ; байтовое смещение выхода в странице 90
                assert OutputSize == ActionClipOutputState.Value.OutputSize
                endmodule


                ; существующее состояние, память не выделяется
                module ActionClipPointWritersState
CornerBlock     equ #CF03                                                       ; полный байт запрета вывода углов
                assert CornerBlock == ActionClipDispatchPrefix.Value.CornerBlock
                endmodule


                ; существующее состояние, память не выделяется
                module ActionClipCasesState
SeenFlags       equ #CF07                                                       ; отметки TL, TR, BL, BR в битах 3..0, старшая тетрада сохраняется
                assert SeenFlags == ActionClipDispatchPrefix.Value.SeenFlags
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionLineRasterState
FirstPoint      equ #8D2A                                                       ; упакованные пиксельные координаты, Second в младшем байте и First в старшем
                assert FirstPoint == ActionRasterPoints.FirstPoint
SecondPoint     equ #8D2C                                                       ; второй упакованный конец отрезка
                assert SecondPoint == ActionRasterPoints.SecondPoint
PixelOpcode     equ #8D4E                                                       ; числовая команда A1 для AND, B1 для OR либо A9 для XOR
                assert PixelOpcode == ActionRasterMode.Value.PixelOpcode
BranchOpcode    equ #8D4F                                                       ; числовая команда 30 для JR NC режима AND либо 38 для JR C режимов OR/XOR
                assert BranchOpcode == ActionRasterMode.Value.BranchOpcode
MaskOffset      equ #DE0F                                                       ; изменяемый операнд ADD A, nn, 18 для AND либо 10 для OR/XOR
SavedSP         equ #DEED                                                       ; операнд восстановления CPU SP перед RET
                endmodule


                ; операнды растеризатора страницы 4, отдельно от копии в ACTION
                module ThreeDPolygonState
RightSubtract   equ #D21F                                                       ; операнд SUB при обновлении ошибки правой границы
SpanJumpLow     equ #D244                                                       ; младший байт адреса JP в развёрнутую запись середины строки
                endmodule

                ; существующие операнды и состояние, память не выделяется
                module ActionPolygonPreparationState
SpanJumpLow     equ #D244                                                       ; младший байт JP, выбирает вход в развёрнутую запись середины строки
Vertices        equ #9000                                                       ; исходные пары Second, First, длина задаётся OutputSize
Patterns        equ #D100                                                       ; пять исходных пар шаблон и XOR соседней строки
                assert Patterns == ActionPolygonPatterns.Mode0.Pattern
Mode            equ #D560                                                       ; операнд LD A, nn, номер шаблона от 0 до 4 в проверенном профиле
LastIndex       equ #D3B7                                                       ; операнд CP, последний нечётный индекс списка
MaximumRow      equ #D4C2                                                       ; операнд LD L, nn, нижняя исключённая строка
LeftEndRow      equ #D4C4                                                       ; операнд LD E, nn, предел левого ребра, сначала минимальная строка
RightEndRow     equ #D387                                                       ; операнд LD L, nn, предел правого ребра, сначала минимальная строка
LeftCursor      equ #D275                                                       ; операнд LD HL, nn, строковый байт текущей вершины левой цепочки
RightCursor     equ #D3B0                                                       ; операнд LD HL, nn, строковый байт текущей вершины правой цепочки
WideDelta       equ #D1FF                                                       ; операнд XOR для переключения шаблона многобайтовой строки
NarrowDelta     equ #D258                                                       ; операнд XOR для переключения шаблона однобайтовой строки
SavedSP         equ #D264                                                       ; операнд LD SP, nn, CPU-стек после сохранения входного HL
RowLimit        equ #D22A                                                       ; операнд CP, ближайший предел строкового цикла
RowBranch       equ #D22C                                                       ; смещение JR NC, значение 45 выбирает подготовку левого ребра
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionPolygonLeftEdgeState
Height          equ #D217                                                       ; операнд ADD A, nn, высота текущего левого ребра
Subtract        equ #D213                                                       ; операнд SUB nn, вычитаемая часть ошибки левой границы
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionPolygonRightEdgeState
Height          equ #D223                                                       ; операнд ADD A, nn, высота правого ребра
Subtract        equ #D21F                                                       ; операнд SUB nn, вычитаемая часть ошибки правой границы
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionPacketRendererState
FaceGate        equ #8D5A                                                       ; полный байт состояния ориентации, 0 отрицательный результат, 1 неотрицательный
                assert FaceGate == ActionFaceGate.Value.Code
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionClippedPacketRendererState
CurrentSecond   equ #8D3A                                                       ; полное слово Second первой точки текущего сегмента
                assert CurrentSecond == ActionClipLineHead.Value.CurrentSecond
CurrentFirst    equ #8D3C                                                       ; полное слово First первой точки текущего сегмента
                assert CurrentFirst == ActionClipLineHead.Value.CurrentFirst
NextSecond      equ #8D3E                                                       ; полное слово Second следующей точки ломаной
                assert NextSecond == ActionClipLineHead.Value.NextSecond
NextFirst       equ #8D4A                                                       ; полное слово First следующей точки ломаной
                assert NextFirst == ActionClipLineTail.Value.NextFirst
CurrentCode     equ #8D4C                                                       ; ClipCode первой точки текущего сегмента
                assert CurrentCode == ActionClipLineTail.Value.CurrentCode
NextCode        equ #8D4D                                                       ; ClipCode следующей точки ломаной
                assert NextCode == ActionClipLineTail.Value.NextCode
                endmodule


                ; существующее состояние, память не выделяется
                module ActionWorkBufferState
SavedSP         equ #D129                                                       ; операнд LD SP, nn, исходный CPU SP перед временной записью буфера
                endmodule


                ; операнды исходного кода, новая память не выделяется
                module IntroScaleState
WarmupLeft      equ #6C22                                                       ; оставшееся начальное нарастание, операнд LD A, n, исходно A1
RampLevel       equ #6C2E                                                       ; нарастающий уровень 0..63, операнд LD A, n
CycleIndex      equ #6C3F                                                       ; индекс цикла 0..39, операнд LD A, n
PointerRow      equ #6BB2                                                       ; выбранный адрес строки F000+16*A, операнд LD HL, nn
                endmodule


                ; существующий операнд восстановления CPU SP
                module IntroSamplerState
SavedSP         equ #6BF3                                                       ; слово непосредственного операнда LD SP, nn продолжения 6BED
                endmodule


                ; существующий операнд восстановления CPU SP
                module IntroScrolledState
SavedSP         equ #66F8                                                       ; операнд LD SP, nn продолжения NextSampledRow
PointerLow      equ #66D4                                                       ; младший байт операнда LD HL, nn курсора указателей
PointerHigh     equ #66D5                                                       ; старший байт того же операнда, задаётся второй фазой
SourceLow       equ #66EC                                                       ; младший байт операнда LD BC, nn смещения источника, независимая маска 3F
SourceHigh      equ #66ED                                                       ; старший байт того же операнда, независимая маска 3F и установленный бит 7
                endmodule


                module IntroLookupState
ParameterPtr    equ #6786                                                       ; операнд LD HL, nn, адрес следующего отсчёта
IndexOpcode     equ #678E                                                       ; байт после FD, выбирает присваивание или увеличение IYL
CoordStep       equ #6793                                                       ; операнд LD DE, nn, шаг накопления координаты
CoordOrigin     equ #679E                                                       ; операнд LD HL, nn, начальная сумма очередной последовательности
SavedSP         equ #6BBD                                                       ; исходный операнд LD SP, nn в PresentLookupTexture
PointerRowPhase equ #6D40                                                       ; байт фазы LD A, n, 00 и 80 чередуют уменьшение D, остальные коды исключают уменьшение
                endmodule


                module IntroAttrState
Writer          equ #68A9                                                       ; первый байт исходных NOP, после BuildAttributeWriter начинается последовательность POP HL
PatchOpcode     equ #67FE                                                       ; операнд LD H, n, задаёт вторую команду коррекции адреса столбца
FramePhase      equ #67F2                                                       ; байт фазы PresentInterlacedFrame, ноль либо 80 в штатном чередовании
SavedSP         equ #692A                                                       ; операнд LD SP, nn после 128 байтов созданного писателя
                endmodule


                module IntroScatterState
RecordCursor    equ #6831                                                       ; операнд LD SP, nn, указатель следующей записи длиной четыре байта
CpuSavedSP      equ #68A1                                                       ; операнд восстановления CPU SP после 38 строк
AddressPatch    equ #6839                                                       ; два исходных NOP, заменяются на 00 00 либо 00 14
                endmodule


                ; существующие операнды кода, отдельная память не выделяется
                module ActionOffsetState
Active0         equ #E5B3                                                       ; операнд LD DE, nn перед вычитанием для Component0
Active1         equ #E5D2                                                       ; операнд LD DE, nn перед вычитанием для Component1
Active2         equ #E5ED                                                       ; операнд LD DE, nn перед вычитанием для Component2
Original0       equ #E68C                                                       ; операнд LoadOriginal0, исходное Active0 до арифметического деления
Original1       equ #E692                                                       ; операнд LoadOriginal1, исходное Active1 до арифметического деления
Original2       equ #E698                                                       ; операнд LoadOriginal2, исходное Active2 до арифметического деления
SavedCpuSP      equ #E605                                                       ; операнд восстановления CPU SP, заполняемый в E55C
                endmodule


                ; существующее состояние, память не выделяется
                module ActionRecordScaleState
ShiftSkip       equ #E59E                                                       ; изменяемое смещение JR по E59D, 6-e
                endmodule


                ; существующее состояние, память не выделяется
                module ActionRecordUpdateState
Base0           equ #E5B0                                                       ; изменяемый операнд LoadBase0 перед вычитанием Active0
Base1           equ #E5CF                                                       ; изменяемый операнд LoadBase1 перед вычитанием Active1
Base2           equ #E5EA                                                       ; изменяемый операнд LoadBase2 перед вычитанием Active2
WarningLatch    equ #E644                                                       ; операнд LD A, n, бит 7 разрешает однократное сообщение о зоне стыковки
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionThirdGlyphStackState
SavedCpuSP      equ #6CB2                                                       ; существующее слово LD SP, nn по 6CB1, заполняется перед векторным вычислением
                endmodule


                ; существующее состояние, память не выделяется
                module ActionThirdGlyphVectorState
SourceWord0     equ #9B79                                                       ; разряды 23..8 первой компоненты ActionWorkVector станции, младший байт не читается
SourceWord1     equ #9B7C                                                       ; разряды 23..8 второй компоненты ActionWorkVector станции, младший байт не читается
SourceWord2     equ #9B7F                                                       ; разряды 23..8 третьей компоненты ActionWorkVector станции, младший байт не читается
                assert SourceWord0 == ActionWorkVector.Value.Component0.LowWord + 1
                assert SourceWord1 == ActionWorkVector.Value.Component1.LowWord + 1
                assert SourceWord2 == ActionWorkVector.Value.Component2.LowWord + 1
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionComponentStackState
SavedCpuSP      equ #6C41                                                       ; существующий операнд LD SP, nn перед EncodeSignedComponents
                endmodule


                ; существующее состояние, память не выделяется
                module ActionClassDispatchState
ClassTable      equ #64F0                                                       ; существующие 26 адресов, индекс вне таблицы исходный код не ограничивает
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionPreferredChanceState
StatusCode      equ #9BCD                                                       ; полётный полицейский статус, для особой опоры сравнивается с #50
                assert StatusCode == ActionFlightStatus.Value.Code
                endmodule


                ; существующее состояние, память не выделяется
                module ActionContextWordPairsState
OtherFirst      equ #9BC6                                                       ; первое сравниваемое слово другого контекста, полный игровой смысл ещё не доказан
                assert OtherFirst == ActionOtherContext.Value.OtherFirst
OtherSecond     equ #9BC8                                                       ; второе сравниваемое слово другого контекста
                assert OtherSecond == ActionOtherContext.Value.OtherSecond
                endmodule


                ; существующее состояние, память не выделяется
                module ActionVectorHighMaximumState
High0           equ #9B71                                                       ; старший байт первой компоненты положения звезды
High1           equ #9B74                                                       ; старший байт второй компоненты положения звезды
High2           equ #9B77                                                       ; старший байт третьей компоненты положения звезды
                assert High0 == ActionStarPosition.Value.Component0.High
                assert High1 == ActionStarPosition.Value.Component1.High
                assert High2 == ActionStarPosition.Value.Component2.High
                endmodule


                ; существующее состояние, память не выделяется
                module ActionClampVectorWordsState
FirstHigh       equ #7F0F                                                       ; старшее слово первого signed32, младший байт задаёт исходный бит 23
FirstLow        equ #7F12                                                       ; младшее слово первого signed32
SecondHigh      equ #7F23                                                       ; старшее слово второго signed32, младший байт задаёт исходный бит 23
SecondLow       equ #7F26                                                       ; младшее слово второго signed32
ThirdHigh       equ #7F37                                                       ; старшее слово третьего signed32, младший байт задаёт исходный бит 23
ThirdLow        equ #7F3A                                                       ; младшее слово третьего signed32
                endmodule


                ; существующее состояние, память не выделяется
                module ActionControlDecayState
Request         equ #6F56                                                       ; текущий общий запрос, очищается после переноса в SkipDetail
XPrev           equ #6F7B                                                       ; старый запрет затухания X, проверяется до замены
XNext           equ #6F7E                                                       ; новый запрет X для следующего вызова
XPhase          equ #6F8D                                                       ; восьмибитная кольцевая фаза X
YPrev           equ #6FB0                                                       ; старый запрет затухания Y
YNext           equ #6FB3                                                       ; новый запрет Y для следующего вызова
YPhase          equ #6FC2                                                       ; восьмибитная кольцевая фаза Y
TurnPrev        equ #6FE5                                                       ; старый запрет затухания поворота
TurnNext        equ #6FE8                                                       ; новый запрет поворота для следующего вызова
TurnPhase       equ #6FF6                                                       ; восьмибитная кольцевая фаза поворота
LimitWord       equ #7693                                                       ; исходный операнд LD DE, nn обработчика 7680, игровой смысл ограничения ещё не полностью установлен
XStep0          equ #7736                                                       ; байтовый операнд обработчика 7730
XStep1          equ #7713                                                       ; байтовый операнд обработчика 770D
YStep0          equ #7759                                                       ; байтовый операнд обработчика 7753
YStep1          equ #777C                                                       ; байтовый операнд обработчика 7776
TurnStep0       equ #76CD                                                       ; байтовый операнд обработчика 76C7
TurnStep1       equ #76F0                                                       ; байтовый операнд обработчика 76EA
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionGaugeWordKeysState
MotionOpcode    equ #6E72                                                       ; исходный опкод LD A, (nn), только 3A допускает изменение слова
                endmodule


                ; существующее состояние, память не выделяется
                module ActionBankedCallbackState
ContextBase     equ #A783                                                       ; позиция указателя перед первой записью обхода эффектов у известных целей
                assert ContextBase == ActionSpecialRecord.Value.Component1 + 1
                assert ContextBase + FVisualEffect == ActionVisualEffects.Effect0
                endmodule


                ; существующее состояние, память не выделяется
                module ControlsCircleKernelsState
NormalOdd       equ #D672                                                       ; изменяемый байт LD A, n после одиночного байта обычного ядра
NormalFastOdd   equ #D705                                                       ; изменяемый байт LD A, n перед обычной PUSH-заливкой
NormalPushJump  equ #D716                                                       ; изменяемое смещение JR к обычному PUSH-хвосту
LeftOdd         equ #D772                                                       ; изменяемый байт LD A, n после левого неподвижного края
LeftFastOdd     equ #D7FD                                                       ; изменяемый байт LD A, n перед левой PUSH-заливкой
LeftPushJump    equ #D80E                                                       ; изменяемое смещение JR к левому PUSH-хвосту
RightOdd        equ #D86C                                                       ; изменяемый байт LD A, n после правого неподвижного края
RightFastOdd    equ #D8EF                                                       ; изменяемый байт LD A, n перед правой PUSH-заливкой
RightPushJump   equ #D900                                                       ; изменяемое смещение JR к правому PUSH-хвосту
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionRestoreBodyStackState
SavedSP         equ #6AAE                                                       ; операнд LD SP, nn, записанный входом подготовки тела
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionObjectPhaseWaitState
PhaseGate       equ #EFBD                                                       ; вращаемый байт в операнде LD A, n, младший бит допускает инкремент
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionObjectOffsetTransferState
Offset0         equ #B045                                                       ; операнд первого LD A, n вычислителя B044
Offset1         equ #B04F                                                       ; операнд второго LD A, n, исходный байт плюс 128
Offset2         equ #B05C                                                       ; операнд третьего LD A, n
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionObjectOffsetVectorState
Coefficient0    equ #6D0E                                                       ; операнд LD A, n для очередного масштабированного умножения
Coefficient1    equ #6D1C                                                       ; операнд LD A, n для очередного масштабированного умножения
Coefficient2    equ #6D2A                                                       ; операнд LD A, n для очередного масштабированного умножения
                endmodule


                ; существующее состояние, память не выделяется
                module ActionWideProjectionLoopState
Published0      equ #9B87                                                       ; старший байт первого результата выбранной записи
Published1      equ #9B88                                                       ; старший байт второго результата выбранной записи
Published2      equ #9B89                                                       ; старший байт третьего результата выбранной записи
PlanetIndex     equ #9BCA                                                       ; индекс выбранной планеты, задаёт строку публикации при совпадении ключей
                assert PlanetIndex == ActionContextIndex.Value.PlanetIndex
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionLargeEffectContinuationState
ChildMask       equ #EAC4                                                       ; операнд OR для кода дочерней записи
                endmodule


                ; существующее состояние, память не выделяется
                module ActionBodyMotionState
PhaseWord       equ #6781                                                       ; изменяемое слово фазового входа
RefuelPhase     equ #683C                                                       ; маска пополнения, перенос из разряда 0 разрешает попытку увеличить счётчик
WideStepX       equ #68D5                                                       ; знаковый шаг X для широких векторов
WideStepY       equ #68FD                                                       ; знаковый шаг Y для широких векторов
WideStepDepth   equ #6925                                                       ; знаковый шаг глубины для широких векторов
                endmodule


                ; существующее состояние, память не выделяется
                module ActionSpawnState
InitialReuse    equ #792E                                                       ; операнд LD (IY+d), n, первый успех обнуляет его для следующих строк
SpawnPhase      equ #7B59                                                       ; вращаемая маска, разряд 0 разрешает вход в OpcodeGate
ModelBias       equ #79DE                                                       ; прибавка к смещению модели, #00 или #20 по младшему биту R
ClassCode       equ #7A6A                                                       ; класс новой записи, #00 при ModelBias=#00 и #06 при ModelBias=#20
                endmodule


                ; существующее состояние, память не выделяется
                module ActionVisualEffectListState
Enabled         equ #6D39                                                       ; операнд допуска кадрового обхода
Frames          equ #6D3D                                                       ; операнд числа оставшихся кадров
SavedSP         equ #6DD2                                                       ; операнд восстановления настоящего SP
                endmodule

                ; промежуточные компоненты вращения в банке 3, хранятся в операндах инструкций
                module VoxelBasisState
FirstX0         equ #E7AF                                                       ; компонента X вектора 0 после первого поворота по Phase2
FirstX1         equ #E801                                                       ; компонента X вектора 1 после первого поворота по Phase2
FirstX2         equ #E853                                                       ; компонента X вектора 2 после первого поворота по Phase2
FirstY0         equ #E67B                                                       ; компонента Y вектора 0 после первого поворота по Phase2
FirstY1         equ #E6CD                                                       ; компонента Y вектора 1 после первого поворота по Phase2
FirstY2         equ #E71F                                                       ; компонента Y вектора 2 после первого поворота по Phase2
SecondZ0        equ #E7BA                                                       ; компонента Z вектора 0 после второго поворота по Phase0
SecondZ1        equ #E80C                                                       ; компонента Z вектора 1 после второго поворота по Phase0
SecondZ2        equ #E85E                                                       ; компонента Z вектора 2 после второго поворота по Phase0
LowerBits       equ #E913                                                       ; разряды 7..2 содержат шесть младших битов модуля BC для второй части произведения
                endmodule

                ; изменяемые операнды кода банка 3, память не выделяется
                module VoxelSpriteState
InputX          equ #EC9D                                                       ; слово исходного X в операнде LD HL, повторно читается перед подготовкой шагов
InputY          equ #ECD2                                                       ; слово исходного Y в операнде LD HL, повторно читается перед подготовкой шагов
LeftTrim        equ #ED7E                                                       ; байт отсечения слева в операнде LD A, ноль при отсутствии отсечения
VisibleLeft     equ #EE17                                                       ; видимая левая координата в операнде LD A для расчёта чётности правого края
FirstPairBranch equ #EE4A                                                       ; opcode #30 либо #38, выбор первого входа P либо P+3 по чётности левого края
RowEntry        equ #EE78                                                       ; операнд JP начала каждой строки, первый блок либо его вход с нечётным X
RightMaskFull   equ #F8B5                                                       ; маска правого кода после ненулевой левой половины
RightMaskOnly   equ #F8DB                                                       ; маска правого кода при прозрачной левой половине
RowHalfOp       equ #F905                                                       ; второй байт команды SET или RES для бита 5 адреса
PalettePage     equ #F907                                                       ; страница таблицы в начале очередной строки
SourceStride    equ #F910                                                       ; длина строки ресурса в байтах
RowStepHigh     equ #F918                                                       ; старший байт целой части шага строки ресурса
FirstPair       equ #F921                                                       ; адрес первой группы для восстановления маски
SavedSP         equ #F92A                                                       ; входной SP до временной подмены шагом X
                endmodule

                ; существующие операнды проекции эффекта в банке 3
                module VoxelProjectionState
VerticalSkip    equ #F9FA                                                       ; смещение перехода к удвоениям вертикальной поправки
HorizontalSkip  equ #FA1D                                                       ; смещение перехода к удвоениям горизонтальной поправки
Horizontal      equ #FA67                                                       ; горизонтальная компонента для второй проекции
Depth           equ #FA6A                                                       ; глубина для второй проекции после перестановки компонент
Vertical        equ #FA6D                                                       ; вертикальная компонента для второй проекции после перестановки
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionCandidateListState
BeforeFirst     equ #A01B                                                       ; адрес перед первым байтом списка A01C, память не выделяется
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionNearestCandidateState
ClosestHigh     equ #E9E7                                                       ; изменяемый байт CP n, текущий минимум старших байтов модулей
ChosenIndex     equ #E9FE                                                       ; изменяемый байт LD A, n, индекс последнего выбранного кандидата
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionNearPhaseState
RandomHighMin   equ #F09D                                                       ; изменяемый байт CP n, порог половины старшего байта потока 0
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionLinkedContextState
RecordPointer   equ #E796                                                       ; существующий операнд LD IY, nn следующего обработчика по E794
Component0      equ #F1ED                                                       ; существующий операнд LD DE, nn по F1EC для компоненты 0 текущей записи
Component1      equ #F1F0                                                       ; существующий операнд LD BC, nn по F1EF для компоненты 1 текущей записи
Component2      equ #F1FE                                                       ; существующий операнд LD BC, nn по F1FD для альтернативного BC компоненты 2
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionChildSpawnState
InitialState    equ #E8F1                                                       ; существующий операнд LD (IY+StateCode), n, начальное состояние дочерних записей
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionPeriodicClass3State
SpawnPhase      equ #F3F1                                                       ; существующий операнд LD A, n, общая четырёхбитная фаза допуска создания
                endmodule


                ; исходное слово для выбора модели, память не выделяется
                module ActionPeriodicRegionState
Coordinate      equ #9BC1                                                       ; слово H, L для ClassifyCoordinateRegion в этом контексте
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionClass17SweepState
SweepPhase      equ #F49D                                                       ; существующий операнд LD A, n, общая вращаемая фаза допуска обхода
                endmodule


                ; существующие операнды и состояние, память не выделяется


                ; существующие операнды и состояние, память не выделяется
                module ActionLinkedOverlayState
LinkRLimit      equ #E823                                                       ; операнд CP n, обратная связь обновляется при прочитанном R не меньше порога
                endmodule


                ; существующий операнд общего создателя, память не выделяется
                module ActionClass17SpawnState
InitialParam    equ #612E                                                       ; начальный EffectReserve, записывается до поиска слота
                endmodule


                ; существующие операнды и состояние, память не выделяется


                ; существующие операнды и состояние, память не выделяется
                module ActionArrivalState
RankScore       equ #9BCE                                                       ; очки ранга за уничтожение целей классов 0, 5, 6 или 7 при ненулевом Unknown11
                assert RankScore == ActionRankScore.Value.Value
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionPairedAimState
Phase           equ #63B7                                                       ; изменяемый операнд LD A, n, на каждом вызове получает сумму по модулю 256
PhaseStep       equ #63B9                                                       ; изменяемый операнд ADD A, n, поле 04 набора параметров задаёт шаг фазового допуска
                endmodule


                ; существующие операнды и состояние, память не выделяется
                module ActionClass20SpawnState
DepthSignMode   equ #6E75                                                       ; 00 передний вид и +30000, ED задний вид и -30000, читается первый опкод пары
                assert DepthSignMode == Action.UpdateMotionFromControls.NegateFirst
                endmodule

                ; вход существующей перенесённой копии, допустим после LDIR из InitializeIntro
                ; документация [переход к станции](../../Docs/IntroStationTransition.md)
                module IntroStationRuntime
Entry           equ #5D3B                                                       ; первые байты Intro.LoadStation после переноса из 65B7
                endmodule

                ; адреса рамок в линейном буфере полёта, [рисователь](../../Source/Controls/ToggleTargetOverlay.asm)
                module ControlsFrameEdges
UpperLeft       equ #842E                                                       ; поперечная маска слева над первой короткой рамкой
UpperRight      equ #8431                                                       ; поперечная маска справа над первой короткой рамкой
LowerLeft       equ #87EE                                                       ; поперечная маска слева под второй короткой рамкой
LowerRight      equ #87F1                                                       ; поперечная маска справа под второй короткой рамкой
TopRight        equ #8116                                                       ; правый байт верхней полосы полной рамки, запись идёт влево
SideLeft        equ #8129                                                       ; начало левой стороны полной рамки
SideRight       equ #8136                                                       ; начало правой стороны полной рамки
                endmodule

                ; существующий изменяемый операнд отображения, память не выделяется
                module ActionOverlayModeState
Mode            equ #AA9A                                                       ; режим, 1 без отображения, 2 короткие рамки, 3 полный проход
                assert Mode == Action.UpdateFrame.OverlayMode + 1
                endmodule

                ; существующий операнд по 7318, новая память не выделяется
                module ActionTractorModeState
Mode            equ #7318                                                       ; ноль выбирает RequestPairedAimLines, ненулевой байт притягивание и сбор Target0
                assert Mode == Action.RequestAimOrCollectTarget.Entry + 1
                endmodule

                ; существующий операнд восстановления обычного стека после чтения компонент через SP
                module ActionTractorCollectState
SavedSP         equ #73A4                                                       ; обычный SP после PUSH базы, подставляется в LD SP, nn по RestoreStack
                assert SavedSP == Action.RequestAimOrCollectTarget.Entry.RestoreStack + 1
                endmodule

                ; существующие операнды фаз ускорения, новая память не выделяется
                module ActionBoostState
FastPhase       equ #750D                                                       ; байтовая фаза, переполнение допускает шаг SlowPhase
                assert FastPhase == Action.AdvanceBoost.Entry.StepFastPhase+1
SlowPhase       equ #7515                                                       ; медленная фаза, очередное значение ограничивается маской 07
                assert SlowPhase == Action.AdvanceBoost.Entry.StepSlowPhase+1
FirstRotation   equ #752C                                                       ; первое RRCA, старый бит 0 допускает второе вращение
                assert FirstRotation == Action.AdvanceBoost.Entry.RotateFirst+1
SecondRotation  equ #7534                                                       ; второе RRCA, старый бит 0 допускает создание класса 20
                assert SecondRotation == Action.AdvanceBoost.Entry.RotateSecond+1
                endmodule

                endif
