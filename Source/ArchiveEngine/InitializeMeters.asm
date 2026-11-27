                module ArchiveEngine
                module InitializeMeters
                ; Документация [экранные индикаторы](../../Docs/ArchiveEngineMeters.md)
                ; Договор [регистры, записи и рамка инициализации](../../Docs/ArchiveEngineMeters.md#полный-договор-инициализации)
                ; -----------------------------------------
                ; настройка целей заполнения и вывод исходных рамок индикаторов
                ; In:
                ;   селектор страниц настроен, экран страницы 7 доступен
                ;   исходные растры доступны, рамка и внешний возврат сохраняют доступность после переключения страницы
                ;   ниже входного SP свободны 6 байтов для Pentagon/Scorpion либо 10 для ATM-2, IRQ/NMI не вмешиваются
                ; Out:
                ;   HL=#4FA7, DE=#C171, BC=0, AF=#0110
                ;   HL', DE', BC', AF', IX, IY, I, IM и IFF сохранены
                ;   обе цели равны 120, два диапазона атрибутов равны #14
                ;   экранные полосы содержат исходные рамки и надпись, выбрана страница 7
                ;   ArchiveEnginePages.State.CurrentCode=7, прежняя страница не восстанавливается
                ;   SP после RET равен входному+2, под входным SP остаётся возврат второго CopyMeterBitmap #4CC5
                ; Corrupt:
                ;   HL, DE, BC, AF, R, LeftTarget и RightTarget, 30 атрибутов и 300 байтов bitmap страницы 7
                ;   ArchiveEnginePages.State.CurrentCode, банковое окно и временный CPU-стек до 6 либо 10 байтов
                ; Note:
                ;   LeftShown, RightShown, LeftCursor, RightCursor, LeftMask и RightMask не инициализируются и сохраняются
                ;   выполняются 333 нестековые записи, для Pentagon ещё 128 временных стековых записей, всего 461
                ;   Pentagon даёт 957 M1 и 9484 базовых такта, R сохраняет бит 7 и увеличивает младшие семь по M1
                ; -----------------------------------------
                ; установка предела заполнения обеих полос
Entry:          LD A, @ArchiveEngineConst.MeterFull
                LD (@ArchiveEngineMeters.Value.LeftTarget), A
                LD (@ArchiveEngineMeters.Value.RightTarget), A
                LD A, @ArchiveEngineConst.ScreenPage
                CALL @ArchiveEngine.SelectPage.Entry

                ; заполнение атрибутов левого и правого индикаторов
                LD HL, @ArchiveEngineConst.MeterAttrLeft
                LD D, H
                LD E, L
                INC DE
                LD BC, @ArchiveEngineConst.MeterTail
                LD (HL), @ArchiveEngineConst.MeterAttribute
                LDIR
                LD HL, @ArchiveEngineConst.MeterAttrRight
                LD D, H
                LD E, L
                INC DE
                LD BC, @ArchiveEngineConst.MeterTail
                LD (HL), @ArchiveEngineConst.MeterAttribute
                LDIR

                ; перенос исходных растров на теневой экран
                LD HL, @ArchiveEngineMeterImages.Left
                LD DE, @ArchiveEngineConst.MeterLeftTop
                CALL @ArchiveEngine.CopyMeterBitmap.Entry
                LD HL, @ArchiveEngineMeterImages.Right
                LD DE, @ArchiveEngineConst.MeterRightTop
                CALL @ArchiveEngine.CopyMeterBitmap.Entry
                RET

                endmodule
                endmodule
