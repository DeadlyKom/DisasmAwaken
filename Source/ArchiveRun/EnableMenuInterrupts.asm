                module ArchiveRun
                module EnableMenuInterrupts
                ; Документация [архивное меню](../../Docs/StartArchiveMenu.md)
                ; -----------------------------------------
                ; заполнение таблицы IM2 и подключение кадрового обработчика меню
                ; In:
                ;   прерывания ещё запрещены после входа RUN
                ;   таблица #5E00..#5F00 и переходник #5F5F..#5F61 доступны, слово возврата не пересекается с ними и кодом
                ;   состояние MenuInterrupt подготовлено, NMI и посторонние писатели не вмешиваются
                ; Out:
                ;   I=#5E, IM 2, прерывания разрешены после RET
                ;   таблица #5E00..#5F00 ведёт на #5F5F, там записан JP MenuInterrupt
                ;   HL=MenuInterrupt.Entry, DE=#5F01, BC=0, A=#5E, F от последнего LDIR с исходным входным A
                ;   альтернативные и индексные регистры и страницы сохранены, SP равен входному SP+2
                ; Corrupt:
                ;   HL, DE, BC, AF, R, I, IM, IFF, 257 байтов векторной таблицы и три байта переходника
                ; Note:
                ;   до возврата выполнены 529 M1, младшие семь битов R увеличены на 529, бит 7 сохранён
                ;   S, Z и Carry сохраняются, H, N и PV сброшены, биты 5 и 3 F получены из суммы входного A+#5F
                ;   бит 5 F получает бит 1 суммы, бит 3 F получает бит 3, итоговый A=#5E не определяет эти флаги
                ;   временных записей CPU-стека нет, EI запрещает принятие IRQ до завершения следующего RET
                ;   после RET ожидающее IRQ уже может быть принято, дальнейшие изменения задаёт MenuInterrupt
                ; -----------------------------------------
                ; заполнение 257 байтов одинаковым значением для всех значений шины
Entry:          LD HL, @ArchiveRunConst.VectorBase
                LD D, H
                LD E, L
                INC DE
                LD (HL), @ArchiveRunConst.VectorFill
                LD BC, @ArchiveRunConst.VectorTail
                LDIR

                ; запись переходника и включение нового режима IRQ
                LD A, #C3
                LD (@ArchiveRunConst.VectorJump), A
                LD HL, @ArchiveRun.MenuInterrupt.Entry
                LD (@ArchiveRunConst.VectorOperand), HL
                LD A, @ArchiveRunConst.VectorPage
                LD I, A
                IM 2
                EI
                RET

                endmodule
                endmodule
