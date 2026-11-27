                module ArchiveEngine
                module ApplyFighterFrames
                ; Документация [кадры и действия](../../Docs/ArchiveEngineAnimation.md)
                ; Договор [страница BAR и два обработчика](../../Docs/ArchiveEngineAnimation.md#составной-договор-применения-кадров)
                ; -----------------------------------------
                ; подготовка текущих кадров обоих бойцов в общей странице BAR
                ; In:
                ;   исходный BAR доступен в логической странице 0 по BarBase обеих записей, Request в диапазоне 0..35
                ;   записи бойцов, маска противника и параметры сцены подготовлены для ApplyFighterAction
                ;   Dispatch селектора настроен, код и стек доступны после переключения, IRQ/NMI не вмешиваются
                ;   ниже входного SP свободны 6 байтов для Pentagon/Scorpion либо 10 для ATM-2, рамка не пересекается с данными
                ;   в ATM-2 доступны исходные ROM-мосты TR-DOS, как требует SelectPage
                ; Out:
                ;   при применении второго кадра HL=DE=FrameDest второго, B=0, C содержит младший OffsetY шага, A=0
                ;   при ожидании второго кадра HL, DE, BC и AF' остаются после первого вызова, AF=#0044
                ;   F применения относится к последнему ADD HL,ScenePixels, AF' рабочий по ветвям ApplyFighterAction
                ;   HL', DE', BC', IY, I, IM и IFF сохранены, IX указывает на ArchiveFighters.Second
                ;   LoadedAction=Request и FramePending=0 для обеих записей, параметры кадров обновлены только по ветвям применения
                ;   выбрана логическая страница 0, State.CurrentCode=0, прежняя страница не восстанавливается
                ;   SP после RET равен входному+2, два байта под входным SP содержат возврат второго обработчика #4249
                ; Corrupt:
                ;   HL, DE, BC, AF, AF', IX, R, поля групп и кадров обеих записей, младший ViewColumn, State.CurrentCode и банковое окно
                ;   временная рамка CPU-стека до 6 либо 10 байтов по выбранному селектору
                ; Note:
                ;   выбор страницы выполняется всегда, даже если оба кадра не требуют применения, рисования bitmap здесь нет
                ;   побочные поля, границы координат и перенос индекса определяются договором ApplyFighterAction
                ;   собственная обёртка добавляет 9 M1 и 96 базовых тактов к SelectPage и двум ApplyFighterAction
                ;   R сохраняет бит 7, младшие семь увеличены на общее число M1 по модулю 128
                ; -----------------------------------------
Entry:          LD A, @ArchiveEngineConst.BarPage
                CALL @ArchiveEngine.SelectPage.Entry
                LD IX, @ArchiveFighters.First
                CALL @ArchiveEngine.ApplyFighterAction.Entry
                LD IX, @ArchiveFighters.Second
                CALL @ArchiveEngine.ApplyFighterAction.Entry
                RET

                endmodule
                endmodule
