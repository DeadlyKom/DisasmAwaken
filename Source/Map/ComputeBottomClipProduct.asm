                module Map
                module ComputeBottomClipProduct
                ; документация [Map](../../Docs/FunctionDetails/Map.md)
                ; подробный разбор [точный порядок множителей, 32-битная запись и унаследованный случай 8000](../../Docs/ClipProducts.md)
                ; -----------------------------------------
                ; произведение (Y1-MaxY)*(X1-X2) для нижней границы окна
                ; исходная запись 7, файловые смещения #1901..#191F
                ; In:
                ;   MinX, MinY, MaxX, MaxY обозначают изменяемые слова границ, исходно 0, 0, 255, 255
                ;   D0C3 записывает четыре байтовых параметра как слова с нулевым старшим байтом
                ;   MapClipWork.FirstPoint и SecondPoint содержат два знаковых 16-битных X, Y, ClipCodes не читается
                ;   MapClipWork.BottomProduct доступен для записи, KARTA выбран, действуют требования MultiplySigned16
                ;   входные основные регистры не передают дополнительных аргументов
                ; Out:
                ;   перед умножением HL=(Y1-MaxY) modulo 65536, DE=(X1-X2) modulo 65536
                ;   HL возвращает старшее слово, DE младшее слово результата MultiplySigned16 с исходным особым случаем
                ;   MapClipWork.BottomProduct.LowWord получает DE, HighWord получает HL, порядок четырёх байтов младший вперёд
                ;   BC, AF и IX соответствуют MultiplySigned16 для указанных операндов и исходного BC последнего вычитания
                ;   для TopProduct исходный BC умножения равен MinY, для BottomProduct MaxY, для LeftProduct и RightProduct равен Y2
                ;   все альтернативные регистры, IY, I и IFF сохранены, SP обычного возврата равен входному SP+2
                ;   исходные точки, ClipCodes и три других произведения не меняются
                ; Corrupt:
                ;   HL, DE, BC, AF, IX, SP, R, MapClipWork.BottomProduct и четыре временных байта CPU-стека
                ; Note:
                ;   настройка и проверенные фазы описаны в [MapRuntimeProfiles](../../Docs/MapRuntimeProfiles.md)
                ;   обе разности оборачиваются до 16 бит перед знаковым умножением, широкий знаковый промежуточный результат вычитания не сохраняется
                ;   порядок HL и DE существенен, второе DE=8000 и abs(HL)>=256 наследует особенность полного ядра
                ;   формула заголовка описывает обычный случай, для исключения берётся фактический договор MultiplySigned16
                ;   нулевые исходные экземпляры лежат в ячейках разнесённой таблицы, которые не выбираются допустимыми кодами
                ;   это подготовка числителя пересечения, точный последующий договор деления и игровое отсечение описываются отдельно
                ; -----------------------------------------
                ; подготовка первого вычитания для исходного порядка двух множителей
Entry:          LD BC, (MapClipWork.SecondPoint.X)
                LD HL, (MapClipWork.FirstPoint.X)
                ; очистка Carry перед первым полным 16-битным вычитанием
                OR A
                SBC HL, BC
                ; перенос первой разности во второй операнд DE умножения
                EX DE, HL
                ; подготовка второго вычитания для первого операнда HL
                assert $ + 1 == MapClipState.ProductBottomY
                LD BC, MapClipConst.ExcludedEnd
                LD HL, (MapClipWork.FirstPoint.Y)
                OR A
                SBC HL, BC
                ; вычисление знакового 32-битного результата настоящим MultiplySigned16
                CALL Map.MultiplySigned16.Entry
                ; сохранение младшего слова перед старшим в физическом FClipProduct
                LD (MapClipWork.BottomProduct.LowWord), DE
                LD (MapClipWork.BottomProduct.HighWord), HL
                RET

                endmodule
                endmodule
