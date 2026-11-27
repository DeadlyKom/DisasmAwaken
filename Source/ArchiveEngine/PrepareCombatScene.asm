                module ArchiveEngine
                module PrepareCombatScene
                ; Документация [запуск и цикл ENGINE](../../Docs/ArchiveEngineStartup.md)
                ; Договор [подготовка первого кадра](../../Docs/ArchiveEngineStartup.md#договор-подготовки-первого-кадра)
                ; -----------------------------------------
                ; подготовка фона, индикаторов, времени и первого кадра бойцов
                ; In:
                ;   рабочий фон, маски BD и обе таблицы BAR загружены, селектор настроен
                ;   записи бойцов соответствуют договорам ApplyFighterFrames и ComposeCombatFrame
                ;   RowBytes=92, SourceWidth=90, SpriteYBias=11, растры индикаторов и их физическое состояние доступны
                ;   ниже входного SP свободны 10 байтов для Pentagon, 12 для Scorpion либо 16 для ATM-2, рамка не пересекает данные и код
                ;   доставка IRQ и NMI исключена, повторный вход в общие операнды отсутствует
                ; Out:
                ;   копии фона доступны в страницах 13 и 14, таблица зеркальных битов готова
                ;   оба индикатора инициализированы, на рабочем растре подготовлен первый кадр
                ;   Seconds = #99, Ticks = 50, регистровый результат задаёт ComposeCombatFrame
                ;   DE=#4C68, BC=92, AF=#0042, IX=#4C89, HL=(Background+1-16*92) AND #FFFF
                ;   AF' содержит последний правый пиксель цифры и флаги вычитания шага, как в DrawTimerDigits
                ;   цели индикаторов равны 120, показанные размеры, курсоры и маски не сбрасываются
                ;   AdvanceSource в CopyViewportRows получает 60, выбрана страница 8+SpriteBank первого бойца
                ;   IY, I, IM и IFF сохранены, SP после обычного RET равен входному плюс два
                ;   под входным SP остаётся возврат последнего ComposeCombatFrame #40A8, внешнее слово возврата сохранено
                ; Corrupt:
                ;   HL, DE, BC, AF, HL', DE', BC', AF', IX, R, банковое окно и временная рамка стека
                ;   фоновые страницы 13/14, MirrorTable, цели и экран индикаторов, таймер и поля групп/кадров обеих записей
                ;   рабочий растр, ArchiveTimerRaster.Buffer и Address.Background, ViewColumn и ArchiveEnginePages.State.CurrentCode
                ;   операнд CopyViewportRows.AdvanceSource+1, временная рамка до 10, 12 либо 16 байтов по селектору
                ; Note:
                ;   альтернативные пары не восстанавливаются после зеркального DrawFighter
                ;   исходный второй боец зеркальный, первый прямой, остаются пары второго
                ;   в исходном профиле Pentagon HL' = #C3F0, DE' = #7600, BC' = #00AA
                ;   эти три значения относятся к исходному первому кадру, не ко всем входным записям
                ;   собственные шесть CALL и RET добавляют 7 M1 и 112 базовых тактов к дочерним процедурам
                ; -----------------------------------------
Entry:          CALL @ArchiveEngine.PrepareScenePages.Entry
                CALL @ArchiveEngine.BuildMirrorTable.Entry
                CALL @ArchiveEngine.InitializeMeters.Entry
                CALL @ArchiveEngine.InitializeTimer.Entry
                CALL @ArchiveEngine.ApplyFighterFrames.Entry
                CALL @ArchiveEngine.ComposeCombatFrame.Entry
                RET

                endmodule
                endmodule
