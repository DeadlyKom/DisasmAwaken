                module ArchiveEngine
                module ApplyFighterStep
                ; документация [кадры и действия](../../Docs/ArchiveEngineAnimation.md)
                ; договор и проверка [все физические шаги и боковые границы](../../Docs/ArchiveEngineAnimation.md#договор-применения-шага-и-проверка-границ)
                ; -----------------------------------------
                ; применение 14-байтового шага BAR и расчёт параметров вывода бойца
                ; In:
                ;   IX - доступная FArchiveEngineFighter, Steps и StepIndex задают читаемые 14 байтов шага BAR
                ;   параметры сцены доступны, ArchiveOpponentMask задаёт XOR адресов текущей и противоположной записей
                ;   маска и PositionX противоположного бойца нужны на боковых ветвях, исходный SP допускает четыре временных байта ниже него
                ;   область временного стека и слово внешнего возврата не пересекаются с полями, кодом и читаемым шагом
                ; Out:
                ;   HL и DE равны FrameDest, BC содержит B=0 и C младший байт OffsetY шага, A=0
                ;   F принадлежит последнему ADD HL, ScenePixels, S/Z/PV сохранены от последнего RL D умножения на RowBytes
                ;   HL', DE', BC' сохранены, AF' сохранён внутри области X либо содержит поиск противника на боковой ветви
                ;   IX, IY сохранены, I, IM, IFF и выбранные страницы не меняются, SP после RET равен входному+2
                ;   StepTicks, MoveX, SpriteBank, FrameSource, FrameWidth и FrameHeight получены из исходного шага
                ;   PositionY увеличен на MoveY по модулю 256, PositionX принят, сохранён либо зафиксирован у сдвинутой границы
                ;   DrawX и DrawY вычислены из итоговой позиции и поправок шага с байтовым оборачиванием
                ;   FrameDest=ScenePixels+RowBytes*((DrawY+SpriteYBias) AND #FF)+DrawX по модулю 65536
                ;   боковая ветвь может изменить младший ViewColumn, старший байт сохранён
                ; Corrupt:
                ;   HL, DE, BC, AF, AF', R, поля применяемого шага и координат текущего бойца, младший ViewColumn и временный CPU-стек
                ; Note:
                ;   адрес шага равен Steps+14*StepIndex, проверки StepIndex против StepCount нет
                ;   FramePending, StepIndex, StepCount и Steps не изменяются, этот вход сам не проверяет необходимость обновления
                ;   Side=0 прибавляет горизонтальные MoveX и OffsetX, любое ненулевое значение вычитает их
                ;   байтовые сравнения с ViewColumn+3 и ViewColumn+27 проверяют кандидата, разрешение смещения зависит от PositionX противника
                ;   при отказе по расстоянию прежний PositionX сохраняется, гарантированного ограничения всех входных координат здесь нет
                ;   вертикальные суммы и координаты рисования не ограничиваются размерами bitmap, исходное оборачивание сохранено
                ;   на боковой ветви для двух исходных адресов бойцов AF'=#480C, это результат XOR старшего байта адреса противника
                ;   CALL и PUSH записывают до четырёх байтов ниже входного SP, исходный внешний возврат сохраняется, POP не очищает RAM
                ;   R сохраняет старший бит и увеличивает младшие семь на число M1 пройденного пути по модулю 128
                ;   функция готовит параметры вывода, bitmap и пиксели BD не читает и не рисует, собственных OUT нет
                ; -----------------------------------------
                ; расчёт адреса шага как Steps + 14 × StepIndex
Entry:          LD E, (IX + FArchiveEngineFighter.StepIndex)
                LD D, #00
                SLA E
                RL D
                LD H, D
                LD L, E
                ADD HL, HL
                ADD HL, HL
                ADD HL, HL
                OR A
                SBC HL, DE
                LD E, (IX + FArchiveEngineFighter.Steps.Low)
                LD D, (IX + FArchiveEngineFighter.Steps.High)
                ADD HL, DE

                ; чтение задержки и горизонтального смещения, сохранение адреса MoveY
                ; на [последнем шаге прыжка](../../Docs/FighterAssets.md#перенос-индекса-прыжка-в-удар) при смене на удар вместо Ticks читается соседний FrameCount
                ; в [шести переходах](../../Docs/FighterAssets.md#шесть-переходов-после-загрузки-engine) RepeatFlags и RepeatIndex соседней группы образуют нулевое слово MoveX
                LD A, (HL)
                INC HL
                LD (IX + FArchiveEngineFighter.StepTicks), A
                LD C, (HL)
                INC HL
                LD B, (HL)
                INC HL
                PUSH HL
                LD (IX + FArchiveEngineFighter.MoveX.Low), C
                LD (IX + FArchiveEngineFighter.MoveX.High), B

                ; расчёт кандидата X с учётом стороны и проверка двух горизонтальных границ
                LD A, (IX + FArchiveEngineFighter.PositionX)
                LD L, A
                LD H, #00
                CALL ArchiveEngine.ApplySideDelta.Entry
                LD A, (ArchiveEngineScene.View.ViewColumn)
                ADD A, #03
                CP L
                JP NC, ArchiveEngine.ClampAtLeft.Entry                          ; переход, если X не больше левой границы, проверить противника

                ADD A, #18
                CP L
                JP C, ArchiveEngine.ClampAtRight.Entry                          ; переход, если X больше правой границы, проверить противника

                ; сохранение кандидата внутри видимой области
                LD A, L
                LD (IX + FArchiveEngineFighter.PositionX), A

                ; чтение вертикального перемещения и обновление базового Y
                ; при переходе JumpBack в AirKickBack с индексом 12 младший байт MoveY берётся из TurnBegin.NextAction
                ; прибавка #23 переводит Y из 12 в 47, старший байт слова в расчёт координаты не входит
ReadOffsets:    POP HL
                LD C, (HL)
                INC HL
                LD B, (HL)
                INC HL
                PUSH HL
                LD A, (IX + FArchiveEngineFighter.PositionY)
                LD L, A
                LD H, #00
                ADD HL, BC
                LD A, L
                LD (IX + FArchiveEngineFighter.PositionY), A

                ; применение горизонтальной поправки рисования с учётом стороны
                POP HL
                LD C, (HL)
                INC HL
                LD B, (HL)
                INC HL
                PUSH HL
                LD A, (IX + FArchiveEngineFighter.PositionX)
                LD L, A
                LD H, #00
                CALL ArchiveEngine.ApplySideDelta.Entry
                LD A, L
                LD (IX + FArchiveEngineFighter.DrawX), A

                ; применение вертикальной поправки рисования
                POP HL
                LD C, (HL)
                INC HL
                LD B, (HL)
                INC HL
                PUSH HL
                LD A, (IX + FArchiveEngineFighter.PositionY)
                LD L, A
                LD H, #00
                ADD HL, BC
                LD A, L
                LD (IX + FArchiveEngineFighter.DrawY), A

                ; чтение индекса BD, адреса пары маска и рисунок, ширины и высоты
                POP HL
                LD A, (HL)
                INC HL
                LD (IX + FArchiveEngineFighter.SpriteBank), A
                LD E, (HL)
                INC HL
                LD D, (HL)
                INC HL
                LD (IX + FArchiveEngineFighter.FrameSource.Low), E
                LD (IX + FArchiveEngineFighter.FrameSource.High), D
                LD A, (HL)
                INC HL
                LD (IX + FArchiveEngineFighter.FrameWidth), A
                LD A, (HL)
                INC HL
                LD (IX + FArchiveEngineFighter.FrameHeight), A

                ; расчёт адреса кадра как начало сцены плюс смещение строки и столбца
                LD A, (IX + FArchiveEngineFighter.DrawY)
                LD HL, ArchiveEngineScene.View.SpriteYBias
                ADD A, (HL)
                LD DE, (ArchiveEngineScene.View.RowBytes)
                CALL ArchiveEngine.MultiplyByteWord.Entry
                LD E, (IX + FArchiveEngineFighter.DrawX)
                LD D, #00
                ADD HL, DE
                LD DE, ArchiveEngineConst.ScenePixels
                ADD HL, DE
                LD D, H
                LD E, L
                LD (IX + FArchiveEngineFighter.FrameDest.Low), E
                LD (IX + FArchiveEngineFighter.FrameDest.High), D
                RET

                endmodule
                endmodule
