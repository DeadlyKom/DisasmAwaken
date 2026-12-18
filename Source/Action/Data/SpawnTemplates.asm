                module ActionSpawnTemplates
                ; документация [физические таблицы создания](../../../Docs/ActionSpawnPhysicalRows.md)
                ; [Загрузка и перенос обеих половин ограничителей](../../../Docs/ActionSpawnPhysicalRows.md#обе-половины-ограничителей-при-вылете-через-rom)
                ; [Условный читатель младших байтов ограничителей](../../../Docs/ActionSpawnPhysicalRows.md#счётчик-как-вторая-команда-допуска)
                assert $ == #7799
                ; блок станции ST9k, Template00, адрес #7809.
Seed00:         FSpawnDataPointer {
                    ST9k                                                        ; исходный адрес #7809
                }
                ; блок станции ST14k, Template01, адрес #783B.
Seed01:         FSpawnDataPointer {
                    ST14k                                                       ; исходный адрес #783B
                }
                ; блок станции ST13k, Template02, адрес #7831.
Seed02:         FSpawnDataPointer {
                    ST13k                                                       ; исходный адрес #7831
                }
                ; блок станции ST4k, Template03, адрес #77D7.
Seed03:         FSpawnDataPointer {
                    ST4k                                                        ; исходный адрес #77D7
                }
                ; блок станции ST2k, Template04, адрес #77C3.
Seed04:         FSpawnDataPointer {
                    ST2k                                                        ; исходный адрес #77C3
                }
                ; блок станции ST1k, Template05, адрес #77B9.
Seed05:         FSpawnDataPointer {
                    ST1k                                                        ; исходный адрес #77B9
                }
                ; блок станции ST6k, Template06, адрес #77EB.
Seed06:         FSpawnDataPointer {
                    ST6k                                                        ; исходный адрес #77EB
                }
                ; блок станции ST5k, Template07, адрес #77E1.
Seed07:         FSpawnDataPointer {
                    ST5k                                                        ; исходный адрес #77E1
                }
                ; блок станции ST11k, Template08, адрес #781D.
Seed08:         FSpawnDataPointer {
                    ST11k                                                       ; исходный адрес #781D
                }
                ; блок станции ST7k, Template09, адрес #77F5.
Seed09:         FSpawnDataPointer {
                    ST7k                                                        ; исходный адрес #77F5
                }
                ; блок станции ST8k, Template10, адрес #77FF.
Seed10:         FSpawnDataPointer {
                    ST8k                                                        ; исходный адрес #77FF
                }
                ; блок станции ST16k, Template11, адрес #784F.
Seed11:         FSpawnDataPointer {
                    ST16k                                                       ; исходный адрес #784F
                }
                ; блок станции ST12k, Template12, адрес #7827.
Seed12:         FSpawnDataPointer {
                    ST12k                                                       ; исходный адрес #7827
                }
                ; блок станции ST3k, Template13, адрес #77CD.
Seed13:         FSpawnDataPointer {
                    ST3k                                                        ; исходный адрес #77CD
                }
                ; блок станции ST15k, Template14, адрес #7845.
Seed14:         FSpawnDataPointer {
                    ST15k                                                       ; исходный адрес #7845
                }
                ; блок станции ST10k, Template15, адрес #7813.
Seed15:         FSpawnDataPointer {
                    ST10k                                                       ; исходный адрес #7813
                }
                ; авторский блок станции ST1k, три поправки и параметры записи.
ST1k:           FSpawnTemplateRow {
                    #0000,                                                      ; FSpawnTemplateRow.Delta0, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta1, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta2, исходное значение
                    #C4,                                                        ; смещение 9E00, модель St1, авторский IST1
                    #00                                                         ; FSpawnTemplateRow.OffsetPhase1, исходное значение
                }
                ; авторское DW #80FF, EndCode=80 завершает обход, роль младшего FF не установлена.
End05:          FSpawnTemplateEnd {
                    #FF,                                                        ; младший FF слова #80FF, форматная роль не установлена, условный LD A, (BC) по #7B61 читает этот байт
                    #80                                                         ; код 80 завершает обход, это числовой код
                }
                ; авторский блок станции ST2k, три поправки и параметры записи.
ST2k:           FSpawnTemplateRow {
                    #0000,                                                      ; FSpawnTemplateRow.Delta0, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta1, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta2, исходное значение
                    #C8,                                                        ; смещение 9E00, модель St2, авторский IST2
                    #00                                                         ; FSpawnTemplateRow.OffsetPhase1, исходное значение
                }
                ; авторское DW #80FF, EndCode=80 завершает обход, роль младшего FF не установлена.
End04:          FSpawnTemplateEnd {
                    #FF,                                                        ; младший FF слова #80FF, форматная роль не установлена, условный LD A, (BC) по #7B61 читает этот байт
                    #80                                                         ; код 80 завершает обход, это числовой код
                }
                ; авторский блок станции ST3k, три поправки и параметры записи.
ST3k:           FSpawnTemplateRow {
                    #0000,                                                      ; FSpawnTemplateRow.Delta0, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta1, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta2, исходное значение
                    #CC,                                                        ; смещение 9E00, модель St3, авторский IST3
                    #00                                                         ; FSpawnTemplateRow.OffsetPhase1, исходное значение
                }
                ; авторское DW #80FF, EndCode=80 завершает обход, роль младшего FF не установлена.
End13:          FSpawnTemplateEnd {
                    #FF,                                                        ; младший FF слова #80FF, форматная роль не установлена, условный LD A, (BC) по #7B61 читает этот байт
                    #80                                                         ; код 80 завершает обход, это числовой код
                }
                ; авторский блок станции ST4k, три поправки и параметры записи.
ST4k:           FSpawnTemplateRow {
                    #0000,                                                      ; FSpawnTemplateRow.Delta0, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta1, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta2, исходное значение
                    #D0,                                                        ; смещение 9E00, модель St4, авторский IST4
                    #00                                                         ; FSpawnTemplateRow.OffsetPhase1, исходное значение
                }
                ; авторское DW #80FF, EndCode=80 завершает обход, роль младшего FF не установлена.
End03:          FSpawnTemplateEnd {
                    #FF,                                                        ; младший FF слова #80FF, форматная роль не установлена, условный LD A, (BC) по #7B61 читает этот байт
                    #80                                                         ; код 80 завершает обход, это числовой код
                }
                ; авторский блок станции ST5k, три поправки и параметры записи.
ST5k:           FSpawnTemplateRow {
                    #0000,                                                      ; FSpawnTemplateRow.Delta0, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta1, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta2, исходное значение
                    #D4,                                                        ; смещение 9E00, модель St5, авторский IST5
                    #00                                                         ; FSpawnTemplateRow.OffsetPhase1, исходное значение
                }
                ; авторское DW #80FF, EndCode=80 завершает обход, роль младшего FF не установлена.
End07:          FSpawnTemplateEnd {
                    #FF,                                                        ; младший FF слова #80FF, форматная роль не установлена, условный LD A, (BC) по #7B61 читает этот байт
                    #80                                                         ; код 80 завершает обход, это числовой код
                }
                ; авторский блок станции ST6k, три поправки и параметры записи.
ST6k:           FSpawnTemplateRow {
                    #0000,                                                      ; FSpawnTemplateRow.Delta0, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta1, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta2, исходное значение
                    #D8,                                                        ; смещение 9E00, модель St6, авторский IST6
                    #00                                                         ; FSpawnTemplateRow.OffsetPhase1, исходное значение
                }
                ; авторское DW #80FF, EndCode=80 завершает обход, роль младшего FF не установлена.
End06:          FSpawnTemplateEnd {
                    #FF,                                                        ; младший FF слова #80FF, форматная роль не установлена, условный LD A, (BC) по #7B61 читает этот байт
                    #80                                                         ; код 80 завершает обход, это числовой код
                }
                ; авторский блок станции ST7k, три поправки и параметры записи.
ST7k:           FSpawnTemplateRow {
                    #0000,                                                      ; FSpawnTemplateRow.Delta0, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta1, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta2, исходное значение
                    #DC,                                                        ; смещение 9E00, модель St7, авторский IST7
                    #00                                                         ; FSpawnTemplateRow.OffsetPhase1, исходное значение
                }
                ; авторское DW #80FF, EndCode=80 завершает обход, роль младшего FF не установлена.
End09:          FSpawnTemplateEnd {
                    #FF,                                                        ; младший FF слова #80FF, форматная роль не установлена, условный LD A, (BC) по #7B61 читает этот байт
                    #80                                                         ; код 80 завершает обход, это числовой код
                }
                ; авторский блок станции ST8k, три поправки и параметры записи.
ST8k:           FSpawnTemplateRow {
                    #0000,                                                      ; FSpawnTemplateRow.Delta0, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta1, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta2, исходное значение
                    #E0,                                                        ; смещение 9E00, модель St8, авторский IST8
                    #00                                                         ; FSpawnTemplateRow.OffsetPhase1, исходное значение
                }
                ; авторское DW #80FF, EndCode=80 завершает обход, роль младшего FF не установлена.
End10:          FSpawnTemplateEnd {
                    #FF,                                                        ; младший FF слова #80FF, форматная роль не установлена, условный LD A, (BC) по #7B61 читает этот байт
                    #80                                                         ; код 80 завершает обход, это числовой код
                }
                ; авторский блок станции ST9k, три поправки и параметры записи.
ST9k:           FSpawnTemplateRow {
                    #0000,                                                      ; FSpawnTemplateRow.Delta0, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta1, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta2, исходное значение
                    #E4,                                                        ; смещение 9E00, модель St9, авторский IST9
                    #00                                                         ; FSpawnTemplateRow.OffsetPhase1, исходное значение
                }
                ; авторское DW #80FF, EndCode=80 завершает обход, роль младшего FF не установлена.
End00:          FSpawnTemplateEnd {
                    #FF,                                                        ; младший FF слова #80FF, форматная роль не установлена, условный LD A, (BC) по #7B61 читает этот байт
                    #80                                                         ; код 80 завершает обход, это числовой код
                }
                ; авторский блок станции ST10k, три поправки и параметры записи.
ST10k:          FSpawnTemplateRow {
                    #0000,                                                      ; FSpawnTemplateRow.Delta0, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta1, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta2, исходное значение
                    #E8,                                                        ; смещение 9E00, модель St10, авторский IST10
                    #00                                                         ; FSpawnTemplateRow.OffsetPhase1, исходное значение
                }
                ; авторское DW #80FF, EndCode=80 завершает обход, роль младшего FF не установлена.
End15:          FSpawnTemplateEnd {
                    #FF,                                                        ; младший FF слова #80FF, форматная роль не установлена, условный LD A, (BC) по #7B61 читает этот байт
                    #80                                                         ; код 80 завершает обход, это числовой код
                }
                ; авторский блок станции ST11k, три поправки и параметры записи.
ST11k:          FSpawnTemplateRow {
                    #0000,                                                      ; FSpawnTemplateRow.Delta0, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta1, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta2, исходное значение
                    #EC,                                                        ; смещение 9E00, модель St11, авторский IST11
                    #00                                                         ; FSpawnTemplateRow.OffsetPhase1, исходное значение
                }
                ; авторское DW #80FF, EndCode=80 завершает обход, роль младшего FF не установлена.
End08:          FSpawnTemplateEnd {
                    #FF,                                                        ; младший FF слова #80FF, форматная роль не установлена, условный LD A, (BC) по #7B61 читает этот байт
                    #80                                                         ; код 80 завершает обход, это числовой код
                }
                ; авторский блок станции ST12k, три поправки и параметры записи.
ST12k:          FSpawnTemplateRow {
                    #0000,                                                      ; FSpawnTemplateRow.Delta0, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta1, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta2, исходное значение
                    #F0,                                                        ; смещение 9E00, модель St12, авторский IST12
                    #00                                                         ; FSpawnTemplateRow.OffsetPhase1, исходное значение
                }
                ; авторское DW #80FF, EndCode=80 завершает обход, роль младшего FF не установлена.
End12:          FSpawnTemplateEnd {
                    #FF,                                                        ; младший FF слова #80FF, форматная роль не установлена, условный LD A, (BC) по #7B61 читает этот байт
                    #80                                                         ; код 80 завершает обход, это числовой код
                }
                ; авторский блок станции ST13k, три поправки и параметры записи.
ST13k:          FSpawnTemplateRow {
                    #0000,                                                      ; FSpawnTemplateRow.Delta0, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta1, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta2, исходное значение
                    #F4,                                                        ; смещение 9E00, модель St13, авторский IST13
                    #00                                                         ; FSpawnTemplateRow.OffsetPhase1, исходное значение
                }
                ; авторское DW #80FF, EndCode=80 завершает обход, роль младшего FF не установлена.
End02:          FSpawnTemplateEnd {
                    #FF,                                                        ; младший FF слова #80FF, форматная роль не установлена, условный LD A, (BC) по #7B61 читает этот байт
                    #80                                                         ; код 80 завершает обход, это числовой код
                }
                ; авторский блок станции ST14k, три поправки и параметры записи.
ST14k:          FSpawnTemplateRow {
                    #0000,                                                      ; FSpawnTemplateRow.Delta0, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta1, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta2, исходное значение
                    #F8,                                                        ; смещение 9E00, модель St14, авторский IST14
                    #00                                                         ; FSpawnTemplateRow.OffsetPhase1, исходное значение
                }
                ; авторское DW #80FF, EndCode=80 завершает обход, роль младшего FF не установлена.
End01:          FSpawnTemplateEnd {
                    #FF,                                                        ; младший FF слова #80FF, форматная роль не установлена, условный LD A, (BC) по #7B61 читает этот байт
                    #80                                                         ; код 80 завершает обход, это числовой код
                }
                ; авторский блок станции ST15k, три поправки и параметры записи.
ST15k:          FSpawnTemplateRow {
                    #0000,                                                      ; FSpawnTemplateRow.Delta0, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta1, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta2, исходное значение
                    #FC,                                                        ; смещение 9E00, модель St15, авторский IST15
                    #00                                                         ; FSpawnTemplateRow.OffsetPhase1, исходное значение
                }
                ; авторское DW #80FF, EndCode=80 завершает обход, роль младшего FF не установлена.
End14:          FSpawnTemplateEnd {
                    #FF,                                                        ; младший FF слова #80FF, форматная роль не установлена, условный LD A, (BC) по #7B61 читает этот байт
                    #80                                                         ; код 80 завершает обход, это числовой код
                }
                ; авторский блок станции ST16k, три поправки и параметры записи.
ST16k:          FSpawnTemplateRow {
                    #0000,                                                      ; FSpawnTemplateRow.Delta0, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta1, исходное значение
                    #0000,                                                      ; FSpawnTemplateRow.Delta2, исходное значение
                    #00,                                                        ; смещение 9E00, модель KN01pol1, авторский IST16
                    #00                                                         ; FSpawnTemplateRow.OffsetPhase1, исходное значение
                }
                ; авторское DW #80FF, EndCode=80 завершает обход, роль младшего FF не установлена.
                ; чтение EndCode для ST16k в [достигнутом полёте](../../../Docs/ActionSpawnPhysicalRows.md#ограничители-при-достигнутом-создании-станции)
End11:          FSpawnTemplateEnd {
                    #FF,                                                        ; младший FF слова #80FF, форматная роль не установлена, условный LD A, (BC) по #7B61 читает этот байт
                    #80                                                         ; код 80 завершает обход, это числовой код
                }
                assert $ == #7859
                endmodule
