                module ArchiveEngine
                module MoveFirstApartLeft
                ; Документация [кадры и действия](../../Docs/ArchiveEngineAnimation.md)
                ; -----------------------------------------
                ; разведение бойцов, смещение первого на один столбец
                ; In:
                ;   BC - C, сохранённый X первого бойца
                ; Out:
                ;   A=(входной C-1) AND FF, ArchiveFighters.First.PositionX получает A
                ;   F от DEC A, Carry сохраняет входное значение
                ; Corrupt:
                ;   AF, R, ArchiveFighters.First.PositionX
                ; Note:
                ;   четыре инструкции дают четыре M1, младшие семь битов R увеличены на 4, бит 7 сохранён
                ;   собственных записей CPU-стека нет, RET снимает входной адрес возврата
                ; -----------------------------------------
Entry:          LD A, C
                DEC A
                LD (@ArchiveFighters.First.PositionX), A
                RET

                endmodule
                endmodule
