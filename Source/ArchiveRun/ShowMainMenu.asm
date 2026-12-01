                module ArchiveRun
                module ShowMainMenu
                ; Документация [архивное меню](../../Docs/StartArchiveMenu.md)
                ; -----------------------------------------
                ; удаление Options и возврат основного списка
                ; In:
                ;   видим список Options
                ;   обе исходные таблицы и ModeItem.Caption подготовлены, действуют условия RenderMenu, IRQ и NMI не вмешиваются
                ;   Current=0..2, ModeItem.Caption соответствует текущему режиму
                ;   двенадцать временных байтов под SP доступны, Visible равен 0 либо 1
                ; Out:
                ;   выведен главный список, выбран Start
                ;   HL за тремя записями главного списка, DE=#D814, BC=#00FD, AF=#2E28, IX у терминатора Options
                ;   Menu.Cursor=#D02E, Selected=1, LastItem=2, Records у главного заголовка, Current и Visible сохранены
                ;   в окне страница 7, бит показа берётся из Visible, SP равен входному SP+2
                ; Corrupt:
                ;   HL, DE, BC, AF, IX, SP, R, bitmap старых и новых подписей и очищаемых стрелок в страницах 5 и 7
                ;   Menu.Selected, Menu.LastItem, Menu.Records, Menu.Cursor, порт #7FFD, отображение памяти и двенадцать временных байтов CPU-стека
                ; Note:
                ;   при исходных подписях полный вызов даёт 4635 M1 для Current=0 и 4753 для Current=1 или 2
                ;   младшие семь битов R увеличены на это число, бит 7 сохранён, альтернативные регистры, IY, I, IM и IFF сохранены
                ; -----------------------------------------
                ; стирание старых подписей через XOR и наложение основного списка
Entry:          LD HL, @ArchiveRunMenus.OptionsCount
                CALL @ArchiveRun.RenderMenu.Entry
                LD HL, @ArchiveRunMenus.MainCount
                CALL @ArchiveRun.RenderMenu.Entry
                RET

                endmodule
                endmodule
