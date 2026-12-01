                module ArchiveEngine
                module MoveSecondApartRight
                ; Документация [кадры и действия](../../Docs/ArchiveEngineAnimation.md)
                ; -----------------------------------------
                ; разведение бойцов, смещение второго на один столбец
                ; In:
                ;   BC - B, сохранённый X второго бойца
                ; Out:
                ;   A=(входной B+1) AND FF, ArchiveFighters.Second.PositionX получает A
                ;   F от INC A, Carry сохраняет входное значение
                ; Corrupt:
                ;   AF, R, ArchiveFighters.Second.PositionX
                ; Note:
                ;   четыре инструкции дают четыре M1, младшие семь битов R увеличены на 4, бит 7 сохранён
                ;   собственных записей CPU-стека нет, RET снимает входной адрес возврата
                ; -----------------------------------------
Entry:          LD A, B
                INC A
                LD (@ArchiveFighters.Second.PositionX), A
                RET

                endmodule
                endmodule
