                module MapClipWork
                ; документация [состояние углов](../../../Docs/ClipCases.md)
                assert $ == #DE39
                ; исходные SeenFlags=0, BlockCode=0, это дисковый снимок до вызовов
                ; закрытие и повторный показ панели в проверенном сценарии сохраняют оба байта загруженной KARTA
Corners:        FClipCornerState { #00, #00 }
                assert MapClipState.CornerBlock == Corners.BlockCode
                assert $ == #DE3B
                endmodule
