                module ActionNewsState
                ; Документация [исходные записи и стоимость гиперперехода](../../../Docs/ActionNewsOrdersAndJumpCost.md)
                assert $ == #9C41
                ; При вылете первый байт получает MissionOffer.MessageIndex, шесть следующих приходят из #98C0..#98C5.
                ; В двух модельных загрузках ACTION все семь дисковых байтов заменены контекстом до начала загрузчика по #6000.
                ; Между INI ROM по #3FEC и восстановлением через LDIR чтений этих исходных значений не наблюдалось.
                ; При вылете восстановление выполняет #4240, при гиперпереходе #423E, источником служит буфер по #4000.
                ; [Два интервала жизни дисковых значений и границы модели](../../../Docs/ActionNewsOrdersAndJumpCost.md#повторная-загрузка-при-гиперпереходе)
                ; [Возврат селектора и станционный читатель](../../../Docs/ActionNewsOrdersAndJumpCost.md#селектор-сообщения-при-обратном-переносе)
                ; [Соответствие четырёх полей станционному контексту](../../../Docs/StationNewsTransfer.md#соответствие-полям-action)
                ; -----------------------------------------
                ; исходная физическая запись Initial
Initial:        FActionNewsState {
                    #01,                                                        ; MessageIndex, сохраняемый селектор расшифровки, копируется из MissionOffer.MessageIndex и возвращается станции
                    #00,                                                        ; EndHour, копия FStationNewsTransfer.EndHour, полётное применение неизвестно
                    #0000,                                                      ; SystemWord0, копия FStationNewsTransfer.SystemWord0, полётное применение неизвестно
                    #0000,                                                      ; SystemWord1, копия FStationNewsTransfer.SystemWord1, полётное применение неизвестно
                    #00                                                         ; PlanetIndex, копия FStationNewsTransfer.PlanetIndex, полётное применение неизвестно
                }
                assert $ == #9C48
                endmodule
