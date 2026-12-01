                module ArchiveRun
                module SelectDrawingScreen
                ; Документация [архивное меню](../../Docs/StartArchiveMenu.md)
                ; -----------------------------------------
                ; выбор экранной страницы для записи без переключения показа
                ; In:
                ;   AF - A, номер страницы вывода 0 или 1, Visible содержит номер видимого экрана
                ;   Visible равен 0 либо 1, paging не заблокирован, код и стек вне переключаемого окна, IRQ и NMI не вмешиваются
                ; Out:
                ;   в окне #C000 выбрана страница 5 или 7, бит показа берётся из Visible
                ;   BC=#7FFD, A=#15 OR (2*входной A) OR (8*Visible), F от логического OR
                ;   HL, DE, альтернативные и индексные регистры, I, IM и IFF сохранены, SP равен входному SP+2
                ; Corrupt:
                ;   BC, AF, R, порт #7FFD и отображение памяти
                ; Note:
                ;   одиннадцать инструкций с префиксами дают 16 M1, младшие семь битов R увеличены на 16, бит 7 сохранён
                ;   собственных записей RAM и CPU-стека нет, Visible не меняется
                ; -----------------------------------------
                ; объединение номера страницы записи и прежнего бита показа
Entry:          SLA A
                OR @ArchiveRunConst.PagingBase
                LD B, A
                LD A, (@ArchiveRunState.Visible)
                SLA A
                SLA A
                SLA A
                OR B
                LD BC, @Hardware.PagingPort
                OUT (C), A
                RET

                endmodule
                endmodule
