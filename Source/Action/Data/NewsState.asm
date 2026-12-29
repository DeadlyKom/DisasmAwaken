                module ActionNewsState
                ; документация [исходные записи и стоимость гиперперехода](../../../Docs/ActionNewsOrdersAndJumpCost.md)
                assert $ == #9C41
                ; последний байт NEWS и начало Order0 входят в одно 32-битное слово, заём может изменить Marker
                ; [проверка пересечения полей](../../../Docs/ActionNewsOrdersAndJumpCost.md#обход-перенесённого-состояния)
                ; при вылете первый байт получает MissionOffer.MessageIndex, шесть следующих приходят из #98C0..#98C5.
                ; SeedIndex и номера векторов в комментариях десятичные, номера векторов отсчитываются с нуля.
                ; при подставленном SeedIndex от 24 широкий обход пишет 9C41..9C46, от 25 также PlanetIndex по 9C47.
                ; [условные записи UpdateBodyMotion и границы модели](../../../Docs/StationNewsTransfer.md#условные-записи-широкого-обхода)
                ; в двух модельных загрузках ACTION все семь дисковых байтов заменены контекстом до начала загрузчика по #6000.
                ; между INI ROM по #3FEC и восстановлением через LDIR чтений этих исходных значений не наблюдалось.
                ; при вылете восстановление выполняет #4240, при гиперпереходе #423E, источником служит буфер по #4000.
                ; [два интервала жизни дисковых значений и границы модели](../../../Docs/ActionNewsOrdersAndJumpCost.md#повторная-загрузка-при-гиперпереходе)
                ; [возврат селектора и станционный читатель](../../../Docs/ActionNewsOrdersAndJumpCost.md#селектор-сообщения-при-обратном-переносе)
                ; [соответствие четырёх полей станционному контексту](../../../Docs/StationNewsTransfer.md#соответствие-полям-action)
                ; -----------------------------------------
                ; исходная физическая запись Initial
Initial:        FActionNewsState {
                    #01,                                                        ; MessageIndex, сохраняемый селектор расшифровки, копируется из MissionOffer.MessageIndex и возвращается станции
                    #00,                                                        ; EndHour, копия FStationNewsTransfer.EndHour, при SeedIndex>=24 разряды 31..24 Component1 вектора 23, применение в NEWS неизвестно
                    #0000,                                                      ; SystemWord0, копия FStationNewsTransfer.SystemWord0, при SeedIndex>=24 разряды 15..0 Component2 вектора 23, применение в NEWS неизвестно
                    #0000,                                                      ; SystemWord1, копия FStationNewsTransfer.SystemWord1, при SeedIndex>=24 разряды 31..16 Component2 вектора 23, применение в NEWS неизвестно
                    #00                                                         ; PlanetIndex, копия FStationNewsTransfer.PlanetIndex, при SeedIndex>=25 разряды 7..0 Component0 вектора 24, применение в NEWS неизвестно
                }
                assert $ == #9C48
                endmodule
