                module ActionPanelSignedWord
                ; Документация [физическое состояние панели](../../../Docs/ActionPanelPhysicalData.md)
                assert $ == #A78F
                ; -----------------------------------------
                ; исходная физическая запись Value
Value:          FPanelSignedWord {
                    #0014                                                       ; Value, 20 кодов знаковой скорости дают код шестой шкалы 5
                }
                assert $ == #A791
                endmodule
