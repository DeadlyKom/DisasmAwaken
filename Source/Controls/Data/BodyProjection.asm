                module ControlsBodyProjection
                ; Документация [вход проекции и малый рисователь](../../../Docs/ControlsSmallBodies.md)
                ; Документация [производитель проекции и разряды Flags](../../../Docs/ControlsBodyProjection.md)
                assert $ == #D17D
                ; -----------------------------------------
                ; исходная физическая запись Value
Value:          FBodyProjection {
                    #00,                                                        ; OffsetY, вертикальное числовое смещение до выбора знака
                    #00,                                                        ; OffsetX, горизонтальное числовое смещение до выбора знака
                    #00,                                                        ; Flags, исходно все признаки сброшены, прямые писатели BuildBodyProjection задают только #00..#0F
                    #00                                                         ; Radius, радиус, малый рисователь принимает только 2..8
                }
                assert $ == #D181
                endmodule
