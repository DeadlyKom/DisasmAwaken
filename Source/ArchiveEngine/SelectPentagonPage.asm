                module ArchiveEngine
                module SelectPentagonPage
                ; Документация [договор ветви Pentagon](../../Docs/ArchiveEnginePaging.md#договор-входа-ветви-pentagon)
                ; -----------------------------------------
                ; преобразование логического кода страницы в значение порта Pentagon
                ; In:
                ;   AF - A=p, логический код страницы, F произвольный
                ;   SP - слово сохранённого BC, за ним внешний адрес возврата
                ;   вход через JP из SelectPage, обычный CALL не создаёт эту рамку
                ; Out:
                ;   HL, DE - сохранены
                ;   BC - слово, снятое с входной вершины стека
                ;   AF - A=#18 OR (p AND #07) OR ((p AND #08) << 3)
                ;        F=#08 либо #0C по чётности выходного A
                ;   SP - входной SP+4 после POP BC и внешнего RET
                ;   #7FFD получает выходной A, бит теневого экрана установлен
                ; Corrupt:
                ;   BC, AF, R, SP, отображение банкового окна
                ; Note:
                ;   при штатном входе BC восстанавливается из SelectPage
                ;   альтернативные регистры, IX, IY, I, IM и IFF сохраняются
                ; флаг, S/Z/H/N/C сброшены, PV задаёт чётность выходного A
                ; флаг, разряд 3 установлен, разряд 5 сброшен
                ;   CurrentCode здесь не записывается, его обновляет SelectPage
                ;   ветвь не записывает RAM и не углубляет входную рамку стека
                ;   без IRQ/NMI выполняются 18 M1 и 103 базовых такта
                ;   общий пролог SelectPage и аппаратные задержки не включены
                ;   R сохраняет бит 7, младшие семь бит увеличиваются на 18
                ;   стек и исполняемый код должны оставаться доступны после OUT
                ; -----------------------------------------
                ; перенос четвёртого разряда кода в разряд 6 порта #7FFD
Entry:          LD C, A
                AND @ArchiveEngineConst.ExtendedPage
                SLA A
                SLA A
                SLA A
                LD B, A

                ; объединение номера страницы и режима показа
                LD A, C
                AND @ArchiveEngineConst.LowPageMask
                OR B
                LD BC, @Hardware.PagingPort
                OR @ArchiveEngineConst.ScreenRomBits
                OUT (C), A
                POP BC
                RET

                endmodule
                endmodule
