                module ArchiveEngine
                module ExtendLeftMeter
                ; Документация [экранные индикаторы](../../Docs/ArchiveEngineMeters.md)
                ; Договор [байтовое сравнение и выход левой полосы](../../Docs/ArchiveEngineMeters.md#договор-левой-полосы)
                ; -----------------------------------------
                ; заполнение следующего столбца левой полосы при росте заданного размера
                ; In:
                ;   страница 7 выбрана, поля LeftTarget, LeftShown, LeftCursor и LeftMask согласованы
                ;   LeftMask однобитовая, восемь адресов LeftCursor+256*r доступны, r=0..7
                ;   внешнее слово возврата доступно и не пересекается с изменяемыми данными, IRQ/NMI не вмешиваются
                ; Out:
                ;   без роста HL=#4FA7, DE и BC сохранены, A=входной LeftShown, F от его CP с LeftTarget
                ;   при росте HL=старый LeftCursor+#0800 без переноса маски, иначе новый LeftCursor=старый+1
                ;   при росте DE сохранён, B=0, C=старая LeftMask, A=новая LeftMask, F от RRC старой маски
                ;   HL', DE', BC', AF', IX, IY, I, IM и IFF сохранены
                ;   при LeftShown < LeftTarget счётчик увеличен, восемь пикселей изменены через XOR
                ;   после переноса бита 0 в разряд 7 адрес увеличен на один
                ;   LeftTarget, поля правой полосы и выбранная страница сохранены, SP после RET равен входному+2
                ; Corrupt:
                ;   HL, BC, AF, R, при росте LeftShown, LeftMask и восемь пикселей, LeftCursor только при переносе
                ; Note:
                ;   без роста записей RAM нет, собственных CALL, PUSH, записей стека и операций портов нет
                ;   равенство даёт 4 M1 и 41 такт, превышение 6 и 52, рост без переноса 56 и 424, с переносом 60 и 466
                ;   R сохраняет бит 7, младшие семь увеличены на число M1 по модулю 128
                ;   сравнение беззнаковое, когда LeftShown=#FF, увеличение невозможно при любой байтовой цели
                ; -----------------------------------------
                ; сравнение уже показанного размера и целевого значения
Entry:          LD A, (@ArchiveEngineMeters.Value.LeftShown)
                LD HL, @ArchiveEngineMeters.Value.LeftTarget
                CP (HL)
                RET Z                                                           ; выход, если показанный размер равен целевому

                JR C, @ArchiveEngine.ExtendLeftMeter.AddColumn                  ; переход, если показанный размер меньше целевого, добавить столбец

                RET

                ; добавление одного столбца высотой восемь пикселей
AddColumn:      INC A
                LD (@ArchiveEngineMeters.Value.LeftShown), A
                LD HL, (@ArchiveEngineMeters.Value.LeftCursor)
                LD A, (@ArchiveEngineMeters.Value.LeftMask)
                LD C, A
                LD B, @ArchiveEngineConst.MeterHeight
DrawPixel:      LD A, C
                XOR (HL)
                LD (HL), A
                INC H
                DJNZ @ArchiveEngine.ExtendLeftMeter.DrawPixel

                ; переход к соседнему биту и проверка окончания текущего байта
                LD A, (@ArchiveEngineMeters.Value.LeftMask)
                RRC A
                LD (@ArchiveEngineMeters.Value.LeftMask), A
                RET NC                                                          ; выход, если следующий бит остаётся в текущем байте

                LD HL, (@ArchiveEngineMeters.Value.LeftCursor)
                INC HL
                LD (@ArchiveEngineMeters.Value.LeftCursor), HL
                RET

                endmodule
                endmodule
