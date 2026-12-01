                module ArchiveRun
                module ClearSelectionMarker
                ; Документация [архивное меню](../../Docs/StartArchiveMenu.md)
                ; -----------------------------------------
                ; очистка восьми строк стрелки в обеих экранных страницах
                ; In:
                ;   выбранный пункт и видимая страница известны
                ;   действуют договоры FindSelectionMarker, SelectDrawingScreen и ClearMarkerColumn, IRQ и NMI не вмешиваются
                ; Out:
                ;   прежняя стрелка стёрта, в окне выбрана страница 7
                ;   бит показа сохранён из Visible, BC=#7FFD, SP после возврата равен входному SP+2
                ; Corrupt:
                ;   HL, DE, BC, AF, SP, R, по восемь байтов bitmap страниц 5 и 7
                ;   порт #7FFD, отображение памяти и временные слова CPU-стека
                ; -----------------------------------------
                ; получение общего адреса и очистка в первом экране
Entry:          CALL @ArchiveRun.FindSelectionMarker.Entry
                PUSH HL
                LD A, #00
                CALL @ArchiveRun.SelectDrawingScreen.Entry
                CALL @ArchiveRun.ClearMarkerColumn.Entry

                ; выбор второй страницы и восстановление адреса перед продолжением
                LD A, #01
                CALL @ArchiveRun.SelectDrawingScreen.Entry
                POP HL

                ; JP ClearMarkerColumn.Entry, продолжение в ClearMarkerColumn.asm

                endmodule
                endmodule
