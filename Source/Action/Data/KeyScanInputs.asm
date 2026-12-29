                module ActionKeyScanInputs
                ; документация [частичный диспетчер клавиш](../../../Docs/ActionKeyDispatchPrefix.md)
                assert $ == #9D4C
                ; -----------------------------------------
                ; исходная физическая запись Index00
Index00:        FKeyScanInput {
                    HIGH(KeyboardConst.RowAG),                                  ; строка клавиши S
                    KeyMask.KeyS                                                ; нажатие S вызывает RequestYNegative
                }
                ; -----------------------------------------
                ; исходная физическая запись Index01
Index01:        FKeyScanInput {
                    HIGH(KeyboardConst.RowCapsV),                               ; строка клавиши X
                    KeyMask.KeyX                                                ; нажатие X вызывает RequestYPositive
                }
                ; -----------------------------------------
                ; исходная физическая запись Index02
Index02:        FKeyScanInput {
                    HIGH(KeyboardConst.RowEnterH),                              ; строка клавиши K
                    KeyMask.KeyK                                                ; нажатие K вызывает RequestXNegative
                }
                ; -----------------------------------------
                ; исходная физическая запись Index03
Index03:        FKeyScanInput {
                    HIGH(KeyboardConst.RowEnterH),                              ; строка клавиши L
                    KeyMask.KeyL                                                ; нажатие L вызывает RequestXPositive
                }
                ; -----------------------------------------
                ; исходная физическая запись Index04
Index04:        FKeyScanInput {
                    HIGH(KeyboardConst.FirstPort),                              ; строка клавиши N
                    KeyMask.KeyN                                                ; нажатие N вызывает RequestTurnNegative
                }
                ; -----------------------------------------
                ; исходная физическая запись Index05
Index05:        FKeyScanInput {
                    HIGH(KeyboardConst.FirstPort),                              ; строка клавиши M
                    KeyMask.KeyM                                                ; нажатие M вызывает RequestTurnPositive
                }
                ; -----------------------------------------
                ; исходная физическая запись Index06
Index06:        FKeyScanInput {
                    HIGH(KeyboardConst.RowAG),                                  ; строка клавиши A
                    KeyMask.KeyA                                                ; нажатие A вызывает RequestAimOrCollectTarget
                }
                ; -----------------------------------------
                ; исходная физическая запись Index07
Index07:        FKeyScanInput {
                    HIGH(KeyboardConst.FirstPort),                              ; строка клавиши Space
                    KeyMask.KeySpace                                            ; нажатие Space вызывает IncreaseGaugeWord
                }
                ; -----------------------------------------
                ; исходная физическая запись Index08
Index08:        FKeyScanInput {
                    HIGH(KeyboardConst.FirstPort),                              ; строка клавиши SymbolShift
                    KeyMask.KeySymbolShift                                      ; нажатие SymbolShift вызывает DecreaseGaugeWord
                }
                ; -----------------------------------------
                ; исходная физическая запись Index09
Index09:        FKeyScanInput {
                    HIGH(KeyboardConst.RowPY),                                  ; строка клавиши P
                    KeyMask.KeyP                                                ; нажатие P вызывает QueueDiagnosticCounters
                }
                ; -----------------------------------------
                ; исходная физическая запись Index0A
Index0A:        FKeyScanInput {
                    HIGH(KeyboardConst.RowEnterH),                              ; строка клавиши H
                    KeyMask.KeyH                                                ; нажатие H вызывает ToggleTargetRequest
                }
                ; -----------------------------------------
                ; исходная физическая запись Index0B
Index0B:        FKeyScanInput {
                    HIGH(KeyboardConst.RowCapsV),                               ; строка клавиши C
                    KeyMask.KeyC                                                ; нажатие C вызывает ClearMissileTargets
                }
                ; -----------------------------------------
                ; исходная физическая запись Index0C
Index0C:        FKeyScanInput {
                    HIGH(KeyboardConst.Row15),                                  ; строка клавиши 1
                    KeyMask.Key1                                                ; нажатие 1 вызывает RequestMissile0
                }
                ; -----------------------------------------
                ; исходная физическая запись Index0D
Index0D:        FKeyScanInput {
                    HIGH(KeyboardConst.Row15),                                  ; строка клавиши 2
                    KeyMask.Key2                                                ; нажатие 2 вызывает RequestMissile1
                }
                ; -----------------------------------------
                ; исходная физическая запись Index0E
Index0E:        FKeyScanInput {
                    HIGH(KeyboardConst.Row15),                                  ; строка клавиши 3
                    KeyMask.Key3                                                ; нажатие 3 вызывает RequestMissile2
                }
                ; -----------------------------------------
                ; исходная физическая запись Index0F
Index0F:        FKeyScanInput {
                    HIGH(KeyboardConst.RowEnterH),                              ; строка клавиши J
                    KeyMask.KeyJ                                                ; нажатие J вызывает RequestBoost
                }
                ; -----------------------------------------
                ; исходная физическая запись Index10
Index10:        FKeyScanInput {
                    HIGH(KeyboardConst.RowAG),                                  ; строка клавиши F
                    KeyMask.KeyF                                                ; нажатие F вызывает ToggleFreeFlightMode
                }
                ; -----------------------------------------
                ; исходная физическая запись Index11
Index11:        FKeyScanInput {
                    HIGH(KeyboardConst.RowCapsV),                               ; строка клавиши Z
                    KeyMask.KeyZ                                                ; нажатие Z вызывает CycleTargetOverlayMode
                }
                ; -----------------------------------------
                ; исходная физическая запись Index12
Index12:        FKeyScanInput {
                    HIGH(KeyboardConst.RowQT),                                  ; строка клавиши R
                    KeyMask.KeyR                                                ; нажатие R вызывает RequestStationReturn
                }
                ; -----------------------------------------
                ; исходная физическая запись Index13
Index13:        FKeyScanInput {
                    HIGH(KeyboardConst.FirstPort),                              ; строка клавиши B
                    KeyMask.KeyB                                                ; нажатие B вызывает ToggleTractorMode
                }
                ; -----------------------------------------
                ; исходная физическая запись Index14
Index14:        FKeyScanInput {
                    HIGH(KeyboardConst.RowQT),                                  ; строка клавиши Q
                    KeyMask.KeyQ                                                ; нажатие Q вызывает ActivateAntimissileSystem
                }
                ; -----------------------------------------
                ; исходная физическая запись Index15
Index15:        FKeyScanInput {
                    HIGH(KeyboardConst.RowQT),                                  ; строка клавиши W
                    KeyMask.KeyW                                                ; нажатие W вызывает EjectCargo
                }
                ; -----------------------------------------
                ; исходная физическая запись Index16
Index16:        FKeyScanInput {
                    HIGH(KeyboardConst.RowQT),                                  ; строка клавиши E
                    KeyMask.KeyE                                                ; нажатие E вызывает EjectMine
                }
                ; -----------------------------------------
                ; исходная физическая запись Index17
Index17:        FKeyScanInput {
                    HIGH(KeyboardConst.RowAG),                                  ; строка клавиши G
                    KeyMask.KeyG                                                ; нажатие G вызывает RequestHyperJump
                }
                ; -----------------------------------------
                ; исходная физическая запись Index18
Index18:        FKeyScanInput {
                    HIGH(KeyboardConst.RowAG),                                  ; строка клавиши D
                    KeyMask.KeyD                                                ; нажатие D вызывает IgnoreKey
                }
                ; -----------------------------------------
                ; исходная физическая запись Index19
Index19:        FKeyScanInput {
                    HIGH(KeyboardConst.RowCapsV),                               ; строка клавиши V
                    KeyMask.KeyV                                                ; нажатие V вызывает ToggleViewDirection
                }
                ; -----------------------------------------
                ; исходная физическая запись Index1A
Index1A:        FKeyScanInput {
                    HIGH(KeyboardConst.RowAG),                                  ; строка клавиши S
                    KeyMask.KeyS                                                ; нажатие S вызывает ClipInsideToTopLeft через перекрытое слово #C0C9
                }
                assert $ == #9D82
                endmodule
