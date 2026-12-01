                module ArchiveRun
                module CycleMemoryMode
                ; Документация [архивное меню](../../Docs/StartArchiveMenu.md)
                ; -----------------------------------------
                ; переключение режима памяти и обновление подписи на двух экранах
                ; In:
                ;   отображён список Options, код памяти 0..2
                ;   Count=3, на обоих экранах текущая подпись, действуют условия XorModeCaption, IRQ и NMI не вмешиваются
                ;   восемь временных байтов под SP доступны и не пересекаются с данными, кодом и выводимой строкой
                ; Out:
                ;   режим увеличен циклически, указатель подписи и видимые строки обновлены
                ;   Current=(входной Current+1) MOD 3, Cursor и HL равны ModeCaption, ModeItem.Caption указывает на новую подпись
                ;   BC=#7FFD, AF=#0044, IX у нового терминатора, DE у следующей восьмипиксельной строки последнего глифа
                ;   в окне страница 7, Visible сохранён, бит показа берётся из Visible, SP равен входному SP+2
                ; Corrupt:
                ;   HL, DE, BC, AF, IX, SP, R, bitmap старой и новой подписей в страницах 5 и 7
                ;   Memory.Current, Menu.Cursor, ModeItem.Caption, порт #7FFD, отображение памяти и восемь временных байтов CPU-стека
                ; Note:
                ;   Cursor устанавливается в ModeCaption, прежнее входное значение Cursor не восстанавливается
                ;   полный вызов даёт 167+118*(nстар+nнов)+w M1, длины не включают нулевые терминаторы
                ;   w=1 при входном Current=2, иначе w=0, младшие семь битов R увеличены на число M1, бит 7 сохранён
                ;   альтернативные регистры, IY, I, IM, IFF и Count сохранены
                ; -----------------------------------------
                ; стирание прежней подписи режима по её фиксированному адресу
Entry:          LD HL, @ArchiveRunConst.ModeCaption
                LD (@ArchiveRunState.Menu.Cursor), HL
                CALL @ArchiveRun.XorModeCaption.Entry

                ; увеличение режима и проверка замыкания цикла
                LD A, (@ArchiveRunMenus.Memory.Current)
                INC A
                LD HL, @ArchiveRunMenus.Memory.Count
                CP (HL)
                JR NZ, @ArchiveRun.CycleMemoryMode.StoreMode                    ; переход, если новый индекс ещё не равен числу режимов, сохранить его

                XOR A

                ; сохранение и вывод нового режима
StoreMode:      LD (@ArchiveRunMenus.Memory.Current), A
                CALL @ArchiveRun.XorModeCaption.Entry
                RET

                endmodule
                endmodule
