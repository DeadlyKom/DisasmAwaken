                module MapArcWork
                ; документация [поля и исходные значения состояния дуги](../../../Docs/ArcWorkspace.md)
                assert $ == #DFAB
                ; два младших бита QuadrantCode задают признаки знака, DrawMapScene заменяет весь байт значением 0..3
                ; [правильные коды точек](../../../Docs/ArcWorkspace.md#обращения-ко-всей-рабочей-странице-карты) исключают #AD, байт не входит в адрес перехода
                ; до [штатного вызова дуги](../../../Docs/ArcWorkspace.md#какой-код-получает-дуга-из-drawmapscene) исходный #0F не доходит
                ; повторная загрузка KARTA [возвращает исходную пару](../../../Docs/ArcWorkspace.md#восстановление-исходной-пары-из-karta) #0F и #28 в банк 1
                ; история [сравнения с глубиной в STARHIDE](../../../Docs/ArcWorkspace.md#сравнения-с-глубиной-в-раннем-starhide) описывает прежнее употребление битов 2 и 3
                ; при прямом входе старшие биты влияют на [остаточный AF](../../../Docs/ArcWorkspace.md#раздельное-влияние-старших-битов-на-af)
                ; [при смещении порядка точек](../../../Docs/ArcWorkspace.md#три-соседних-индекса-при-изменении-порядка) индексы #AB..#AD читают AbsY, AbsX и QuadrantCode
State:          FMapArcWorkspace {
                    #00,                                                        ; AbsY, младший байт модуля смещения Y до расчёта
                    #00,                                                        ; AbsX, младший байт модуля смещения X до расчёта
                    #0F,                                                        ; QuadrantCode, исходный код RDS, сохраняется до первого расчёта квадранта, затем заменяется целиком
                    #28,                                                        ; Radius, исходный радиус 40 в единицах растра
                    #00,                                                        ; OffsetY, рабочее смещение Y от диспетчера дуги
                    #00,                                                        ; OffsetX, рабочее смещение X от диспетчера дуги
                    #00,                                                        ; RowY, исходная относительная строка перед расчётом края
                    #00,                                                        ; CenterX, центр симметричной подготовки двух краёв
                    #00,                                                        ; StartY, результат корня для усечённого начала дуги
                    #0000,                                                      ; RasterStack, сохранённый указатель кадра растрового вызова
                    #0000,                                                      ; SqrtTarget, рабочая разность квадратов для корня
                    #00,                                                        ; LeftMask, сохранённый B подготовителя правого края
                    #00,                                                        ; RasterDown, нулевое исходное направление вверх
                    #4000,                                                      ; UpperRow, включённая верхняя строка до настройки окна
                    #5800,                                                      ; LowerRow, исключённая нижняя строка до настройки окна
                    #00,                                                        ; MaxY, нижняя координата окна после его настройки
                    #00,                                                        ; ReferenceX, опорный X для подготовки края
                    #00,                                                        ; HalfY, половина Y с исходным переносом от HalfX-2
                    #00,                                                        ; HalfXLimit, половина X для предела горизонтального счётчика
                    #00                                                         ; HalfXSquare, половина X для расчёта квадратов и корней
                }
                ; проверка адресных имён всех полей физического экземпляра
                assert MapArcState.AbsY == State.AbsY
                assert MapArcState.AbsX == State.AbsX
                assert MapArcState.QuadrantCode == State.QuadrantCode
                assert MapArcState.Radius == State.Radius
                assert MapArcState.OffsetY == State.OffsetY
                assert MapArcState.OffsetX == State.OffsetX
                assert MapArcState.RowY == State.RowY
                assert MapArcState.CenterX == State.CenterX
                assert MapArcState.StartY == State.StartY
                assert MapState.RasterStack == State.RasterStack
                assert MapState.SqrtTarget == State.SqrtTarget
                assert MapState.LeftMask == State.LeftMask
                assert MapState.RasterDown == State.RasterDown
                assert MapState.UpperRow == State.UpperRow
                assert MapState.LowerRow == State.LowerRow
                assert MapArcState.MaxY == State.MaxY
                assert MapArcState.ReferenceX == State.ReferenceX
                assert MapArcState.HalfY == State.HalfY
                assert MapArcState.HalfXLimit == State.HalfXLimit
                assert MapArcState.HalfXSquare == State.HalfXSquare
                assert $ == #DFC3
                endmodule
