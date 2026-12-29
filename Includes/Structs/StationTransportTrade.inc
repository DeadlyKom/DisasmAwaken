                ifndef _STRUCTS_STATION_TRANSPORT_TRADE_
                define _STRUCTS_STATION_TRANSPORT_TRADE_

                ; документация [торговые таблицы кораблей и скиммеров](../../Docs/StationTransportTradeTables.md)
                ; таблица CNKR, условная запись [LANG i](../../Docs/StationTransportTradeTables.md#условная-запись-корабельных-полей-через-lang-i)
                ; скорость Софиста и Карэна отличается от чисел, печатаемых из текста D3D
                struct FStationShipTradeRow
Capacity        db #00                                                          ; поле K.t, переносится в вместимость при покупке
Price           dw #0000                                                        ; цена K.c, младший байт первым
TableSpeed      db #00                                                          ; скорость из CNKR, LANG i условно читает и изменяет поле, штатная роль и единицы не установлены
SaleField       db #00                                                          ; авторский код легальности, нуль выбирает особую ветвь продажи
                ends
                assert FStationShipTradeRow == 5
                assert FStationShipTradeRow.Capacity == 0
                assert FStationShipTradeRow.Price == 1
                assert FStationShipTradeRow.TableSpeed == 3
                assert FStationShipTradeRow.SaleField == 4

                ; таблица CNSK, условный доступ [через корабельный читатель](../../Docs/StationTransportTradeTables.md#условное-чтение-тоннажа-cnsk-корабельным-читателем)
                ; отдельные строки D3D содержат те же числа скорости, единица после числа не указана
                struct FStationSkimmerTradeRow
TableTonnage    db #00                                                          ; тоннаж из CNSK, Entry читателя Capacity при индексах 7..10 читает это поле, штатная роль не установлена
PriceField      dw #0000                                                        ; слово свойства c второго набора, сценарий покупки отсутствует
ListedSpeed     db #00                                                          ; байт скорости из CNSK, штатная роль и единицы не установлены
LoadAddend      db #00                                                          ; свойство v и добавка в ComputeWeightedLoad
                ends
                assert FStationSkimmerTradeRow == 5
                assert FStationSkimmerTradeRow.TableTonnage == 0
                assert FStationSkimmerTradeRow.PriceField == 1
                assert FStationSkimmerTradeRow.ListedSpeed == 3
                assert FStationSkimmerTradeRow.LoadAddend == 4

                endif                                                           ; ~_STRUCTS_STATION_TRANSPORT_TRADE_
