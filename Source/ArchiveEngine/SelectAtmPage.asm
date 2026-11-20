                module ArchiveEngine
                module SelectAtmPage
                ; Документация [договор ветви ATM-2](../../Docs/ArchiveEnginePaging.md#договор-входа-ветви-atm-2)
                ; -----------------------------------------
                ; переключение верхнего окна ATM-2 через два порта
                ; In:
                ;   AF - A=p, логический код страницы, F произвольный
                ;   SP - слово сохранённого BC, за ним внешний адрес возврата
                ;   вход через JP из SelectPage, обычный CALL не создаёт эту рамку
                ;   ROM TR-DOS 5.04T доступна по договору OutputThroughDos
                ; Out:
                ;   HL, DE - сохранены
                ;   BC - слово, снятое с входной вершины стека
                ;   AF - A=(NOT p) OR #C0
                ;        F=(F0 AND #C5) OR ((NOT p) AND #28) OR #12
                ;   SP - входной SP+4 после POP BC и внешнего RET
                ;   #7FFD получает #18 OR (p AND #07), затем #FFF7 получает A
                ; Corrupt:
                ;   BC, AF, R, SP, отображение банкового окна
                ;   временные шесть байтов ниже входного SP
                ; Note:
                ;   при штатном входе BC восстанавливается из SelectPage
                ;   альтернативные регистры, IX, IY, I, IM и IFF сохраняются
                ; флаг, S/Z/PV/C сохраняются от F0, H/N установлены
                ; флаг, разряды 5/3 берутся из инверсии p до установки битов 6/7
                ;   CurrentCode здесь не записывается, его обновляет SelectPage
                ;   по входному SP-2 остаётся HL, по SP-4 возврат #4FFC
                ;   по входному SP-6 остаётся подложенный адрес ROM #2A53
                ;   слово сохранённого AF повторно используется командой CALL
                ;   без IRQ/NMI выполняются 26 M1 и 212 базовых тактов
                ;   общий пролог SelectPage и аппаратные задержки не включены
                ;   R сохраняет бит 7, младшие семь бит увеличиваются на 26
                ;   восемь байтовых записей стека включают повторное использование
                ;   физическая разводка ATM-2 не проверена моделью портов
                ; -----------------------------------------
                ; запись младшего номера и режима экрана в стандартный порт
Entry:          PUSH HL
                PUSH AF
                AND @ArchiveEngineConst.LowPageMask
                OR @ArchiveEngineConst.ScreenRomBits
                LD BC, @Hardware.PagingPort
                OUT (C), A
                POP AF

                ; инверсия кода страницы и установка двух старших разрядов для ATM-2
                LD BC, @ArchiveEngineConst.AtmWindowPort
                CPL
                SET @ArchiveEngineConst.AtmPortBit6, A
                SET @ArchiveEngineConst.AtmPortBit7, A
                CALL @ArchiveEngine.OutputThroughDos.Entry
                POP HL
                POP BC
                RET

                endmodule
                endmodule
