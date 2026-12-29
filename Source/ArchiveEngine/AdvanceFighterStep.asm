                module ArchiveEngine
                module AdvanceFighterStep
                ; документация [кадры и действия](../../Docs/ArchiveEngineAnimation.md)
                ; проверка [полный байт повтора и договор счётчика](../../Docs/ArchiveEngineAnimation.md#полный-байт-повтора-и-договор-счётчика)
                ; -----------------------------------------
                ; отсчёт задержки кадра и выбор дальнейшего индекса или действия
                ; In:
                ;   IX - доступная FArchiveEngineFighter с запросом, загруженным действием и параметрами группы
                ;   слово внешнего возврата на CPU-стеке не пересекается с изменяемыми полями записи
                ; Out:
                ;   HL, DE, BC сохранены, AF зависит от ветви, точные условия и формулы приведены в документации
                ;   HL', DE', BC', AF', IX, IY сохранены
                ;   при Request!=LoadedAction только FramePending получает 1, A=1, F от сравнения запросов
                ;   иначе StepTicks уменьшается по модулю 256, при ненулевом остатке A равен ему, F от DEC с Carry=0
                ;   при истечении задержки FramePending=1 и StepIndex увеличен по модулю 256
                ;   если новый индекс меньше StepCount, A равен индексу, F от его сравнения со StepCount
                ;   иначе бит 6 ActionFlags выбирает RepeatStep либо NextAction со сбросом индекса
                ;   повтор возвращает A=RepeatStep, F от BIT 6, следующее действие возвращает AF=#0044
                ;   SP увеличен на два при снятии внешнего возврата, I, IM, IFF и выбранные страницы сохранены
                ; Corrupt:
                ;   AF, R, StepTicks, FramePending, StepIndex и Request по выбранной ветви
                ; Note:
                ;   [исходные периоды BAR](../../Docs/ArchiveEngineAnimation.md#первый-проход-и-период-пяти-исходных-повторов), у двух блоков повторяется только второй шаг
                ;   нулевая исходная задержка после DEC даёт #FF, сложение индекса байтовое
                ;   новая заявка не уменьшает прежнюю задержку и не меняет текущий индекс
                ;   при истечении задержки StepIndex сначала записан увеличенным, затем может быть записан повторно
                ;   полный ActionFlags сохраняется, при любом сочетании битов маски #BF выбор зависит только от бита 6
                ;   собственные команды дают 9 M1 новой заявки, 11 ожидания, 22 обычного шага, 30 повтора либо 33 смены действия
                ;   старший бит R сохраняется, младшие семь увеличиваются на число M1 по модулю 128
                ;   собственных CALL, PUSH, записей CPU-стека и портов нет, IRQ и повторный вход в модель не включены
                ; -----------------------------------------
                ; проверка смены запроса перед изменением текущей задержки
Entry:          LD A, (IX + FArchiveEngineFighter.Request)
                CP (IX + FArchiveEngineFighter.LoadedAction)
                JR NZ, ArchiveEngine.AdvanceFighterStep.NewRequest              ; переход, если запрошено другое действие, пометить загрузку

                ; уменьшение задержки и проверка истечения текущего кадра
                LD A, (IX + FArchiveEngineFighter.StepTicks)
                DEC A
                LD (IX + FArchiveEngineFighter.StepTicks), A
                RET NZ                                                          ; выход, если остаток задержки ненулевой

                ; пометка нового кадра и проверка выхода за число шагов
                LD A, #01
                LD (IX + FArchiveEngineFighter.FramePending), A
                LD A, (IX + FArchiveEngineFighter.StepIndex)
                INC A
                LD (IX + FArchiveEngineFighter.StepIndex), A
                CP (IX + FArchiveEngineFighter.StepCount)
                RET C                                                           ; выход, если новый индекс ещё внутри текущей группы

                ; проверка бита повтора при достижении конца группы
                BIT ArchiveEngineConst.ActionRepeatBit, (IX + FArchiveEngineFighter.ActionFlags)
                JR Z, ArchiveEngine.AdvanceFighterStep.LoadNext                 ; переход, если повтор выключен, запросить следующее действие

                LD A, (IX + FArchiveEngineFighter.RepeatStep)
                LD (IX + FArchiveEngineFighter.StepIndex), A
                RET

                ; запрос следующего действия и сброс индекса
LoadNext:       LD A, (IX + FArchiveEngineFighter.NextAction)
                LD (IX + FArchiveEngineFighter.Request), A
                XOR A
                LD (IX + FArchiveEngineFighter.StepIndex), A
                RET

                ; пометка перехода без изменения задержки прежнего действия
NewRequest:     LD A, #01
                LD (IX + FArchiveEngineFighter.FramePending), A
                RET

                endmodule
                endmodule
