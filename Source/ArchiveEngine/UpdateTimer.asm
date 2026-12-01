                module ArchiveEngine
                module UpdateTimer
                ; Документация [отсчёт времени](../../Docs/ArchiveEngineStartup.md#полный-байтовый-договор-отсчёта)
                ; -----------------------------------------
                ; уменьшение счётчика кадра и оставшегося времени в BCD
                ; In:
                ;   Ticks в диапазоне 1..50, Seconds содержит две десятичные цифры BCD
                ;   доставка IRQ и NMI во время вызова исключена, внешний возврат исправен
                ; Out:
                ;   Ticks уменьшен, при нуле загружается 50 и обрабатывается очередная секунда
                ;   при BCD 00 и окончании периода исполняются DI и HALT
                ;   при Ticks не равном 1 A равен (Ticks - 1) AND #FF, F задаётся OR A
                ;   при ненулевой младшей цифре A содержит её прежнее значение
                ;   HL в этой ветви указывает на Seconds, F задаётся DEC (HL) без Carry
                ;   при заёме A содержит новое Seconds, F задаётся последним OR #09
                ;   при остановке A = 0, F = #54, Ticks = 50, Seconds = 0
                ; Corrupt:
                ;   HL, AF, SP, R, ArchiveEngineTimer.Value.Ticks и Seconds
                ;   IFF только на ветви остановки, DI сбрасывает оба триггера разрешения прерываний
                ; Note:
                ;   DE, BC, HL', DE', BC', AF', IX, IY, I и IM сохраняются
                ;   HL сохраняется во всех ветвях, кроме уменьшения ненулевой младшей цифры
                ;   при возврате IFF сохранён, SP увеличен на два, собственных CALL и PUSH нет
                ;   при остановке IFF сброшен, SP не изменён, RET после HALT не исполняется
                ;   маскируемый IRQ не снимает эту остановку, дальнейший NMI здесь не разобран
                ;   проверок допустимости BCD и Ticks нет, входной Ticks = 0 превращается в #FF
                ;   без IRQ и задержек шины ветви занимают 51, 116, 144 и 120 тактов
                ;   их числа M1 равны 6, 12, 16 и 14, последнее включает первую выборку HALT
                ;   R сохраняет бит 7, младшие семь бит увеличены на число M1 modulo 128
                ; -----------------------------------------
                ; проверка, истёк ли очередной интервал из пятидесяти прерываний
Entry:          LD A, (@ArchiveEngineTimer.Value.Ticks)
                DEC A
                OR A
                JR Z, @ArchiveEngine.UpdateTimer.SecondPassed                   ; переход, если счётчик дошёл до нуля, обработать секунду

                LD (@ArchiveEngineTimer.Value.Ticks), A
                RET

                ; проверка младшей десятичной цифры, для ненулевой заём не нужен
SecondPassed:   LD A, @ArchiveEngineConst.TicksPerSecond
                LD (@ArchiveEngineTimer.Value.Ticks), A
                LD A, (@ArchiveEngineTimer.Value.Seconds)
                AND @ArchiveEngineConst.SecondsOnes
                JR NZ, @ArchiveEngine.UpdateTimer.Decrement                     ; переход, если младшая цифра ненулевая, вычесть единицу

                ; проверка старшей цифры, обе цифры равны нулю перед остановкой
                LD A, (@ArchiveEngineTimer.Value.Seconds)
                AND @ArchiveEngineConst.SecondsTens
                JR Z, @ArchiveEngine.UpdateTimer.StopScene                      ; переход, если обе цифры нулевые, остановить сцену

                ; заём из старшей цифры, младшая после займа равна девяти
                SUB @ArchiveEngineConst.SecondsBorrow
                OR @ArchiveEngineConst.LastDigit
                LD (@ArchiveEngineTimer.Value.Seconds), A
                RET

StopScene:      DI
                HALT
                RET

Decrement:      LD HL, @ArchiveEngineTimer.Value.Seconds
                DEC (HL)
                RET

                endmodule
                endmodule
