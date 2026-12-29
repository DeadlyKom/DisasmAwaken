                module SaveSlotText
                ; [строки выбора позиции](../../../Docs/StationPanelTextResources.md#строки-выбора-позиции)
                assert $ == #DE53
SaveOptions:    ; начало текста для DrawSaveSlotPanel, окно записи
SaveRow1:       FSlotMenuRow {
                    { #82, #20, #AF, #AE, #A7, #A8, #E6, #A8, #EE, #20 },       ; «В позицию » в CP866
                    #31,                                                        ; видимая позиция 1, файл SAVE0
                    TextConst.CarriageReturn                                    ; следующая строка этого окна
                }
SaveRow2:       FSlotMenuRow {
                    { #82, #20, #AF, #AE, #A7, #A8, #E6, #A8, #EE, #20 },       ; «В позицию » в CP866
                    #32,                                                        ; видимая позиция 2, файл SAVE1
                    TextConst.CarriageReturn                                    ; следующая строка этого окна
                }
SaveRow3:       FSlotMenuRow {
                    { #82, #20, #AF, #AE, #A7, #A8, #E6, #A8, #EE, #20 },       ; «В позицию » в CP866
                    #33,                                                        ; видимая позиция 3, файл SAVE2
                    TextConst.CarriageReturn                                    ; следующая строка этого окна
                }
SaveRow4:       FSlotMenuRow {
                    { #82, #20, #AF, #AE, #A7, #A8, #E6, #A8, #EE, #20 },       ; «В позицию » в CP866
                    #34,                                                        ; видимая позиция 4, файл SAVE3
                    TextConst.CarriageReturn                                    ; следующая строка этого окна
                }
SaveRow5:       FSlotMenuRow {
                    { #82, #20, #AF, #AE, #A7, #A8, #E6, #A8, #EE, #20 },       ; «В позицию » в CP866
                    #35,                                                        ; видимая позиция 5, файл SAVE4
                    TextConst.LineFeed                                          ; конец текста окна
                }
                assert SaveRow5 == SaveOptions + 4 * FSlotMenuRow
                assert $ == #DE8F
                endmodule
