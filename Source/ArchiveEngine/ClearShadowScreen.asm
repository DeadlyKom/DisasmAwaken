                module ArchiveEngine
                module ClearShadowScreen
                ; Документация [запуск и цикл ENGINE](../../Docs/ArchiveEngineStartup.md)
                ; Договор [ветви селектора, записи и очистка](../../Docs/ArchiveEngineStartup.md#договор-очистки-экрана)
                ; -----------------------------------------
                ; очистка растра и атрибутов теневого экрана
                ; In:
                ;   операнд SelectPage.Dispatch настроен, теневой экран доступен в странице 7
                ;   AF - A не задаёт параметров, входной F влияет на конечные S/Z/Carry только в ATM-2
                ;   рамка и внешнее слово возврата доступны после переключения, назначение не перекрывает код и стек
                ;   ниже входного SP свободны 4 байта для Pentagon, 6 для Scorpion либо 10 для ATM-2, IRQ/NMI не вмешиваются
                ; Out:
                ;   HL - #DAFF, последний атрибут, DE - #DB00, BC - 0
                ;   AF=#1F20 для Pentagon/Scorpion, ATM-2 возвращает A=#F8 и F=(входной F AND #C1) OR #28
                ;   HL', DE', BC', AF', IX, IY, I, IM и IFF сохранены
                ;   окно #C000 выбрано на страницу 7, растр нулевой, атрибуты равны #07
                ;   ArchiveEnginePages.State.CurrentCode=7, прежняя страница не восстанавливается, хвост #DB00..#FFFF сохранён
                ;   SP после RET равен входному+2, под входным SP остаётся возврат SelectPage #4077
                ; Corrupt:
                ;   HL, DE, BC, AF, R, 6912 байтов экрана страницы 7, ArchiveEnginePages.State.CurrentCode и банковое окно
                ;   временный CPU-стек до 4, 6 либо 10 байтов по выбранному селектору
                ; Note:
                ;   первый атрибут #D800 сначала получает ноль, затем #07, всего выполняются 6913 экранных записей
                ;   вместе с CurrentCode нестековых записей 6914, стековых 4, 6 либо 12 по режиму
                ;   Pentagon даёт 13854 M1 и 145356 базовых тактов, Scorpion 13851 и 145367, ATM-2 13862 и 145465
                ;   R сохраняет бит 7, младшие семь увеличены на общее число M1 по модулю 128
                ; -----------------------------------------
Entry:          LD A, @ArchiveEngineConst.ScreenPage
                CALL @ArchiveEngine.SelectPage.Entry

                ; заполнение растра и первого байта атрибутов одним перекрывающимся переносом
                LD HL, @ArchiveEngineConst.ScreenBitmap
                LD D, H
                LD E, L
                INC DE
                LD (HL), #00
                LD BC, @ArchiveEngineConst.BitmapSize
                LDIR

                ; установка первого атрибута и его размножение до конца экрана
                LD (HL), @ArchiveEngineConst.EmptyAttribute
                LD BC, @ArchiveEngineConst.AttributeTail
                LDIR
                RET

                endmodule
                endmodule
