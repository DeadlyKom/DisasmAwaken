                module ArchiveRun
                module SetVisibleScreen
                ; Документация [архивное меню](../../Docs/StartArchiveMenu.md)
                ; -----------------------------------------
                ; выбор видимого экрана и той же страницы для доступа через #C000
                ; In:
                ;   AF - A, номер экрана 0 или 1
                ;   paging не заблокирован, код и слово возврата вне окна #C000, IRQ и NMI не вмешиваются
                ; Out:
                ;   Visible хранит номер, порт #7FFD получает #15 для 0 или #1F для 1
                ;   BC=#7FFD, A равен выведенному коду, F от последнего OR, флаги H=N=C=0
                ;   HL, DE, альтернативные и индексные регистры, I, IM и IFF сохранены, SP равен входному SP+2
                ; Corrupt:
                ;   BC, AF, R, Visible, порт #7FFD и отображение памяти
                ; Note:
                ;   десять инструкций с префиксами дают 14 M1, младшие семь битов R увеличены на 14, бит 7 сохранён
                ;   единственная собственная запись RAM меняет Visible, временных записей CPU-стека нет
                ; -----------------------------------------
                ; сохранение номера и расчёт отдельных битов страницы и видимого экрана
Entry:          LD (@ArchiveRunState.Visible), A
                SLA A
                LD B, A
                SLA A
                SLA A
                OR B
                OR @ArchiveRunConst.PagingBase
                LD BC, @Hardware.PagingPort
                OUT (C), A
                RET

                endmodule
                endmodule
