                module ArchiveStart
                module CopyRightStrip
                ; Документация [меню BANK](../../Docs/BankStripArchiveConsumer.md)
                ; -----------------------------------------
                ; зеркальный перенос шести байтов каждой строки правой полосы
                ; In:
                ;   HL - адрес байта ненулевой высоты, далее строки растра
                ;   DE - исходный адрес экрана из заголовка
                ;   таблица обращения битов подготовлена, все байты источника и адреса вывода доступны
                ;   вывод не перекрывает источник, таблицу, код и стек, два временных байта под SP доступны, IRQ и NMI не вмешиваются
                ; Out:
                ;   растр записан справа налево с обращением битов, HL указывает за данные
                ;   DE указывает на следующую строку у правого края
                ;   B=HIGH ArchiveStartMirrorTable.Value, C равен последнему исходному байту растра, A=0
                ;   F от последнего DEC A с Carry начального прибавления 31, AF' от последнего NextStripRow
                ;   альтернативные HL, DE, BC и индексные регистры, I, IM и IFF сохранены, SP равен входному SP+2
                ; Corrupt:
                ;   HL, DE, BC, AF, AF', SP, R, шесть байтов каждой выводимой строки и два временных байта CPU-стека
                ; Note:
                ;   к младшему байту адреса прибавляется 31 без переноса в старший
                ;   нулевая высота не проверяется и задаёт 256 строк, n обозначает фактическое число проходов
                ;   собственный код даёт 7+37*n M1, дополнительно учитывается NextStripRow каждого прохода
                ;   бит 7 R сохранён, младшие семь битов увеличены на полное число M1 по модулю 128
                ; -----------------------------------------
                ; вычисление правого края и подготовка таблицы обращения битов
Entry:          LD A, E
                ADD A, @ArchiveStartConst.RightEdge
                LD E, A
                LD A, (HL)
                INC HL
                LD B, HIGH(@ArchiveStartMirrorTable.Value)

                ; сохранение адреса строки и вывод шести обращённых байтов
CopyRow:        EX AF, AF'
                PUSH DE
                LD C, (HL)
                LD A, (BC)
                LD (DE), A
                INC HL
                DEC DE
                LD C, (HL)
                LD A, (BC)
                LD (DE), A
                INC HL
                DEC DE
                LD C, (HL)
                LD A, (BC)
                LD (DE), A
                INC HL
                DEC DE
                LD C, (HL)
                LD A, (BC)
                LD (DE), A
                INC HL
                DEC DE
                LD C, (HL)
                LD A, (BC)
                LD (DE), A
                INC HL
                DEC DE
                LD C, (HL)
                LD A, (BC)
                LD (DE), A
                INC HL
                DEC DE

                ; переход к следующей строке и проверка оставшейся высоты
                POP DE
                CALL @ArchiveStart.NextStripRow.Entry
                EX AF, AF'
                DEC A
                JR NZ, @ArchiveStart.CopyRightStrip.CopyRow                     ; переход, если остались строки правой полосы

                RET

                endmodule
                endmodule
