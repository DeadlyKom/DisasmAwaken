                module ActionClipDispatchPrefix
                ; Документация [адресные байты и рабочие ячейки CF00](../../../Docs/ClipDispatchPrefixData.md)
                ; В SP.C CornerBlock и SeenFlags находились отдельно от тех же страниц переходов.
                ; Сопоставление [размещение рабочих байтов](../../../Docs/ClipDispatchPrefixData.md#почему-рабочие-байты-не-портят-допустимые-переходы).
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
                    #00                                                         ; SeenFlags, отметки TL, TR, BL, BR в битах 3..0, биты 7..4 сохраняются, их самостоятельное назначение не установлено
                }
                assert $ == #CF08
                endmodule
