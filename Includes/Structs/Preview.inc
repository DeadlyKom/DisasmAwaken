                ifndef _AWAKEN_PREVIEW_STRUCTS_
                define _AWAKEN_PREVIEW_STRUCTS_

                ; физический узел очереди D3D, поля записываются от конца через рабочий SP
                struct FPreviewQueueNode
Next            db #00                                                          ; младший индекс следующей записи, 1 завершает активную цепочку
                ; разряды 7..0 при построении, K 0 0 0 0 0 0 O, маски K=80, O=01.
                ; если K установлен у нового объекта либо существующего узла, оба ключа берутся из SecondInput.
                ; O после чтения узла задаёт одноосную матрицу.
                ; снимок сохраняет полный байт, прямой вход вставки не ограничивает его значениями 00/01/80/81.
                ; [перенос двух копий](../../Docs/PreviewQueue.md#средние-биты-от-формирования-до-возврата), сравнение ключей проверяет только знак их общего OR.
Flags           db #00                                                          ; бит 7 выбирает SecondInput, бит 0 одноосную матрицу, биты 6..1 D3D переносит без применения
ModelOffset     db #00                                                          ; рабочее байтовое смещение указателя модели
AngleFirst      db #00                                                          ; первый исходный байтовый параметр ориентации
AngleSecond     db #00                                                          ; второй исходный байтовый параметр ориентации
AngleThird      db #00                                                          ; третий исходный байтовый параметр ориентации
FirstResult     dw #0000                                                        ; результат первой строки преобразования
SecondResult    dw #0000                                                        ; результат второй строки преобразования
ThirdResult     dw #0000                                                        ; результат третьей строки, первый ключ сравнения
SecondInput     dw #0000                                                        ; вторая исходная координата, второй ключ сравнения
                ends
                assert FPreviewQueueNode == #0E

                ; физические исходные данные PreviewSharedSeed
                struct FPreviewSharedSeed
InitialAngle0   db #00                                                          ; начальный первый угол Eye_a, копируется в AngleFirst до обхода записей
PlanarAngleBase db #00                                                          ; вычитаемый угловой отсчёт плоской модели, единица 1/256 оборота
InitialAngle2   db #00                                                          ; начальный третий угол Eye_g, копируется в AngleThird до обхода записей
                ends
                assert FPreviewSharedSeed == #03

                ; физические исходные данные PreviewSceneMatrix
                struct FPreviewSceneMatrix
Coeff11         dw #0000                                                        ; исходный коэффициент строки 1 при координате 1, проход использует старший байт
Coeff21         dw #0000                                                        ; исходный коэффициент строки 2 при координате 1, проход использует старший байт
Coeff31         dw #0000                                                        ; исходный коэффициент строки 3 при координате 1, проход использует старший байт
Coeff12         dw #0000                                                        ; исходный коэффициент строки 1 при координате 2, проход использует старший байт
Coeff22         dw #0000                                                        ; исходный коэффициент строки 2 при координате 2, проход использует старший байт
Coeff32         dw #0000                                                        ; исходный коэффициент строки 3 при координате 2, проход использует старший байт
Coeff13         dw #0000                                                        ; исходный коэффициент строки 1 при координате 3, проход использует старший байт
Coeff23         dw #0000                                                        ; исходный коэффициент строки 2 при координате 3, проход использует старший байт
Coeff33         dw #0000                                                        ; исходный коэффициент строки 3 при координате 3, проход использует старший байт
                ends
                assert FPreviewSceneMatrix == #12

                ; физические исходные данные PreviewModelPointers
                struct FPreviewModelPointers
BasePointer     dw #0000                                                        ; указатель модели при старшем байте третьего результата 31..127
AlternatePtr    dw #0000                                                        ; соседний указатель модели при старшем байте третьего результата 0..30
                ends
                assert FPreviewModelPointers == #04

                ; документация [рабочий блок очереди](../../Docs/PreviewQueueBuild.md)
                struct FPreviewDrawState
                ; разряды 7..0 при построении, K 0 0 0 0 0 0 O, маски K=80, O=01.
                ; ноль сбрасывает оба известных признака, байт переносится в очередь и обратно без маскирования.
                ; архивный XR1 проверял бит 2 на другом пути, см. [сравнение с текущим D3D](../../Docs/PreviewQueueBuild.md#бит-2-sets-в-раннем-рисователе-xr1).
Flags           db #00                                                          ; бит 0 задаёт одноосную ориентацию, бит 7 второй ключ, биты 6..1 сбрасываются при создании и копируются из узла
ModelOffset     db #00                                                          ; байтовое смещение выбранной пары либо соседнего указателя на странице D0
RawFirst        dw #0000                                                        ; последняя прочитанная первая координата записи, отдельные пути не обновляют последующие поля
RawSecond       dw #0000                                                        ; последняя прочитанная вторая координата записи
RawThird        dw #0000                                                        ; последняя прочитанная третья координата записи
Head            db #00                                                          ; индекс головы в странице C7, во время работы 1 означает конец, 0 является допустимым узлом
NextFree        db #00                                                          ; следующий свободный индекс в странице C7, шаг 14, заполненный пул имеет FC
                ends
                assert FPreviewDrawState == #0A

                ; документация [заголовки и физические группы](../../Docs/PreviewModelGroups.md)
                struct FPreviewModelHeader
Size            db #00                                                          ; исходный размер модели, первый байт заголовка
ScaleFlags      db #00                                                          ; биты 6..0 показатель масштаба, бит 7 отдельный признак второго ключа
                ends
                assert FPreviewModelHeader == #02

                struct FPreviewVertexGroup
Mask            db #00                                                          ; маска комбинаций вершин 7..0, нуль является однобайтовым концом списка
ParamFirst      db #00                                                          ; первый байтовый параметр группы, вход B поставщика
ParamSecond     db #00                                                          ; второй байтовый параметр группы, вход C поставщика
ParamThird      db #00                                                          ; третий байтовый параметр группы, вход D поставщика
                ends
                assert FPreviewVertexGroup == #04

                ; документация [пятибайтовая запись проекции](../../Docs/PreviewVertexClass.md)
                struct FPreviewProjectedVertex
SecondAxis      dw #0000                                                        ; слово второй координаты с центром HalfY
FirstAxis       dw #0000                                                        ; слово первой координаты с центром HalfX
Outcode         db #00                                                          ; код сторон, младшая тетрада прямая, старшая инверсная
                ends
                assert FPreviewProjectedVertex == #05

                ; документация [физические параметры рёбер](../../Docs/PreviewEdgeRaster.md)
                struct FPreviewEdgeEndpoints
StartPoint      dw #0000                                                        ; начальное слово, младший байт колонка, старший строка
EndPoint        dw #0000                                                        ; конечное слово в том же формате
                ends
                assert FPreviewEdgeEndpoints == #04

                struct FPreviewEdgeMode
PixelOpcode     db #00                                                          ; байт пиксельной инструкции A1 для AND, A9 для XOR, B1 для OR
BoundaryOpcode  db #00                                                          ; байт перехода 30 для JR NC при AND, 38 для JR C при XOR и OR
                ends
                assert FPreviewEdgeMode == #02

                ; документация [физические записи заливки](../../Docs/PreviewPolygonFill.md)
                struct FPreviewContourSize
ByteCount       db #00                                                          ; число байтов пар колонка и строка, рабочий профиль ненулевое чётное значение
                ends
                assert FPreviewContourSize == #01

                struct FPreviewFillMode
Index           db #00                                                          ; индекс пары внутренних шаблонов и масок краёв, выбор 5..7 проверен с подготовленными заголовками
                ends
                assert FPreviewFillMode == #01

                struct FPreviewFillPattern
Pattern         db #00                                                          ; первый шаблон внутренних байтов многоугольника
RowXor          db #00                                                          ; XOR шаблона при переходе к следующей строке контура
                ends
                assert FPreviewFillPattern == #02

                ; документация [физические записи заливки](../../Docs/PreviewFaceStream.md)
                struct FPreviewFaceGateState
RejectCode      db #00                                                          ; нуль после принятой ориентации, один после отвергнутой, читатель проверяет весь байт
                ends
                assert FPreviewFaceGateState == #01

                ; документация [физические записи](../../Docs/PreviewClipProducts.md)
                struct FPreviewClipProductWord
Word            dw #0000                                                        ; физическое слово разнесённого левого кэша, смысл младшего либо старшего задаётся именем экземпляра
                ends
                assert FPreviewClipProductWord == #02

                ; документация [физические записи](../../Docs/PreviewClippedFaceStream.md)
                struct FPreviewLineCoordinates
PreviousColumn  dw #0000                                                        ; слово колонки предыдущего конца полилинии
PreviousRow     dw #0000                                                        ; слово строки предыдущего конца полилинии
CurrentColumn   dw #0000                                                        ; слово колонки очередного конца полилинии
                ends
                assert FPreviewLineCoordinates == #06

                struct FPreviewLineTail
CurrentRow      dw #0000                                                        ; слово строки очередного конца полилинии
PreviousCode    db #00                                                          ; полный код сторон предыдущего конца
CurrentCode     db #00                                                          ; полный код сторон очередного конца
                ends
                assert FPreviewLineTail == #04

                ; документация [физические записи](../../Docs/PreviewQueueRender.md)
                struct FPreviewObjectAngles
First           db #00                                                          ; первый байтовый параметр ориентации объекта
Second          db #00                                                          ; второй байтовый параметр ориентации объекта
Third           db #00                                                          ; третий байтовый параметр ориентации объекта
                ends
                assert FPreviewObjectAngles == #03

                endif                                                           ; ~_AWAKEN_PREVIEW_STRUCTS_
