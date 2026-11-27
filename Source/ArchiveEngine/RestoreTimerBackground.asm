                module ArchiveEngine
                module RestoreTimerBackground
                ; Документация [полный договор возврата двух колонок](../../Docs/ArchiveEngineTimerRaster.md#полный-договор-восстановления-фона)
                ; -----------------------------------------
                ; восстановление обеих колонок фона, сохранённых перед наложением цифр
                ; исходная внекаталожная запись ENGINE, адреса #4B0B..#4B27
                ; In:
                ;   HL, DE, BC и A не задают параметров, Carry входного F сохраняется в конечном F
                ;   HL', DE', BC' сохраняемый контекст, AF' рабочий контекст без входного параметра
                ;   IX и IY сохраняемый контекст, Background содержит прежний адрес цифр, Buffer содержит 16 пар байтов
                ;   RowBytes и Background сохранны, все 32 байта назначения доступны для записи
                ;   назначение не перекрывает Buffer, код, RowBytes, Background и внешний возврат на CPU-стеке, IRQ/NMI не вмешиваются
                ; Out:
                ;   HL=(Background-16*RowBytes) AND FFFF, DE=#4C88 за буфером, BC=RowBytes
                ;   AF, A=0, F=#42 OR входной Carry, HL', DE', BC' сохранены
                ;   AF', A' последний байт Buffer по #4C87, F' от последнего SBC HL,BC без входного займа
                ;   IX, IY, I, IM и IFF сохранены, SP после RET равен входному+2
                ;   каждая строка получает Buffer[2*i] и Buffer[2*i+1] по адресам Background-i*RowBytes и следующему байту
                ; Corrupt:
                ;   HL, DE, BC, AF, AF', R, 32 записи пикселей в порядке строк и двух колонок
                ; Note:
                ;   всегда выполняются 16 строк, прежний входной A заменяется константой до начала цикла
                ;   RowBytes читается заново после каждой пары, договор исключает его изменение восстанавливаемыми байтами
                ;   при RowBytes=0 все пары пишутся в одно знакоместо, окончательно остаётся последняя пара Buffer
                ;   R сохраняет бит 7, младшие семь бит увеличиваются на 276 modulo 128, время равно 1878 тактам без задержек шины
                ;   собственных PUSH и CALL нет, внешний возврат читается только конечным RET
                ; -----------------------------------------
Entry:          LD HL, (@ArchiveTimerRaster.Address.Background)
                LD DE, @ArchiveTimerRaster.Buffer
                LD A, @ArchiveEngineConst.TimerDigitRows

                ; возврат двух байтов фона и переход к следующей строке цифр
RestoreRow:     EX AF, AF'
                LD A, (DE)
                LD (HL), A
                INC HL
                INC DE
                LD A, (DE)
                LD (HL), A
                DEC HL
                INC DE
                LD BC, (@ArchiveEngineScene.View.RowBytes)
                OR A
                SBC HL, BC
                EX AF, AF'
                DEC A
                JR NZ, @ArchiveEngine.RestoreTimerBackground.RestoreRow         ; переход, если остались строки фона цифр

                RET

                ; -----------------------------------------
                endmodule
                endmodule
