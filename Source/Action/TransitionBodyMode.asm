                module Action
                module TransitionBodyMode
                ; документация [алгоритм и проверка](../../Docs/ActionBodyModeTransition.md)
                ; -----------------------------------------
                ; переключение режима тела и изменение старших слов рабочего вектора
                ; исходная запись 17, перенесённое ядро 6000..7F8E, смещения #0964..#09BC
                ; In:
                ;   FirstMode, Stream14 и три старших слова положения звезды доступны, банк 0 выбран
                ;   стек в общей RAM, генератору доступны четыре временных байта, IRQ не вмешиваются
                ; Out:
                ;   Entry при режиме 2 сохраняет HL, DE, BC, возвращает AF=#0242 и увеличивает SP на два
                ;   Entry при ином режиме устанавливает режим 1 и сбрасывает Stream14 перед CheckRandom
                ;   CheckRandom возвращает в HL новое слово потока, сохраняет DE и BC, AF содержит проверенный байт и флаги последнего CP
                ;   при слове #8746 новый режим равен 2, HL=#6000, AF=#0242, три старших слова записаны из HL
                ;   после шага потока HL'=#EBF6, DE' содержит новое слово, BC' младший байт смешанной суммы, AF' сохранён
                ;   LowerWords оставляет в HL старшее слово Y после вычитания #0030, сохраняет DE, BC=#FFD0, A сохранён, F от последнего ADD HL, BC
                ;   альтернативные регистры меняются только при шаге потока, IX и IY сохраняются
                ;   переходы CheckRandom и LowerWords ведут на #688A и #679B с исходным SP
                ;   R учитывает 3, 70, 73, 80 или 11 M1 по достигнутому пути, вход со сбросом прибавляет 11 к шагу потока
                ; Corrupt:
                ;   HL, BC, AF, HL', DE', BC', R, поля режима, SpawnLowLimit, состояние потока, вектор и временные слова по достигнутому пути
                ; Note:
                ;   младшие байты компонент не затрагиваются, старшие слова изменяются по модулю #10000
                ;   66816 сценариев сверяют регистры, флаги, R и стек на локальных границах
                ; -----------------------------------------
                ; проверка режима перед начальным сбросом потока.
Entry:          LD A, (ActionGlyphIndicatorState.Control.FirstMode)
                CP #02
                RET Z                                                           ; выход, если уже включён режим 2

                ; установка режима 1 и начального состояния потока 14.
                LD A, #01
                LD (ActionGlyphIndicatorState.Control.FirstMode), A
                LD HL, #1527
                LD (ActionRandomStreams.Stream14.LowWord), HL
                LD A, #13
                LD (ActionRandomStreams.Stream14.FoldByte), A
                LD A, #FF
                LD (ActionApplyParametersState.SpawnLowLimit), A
                ; продвижение потока и проверка слова перехода в режим 2.
CheckRandom:    CALL Action.NextRandomWord14.Entry
                LD A, H
                CP #87
                JP NZ, Action.UpdateBodyMotion.MoveWideList                     ; переход, если старший байт слова отличается от #87

                LD A, L
                CP #46
                JP NZ, Action.UpdateBodyMotion.MoveWideList                     ; переход, если младший байт слова отличается от #46

                ; установка режима 2 и трёх начальных старших слов.
                LD A, #02
                LD (ActionGlyphIndicatorState.Control.FirstMode), A
                LD HL, #6000
                LD (ActionStarPosition.Value.Component0.LowWord + 1), HL
                LD (ActionStarPosition.Value.Component1.LowWord + 1), HL
                LD (ActionStarPosition.Value.Component2.LowWord + 1), HL
                JP Action.UpdateBodyMotion.MoveWideList

                ; вычитание #0030 из старших слов с сохранением младших байтов.
LowerWords:     LD HL, (ActionStarPosition.Value.Component0.LowWord + 1)
                LD BC, #FFD0
                ADD HL, BC
                LD (ActionStarPosition.Value.Component0.LowWord + 1), HL
                LD HL, (ActionStarPosition.Value.Component2.LowWord + 1)
                ADD HL, BC
                LD (ActionStarPosition.Value.Component2.LowWord + 1), HL
                LD HL, (ActionStarPosition.Value.Component1.LowWord + 1)
                ADD HL, BC
                LD (ActionStarPosition.Value.Component1.LowWord + 1), HL
                JP Action.UpdateBodyMotion.SubtractMotion

                endmodule
                endmodule
