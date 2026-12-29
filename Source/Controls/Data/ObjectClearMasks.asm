                module ControlsObjectClearMasks
                ; документация [координаты и значки объектов](../../../Docs/ControlsObjectProjection.md)
                ; шаг шесть байтов общий с фазами рисунка, DrawRadar использует только первые две маски на всех трёх строках
                ; фаза p = X AND 7, общая маска LeftMask и RightMask равна #FFFF XOR (#E000 >> p)
                ; [загрузка при вылете](../../../Docs/ControlsObjectProjection.md#загрузка-всех-восьми-фаз-mmask) записывает все 48 байтов CONTROL в банк 1.
                ; документация [тот же шаг и чтения в SPACE](../../../Docs/ControlsObjectProjection.md#маски-и-указатели-в-раннем-space)
                ; [условные указатели](../../../Docs/ControlsObjectProjection.md#маски-очистки-как-условные-указатели), обычный выбор этих адресов в игре не установлен
                assert $ == #E68D
                ; -----------------------------------------
                ; исходная физическая запись Phase00
Phase00:        FObjectGlyphClearPhase {
                    #1F,                                                        ; LeftMask, сохраняемые биты левой части строки
                    #FF,                                                        ; RightMask, сохраняемые биты правой части строки
                    #0000,                                                      ; StrideWord0, при ClassCode #19/#99 исходный адрес #0000 в ПЗУ
                    #0000                                                       ; StrideWord1, при ClassCode #1A/#9A исходный адрес #0000 в ПЗУ
                }
                ; -----------------------------------------
                ; исходная физическая запись Phase01
Phase01:        FObjectGlyphClearPhase {
                    #8F,                                                        ; LeftMask, сохраняемые биты левой части строки
                    #FF,                                                        ; RightMask, сохраняемые биты правой части строки
                    #0000,                                                      ; StrideWord0, при ClassCode #1C/#9C исходный адрес #0000 в ПЗУ
                    #0000                                                       ; StrideWord1, при ClassCode #1D/#9D исходный адрес #0000 в ПЗУ
                }
                ; -----------------------------------------
                ; исходная физическая запись Phase02
Phase02:        FObjectGlyphClearPhase {
                    #C7,                                                        ; LeftMask, сохраняемые биты левой части строки
                    #FF,                                                        ; RightMask, сохраняемые биты правой части строки
                    #0000,                                                      ; StrideWord0, при ClassCode #1F/#9F исходный адрес #0000 в ПЗУ
                    #0000                                                       ; StrideWord1, при ClassCode #20/#A0 исходный адрес #0000 в ПЗУ
                }
                ; -----------------------------------------
                ; исходная физическая запись Phase03
Phase03:        FObjectGlyphClearPhase {
                    #E3,                                                        ; LeftMask, сохраняемые биты левой части строки
                    #FF,                                                        ; RightMask, сохраняемые биты правой части строки
                    #0000,                                                      ; StrideWord0, при ClassCode #22/#A2 исходный адрес #0000 в ПЗУ
                    #0000                                                       ; StrideWord1, при ClassCode #23/#A3 исходный адрес #0000 в ПЗУ
                }
                ; -----------------------------------------
                ; исходная физическая запись Phase04
Phase04:        FObjectGlyphClearPhase {
                    #F1,                                                        ; LeftMask, сохраняемые биты левой части строки
                    #FF,                                                        ; RightMask, сохраняемые биты правой части строки
                    #0000,                                                      ; StrideWord0, при ClassCode #25/#A5 исходный адрес #0000 в ПЗУ
                    #0000                                                       ; StrideWord1, при ClassCode #26/#A6 исходный адрес #0000 в ПЗУ
                }
                ; -----------------------------------------
                ; исходная физическая запись Phase05
Phase05:        FObjectGlyphClearPhase {
                    #F8,                                                        ; LeftMask, сохраняемые биты левой части строки
                    #FF,                                                        ; RightMask, сохраняемые биты правой части строки
                    #0000,                                                      ; StrideWord0, при ClassCode #28/#A8 исходный адрес #0000 в ПЗУ
                    #0000                                                       ; StrideWord1, при ClassCode #29/#A9 исходный адрес #0000 в ПЗУ
                }
                ; -----------------------------------------
                ; исходная физическая запись Phase06
Phase06:        FObjectGlyphClearPhase {
                    #FC,                                                        ; LeftMask, сохраняемые биты левой части строки
                    #7F,                                                        ; RightMask, сохраняемые биты правой части строки
                    #0000,                                                      ; StrideWord0, при ClassCode #2B/#AB исходный адрес #0000 в ПЗУ
                    #0000                                                       ; StrideWord1, при ClassCode #2C/#AC исходный адрес #0000 в ПЗУ
                }
                ; -----------------------------------------
                ; исходная физическая запись Phase07
Phase07:        FObjectGlyphClearPhase {
                    #FE,                                                        ; LeftMask, сохраняемые биты левой части строки
                    #3F,                                                        ; RightMask, сохраняемые биты правой части строки
                    #0000,                                                      ; StrideWord0, при ClassCode #2E/#AE исходный адрес #0000 в ПЗУ
                    #0000                                                       ; StrideWord1, при ClassCode #2F/#AF исходный адрес #0000 в ПЗУ
                }
                assert $ == #E6BD
                endmodule
