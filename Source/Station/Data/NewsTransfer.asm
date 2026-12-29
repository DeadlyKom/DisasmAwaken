                module StationNewsTransfer
                ; документация [перенос тела NEWS](../../../Docs/StationNewsTransfer.md)
                assert $ == #98C0
                ; -----------------------------------------
                ; исходная физическая запись Initial
                ; при вылете общий перенос записывает тело в #9C42..#9C47, предыдущий байт MissionOffer.MessageIndex попадает в #9C41 тем же LDIR
Initial:        FStationNewsTransfer {
                    #00,                                                        ; EndHour, при переносе занимает байт часа окончания из авторского NEWS
                    #0000,                                                      ; SystemWord0, при переносе занимает первое слово системы в NEWS
                    #0000,                                                      ; SystemWord1, при переносе занимает второе слово системы в NEWS
                    #01                                                         ; PlanetIndex, станционный байт заменяет исходный #00 ACTION при восстановлении контекста
                }
                assert $ == #98C6
                endmodule
