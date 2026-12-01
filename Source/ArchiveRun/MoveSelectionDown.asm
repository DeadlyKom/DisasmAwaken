                module ArchiveRun
                module MoveSelectionDown
                ; Документация [архивное меню](../../Docs/StartArchiveMenu.md)
                ; -----------------------------------------
                ; сдвиг выбора к следующему пункту с блокировкой удержания
                ; In:
                ;   последний код клавиши, текущий и последний индексы известны
                ;   при разрешённом ходе действуют договоры ClearSelectionMarker, IRQ и NMI не вмешиваются
                ; Out:
                ;   DE - E, код 2, при допустимом ходе старая стрелка стёрта и индекс увеличен
                ;   основной AF сохраняется
                ;   D сохранён, E=2, SP при любом возврате равен входному SP+2, при успешном ходе страница записи 7 и BC=#7FFD
                ; Corrupt:
                ;   HL, DE только E, BC, AF', SP, R
                ;   при ходе ArchiveRunState.Menu.Selected, bitmap стрелки страниц 5 и 7, порт #7FFD, отображение памяти и временный CPU-стек
                ; Note:
                ;   повторное нажатие и последний пункт завершают вызов без записей состояния, bitmap и порта
                ; -----------------------------------------
                ; проверка повторного нажатия следующего пункта
Entry:          LD E, @ArchiveRunConst.NextKeyCode
                EX AF, AF'
                LD A, (@ArchiveRunState.LastKey)
                CP @ArchiveRunConst.NextKeyCode
                JP Z, @ArchiveRun.MoveSelectionUp.FinishKey                     ; переход, если следующая клавиша ещё удерживается, сохранить выбор

                ; проверка верхней границы индекса
                LD A, (@ArchiveRunState.Menu.Selected)
                LD HL, @ArchiveRunState.Menu.LastItem
                CP (HL)
                JP Z, @ArchiveRun.MoveSelectionUp.FinishKey                     ; переход, если выбран последний пункт, оставить его

                ; стирание прежней стрелки и увеличение индекса
                PUSH DE
                CALL @ArchiveRun.ClearSelectionMarker.Entry
                POP DE
                LD A, (@ArchiveRunState.Menu.Selected)
                INC A
                LD (@ArchiveRunState.Menu.Selected), A
                EX AF, AF'
                RET

                endmodule
                endmodule
