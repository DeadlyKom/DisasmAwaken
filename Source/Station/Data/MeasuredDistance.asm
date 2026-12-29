                module StationMeasuredDistance
                ; документация [состояние переноса и рендера](../../../Docs/MapDistanceAndRenderState.md)
                ; [выбор точки после стыковки](../../../Docs/MapDistanceAndRenderState.md#выбор-точки-после-стыковки) обновляет только этот байт.
                assert $ == #9908
                ; -----------------------------------------
                ; исходная физическая запись State
State:          FMeasuredDistance {
                    #00                                                         ; Value, результат MeasureCoordinateDistance, FF при переполнении
                }
                assert $ == #9909
                endmodule
