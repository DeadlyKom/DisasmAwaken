                module ArchiveEngine
                module ApplyFighterAction
                ; Документация [кадры и действия](../../Docs/ArchiveEngineAnimation.md)
                ; Документация [индекс после смены группы](../../Docs/ArchiveEngineAnimation.md#индекс-после-смены-группы)
                ; Проверка [полный вызов и ветвь ожидания](../../Docs/ArchiveEngineAnimation.md#полный-вызов-подключения-действия)
                ; -----------------------------------------
                ; подключение группы кадров BAR или повторное применение ожидающего шага
                ; In:
                ;   IX - доступная FArchiveEngineFighter, Request в диапазоне 0..35, BAR доступен по BarBase
                ;   для применения шага доступны 14 байтов по Steps+14*StepIndex, указатель и индекс не проверяются
                ;   маска ArchiveOpponentMask соответствует паре бойцов, параметры сцены и область обычного стека доступны
                ;   временные четыре байта ниже входного SP и слово возврата не пересекаются с изменяемыми данными
                ; Out:
                ;   при прежнем Request и FramePending=0 HL, DE, BC сохранены, AF=#0044, RAM не записывается
                ;   при применении HL=DE=FrameDest, BC содержит B=0 и C младший байт поправки OffsetY шага, A=0
                ;   F применения остаётся от последнего ADD HL,ScenePixels, это не признак допустимости кадра
                ;   HL', DE', BC' сохранены, AF' рабочий при смене группы либо проверке противника, IX и IY сохранены
                ;   при новой группе LoadedAction=Request, четыре поля заголовка и Steps прочитаны из BAR
                ;   начальный StepIndex равен 0 либо результату переноса или отражения, FramePending сброшен
                ;   при прежней группе любой ненулевой FramePending сброшен перед применением прежнего StepIndex
                ;   применённый шаг обновляет StepTicks, MoveX, PositionX/Y, DrawX/Y, SpriteBank, FrameSource, FrameWidth/Height и FrameDest
                ;   при боковом ограничении может измениться младший ViewColumn, старший байт сохранён
                ;   SP после возврата равен входному+2, I, IM, IFF и выбранные страницы сохранены
                ; Corrupt:
                ;   HL, DE, BC, AF, AF', R, поля группы и шага текущего бойца, Side, TurnPending, младший ViewColumn и временный CPU-стек
                ; Note:
                ;   действия #1C..#21 сохраняют старый индекс, действия 1 и 2 могут отражать индекс
                ;   сохранённый индекс не сравнивается со StepCount новой группы, возможно чтение за её концом
                ;   действие #23 переключает сторону, отложенный разворот обрабатывается независимо
                ;   новый запрос применяет шаг сразу, прежний FramePending не является дополнительным разрешением
                ;   TurnPending проверяется только при смене группы, при двух запросах разворота Side переключается дважды
                ;   ApplyFighterStep учитывает Side=0 как прямую сторону, любое ненулевое значение вычитает горизонтальную поправку
                ;   FrameDest вычисляется по формуле ScenePixels+RowBytes*((DrawY+SpriteYBias) AND #FF)+DrawX по модулю 65536
                ;   после применения R увеличен на число исполненных M1 с сохранением старшего бита, постоянной стоимости всех ветвей нет
                ;   без нового запроса и при FramePending=0 выполнены 9 M1, альтернативные регистры тогда сохранены
                ;   CALL и PUSH оставляют временные слова до четырёх байтов ниже входного SP, POP их не очищает
                ;   команды не рисуют bitmap и не переключают страницы, последующая композиция использует сохранённые параметры
                ; -----------------------------------------
                ; проверка смены группы по сравнению запроса с загруженным действием
Entry:          LD A, (IX + @FArchiveEngineFighter.Request)
                CP (IX + @FArchiveEngineFighter.LoadedAction)
                JR Z, @ArchiveEngine.ApplyFighterAction.CheckPending            ; переход, если группа уже загружена, проверить ожидание шага

                ; выбор начального индекса для смены направления и для шести переходных действий
                LD B, #00
                CP @ArchiveFighterAction.WalkFwd
                CALL Z, @ArchiveEngine.ResumeWalkFwd.Entry                      ; вызов, если запрошено действие WalkFwd, выбрать начальный индекс
                CP @ArchiveFighterAction.WalkBack
                CALL Z, @ArchiveEngine.ResumeWalkBack.Entry                     ; вызов, если запрошено действие WalkBack, выбрать начальный индекс
                CP @ArchiveFighterAction.AirPunchUp
                CALL Z, @ArchiveEngine.ReuseFrameIndex.Entry                    ; вызов, если запрошено действие AirPunchUp, сохранить прежний индекс
                CP @ArchiveFighterAction.AirPunchFwd
                CALL Z, @ArchiveEngine.ReuseFrameIndex.Entry                    ; вызов, если запрошено действие AirPunchFwd, сохранить прежний индекс
                CP @ArchiveFighterAction.AirPunchBack
                CALL Z, @ArchiveEngine.ReuseFrameIndex.Entry                    ; вызов, если запрошено действие AirPunchBack, сохранить прежний индекс
                CP @ArchiveFighterAction.AirKickUp
                CALL Z, @ArchiveEngine.ReuseFrameIndex.Entry                    ; вызов, если запрошено действие AirKickUp, сохранить прежний индекс
                CP @ArchiveFighterAction.AirKickFwd
                CALL Z, @ArchiveEngine.ReuseFrameIndex.Entry                    ; вызов, если запрошено действие AirKickFwd, сохранить прежний индекс
                CP @ArchiveFighterAction.AirKickBack
                CALL Z, @ArchiveEngine.ReuseFrameIndex.Entry                    ; вызов, если запрошено действие AirKickBack, сохранить прежний индекс

                ; проверка завершения разворота и сохранение нового действия
                CP @ArchiveFighterAction.TurnFinish
                CALL Z, @ArchiveEngine.FlipFighterSide.Entry                    ; вызов, если запрошено действие TurnFinish, переключить сторону
                LD (IX + @FArchiveEngineFighter.LoadedAction), A

                ; проверка отложенного разворота, выполняемого только при смене группы
                EX AF, AF'
                LD A, (IX + @FArchiveEngineFighter.TurnPending)
                OR A
                JR Z, @ArchiveEngine.ApplyFighterAction.ReadGroup               ; переход, если разворот не отложен, читать заголовок

                XOR A
                LD (IX + @FArchiveEngineFighter.TurnPending), A
                LD A, (IX + @FArchiveEngineFighter.Side)
                XOR @ArchiveEngineConst.FacingMask
                LD (IX + @FArchiveEngineFighter.Side), A

                ; поиск заголовка по относительному слову из таблицы BAR
ReadGroup:      EX AF, AF'
                LD E, (IX + @FArchiveEngineFighter.BarBase.Low)
                LD D, (IX + @FArchiveEngineFighter.BarBase.High)
                EX DE, HL
                PUSH HL
                LD E, A
                LD D, #00
                ADD HL, DE
                ADD HL, DE
                LD E, (HL)
                INC HL
                LD D, (HL)
                POP HL
                ADD HL, DE

                ; копирование четырёх полей заголовка и сохранение адреса первого шага
                LD A, (HL)
                INC HL
                LD (IX + @FArchiveEngineFighter.StepCount), A
                ; Загрузка полного RepeatFlags из BAR в рабочий ActionFlags перед чтением индекса повтора.
                ; [Первые чтения после загрузки BAR](../../Docs/ArchiveEngineAnimation.md#загрузка-флагов-двух-копий-bar)
                LD A, (HL)
                INC HL
                LD (IX + @FArchiveEngineFighter.ActionFlags), A
                LD A, (HL)
                INC HL
                LD (IX + @FArchiveEngineFighter.RepeatStep), A
                LD A, (HL)
                INC HL
                LD (IX + @FArchiveEngineFighter.NextAction), A
                LD D, H
                LD E, L
                LD (IX + @FArchiveEngineFighter.Steps.Low), E
                LD (IX + @FArchiveEngineFighter.Steps.High), D
                LD (IX + @FArchiveEngineFighter.StepIndex), B
                XOR A
                LD (IX + @FArchiveEngineFighter.FramePending), A
                JR @ArchiveEngine.ApplyFighterStep.Entry

                ; проверка необходимости применить шаг без смены группы
CheckPending:   LD A, (IX + @FArchiveEngineFighter.FramePending)
                OR A
                RET Z                                                           ; выход, если текущий шаг не требует обновления

                XOR A
                LD (IX + @FArchiveEngineFighter.FramePending), A

                ; JP ApplyFighterStep.Entry, продолжение в ApplyFighterStep.asm
                endmodule
                endmodule
