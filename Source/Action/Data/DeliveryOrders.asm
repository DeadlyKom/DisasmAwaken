                module ActionDeliveryOrders
                ; документация [исходные записи и стоимость гиперперехода](../../../Docs/ActionNewsOrdersAndJumpCost.md)
                assert $ == #9C48
                ; при SeedIndex от 25 до 30 обход движения последовательно захватывает все четыре записи
                ; [проверка пересечения полей](../../../Docs/ActionNewsOrdersAndJumpCost.md#обход-перенесённого-состояния)
                ; здесь сохранены четыре дисковые записи ORDER, их инициализаторы совпадают со встроенной авторской заметкой.
                ; тот же блок следует сразу за семью байтами NEWS в архивных DATAS.C и SP.C, см. [физическую сверку](../../../Docs/ActionNewsOrdersAndJumpCost.md#сохранённый-блок-newsorder-в-машинных-редакциях).
                ; авторское описание помечает пустую запись первым байтом FF, [подтверждённый шаг записи](../../../Docs/ActionNewsOrdersAndJumpCost.md#проверка-шага-16-и-17).
                ; при восстановлении контекста Order0..Order2 получают станционные #98C6..#98F5.
                ; Order3 получает #98F6..#9905, четырнадцать кодов количества и два соседних байта.
                ; в модельных вылете и гиперпереходе все 64 дисковых байта заменены без промежуточных чтений.
                ; имена Byte01..Byte15 описывают дисковую раскладку, смысл перенесённых значений определяется их источником.
                ; [условные чтения девяти полей после возврата в станцию](../../../Docs/StationOrderCompatibleSlots.md#обратный-поиск-курсора-в-полях-трёх-записей).
                ; [дисковые значения, перенос и ограничения проверки](../../../Docs/ActionNewsOrdersAndJumpCost.md#повторная-загрузка-при-гиперпереходе)
                ; [попадание ракеты и защита](../../../Docs/ActionNewsOrdersAndJumpCost.md#news-и-order-при-атаке-на-игрока), в этих двух полётах к записям не обращаются.
                ; [одни адреса в разных фазах](../../../Docs/StationOrderCompatibleSlots.md#чтения-станционных-адресов-во-время-полёта), в ACTION по #98C6..#9905 расположены таблицы квадратов и синуса.
                ; -----------------------------------------
                ; исходная физическая запись Order0
Order0:         FActionOrderRecord {
                    #FF,                                                        ; Marker, после переноса StationOrderSlots.Slot0.Marker, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte01, после переноса StationOrderSlots.Slot0.Byte01, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte02, после переноса StationOrderSlots.Slot0.Byte02, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte03, после переноса StationOrderSlots.Slot0.Byte03, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte04, после переноса StationOrderSlots.Slot0.Byte04, назначение исходного ORDER не установлено, после возврата в станцию обратный поиск курсора останавливается при 00..7E
                    #00,                                                        ; Byte05, после переноса StationOrderSlots.Slot0.Byte05, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte06, после переноса StationOrderSlots.Slot0.Byte06, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte07, после переноса StationOrderSlots.Slot0.Byte07, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte08, после переноса StationOrderSlots.Slot0.Byte08, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte09, после переноса StationOrderSlots.Slot0.Byte09, назначение исходного ORDER не установлено, после возврата в станцию обратный поиск курсора останавливается при 00..7E
                    #00,                                                        ; Byte10, после переноса StationOrderSlots.Slot0.Byte10, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte11, после переноса StationOrderSlots.Slot0.Byte11, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte12, после переноса StationOrderSlots.Slot0.Byte12, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte13, после переноса StationOrderSlots.Slot0.Byte13, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte14, после переноса StationOrderSlots.Slot0.Byte14, назначение исходного ORDER не установлено, после возврата в станцию обратный поиск курсора останавливается при 00..7E
                    #00                                                         ; Byte15, после переноса StationOrderSlots.Slot0.Byte15, назначение исходного ORDER не установлено
                }
                ; -----------------------------------------
                ; исходная физическая запись Order1
Order1:         FActionOrderRecord {
                    #FF,                                                        ; Marker, после переноса StationOrderSlots.Slot1.Marker, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte01, после переноса StationOrderSlots.Slot1.Byte01, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte02, после переноса StationOrderSlots.Slot1.Byte02, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte03, после переноса StationOrderSlots.Slot1.Byte03, назначение исходного ORDER не установлено, после возврата в станцию обратный поиск курсора останавливается при 00..7E
                    #00,                                                        ; Byte04, после переноса StationOrderSlots.Slot1.Byte04, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte05, после переноса StationOrderSlots.Slot1.Byte05, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte06, после переноса StationOrderSlots.Slot1.Byte06, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte07, после переноса StationOrderSlots.Slot1.Byte07, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte08, после переноса StationOrderSlots.Slot1.Byte08, назначение исходного ORDER не установлено, после возврата в станцию обратный поиск курсора останавливается при 00..7E
                    #00,                                                        ; Byte09, после переноса StationOrderSlots.Slot1.Byte09, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte10, после переноса StationOrderSlots.Slot1.Byte10, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte11, после переноса StationOrderSlots.Slot1.Byte11, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte12, после переноса StationOrderSlots.Slot1.Byte12, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte13, после переноса StationOrderSlots.Slot1.Byte13, назначение исходного ORDER не установлено, после возврата в станцию обратный поиск курсора останавливается при 00..7E
                    #00,                                                        ; Byte14, после переноса StationOrderSlots.Slot1.Byte14, назначение исходного ORDER не установлено
                    #00                                                         ; Byte15, после переноса StationOrderSlots.Slot1.Byte15, назначение исходного ORDER не установлено
                }
                ; -----------------------------------------
                ; исходная физическая запись Order2
Order2:         FActionOrderRecord {
                    #FF,                                                        ; Marker, после переноса StationOrderSlots.Slot2.Marker, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte01, после переноса StationOrderSlots.Slot2.Byte01, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte02, после переноса StationOrderSlots.Slot2.Byte02, назначение исходного ORDER не установлено, после возврата в станцию обратный поиск курсора останавливается при 00..7E
                    #00,                                                        ; Byte03, после переноса StationOrderSlots.Slot2.Byte03, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte04, после переноса StationOrderSlots.Slot2.Byte04, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte05, после переноса StationOrderSlots.Slot2.Byte05, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte06, после переноса StationOrderSlots.Slot2.Byte06, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte07, после переноса StationOrderSlots.Slot2.Byte07, назначение исходного ORDER не установлено, после возврата в станцию обратный поиск курсора останавливается при 00..7E
                    #00,                                                        ; Byte08, после переноса StationOrderSlots.Slot2.Byte08, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte09, после переноса StationOrderSlots.Slot2.Byte09, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte10, после переноса StationOrderSlots.Slot2.Byte10, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte11, после переноса StationOrderSlots.Slot2.Byte11, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte12, после переноса StationOrderSlots.Slot2.Byte12, назначение исходного ORDER не установлено, после возврата в станцию обратный поиск курсора останавливается при 00..7E
                    #00,                                                        ; Byte13, после переноса StationOrderSlots.Slot2.Byte13, назначение исходного ORDER не установлено
                    #00,                                                        ; Byte14, после переноса StationOrderSlots.Slot2.Byte14, назначение исходного ORDER не установлено
                    #00                                                         ; Byte15, после переноса StationOrderSlots.Slot2.Byte15, назначение исходного ORDER не установлено
                }
                ; -----------------------------------------
                ; исходная физическая запись Order3
                ; при вылете этот интервал заполняют количества вторичного оснащения и два соседних байта станции.
                ; соответствие [полей при обратном переносе](../../../Docs/StationOrderCompatibleSlots.md#четвёртая-запись-и-обратный-перенос).
                ; после стыковки первые четырнадцать байтов входят в [расчёт загрузки](../../../Docs/StationOrderCompatibleSlots.md#вклад-трёх-количеств-после-стыковки).
                ; при установленном бите 7 ComputeWeightedLoad инвертирует все восемь битов кода, затем умножает количество на вес ячейки.
                ; [проверены обе формы для всего списка](../../../Docs/StationOrderCompatibleSlots.md#две-формы-кодирования-всех-четырнадцати-количеств).
Order3:         FActionOrderRecord {
                    #FF,                                                        ; Marker, дисковое значение, после переноса StationSecondaryQuantities.Item00.Code
                    #00,                                                        ; Byte01, дисковое значение, после переноса StationSecondaryQuantities.Item01.Code
                    #00,                                                        ; Byte02, дисковое значение, после переноса StationSecondaryQuantities.Item02.Code
                    #00,                                                        ; Byte03, дисковое значение, после переноса StationSecondaryQuantities.Item03.Code
                    #00,                                                        ; Byte04, дисковое значение, после переноса StationSecondaryQuantities.Item04.Code
                    #00,                                                        ; Byte05, дисковое значение, после переноса StationSecondaryQuantities.Item05.Code
                    #00,                                                        ; Byte06, дисковое значение, после переноса StationSecondaryQuantities.Item06.Code
                    #00,                                                        ; Byte07, дисковое значение, после переноса StationSecondaryQuantities.Item07.Code
                    #00,                                                        ; Byte08, дисковое значение, после переноса StationSecondaryQuantities.Item08.Code
                    #00,                                                        ; Byte09, дисковое значение, после переноса StationSecondaryQuantities.Item09.Code
                    #00,                                                        ; Byte10, дисковое значение, после переноса StationSecondaryQuantities.Item0A.Code
                    #00,                                                        ; Byte11, дисковое значение, после переноса StationSecondaryQuantities.Item0B.Code
                    #00,                                                        ; Byte12, дисковое значение, после переноса StationSecondaryQuantities.Item0C.Code
                    #00,                                                        ; Byte13, дисковое значение, после переноса StationSecondaryQuantities.Item0D.Code
                    #00,                                                        ; Byte14, при переносе получает #9904 станции, второй печататель условно читает #9904, продажа при индексе 89 меняет его
                    #00                                                         ; Byte15, при переносе получает #9905 станции, второй печататель условно читает #9905 как количество
                }
                assert $ == #9C88
                endmodule
