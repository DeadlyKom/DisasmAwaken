                module ArchiveRun
                module FindModeCaption
                ; Документация [архивное меню](../../Docs/StartArchiveMenu.md)
                ; -----------------------------------------
                ; поиск адреса подписи режима по двухбайтовой таблице
                ; In:
                ;   AF - A, номер режима 0..2
                ;   исходная таблица и ModeItem.Caption доступны, IRQ и NMI не вмешиваются
                ; Out:
                ;   DE и IX - адрес подписи, это же слово записано в ModeItem.Caption
                ;   HL у старшего байта выбранного указателя, A равен удвоенному входному номеру, BC сохранён
                ;   F сохраняет S/Z/PV от ADD A, A, остальные биты заданы последующим ADD HL, DE
                ; Corrupt:
                ;   HL, DE, AF, IX, R, ArchiveRunMenus.ModeItem.Caption
                ; Note:
                ;   двенадцать инструкций дают пятнадцать M1 с префиксами, младшие семь битов R увеличены на 15, бит 7 сохранён
                ;   альтернативные регистры, IY, I, IM и IFF сохранены, SP равен входному SP+2, собственных записей стека нет
                ; -----------------------------------------
                ; расчёт индекса слова и сохранение адреса в записи меню
Entry:          ADD A, A
                LD E, A
                LD D, #00
                LD HL, @ArchiveRunMenus.PentagonText
                ADD HL, DE
                LD E, (HL)
                INC HL
                LD D, (HL)
                LD IXH, D
                LD IXL, E
                LD (@ArchiveRunMenus.ModeItem.Caption), DE
                RET

                endmodule
                endmodule
