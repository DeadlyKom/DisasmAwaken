                module ArchiveStart
                module SelectScorpionPage
                ; Документация [меню BANK](../../Docs/BankStripArchiveConsumer.md)
                ; -----------------------------------------
                ; переключение страницы Scorpion двумя записями портов
                ; In:
                ;   AF - A, логический код 0..255, Visible равен 0 либо 1, CurrentCode доступен для записи
                ; Out:
                ;   HL, DE сохранены, BC=#7FFD
                ;   AF - A=(входной A AND 7) OR (Visible<<3) OR #10, F задаётся последним OR B
                ;   Sign, Zero, Carry, Half Carry и N сброшены, P/V показывает чётность результата
                ;   HL', DE', BC', AF', IX, IY, I и IFF сохранены, SP обычного возврата равен входному SP+2
                ;   CurrentCode содержит полный входной A, #1FFD получает (входной A AND 8)<<1, затем #7FFD получает итоговое A
                ; Corrupt:
                ;   BC, AF, R, CurrentCode, порты #1FFD и #7FFD и отображение страниц, два временных байта ниже входного SP
                ; Note:
                ;   биты 7..4 входного кода сохраняются в CurrentCode, но не входят в формирование портов
                ;   PUSH AF сохраняет входной код для второго порта, POP оставляет исходные F и A в двух байтах RAM
                ;   входное слово возврата не переписывается, собственное исполнение занимает 24 M1 без IRQ
                ;   портовая последовательность не доказывает физическую схему отображения расширенной памяти Scorpion
                ; -----------------------------------------
                ; сохранение кода и запись дополнительного разряда страницы
Entry:          LD (@ArchiveStartData.Page.CurrentCode), A
                PUSH AF
                AND #08
                SLA A
                LD BC, @ArchiveEngineConst.ScorpionPort
                OUT (C), A
                POP AF

                ; объединение младшего номера страницы с битом показа
                AND #07
                LD B, A
                LD A, (@ArchiveStartData.Page.Visible)
                SLA A
                SLA A
                SLA A
                OR @ArchiveStartConst.BaseRomBit
                OR B
                LD BC, @Hardware.PagingPort
                OUT (C), A
                RET

                endmodule
                endmodule
