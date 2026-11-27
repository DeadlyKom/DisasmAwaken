                module ArchiveEngine
                module SwitchSceneTail
                ; Документация [восстановление прямоугольника](../../Docs/Scene1PixelPairs.md#восстановление-фона-под-бойцом)
                ; Договор [пересчёт указателя и сохранение AF](../../Docs/Scene1PixelPairs.md#договор-перехода-на-хвост-фона)
                ; -----------------------------------------
                ; перевод указателя копии фона с первой страницы на начало второй
                ; In:
                ;   HL=(#FFF8+c) AND #FFFF, арифметический указатель строки 178, c левая колонка 0..89
                ;   AF' рабочий контекст без входного параметра, RowBytes=92, селектор настроен
                ;   ниже входного SP свободны 4 байта для Pentagon, 6 для Scorpion либо 10 для ATM-2
                ;   код, параметры и внешнее слово возврата не пересекаются с рамкой, IRQ/NMI не вмешиваются
                ; Out:
                ;   HL=#C054+c, DE сохранён, BC=92, AF сохранён целиком
                ;   HL', DE', BC', IX, IY, I, IM и IFF сохранены
                ;   AF'=#5E08 для Pentagon, AF'=#1E0C для Scorpion, ATM-2 задаёт A'=#F1 и флаги по договору селектора
                ;   выбрана логическая страница 14, State.CurrentCode=14, прежняя страница не восстанавливается
                ;   SP после RET равен входному+2, под входным SP остаётся возврат SelectPage #4751
                ; Corrupt:
                ;   HL, BC, AF', R, State.CurrentCode, банковое окно и временный CPU-стек по селектору
                ; Note:
                ;   добавление RowBytes и замена H преобразуют обёрнутый адрес без чтения прежнего источника
                ;   AF сохраняется двумя EX, включая входной номер строки и все флаги, AF' получает результат SelectPage
                ;   для Pentagon выполняются 30 M1 и 217 базовых тактов, для Scorpion 27 и 228, для ATM-2 38 и 326
                ;   R сохраняет бит 7, младшие семь увеличены на число M1 по модулю 128
                ; -----------------------------------------
                ; пересчёт адреса источника и выбор второй страницы фона
Entry:          EX AF, AF'
                LD BC, (@ArchiveEngineScene.View.RowBytes)
                ADD HL, BC
                LD H, HIGH(@ArchiveEngineConst.ScreenBitmap)
                LD A, @ArchiveEngineConst.SceneTailPage
                CALL @ArchiveEngine.SelectPage.Entry
                EX AF, AF'
                RET

                endmodule
                endmodule
