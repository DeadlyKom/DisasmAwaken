                module ActionAimPoint
                ; документация [сопровождение экранной точки](../../../Docs/ActionAimFollow.md)
                ; при возврате к центру и сопровождении из исходной точки [границы прицела](../../../Docs/ActionAimFollow.md#движение-из-исходного-центра) составляют X=105..133 и Y=29..57
                assert $ == #9B19
Value:          FActionAimPoint {
                    #77,                                                        ; X, начальный экранный центр X
                    #2B                                                         ; Y, начальный экранный центр Y
                }
                assert $ == #9B1B
                endmodule
