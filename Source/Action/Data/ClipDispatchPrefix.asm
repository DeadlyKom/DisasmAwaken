                module ActionClipDispatchPrefix
                ; документация [адресные байты и рабочие ячейки CF00](../../../Docs/ClipDispatchPrefixData.md)
                ; в SP.C CornerBlock и SeenFlags находились отдельно от тех же страниц переходов.
                ; [при переходе от многоугольника к отрезку](../../../Docs/ClipDispatchPrefixData.md#сброс-и-накопление-в-двух-копиях) сохраняются прежние отметки углов.
                ; [перед стыковкой](../../../Docs/ClipDispatchPrefixData.md#отметки-при-выводе-станции-перед-стыковкой) достигнуты сброс и установка отметок в банке 0.
                ; проверка угла выбирает ветвь по Z, прежняя отметка берётся до SET
                ; при расчёте пересечения [побочные разряды F](../../../Docs/ClipDispatchPrefixData.md#побочные-разряды-регистра-f) могут пройти через AF' до деления
                ; сопоставление [размещение рабочих байтов](../../../Docs/ClipDispatchPrefixData.md#почему-рабочие-байты-не-портят-допустимые-переходы).
                assert $ == #CF00
                ; -----------------------------------------
                ; исходная физическая запись Value
Value:          FClipDispatchPrefix {
                    #D3,                                                        ; AppendPointLow, младший байт адреса AppendSecondClipPoint.Entry
                    #E4,                                                        ; ToRightLow, младший байт адреса ClipInsideToRight.Entry
                    #88,                                                        ; ToLeftLow, младший байт адреса ClipInsideToLeft.Entry
                    #00,                                                        ; CornerBlock, нулевой байт разрешает запись углов, любой ненулевой запрещает
                    #3D,                                                        ; ToBottomLow, младший байт адреса ClipInsideToBottom.Entry
                    #7B,                                                        ; ToBottomRLow, младший байт адреса ClipInsideToBottomRight.Entry
                    #95,                                                        ; ToBottomLLow, младший байт адреса ClipInsideToBottomLeft.Entry
                    #00                                                         ; SeenFlags, отметки TL, TR, BL, BR в битах 3..0, перед многоугольником сбрасываются, при отсечении отрезка накапливаются
                }
                assert $ == #CF08
                endmodule
