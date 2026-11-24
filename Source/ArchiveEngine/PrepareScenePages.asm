                module ArchiveEngine
                module PrepareScenePages
                ; Документация [разделение фона](../../Docs/Scene1PixelPairs.md#код-во-внекаталожных-секторах)
                ; Проверка [регистры, SP и R полного копирования](../../Docs/Scene1PixelPairs.md#системный-контракт-подготовки-страниц)
                ; -----------------------------------------
                ; настройка окна и копирование исходного фона в две страницы
                ; In:
                ;   scene1po загружен по #7700, селектор страниц настроен
                ;   RowBytes=92, SourceWidth=90, действуют договоры SelectPage и выбранной аппаратной ветви
                ;   источник и рабочие страницы доступны, CPU-стек не перекрывает код, запись сцены и переносимые данные
                ;   IRQ, NMI и повторный вход не вмешиваются в копирование
                ; Out:
                ;   HL - #C050, DE - #C9AC, BC - #0000
                ;   AF - A=#5E для Pentagon, #1E для Scorpion, #F1 для ATM-2
                ;   при q=(A+v) AND #FF байт F равен (q AND #08) OR ((q AND #02) SHL 4) OR c
                ;   v есть прежний байт #C04F страницы 14, c равен 1 для ATM-2 и 0 для остальных ветвей
                ;   HL', DE', BC', AF', IX, IY, I, IM и IFF сохраняются, обычный RET даёт SP=входной SP+2
                ;   CurrentCode=#0E, выбрана страница 14
                ;   операнд AdvanceSource в CopyViewportRows получает шаг 60
                ;   ViewColumn получает #771D, первые 178 строк копируются по #C000 страницы 13
                ;   следующие 25 строк и ещё 92 байта копируются по #C054 страницы 14
                ; Corrupt:
                ;   HL, DE, BC, AF, R, SP, CurrentCode, две страницы фона и временная рамка CPU-стека
                ;   операнд AdvanceSource и поле ViewColumn
                ; Note:
                ;   последние 12 байтов фиксированной RAM и 80 прежних байтов страницы 14 участвуют во втором LDIR
                ;   SourceRows не читается и не ограничивает перенос, длины задают SceneHeadBytes и SceneTailBytes
                ;   при исходном RowBytes=92 суммарная длина двух LDIR равна 204 строкам, SourceRows содержит 203
                ;   полный счёт M1 равен 37610 для Pentagon, 37604 для Scorpion и 37626 для ATM-2 с ROM 5.04T
                ;   R сохраняет старший бит, младшие семь увеличиваются на полный счёт M1 по модулю 128
                ;   временная рамка ниже входного SP занимает 4, 6 либо 10 байтов соответственно
                ; -----------------------------------------
                ; расчёт пропуска от конца 32-байтовой части строки до начала следующей
Entry:          LD HL, (@ArchiveEngineScene.View.RowBytes)
                LD DE, @ArchiveEngineConst.WindowNegWidth
                ADD HL, DE
                LD (@ArchiveEngine.CopyViewportRows.AdvanceSource + 1), HL

                ; исходное сложение шага с шириной экрана, результат HL далее замещается
                LD HL, (@ArchiveEngineScene.View.RowBytes)
                LD DE, @ArchiveEngineConst.CharRowBytes
                ADD HL, DE

                ; центрирование окна, вычитание его ширины и деление свободного места пополам
                LD HL, (@ArchiveEngineScene.View.SourceWidth)
                LD DE, @ArchiveEngineConst.WindowNegWidth
                ADD HL, DE
                SRL H
                RR L
                LD DE, @ArchiveEngineConst.ScenePixels
                ADD HL, DE
                LD (@ArchiveEngineScene.View.ViewColumn), HL

                ; перенос 178 полных строк в первую расширенную страницу
                LD BC, @ArchiveEngineConst.SceneHeadBytes
                LD A, @ArchiveEngineConst.SceneHeadPage
                CALL @ArchiveEngine.SelectPage.Entry
                LD HL, @ArchiveEngineConst.ScenePixels
                LD DE, @ArchiveEngineConst.ScreenBitmap
                LDIR

                ; расчёт начала второй части из конечного адреса первой и шага строки
                EX DE, HL
                LD BC, (@ArchiveEngineScene.View.RowBytes)
                ADD HL, BC
                LD H, HIGH(@ArchiveEngineConst.ScreenBitmap)
                EX DE, HL
                ; перенос остатка и дополнительной строки во вторую страницу
                LD A, @ArchiveEngineConst.SceneTailPage
                CALL @ArchiveEngine.SelectPage.Entry
                LD BC, @ArchiveEngineConst.SceneTailBytes
                LDIR
                RET

                endmodule
                endmodule
