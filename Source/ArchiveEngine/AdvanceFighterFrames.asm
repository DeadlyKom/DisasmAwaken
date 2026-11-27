                module ArchiveEngine
                module AdvanceFighterFrames
                ; Документация [кадры и действия](../../Docs/ArchiveEngineAnimation.md)
                ; Договор [два счётчика, регистры и стек](../../Docs/ArchiveEngineAnimation.md#составной-договор-счётчиков-обоих-бойцов)
                ; -----------------------------------------
                ; обновление счётчиков анимации обеих записей бойцов
                ; In:
                ;   ArchiveFighters.First и ArchiveFighters.Second доступны для чтения и изменения полей счётчика
                ;   слово возврата и два байта ниже входного SP не пересекаются с записями бойцов
                ; Out:
                ;   HL, DE, BC, HL', DE', BC', AF', IY, I, IM, IFF и выбранные страницы сохранены
                ;   AF соответствует результату AdvanceFighterStep для второй записи, IX указывает на ArchiveFighters.Second
                ;   обе записи обработаны последовательно, первая не передаёт результат AF во вторую
                ;   SP после RET равен входному+2, два байта под входным SP содержат возврат второго CALL #41F7
                ; Corrupt:
                ;   AF, IX, R, StepTicks, FramePending, StepIndex и Request обеих записей по выбранным ветвям, два байта CPU-стека
                ; Note:
                ;   новая заявка только выставляет FramePending, при прежней заявке уменьшается StepTicks
                ;   окончание группы выбирает RepeatStep по биту 6 ActionFlags либо NextAction со сбросом StepIndex
                ;   оба CALL используют одни и те же два байта стека, первый оставляет #41F0, второй заменяет его на #41F7
                ;   собственная обёртка добавляет 7 M1 и 72 базовых такта к сумме двух AdvanceFighterStep
                ;   R сохраняет бит 7, младшие семь увеличены на общее число M1 по модулю 128
                ;   процедура не читает BAR, не применяет координаты шага, не рисует и не переключает страницы
                ; -----------------------------------------
Entry:          LD IX, @ArchiveFighters.First
                CALL @ArchiveEngine.AdvanceFighterStep.Entry
                LD IX, @ArchiveFighters.Second
                CALL @ArchiveEngine.AdvanceFighterStep.Entry
                RET

                endmodule
                endmodule
