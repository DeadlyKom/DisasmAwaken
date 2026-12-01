                module ArchiveRun
                module InvokeSelection
                ; Документация [архивное меню](../../Docs/StartArchiveMenu.md)
                ; -----------------------------------------
                ; передача управления обработчику выбранной записи меню
                ; In:
                ;   индекс и адрес записей текущего меню известны
                ;   исходный главный список либо Options, Selected=1..2, Current=0..2, действуют договоры выбранного обработчика
                ;   возвращающиеся обработчики сохраняют AF', IRQ и NMI не вмешиваются
                ;   шесть собственных временных байтов под SP доступны, с учётом CycleMemoryMode нужны четырнадцать, для ShowOptions и ShowMainMenu восемнадцать
                ; Out:
                ;   при возврате D равен входному, E=3, основной AF сохранён, AF' содержит прежний LastKey и флаги CP 3
                ;   при LastKey=3 обработчик не вызывается
                ;   удержание сохраняет HL, BC и IX, иначе они и побочные эффекты заданы обработчиком, SP после возврата равен входному+2
                ;   перед JP (HL) HL указывает на обработчик, DE равен Records, SP уменьшен на шесть, AF' хранит входной AF
                ; Corrupt:
                ;   HL, DE, BC, AF только в невозвращающемся пути Start, AF', IX, SP, R и шесть собственных временных байтов CPU-стека
                ;   поля меню, bitmap, страницы, порты и дополнительные кадры по договорам ShowOptions, ShowMainMenu, CycleMemoryMode либо LoadStartFile
                ; Note:
                ;   Start заменяет стек и не возвращается к AfterCallback
                ;   после удержания LastKey=3 выполнены 7 M1, до входа обработчика 26, на возвращающемся пути собственные команды дают 30 M1
                ;   к 30 M1 добавляется полный вклад обработчика, младшие семь битов R изменяются по числу M1, бит 7 сохранён
                ;   LastKey здесь не записывается, несколько подтверждений до его записи основным циклом вызывают обработчик несколько раз
                ;   сохранение основного AF требует сохранения AF' обработчиком, ранний путь LastKey=3 не пишет RAM
                ;   Selected не проверяется, два SLA задают смещение 4*(Selected AND #3F), обработчик берётся из слова Records+смещение+2
                ;   альтернативные HL, DE, BC, IY, I, IM и IFF сохраняются исходными возвращающимися обработчиками, путь Start задаётся загрузчиком
                ; -----------------------------------------
                ; проверка удержания клавиши подтверждения
Entry:          LD E, @ArchiveRunConst.ConfirmKeyCode
                EX AF, AF'
                LD A, (@ArchiveRunState.LastKey)
                CP @ArchiveRunConst.ConfirmKeyCode
                JP Z, @ArchiveRun.MoveSelectionUp.FinishKey                     ; переход, если подтверждение уже было в прошлом кадре, не вызывать обработчик

                ; подготовка возврата из косвенно выбранного обработчика
                PUSH DE
                PUSH AF
                LD HL, @ArchiveRun.InvokeSelection.AfterCallback
                PUSH HL

                ; расчёт адреса обработчика в четырёхбайтовой записи
                LD DE, (@ArchiveRunState.Menu.Records)
                LD A, (@ArchiveRunState.Menu.Selected)
                SLA A
                SLA A
                LD L, A
                LD H, #00
                ADD HL, DE
                INC HL
                INC HL
                LD A, (HL)
                INC HL
                LD H, (HL)
                LD L, A
                JP (HL)

                ; восстановление контекста проверки клавиш после обработчика
AfterCallback:  POP AF
                POP DE
                EX AF, AF'
                RET

                endmodule
                endmodule
