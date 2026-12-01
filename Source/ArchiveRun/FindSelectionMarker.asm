                module ArchiveRun
                module FindSelectionMarker
                ; Документация [архивное меню](../../Docs/StartArchiveMenu.md)
                ; -----------------------------------------
                ; расчёт адреса первого байта стрелки текущего пункта
                ; In:
                ;   индекс выбранного пункта установлен
                ;   доступны слово возврата и два временных байта под SP, IRQ и NMI не вмешиваются
                ; Out:
                ;   HL - адрес растра в окне #C000 для Y=(112+8*Selected) AND #FF и X=105
                ;   DE содержит D=Y и E=105, A=H результата, F от OR #80, флаги H=N=C=0
                ;   BC, альтернативные и индексные регистры, I, IM и IFF сохранены, SP равен входному SP+2
                ; Corrupt:
                ;   HL, DE, AF, SP, R и два временных байта CPU-стека
                ; Note:
                ;   диапазон Selected не проверяется, адрес может выйти из bitmap, состояние меню не записывается
                ;   15 собственных M1 и 22 M1 PixelAddress дают 37, младшие семь битов R увеличены на 37, бит 7 сохранён
                ; -----------------------------------------
                ; расчёт координат строки и перевод адреса в банковое окно
Entry:          LD A, (@ArchiveRunState.Menu.Selected)
                SLA A
                SLA A
                SLA A
                ADD A, @ArchiveRunConst.MarkerBaseY
                LD D, A
                LD E, @ArchiveRunConst.MarkerPixelX
                CALL @ArchiveRun.PixelAddress.Entry
                LD A, H
                OR #80
                LD H, A
                RET

                endmodule
                endmodule
