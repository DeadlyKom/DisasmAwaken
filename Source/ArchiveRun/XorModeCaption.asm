                module ArchiveRun
                module XorModeCaption
                ; Документация [архивное меню](../../Docs/StartArchiveMenu.md)
                ; -----------------------------------------
                ; наложение подписи текущего режима на оба экрана
                ; In:
                ;   Cursor указывает на строку настройки, текущий режим известен
                ;   Current=0..2, исходные подписи и таблица доступны, действуют договоры FindModeCaption, SelectDrawingScreen и XorMenuText
                ;   шесть временных байтов под SP доступны, IRQ и NMI не вмешиваются
                ; Out:
                ;   подпись изменена в обеих страницах и сохранён указатель в записи пункта
                ;   HL равен входному Cursor, BC=#7FFD, AF=#0044, IX указывает на нулевой терминатор подписи
                ;   DE у следующей восьмипиксельной строки последнего глифа, Cursor восстановлен, Current и Visible сохранены
                ;   в окне страница 7, бит показа берётся из Visible, SP равен входному SP+2
                ; Corrupt:
                ;   HL, DE, BC, AF, IX, SP, R, bitmap подписи в страницах 5 и 7, Menu.Cursor и ModeItem.Caption
                ;   порт #7FFD, отображение памяти и шесть временных байтов CPU-стека
                ; Note:
                ;   для n ненулевых символов полный вызов даёт 78+118*n M1, младшие семь битов R увеличены на это число, бит 7 сохранён
                ;   альтернативные регистры, IY, I, IM и IFF сохранены, установка подписи не очищает прежний текст
                ; -----------------------------------------
                ; получение подписи режима и вывод через обе страницы
Entry:          LD A, (@ArchiveRunMenus.Memory.Current)
                CALL @ArchiveRun.FindModeCaption.Entry
                LD A, #00
                CALL @ArchiveRun.SelectDrawingScreen.Entry
                PUSH IX
                CALL @ArchiveRun.XorMenuText.Entry
                POP IX
                LD A, #01
                CALL @ArchiveRun.SelectDrawingScreen.Entry
                CALL @ArchiveRun.XorMenuText.Entry
                RET

                endmodule
                endmodule
