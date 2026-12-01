                module ArchiveRun
                module RenderMenu
                ; Документация [архивное меню](../../Docs/StartArchiveMenu.md)
                ; -----------------------------------------
                ; наложение полного списка пунктов на оба экрана и установка нового выбора
                ; In:
                ;   HL - список с байтом числа записей, включая заголовок
                ;   записи и строки доступны, Selected задаёт прежнюю стрелку, действуют договоры ClearSelectionMarker и XorMenuText
                ;   исходные таблицы и шрифт сохранены, paging доступен, десять временных байтов под SP доступны, IRQ и NMI не вмешиваются
                ; Out:
                ;   прежняя стрелка очищена, записаны Selected=1, LastItem и адрес первой записи
                ;   подписи списка изменены XOR в обеих страницах
                ;   HL за последней четырёхбайтовой записью, BC=#00FD, IX у терминатора последней подписи
                ;   Cursor у следующей знакоместной строки, AF от последнего расчёта Cursor, DE от последнего XorMenuText
                ;   в окне страница 7, Visible задаёт бит показа, SP равен входному SP+2
                ; Corrupt:
                ;   HL, DE, BC, AF, IX, SP, R, bitmap подписей и прежней стрелки в страницах 5 и 7
                ;   Menu.Selected, Menu.LastItem, Menu.Records, Menu.Cursor, порт #7FFD, отображение памяти и десять временных байтов CPU-стека
                ; Note:
                ;   повтор с тем же списком удаляет его подписи, заголовок занимает позицию 0
                ;   новая стрелка здесь не рисуется, прежние восемь байтов обнуляются, фон под ними не восстанавливается
                ;   счётчик нуль не проверяется и задаёт 256 итераций, допустимость такого вывода не обеспечивается
                ;   для N записей, S символов и W переносов младшего Cursor полный вызов даёт 128+79*N+3*W+118*S M1
                ;   младшие семь битов R увеличены на число M1, бит 7 сохранён, альтернативные регистры, IY, I, IM и IFF сохранены
                ; -----------------------------------------
                ; очистка прежней стрелки и инициализация положения текста
Entry:          PUSH HL
                CALL @ArchiveRun.ClearSelectionMarker.Entry
                POP HL
                LD A, @ArchiveRunConst.FirstItem
                LD (@ArchiveRunState.Menu.Selected), A
                LD DE, @ArchiveRunConst.MenuTop
                LD (@ArchiveRunState.Menu.Cursor), DE

                ; чтение числа записей и сохранение предельного индекса
                LD A, (HL)
                INC HL
                LD (@ArchiveRunState.Menu.Records), HL
                LD B, A
                DEC A
                LD (@ArchiveRunState.Menu.LastItem), A

                ; чтение указателя подписи, обработчик при рисовании пропускается
NextItem:       PUSH BC
                LD E, (HL)
                INC HL
                LD D, (HL)
                INC HL
                INC HL
                INC HL
                PUSH HL

                ; вывод подписи на первый и второй экраны
                PUSH DE
                PUSH DE
                POP IX
                LD A, #00
                CALL @ArchiveRun.SelectDrawingScreen.Entry
                CALL @ArchiveRun.XorMenuText.Entry
                POP IX
                LD A, #01
                CALL @ArchiveRun.SelectDrawingScreen.Entry
                CALL @ArchiveRun.XorMenuText.Entry

                ; расчёт адреса следующей знакоместной строки
                LD HL, (@ArchiveRunState.Menu.Cursor)
                LD A, L
                ADD A, #20
                LD L, A
                JR NC, @ArchiveRun.RenderMenu.StoreRow                          ; переход, если младший байт не переполнился, сохранить старший адрес

                LD A, H
                ADD A, #08
                LD H, A
StoreRow:       LD (@ArchiveRunState.Menu.Cursor), HL
                POP HL
                POP BC
                DJNZ @ArchiveRun.RenderMenu.NextItem

                RET

                endmodule
                endmodule
