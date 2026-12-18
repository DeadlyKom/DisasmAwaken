                ifndef _AWAKEN_MAP_VARIABLES_
                define _AWAKEN_MAP_VARIABLES_

                ; документация [картографические области и читатели](../../Docs/MapScene.md)
                module MapSelection
FirstWord       equ #9844                                                       ; выбранное первое слово ключа карты
SecondWord      equ #9846                                                       ; выбранное второе слово ключа карты
Variant         equ #9848                                                       ; порядковый вариант выбранного ключа, также пятое поле сохранённой точки
                endmodule


                module MapViewState
OriginLow       equ #6300                                                       ; младшие байты X и Y начала области карты, архивные EYEX и EYEY
OriginHigh      equ #6302                                                       ; старшие байты X и Y начала области карты, архивная пара KCORD
Width           equ #6304                                                       ; ширина области в координатных единицах карты
Height          equ #6305                                                       ; высота области в координатных единицах карты
                endmodule


                module MapSectorTables
Cell00          equ #F200                                                       ; таблица сектора X, Y банка KARTA
Cell10          equ #F300                                                       ; таблица сектора X+1, Y банка KARTA
Cell01          equ #F400                                                       ; таблица сектора X, Y+1 банка KARTA
Cell11          equ #F500                                                       ; таблица сектора X+1, Y+1 банка KARTA
                endmodule


                module MapScreenTables
RowHigh         equ #EE00                                                       ; старшие адресные байты 256 строк карты банка KARTA
RowLow          equ #EF00                                                       ; младшие адресные байты строк без горизонтальной колонки
ColumnByte      equ #F000                                                       ; байтовые горизонтальные колонки для 256 пиксельных X
PixelMask       equ #F100                                                       ; одноразрядные маски пиксельных X
                endmodule


                module MapVariantState
Cursor0         equ #C6CA                                                       ; текущий курсор пары координат варианта 0
Cursor1         equ #C6E7                                                       ; текущий курсор пары координат варианта 1
Cursor2         equ #C704                                                       ; текущий курсор пары координат варианта 2
Cursor3         equ #C721                                                       ; текущий курсор пары координат варианта 3
Cursor4         equ #C73E                                                       ; текущий курсор пары координат варианта 4
Cursor5         equ #C75B                                                       ; текущий курсор пары координат варианта 5
Count           equ #C7B6                                                       ; операнд исходного количества вариантов
Wanted          equ #C817                                                       ; операнд сравнения искомого варианта
Resource0       equ #C6C1                                                       ; операнд указателя ресурса варианта 0
Resource1       equ #C6DE                                                       ; операнд указателя ресурса варианта 1
Resource2       equ #C6FB                                                       ; операнд указателя ресурса варианта 2
Resource3       equ #C718                                                       ; операнд указателя ресурса варианта 3
Resource4       equ #C735                                                       ; операнд указателя ресурса варианта 4
Resource5       equ #C752                                                       ; операнд указателя ресурса варианта 5
SpriteSource    equ #C845                                                       ; операнд начала восьми трёхстрочных фаз рисуемого варианта
BlinkMask       equ #C777                                                       ; циклическая временная маска мигания Selected, исходно CC
                endmodule


                module MapVariantResources
Default         equ #CD03                                                       ; обычный ресурс варианта KARTA, формат потребителя ещё разбирается
Current         equ #CD33                                                       ; ресурс текущего варианта
Stored          equ #CD63                                                       ; ресурс варианта второго списка
Selected        equ #CD93                                                       ; ресурс выбранного варианта
                endmodule


                module SecondaryPointState
Cursor          equ #6309                                                       ; существующий указатель текущей пятибайтовой записи второго списка
                endmodule


                module MapClipState
StopX           equ #D44D                                                       ; операнд CP n, исключённый предел X, MaxX+1 по модулю 256
StopY           equ #D468                                                       ; операнд CP n, исключённый предел Y, MaxY+1 по модулю 256
ProductTopY     equ #D8EE                                                       ; младший байт границы Y для произведения верхнего пересечения
ProductBottomY  equ #D90D                                                       ; младший байт границы Y для произведения нижнего пересечения
ProductLeftX    equ #D921                                                       ; младший байт границы X для произведения левого пересечения
ProductRightX   equ #D940                                                       ; младший байт границы X для произведения правого пересечения
TopMinX         equ #D98C                                                       ; выходной X верхнего пересечения при отрицательном результате
TopYWithMinX    equ #D98F                                                       ; фиксированный Y верхнего пересечения при записи MinX
TopMaxX         equ #D997                                                       ; выходной X верхнего пересечения при положительном старшем байте
TopYWithX       equ #D9A2                                                       ; фиксированный Y верхнего пересечения после выбора младшего X или MaxX
BottomMinX      equ #D9D7                                                       ; выходной X нижнего пересечения при отрицательном результате
BottomYWithMinX equ #D9DA                                                       ; фиксированный Y нижнего пересечения при записи MinX
BottomMaxX      equ #D9E2                                                       ; выходной X нижнего пересечения при положительном старшем байте
BottomYWithX    equ #D9ED                                                       ; фиксированный Y нижнего пересечения после выбора младшего X или MaxX
LeftXAtMaxY     equ #DA26                                                       ; фиксированный X левого пересечения при записи MaxY
LeftMaxY        equ #DA29                                                       ; операнд LD (HL), n, выходной Y левого пересечения при младшем байте от 192
LeftXAtMinY     equ #DA37                                                       ; фиксированный X левого пересечения при записи MinY
LeftMinY        equ #DA3A                                                       ; операнд LD (HL), n, выходной Y левого пересечения при отрицательном результате
LeftXWithY      equ #DA49                                                       ; фиксированный X левого пересечения при сохранении младшего Y
RightXAtMaxY    equ #DA84                                                       ; фиксированный X правого пересечения при записи MaxY
RightMaxY       equ #DA87                                                       ; операнд LD (HL), n, выходной Y правого пересечения при младшем байте от 192
RightXAtMinY    equ #DA95                                                       ; фиксированный X правого пересечения при записи MinY
RightMinY       equ #DA98                                                       ; операнд LD (HL), n, выходной Y правого пересечения при отрицательном результате
RightXWithY     equ #DAA7                                                       ; фиксированный X правого пересечения при сохранении младшего Y
CornerTopLeft   equ #DAB6                                                       ; операнд LD DE, nn, X=MinX, Y=MinY
CornerTopRight  equ #DAC1                                                       ; операнд LD DE, nn, X=MaxX, Y=MinY
CornerBottomL   equ #DACC                                                       ; операнд LD DE, nn, X=MinX, Y=MaxY
CornerBottomR   equ #DAD7                                                       ; операнд LD DE, nn, X=MaxX, Y=MaxY
CornerBlock     equ #DE3A                                                       ; ноль разрешает добавлять угол, любое ненулевое значение блокирует его
Output          equ #F900                                                       ; исходная runtime-страница выходных FClipOutputPoint
Points          equ #F800                                                       ; исходный рабочий массив FProjectedPoint банка KARTA
                endmodule

                module MapArcState
AbsY            equ #DFAB                                                       ; младший байт полного модуля Y до коррекции диспетчера
AbsX            equ #DFAC                                                       ; младший байт полного модуля X до коррекции диспетчера
MaxY            equ #DFBE                                                       ; байтовая нижняя координата окна из установщика
HalfY           equ #DFC0                                                       ; оборачиваемая половина Y с переносом от HalfX-2
HalfXLimit      equ #DFC1                                                       ; половина X для предела горизонтального счётчика
HalfXSquare     equ #DFC2                                                       ; половина X для аргументов квадратов и корней
QuadrantCode    equ #DFAD                                                       ; исходный код относительного положения, копируемый в E
Radius          equ #DFAE                                                       ; байтовый радиус растровой рекурсии
OffsetY         equ #DFAF                                                       ; рабочее вертикальное смещение, младший байт загружаемого BC
OffsetX         equ #DFB0                                                       ; рабочее горизонтальное смещение, старший байт загружаемого BC
RowY            equ #DFB1                                                       ; исходная строка подготовки табличного края
CenterX         equ #DFB2                                                       ; центр X симметричной подготовки двух краёв
StartY          equ #DFB3                                                       ; начальный альтернативный E для усечённой растровой рекурсии
ReferenceX      equ #DFBF                                                       ; базовый X в формулах двух подготовок края дуги
                endmodule

                module MapLinePatch
MaskOffset      equ #D306                                                       ; изменяемый операнд ADD A, n при выборе восьмифазной маски
LeftXPixel      equ #D338                                                       ; NOP заменяется командой изменения пикселя, X основной шаг влево
LeftXCross      equ #D33B                                                       ; код условного JR при переходе в левый байт
LeftYPixel      equ #D377                                                       ; NOP заменяется командой изменения пикселя, Y основной шаг влево
LeftYCross      equ #D391                                                       ; код условного JR при переходе в левый байт
RightXPixel     equ #D3B4                                                       ; NOP заменяется командой изменения пикселя, X основной шаг вправо
RightXCross     equ #D3B7                                                       ; код условного JR при переходе в правый байт
RightYPixel     equ #D3F3                                                       ; NOP заменяется командой изменения пикселя, Y основной шаг вправо
RightYCross     equ #D40D                                                       ; код условного JR при переходе в правый байт
                endmodule

                module MapDistanceState
Minimum         equ #C668                                                       ; слово минимума в исходном операнде LD DE, nn помощника расстояния
                endmodule

                module MapVisibleState
Points          equ #F600                                                       ; циклическая страница принятых относительных пар X, Y
Pointers        equ #F700                                                       ; параллельная страница адресов исходных секторных слов
                endmodule

                module MapVisiblePatch
Minimum         equ #C3D0                                                       ; минимальный квадрат расстояния в операнде LD DE, nn видимого поиска
SelectedPoint   equ #C3E8                                                       ; выбранный адрес пары F6 в операнде LD HL, nn, не сбрасывается при пустом списке
SavedStack      equ #C5B6                                                       ; слово исходного SP в операнде заключительного LD SP, nn
WidthFirst      equ #C52B                                                       ; порог ширины при прямом X в Cell00
WidthSecond     equ #C590                                                       ; порог ширины при прямом X в Cell01
InverseWidthA   equ #C55C                                                       ; обратный порог (1-w)&FF для Cell10
InverseWidthB   equ #C5CA                                                       ; обратный порог (1-w)&FF для Cell11
HeightPositive  equ #C511                                                       ; прямой порог h в младшем байте LD BC, nn
HeightNegative  equ #C579                                                       ; обратный порог (1-h)&FF в младшем байте LD BC, nn
                endmodule

                module MapArcPatch
ModeControl     equ #DFC4                                                       ; параметр первого LD A, бит 0 выбирает JR C либо JR NC хвостов
HalfYCompare    equ #E006                                                       ; операнд CP n сравнения AbsY с HalfY, соседний байт является опкодом EX AF
HalfXEdgeBias   equ #E109                                                       ; операнд ADD A, n правого края, HalfX, соседний байт является опкодом SUB B
LowTailJump     equ #E426                                                       ; код условия поиска младшего бита одиночного хвоста
HighTailJump    equ #E438                                                       ; код условия поиска старшего бита одиночного хвоста
RightLowJump    equ #E44F                                                       ; код условия младшего хвоста правого адреса
LeftHighJump    equ #E460                                                       ; код условия старшего хвоста левого адреса
LimitBias       equ #E22A                                                       ; байт SUB в DrawClippedArcPair, получает HalfX-2
CenterHalfX     equ #E00A                                                       ; порог HalfX проверки центра на принадлежность окну
NearHalfX       equ #E017                                                       ; порог HalfX для суммы Radius+AbsX
FarHalfX        equ #E021                                                       ; порог HalfX для разности Radius-AbsX
OutsideHalfX    equ #E071                                                       ; HalfX для внешнего расстояния при центре за боковой границей
CornerHalfX     equ #E1BA                                                       ; HalfX для внешнего расстояния при центре за обеими границами
HalfXRestore    equ #E07E                                                       ; HalfX для восстановления AbsX перед проходом одного края
HalfXWideBack   equ #E089                                                       ; HalfX для восстановления AbsX перед проходом двух краёв
HalfXNearBack   equ #E1E8                                                       ; HalfX для восстановления ближнего X при внешнем угле
HalfXFarBack    equ #E1F3                                                       ; HalfX для восстановления дальнего X при внешнем угле
HalfXLeftStart  equ #E0E4                                                       ; HalfX в расчёте начального левого X по StartY
OneEdgeBias     equ #E0C3                                                       ; HalfX-2 для начального предела по ближайшей боковой границе
FarEdgeBias     equ #E173                                                       ; HalfX-2 для начального предела по дальней боковой границе
OutsideHalfY    equ #E094                                                       ; HalfY для внешнего расстояния при центре за горизонтальной границей
CornerHalfY     equ #E1BE                                                       ; HalfY для внешнего расстояния при центре за обеими границами
LeftStartMaxY   equ #E0ED                                                       ; MaxY для нижней начальной строки активного левого края
RightStartMaxY  equ #E112                                                       ; MaxY для нижней начальной строки активного правого края
OutsideWidth    equ #E078                                                       ; MaxX+1 modulo 256 для проверки дальней границы при внешнем X
FarCornerWidth  equ #E1DB                                                       ; MaxX+1 modulo 256 для расстояния до дальней границы при внешнем угле
ArcRightColumn  equ #E0F5                                                       ; операнд OR правого края в DrawClippedMapArc, ColumnByte[MaxX]
ArcLeftColumn   equ #E11A                                                       ; операнд OR левого края в DrawClippedMapArc, ColumnByte[0]
PrepRightColumn equ #E25B                                                       ; операнд OR при подготовке правого предела PrepareArcLeftEdge
PrepLeftColumn  equ #E273                                                       ; операнд OR при подготовке левого предела PrepareArcRightEdge
SpanLeftColumn  equ #E5DC                                                       ; операнд OR начальной колонки ResetRasterSpanEdges
SeekUpColumn    equ #E5EE                                                       ; операнд OR правой колонки поиска строки вверх
SeekDownColumn  equ #E62C                                                       ; операнд OR правой колонки поиска строки вниз
                endmodule

                module MapScenePatch
SavedStack      equ #C22E                                                       ; исходный SP перед стековым чтением секторных таблиц
WidthFirst      equ #C18B                                                       ; прямой порог X страницы Cell00
WidthSecond     equ #C1E4                                                       ; прямой порог X страницы Cell01
InverseWidthA   equ #C1B6                                                       ; обратный порог X страницы Cell10
InverseWidthB   equ #C211                                                       ; обратный порог X страницы Cell11
HeightPositive  equ #C174                                                       ; прямой порог Y первых двух страниц
HeightNegative  equ #C1D1                                                       ; обратный порог Y последних двух страниц
                endmodule

                module VariantPanelState
ItemIndex       equ #788D                                                       ; слово изменяемого индекса в первом LD HL рисователя панели
RefreshPending  equ #78D7                                                       ; полный код запроса отложенной перерисовки, ноль означает отсутствие запроса
CadenceMask     equ #78DC                                                       ; циклическая временная маска, исходное 80 разрешает один такт из восьми
ResumeRequired  equ #7942                                                       ; полный код возобновления указателя, этот путь пишет 0 либо 1
                endmodule

                module MapPanelState
ItemIndex       equ #6DA9                                                       ; изменяемый индекс записи основной панели карты
ScreenRequest   equ #6D75                                                       ; полный запрос построения экранных таблиц, сбрасывается после рисунка
SectorRequest   equ #6D7B                                                       ; полный запрос построения секторов, хвост рисунка его сохраняет
ClipRequest     equ #6D90                                                       ; полный запрос настройки локального отсечения, сбрасывается после рисунка
                endmodule

                endif                                                           ; ~_AWAKEN_MAP_VARIABLES_
