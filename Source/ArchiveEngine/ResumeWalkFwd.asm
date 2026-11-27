                module ArchiveEngine
                module ResumeWalkFwd
                ; Документация [кадры и действия](../../Docs/ArchiveEngineAnimation.md)
                ; Договор и проверка [отражение индекса](../../Docs/ArchiveEngineAnimation.md#договор-отражения-индекса)
                ; -----------------------------------------
                ; выбор отражённого индекса при запросе WalkFwd после WalkBack
                ; In:
                ;   BC - B, индекс по умолчанию, исходный C не используется, AF - A, передаваемый новый запрос
                ;   IX - доступная запись с LoadedAction и StepIndex, на CPU-стеке находится внешний возврат
                ; Out:
                ;   HL, DE сохранены, B сохранён при LoadedAction!=WalkBack, иначе пересчитан по договору MirrorFrameIndex
                ;   C равен входному A, A сохранён, при отказе F от CP LoadedAction с WalkBack
                ;   при отражении F от CP байтового результата (9-StepIndex) AND #FF с 9, ограничение B не меняет F
                ;   HL', DE', BC', AF', IX, IY, I, IM, IFF и выбранные страницы сохранены
                ;   SP после общего RET равен входному+2, записей RAM, CPU-стека и портов нет
                ; Corrupt:
                ;   BC, AF, R, SP
                ; Note:
                ;   входной A не сравнивается с WalkFwd, выбор этого входа выполняет ApplyFighterAction
                ;   переход в MirrorFrameIndex выполняется через JR, дополнительного слова возврата нет
                ;   без отражения затраты равны 7 M1 и 51 базовому такту
                ;   отражение добавляет к MirrorFrameIndex 5 M1 и 42 такта, задержки памяти не учтены
                ;   R сохраняет старший бит и увеличивает младшие семь на суммарное число M1 по модулю 128
                ; -----------------------------------------
                ; проверка, что переход идёт с противоположного направления
Entry:          LD C, A
                LD A, (IX + @FArchiveEngineFighter.LoadedAction)
                CP @ArchiveFighterAction.WalkBack
                JR Z, @ArchiveEngine.MirrorFrameIndex.Entry                     ; переход, если загружено действие WalkBack, пересчитать индекс

                LD A, C
                RET

                endmodule
                endmodule
