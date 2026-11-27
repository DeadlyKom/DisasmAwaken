                module Station
                module MergeActionInputs
                ; Документация [Station](../../Docs/FunctionDetails/Station.md)
                ; Подробный разбор [объединение входов и чтение бита контура](../../Docs/InterfaceInput.md)
                ; -----------------------------------------
                ; Объединение четырёх входных байтов с удвоением первой пары по модулю 256
                ; исходная запись 4, файловые смещения #3C43..#3C58
                ; In:
                ;   InputFlags.State.Action2 и MouseInput.State.Action2 доступны для чтения
                ;   InputFlags.State.Action1 и MouseInput.State.Action1 доступны для чтения
                ; Out:
                ;   HL, DE и BC сохранены, A=(((InputFlags.State.Action2 OR MouseInput.State.Action2)<<1) OR InputFlags.State.Action1 OR MouseInput.State.Action1) AND #FF
                ;   F соответствует OR A, Carry=0, H=0, N=0, Z=1 ровно при нулевом объединённом коде
                ; Corrupt:
                ;   AF, R и два байта сохранённого BC на CPU-стеке
                ; Note:
                ;   альтернативные и индексные регистры, I и IFF сохраняются, SP восстанавливается
                ;   состояние входных байтов не очищается, старший бит первой объединённой пары отбрасывается
                ;   при флагах 0/1 Action2 формирует бит 1 результата, Action1 бит 0
                ;   полная байтовая формула действует и для остальных значений, проверки диапазона нет
                ; -----------------------------------------
                ; сохранение BC, временные B и C используются для объединения четырёх байтов
Entry:          PUSH BC
                ; чтение Action2 клавиатуры, джойстика и мыши для формирования бита 1
                LD A, (@InputFlags.State + FInputFlags.Action2)
                LD C, A
                LD A, (@MouseInput.State + FMouseInput.Action2)
                OR C
                ; расчёт удвоенного OR первой пары, старший разряд теряется
                ADD A, A
                LD C, A
                ; чтение Action1 клавиатуры, джойстика и мыши для формирования бита 0
                LD A, (@InputFlags.State + FInputFlags.Action1)
                LD B, A
                LD A, (@MouseInput.State + FMouseInput.Action1)
                OR B
                ; объединение прямой пары со сдвинутой, итоговые флаги относятся к этому OR
                OR C
                POP BC
                RET

                endmodule
                endmodule
