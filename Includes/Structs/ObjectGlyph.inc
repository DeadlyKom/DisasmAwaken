                ifndef _STRUCTS_OBJECT_GLYPH_
                define _STRUCTS_OBJECT_GLYPH_

                ; документация [маски и указатели значков](../../Docs/ControlsObjectProjection.md#физические-ресурсы-значков)
                ; физическая запись ресурса ControlsObjectGlyphPointers
                struct FObjectGlyphPointer
Target          dw #0000                                                        ; адрес восьми фаз значка класса, порядок MOTAB и определения T_* подтверждены
                ends
                assert FObjectGlyphPointer == 2

                ; физическая запись ресурса ControlsObjectPixelMasks
                struct FObjectPixelMask
Mask            db #00                                                          ; одиночный бит X внутри экранного байта
                ends
                assert FObjectPixelMask == 1

                ; физическая запись ресурса ControlsObjectClearMasks
                ; p, номер фазы 0..7, для условного чтения подходит также ClassCode с установленным битом 7
                ; в формулах классов числа 25, 26 и 3 десятичные, для p=0 это коды #19 и #1A.
                ; условные указатели не устанавливают исходное назначение четырёх байтов хвоста каждой фазы.
                struct FObjectGlyphClearPhase
LeftMask        db #00                                                          ; сохраняемые биты левой части строки
RightMask       db #00                                                          ; сохраняемые биты правой части строки
Unknown02       db #00                                                          ; младший байт условного указателя класса 25+3*p, очиститель не читает
Unknown03       db #00                                                          ; старший байт условного указателя класса 25+3*p, очиститель не читает
Unknown04       db #00                                                          ; младший байт условного указателя класса 26+3*p, очиститель не читает
Unknown05       db #00                                                          ; старший байт условного указателя класса 26+3*p, очиститель не читает
                ends
                assert FObjectGlyphClearPhase == 6

                endif                                                           ; ~_STRUCTS_OBJECT_GLYPH_
