                module PreviewPrices
                ; документация [ценовые списки и временные разделители](../../../Docs/PreviewPrices.md)
                ; исходная кодировка CP866, код 02 задаёт колонку цены, CR и LF сохраняются
                assert $ == #CE40
                ; -----------------------------------------
                ; цена модели «Доминион», исходные байты ценового потока
Dominion:       DB TextConst.CarriageReturn, #84, #AE, #AC, #A8, #AD, #A8, #AE, #AD
                DB TextConst.Column2, "64000"
                ; -----------------------------------------
                ; цена модели «Софист», исходные байты ценового потока
Sofist:         DB TextConst.CarriageReturn, #91, #AE, #E4, #A8, #E1, #E2
                DB TextConst.Column2, "44000"
                ; -----------------------------------------
                ; цена модели «Мемфис», исходные байты ценового потока
Memfis:         DB TextConst.CarriageReturn, #8C, #A5, #AC, #E4, #A8, #E1
                DB TextConst.Column2, "40000"
                ; -----------------------------------------
                ; цена модели «Фирс», исходные байты ценового потока
Firs:           DB TextConst.CarriageReturn, #94, #A8, #E0, #E1
                DB TextConst.Column2, "35000"
                ; -----------------------------------------
                ; цена модели «Орсан», исходные байты ценового потока
Orsan:          DB TextConst.CarriageReturn, #8E, #E0, #E1, #A0, #AD
                DB TextConst.Column2, "34000"
                ; -----------------------------------------
                ; цена модели «Барос», исходные байты ценового потока
Baros:          DB TextConst.CarriageReturn, #81, #A0, #E0, #AE, #E1
                DB TextConst.Column2, "27000"
                ; -----------------------------------------
                ; цена модели «Карэн», исходные байты ценового потока
                ; начальный LF отделяет Карэна от обычного рыночного списка, для собственного индекса 6 меняется на CR
                ; в каталоге 13000, в StationShipTradeRows.Ship6.Price для расчёта сделки 12000
Karen:          DB TextConst.LineFeed, #8A, #A0, #E0, #ED, #AD
                DB TextConst.Column2, "13000", TextConst.LineFeed
                ; -----------------------------------------
                ; цена модели «Фервест», исходные байты ценового потока
Fervest:        DB TextConst.CarriageReturn, #94, #A5, #E0, #A2, #A5, #E1, #E2
                DB TextConst.Column2, "30000"
                ; -----------------------------------------
                ; цена модели «Кридан», исходные байты ценового потока
                ; исходное имя Кридан сохранено, в описательном потоке исходник использует Кридон
Kridan:         DB TextConst.CarriageReturn, #8A, #E0, #A8, #A4, #A0, #AD
                DB TextConst.Column2, "27000"
                ; -----------------------------------------
                ; цена модели «Протос», исходные байты ценового потока
Protos:         DB TextConst.CarriageReturn, #8F, #E0, #AE, #E2, #AE, #E1
                DB TextConst.Column2, "24000"
                ; -----------------------------------------
                ; цена модели «Алгол», исходные байты ценового потока
Algol:          DB TextConst.CarriageReturn, #80, #AB, #A3, #AE, #AB
                DB TextConst.Column2, "18000", TextConst.LineFeed
                ; -----------------------------------------
                ; заголовок «Модель», исходные байты ценового потока
                ; 31 исходный байт FF после CR сохранены, они не заменяются пробелами ASCII
Heading:        DB #8C, #AE, #A4, #A5, #AB, #EC
                DB TextConst.Column2, #96, #A5, #AD, #A0, TextConst.CarriageReturn
                DB #FF, #FF, #FF, #FF, #FF, #FF, #FF, #FF, #FF, #FF, #FF, #FF, #FF, #FF, #FF, #FF
                DB #FF, #FF, #FF, #FF, #FF, #FF, #FF, #FF, #FF, #FF, #FF, #FF, #FF, #FF, #FF
                DB TextConst.LineFeed
                endmodule
