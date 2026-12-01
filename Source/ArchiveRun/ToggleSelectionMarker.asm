                module ArchiveRun
                module ToggleSelectionMarker
                ; Документация [архивное меню](../../Docs/StartArchiveMenu.md)
                ; -----------------------------------------
                ; обратимое наложение стрелки в обеих экранных страницах
                ; In:
                ;   индекс выбранного пункта и видимая страница известны
                ;   действуют договоры FindSelectionMarker, SelectDrawingScreen и XorMarkerColumn, IRQ и NMI не вмешиваются
                ;   восемь строк выбранного пункта находятся в bitmap, четыре временных байта под SP доступны
                ; Out:
                ;   восемь байтов стрелки изменены XOR в обоих экранах, в окне страница 7
                ;   HL указывает на восемь строк ниже первого байта, DE=ArchiveRunImages.MarkerGlyph+8, BC=#00FD
                ;   AF от последнего XorMarkerColumn, бит показа берётся из Visible, SP равен входному SP+2
                ; Corrupt:
                ;   HL, DE, BC, AF, SP, R, по восемь байтов bitmap страниц 5 и 7
                ;   порт #7FFD, отображение памяти и четыре временных байта CPU-стека
                ; Note:
                ;   восемь собственных M1 и помощники дают 179 M1, младшие семь битов R увеличены на 179, бит 7 сохранён
                ;   альтернативные и индексные регистры, I, IM, IFF, Selected и Visible сохранены
                ; -----------------------------------------
                ; вычисление общего адреса и наложение стрелки в первом экране
Entry:          CALL @ArchiveRun.FindSelectionMarker.Entry
                PUSH HL
                LD A, #00
                CALL @ArchiveRun.SelectDrawingScreen.Entry
                CALL @ArchiveRun.XorMarkerColumn.Entry

                ; выбор второго экрана и восстановление исходного адреса
                LD A, #01
                CALL @ArchiveRun.SelectDrawingScreen.Entry
                POP HL

                ; JP XorMarkerColumn.Entry, продолжение в XorMarkerColumn.asm

                endmodule
                endmodule
