                module ArchiveEngine
                module InitializeTimer
                ; Документация [отсчёт времени](../../Docs/ArchiveEngineStartup.md#таймер)
                ; -----------------------------------------
                ; установка стартовых 99 секунд и первой задержки из 50 IRQ
                ; In:
                ;   параметров в регистрах нет, ArchiveEngineTimer.Value.Seconds и Ticks доступны для записи
                ;   внешнее слово возврата не пересекается с полями таймера, IRQ/NMI не вмешиваются
                ; Out:
                ;   HL, DE и BC сохранены, A=#32, F сохранён целиком
                ;   HL', DE', BC', AF', IX, IY, I, IM и IFF сохранены
                ;   Seconds=#99 в BCD, Ticks=#32, запись Seconds предшествует записи Ticks
                ;   SP после RET равен входному+2, внешнее слово возврата сохранено, RAM стека не записывается
                ; Corrupt:
                ;   AF, изменяется только A, R, ArchiveEngineTimer.Value.Seconds и Ticks
                ; Note:
                ;   #32 означает 50 кадровых IRQ, физическая длительность секунды зависит от их частоты
                ;   нет собственных CALL, PUSH и портовых операций, выполняются ровно две байтовые записи RAM
                ;   без внешних задержек выполняются 5 M1 и 50 базовых тактов, R сохраняет бит 7 и увеличивает младшие семь на 5
                ; -----------------------------------------
Entry:          LD A, @ArchiveEngineConst.StartSeconds
                LD (@ArchiveEngineTimer.Value.Seconds), A
                LD A, @ArchiveEngineConst.TicksPerSecond
                LD (@ArchiveEngineTimer.Value.Ticks), A
                RET

                endmodule
                endmodule
