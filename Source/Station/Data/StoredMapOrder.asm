                module StoredMapOrder
                ; документация [количество и порядок второго списка](../../../Docs/SecondaryPointOrder.md)
                ; потребитель [открытая цепочка и код режима](../../../Docs/MapPointChain.md)
                ; архивное имя [WAYMASK, описание линии и порядок узлов](../../../Docs/SecondaryPointOrder.md#архивное-объявление-waymask)
                assert $ == #9970
Entry:          FStoredMapOrder {
                    #22,                                                        ; FStoredMapOrder.Layout, N=2, режим Xor, биты 7..6 нулевые, при N>=11 весь байт также задаёт старший Y одиннадцатой точки
                    #00,                                                        ; FStoredMapOrder.Order00, смещение 0 от MapClipState.Points, первая преобразованная запись
                    #00,                                                        ; FStoredMapOrder.Order01, смещение 0 от MapClipState.Points, первая преобразованная запись
                    #00,                                                        ; FStoredMapOrder.Order02, смещение 0 от MapClipState.Points, первая преобразованная запись
                    #00,                                                        ; FStoredMapOrder.Order03, смещение 0 от MapClipState.Points, первая преобразованная запись
                    #00,                                                        ; FStoredMapOrder.Order04, смещение 0 от MapClipState.Points, первая преобразованная запись
                    #00,                                                        ; FStoredMapOrder.Order05, смещение 0 от MapClipState.Points, первая преобразованная запись
                    #00,                                                        ; FStoredMapOrder.Order06, смещение 0 от MapClipState.Points, первая преобразованная запись
                    #00,                                                        ; FStoredMapOrder.Order07, смещение 0 от MapClipState.Points, первая преобразованная запись
                    #00,                                                        ; FStoredMapOrder.Order08, смещение 0 от MapClipState.Points, первая преобразованная запись
                    #00                                                         ; FStoredMapOrder.Order09, смещение 0 от MapClipState.Points, первая преобразованная запись
                }
                assert $ == #997B
                endmodule
