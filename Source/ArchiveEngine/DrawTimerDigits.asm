                module ArchiveEngine
                module DrawTimerDigits
                ; Документация [цифры таймера](../../Docs/ArchiveEngineTimerRaster.md#полный-договор-двух-цифр)
                ; -----------------------------------------
                ; вывод двух цифр BCD в рабочий растр со сохранением прежнего фона
                ; In:
                ;   ArchiveEngineTimer.Value.Seconds содержит две упакованные цифры
                ;   ArchiveTimerRaster.Address.Background задаёт левый байт верхней строки
                ;   ArchiveEngineScene.View.RowBytes задаёт шаг между строками
                ;   ниже входного SP свободны два временных байта, рамка и внешний возврат не пересекаются с назначением и буфером
                ; Out:
                ;   обе колонки наложены по формуле (прежний байт AND маска) OR рисунок
                ;   ArchiveTimerRaster.Buffer содержит 16 пар байтов, прочитанных перед наложением соответствующей строки слева и справа
                ;   HL = (Background + 1 - 16 * RowBytes) AND #FFFF
                ;   DE = ArchiveTimerRaster.Font + 32 * (Seconds AND #0F) + 32
                ;   BC = RowBytes, AF = #0042
                ;   AF' содержит последний правый пиксель и флаги последнего вычитания шага
                ;   IX = ArchiveTimerRaster.Buffer + 33
                ;   SP после RET равен входному+2, под входным SP остаётся адрес возврата второго CALL #4AD4
                ;   Seconds, RowBytes и Background не записываются, страницы не переключаются
                ; Corrupt:
                ;   HL, DE, BC, AF, AF', IX, R, пиксели двух колонок, ArchiveTimerRaster.Buffer и два временных байта CPU-стека
                ; Note:
                ;   HL', DE', BC', IY, I, IM и IFF сохраняются, доставка IRQ исключена
                ;   два CALL используют одну временную пару байтов, первое слово #4AB0 заменяется вторым #4AD4
                ;   выполняются 64 записи пикселей, 32 записи Buffer и четыре байтовые записи двух CALL, всего 100 записей
                ;   фон и стек не пересекают код, шрифт, буфер и входные поля
                ;   каждая цифра занимает 32 байта, ограничение цифр диапазоном 0..9 отсутствует
                ;   цифра #A читает Buffer, значения #B..#F читают следующие данные и код
                ;   при младшей цифре #A конечные правые пиксели остаются прежними
                ;   R сохраняет бит 7, младшие семь бит увеличены на 808 modulo 128
                ;   640 инструкций, 5524 такта без задержек шины и прерываний
                ; -----------------------------------------
                ; расчёт адреса шаблона старшей цифры, каждая цифра занимает 32 байта
Entry:          LD A, (@ArchiveEngineTimer.Value.Seconds)
                AND @ArchiveEngineConst.SecondsTens
                LD E, A
                LD D, #00
                LD HL, @ArchiveTimerRaster.Font
                ADD HL, DE
                ADD HL, DE

                ; наложение старшей цифры и сохранение левой половины фона
                LD DE, (@ArchiveTimerRaster.Address.Background)
                EX DE, HL
                LD A, @ArchiveEngineConst.TimerDigitRows
                LD IX, @ArchiveTimerRaster.Buffer
                CALL @ArchiveEngine.DrawTimerGlyph.Entry

                ; расчёт шаблона младшей цифры и наложение справа от старшей
                LD A, (@ArchiveEngineTimer.Value.Seconds)
                AND @ArchiveEngineConst.SecondsOnes
                SLA A
                SLA A
                SLA A
                SLA A
                LD E, A
                LD D, #00
                LD HL, @ArchiveTimerRaster.Font
                ADD HL, DE
                ADD HL, DE
                LD DE, (@ArchiveTimerRaster.Address.Background)
                INC DE
                EX DE, HL
                LD A, @ArchiveEngineConst.TimerDigitRows
                LD IX, @ArchiveTimerRaster.Buffer + 1
                CALL @ArchiveEngine.DrawTimerGlyph.Entry
                RET

                endmodule
                endmodule
