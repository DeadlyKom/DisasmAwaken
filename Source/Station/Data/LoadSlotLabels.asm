                module SaveSlotText
                ; [строки выбора позиции](../../../Docs/StationPanelTextResources.md#строки-выбора-позиции)
                assert $ == #DE8F
LoadOptions:    ; начало текста для DrawLoadSlotPanel, окно чтения
LoadRow1:       FSlotMenuRow {
                    { #91, #20, #AF, #AE, #A7, #A8, #E6, #A8, #A8, #20 },       ; «С позиции » в CP866
                    #31,                                                        ; видимая позиция 1, файл SAVE0
                    TextConst.CarriageReturn                                    ; следующая строка этого окна
                }
LoadRow2:       FSlotMenuRow {
                    { #91, #20, #AF, #AE, #A7, #A8, #E6, #A8, #A8, #20 },       ; «С позиции » в CP866
                    #32,                                                        ; видимая позиция 2, файл SAVE1
                    TextConst.CarriageReturn                                    ; следующая строка этого окна
                }
LoadRow3:       FSlotMenuRow {
                    { #91, #20, #AF, #AE, #A7, #A8, #E6, #A8, #A8, #20 },       ; «С позиции » в CP866
                    #33,                                                        ; видимая позиция 3, файл SAVE2
                    TextConst.CarriageReturn                                    ; следующая строка этого окна
                }
LoadRow4:       FSlotMenuRow {
                    { #91, #20, #AF, #AE, #A7, #A8, #E6, #A8, #A8, #20 },       ; «С позиции » в CP866
                    #34,                                                        ; видимая позиция 4, файл SAVE3
                    TextConst.CarriageReturn                                    ; следующая строка этого окна
                }
LoadRow5:       FSlotMenuRow {
                    { #91, #20, #AF, #AE, #A7, #A8, #E6, #A8, #A8, #20 },       ; «С позиции » в CP866
                    #35,                                                        ; видимая позиция 5, файл SAVE4
                    TextConst.LineFeed                                          ; конец текста окна
                }
                assert LoadRow5 == LoadOptions + 4 * FSlotMenuRow
                assert $ == #DECB
                endmodule
