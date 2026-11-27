                module ArchiveEngine
                module RestoreFighterBackground
                ; Документация [восстановление прямоугольника](../../Docs/Scene1PixelPairs.md#восстановление-фона-под-бойцом)
                ; Договор [отдельный возврат, регистры и рамка](../../Docs/Scene1PixelPairs.md#договор-отдельного-восстановления-прямоугольника)
                ; -----------------------------------------
                ; копирование исходного фона поверх предыдущего прямоугольника бойца
                ; In:
                ;   IX - доступная FArchiveEngineFighter с согласованными PreviousAddress, PreviousWidth, PreviousHeight, PreviousMirror и PreviousY
                ;   RowBytes=92, SpriteYBias=11, прямоугольник в пределах сцены 90 на 203, начальная строка 0..178
                ;   ширина и высота ненулевые, PreviousAddress у левого края при PreviousMirror=0, иначе у правого
                ;   сумма начальной строки и высоты не превышает 255, исключённая граница не оборачивается
                ;   фон уже разделён на страницы 13 и 14, селектор настроен
                ;   ниже входного SP свободны 6 байтов для Pentagon, 8 для Scorpion либо 12 для ATM-2, IRQ/NMI не вмешиваются
                ;   назначение и временная рамка не перекрывают код, запись бойца, исходный фон, параметры и внешнее слово возврата
                ; Out:
                ;   HL и DE указывают на следующую строку источника и назначения в той же левой колонке
                ;   B=0, C=92-PreviousWidth, A=e, F=#42 OR (e AND #28), e исключённая граница прямоугольника
                ;   A'=C, F' от последнего ADD HL,BC источника, HL', DE', BC', IX, IY, I, IM и IFF сохранены
                ;   прямоугольник в рабочем растре восстановлен, выбрана страница последней строки
                ;   LastRow+1 содержит e, State.CurrentCode равен 13 при e<=178, иначе 14, прежняя страница не восстанавливается
                ;   запись бойца и фоновые копии сохранены, SP после RET равен входному+2, временные слова не очищены
                ; Corrupt:
                ;   HL, DE, BC, AF, AF', R, пиксели прямоугольника, операнд LastRow+1, State.CurrentCode и банковое окно
                ;   временная рамка CPU-стека до 6, 8 либо 12 байтов по селектору
                ; Note:
                ;   переключение происходит только при равенстве строки 178, отдельный старт со строки 179 этим входом не покрывается
                ;   нулевая ширина вне договора, цикл LDI/DJNZ переносит 511 байтов вместо пустой строки
                ;   LDI уменьшает всё слово BC, заём из C меняет B до выполнения DJNZ
                ;   высота не является убывающим счётчиком, после первой строки сравниваются два байтовых номера
                ;   любое ненулевое PreviousMirror требует поправки PreviousWidth-1 к левому краю, фон при этом не отражается
                ;   R сохраняет бит 7, младшие семь увеличены на число исполненных M1 по модулю 128
                ; -----------------------------------------
                ; выбор первой страницы и загрузка прежнего адреса назначения
Entry:          LD A, @ArchiveEngineConst.SceneHeadPage
                CALL @ArchiveEngine.SelectPage.Entry
                LD E, (IX + @FArchiveEngineFighter.PreviousAddress.Low)
                LD D, (IX + @FArchiveEngineFighter.PreviousAddress.High)

                ; проверка ориентации, у зеркального кадра адрес хранится у правого края
                LD A, (IX + @FArchiveEngineFighter.PreviousMirror)
                OR A
                JR Z, @ArchiveEngine.RestoreFighterBackground.MapSource         ; переход, если адрес уже у левого края

                ; перевод адреса к левому краю по ширине прежнего кадра
                LD C, (IX + @FArchiveEngineFighter.PreviousWidth)
                LD B, #00
                DEC C
                EX DE, HL
                OR A
                SBC HL, BC
                LD D, H
                LD E, L

                ; расчёт адреса копии фона по смещению внутри рабочего растра
MapSource:      LD L, E
                LD A, @ArchiveEngineConst.ScenePageDelta
                ADD A, D
                LD H, A

                ; вычисление первой и исключённой последней строк прямоугольника
                LD A, (IX + @FArchiveEngineFighter.PreviousY)
                LD C, A
                LD A, (@ArchiveEngineScene.View.SpriteYBias)
                ADD A, C
                LD C, A
                LD A, (IX + @FArchiveEngineFighter.PreviousHeight)
                ADD A, C
                LD (@ArchiveEngine.RestoreFighterBackground.LastRow + 1), A
                LD A, C

                ; проверка перехода к первой строке второй страницы фона
CheckPage:      CP @ArchiveEngineConst.SceneSplitRow
                CALL Z, @ArchiveEngine.SwitchSceneTail.Entry                    ; вызов, если текущая строка равна 178

                ; перенос видимых байтов строки с сохранением индекса строки в AF'
                EX AF, AF'
                LD B, (IX + @FArchiveEngineFighter.PreviousWidth)
                LD C, #FF
                ; ненулевая ширина даёт ровно B переносов, нулевая даёт 511 из-за общего счётчика BC
CopyByte:       LDI
                DJNZ @ArchiveEngine.RestoreFighterBackground.CopyByte

                ; продвижение обоих адресов через неперенесённый остаток строки
                LD A, (@ArchiveEngineScene.View.RowBytes)
                SUB (IX + @FArchiveEngineFighter.PreviousWidth)
                LD C, A
                LD B, #00
                EX DE, HL
                ADD HL, BC
                EX DE, HL
                ADD HL, BC

                ; проверка исключённой границы после увеличения номера строки
                EX AF, AF'
                INC A
LastRow:        CP #00                                                          ; исходный ноль, граница записывается на входе
                JR C, @ArchiveEngine.RestoreFighterBackground.CheckPage         ; переход, если остались строки прямоугольника

                RET

                endmodule
                endmodule
