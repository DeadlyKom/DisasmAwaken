                module ArchiveEngine
                module SelectScorpionPage
                ; Документация [договор ветви Scorpion](../../Docs/ArchiveEnginePaging.md#договор-входа-ветви-scorpion)
                ; -----------------------------------------
                ; запись дополнительного разряда страницы Scorpion перед основным портом
                ; In:
                ;   AF - A=p, логический код страницы, F произвольный
                ;   SP - слово сохранённого BC, за ним внешний адрес возврата
                ;   вход через JP из SelectPage, обычный CALL не создаёт эту рамку
                ; Out:
                ;   HL, DE - сохранены
                ;   BC - слово, снятое с входной вершины стека
                ;   AF - A=#18 OR (p AND #07), F=#08 либо #0C по чётности A
                ;   SP - входной SP+4 после POP BC и внешнего RET
                ;   #1FFD получает (p AND #08) << 1, затем #7FFD получает A
                ; Corrupt:
                ;   BC, AF, R, SP, отображение банкового окна
                ;   временные два байта ниже входного SP
                ; Note:
                ;   при штатном входе BC восстанавливается из SelectPage
                ;   альтернативные регистры, IX, IY, I, IM и IFF сохраняются
                ; флаг, S/Z/H/N/C сброшены, PV задаёт чётность выходного A
                ; флаг, разряд 3 установлен, разряд 5 сброшен
                ;   по входному SP-2 остаётся сохранённый входной AF
                ;   CurrentCode здесь не записывается, его обновляет SelectPage
                ;   без IRQ/NMI выполняются 15 M1 и 114 базовых тактов
                ;   общий пролог SelectPage и аппаратные задержки не включены
                ;   R сохраняет бит 7, младшие семь бит увеличиваются на 15
                ;   PUSH AF выполняет две байтовые записи стека
                ;   стек и исполняемый код должны оставаться доступны после обоих OUT
                ;   физическая разводка Scorpion не проверена моделью портов
                ; -----------------------------------------
                ; запись дополнительного разряда с сохранением исходного кода
Entry:          PUSH AF
                AND @ArchiveEngineConst.ExtendedPage
                SLA A
                LD BC, @ArchiveEngineConst.ScorpionPort
                OUT (C), A
                POP AF

                ; выбор младших трёх разрядов и режима показа через #7FFD
                AND @ArchiveEngineConst.LowPageMask
                LD BC, @Hardware.PagingPort
                OR @ArchiveEngineConst.ScreenRomBits
                OUT (C), A
                POP BC
                RET

                endmodule
                endmodule
