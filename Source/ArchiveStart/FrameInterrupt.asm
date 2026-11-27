                module ArchiveStart
                module FrameInterrupt
                ; Документация [меню BANK](../../Docs/BankStripArchiveConsumer.md)
                ; Договор [регистры и счётчик R](../../Docs/BankStripArchiveConsumer.md#счётчик-r-внешнего-isr)
                ; -----------------------------------------
                ; кадровое прерывание с временным стеком и сохранением страницы
                ; In:
                ;   SP содержит аппаратный адрес возврата, режим IM2 активен
                ;   селектор и кадровые маршруты подготовлены, повторный вход и вложенные IRQ/NMI исключены
                ; Out:
                ;   на обычном пути HL, DE, BC, AF, HL', DE', BC', AF', IX и IY восстановлены
                ;   I и IM сохранены, IFF = 1, код текущей страницы прежний
                ;   SP равен входному плюс два, адрес возврата взят с исходного стека
                ;   при Enter IRQ не возвращается, #6172 загружает ENGINE
                ; Corrupt:
                ;   R, IFF, состояние экрана и меню, временный стек и операнд RestoreStack
                ; Note:
                ;   сохранённый SP лежит в изменяемом операнде RestoreStack, временный стек растёт вниз от #67A4
                ;   в двух проверенных профилях нижний адрес обращения к стеку равен #678A
                ;   R сохраняет бит 7, младшие семь бит увеличены на число M1 по модулю 128
                ;   число M1 зависит от текущего слоя, полос, маршрутов и условных путей
                ;   аппаратное принятие IRQ и переход по вектору до Entry в эту величину не включены
                ; -----------------------------------------
                ; сохранение адреса прерванного стека и обоих наборов регистров
Entry:          EI
                LD (@ArchiveStart.FrameInterrupt.RestoreStack + 1), SP
                LD SP, @ArchiveStart.FrameInterrupt.Entry
                PUSH IX
                PUSH HL
                PUSH DE
                PUSH BC
                PUSH AF
                EXX
                EX AF, AF'
                PUSH HL
                PUSH DE
                PUSH BC
                PUSH AF

                ; сохранение кода страницы и выполнение кадровой работы
                LD A, (@ArchiveStartData.Page.CurrentCode)
                LD (@ArchiveStartData.Page.IrqSavedCode), A
                CALL @ArchiveStart.HandleBankFrame.Entry
                LD A, (@ArchiveStartData.Page.IrqSavedCode)
                CALL @ArchiveStart.SelectPage.Dispatch

                ; восстановление регистров и прежнего стека
                POP AF
                POP BC
                POP DE
                POP HL
                EX AF, AF'
                EXX
                POP AF
                POP BC
                POP DE
                POP HL
                POP IX
RestoreStack:   LD SP, #0000
                RET

                endmodule
                endmodule
