                ifndef _AWAKEN_CONSTANTS_
                define _AWAKEN_CONSTANTS_

                module TrDos
Dispatch        equ #3D13                                                       ; интерфейс системных функций TR-DOS
ReadSectors     equ #05                                                         ; чтение физических секторов
WriteSectors    equ #06                                                         ; запись физических секторов в существующие позиции
ReadCatalog     equ #08                                                         ; получение записи каталога
FindFile        equ #0A                                                         ; поиск имени из системного буфера
LoadFile        equ #0E                                                         ; загрузка файла через интерфейс TR-DOS
LoadToHL        equ #03                                                         ; режим LoadFile, чтение полных секторов по адресу из HL
                endmodule

                module Hardware
PagingPort      equ #7FFD                                                       ; порт выбора страницы памяти и экранного банка
PageUpperMask   equ #F8                                                         ; старшие пять битов теневого байта при объединении с входным A
BorderPort      equ #FE                                                         ; младший байт порта ULA
AySelect        equ #FFFD                                                       ; выбор регистра AY
AyWrite         equ #BFFD                                                       ; запись регистра AY
                endmodule

                module FlightViewport
Base            equ #8000                                                       ; первый пиксель линейного буфера в банке 2
Bytes           equ #0C00                                                       ; 96 строк по 32 байта, последние два байта попадают в IY
UpperPages      equ #08                                                         ; страницы буфера для первых 64 строк
LowerPages      equ #04                                                         ; страницы буфера для следующих 32 строк
                endmodule

                module NoiseFrameConst
RomI            equ #3F                                                         ; значение I перед переходом на прерывания ПЗУ
SourcePage      equ #05                                                         ; старший байт начала растра в ПЗУ, младший берётся из R
WaitFrames      equ #64                                                         ; минимальное число кадров до выхода по клавише
KeyMask         equ #1F                                                         ; пять опрашиваемых разрядов клавиатуры, единицы означают отсутствие нажатий
                endmodule

                module NoiseIrqOffset
Flags           equ #01                                                         ; чтение флагов и установка бита 5 в обработчике клавиатуры
Mode            equ #07                                                         ; режим декодирования нажатой клавиши
Caps            equ #30                                                         ; бит 3 выбора регистра буквы при разрешении во Flags
FramesHi        equ #40                                                         ; старший байт счётчика прерываний при переполнении младшего слова
                endmodule

                ; [последнее слово растра и адреса в банке 0](../../Docs/ActionNoiseExit.md#связь-байтов-растра-с-обращениями-пзу)
                ; число после R задаёт младший байт адреса начала растра, точка чтения слова равна #10FE + R
                module NoiseRasterIY
R06             equ #FD3C                                                       ; слово ПЗУ по #1104
R21             equ #FD0D                                                       ; слово ПЗУ по #111F
R25             equ #FD9E                                                       ; слово ПЗУ по #1123
R5A             equ #FD7B                                                       ; слово ПЗУ по #1158
R6A             equ #FD00                                                       ; слово ПЗУ по #1168
R6C             equ #FE5E                                                       ; слово ПЗУ по #116A
R73             equ #FD03                                                       ; слово ПЗУ по #1171
R76             equ #FF00                                                       ; слово ПЗУ по #1174
R8C             equ #FD5C                                                       ; слово ПЗУ по #118A
R9A             equ #FD5C                                                       ; слово ПЗУ по #1198
RA9             equ #FE7E                                                       ; слово ПЗУ по #11A7
RB3             equ #FE23                                                       ; слово ПЗУ по #11B1
RBA             equ #FF3E                                                       ; слово ПЗУ по #11B8
RD0             equ #FED3                                                       ; слово ПЗУ по #11CE
RE2             equ #FA20                                                       ; слово ПЗУ по #11E0
                endmodule

                assert FlightViewport.Bytes == (FlightViewport.UpperPages + FlightViewport.LowerPages) * #0100
                assert NoiseRasterIY.R8C == NoiseRasterIY.R9A

                module ActionPanelEventConst
CostBit         equ #00                                                         ; бит переменной стоимости по установленной защите
BlinkBit        equ #01                                                         ; бит мигания атрибута и звукового запроса
FixedCostBit    equ #02                                                         ; бит списания 40 единиц, устанавливается при подборе помеченной записи
CostMask        equ #01                                                         ; маска переменной стоимости
BlinkMask       equ #02                                                         ; маска мигания
FixedCostMask   equ #04                                                         ; маска фиксированной стоимости
                assert CostMask == (1 << CostBit)
                assert BlinkMask == (1 << BlinkBit)
                assert FixedCostMask == (1 << FixedCostBit)
                endmodule

                module ScriptConst
CommandCount    equ #0F                                                         ; число символов команд для поиска FindToken
ShipStockCount  equ #02                                                         ; число свойств запаса корабельного оснащения для поиска FindToken
SkimStockCount  equ #02                                                         ; число свойств запаса оснащения скиммера для поиска FindToken
ShipGearCount   equ #04                                                         ; число свойств типа корабельного оснащения для поиска FindToken
SkimGearCount   equ #04                                                         ; число свойств типа оснащения скиммера для поиска FindToken
CargoCount      equ #01                                                         ; число свойств строки груза для поиска FindToken
MarketCount     equ #03                                                         ; число свойств товара на рынке для поиска FindToken
ShipCount       equ #03                                                         ; число свойств корабля для поиска FindToken
KeyPartCount    equ #03                                                         ; число компонент ключа для поиска FindToken
KeyCodeCount    equ #02                                                         ; число кодов ключа для поиска FindToken
SkimmerCount    equ #02                                                         ; число свойств скиммера для поиска FindToken
ReaderCount     equ #24                                                         ; число физических записей чтения, включая повтор y
WriterCount     equ #07                                                         ; число записей выбора писателя присваивания
UnaryCount      equ #07                                                         ; число записей унарного изменения поля
OperatorCount   equ #0B                                                         ; число записей таблицы бинарных операторов
DecimalZero     equ #30                                                         ; код первой десятичной цифры ASCII
DecimalLimit    equ #3A                                                         ; код сразу после последней десятичной цифры
Cursor          equ #00                                                         ; символ в текущей позиции текстового курсора IX
NextChar        equ #01                                                         ; символ сразу после текущего CR при проверке открывающей скобки
SuffixBack      equ #01                                                         ; прочитанный суффикс перед уже продвинутым IX
UnitsBack       equ #01                                                         ; единицы перед курсором конца числа
TensBack        equ #02                                                         ; десятки перед курсором конца числа
HundredsBack    equ #03                                                         ; сотни перед курсором конца числа
ThousandsBack   equ #04                                                         ; тысячи перед курсором конца числа
TenThousands    equ #05                                                         ; десятки тысяч перед курсором конца числа
                endmodule

                module MapConst
SquareLowPage   equ #E9                                                         ; страница младших байтов квадратов 0..255
                endmodule

                module InterfaceFlags
CloseTopMask    equ #C0                                                         ; старшая пара разрядов, ноль разрешает CloseAllItems
ClosePairMask   equ #60                                                         ; совместно установленные биты 6 и 5 также разрешают CloseAllItems
FrameBitMask    equ #01                                                         ; бит 0 выбирает вид контура, ToggleItemFrame его инвертирует
ToggleLockBit   equ #04                                                         ; номер бита запрета перерисовки в ToggleItemFrame
FrameMask       equ #1F                                                         ; младшие биты типа рамки, общий рисователь проверяет из них только бит 0
GroupMask       equ #E0                                                         ; поле группы элемента в старших трёх разрядах
FrontGroup      equ #40                                                         ; группа, переносимая в начало списка рисования
FrameBit        equ #00                                                         ; номер бита выбора формы контура, соответствующая маска FrameBitMask
                endmodule

                module LoaderConst
StationBase     equ #6000                                                       ; начало загрузки STATIONF, возврат с диска указывает на RelocateBootstrap внутри файла
StationRead     equ #C0                                                         ; число секторов в запросе чтения, последние 32 выходят за пределы верхнего банка
StackTop        equ #5FFF                                                       ; исходная вершина стека первого загрузчика
SystemIY        equ #5C3A                                                       ; исходное значение IY перед обращением к TR-DOS
IntroSectors    equ #2C                                                         ; число физических секторов вступления
                endmodule

                module IntroConst
PhaseSignBit    equ #07                                                         ; бит знака старшего байта фазы, выбирающий направление изменения шага
TextureCoord    equ #00                                                         ; байт координаты в текущей позиции IX при построении текстурной таблицы
ColumnByte      equ #00                                                         ; текущий выходной байт колонки эффекта по IX
AttrCountByte   equ #00                                                         ; первый счётчик атрибутов по базе IX, PAPER не меняет этот адрес
                endmodule

                module ScreenConst
PixelOffsetMask equ #07                                                         ; младшие три бита пиксельной координаты внутри знакоместа
ColumnMask      equ #1F                                                         ; младшие пять битов колонки в экранном адресе
ColumnEndLimit  equ #21                                                         ; граница сравнения исключённой правой колонки, 32 включительно
RowEndLimit     equ #19                                                         ; граница сравнения исключённой нижней строки, 24 включительно
CharRows        equ #18                                                         ; число строк знакомест экрана Spectrum
ByteColumns     equ #20                                                         ; число байтов в строке пикселей
LastColumn      equ #1F                                                         ; индекс последней байтовой колонки
PixelsPerChar   equ #08                                                         ; число пиксельных строк знакоместа
                endmodule

                module SpanPattern
DeepLeft        equ #1F                                                         ; заполненный край без трёх внешних левых пикселей
DeepRight       equ #F8                                                         ; заполненный край без трёх внешних правых пикселей
InnerLeft       equ #20                                                         ; боковой пиксель внутреннего левого контура
InnerRight      equ #04                                                         ; боковой пиксель внутреннего правого контура
Empty           equ #00                                                         ; нулевой байт фона полосы
Solid           equ #FF                                                         ; полностью заполненный байт полосы
EmptyPair       equ #0000                                                       ; нулевые левый край и середина
SolidPair       equ #FFFF                                                       ; заполненные левый край и середина
OutlineLeft     equ #40                                                         ; одиночный пиксель левого края
OutlineRight    equ #02                                                         ; одиночный пиксель правого края
CutoutLeft      equ #5F                                                         ; левый заполненный край с двумя раздельными пропусками
CutoutRight     equ #FA                                                         ; правый заполненный край с двумя раздельными пропусками
SixBitEdge      equ #7E                                                         ; шесть средних пикселей крайнего байта
InsetLeft       equ #3F                                                         ; заполнение без двух внешних левых пикселей
InsetRight      equ #FC                                                         ; заполнение без двух внешних правых пикселей
                endmodule

                module SpanOpcode
LeftPair        equ #2C72                                                       ; байты LD (HL), D и INC L в младшем порядке
WriteRight      equ #71                                                         ; байт команды LD (HL), C
                endmodule

                module StationTables
VectorBase      equ #8000                                                       ; начало таблицы IM 2, старший байт передаётся в I
VectorTail      equ #0100                                                       ; число повторов первого байта, последнее слово начинается с индекса FF
VectorByte      equ #81                                                         ; оба байта адреса перехода при любом значении на шине
InterruptJump   equ #8181                                                       ; команда JP Station.Interrupt.Entry в фиксированном банке 2
JumpOpcode      equ #C3                                                         ; код абсолютного JP для трёхбайтового перехода
RowHigh         equ #8200                                                       ; старшие байты экранных адресов строк, за ними идут младшие байты и столбцы
RowHighPage     equ #82                                                         ; первая из трёх страниц табличного вычисления адреса рамки
CellMapPage     equ #86                                                         ; первая страница карты владельцев экранных знакомест
WorkspaceTail   equ #02FF                                                       ; число байтов после первого в карте из 768 знакомест
IndexInitTail   equ #007F                                                       ; число байтов после первого в исходной инициализации таблицы индексов
                endmodule

                module ItemIndexConst
FreeHigh        equ #FF                                                         ; старший байт свободной или снятой индексной пары
                endmodule

                module TextWindowConst
CenterYInset    equ #04                                                         ; вертикальный отступ окна центрируемого текста
OriginInset     equ #03                                                         ; добавка к младшим байтам начала внутреннего текстового окна
WidthInset      equ #04                                                         ; уменьшение пиксельной ширины внутреннего окна
HeightInset     equ #0B                                                         ; уменьшение пиксельной высоты внутреннего окна
                endmodule

                module FontConst
RouteHalfPage   equ #49                                                         ; старшая часть половинного адреса таблицы #9200 перед ADD HL, HL
GlyphTopLimit   equ #B9                                                         ; первая недопустимая верхняя строка восьмипиксельного глифа
WidthPage       equ #89                                                         ; страница 256 исходных байтов ширины символов
GlyphBase       equ #8A00                                                       ; начало исходных восьмибайтовых изображений символов
                endmodule

                module TextConst
Column2         equ #02                                                         ; команда перехода в колонку TextStreamState.Column2X при выводе строки
Column3         equ #03                                                         ; команда перехода в колонку TextStreamState.Column3X при выводе строки
Column4         equ #04                                                         ; команда перехода в колонку TextStreamState.Column4X при выводе строки
Column5         equ #05                                                         ; команда перехода в колонку TextStreamState.Column5X при выводе строки
Space           equ #20                                                         ; граница слова, выводимая вызывающим выравнивателем
FirstGlyph      equ #07                                                         ; первый код глифа, LF и CR обрабатываются отдельно
CarriageReturn  equ #0D                                                         ; безусловный ограничитель измеряемого текста
LineFeed        equ #0A                                                         ; второй безусловный ограничитель измеряемого текста
                endmodule

                module GlyphStatus
Vertical        equ #01                                                         ; ошибка физического Y либо нижней границы экрана
Height          equ #02                                                         ; относительный курсор достиг высоты текстового окна
Width           equ #03                                                         ; следующая позиция курсора достигла ширины окна или переполнила байт
                endmodule

                module GlyphOpcode
SkipJump        equ #C3                                                         ; JP общего успешного выхода вместо пиксельной части
ResumeFirst     equ #68                                                         ; исходный первый байт префикса, LD L, B
ResumePair      equ #2648                                                       ; исходные второй и третий байты, LD C, B и начало LD H, nn
                endmodule

                module NumberConst
DigitZero       equ #0030                                                       ; код десятичного нуля
Max1Digit       equ #0009                                                       ; последнее однозначное число
Max2Digits      equ #0063                                                       ; последнее двузначное число
Max3Digits      equ #03E7                                                       ; последнее трёхзначное число
Max4Digits      equ #270F                                                       ; последнее четырёхзначное число
Ten             equ #000A                                                       ; делитель разряда десятков
Hundred         equ #0064                                                       ; делитель разряда сотен
Thousand        equ #03E8                                                       ; делитель разряда тысяч
TenThousand     equ #2710                                                       ; делитель старшего разряда слова
TwentyThousand  equ #4E20                                                       ; первое пробное вычитание пятизначной ветви
                endmodule

                module JustifyConst
MinHeight       equ #000E                                                       ; минимальная высота окна выравнивателя
MinGap          equ #0002                                                       ; минимальный интервал слов в пикселях
                endmodule

                module TextFlowOpcode
Continue        equ #C3                                                         ; JP продолжения текстового потока после явного CR
Return          equ #C9                                                         ; RET после принятого явного CR для центрирования
                endmodule

                module InterfaceText
CaptionTextBase equ #E399                                                       ; исходная таблица заголовков полосовых элементов
CenterTextBase  equ #E4AA                                                       ; исходная таблица текстов центрируемых элементов
                endmodule

                module ItemRectLimit
EndColumn       equ #21                                                         ; первая недопустимая байтовая правая граница
EndRow          equ #19                                                         ; первая недопустимая байтовая нижняя граница
MinSize         equ #04                                                         ; минимальные ширина и высота проверяемого элемента
                endmodule

                module DrawOpcode
Disabled        equ #C9                                                         ; RET немедленно завершает обёртку рисования
Enabled         equ #21                                                         ; LD HL, nn разрешает загрузку индекса и переход в рисователь
                endmodule

                module DrawListLimit
ShiftBytes      equ #0080                                                       ; фиксированная длина исходного LDIR при переносе записи
EndByte         equ #01                                                         ; оба байта создаваемого ограничителя #0101
                endmodule

                module InterfaceTable
EndX            equ #80                                                         ; маркер конца таблицы в поле текущего X
                endmodule

                module PointerConst
PlainShapeMask  equ #C0                                                         ; ненулевая группа запрещает краевые формы и callback наведения
TopBlockMask    equ #04                                                         ; бит запрета верхней формы в этом потребителе Flags
BottomBlockMask equ #02                                                         ; бит запрета нижней формы в этом потребителе Flags
Low3Mask        equ #07                                                         ; младшие три разряда фазы X либо пиксельной строки внутри знакоместа
PairLimit       equ #F8                                                         ; порог X для однобайтового отсечения правой половины
FullTailRows    equ #07                                                         ; число строк ниже верхней для полного восьмистрочного указателя
LastScreenY     equ #BF                                                         ; последняя допустимая пиксельная строка основного экрана
CellHeight      equ #08                                                         ; высота знакоместа и полного указателя в пикселях
NormalShape     equ #6000                                                       ; обычная форма, восемь фаз сдвига по восемь строк
TopShape        equ #6100                                                       ; форма для верхней строки элемента при сброшенном бите 2
BottomShape     equ #6200                                                       ; форма для нижней строки элемента при сброшенном бите 1
BackgroundBase  equ #6575                                                       ; исходный физический буфер двух байтов каждой из восьми строк
                endmodule

                module BoundsToggleConst
WidthLimit      equ #10                                                         ; порог ширины, от которого возвращается сохранённый прямоугольник
HeightLimit     equ #08                                                         ; порог высоты при ширине меньше WidthLimit
ExpandedX       equ #06                                                         ; исходная символьная колонка большого прямоугольника
ExpandedY       equ #04                                                         ; исходная символьная строка большого прямоугольника
ExpandedWidth   equ #14                                                         ; исходная ширина большого прямоугольника в знакоместах
ExpandedHeight  equ #0A                                                         ; исходная высота большого прямоугольника в знакоместах
                endmodule

                module TrackConst
CenterXY        equ #6080                                                       ; исходный программный центр, X=128, Y=96 в пикселях
Class00Min      equ #0003                                                       ; минимум обеих осей при нулевых старших разрядах Flags
Class40Min      equ #0002                                                       ; минимум для класса #40
CellBitsMask    equ #00F8                                                       ; старшие пять битов пиксельной координаты, без позиции внутри знакоместа
                endmodule

                module ScreenUpdateConst
CopyPage        equ #0017                                                       ; окно банка 7, показ банка 5, ROM 1
HiddenPage      equ #0018                                                       ; окно банка 0, показ снимка банка 7, ROM 1
VisiblePage     equ #0010                                                       ; окно банка 0, показ обновлённого банка 5, ROM 1
BaseScreen      equ #4000                                                       ; исходный адрес базовых пикселей и атрибутов банка 5
BankWindow      equ #C000                                                       ; начало существующего переключаемого окна RAM
ScreenBytes     equ #1B00                                                       ; 6912 байтов пикселей и атрибутов одного экрана
BitmapBytes     equ #1800                                                       ; 6144 байта пикселей без атрибутов
AttributeBytes  equ #0300                                                       ; 768 байтов атрибутов
BaseAttributes  equ #5800                                                       ; исходные атрибуты базового экрана банка 5
BankAttributes  equ #D800                                                       ; атрибуты банка 7 в переключаемом окне
                endmodule

                module ControlsScrollPatchConst
RawSource       equ #5134                                                       ; начало читаемой строки y=137 до настройки, x=160
RawTargetSP     equ #5120                                                       ; вершина стека над строкой y=129 до настройки, первый PUSH пишет справа
FirstRead       equ #5074                                                       ; левый край первой читаемой строки окна, x=160, y=152
FirstWriteSP    equ #5060                                                       ; вершина стека после правого края первой строки назначения, y=144
LineBytes       equ #0C                                                         ; шесть слов между x=160 и x=255 включительно
LinesToMove     equ #1E                                                         ; пять рядов по шесть растровых строк
GlyphHeight     equ #06                                                         ; после шести строк пропускаются две строки интервала
RasterPage      equ #50                                                         ; старший байт первой растровой строки в нижней трети экрана
ClearFirstSP    equ #5100                                                       ; при очистке шестого ряда запись идёт влево от этого адреса, y=184
ScanStep        equ #0100                                                       ; расстояние между строками внутри знакоместа
RightEdge       equ #0100                                                       ; крайнее слово на нечётных строках очистки, точка x=255 в старшем байте
CursorSeed      equ #ED19                                                       ; IX за один шаг до первого операнда источника
Stride          equ #14                                                         ; байты кода одного развёрнутого копирования
SourceLow       equ #00                                                         ; младший байт исходного SP относительно IX
SourceHigh      equ #01                                                         ; старший байт исходного SP относительно IX
TargetLow       equ #0A                                                         ; младший байт целевого SP относительно IX
TargetHigh      equ #0B                                                         ; старший байт целевого SP относительно IX
                assert CursorSeed + Stride == Controls.ScrollTextWindow.FirstSource + 1
                assert Stride == Controls.ScrollTextWindow.SecondSource - Controls.ScrollTextWindow.FirstSource
                assert TargetLow == Controls.ScrollTextWindow.FirstTarget - Controls.ScrollTextWindow.FirstSource
                assert SourceHigh == SourceLow + 1
                assert TargetHigh == TargetLow + 1
                assert RawSource - RawTargetSP == ScreenConst.ByteColumns - LineBytes
                assert FirstRead - FirstWriteSP == ScreenConst.ByteColumns - LineBytes
                assert ClearFirstSP == FirstWriteSP + 5 * ScreenConst.ByteColumns
                assert LinesToMove == 5 * GlyphHeight
                endmodule

                module RepaintConst
AndA            equ #A7                                                         ; код AND A для очистки Carry в общем выходе
SetCarry        equ #37                                                         ; код SCF для обязательного Carry после перерисовки
                endmodule

                module JoystickConst
                ; [проба при загрузке и выбор направления](../../Docs/PointerInputs.md#полный-байт-джойстика)
Input           equ #1F                                                         ; младший байт адреса джойстика, старший байт задаёт A до команды IN
ProbeMask       equ #1F                                                         ; четыре направления и разряд Action2 при начальной пробе станции
                endmodule

                module MouseConst
ButtonPort      equ #FADF                                                       ; полный порт трёх активных низких разрядов кнопок
XPort           equ #FBDF                                                       ; порт байтового аппаратного счётчика X
YPort           equ #FFDF                                                       ; порт байтового аппаратного счётчика Y
MaxX            equ #FE                                                         ; верхний предел положительного шага X, 254
MaxY            equ #BF                                                         ; верхний предел положительного шага Y, 191
                endmodule

                module StationIrqConst
StationPage     equ #10                                                         ; банк станции 0 с установкой ROM 1
MusicPage       equ #13                                                         ; банк музыки 3 с установкой ROM 1
MusicMode       equ #81                                                         ; полный код режима исполнения музыкального тика
ReloadFrames    equ #32                                                         ; исходная перезагрузка делителя на 50 вызовов
                endmodule

                module WindowFillConst
TailWordValue   equ #A0B6                                                       ; значение дополнительного слова цепочки, не отдельный вход кода
                endmodule

                module KeyboardConst
                ; [опрос матрицы](../../Docs/ActionKeyDispatchPrefix.md#строки-и-маски-клавиатуры)
RowCapsV        equ #FEFE                                                       ; ряд CapsShift Z X C V, биты от 0 до 4
RowAG           equ #FDFE                                                       ; ряд A S D F G, биты от 0 до 4
RowQT           equ #FBFE                                                       ; ряд Q W E R T, биты от 0 до 4
Row15           equ #F7FE                                                       ; ряд 1 2 3 4 5, биты от 0 до 4
Row06           equ #EFFE                                                       ; ряд 0 9 8 7 6, биты от 0 до 4
RowPY           equ #DFFE                                                       ; ряд P O I U Y, биты от 0 до 4
RowEnterH       equ #BFFE                                                       ; ряд Enter L K J H, биты от 0 до 4
Input           equ #FE                                                         ; младший байт порта клавиатуры ULA
SpaceSample     equ #BE                                                         ; точное значение при проверке Space во вступлении и перед финалом
DelayTicks      equ #0A                                                         ; десять пробуждений HALT перед ожиданием нажатия
FirstPort       equ #7FFE                                                       ; первая проверяемая строка матрицы
MaskSeed        equ #80                                                         ; исходная маска, первый RLC даёт разряд 0
TableBias       equ #6954                                                       ; отрицательный адрес Code1D по модулю 65536
FirstCode       equ #1D                                                         ; возвращаемый код первой позиции таблицы
                endmodule

                module KeyBit
KeyCapsShift    equ #00                                                         ; номер бита CapsShift в строке RowCapsV
KeyA            equ #00                                                         ; номер бита A в строке RowAG
KeyS            equ #01                                                         ; номер бита S в строке RowAG
KeyD            equ #02                                                         ; номер бита D в строке RowAG
KeyQ            equ #00                                                         ; номер бита Q в строке RowQT
KeyW            equ #01                                                         ; номер бита W в строке RowQT
Key0            equ #00                                                         ; номер бита 0 в строке Row06
Key9            equ #01                                                         ; номер бита 9 в строке Row06
Key8            equ #02                                                         ; номер бита 8 в строке Row06
Key7            equ #03                                                         ; номер бита 7 в строке Row06
Key6            equ #04                                                         ; номер бита 6 в строке Row06
KeyI            equ #02                                                         ; номер бита I в строке RowPY
KeyU            equ #03                                                         ; номер бита U в строке RowPY
KeyY            equ #04                                                         ; номер бита Y в строке RowPY
KeyEnter        equ #00                                                         ; номер бита Enter в строке RowEnterH
KeySpace        equ #00                                                         ; номер бита Space в строке FirstPort
                endmodule

                module KeyMask
KeyZ            equ #02                                                         ; маска Z в строке RowCapsV
KeyX            equ #04                                                         ; маска X в строке RowCapsV
KeyC            equ #08                                                         ; маска C в строке RowCapsV
KeyV            equ #10                                                         ; маска V в строке RowCapsV
KeyA            equ #01                                                         ; маска A в строке RowAG
KeyS            equ #02                                                         ; маска S в строке RowAG
KeyD            equ #04                                                         ; маска D в строке RowAG
KeyF            equ #08                                                         ; маска F в строке RowAG
KeyG            equ #10                                                         ; маска G в строке RowAG
KeyQ            equ #01                                                         ; маска Q в строке RowQT
KeyW            equ #02                                                         ; маска W в строке RowQT
KeyE            equ #04                                                         ; маска E в строке RowQT
KeyR            equ #08                                                         ; маска R в строке RowQT
Key1            equ #01                                                         ; маска 1 в строке Row15
Key2            equ #02                                                         ; маска 2 в строке Row15
Key3            equ #04                                                         ; маска 3 в строке Row15
Key7            equ #08                                                         ; маска 7 в строке Row06
KeyP            equ #01                                                         ; маска P в строке RowPY
KeyO            equ #02                                                         ; маска O в строке RowPY
KeyI            equ #04                                                         ; маска I в строке RowPY
KeyU            equ #08                                                         ; маска U в строке RowPY
KeyY            equ #10                                                         ; маска Y в строке RowPY
KeyEnter        equ #01                                                         ; маска Enter в строке RowEnterH
KeyL            equ #02                                                         ; маска L в строке RowEnterH
KeyK            equ #04                                                         ; маска K в строке RowEnterH
KeyJ            equ #08                                                         ; маска J в строке RowEnterH
KeyH            equ #10                                                         ; маска H в строке RowEnterH
KeySpace        equ #01                                                         ; маска Space в строке FirstPort
KeySymbolShift  equ #02                                                         ; маска SymbolShift в строке FirstPort
KeyM            equ #04                                                         ; маска M в строке FirstPort
KeyN            equ #08                                                         ; маска N в строке FirstPort
KeyB            equ #10                                                         ; маска B в строке FirstPort
                endmodule

                module SettingsLabelConst
FirstRow        equ #7F                                                         ; порог отделения числовых байтов от маркеров и строк
DigitZero       equ #30                                                         ; прибавляемый код нуля для числового байта
NoTag           equ #80                                                         ; маркер преобразования в N
YesTag          equ #81                                                         ; маркер преобразования в Y
NoChar          equ #4E                                                         ; код символа N
YesChar         equ #59                                                         ; код символа Y
                endmodule

                module PopupConst
NoSelection     equ #FFF0                                                       ; исходное исключение при отсутствии выбранного элемента
GroupCode       equ #20                                                         ; код группы удаляемых временных элементов в маске E0
MaxX            equ #17                                                         ; последняя колонка начала исходного меню шириной 9
MaxY            equ #0F                                                         ; последняя строка начала исходного меню высотой 9
                endmodule

                module RowSelectConst
CellMask        equ #F8                                                         ; округление байтовой величины вниз к восьми пикселям
RowMask         equ #1F                                                         ; пять разрядов частного после деления разности на восемь
BottomInset     equ #05                                                         ; нижний вычет из доступной высоты до округления
                endmodule

                module SelectionBandConst
Low5Mask        equ #1F                                                         ; пять младших пикселей края, также максимум 31 полного байта
High5Mask       equ #F8                                                         ; пять старших пикселей правого края
                endmodule

                module InterfaceEventConst
HeldMask        equ #80                                                         ; бит 7 повторного кода перед DEC, при новом коде исходные биты сохраняются
                endmodule


                module AssignmentConst
BackFromHigh    equ #FFFB                                                       ; минус пять, от старшего Right к началу FAssignmentExpression
                endmodule

                module CounterDrawConst
HighNibble      equ #F0                                                         ; маска старшего разряда BCD-пары
LowNibble       equ #0F                                                         ; маска младшего разряда BCD-пары
Separator       equ #3A                                                         ; двоеточие между старшей группой, MidLow и Low
                endmodule

                module MapRootConst
SeedPage        equ #EB                                                         ; страница исходных байтов оценки до CPL
DirectStart     equ #E9                                                         ; первый индекс с прямым корнем и положительным квадратом
OffsetLowPage   equ #EC                                                         ; младшие байты исходного начального смещения
OffsetHighPage  equ #ED                                                         ; старшие байты исходного начального смещения
                endmodule

                module MapDistanceConst
ScaleSquared    equ #0009                                                       ; делитель суммы квадратов до извлечения корня
OverflowCode    equ #FF                                                         ; результат при переполнении квадрата или суммы
                endmodule

                module RankConst
ThresholdCount  equ #06                                                         ; шесть убывающих порогов до низшего ранга
                endmodule

                module MissionOfferConst
RewardScale     equ #0014                                                       ; коэффициент 20 в произведении расстояния и тоннажа
RewardOverflow  equ #FDE8                                                       ; сумма 65000 при переполнении сложения денег и награды
CancelPenalty   equ #03E8                                                       ; штраф 1000 при расторжении принятого контракта
                endmodule

                module SystemNameConst
MapPage         equ #11                                                         ; банк KARTA 1 с установкой ROM 1
LowNibble       equ #0F                                                         ; младший полубайт поля имени
HighNibble      equ #F0                                                         ; старший полубайт поля имени
Dash            equ #2D                                                         ; дефис между префиксом, числами и буквой
Slash           equ #2F                                                         ; косая черта между числовыми полями
FirstLetter     equ #80                                                         ; код первой из шестнадцати завершающих букв
                endmodule

                module CompactDecimalConst
BeforeFirst     equ #FF                                                         ; значение счётчика перед первым INC B
Hundred         equ #64                                                         ; величина сотни в последовательных вычитаниях
Ten             equ #0A                                                         ; величина десятка в последовательных вычитаниях
                endmodule

                module MissionHoverConst
NoRow           equ #FF                                                         ; отсутствует прежняя XOR-строка после перерисовки
LimitAndOffset  equ #0203                                                       ; D две строки для ClampRowHeight, E отступ 3 пикселя
                endmodule


                module MapSectorConst
InitialMix      equ #8237                                                       ; начальное третье рабочее слово генератора секторной таблицы
HighXor         equ #0A                                                         ; маска старшего байта суммы U+V
                endmodule


                module MapMarkerConst
RowHighPage     equ #EE                                                         ; страница старших байтов адреса строки карты
RightInset      equ #08                                                         ; исключённый правый запас в проверке DX
BottomInset     equ #07                                                         ; исключённый нижний запас в проверке DY
                endmodule


                module MapClipConst
InsideCode      equ #F0                                                         ; полный дополненный код внутренней точки
SideMask        equ #0F                                                         ; четыре младших признака внешних сторон
DispatchLowPage equ #DE                                                         ; страница младших байтов таблицы обработчиков
OutputPage      equ #F9                                                         ; страница байтовых выходных точек пересечений
VisibleYEnd     equ #C0                                                         ; исключённая граница проверки младшего выходного Y
MinCoordinate   equ #0000                                                       ; нормированная верхняя и левая координата границы
CountMask       equ #0F                                                         ; младшая тетрада исходного количества точек
ExcludedEnd     equ #FF                                                         ; исключённая правая и нижняя граница координаты
Complement      equ #F0                                                         ; дополнение четырёх признаков в старшей тетраде
                endmodule


                module MapClipBit
Right           equ #00                                                         ; X не меньше 255
Left            equ #01                                                         ; отрицательный X
Bottom          equ #02                                                         ; Y не меньше 255
Top             equ #03                                                         ; отрицательный Y
                endmodule

                module MapClipCornerBit
BottomRight     equ #00                                                         ; уже отмечен нормированный нижний правый угол
BottomLeft      equ #01                                                         ; уже отмечен нормированный нижний левый угол
TopRight        equ #02                                                         ; уже отмечен нормированный верхний правый угол
TopLeft         equ #03                                                         ; уже отмечен нормированный верхний левый угол
                endmodule

                module MapLineConst
MaskPage        equ #D4                                                         ; страница исходных восьмифазных масок
SetMaskLow      equ #20                                                         ; младший адрес одноразрядных масок D420
ClearMaskLow    equ #28                                                         ; младший адрес инверсных масок D428
AndPixel        equ #A1                                                         ; код AND C для очистки пикселя инверсной маской
OrPixel         equ #B1                                                         ; код OR C для установки пикселя одноразрядной маской
XorPixel        equ #A9                                                         ; код XOR C для инверсии пикселя одноразрядной маской
CrossClear      equ #30                                                         ; код JR NC при вращении инверсной маски
CrossSet        equ #38                                                         ; код JR C при вращении одноразрядной маски
ClearMode       equ #30A1                                                       ; PixelOpcode=AND C, ByteCrossOpcode=JR NC
SetMode         equ #38B1                                                       ; PixelOpcode=OR C, ByteCrossOpcode=JR C
XorMode         equ #38A9                                                       ; PixelOpcode=XOR C, ByteCrossOpcode=JR C
                endmodule

                module MapChainConst
PointPage       equ #F8                                                         ; старший байт существующего рабочего массива FProjectedPoint
StyleMask       equ #30                                                         ; двухбитовый код режима в Layout, это поле, а не независимые флаги
SetStyle        equ #10                                                         ; код 01 в поле режима выбирает OR C
                endmodule

                module MapMathConst
InitialMinimum  equ #FFFF                                                       ; исходный минимум, превышающий любой квадрат байтового расстояния
ByteBits        equ #08                                                         ; число разрядов каждого множителя байтового квадрата
                endmodule

                module MapVariantConst
OriginBias      equ #0404                                                       ; исходное смещение упакованного Origin перед словным масштабированием
TargetBias      equ #0603                                                       ; исходное смещение после умножения полного слова на восемь
TileBias        equ #04                                                         ; прибавление к каждому байту начала до общего масштаба восемь
EndPath         equ #80                                                         ; отдельный однобайтовый ограничитель циклического потока смещений
PhaseMask       equ #07                                                         ; маска восьми горизонтальных фаз трёхстрочного спрайта
CountMask       equ #07                                                         ; младшие три бита XOR четырёх байтов ключа до декремента количества
                endmodule

                module MapArcConst
MinRadius       equ #09                                                         ; минимальный Radius, передаваемый диспетчером растровым проходам
TestSetBit      equ #38                                                         ; код JR C в четырёх поисках установленного граничного бита
TestClearBit    equ #30                                                         ; код JR NC в четырёх поисках сброшенного граничного бита
InitialBias     equ #00                                                         ; исходный байт SUB, установщик заменяет его на HalfX-2 modulo 256
                endmodule

                module MapArcBit
NonnegativeX    equ #00                                                         ; бит неотрицательного WorldX-OriginX-HalfX
NonnegativeY    equ #01                                                         ; бит неотрицательного OriginY-WorldY+HalfY
                endmodule

                module StationScreenPage
RowHigh         equ #82                                                         ; старший адресный байт станционной таблицы RowHigh по 8200
                endmodule

                module MapPanelConst
ClipWidthTrim   equ #0D                                                         ; пиксели, вычитаемые из ширины текста для включённого MaxX карты
ClipHeightTrim  equ #0E                                                         ; пиксели, вычитаемые из высоты текста для включённого MaxY карты
                endmodule

                module MapPanConst
Step            equ #08                                                         ; положительный шаг начала карты в мировых единицах
NegativeStep    equ #F8                                                         ; отрицательный шаг -8 в байтовом дополнительном коде
                endmodule

                module StoredPointConst
PreviousRecord  equ #FFFB                                                       ; отрицательный размер пятибайтовой записи
Empty           equ #FF                                                         ; первый байт физически пустой записи
EndMarker       equ #80                                                         ; точный исходный ограничитель прохода очистки B
                endmodule

                module DecodedMessageConst
System          equ #00                                                         ; числовой индекс сообщения о расшифрованной системе
AlienSignal     equ #01                                                         ; числовой индекс предупреждения об иносигнале
                endmodule

                module DecodedPanelConst
SystemFirst     equ #4B37                                                       ; FirstWord ключа системы Дзета-43/78-Д
SystemSecond    equ #4E25                                                       ; SecondWord ключа системы Дзета-43/78-Д
ArtifactOwned   equ #FE                                                         ; один X артефакт в инверсной кодировке, точный допуск финала
                endmodule

                module FinalExitCopy
Source          equ #6E11                                                       ; физический источник исходного финального загрузчика
Destination     equ #4000                                                       ; адрес исходного исполнения после переноса
Bytes           equ #0200                                                       ; исходная длина переноса, включая соседний хвост
                endmodule

                module FinalDisplayChainConst
DelayNops       equ #32                                                         ; 50 холостых команд на один шаг ожидания перед вторым показом
VectorTable     equ #BE00                                                       ; первый байт таблицы векторов IM 2 финального модуля
VectorTail      equ #0100                                                       ; после первого байта нужны ещё 256, включая старший байт последнего вектора
AttrCodeBytes   equ #0017                                                       ; число байтов шаблона одного ряда атрибутов
HalfLineBytes   equ #0010                                                       ; число байтов, читаемых за половину строки экрана
GeneratedEntry  equ #8000                                                       ; вход цепочки после записи команд поверх скопированного bitmap
IrqStackTop     equ #6196                                                       ; верх временного стека, первый байт построителя остаётся за стеком
                endmodule

                module MarketColumnConst
SaleQuantity    equ #60                                                         ; начало количества в колонке Продажа, пиксели
SalePrice       equ #72                                                         ; начало цены в колонке Продажа, пиксели
OwnedQuantity   equ #88                                                         ; начало количества в колонке Наличие, пиксели
OwnedPrice      equ #9A                                                         ; начало цены в колонке Наличие, пиксели
Unit            equ #B0                                                         ; начало единицы измерения, пиксели
                endmodule

                module PanelHoverConst
Rows            equ #1E0B                                                       ; запрос 30 строк, верхний отступ 11 пикселей
IndentedRows    equ #1E1B                                                       ; запрос 30 строк, верхний отступ 27 пикселей
PositionsPixels equ #2803                                                       ; высота 40 пикселей, верхний отступ 3 пикселя
                endmodule

                module TradeTableConst
StartCursor     equ #2000                                                       ; исходные CursorX=0, CursorY=32 перед наименованиями
StartY          equ #20                                                         ; Y первой числовой строки относительно окна
QuantityMask    equ #7F                                                         ; bits6..0 количества без неизвестного визуального разряда
MarkGlyph       equ #FE                                                         ; исходный глиф для установленного bit7 количества
SaleMarkX       equ #6D                                                         ; фиксированный X рыночного значка, 109 пикселей
OwnedMarkX      equ #86                                                         ; фиксированный X значка наличия, 134 пикселя
                endmodule

                module SettingsParseConst
TableLow        equ #AC                                                         ; младший байт исходного Code1D по 96AC
TableHigh       equ #96                                                         ; старший байт Code1D до переноса прибавления TableLow
AfterTags       equ #82                                                         ; первый код после числовых значений и двух маркеров N/Y
                endmodule

                module ClearBodyConst
HeightExtra     equ #05                                                         ; байтовая добавка к переданной высоте очищаемого тела
YEnd            equ #C0                                                         ; исходный предел сравнения вертикальных координат, 192
UnrolledBytes   equ #1E                                                         ; число пар записи и увеличения адреса в развёрнутом блоке
LeftKeep        equ #E0                                                         ; сохраняемые три левых пикселя обычной строки
RightKeep       equ #07                                                         ; сохраняемые три правых пикселя обычной строки
                endmodule

                module TradePanelConst
NoRow           equ #FF                                                         ; числовой маркер отсутствующей выбранной строки
OwnedColumnX    equ #87                                                         ; байтовая граница колонки Наличие, 135 пикселей
LanguagePage    equ #16                                                         ; банк LANG 6 с ROM 1 для SelectRamBank
EndLimit        equ #001D                                                       ; исходная граница 29 проверки прокрутки вниз
HoverAreaInit   equ #1E23                                                       ; исходные 30 строк и отступ 35 до обновления счётчика
                endmodule

                module TradeEvent
BuyShip         equ #01                                                         ; покупка корабля, продажа получает следующий номер события
SkimmerOffset   equ #02                                                         ; прибавка к номеру покупки или продажи при выборе скиммера
BuyOne          equ #09                                                         ; исходная покупка одной единицы текущего товара
SellOne         equ #0A                                                         ; исходная продажа одной единицы текущего груза
SellCurrent     equ #0B                                                         ; исходная продажа всего текущего груза
                endmodule

                module MarketRowConst
SaleBanBit      equ #07                                                         ; номер разряда запрета продажи в StockAndSaleBan
SaleBanMask     equ #80                                                         ; флаг, продажа товара вызывает штраф и списание количества груза
                endmodule

                module D3DPreviewConst
ThirdMinHigh    equ #02                                                         ; минимальный старший байт принятой суммы, 512
ThirdEndHigh    equ #10                                                         ; исключённый верхний старший байт, 4096
SpecialBase     equ #1C                                                         ; добавка смещения модели только при исходном селекторе 1
ThirdStep       equ #0020                                                       ; положительный шаг третьей координаты, 32
ThirdBackStep   equ #FFE0                                                       ; отрицательный шаг третьей координаты по модулю 65536, минус 32
                endmodule

                module SpriteLineConst
XInset          equ #08                                                         ; внутренний отступ начала X в пикселях
YInset          equ #10                                                         ; внутренний отступ начала Y в пикселях
RowLowMask      equ #E0                                                         ; строковые разряды младшего адреса без байтовой колонки
                endmodule

                module PreviewFaceConst
FillToggleMask  equ #60                                                         ; инвертируемые разряды 6 и 5 индекса заполнения выбранных граней
VertexCountMask equ #0F                                                         ; младшая тетрада положительного заголовка, число вершин
FillIndexMask   equ #70                                                         ; разряды 6..4 положительного заголовка, индекс пары D100
                endmodule

                module PreviewPriceConst
HeadingCursor   equ #0800                                                       ; упакованный курсор X=0, Y=8 для заголовка цен
BodyCursor      equ #1800                                                       ; упакованный курсор X=0, Y=24 для ценовых строк
BodyY           equ #18                                                         ; начальный пиксельный Y ценового тела
KarenIndex      equ #06                                                         ; индекс собственного Карэна с особым разделителем
PriceColumn     equ #24                                                         ; позиция цены в пикселях для управляющего кода 2
                endmodule

                module DescriptionConst
TopOffset       equ #08                                                         ; верхний отступ описания при прокрутке, 8 пикселей
                endmodule

                module PreviewQueueConst
Page            equ #C7                                                         ; старший байт адреса физических узлов очереди
EndMarker       equ #01                                                         ; младший индекс конца активной цепочки, нулевой индекс допустим
FullIndex       equ #FC                                                         ; свободный индекс после 18 узлов, прекращение обхода объектов
SecondKeyBit    equ #07                                                         ; разряд выбора второго ключа при сравнении узлов
SecondKeyMask   equ #80                                                         ; маска заголовочного флага, передаваемого в Flags узла
                endmodule

                module PreviewBoundsConst
TablePage       equ #C3                                                         ; исходная страница FoldedSquare127
FirstSeed       equ #48                                                         ; затравка первой пары табличных граничных тестов
SecondSeed      equ #42                                                         ; затравка второй пары табличных граничных тестов
                endmodule

                module PreviewQueueBuildConst
Objects         equ #CDC0                                                       ; начало исходных записей объектов
                assert Objects == PreviewObjectHeader.Value
RecordStep      equ #40                                                         ; шаг записи объекта, первые десять байтов читает проход
                assert Objects + RecordStep == PreviewObjectEnd.Value
MarkerHigh      equ #80                                                         ; старший байт специальной записи конца либо отключения
CoeffMinBad     equ #80                                                         ; неподдерживаемый модуль коэффициента минус 128
RawHighLimit    equ #70                                                         ; исключённый модуль старшего байта исходной координаты
FirstHighEnd    equ #60                                                         ; исключённый предел свёрнутого старшего байта первого результата
BaseIndexHigh   equ #1F                                                         ; порог старшего байта третьего результата для основного указателя
ModelPage       equ #D0                                                         ; страница исходных пар указателей моделей
ScaleStart      equ #06                                                         ; вычитаемое из показателя масштаба для смещения JR
ZeroPairFlag    equ #01                                                         ; бит 0 при нулевых первом и третьем параметрах ориентации
                endmodule

                module PreviewModelMatrixConst
OneAxisBit      equ #00                                                         ; номер бита упрощённой ориентации по второму углу
QuarterTurn     equ #40                                                         ; четверть оборота в байтовых угловых единицах
SinePage        equ #C4                                                         ; старший байт адреса исходной синусоиды
ProductPage     equ #C3                                                         ; старший байт адреса свёрнутых квадратов
Unit            equ #7F                                                         ; единичный коэффициент исходного масштаба
                endmodule

                module PreviewMatrixComposeConst
QuarterMask     equ #3F                                                         ; маска младших разрядов для проверки кратности угла 64
                endmodule

                module PreviewPerspectiveConst
SignBitMask     equ #01                                                         ; маска младшего разряда после переноса исходного знака через RLCA
InvalidHigh     equ #80                                                         ; старший байт маркера отказа проекции
StackAdvance    equ #09                                                         ; прибавление после двух PUSH даёт общий шаг рабочего SP пять
PreviousDelta   equ #FFFD                                                       ; смещение минус три от SP после первого PUSH до старшего байта прежнего слова
                endmodule

                module PreviewVertexGroupConst
SingleMask      equ #01                                                         ; маска единственной вершины 0
OppositeMask    equ #81                                                         ; маска особой пары противоположных вершин
Vertex0Bit      equ #00                                                         ; разряд выбора комбинации 0
Vertex1Bit      equ #01                                                         ; разряд выбора комбинации 1
Vertex2Bit      equ #02                                                         ; разряд выбора комбинации 2
Vertex3Bit      equ #03                                                         ; разряд выбора комбинации 3
Vertex4Bit      equ #04                                                         ; разряд выбора комбинации 4
Vertex5Bit      equ #05                                                         ; разряд выбора комбинации 5
Vertex6Bit      equ #06                                                         ; разряд выбора комбинации 6
Vertex7Bit      equ #07                                                         ; разряд выбора комбинации 7
                endmodule

                module PreviewVertexClassConst
InvalidHigh     equ #80                                                         ; маркер раннего отказа в старшем байте второй координаты
YBelowBit       equ #01                                                         ; номер бита второй координаты меньше нуля
YAboveBit       equ #00                                                         ; номер бита второй координаты не меньше AfterMaxY
XBelowBit       equ #03                                                         ; номер бита первой координаты меньше нуля
XAboveBit       equ #02                                                         ; номер бита первой координаты не меньше AfterMaxX
CodeInvert      equ #F0                                                         ; маска инверсии старшей тетрады кода сторон
                endmodule

                module PreviewFaceMathConst
SignBit         equ #07                                                         ; номер знакового разряда старшего байта слова
VertexPage      equ #C6                                                         ; страница существующих записей проекции
SparseAt        equ #05                                                         ; порог A для выбора индексов 0, 2, 4 вместо 0, 1, 2
                endmodule

                module PreviewEdgeRasterConst
MaskPage        equ #CD                                                         ; старший байт исходных таблиц PreviewPixelMasks
RowHighPage     equ #C9                                                         ; старший байт страницы PreviewLineTable.RowHigh
                endmodule

                module PreviewPolygonConst
FirstRow        equ #01                                                         ; младший адрес первой строковой координаты пары в странице контура
MaskCycleBit    equ #01                                                         ; сбрасываемый разряд страницы масок после INC H, чередование C0 и C1
PixelStepLo     equ #20                                                         ; один пиксель в младшем байте упакованной границы
RowStepHigh     equ #20                                                         ; старший байт добавки 2000 для следующей строки упакованной границы
SpanPage        equ #D1                                                         ; страница развёрнутой записи внутренних байтов
PointPage       equ #C8                                                         ; исходная страница пар колонка и строка
ErrorStep       equ #FFE0                                                       ; временное значение SP для поправки минус один пиксель
                endmodule

                module PreviewPolygonPrepConst
FirstPointRow   equ #C801                                                       ; исходный адрес строки первой пары в странице контура
PatternPage     equ #D1                                                         ; страница исходных пар Pattern и RowXor
ColumnPage      equ #CB                                                         ; страница байтовых колонок подготовленной PreviewLineTable
FirstMaskPage   equ #C0                                                         ; первая страница крайних масок контура
RightMaskOffset equ #10                                                         ; смещение правой пары масок относительно левой при том же пикселе и режиме
                endmodule

                module PreviewFaceStreamConst
CountMask       equ #0F                                                         ; младшее числовое поле числа индексных байтов
FillMask        equ #07                                                         ; маска индекса заполнения после четырёх RRCA
GateBit         equ #06                                                         ; условная полилиния пропускается по ненулевому предыдущему коду ориентации
LineModeMask    equ #30                                                         ; двухбитовое поле режима ребра в заголовке
OrMode          equ #10                                                         ; код поля MM для OR, нуль означает AND, 20 и 30 означают XOR
AndPair         equ #30A1                                                       ; PixelOpcode AND C и BoundaryOpcode JR NC в исходном порядке байтов
OrPair          equ #38B1                                                       ; PixelOpcode OR C и BoundaryOpcode JR C
XorPair         equ #38A9                                                       ; PixelOpcode XOR C и BoundaryOpcode JR C
SetMaskLow      equ #B0                                                         ; младший адрес прямых масок XOR и OR
ClearMaskLow    equ #B8                                                         ; младший адрес инверсных масок AND
                endmodule

                module PreviewClipIntersectionConst
LowRowLimit     equ #C0                                                         ; исходный исключённый порог младшего байта строки, старший положительный байт здесь не отвергается
                endmodule

                module PreviewClipDispatchConst
InsideCode      equ #F0                                                         ; полный код внутренней точки, только точное равенство включает обмен
ComplementMask  equ #F0                                                         ; маска дополнения к коду сторон первого конца
SideMask        equ #0F                                                         ; младшие разряды сторон второго конца
LowTablePage    equ #CC                                                         ; страница младших байтов целей, старшие читаются на следующей странице
BlockCorners    equ #01                                                         ; ненулевой режим подавления отдельных углов
TwoPointBytes   equ #04                                                         ; байтовый размер ровно двух выходных точек
                endmodule

                module PreviewClipPolygonConst
MinimumBytes    equ #06                                                         ; минимум трёх двухбайтовых точек для сброшенного Carry обычного завершения
                endmodule

                module PreviewFrameConst
SpecialFirst    equ #08                                                         ; первый параметр специальной ветви входного A=1
FirstStep       equ #01                                                         ; шаг первого параметра общей ветви
SecondStep      equ #02                                                         ; шаг второго параметра обеих ветвей
ThirdStep       equ #03                                                         ; шаг третьего параметра общей ветви
                endmodule

                module ShipPreviewConst
PreviewPage     equ #14                                                         ; банк D3D 4 с установкой ROM 1
ColumnInset     equ #0D                                                         ; вычитаемое из пиксельной ширины текстового окна для верхней колонки
RowInset        equ #0E                                                         ; вычитаемое из пиксельной высоты текстового окна для верхней строки
                endmodule

                module HelpLineConst
Capacity        equ #0400                                                       ; физические 1024 слова, безопасный завершающий LDIR требует N<1024
                endmodule

                module HelpTextConst
SectionTitles   equ #E37C                                                       ; банк 7, начало физического CR-потока заголовков разделов справки
                endmodule

                module KeyLabelConst
FirstDirect     equ #21                                                         ; первый код, который обёртка передаёт одним вызовом DrawGlyph
FirstExpanded   equ #1E                                                         ; первый штатный код физической четырёхсимвольной подписи Enter
                endmodule

                module SettingsRowConst
EnvColumn       equ #0042                                                       ; пиксельная X значений среды относительно окна
GameColumn      equ #006E                                                       ; пиксельная X игровых значений относительно окна
                endmodule

                module SaveSlotConst
RomI            equ #3F                                                         ; I режима Spectrum ROM перед последовательностью DOS
SectorCount     equ #02                                                         ; фиксированный перенос двух секторов, всего 512 байтов
                endmodule

                module WeightedLoadConst
CargoRows       equ #1E                                                         ; число строк груза и байтов масштаба
EquipmentRows   equ #1E                                                         ; число кодов корабельного оснащения и пар порог, вес
SecondRows      equ #0E                                                         ; число количеств оснащения скиммера, у проверки порогов иные шаги HL и DE
ScaledMask      equ #0F                                                         ; младшие четыре разряда частного после деления количества на 16
                endmodule

                module EquipmentListConst
Column2X        equ #74                                                         ; X второй колонки в пикселях окна
Column3X        equ #86                                                         ; X третьей колонки в пикселях окна
Column4X        equ #9C                                                         ; X четвёртой колонки в пикселях окна
Column5X        equ #AE                                                         ; X пятой колонки в пикселях окна
EndQuantity     equ #80                                                         ; отдельный маркер конца количеств, не инверсный ноль
ShipMismatch    equ #FB                                                         ; глиф при отсутствии неотрицательного типа во всём наборе
ShipSetSize     equ #0004                                                       ; число байтов типов корабля на строку оснащения
FirstCursor     equ #1800                                                       ; X=0, Y=24 перед печатью CR-наименований
FirstRowY       equ #18                                                         ; первая числовая строка находится на Y=24
ColumnInset     equ #04                                                         ; дополнительный отступ колонок Вес и Уст в пикселях
                endmodule

                module SettingsEditConst
CapsShift       equ #1D                                                         ; код Caps Shift, он повторяет ожидание и не отменяет ввод
InkLimit        equ #38                                                         ; исключающая граница цифры 8 для Ink и Paper
BitLimit        equ #32                                                         ; исключающая граница цифры 2 для Bright
PendingGlyph    equ #5F                                                         ; подчёркивание перед ожиданием редактируемой клавиши
EnvLastRow      equ #0C                                                         ; последний исходный индекс установок среды
GameLastRow     equ #1A                                                         ; предел ScrollWindowRows для установок игры
ToggleCount     equ #04                                                         ; первые четыре индекса среды переключают Y и N
ColorStart      equ #0A                                                         ; первый цветовой индекс среды, Ink
BrightIndex     equ #0C                                                         ; индекс Bright, код также применяет его проверку к большим индексам
                endmodule


                module ContractMapConst
RomProbe        equ #0001                                                       ; абсолютный адрес двух исходных чтений ROM, это не адрес через HL
                endmodule


                module PackedResourceConst
CursorByte      equ #00                                                         ; текущий байт общего курсора IX, для слов битов, литералов, длин и смещений
PrefixBytes     equ #0C                                                         ; шесть байтов заголовка и шесть сохранённых финальных байтов
TailWords       equ #03                                                         ; число сохранённых слов конца результата
BitsPerWord     equ #10                                                         ; число битов little-endian слова резервуара
InitialWindow   equ #BF                                                         ; исходная циклическая маска диапазона, семь единиц и один ноль
GroupSeed       equ #80                                                         ; начальное значение счётчика двухбитовой группы длины
RepeatGroup     equ #03                                                         ; код продолжения длины в очередной двухбитовой группе
SpecialLength   equ #04                                                         ; значение длины, вводящее специальный префикс
ShortLength     equ #02                                                         ; граница отдельного формата ссылки длиной один байт
LengthAdjust    equ #FF                                                         ; ADC с FF сохраняет длины 1..3 и уменьшает остальные на один
OffsetSeed      equ #BF                                                         ; маркер двухбитового префикса смещения
SpecialSeed     equ #EF                                                         ; маркер компактного специального поля
NegativeHigh    equ #FF                                                         ; старший байт знакового восьмибитового смещения
EscapeMin       equ #E0                                                         ; нижняя граница расширения после старшего байта FF
TripleBias      equ #10                                                         ; поправка компактного смещения тройки после XOR с длиной
LongLengthSeed  equ #FC                                                         ; маркер семибитового поля длины либо терминатора
EndCode         equ #0F                                                         ; семибитовый терминатор восстановления шести финальных байтов
LiteralBias     equ #EA                                                         ; поправка перед удвоением длины пачки литералов
BasicEndCalc    equ #2758                                                       ; адрес end-calc ROM 48K, совместимое с возвратом в BASIC значение HL'
                endmodule


                module MusicCommandConst
EnableDeferred  equ #06                                                         ; LD B, n вместо JR в переключателе отложенной команды
SkipToneLimit   equ #1D                                                         ; смещение JR для обхода сравнения с целевой нотой
                endmodule


                module MusicSampleConst
FixedLevelBit   equ #00                                                         ; бит пропуска добавления маски огибающей
AccumShiftBit   equ #05                                                         ; бит сохранения шумового либо огибающего вклада
AccumToneBit    equ #06                                                         ; бит сохранения тональной поправки
AdjustUpBit     equ #06                                                         ; единица выбирает увеличение поправки уровня
AdjustBit       equ #07                                                         ; бит изменения поправки уровня из сэмпла
EnvShiftBit     equ #07                                                         ; выбор вклада огибающей и бита старшей тройки микшера
VolumePage      equ #DC                                                         ; старший байт страницы таблицы громкости
PitchPage       equ #DD                                                         ; старший байт страницы слов периодов нот
HighNibbleMask  equ #F0                                                         ; маска старшей тетрады для смещения уровня и раскрытия знака
ShiftMask       equ #1F                                                         ; пять младших битов сдвига огибающей после SRL E
MaxAdjust       equ #1F                                                         ; предел увеличения поправки уровня 31
NibbleBoundary  equ #10                                                         ; граница 16 при ограничении уровня и раскрытии знака
MaxLevel        equ #0F                                                         ; максимальный вычисленный базовый уровень 15
MixerMaskA      equ #09                                                         ; два формируемых бита микшера канала A
MixerMaskB      equ #12                                                         ; два формируемых бита микшера канала B
MixerMaskC      equ #24                                                         ; два формируемых бита микшера канала C
                endmodule


                ; числовые коды и лимит очереди, не набор битовых флагов
                module TextQueueConst
End             equ #00                                                         ; конечный маркер кольца
Free            equ #01                                                         ; свободная запись
Number          equ #02                                                         ; числовое значение в LowValue
Capacity        equ #10                                                         ; максимум чтений, маркер входит в лимит
                endmodule


                ; полные управляющие байты 7FFD для межбанковых вызовов Action
                module ActionBankPage
LoadPanel       equ #1E                                                         ; экран 7, банк 6 с распакованной панелью PANEL
LoadVoxel       equ #1B                                                         ; экран 7, банк 3 с загрузками VOXAL0 и VOXAL
LoadControls    equ #19                                                         ; экран 7, банк 1 с CONTROL0 и CONTROL до показа панели
LoadObjects     equ #1C                                                         ; экран 7, банк 4 с потоком моделей OBJECT3D
PrepareTables   equ #18                                                         ; экран 7, банк 0 для начальной подготовки таблиц ACTION
Runtime         equ #10                                                         ; ROM 1 и банк 0, фиксированное значение на выходе обёрток
Controls        equ #11                                                         ; ROM 1 и банк 1 с очередью Controls
                endmodule


                ; размер таблицы, исходные ограничения координат и страница адресов строк
                module BufferPointConst
ByteCount       equ #46                                                         ; 35 физических записей по два байта
MinCoordinate   equ #01                                                         ; нулевая координата заменяется шагом EdgeStep
EdgeStep        equ #02                                                         ; шаг коррекции нуля и правой границы X
XUpperLimit     equ #FE                                                         ; X от этого значения уменьшается на два
YIndexMask      equ #7F                                                         ; семибитовый индекс Y, это числовое поле
YUpperLimit     equ #5F                                                         ; Y от этого значения уменьшается на YFold
YFold           equ #40                                                         ; исходное смещение больших значений Y
LineHighPage    equ #94                                                         ; старший байт страницы таблицы HIGH адресов строк
                endmodule


                ; центр и фаза исходного табличного преобразования точек
                module BufferPointMotionConst
CenterY         equ #30                                                         ; центр Y в исходном преобразовании
CenterX         equ #80                                                         ; центр X в исходном преобразовании
SinePage        equ #99                                                         ; страница исходной синусоиды из ACTION
QuarterCycle    equ #40                                                         ; четверть 256-элементного периода для косинуса
                endmodule


                ; страницы двух исходных плоскостей квадратов
                module ControlsSquareConst
LowPage         equ #C3                                                         ; младшие байты квадратов индексов 0..255
HighPage        equ #C4                                                         ; старшие байты квадратов тех же индексов
                endmodule


                ; исходная маска и порог прямого допуска сравнения компонентов
                module ComponentCompareConst
HighMask        equ #7F                                                         ; разряд 7 исключён, младшие семь разрядов задают число
DirectLimit     equ #0A                                                         ; меньшая старшая часть сразу возвращает NZ
                endmodule


                ; поля упакованной затравки масок малой фигуры
                module SmallMaskConst
CountMask       equ #07                                                         ; числовое поле количества арифметических сдвигов
PixelsMask      equ #F8                                                         ; начальные пиксели до сдвигов и повторов
                endmodule


                ; текущий байт результата генератора экспоненциальной таблицы
                module ExponentialConst
ValueByte       equ #00                                                         ; текущий байт результата экспоненциальной таблицы по IX
                endmodule


                ; исходные пределы и фазы малого рисователя
                module SmallBodyConst
MaskByte        equ #00                                                         ; текущий байт симметричного профиля, читаемый по IX
LargeModePri    equ #01                                                         ; большой растр после малого профиля с основной затравкой
PrimaryEntry    equ #D9DF                                                       ; вход на AF, выполняется XOR A и выбирается основная затравка
                assert PrimaryEntry == Controls.DrawSmallBody.Entry + 1
ModeLimit       equ #04                                                         ; первый режим, для которого рисование не выполняется
RadiusLimit     equ #09                                                         ; исключённый верхний радиус
RadiusMin       equ #02                                                         ; минимальный допустимый радиус
XBias           equ #7F                                                         ; промежуточный горизонтальный центр и максимум смещения
YBias           equ #30                                                         ; вертикальный центр до применения смещения
YMaxOffset      equ #48                                                         ; максимальное принимаемое смещение Y
BytePixels      equ #08                                                         ; число пикселей в байте и порог левого отсечения
RightClipFrom   equ #F8                                                         ; X от этого значения исключает правый соседний байт
RasterFactor    equ #04                                                         ; старший байт до умножения адреса на 32
PhaseMask       equ #07                                                         ; числовая фаза пикселя внутри байта
RowBytes        equ #20                                                         ; байтовый шаг строки линейного растра
LowPagePass     equ #60                                                         ; исходный пропуск страниц ниже этой границы
BufferEndPage   equ #8C                                                         ; первая страница после линейного растра
BufferFirstPage equ #80                                                         ; первая страница линейного растра
UpperHalfBit    equ #07                                                         ; номер разряда верхней половины во внутренних флагах D
                endmodule


                ; границы и числовые результаты координатного классификатора
                module ActionRegionTypeConst
HLower          equ #47                                                         ; нижняя граница H областей 1 и 2
HMiddle         equ #4A                                                         ; граница H между областью 0 и областями 1, 2
HUpper          equ #4E                                                         ; исключённая верхняя граница H области 0
LLower          equ #34                                                         ; нижняя граница L области 1
LInset          equ #36                                                         ; нижняя граница L области 0
LMiddle         equ #38                                                         ; граница L между областями 1 и 2
LInsetEnd       equ #3A                                                         ; исключённая верхняя граница L области 0
LUpper          equ #3B                                                         ; исключённая верхняя граница L области 2
Federation      equ #00                                                         ; код области «Федерация Галактики»
Confederation   equ #01                                                         ; код области «Конфедерация Первых»
Commonwealth    equ #02                                                         ; код области «Содружество Миров»
FreeLands       equ #03                                                         ; код области «Свободные Земли»
                endmodule


                ; разбиение выходного байта и исключённый старший индекс
                module ControlsSeededParametersConst
HashMask        equ #07                                                         ; три младших разряда свёртки зерна
PairMask        equ #03                                                         ; двухбитное числовое поле
MiddleMask      equ #3C                                                         ; средние четыре разряда инвертированного байта
OutsideHigh     equ #04                                                         ; старший индекс вне трёх прямоугольных областей
                endmodule


                ; исходные таблицы и размеры набора параметров
                module ControlsParameterTablesConst
OutputByte      equ #00                                                         ; текущий байт выходного набора параметров по IX
ValueTemplates  equ #DF25                                                       ; начало шаблонов параметров, группа 4 перекрывает коэффициенты
RowTemplates    equ #DEDC                                                       ; начало девятибайтовых строковых шаблонов с шагом группы 16
RowStride       equ #0006                                                       ; физический шаг выходных строк
DefaultGroup    equ #03                                                         ; группа при нулевом индексе свёртки
RecordCount     equ #0F                                                         ; число последовательных параметров
ExtraRows       equ #08                                                         ; число строк после первой неизменённой
                endmodule


                ; полный исходный управляющий байт верхнего окна ACTION
                module ActionParameterActivationConst
Bank0Value      equ #10                                                         ; управляющий байт выбора верхнего банка 0
                endmodule


                ; исходные маски упаковки адреса и шаг экранной группы
                module ControlsRadarConst
ForwardStep     equ #01                                                         ; приращение номера при переносе для неотрицательного движения, вычитается из фазы
BackStep        equ #FF                                                         ; отрицательная единица для обратного хода при переносе
PeriodMask      equ #0F                                                         ; маска номера строки в периоде фона
PeriodRows      equ #10                                                         ; число адресов в таблице возвратов
Periods         equ #05                                                         ; число периодов по 16 строк, с учётом последнего дополнения
FinalPass       equ #01                                                         ; один проход оставшихся строк снизу
RowEnd          equ #48B2                                                       ; адрес сразу за десятью байтами первой строки, X=64..143, Y=104
GridWord        equ #5555                                                       ; пара байтов горизонтальной линии в конце периода
GridColumn      equ #80                                                         ; левый пиксель пары в чётных строках фона
BlankColumn     equ #00                                                         ; нулевой младший байт пары в нечётных строках до горизонтальной линии
CenterTop       equ #572C                                                       ; первый байт верхнего ряда центральной метки, X=103, Y=143
CenterMiddle    equ #504C                                                       ; первый байт среднего ряда центральной метки, X=103, Y=144
CenterX         equ #68                                                         ; горизонтальное начало отсчёта в пикселях
CenterY         equ #90                                                         ; вертикальное начало отсчёта в пикселях
Left            equ #40                                                         ; первый допустимый X основания линии
RightLimit      equ #8D                                                         ; первый исключённый X основания линии
Top             equ #6B                                                         ; первая допустимая строка основания и вершины линии
BottomLimit     equ #B5                                                         ; первая исключённая строка основания и вершины линии
MagnitudeLimit  equ #80                                                         ; недопустимый модуль знакового байта координаты, исходное значение минус 128
EndByte         equ #80                                                         ; значение обеих половин слова конца списка, при одном старшем #80 слот пропускается
HiddenClass     equ #15                                                         ; второй код, исключённый до вычисления координат
ForcedGlyph     equ #01                                                         ; индекс значка при TargetIdentity равном #FF
                ; проверка согласованности маски и высоты фона
                assert PeriodMask + 1 == PeriodRows
                assert Periods * PeriodRows == 80
                endmodule


                module ControlsThreeRowGlyphConst
HighMergeMask   equ #F8                                                         ; старшие разряды для объединения группы Y и номера строки
LowMergeMask    equ #C7                                                         ; разряды объединения байтового X и группы Y
LowThreeMask    equ #07                                                         ; младшие три разряда, фаза X либо номер строки группы
CharRowStride   equ #20                                                         ; шаг следующего восьмистрочного знакоместа в младшем адресе
CharHeight      equ #08                                                         ; число страниц строк восьмистрочного знакоместа
                endmodule


                ; исходные экранные зоны и управляющие коды трёх знаков
                module ControlsGlyphIndicatorsConst
SkipFirstMode   equ #01                                                         ; числовой код пропуска первого знака
VectorSentinel  equ #80                                                         ; точный OR-маркер отсутствия второго входа
LeftCenterX     equ #A0                                                         ; байтовый центр X первых двух знаков
LeftMinX        equ #98                                                         ; нижняя граница левой зоны X
LeftEndX        equ #A6                                                         ; исключённая верхняя граница левой зоны X
LeftMaxX        equ #A5                                                         ; последний допустимый левый X
RightCenterX    equ #B8                                                         ; байтовый центр X третьего знака
RightMinX       equ #B0                                                         ; нижняя граница правой зоны X
RightEndX       equ #BE                                                         ; исключённая верхняя граница правой зоны X
RightMaxX       equ #BD                                                         ; последний допустимый правый X
CenterY         equ #70                                                         ; байтовый центр Y всех трёх знаков
MinY            equ #68                                                         ; нижняя граница Y
EndY            equ #76                                                         ; исключённая верхняя граница Y
MaxY            equ #75                                                         ; последний допустимый Y
TopRow0SP       equ #48B8                                                       ; исходный SP очистки, верхняя группа, строка 0
BottomRow0SP    equ #48D8                                                       ; исходный SP очистки, нижняя группа, строка 0
TopRow1SP       equ #49B8                                                       ; исходный SP очистки, верхняя группа, строка 1
BottomRow1SP    equ #49D8                                                       ; исходный SP очистки, нижняя группа, строка 1
TopRow2SP       equ #4AB8                                                       ; исходный SP очистки, верхняя группа, строка 2
BottomRow2SP    equ #4AD8                                                       ; исходный SP очистки, нижняя группа, строка 2
TopRow3SP       equ #4BB8                                                       ; исходный SP очистки, верхняя группа, строка 3
BottomRow3SP    equ #4BD8                                                       ; исходный SP очистки, нижняя группа, строка 3
TopRow4SP       equ #4CB8                                                       ; исходный SP очистки, верхняя группа, строка 4
BottomRow4SP    equ #4CD8                                                       ; исходный SP очистки, нижняя группа, строка 4
TopRow5SP       equ #4DB8                                                       ; исходный SP очистки, верхняя группа, строка 5
BottomRow5SP    equ #4DD8                                                       ; исходный SP очистки, нижняя группа, строка 5
TopRow6SP       equ #4EB8                                                       ; исходный SP очистки, верхняя группа, строка 6
BottomRow6SP    equ #4ED8                                                       ; исходный SP очистки, нижняя группа, строка 6
TopRow7SP       equ #4FB8                                                       ; исходный SP очистки, верхняя группа, строка 7
BottomRow7SP    equ #4FD8                                                       ; исходный SP очистки, нижняя группа, строка 7
                endmodule

                ; исходные адреса и предел шестой шкалы панели ACTION
                module ActionPanelGaugesConst
FirstTarget     equ #49A1                                                       ; верхний байт первой шестистрочной шкалы
SecondTarget    equ #49E1                                                       ; верхний байт второй шестистрочной шкалы
ThirdTarget     equ #5121                                                       ; верхний байт третьей шестистрочной шкалы
FourthTarget    equ #5181                                                       ; верхний байт четвёртой шестистрочной шкалы
FifthTarget     equ #51C1                                                       ; верхний байт пятой шестистрочной шкалы
SixthTarget     equ #49B9                                                       ; верхний байт шестой шестистрочной шкалы
MaxSixthValue   equ #2E                                                         ; последний допустимый результат шестой шкалы, 46
SixthEndValue   equ #2F                                                         ; первое значение, требующее насыщения, 47
                endmodule

                ; исходный шаг обработки околонулевого знакового слова
                module ActionNearZeroWordConst
Step            equ #0002                                                       ; величина вычитания из модуля исходного слова
                endmodule


                ; константы проверки ракет, указатели сообщений относятся к Controls банка 1
                module ActionMissileLaunchConst
NoTarget        equ #00FF                                                       ; код отсутствия захвата
DelayTicks      equ #0005                                                       ; положительное значение, уменьшаемое UpdateFrame
NoTargetText    equ #F2C5                                                       ; указатель сообщения об отсутствии захваченной цели, банк 1
EmptyStockText  equ #F280                                                       ; указатель сообщения об исчерпанных ракетах, банк 1
                endmodule


                ; адреса текстов списания ракеты, Controls банка 1
                module ActionMissileConsumeConst
LaunchedText    equ #F2E9                                                       ; сообщение о пуске
RemainingText   equ #F26D                                                       ; начало фразы остатка
MissilesText    equ #F277                                                       ; конец фразы остатка
                endmodule


                ; преобразование индексов записей и индекс PLAYER, память не выделяется
                module ActionRecordIndexConst
BaseHigh        equ #A1                                                         ; база преобразований с шагом 64 байта
PlayerIndex     equ #1A                                                         ; индекс PLAYER, #A100+#40*#1A=#A780
                endmodule


                ; подтверждённые значения создания записи ракеты
                module ActionMissileCreateConst
PlayerLaunch    equ #01                                                         ; признак пуска игроком для состояния ракеты, ноль у ракеты персонажа
MissileModel    equ #90                                                         ; байтовое смещение пары в таблице моделей OBJECT3D для ракеты класса #11
TrackState      equ #08                                                         ; обработка связанной цели и проверка результата попадания
TargetStep      equ #02                                                         ; предельный шаг фаз наведения, при освобождении записи сохраняется
ActionSound     equ #EDA8                                                       ; поток канала A в ACTION банка 0
LostText        equ #F248                                                       ; сообщение о потерянной цели, Controls банка 1
InitialComp2    equ #0190                                                       ; третья компонента входа TransformVectorTransposed, 400 внутренних числовых единиц вектора 0, 0, 400
FallbackParam   equ #000A                                                       ; EffectReserve при поле Fallback
PreferredParam  equ #0032                                                       ; EffectReserve при поле Preferred
ParamSelectBit  equ #03                                                         ; номер бита ReuseByte, выбирающего начальный EffectReserve ракеты
ParamSelectMask equ #08                                                         ; маска выбора PreferredParam вместо FallbackParam по ReuseByte
MissileClass    equ #0011                                                       ; ClassCode создаваемой записи
PlayerIndex     equ #001A                                                       ; совместимое имя индекса стрелявшего PLAYER
                assert PlayerIndex == ActionRecordIndexConst.PlayerIndex
                endmodule


                ; подтверждённый предел модуля старшего байта координаты
                module ActionProjectedBoundsConst
HighByteLimit   equ #0A                                                         ; модуль signed8 старшего байта должен быть меньше 10
                endmodule


                ; исходные параметры таблицы двух граничных осей
                module ActionProjectionClipConst
SquarePage      equ #98                                                         ; старший байт исходной страницы нормированных квадратов
WidthBase       equ #48                                                         ; перед SRA задаёт центр первой оси 36
HeightBase      equ #42                                                         ; перед SRA задаёт центр второй оси 33
                endmodule


                ; проверенные коды и пределы локальных входов E506 и E51F
                module ActionCloseRecordConst
IgnoredClass    equ #14                                                         ; второй класс без обработки в корневом входе
TransferClass   equ #12                                                         ; авторский T_STATION, часть станции и класс передачи следующему режиму
ComponentBit    equ #04                                                         ; номер проверяемого бита ReuseByte дополнительного входа
HighLimit       equ #04                                                         ; верхний исключённый предел преобразованного старшего байта
                endmodule


                ; исходные параметры сопровождения и назначения цели
                module ActionAimFollowConst
DistanceLimit   equ #0010                                                       ; оба модуля должны быть строго меньше 16
CenterX         equ #0077                                                       ; экранный центр X
CenterY         equ #002B                                                       ; экранный центр Y
CaptureSound    equ #EE02                                                       ; шесть строк потока назначения цели
FullSound       equ #EE1B                                                       ; шесть строк потока трёх занятых целей
FullText        equ #F258                                                       ; указатель сообщения Controls банка 1
RecordBias      equ #5F00                                                       ; прибавление эквивалентно вычитанию A100 по модулю 65536
                endmodule


                ; исходные маркеры связанной очереди, это полные числовые значения
                module ActionRenderQueueConst
EndLink         equ #01                                                         ; конец цепочки Next, не свободное физическое смещение
FullOffset      equ #FC                                                         ; буфер из 18 узлов исчерпан
Page            equ #8F                                                         ; старший байт адресов runtime-узлов
                endmodule


                ; исходные параметры выбора и единичного коэффициента
                module ActionRenderCoefficientsConst
OneAxisBit      equ #00                                                         ; номер бита режима одной фазы
Unit            equ #7F                                                         ; исходный единичный байтовый коэффициент
                endmodule


                ; исходные параметры копирования OBJECT3D
                module ActionObjectCopyConst
PointerPage     equ #9E                                                         ; страница исходных little-endian указателей
NearDepthEnd    equ #1F                                                         ; исключающий порог старшего байта глубины для второго указателя пары
DataPage        equ #14                                                         ; полная конфигурация 7FFD для OBJECT3D банка 4
LengthMask      equ #0F                                                         ; число следующих байтов переменной записи, нуль задаёт конец
                endmodule


                ; исходные центры и полный код отказа перспективы ACTION
                module ActionPerspectiveConst
FirstCentre     equ #30                                                         ; исходный центр первого экранного слова
SecondCentre    equ #80                                                         ; исходный центр второго экранного слова
RejectedHigh    equ #80                                                         ; полный числовой код старшего байта при отказе, не битовая маска
                endmodule


                ; исходные коды группы и страница рабочего стека
                module ActionVertexGroupConst
WorkHigh        equ #8E                                                         ; старший байт страницы рабочего стека и кодов
WorkPage        equ #8E00                                                       ; исходная страница рабочего SP
SingleCode      equ #0001                                                       ; одна комбинация 0
AntipodeCode    equ #0081                                                       ; комбинация 0 и её покомпонентное отрицание
                endmodule


                ; исходная подготовка прохода объекта
                module ActionObjectVerticesConst
InitialOffset   equ #04                                                         ; рабочий SP первой точки на четыре байта выше начала страницы
ScaleLimit      equ #06                                                         ; верхний показатель масштаба для выбора смещений JR
                endmodule


                ; парные признаки границ, младшая тетрада снаружи, старшая её отрицание
                module ActionVertexCodeConst
FirstLimit      equ #60                                                         ; первая координата допустима от 0 до 95
InverseMask     equ #F0                                                         ; инверсия старшей копии тетрады сторон
SecondHighBit   equ #00                                                         ; Second не меньше 256
SecondNegBit    equ #01                                                         ; Second отрицателен
FirstHighBit    equ #02                                                         ; First не меньше 96
FirstNegBit     equ #03                                                         ; First отрицателен
                endmodule


                module ActionClipProductConst
ZeroBound       equ #0000                                                       ; нулевая граница обеих осей
FirstMaximum    equ #005F                                                       ; первая ось, последняя допустимая координата
SecondMaximum   equ #00FF                                                       ; вторая ось, последняя допустимая координата
                endmodule


                module ActionClipIntersectionConst
OutputPage      equ #90                                                         ; существующая страница пар выходных байтов
                endmodule


                module ActionClipCornerConst
TopLeft         equ #0000                                                       ; упакованный угол, E как Second, D как First
TopRight        equ #00FF                                                       ; упакованный угол, E как Second, D как First
BottomLeft      equ #5F00                                                       ; упакованный угол, E как Second, D как First
BottomRight     equ #5FFF                                                       ; упакованный угол, E как Second, D как First
                endmodule


                ; SeenFlags, младшие биты отметок углов, старшая тетрада сохраняется
                module ActionClipSeenBits
BottomRight     equ #00                                                         ; номер разряда отметки угла
BottomRightMask equ #01                                                         ; маска одной отметки, нуль означает угол ещё не отмечен
BottomLeft      equ #01                                                         ; номер разряда отметки угла
BottomLeftMask  equ #02                                                         ; маска одной отметки, нуль означает угол ещё не отмечен
TopRight        equ #02                                                         ; номер разряда отметки угла
TopRightMask    equ #04                                                         ; маска одной отметки, нуль означает угол ещё не отмечен
TopLeft         equ #03                                                         ; номер разряда отметки угла
TopLeftMask     equ #08                                                         ; маска одной отметки, нуль означает угол ещё не отмечен
                endmodule


                module ActionPolygonConst
TableLowPage    equ #CF                                                         ; страница младших байтов целей
OutsideMask     equ #0F                                                         ; младшие признаки выхода за границы
MinimumBytes    equ #06                                                         ; три пары байтов выходного полигона
                endmodule


                module ActionSingleEdgeConst
NoCorners       equ #01                                                         ; полный запрет фактического добавления углов
SegmentBytes    equ #04                                                         ; две пары выходного ребра
                endmodule


                module ActionLineRasterConst
RowBytes        equ #20                                                         ; шаг строки линейного буфера
PhaseMask       equ #07                                                         ; фаза пикселя внутри байта
MaskPage        equ #E0                                                         ; страница исходных масок
SetOffset       equ #10                                                         ; смещение прямых масок OR/XOR
ClearOffset     equ #18                                                         ; смещение инверсных масок AND
AndOpcode       equ #A1                                                         ; команда AND C
OrOpcode        equ #B1                                                         ; команда OR C
XorOpcode       equ #A9                                                         ; команда XOR C
CarryBranch     equ #38                                                         ; команда JR C
NoCarryBranch   equ #30                                                         ; команда JR NC
                endmodule


                module ActionPolygonRowSelectionConst
StopOffset      equ #36                                                         ; смещение JR NC из D22B к восстановлению CPU-стека D263
LeftOffset      equ #45                                                         ; смещение JR NC из D22B к подготовке левого ребра D272
RightOffset     equ #3B                                                         ; смещение JR NC из D22B к переходнику правого ребра D268
                endmodule


                module ActionPacketRendererConst
CountMask       equ #0F                                                         ; число вершин в младшей тетраде
MaterialMask    equ #07                                                         ; числовое поле материала грани после четырёх сдвигов
MaterialToggle  equ #60                                                         ; инверсия битов 6 и 5 в полном заголовке грани OBJECT3D
LineModeMask    equ #30                                                         ; числовое поле операции линии в разрядах 5..4
AttachBit       equ #06                                                         ; бит связи линии с предыдущей ориентацией
PointPage       equ #8E                                                         ; страница исходных пятибайтовых проецированных точек
XorModeWord     equ #38A9                                                       ; пара XOR C и JR C
AndModeWord     equ #30A1                                                       ; пара AND C и JR NC
OrModeWord      equ #38B1                                                       ; пара OR C и JR C
OrSelector      equ #10                                                         ; числовой селектор OR в исходном положении поля
                endmodule


                module ActionClippedPacketRendererConst
LowNibbleMask   equ #0F                                                         ; младшая тетрада длины записи либо сторон отсечения, роль определяется блоком
                endmodule


                module ActionWorkBufferConst
BufferEnd       equ #8C00                                                       ; исключённый верхний адрес 96 линейных строк
FillWord        equ #FFFF                                                       ; два исходных байта заполнения FF
BlockCount      equ #60                                                         ; 96 блоков по 16 PUSH и 32 байта
                assert BufferEnd == FlightViewport.Base + FlightViewport.Bytes
                assert FlightViewport.Bytes == BlockCount * #20
                endmodule


                module IntroSamplerConst
ChainEntry      equ #9100                                                       ; вход 64 развёрнутых выборок, уже существующий код
LookupPage      equ #93                                                         ; старший байт таблицы замены младшего адреса
                endmodule


                module IntroScrolledConst
ChainEntry      equ #7E00                                                       ; вход 64 семибайтовых выборок
RowCount        equ #10                                                         ; число страниц назначения на один вызов
FirstColumn     equ #C0                                                         ; начальная колонка 64-байтового хвоста страницы
                endmodule


                module StationExitConst
ShadowPage      equ #18                                                         ; банк 0, экран 7 и ROM 1 перед обращением к TR-DOS
LowerPixels     equ #5000                                                       ; первый байт нижней трети экрана банка 5, строка 128
UnusedCount     equ #02FF                                                       ; исходный счётчик, затирается до первого LDIR
PixelOperand    equ #4215                                                       ; адрес операнда LD HL после переноса из области перехода IM 2
                endmodule

                module BootstrapMoveConst
CoreBytes       equ #1C6A                                                       ; длина станционного ядра от BuildSpriteLineTable до конца DrawPlayerStatus
ExitSource      equ #7EC0                                                       ; начало копии LoadAction после переноса ядра
ExitBytes       equ #0100                                                       ; страница перехода, 204 байта перенесённого ядра и 52 байта прежней раскладки
StateBytes      equ #0200                                                       ; размер состояния между началом счётчика станции и концом хвоста передачи
StationSource   equ #6319                                                       ; исходный адрес загруженного станционного загрузчика
StationBytes    equ #02B5                                                       ; 693 байта кода и данных, переносимых в 4000
ActionSource    equ #6043                                                       ; исходный адрес загруженного полётного загрузчика
ActionBytes     equ #01FA                                                       ; 506 байтов кода и данных, переносимых в 4200
                endmodule


                module IntroScreenConst
BitmapSource    equ #6E31                                                       ; начало несжатого экрана, затем адрес исполнения распаковщика второго экрана
TableArea       equ #6000                                                       ; начало очищаемой области таблиц перед построением эффектов
TableTail       equ #03FF                                                       ; длина перекрывающегося заполнения после первого нуля
AttrTail        equ #01FF                                                       ; ещё 511 атрибутов после первого, нижняя треть сохраняется
GetPC           equ #1FC6                                                       ; ROM POP HL, RET Z, JP (HL), требуется Z=0
PCDeltaSeed     equ #8E                                                         ; после INC E смещение от адреса продолжения до потока равно 008F
GroupMarker     equ #56                                                         ; маска управляющих позиций переменной группы из семи битов
GroupSeed       equ #FE                                                         ; начальный накопитель группы E9..FF
ExtendedCode    equ #F9                                                         ; код расширения длины, нулевое расширение завершает поток
LongOffsetLimit equ #FD                                                         ; порог старшего байта смещения для поправки длины
AttributesHigh  equ #58                                                         ; граница логических пикселей и линейных атрибутов
SourceClearFrom equ #8F93                                                       ; первый обнуляемый байт исходного окна после переноса экрана
SourceClearRest equ #306C                                                       ; байты после первого до верхней границы #C000
                endmodule


                module IntroLookupConst
TextureBase     equ #8000                                                       ; начало рабочей текстуры в фиксированном банке 2
TextureBytes    equ #1300                                                       ; 38 строк по 128 байтов, сохраняемых в банке 4
BankBytes       equ #4000                                                       ; размер страницы RAM для очистки либо переноса текстуры
PointerRows     equ #F000                                                       ; 256 строк выбора по 16 байтов в банке 1
ColumnChain     equ #D000                                                       ; 64 копии шаблона ColumnSample для выборки столбцов
ColumnTables    equ #D800                                                       ; начало таблиц выбора столбцов банка 1
ResultBase      equ #9800                                                       ; таблица старших полубайтов для смешивания фаз
MirrorSource    equ #80D0                                                       ; четвёртая строка выборки, смещение 16 в строке из 64 байтов
MirrorHalf      equ #8800                                                       ; начало второй половины текстуры, отражение первых 32 строк
LookupBase      equ #9300                                                       ; таблица 256 результатов суммы четырёх фаз
ResultPage      equ #98                                                         ; старший байт таблицы результата по сумме
FirstPhase      equ #9400                                                       ; первая таблица выборок
SecondPhase     equ #9500                                                       ; вторая таблица выборок
ThirdPhase      equ #9600                                                       ; третья таблица выборок
FourthPhase     equ #9700                                                       ; четвёртая таблица выборок
SumChain        equ #9900                                                       ; 256 созданных копий PhaseSum
CopyChain       equ #A800                                                       ; 304 пары POP HL и LD (nn), HL с завершающим JP
                endmodule


                module IntroAttrConst
LookupOrigin    equ #89                                                         ; исходные H и L адреса первой пары в эффекте табличной выборки
ColumnOrigin    equ #C0                                                         ; исходные H и L в эффекте столбцов банка 1
ScrollOrigin    equ #80                                                         ; исходные H и L при прокрутке в фиксированном банке 2
WriterRows      equ #08                                                         ; строк матрицы, для каждой строки D увеличивается на 1
WordsPerRow     equ #04                                                         ; слов в строке, между адресами соседних пар шаг 2
WriterWords     equ #20                                                         ; восемь строк по четыре слова, на каждое слово отводится четыре байта кода
PopWord         equ #E1                                                         ; код POP HL, чтение двух очередных байтов матрицы через SP
StoreWord       equ #22                                                         ; код LD (nn), HL, далее построитель вписывает младший и старший байты назначения
FirstMatrix     equ #60C0                                                       ; первая матрица 32 слов атрибутов
SecondMatrix    equ #61C0                                                       ; вторая матрица 32 слов атрибутов
                endmodule


                module IntroFrameConst
FirstRecords    equ #6000                                                       ; первая таблица 38 записей источника и назначения
SecondRecords   equ #6100                                                       ; вторая таблица 38 записей источника и назначения
IncrementD      equ #14                                                         ; исходный opcode INC D для коррекции страницы назначения
                endmodule


                module IntroLookupRowsConst
FirstRows       equ #0D                                                         ; первый участок из 13 строк по 64 байта
SecondRows      equ #19                                                         ; второй участок из 25 строк по 64 байта
FirstWords      equ #AD00                                                       ; начало первых 13 строк, по 128 байтов указателей на строку
SecondWords     equ #B380                                                       ; продолжение после 13 умножить на 128 байтов
FirstBuffer     equ #8000                                                       ; начало 2432-байтового буфера выборок
SecondBuffer    equ #8340                                                       ; продолжение после 13 умножить на 64 байта
                endmodule


                ; четыре трактовки одного физического байта, до определения роли действует FActionRecord.Unknown11
                ; [потребители поля](../../Docs/ActionObjectRecords.md#контекстные-роли-байта-11)
                module ActionRecordRole
DecayCount      equ FActionRecord.Unknown11                                     ; оставшееся число входов State07 до освобождения, ноль означает 256
AttackThreshold equ FActionRecord.Unknown11                                     ; порог L для связанной атаки в State02 и State10, равенство передаёт проверку ракетному окну
PlayerMissile   equ FActionRecord.Unknown11                                     ; происхождение ракеты в State08, неноль разрешает сообщения игроку
CargoAmount     equ FActionRecord.Unknown11                                     ; количество груза класса #13 для переноса в запас выбранного вида
                assert FActionRecord.Unknown11 == #11
                endmodule


                module ActionReuseConst
ReusableHigh    equ #80                                                         ; полный старший байт Component0 доступной записи
ReusableLow     equ #00                                                         ; младший байт кода 8000, отличается от маркера конца 80
SkipOnce        equ #FF                                                         ; первое достижение записи поиском обнуляет код и пропускает её
SpawnBlockBit   equ #02                                                         ; бит запрета повторного запроса класса 9 и попытки создать груз у класса 8 в State05
SpawnBlockMask  equ #04                                                         ; маска запрета, при нуле остаются проверки R, потока и наличия свободной записи
                assert SpawnBlockMask == (1 << SpawnBlockBit)
                endmodule


                module ActionOffsetConst
HalvedClass     equ #14                                                         ; полный код класса с временно делимыми вычитаемыми словами
                endmodule


                module ActionRecordScaleConst
StackIntoPage   equ #AB22                                                       ; адрес RET селектора страниц, на него попадает PUSH BC при SP=#AB24
                ; [переход через остаток банка 4](../../Docs/ActionRecordScale.md#переход-через-остаток-банка-4)
ReuseBranch     equ #E521                                                       ; смещение ReuseByte образует JR, код BIT задаёт переход на RotateAgain
EnterRomCall    equ #E548                                                       ; CALL PO в ПЗУ через младший байт адреса TransferToStationLoader
RotateAgain     equ #E589                                                       ; возврат с ReuseBranch с установленным переносом и HL=200
ReturnDirect    equ #E5C6                                                       ; RET через младший байт адреса CheckBound0 сразу возвращает диспетчеру
JumpByScale     equ #E612                                                       ; старший байт адреса FindRecordByCode образует JP (HL), HL=200
                ; [входы из нечётных смещений](../../Docs/ActionRecordScale.md#переходы-при-нечётных-смещениях)
ReloadLoop      equ #E58C                                                       ; вход через ED E5 из адреса Active2, далее повторное чтение ModelOffset
ReadAgain       equ #E591                                                       ; повторный вход в чтение слова по текущему A, пропуская загрузку из записи
KeepShift       equ #E592                                                       ; вход по младшему байту адреса ReadObjectHeaderWord, CALL Z пропускается
SubtractZero    equ #E596                                                       ; повторное вычитание при H=0 сохраняет смещение JR
SkipReturn      equ #E598                                                       ; вход RET Z по младшему байту InitialValue, при смещении F9 возврат пропускается
StackLoopEntry  equ #E59C                                                       ; вход PUSH HL по старшему байту адреса изменяемого JR в банке 0
SkipBase        equ #0006                                                       ; из старшего байта заголовка получается смещение JR 6-e
InitialValue    equ #00C8                                                       ; исходное слово перед цепью удвоений
                endmodule


                module ActionRecordUpdateConst
LowByteEntry    equ #E5A5                                                       ; вход LD A, L по байту операнда LimitBias в банке 0
LimitBias       equ #007D                                                       ; из старшего байта масштабированного HL получается граница B
NearLimit       equ #0008                                                       ; исключённый предел нормализованных старших байтов в близкой области
WarningArmed    equ #0080                                                       ; бит 7 разрешает однократный запрос после входа в близкую область
WarningSent     equ #0018                                                       ; после запроса бит 7 сброшен, отказ очереди не вооружает защёлку повторно
DockingText     equ #F3B9                                                       ; адрес сообщения о зоне стыковки в Controls банка 1
                endmodule


                module ActionRootCacheConst
InitialPage     equ #00C0                                                       ; страница начальной оценки в Controls банка 1, следующие две страницы дают базовое слово
NegativeHigh    equ #00FF                                                       ; старший байт подготовки отрицательной нечётной разности
FirstOddStep    equ #FFFF                                                       ; первая разность -1 для малого слова
                endmodule


                module ActionComponentEncodeConst
SignBit         equ #07                                                         ; знаковый разряд старшего байта кодируемого слова
                endmodule


                ; константы исходного алгоритма CF0B..D164, память не выделяется
                module ControlsProjectConst
SignBit         equ #0007                                                       ; разряд знака High в фазе проекции
HighMask        equ #007F                                                       ; старшие семь бит 23-разрядного модуля
FirstCoord      equ #0003                                                       ; начальный счётчик двух координат в альтернативном C
DepthLimit      equ #A000                                                       ; порог максимального радиуса и исходная дальняя граница
RadiusScale     equ #00A0                                                       ; числитель масштабирования радиуса
RadiusMax       equ #00FF                                                       ; радиус ближней области
WordBits        equ #0008                                                       ; число сдвигов одной ступени нормализации
FullShiftMax    equ #0017                                                       ; предельное число сдвигов внутреннего отношения
XPlusBit        equ #0000                                                       ; разряд направления прибавления OffsetX
YMinusBit       equ #0001                                                       ; разряд направления вычитания OffsetY
XWithinBit      equ #0002                                                       ; разряд горизонтального N<=Q
YWithinBit      equ #0003                                                       ; разряд вертикального N<=Q
ProjectionOK    equ #0001                                                       ; успешное завершение проекции
                endmodule


                ; числовые классы существующих фильтров ACTION
                module ActionFilterClassConst
Class5          equ #05                                                         ; исходный числовой код класса 5
Class6          equ #06                                                         ; исходный числовой код класса 6
Class7          equ #07                                                         ; исходный числовой код класса 7
Class14         equ #0E                                                         ; исходный числовой код класса 14
                endmodule



                ; числовые пороги исходного выбора записи по потоку 10
                module ActionRandomRecordConst
Threshold       equ #A0                                                         ; граница младшего байта нового слова
DefaultCode     equ #1A                                                         ; индекс PLAYER, возвращаемый без поиска обычных записей
ClassZero       equ #00                                                         ; исключённый нулевой класс
Class18         equ #12                                                         ; отдельный разрешённый класс 18
ClassLimit      equ #10                                                         ; первая запрещённая граница после классов 1..15
                endmodule



                ; числовые коды исходной цели Class09
                module ActionClass9Const
ProximityState  equ #0D                                                         ; HandleSelectedRecordProximity, связь сохраняется
WideVectorState equ #01                                                         ; StepSelectedWideVector, обычная ветвь класса 9 сбрасывает связь
NoLinkIndex     equ #FF                                                         ; исходный сброс LinkedIndex в настройщиках связи
FlagThreshold   equ #70                                                         ; порог сравнения R, влияющий только на выходные флаги
                endmodule



                ; исходный код записи при выборе связи класса 0
                module ActionClass0Const
LinkedState     equ #02                                                         ; HandleLinkedTargetState, состояние обработки связи
                endmodule



                ; пороги и числовые классы исходного выбора опоры F51E
                module ActionPreferredRecordConst
RLimit          equ #E6                                                         ; граница чтения R для дополнительного выбора
WordLimit       equ #28                                                         ; верхняя исключённая граница нового L
GateLimit       equ #50                                                         ; нижняя включённая граница StatusCode
Class3          equ #03                                                         ; класс, запрещающий обновление
SpawnState      equ #0B                                                         ; SpawnPeriodicClass3Record, обработчик создания детей
                endmodule



                ; бит знака и единица исходного отрицания DE:HL
                module ActionAbs32Const
SignBit         equ #07                                                         ; разряд знака полного числа в старшем байте D
NegateUnit      equ #0001                                                       ; единица, прибавляемая к дополненному младшему слову
                endmodule



                ; исходная страница и смещения кодировщика знакового отношения
                module ActionRatioCodeConst
SignBit         equ #07                                                         ; разряд знака старшего байта слова
TableHigh       equ #9A                                                         ; старший байт исходной страницы 9A00
QuarterCode     equ #40                                                         ; смещение одной четверти либо положительный код ограничения
HalfCode        equ #80                                                         ; дополнительное смещение половины диапазона
NegativeLimit   equ #C0                                                         ; код ограничения при разных входных знаках
                endmodule



                ; исходная граница записи первого байтового кода
                module ActionCodeStepConst
FirstMinDiff    equ #02                                                         ; первый код записывается только при модуле разности не меньше двух
                endmodule



                ; граница и маркер исходного счётчика записей класса 3
                module ActionClass3CountConst
BeforeHigh      equ #A0C1                                                       ; исходная позиция High перед первым шагом списка, память не выделяется
                assert BeforeHigh == ActionObjectRecords.Record00.Components.Component0.High - FActionRecord
EndLow          equ #80                                                         ; полный Low маркера при High=80
MaxCount        equ #02                                                         ; насыщение счётчика и конечное сравнение
                endmodule



                ; смещения читаемого представления, формат остальных байтов не переопределяется
                module ActionNearWordsConst
Upper0Low       equ #02                                                         ; младший байт первого читаемого слова
Upper0High      equ #03                                                         ; старший байт первого слова
Upper1Low       equ #06                                                         ; младший байт второго читаемого слова
Upper1High      equ #07                                                         ; старший байт второго слова
Upper2Low       equ #0A                                                         ; младший байт третьего читаемого слова
Upper2High      equ #0B                                                         ; старший байт третьего слова
SignBit         equ #07                                                         ; знаковый бит старшего байта
Limit           equ #3C                                                         ; исключённая верхняя граница свёрнутого слова
                endmodule



                ; исходное насыщение трёх изменяемых координат
                module ActionClampWordsConst
HighMask        equ #80                                                         ; бит 15 модуля исключает сохранение нижнего слова
Saturation      equ #7F00                                                       ; исходная подстановка при модуле не меньше 8000
                endmodule



                ; признак отсутствия близкой широкой цели
                module ActionNearSearchConst
NotFoundLow     equ #7F                                                         ; L при отсутствии, найденный L всегда от 0 до 59
                endmodule



                ; исходные значения сброса управления и накопителей клавиатурных каналов
                module ActionControlDecayConst
ResetWord       equ #0088                                                       ; значение LimitWord и SpeedWord на падающем фронте
RequestOn       equ #01                                                         ; запрос перерисовки шкалы
XYReset         equ #C8                                                         ; исходный байт сброса двух накопителей X либо Y
TurnReset       equ #FA                                                         ; исходный байт сброса накопителей поворота
PhaseSeed       equ #92                                                         ; начальный восьмибитный цикл, три единичных бита
StepUnit        equ #01                                                         ; шаг signed8 к нулю
                endmodule



                ; исходные шаги накопителей клавиатурного повтора и границы signed8
                module ActionControlKeyConst
One             equ #01                                                         ; единичный запрос либо шаг знакового значения
OppositeReset   equ #C8                                                         ; сброс накопителя противоположного направления
TurnAdd         equ #5E                                                         ; приращение накопителя поворота
XAdd            equ #46                                                         ; приращение накопителя X
YAdd            equ #48                                                         ; приращение накопителя Y
TurnPositive    equ #08                                                         ; исключённая верхняя граница положительного поворота
TurnNegative    equ #F9                                                         ; включённая нижняя граница отрицательного поворота
XYPositive      equ #04                                                         ; исключённая верхняя граница положительного X либо Y
XYNegative      equ #FD                                                         ; включённая нижняя граница отрицательного X либо Y
NegativeFirst   equ #FF                                                         ; исходная подстановка минус единицы после неотрицательного кандидата
                endmodule



                ; исходные проверки опкода и шага слова шестой шкалы
                module ActionGaugeKeyConst
MotionOpcode    equ #3A                                                         ; опкод LD A, (nn) в начале координатной цепочки 6E72
StepWord        equ #0008                                                       ; величина изменения слова по модулю 65536
NegAllowBit     equ #04                                                         ; бит младшего байта, допускающий уменьшение отрицательного слова
                endmodule



                ; полное значение конфигурации межбанкового обработчика
                module ActionBankCallbackConst
CallbackPage    equ #13                                                         ; банк 3 и ROM 1, при блокировке запись игнорируется аппаратурой
                endmodule



                ; направление и старший байт отрицательного X исходного растрового ядра
                module ControlsCircleHalfConst
DirectionDown   equ #01                                                         ; ненулевое направление к следующим строкам
NegativeXHigh   equ #FF                                                         ; старший байт состояния отрицательного X, Cprime хранит его младший код
                endmodule



                ; исходные адреса переноса загрузочного участка станции, память не выделяется
                module ControlsStationRelayConst
SourceCode      equ #DCA9                                                       ; первый исходный байт копируемого участка банка 1
RuntimeCode     equ #4000                                                       ; исходное назначение в фиксированной RAM банка 5
BlockSize       equ #0100                                                       ; исходные 256 байтов копии
                endmodule



                ; исходные блоки подготовки возврата к станции, память не выделяется
                module ControlsStationPrepareConst
RestoreBytes    equ #01E1                                                       ; число возвращаемых байтов, последние 31 байт блока остаются из STATIONF
SaveBytes       equ #0200                                                       ; исходная длина сохраняемого состояния от четырёх байтов BCD
CodeSource      equ #DD23                                                       ; источник следующей стадии в банке 1
NextEntry       equ #4200                                                       ; исходное назначение следующей стадии в фиксированном банке 5
                endmodule



                ; коды принудительного обновления исходной панели
                module ActionPanelRefreshConst
RequestAll      equ #01                                                         ; записывается в каждый из шести операндов запроса
AllCounterPairs equ #FF                                                         ; биты 0..2 допускают H, E и D по цепочке, биты 7..3 не читаются
                endmodule



                ; порог и поправка горизонтального сечения
                ; [границы заливки в изменяемых командах](../../Docs/ControlsInteriorRows.md#изменяемые-инструкции)
                module InteriorRows
RowLowMask      equ #E0                                                         ; биты 7..5 младшего байта адреса строки, биты 4..0 задают столбец
FirstColumn     equ #01                                                         ; первый столбец после левого края
RowBaseHigh     equ #04                                                         ; старший байт адреса начала растра перед пятью удвоениями
ExitAbove       equ #38                                                         ; код JR C при выходе вверх из линейного растра
ExitBelow       equ #30                                                         ; код JR NC при выходе вниз из линейного растра
                assert RowBaseHigh * #0100 * ScreenConst.ByteColumns == FlightViewport.Base
                assert RowLowMask + ScreenConst.ColumnMask == #FF
                assert 256 * ExitAbove + HIGH(FlightViewport.Base) == #3880
                assert 256 * ExitBelow + HIGH(ActionWorkBufferConst.BufferEnd) == #308C
                endmodule


                module ControlsHorizontalCircleConst
OffsetLimit     equ #78                                                         ; порог внешнего горизонтального смещения
ReleaseBias     equ #77                                                         ; вычитаемое при подготовке порога A prime
                endmodule



                ; размеры и пороги исходного большого кругового окна
                module ControlsLargeCircleConst
HalfHeight      equ #30                                                         ; вертикальный порог и базовая строка центра
CenterX         equ #80                                                         ; базовый горизонтальный центр
FullWidth       equ #F0                                                         ; порог полной полосы
FarCornerX      equ #F8                                                         ; прибавляемое дальнего углового плеча
                endmodule



                ; шахматный рисунок проецируемого тела
                module ActionBodyPattern
Checker         equ #FFAA                                                       ; младший AA, XOR FF меняет фазу на 55
                endmodule



                ; страницы и шаг фазовых пар вычислителя смещения
                module ActionObjectOffsetConst
PhasePage       equ #99                                                         ; страница фазовых пар
SquarePage      equ #98                                                         ; страница табличных квадратов
PhaseStep       equ #40                                                         ; смещение второго элемента пары
                endmodule



                ; полные числовые коды и порог исходного состояния 0C
                module ActionClass18ProximityConst
StationPart     equ #12                                                         ; полный ClassCode части станции, авторское имя T_STATION
NearLimit       equ #02                                                         ; исключённая граница старшего байта модуля, близость требует модуля меньше 512
                endmodule


                ; полный числовой код резервного выбора записи
                module ActionSelectClass8Const
ClassCode       equ #08                                                         ; искомый полный код класса, сравнение не использует битовую маску
                endmodule


                ; пороги и исходный код состояния дополнительных обработчиков классов
                module ActionClassSetupConst
Class8State     equ #12                                                         ; исходный код состояния класса 8 до принятого общего выбора
EarlyRLimit     equ #06                                                         ; исключённая граница аппаратного R для специальной ветви класса 3
GateMinimum     equ #40                                                         ; минимальное значение существующего Gate перед обновлением Stream8
HighLimit       equ #03                                                         ; исключённая граница старшего байта нового слова Stream8
                endmodule


                ; исходные пороги и коды переходов E935, исходные байты сохраняются
                module ActionPhaseTransitionConst
RandomHighMin   equ #FA                                                         ; минимальный старший байт случайного слова для ожидания
RandomLowMin    equ #EF                                                         ; минимальный младший байт того же случайного слова
PairFoldLimit   equ #02                                                         ; исключающий верхний порог первых двух свёрнутых байтов
ThirdFoldLimit  equ #06                                                         ; исключающий верхний порог третьего свёрнутого байта
WaitState       equ #13                                                         ; индекс AdvanceObjectPhaseWait в исходной таблице состояний
RiseState       equ #14                                                         ; индекс AdvanceObjectOffsetRise в исходной таблице состояний
RiseTimer       equ #1E                                                         ; исходное значение таймера, 30 обновлений обработчика
                endmodule


                ; полные коды допуска и маркеры исходного списка целей
                module ActionCandidateListConst
AllowedClass0   equ #00                                                         ; первый допускаемый код, его игровое название не установлено
AllowedClass4   equ #04                                                         ; второй допускаемый код
AllowedClass5   equ #05                                                         ; третий допускаемый код
AllowedClass8   equ #08                                                         ; четвёртый допускаемый код
AllowedClass1   equ #01                                                         ; пятый допускаемый код
AllowedClass9   equ #09                                                         ; последний допускаемый код
SkippedIndex    equ #FF                                                         ; пропускаемая ячейка списка кандидатов
ListEnd         equ #FE                                                         ; маркер завершения списка кандидатов
                endmodule


                ; исходный допуск R и индекс обработчика связанной записи
                module ActionTargetTransitionConst
RefreshMin      equ #64                                                         ; минимальное прочитанное R для допуска к просмотру списка
LinkedState     equ #0E                                                         ; исходный индекс обработчика связанной записи
                endmodule


                ; исходные пороги широких векторов и выбора состояния 6
                module ActionNearPhaseConst
SmallLimit      equ #04                                                         ; исключающий верхний порог близости, результаты 0..3 допускаются
RandomBase      equ #28                                                         ; базовая часть изменяемого порога половины H
RandomLowCode   equ #7F                                                         ; точный младший байт нового слова для состояния 6
SelectedState   equ #06                                                         ; исходный индекс состояния, выбранного случайной ветвью
                endmodule


                ; исходные шаги фаз и переход State11 в State10
                module ActionTimedPhaseConst
Phase1Step      equ #04                                                         ; шаг циклического OffsetPhase1
Phase2Step      equ #02                                                         ; шаг циклического OffsetPhase2
ReloadTimer     equ #46                                                         ; длительность следующего состояния, 70 обновлений
TimedLinkState  equ #10                                                         ; StepTimedLinkedOverlay, таймер и связанный сегмент
                endmodule


                ; исходное специальное значение связи, новая память не выделяется
                module ActionLinkedContextConst
SpecialRecord   equ #A780                                                       ; адрес для LinkedIndex=FF, отдельный от обычного индекса 255
                assert SpecialRecord == ActionSpecialRecord.Value
                endmodule


                ; фиксированный контекст особой связи 1A
                module ActionLinkedVectorsConst
SpecialLink     equ #1A                                                         ; совместимый индекс PLAYER для фиксированных векторов
                assert SpecialLink == ActionRecordIndexConst.PlayerIndex
FixedMiddle     equ #FFB0                                                       ; исходное второе выходное слово особого контекста
FixedLast       equ #FFFF                                                       ; исходное третье выходное слово особого контекста
                endmodule


                ; числовой ограничитель после восьмибайтовых строк шаблона
                module ActionSpawnTemplateConst
FirstReuse      equ #10                                                         ; начальный ReuseByte первой созданной записи, бит 4 допускает эффект
StartState      equ #09                                                         ; состояние новой записи до выбора опоры
ClassCode       equ #12                                                         ; класс шаблонного объекта, общий для всех шестнадцати строк
StartReserve    equ #FF                                                         ; начальный запас эффекта
MissileDelay    equ #FF                                                         ; исходное значение задержки пуска, старший бит установлен
NoOverride      equ #FF                                                         ; запрет подстановки индекса связи
EndCode         equ #80                                                         ; точное значение старшего байта ограничителя, остальные значения продолжают цикл
                endmodule


                ; исходные параметры создаваемой записи класса 9
                module ActionChildSpawnConst
LowLimit        equ #0A                                                         ; исключающий верхний порог нового младшего байта потока 11
RequiredClass   equ #08                                                         ; полный класс родителя, записываемый в ProximityClass ребёнка
ModelWithBit7   equ #88                                                         ; ModelOffset при установленном бите 7 R
ModelNoBit7     equ #8C                                                         ; ModelOffset при сброшенном бите 7 R
ScaleLimit      equ #5A                                                         ; исключающий порог инкремента OffsetScaleLow, 90
Phase1Mask      equ #0F                                                         ; четыре младших разряда R для OffsetPhase1
Phase2Mask      equ #07                                                         ; три младших разряда R для OffsetPhase2
InitialParam11  equ #28                                                         ; начальный байт 11, в State02 порог 40, роль зависит от состояния
SavedState      equ #0D                                                         ; состояние проверки выбранной записи после восстановления
ChildClass      equ #09                                                         ; микро корабль T_MIKR из авторского EQUS, класс создаваемых записей
ControlByte13   equ #32                                                         ; исходное управляющее значение байта 13, 50
InitialByte10   equ #01                                                         ; исходное управляющее значение байта 10
TargetStep      equ #02                                                         ; шаг двух фазовых кодов относительно выбранной цели
                endmodule


                ; исходные параметры периодического создания класса 3
                module ActionPeriodicClass3Const
PhaseMask       equ #0F                                                         ; общая фаза по модулю 16 вызовов
ParentState     equ #09                                                         ; состояние родителя при недоступной связи либо окончании счётчика
ModelBase       equ #10                                                         ; байтовая база четырёх моделей, код области умножается на четыре
ScaleLimit      equ #96                                                         ; исключающий порог инкремента OffsetScaleLow, 150
InitialPhase0   equ #40                                                         ; начальный циклический индекс первой фазы
LinkedThreshold equ #46                                                         ; порог младшего байта потока 0 в State02, 70
InitialState    equ #02                                                         ; начальное состояние ребёнка
SavedState      equ #0C                                                         ; сохранённое состояние ребёнка
ChildClass      equ #03                                                         ; полный класс создаваемой записи
ControlByte13   equ #64                                                         ; исходный байт 13, 100
InitialByte10   equ #1E                                                         ; исходный байт 10, 30
                endmodule


                ; начальное состояние детей специализированного входа класса 8
                module ActionClass8SpawnConst
ChildState      equ #02                                                         ; входной A создателя детей, состояние родителя не изменяется
                endmodule


                ; исходные признаки выбранной записи State0E
                module ActionLinkedProximityConst
CargoClass      equ #13                                                         ; полный ClassCode груза, авторское имя T_CARGO
NearLimit       equ #01                                                         ; исключающий порог старшего байта, ближние модули меньше 256
EffectBit       equ #04                                                         ; номер бита с маской 10, проверяется до перезаписи ReuseByte
                endmodule


                ; исходные параметры малого эффекта и последующего затухания родителя
                module ActionSmallEffectConst
EffectState     equ #1A                                                         ; State записи FVisualEffect, передаётся через альтернативный A
MinimumFrames   equ #1A                                                         ; минимальное число оставшихся обновлений обхода, 26
DecayState      equ #07                                                         ; исходный индекс StepTimedRecordDecay
DecayCount      equ #12                                                         ; 18 вызовов декремента State07 без вмешательства иных писателей
                endmodule


                ; полные фильтры и исходные параметры State0A
                module ActionClass17SweepConst
EffectLimit     equ #03                                                         ; максимум вызовов большого эффекта за один допущенный проход
CandidateClass  equ #11                                                         ; полный класс кандидата, 17 десятично
TargetClass     equ #12                                                         ; полный класс связанной цели, 18 десятично
SpawnState      equ #0B                                                         ; состояние периодического создания класса 3
SpawnBaseCount  equ #02                                                         ; младший бит R прибавляется к этому исходному числу созданий
SpecialLink     equ #1A                                                         ; совместимый индекс PLAYER, допускающий прямую поправку C
                assert SpecialLink == ActionRecordIndexConst.PlayerIndex
DirectDelta     equ #20                                                         ; положительная исходная поправка, 32, при режиме увеличивается на 10
                endmodule


                ; физические поля и исходные числовые параметры создания класса 19
                module ActionClass19SpawnConst
CountMask       equ #03                                                         ; младшие два бита, число оставшихся попыток 0..3
KeepUpper       equ #FC                                                         ; сохранение остальных шести битов ReuseByte родителя
KindMask        equ #1F                                                         ; исходные пять младших битов R
KindLimit       equ #1B                                                         ; 27, исходные коды от этого порога уменьшаются на пять
KindSubtract    equ #05                                                         ; свёртка кодов 27..31 и порог временной метки для кодов 0..4
TemporaryBit    equ #07                                                         ; временный бит 7 L/B, не разряд ReuseByte
ControlMask     equ #70                                                         ; биты 4..6 R, управляющий код после сдвига 1..8
ComponentDelta  equ #00C8                                                       ; положительное смещение 200 каждой компоненты ребёнка
ModelOffset     equ #98                                                         ; исходное байтовое смещение таблицы моделей
InitialState    equ #04                                                         ; StepFastRecordPhases, фазы вычисления копируются в 0D..0F
RateSubtract    equ #1E                                                         ; 30, вычитаемая часть родительского OffsetScaleLow
RateLimit       equ #46                                                         ; исключающий верхний порог 70
RateMaximum     equ #45                                                         ; максимальное записываемое значение 69
ChildClass      equ #13                                                         ; полный класс 19 десятично
ControlByte13   equ #14                                                         ; исходное значение байта 13 ребёнка, 20
ChildEffectMask equ #10                                                         ; бит 4 ReuseByte для нормализованных кодов 0..4
                endmodule


                ; исходные параметры выбора широкого вектора и перехода State01
                module ActionWideStateConst
BeforeFirst     equ #9B1B                                                       ; адрес перед первой строкой, первое ADD даёт 9B27
VectorStride    equ #000C                                                       ; три dword по четыре байта
ModeByte        equ #9B83                                                       ; глобальный ненулевой допуск, остальные роли отдельно не установлены
FirstExcluded   equ #05                                                         ; верхняя исключённая граница полного ClassCode
RandomHigh      equ #41                                                         ; точное значение H нового слова потока 2
RandomLowMin    equ #5A                                                         ; включённая нижняя граница L
Class18Near     equ #0C                                                         ; HandleClass18Proximity, обработка близости класса #12
                endmodule


                ; исходные пороги и состояния обработчика State05
                module ActionLinkedPhaseConst
OwnState        equ #05                                                         ; собственный индекс, исключённый из повторного косвенного вызова
ListRMin        equ #7E                                                         ; нижняя граница R для нового поиска связи
ParameterLimit  equ #23                                                         ; верхняя исключённая граница EffectReserve случайных действий
EffectRMin      equ #64                                                         ; нижняя граница R для State06
SpawnRMin       equ #28                                                         ; нижняя включённая граница R попытки класса 19
Class2          equ #02                                                         ; полный числовой класс 2, игровой вид не переименовывается
Class3          equ #03                                                         ; полный числовой класс 3
Class8          equ #08                                                         ; полный числовой класс 8 с отдельным запросом детей
Class9          equ #09                                                         ; полный числовой класс 9
LinkedState     equ #0E                                                         ; состояние с принятой связью
EffectState     equ #06                                                         ; состояние запуска малого эффекта
PhaseState      equ #0F                                                         ; состояние фазового перехода после попытки класса 19
NoLink          equ #FF                                                         ; отсутствие связи в этом обработчике
                endmodule


                ; общие индексы подтверждённых признаков LinkFlags
                module ActionLinkFlagsConst
BackLinkBit     equ #00                                                         ; бит 0, запрос обработки атаки, имя сохранено по писателю обратной связи
AntimissileBit  equ #03                                                         ; бит 3, выбор порога с учётом противоракетных систем
                endmodule


                ; исходные индексы битов и сообщения State08
                module ActionArrivalConst
RocketAttackBit equ #01                                                         ; бит 1 LinkFlags, ракетная атака цели, устанавливается до проверки активности
RocketHitBit    equ #02                                                         ; бит 2 LinkFlags, ракетное поражение цели в ближней области State08
MissingText     equ #F248                                                       ; адрес текста Controls банка 1, не адрес кода ACTION
                endmodule


                ; исходные параметры двух линий прицела
                module ActionPairedAimConst
DefaultPhase    equ #00                                                         ; исходный аккумулятор фазового допуска
DefaultStep     equ #32                                                         ; исходный шаг, изменяется полем 04 набора параметров
Cost            equ #02                                                         ; расход двух делений LaserReserve
XorMode         equ #38A9                                                       ; младший байт XOR C, старший JR C
FirstPoint      equ #5F40                                                       ; Second=64, First=95
SecondPoint     equ #5FC0                                                       ; Second=192, First=95
XOffset         equ #08                                                         ; перенос точки прицела по горизонтали перед поправкой
YOffset         equ #06                                                         ; перенос точки прицела по вертикали перед поправкой
                endmodule


                ; проверка препятствий и фазы форсажа
                module ActionBoostConst
Request         equ #01                                                         ; запрос шага движения до проверки препятствий
EndLow          equ #80                                                         ; младший байт завершающего слова при недоступной первой компоненте
HighToClass     equ #11                                                         ; от старшего байта первой компоненты до полного кода класса
ExtraClass      equ #12                                                         ; дополнительный класс за основной границей, StateCode на допуск не влияет
ClassLimit      equ #10                                                         ; исключённая верхняя граница основной группы препятствий
HighSpan        equ #04                                                         ; возврат от старшего байта третьей компоненты к старшему байту первой
NearLimit       equ #30                                                         ; исключённая верхняя граница побитового объединения свёрнутых координат
FastStart       equ #00                                                         ; начало счётчика на 256 допущенных шагов
SlowStart       equ #00                                                         ; начало счётчика переполнений быстрой фазы
SlowMask        equ #07                                                         ; три младших разряда медленной фазы, списание запаса после восьми переполнений
RefreshFuel     equ #01                                                         ; запрос перерисовки второй шкалы после списания запаса
FirstSeed       equ #11                                                         ; первый допуск сразу и далее через четыре шага
SecondSeed      equ #88                                                         ; допуск каждого четвёртого вращения, первая попытка создания на шаге 13
SpeedLimit      equ #1000                                                       ; предел слова скорости для серии ускорений
SpeedSteps      equ #10                                                         ; число вызовов MotionGate за один допущенный шаг
                assert HighToClass == FActionRecord.ClassCode - FActionRecord.Components.Component0.High
                assert HighSpan == FActionRecord.Components.Component2.High - FActionRecord.Components.Component0.High
                assert EndLow == ActionReuseConst.ReusableHigh
                endmodule

                ; исходные значения записи класса 20
                module ActionClass20SpawnConst
PositiveDepth   equ #7530                                                       ; положительная третья компонента, 30000
NegativeDepth   equ #8AD0                                                       ; отрицательная третья компонента, -30000
Model           equ #C0                                                         ; смещение модели в таблице заголовков
Phase0          equ #0C                                                         ; исходный код первой фазы
Phase1          equ #1D                                                         ; исходный код второй фазы
Phase2          equ #37                                                         ; исходный код третьей фазы
State           equ #04                                                         ; исходный обработчик движения
Class           equ #14                                                         ; авторский T_TRASH, мусор для форсажа, 20 десятично
Parameter       equ #FA                                                         ; исходное EffectReserve, единицы не установлены
InitialStep     equ #02                                                         ; исходный TargetCodeStep
ScaleLowValue   equ #02                                                         ; исходное значение поля OffsetScaleLow
TargetValue     equ #02                                                         ; исходное значение Phase2OrTarget без создания связи
                endmodule


                ; исходный порог повторной обработки класса
                module ActionRandomClassGateConst
WordThreshold   equ #F000                                                       ; допуск последних 4096 возможных слов потока
                endmodule

                ; исходные параметры команды свободного полёта
                module ActionFreeFlightConst
Delay           equ #14                                                         ; задержка повторной команды, двадцать шагов обработчика
ReturnOpcode    equ #C9                                                         ; RET вместо первого чтения координатной цепочки
                endmodule

                ; исходные параметры команды возврата к станции
                module ActionStationReturnConst
Sound           equ #EE1B                                                       ; исходный поток AY-канала A перед проверкой оборудования
Delay           equ #14                                                         ; задержка повторной команды, двадцать шагов обработчика
SpentEquipment  equ #FF                                                         ; полный код списанной системы возврата
Page            equ #19                                                         ; банк 1, теневой экран, ROM 1, paging не блокируется
                endmodule

                ; исходные параметры команд выброса, байтовый обход не заменяется обходом записей
                module ActionEjectConst
Sound           equ #EE1B                                                       ; исходный поток AY-канала A обеих команд
Delay           equ #14                                                         ; задержка повторной команды, двадцать шагов обработчика
ScanBytes       equ #1E                                                         ; ровно тридцать байтов, оба поля первых пятнадцати записей
CargoIndexBias  equ #642C                                                       ; прибавление к адресу даёт байтовое смещение от 9BD4 по модулю 65536
                assert CargoIndexBias == #10000 - ActionOwnedCargoRows.Row00
                endmodule

                ; исходные параметры переключателя направления вида
                module ActionViewDirectionConst
Sound           equ #EE1B                                                       ; исходный поток AY-канала A
Delay           equ #14                                                         ; задержка повторной команды, двадцать шагов обработчика
ForwardPair     equ #0000                                                       ; две NOP, загруженный коэффициент не меняется
RearPair        equ #44ED                                                       ; NEG, в памяти ED, 44, восьмибитное отрицание коэффициента
                endmodule

                ; исходные параметры притягивания и байтового сбора, новые области не выделяются
                module ActionTractorCollectConst
PullStep        equ #32                                                         ; шаг компоненты XW/YW/ZW на 50 внутренних единиц слова
NegativeStep    equ #FFCE                                                       ; отрицательный шаг для исходных ADD и SBC
CloseAxes       equ #03                                                         ; все три старших байта должны быть 00 либо FF
RequiredState   equ #04                                                         ; допускаемое StateCode захваченной записи
PayloadClass    equ #13                                                         ; класс со своими байтами вида и количества
FragmentClass   equ #10                                                         ; авторский T_CHIP, осколок
InactiveHigh    equ #80                                                         ; полный код недоступности в старшем байте первой компоненты
NoTarget        equ #FF                                                         ; полный код снятого захвата
FragmentKind    equ #0F                                                         ; авторский вид чёрного металла для осколка, адрес Price строки 7
ArtifactKind    equ #1B                                                         ; авторский вид артефакта для остальных классов, адрес Price строки 13
RandomMask      equ #07                                                         ; маска R перед прибавлением единицы
AccountingMask  equ #C0                                                         ; маска двухбитового поля учёта Current
ByteEndLimit    equ #C9                                                         ; первая запрещённая сумма байта, 201
Sound           equ #EE1B                                                       ; исходный поток AY после принятого сбора
HighToState     equ #09                                                         ; разность StateCode и High первой компоненты
StateToValue    equ #06                                                         ; разность OffsetScaleLow и StateCode
ClassToKind     equ #11                                                         ; разность PickupKind и ClassCode
KindToAmount    equ #EE                                                         ; разность CargoAmount и PickupKind по модулю 256
HighToReuse     equ #17                                                         ; разность ReuseByte и High первой компоненты
                assert NegativeStep == #10000 - PullStep
                assert HighToState == FActionRecord.StateCode - FActionRecord.Components.Component0.High
                assert StateToValue == FActionRecord.OffsetScaleLow - FActionRecord.StateCode
                assert ClassToKind == FActionRecord.PickupKind - FActionRecord.ClassCode
                assert KindToAmount == #100 + ActionRecordRole.CargoAmount - FActionRecord.PickupKind
                assert HighToReuse == FActionRecord.ReuseByte - FActionRecord.Components.Component0.High
                endmodule

                ; длины исходного копируемого загрузчика гиперперехода
                module ActionHyperReloadConst
StateLength     equ #01E1                                                       ; ровно 481 байт сохранения и восстановления
CodeSource      equ #71CB                                                       ; исходный адрес в перенесённом ядре до копирования
CopyLength      equ #0063                                                       ; 90 байтов кода и девять байтов ключа
                endmodule

                ; документация [строки текстовой очереди полёта](../../Docs/ControlsFlightMessages.md)
                module ControlsFlightText
SystemsReady    equ #F1AB                                                       ; текст «Все системы готовы. /»
SystemsNormal   equ #F1C0                                                       ; текст «Все системы работают / нормально. /»
ModeEnabled     equ #F1E1                                                       ; текст «Включен режим /»
ModeDisabled    equ #F1F0                                                       ; текст «Выключен режим /»
FreeFlight      equ #F200                                                       ; текст «свободного полета. /»
Targeting       equ #F214                                                       ; текст «наведения на цель. /»
ForwardView     equ #F228                                                       ; текст «переднего вида. /»
RearView        equ #F239                                                       ; текст «заднего вида. /»
TargetLost      equ #F248                                                       ; текст «Цель потеряна. /»
TargetsLocked   equ #F258                                                       ; текст «Все цели захвачены. /»
MissilePrefix   equ #F26D                                                       ; текст «Осталось»
MissileSuffix   equ #F277                                                       ; текст « ракет. /»
NoMissiles      equ #F280                                                       ; текст «Ракеты исчерпаны. /»
TargetDestroyed equ #F293                                                       ; текст «Цель уничтожена. /»
ShipDestroyed   equ #F2A5                                                       ; текст «Корабль уничтожен. / Конец игры. /»
TargetNotLocked equ #F2C5                                                       ; текст «Цель не захвачена. /»
TractorBeam     equ #F2D9                                                       ; текст «силового луча. /»
MissileDeparted equ #F2E9                                                       ; текст «Ракета ушла. /»
SystemDamaged   equ #F2F7                                                       ; текст «Выведена из строя / система /»
SystemsDamaged  equ #F312                                                       ; текст «Выведены из строя / системы /»
AntimissileOn   equ #F32D                                                       ; текст «Противоракетная система / активирована. /»
TargetsForgot   equ #F354                                                       ; текст «Наведенные цели забыты. /»
ObjectCollected equ #F36D                                                       ; текст «Объект подобран. /»
HyperWarmup     equ #F37F                                                       ; текст «Разогрев реактора. / Подготовка к совершению / гипер прыжка. /»
DockApproach    equ #F3B9                                                       ; текст «Корабль в зоне стыковки / со станцией. / Уменьшить скорость. /»
CargoEjected    equ #F3F3                                                       ; текст «Груз сброшен. /»
MineEjected     equ #F402                                                       ; текст «Мина сброшена. /»
NoMines         equ #F412                                                       ; текст «Нет мин. /»
NoCargo         equ #F41C                                                       ; текст «Нет груза. /»
                endmodule

                ; документация [пары знаков 4x6](../../Docs/ControlsTextFont.md)
                module ControlsTextFont
Pixels          equ #C600                                                       ; исходный растр 104 пар, старшая и младшая тетрады содержат соседние знаки
                endmodule

                ; смещение к маске уже пройденной пары входа клавиатуры
                module ActionKeyScanConst
ScanStart       equ #1C                                                         ; начальное значение L, перед первым из 27 опросов выполняется DEC L
PrevMaskBack    equ #01                                                         ; расстояние от начала следующей пары до InputMask предыдущей
                endmodule

                ; документация [условный временный модуль](../../Docs/ControlsTemporaryModule.md)
                module ControlsTemporaryModuleConst
Entry           equ #6500                                                       ; исходная цель вызова распакованного потока, содержимое определяется загружаемыми байтами
Workspace       equ #8C00                                                       ; начало сохраняемой области фиксированного банка 2
WorkspaceBackup equ #C000                                                       ; начало резервной копии в верхнем окне банка 6
WorkspaceBytes  equ #3400                                                       ; длина копии рабочей области до конца фиксированного банка 2
PackedSource    equ #C600                                                       ; исторический источник упакованного модуля в банке 1, в Awakenv02 здесь начинается шрифт
PackedStaging   equ #8000                                                       ; промежуточный буфер фиксированного банка 2
UnpackBuffer    equ #6400                                                       ; источник и приёмник распаковщика после второй копии
KernelStart     equ #6000                                                       ; начало сохраняемого ядра в фиксированном банке 5
KernelBackup    equ #E000                                                       ; начало резервной копии ядра в верхнем окне банка 1
KernelBytes     equ #2000                                                       ; длина копии ядра до конца фиксированного банка 5
StackTop        equ #6000                                                       ; исходный SP перед CALL временного кода, адрес возврата пишется по #5FFE
                endmodule

                module ControlsResetFlightConst
NoDiabloWord    equ #0200                                                       ; старшее слово третьей компоненты при коде оборудования FF
DiabloHigh      equ #0011                                                       ; старший байт третьей компоненты при остальных кодах оборудования
VectorBytes     equ #0048                                                       ; размер шести копируемых широких векторов
FoldMask        equ #0007                                                       ; маска трёхбитной свёртки четырёх байтов ключа
ZeroFoldOpcode  equ #00C9                                                       ; опкод RET при нулевой свёртке
                assert VectorBytes == 6 * FActionWideVector
                endmodule

                module TrDosLegacy
RomReturn       equ #3D2F                                                       ; вход NOP и RET после выбора дисковой ROM
PortOutput      equ #2A53                                                       ; внутренний OUT (C), A с обычным RET
SeekInitial     equ #2F55                                                       ; выдача начальной команды позиционирования и ожидание
WaitReady       equ #2F59                                                       ; ожидание готовности и программная задержка
ReceiveSector   equ #3FE5                                                       ; внутренний приём данных через INI
ReadStatus      equ #2740                                                       ; получение статуса и исходная подготовка после чтения
DriveConfig     equ #5D16                                                       ; системный байт, из которого берутся разряды команды порта FF
ReadContext     equ #5CD8                                                       ; ненулевой код для раннего выхода из проверки трека по 207D
SavedStatus     equ #5CCD                                                       ; прочитанный статус, сохраняемый внутренним входом ROM
DataPort        equ #007F                                                       ; младший байт порта данных
DrivePort       equ #00FF                                                       ; младший байт порта выбора стороны и диска
TrackPort       equ #003F                                                       ; младший байт порта физического трека
SectorPort      equ #005F                                                       ; младший байт порта сектора
CommandPort     equ #001F                                                       ; младший байт порта команды и статуса
                endmodule

                module VoxelBasisRotationConst
CosineLowPage   equ #EA                                                         ; младшая плоскость знаковых коэффициентов банка 3
QuarterTurn     equ #40                                                         ; сдвиг индекса от косинуса к синусу
                assert CosineLowPage == HIGH(VoxelCosineLow.Angle00.Value)
                assert CosineLowPage + 1 == HIGH(VoxelCosineHigh.Angle00.Value)
                endmodule

                ; исходные значения операндов изменяемых команд, память не выделяется
                module ModifiedCodeTemplateConst
ZeroTarget      equ #0000                                                       ; исходное слово адреса до подготовки изменяемого продолжения
TimedCallTarget equ #CDCD                                                       ; исходный адрес CALL вступления, Entry заменяет его до исполнения
                endmodule

                ; подтверждённые коды таблицы действий BAR, память не выделяется
                module ArchiveFighterAction
Idle            equ #00                                                         ; стойка без движения
WalkFwd         equ #01                                                         ; ходьба по направлению стороны бойца
WalkBack        equ #02                                                         ; ходьба против направления стороны бойца
JumpUp          equ #03                                                         ; прыжок без горизонтального смещения
DuckEnter       equ #04                                                         ; вход в приседание
DuckResume      equ #05                                                         ; возврат из нижнего блока к приседанию
DuckExit        equ #06                                                         ; выход из приседания
JumpFwd         equ #07                                                         ; прыжок по направлению стороны бойца
JumpBack        equ #08                                                         ; прыжок против направления стороны бойца
BlockStand      equ #09                                                         ; блок в стойке
BlockExit       equ #0A                                                         ; выход из блока в стойке
BlockDuck       equ #0B                                                         ; блок в приседании
LowPunch        equ #0C                                                         ; нижний удар рукой
HighPunch       equ #0D                                                         ; верхний удар рукой
LowKick         equ #0E                                                         ; нижний удар ногой
HighKick        equ #0F                                                         ; верхний удар ногой
DuckLowKick     equ #10                                                         ; нижний удар ногой из приседания
DuckHighKick    equ #11                                                         ; верхний удар ногой из приседания
DuckHold        equ #12                                                         ; удержание приседания
DuckPunch       equ #13                                                         ; удар рукой из приседания, оба запроса выбирают одну группу
BackHighKick    equ #14                                                         ; верхний удар ногой из выполняющегося шага назад
BackLowKick     equ #15                                                         ; нижний удар ногой из выполняющегося шага назад
PunchRecover    equ #16                                                         ; общий возврат после двух ударов рукой к стойке
ChainLow        equ #17                                                         ; продолжение после PunchRecover по запросу нижнего удара рукой
ChainRecover    equ #18                                                         ; общий заключительный кадр ChainLow и ChainHigh
ChainLowInit    equ #19                                                         ; переход от ChainRecover к LowPunch
ChainHigh       equ #1A                                                         ; продолжение после PunchRecover по запросу верхнего удара рукой
ChainHiInit     equ #1B                                                         ; переход от ChainRecover к HighPunch
AirPunchUp      equ #1C                                                         ; удар рукой в прыжке без горизонтального смещения
AirPunchFwd     equ #1D                                                         ; удар рукой в прыжке по направлению стороны
AirPunchBack    equ #1E                                                         ; удар рукой в прыжке против направления стороны
AirKickUp       equ #1F                                                         ; удар ногой в прыжке без горизонтального смещения
AirKickFwd      equ #20                                                         ; удар ногой в прыжке по направлению стороны
AirKickBack     equ #21                                                         ; удар ногой в прыжке против направления стороны
TurnBegin       equ #22                                                         ; начальный кадр немедленного разворота
TurnFinish      equ #23                                                         ; заключительный кадр, при подключении инвертирует бит 0 Side
                endmodule

                endif
