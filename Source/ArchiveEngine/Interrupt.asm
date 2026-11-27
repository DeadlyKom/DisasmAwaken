                module ArchiveEngine
                module Interrupt
                ; Документация [кадровое прерывание и стек](../../Docs/ArchiveEngineStartup.md#прерывание)
                ; Договор [точный возврат и остановка](../../Docs/ArchiveEngineStartup.md#точный-возврат-и-остановка-isr)
                ; -----------------------------------------
                ; обновление экранных индикаторов, таймера и клавиш по кадровому IRQ
                ; In:
                ;   SP указывает на сохранённый процессором адрес возврата, селектор страниц настроен
                ;   локальная рамка свободна, повторный вход и вложенные IRQ/NMI исключены
                ; Out:
                ;   обычный путь восстанавливает HL, DE, BC, AF, HL', DE', BC', AF', IX и IY
                ;   I и IM сохранены, IFF = 1, страница восстановлена по прежнему логическому коду
                ;   SP после обычного RET равен входному плюс два, адрес возврата взят с прежнего стека
                ;   при остановке таймера обычного возврата нет, IFF = 0 и SP = #462B
                ; Corrupt:
                ;   R, IFF, состояние сцены, временный стек и операнд RestoreStack
                ; Note:
                ;   адрес стека хранится в изменяемом операнде RestoreStack, служебный стек растёт от Entry вниз
                ;   при истечении времени UpdateTimer выполняет DI и HALT внутри обработчика
                ;   на остановке пары регистров не восстановлены, по #462B остаётся возврат UpdateTimer к #4659
                ;   R сохраняет бит 7, младшие семь бит увеличены на число M1 по модулю 128
                ;   аппаратное принятие IRQ и JP по вектору до Entry в это число не входят
                ; -----------------------------------------
                ; сохранение стека прерванного кода и переход на локальный стек обработчика
Entry:          EI
                LD (@ArchiveEngine.Interrupt.RestoreStack + 1), SP
                LD SP, @ArchiveEngine.Interrupt.Entry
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

                ; обновление индикаторов и таймера, затем накопление новых нажатий
                CALL @ArchiveEngine.UpdateMeters.Entry
                CALL @ArchiveEngine.UpdateTimer.Entry
                CALL @ArchiveEngine.CollectCombatInput.Entry

                ; восстановление наборов регистров и стека прерванной сцены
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
