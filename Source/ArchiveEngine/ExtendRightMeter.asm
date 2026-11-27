                module ArchiveEngine
                module ExtendRightMeter
                ; Документация [экранные индикаторы](../../Docs/ArchiveEngineMeters.md)
                ; Договор [байтовое сравнение и выход правой полосы](../../Docs/ArchiveEngineMeters.md#договор-правой-полосы)
                ; -----------------------------------------
                ; заполнение следующего столбца правой полосы справа налево
                ; In:
                ;   страница 7 выбрана, поля RightTarget, RightShown, RightCursor и RightMask согласованы
                ;   RightMask однобитовая, восемь адресов RightCursor+256*r доступны, r=0..7
                ;   внешнее слово возврата доступно и не пересекается с изменяемыми данными, IRQ/NMI не вмешиваются
                ; Out:
                ;   без роста HL=#4FA8, DE и BC сохранены, A=входной RightShown, F от его CP с RightTarget
                ;   при росте HL=старый RightCursor+#0800 без переноса маски, иначе новый RightCursor=старый-1
                ;   при росте DE сохранён, B=0, C=старая RightMask, A=новая RightMask, F от RLC старой маски
                ;   HL', DE', BC', AF', IX, IY, I, IM и IFF сохранены
                ;   при RightShown < RightTarget счётчик увеличен, восемь пикселей изменены через XOR
                ;   после переноса бита 7 в разряд 0 адрес уменьшен на один
                ;   RightTarget, поля левой полосы и выбранная страница сохранены, SP после RET равен входному+2
                ; Corrupt:
                ;   HL, BC, AF, R, при росте RightShown, RightMask и восемь пикселей, RightCursor только при переносе
                ; Note:
                ;   без роста записей RAM нет, собственных CALL, PUSH, записей стека и операций портов нет
                ;   равенство даёт 4 M1 и 41 такт, превышение 6 и 52, рост без переноса 56 и 424, с переносом 60 и 466
                ;   R сохраняет бит 7, младшие семь увеличены на число M1 по модулю 128
                ;   сравнение беззнаковое, когда RightShown=#FF, увеличение невозможно при любой байтовой цели
                ; -----------------------------------------
                ; сравнение уже показанного размера и целевого значения
Entry:          LD A, (@ArchiveEngineMeters.Value.RightShown)
                LD HL, @ArchiveEngineMeters.Value.RightTarget
                CP (HL)
                RET Z                                                           ; выход, если показанный размер равен целевому

                JR C, @ArchiveEngine.ExtendRightMeter.AddColumn                 ; переход, если показанный размер меньше целевого, добавить столбец

                RET

                ; добавление одного столбца высотой восемь пикселей
AddColumn:      INC A
                LD (@ArchiveEngineMeters.Value.RightShown), A
                LD HL, (@ArchiveEngineMeters.Value.RightCursor)
                LD B, @ArchiveEngineConst.MeterHeight
                LD A, (@ArchiveEngineMeters.Value.RightMask)
                LD C, A
DrawPixel:      LD A, C
                XOR (HL)
                LD (HL), A
                INC H
                DJNZ @ArchiveEngine.ExtendRightMeter.DrawPixel

                ; переход к соседнему биту и проверка окончания текущего байта
                LD A, (@ArchiveEngineMeters.Value.RightMask)
                RLC A
                LD (@ArchiveEngineMeters.Value.RightMask), A
                RET NC                                                          ; выход, если следующий бит остаётся в текущем байте

                LD HL, (@ArchiveEngineMeters.Value.RightCursor)
                DEC HL
                LD (@ArchiveEngineMeters.Value.RightCursor), HL
                RET

                endmodule
                endmodule
