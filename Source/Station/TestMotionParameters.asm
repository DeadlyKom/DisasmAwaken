                module Station
                module TestMotionParameters
                ; документация [Station](../../Docs/FunctionDetails/Station.md)
                ; подробный разбор [StationCore.md](../../Docs/StationCore.md)
                ; -----------------------------------------
                ; проверка направлений мыши, джойстика и клавиатуры без учёта кнопок
                ; исходная запись 4, файловые смещения #069D..#06B7
                ; In:
                ;   доступны четыре байта направлений мыши в MouseInput.State и четыре накопленных направления в InputFlags.State
                ; Out:
                ;   AF - A побитовое OR восьми входных байтов, F соответствует последнему логическому OR
                ;   Z установлен, если все восемь байтов равны нулю, Carry, HalfCarry и N сброшены
                ;   R получает 19 M1 по модулю 128 с сохранением бита 7 при исходных инструкциях без IRQ
                ; Corrupt:
                ;   AF, R и четыре байта сохранённых HL и DE на CPU-стеке
                ; Note:
                ;   HL, DE, BC, альтернативные и индексные регистры, I и IFF сохраняются, SP восстанавливается
                ;   противоположные направления сохраняются в отдельных байтах, при их одновременном выборе Z сброшен даже без сдвига указателя
                ;   S, биты 5 и 3 и чётность определяются объединённым байтом, состояние ввода сохраняется
                ; -----------------------------------------
Entry:          PUSH HL
                PUSH DE
                ; чтение направлений мыши, в L и H попадают Up и Down, в E и D попадают Right и Left
                LD HL, (MouseInput.State + FMouseInput.Up)
                LD DE, (MouseInput.State + FMouseInput.Right)
                ; объединение направлений мыши, аппаратные счётчики PreviousX и PreviousY в проверку не входят
                LD A, H
                OR L
                OR E
                OR D
                ; чтение накопленных направлений джойстика и клавиатуры, в L и H попадают Right и Left, в E и D попадают Down и Up
                LD HL, (InputFlags.State + FInputFlags.Right)
                LD DE, (InputFlags.State + FInputFlags.Down)
                ; объединение направлений всех устройств, от результата последнего OR зависит признак отсутствия движения
                OR L
                OR H
                OR E
                OR D
                POP DE
                POP HL
                RET

                endmodule
                endmodule
