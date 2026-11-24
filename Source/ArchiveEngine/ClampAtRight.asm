                module ArchiveEngine
                module ClampAtRight
                ; Документация [кадры и действия](../../Docs/ArchiveEngineAnimation.md)
                ; Рамка и договор [боковой вход с сохранённым MoveY](../../Docs/ArchiveEngineAnimation.md#рамка-боковых-входов-и-полный-возврат)
                ; -----------------------------------------
                ; проверка соседа и сдвиг окна при выходе кандидата X к правому краю
                ; In:
                ;   HL - L, байтовый кандидат X, H не используется, IX - текущий боец исходной пары
                ;   на SP доступна FArchiveFighterClampFrame, SavedMoveY указывает на слово MoveY текущего шага
                ;   ArchiveOpponentMask и параметры сцены подготовлены, после MoveY доступны остальные поля шага
                ;   два временных байта ниже SP, рамка и изменяемая запись не пересекаются с кодом и данными шага
                ; Out:
                ;   если (L-23) AND #FF не меньше PositionX противника, прежний PositionX сохранён
                ;   иначе младший ViewColumn увеличен только ниже младшего байта MaxHorizontal, PositionX=(ViewColumn+27) AND #FF
                ;   собственный вход переходит в ApplyFighterStep.ReadOffsets с прежним SP и SavedMoveY
                ;   после общего продолжения HL=DE=FrameDest, B=0, C младший OffsetY, A=0, F от последнего ADD адреса
                ;   HL', DE', BC' сохранены, AF'=#480C для исходной пары, IX, IY, I, IM, IFF и страницы сохранены
                ;   SP полного возврата равен входному+4, CallerReturn рамки снят, его байты в RAM сохранены
                ; Corrupt:
                ;   HL, DE, BC, AF, AF', R, PositionX/Y, DrawX/Y, поля источника и размеров кадра, FrameDest, младший ViewColumn и временный стек
                ; Note:
                ;   выражение X минус 23 вычисляется по модулю 256
                ;   порог ViewColumn+27 здесь не проверяется, боковую ветвь ранее выбрал ApplyFighterStep
                ;   отдельного собственного RET и адреса возврата ClampAtRight нет, обычный CALL без рамки не задаёт допустимый вход
                ;   общее продолжение не меняет StepTicks, MoveX, FramePending, Steps, StepIndex и StepCount
                ;   до ReadOffsets выполняются 16 M1 отказа, 26 фиксации без сдвига окна либо 29 со сдвигом
                ;   затем добавляется стоимость общего продолжения, R сохраняет старший бит и увеличивает младшие семь по числу M1
                ;   временные записи занимают SP-2..SP+1, исходный SavedMoveY потребляется и может быть заменён следующими указателями
                ; -----------------------------------------
                ; расчёт адреса противоположного бойца через XOR двух адресов
Entry:          EX AF, AF'
                LD A, (@ArchiveOpponentMask.Value.Low)
                XOR IXL
                LD E, A
                LD A, (@ArchiveOpponentMask.Value.High)
                XOR IXH
                LD D, A
                EX AF, AF'

                ; проверка расстояния от кандидата до противоположного бойца
                LD A, L
                SUB #17
                LD HL, @FArchiveEngineFighter.PositionX
                ADD HL, DE
                CP (HL)
                JP NC, @ArchiveEngine.ApplyFighterStep.ReadOffsets              ; переход, если X минус 23 не меньше X противника, сохранить прежнюю позицию

                ; сдвиг окна вправо и фиксация бойца у новой границы
                CALL @ArchiveEngine.MoveViewRight.Entry
                LD A, (@ArchiveEngineScene.View.ViewColumn)
                ADD A, #1B
                LD (IX + @FArchiveEngineFighter.PositionX), A
                JP @ArchiveEngine.ApplyFighterStep.ReadOffsets

                endmodule
                endmodule
