                module ActionPolygonScratch
                ; документация [граница временного стека заливки](../../../Docs/ActionArchivedFileEnd.md#граница-временного-стека-заливки)
                ; при SP=#FFE0 обе цепочки рёбер записывают слово через PUSH HL по #FFDE..#FFDF
                ; последующий POP HL читает ту же запись, при восстановлении CPU-стека SP снова равен #FFE0
                assert $ == #FFDE
                ; -----------------------------------------
                ; исходная физическая запись Value
Value:          FPolygonEdgeScratch {
                    #00,                                                        ; Row, младший байт PUSH HL, текущая строка из D
                    #00                                                         ; MaskPage, старший байт PUSH HL, текущая страница масок из H
                }
                assert $ == #FFE0
                endmodule
