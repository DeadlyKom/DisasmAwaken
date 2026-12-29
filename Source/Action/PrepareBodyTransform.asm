                module Action
                module PrepareBodyTransform
                ; документация [алгоритм и проверка](../../Docs/ActionPrepareBodyTransform.md)
                ; [перенос компонент в машинных редакциях](../../Docs/ActionInputContextData.md#перенос-трёх-компонент-к-вычислителю-матрицы)
                ; -----------------------------------------
                ; подготовка компонент тела и передача арифметическому преобразованию AF43
                ; исходная запись 17, перенесённое ядро 6000..7F8E, смещения #0CAB..#0CE9
                ; In:
                ;   ActionStarPosition.Value задаёт три знаковые 24-битные компоненты, B берётся из BC после девяти LDI
                ;   в окне C000 выбран банк 0 с кодом умножения и коэффициентами AF43, IX сохраняется, настоящий CPU-стек содержит внешний возврат
                ;   действуют ограничения ComputePatchedVector и MultiplySignedScaled, повторный вход и вмешательство IRQ исключены
                ; Out:
                ;   девять байтов перенесены в записи проекции, Input0..2 получают floor(компонента / 256), младшие байты проекции очищены
                ;   SavedSP записан, IY указывает RestoreBodyStack, на входе PublishTransformedBody SP восстановлен и P/V сохраняет итог AF43
                ;   HL и DE соответствуют ComputePatchedVector, B равен старшему байту разности (входной BC-9) AND FFFF, C=0
                ;   AF и AF' соответствуют ComputePatchedVector, HL', DE', BC' и IX сохранены, IY=6AAD
                ;   SP равен входному, I, IM, IFF и страница сохранены, портовых записей и записей по CPU-стеку нет
                ;   записанные выходные слова сохраняются и при переполнении, управление достигает PublishTransformedBody без снятия внешнего возврата
                ;   младшие семь битов R увеличены на 36 плюс M1 пути ComputePatchedVector по модулю 128, bit7 сохранён
                ; Corrupt:
                ;   HL, DE, BC, AF, AF', IY, R, компоненты проекции, Input0..2, от нуля до трёх Output0..2, SavedIX и SavedSP
                ; Note:
                ;   переход к AF43 выполняется без CALL, арифметический SP не используется для обращений к CPU-стеку
                ;   35 собственных M1 и один M1 RestoreBodyStack дополняют число выборок фактического пути ComputePatchedVector
                ;   8846 проходов проверены до входа PublishTransformedBody, отдельная модель проверяет его последующее поведение
                ; -----------------------------------------
                ; копирование трёх знаковых компонент положения звезды в рабочую запись проекции
Entry:          LD HL, ActionStarPosition.Value
                LD DE, ActionComponentWork.Component0
                LDI
                LDI
                LDI
                LDI
                LDI
                LDI
                LDI
                LDI
                LDI
                ; расчёт входов матрицы, отбрасывание младшего байта каждой компоненты округляет её вниз до единиц проекции
                LD HL, (ActionComponentWork.Component0.Middle)
                LD (ActionPatchedVectorState.Input0), HL
                LD HL, (ActionComponentWork.Component1.Middle)
                LD (ActionPatchedVectorState.Input1), HL
                LD HL, (ActionComponentWork.Component2.Middle)
                LD (ActionPatchedVectorState.Input2), HL
                ; сохранение настоящего SP до использования регистра как накопителя
                LD (ActionRestoreBodyStackState.SavedSP), SP
                ; очистка младших байтов копии, положение звезды остаётся с исходной точностью
                XOR A
                LD (ActionComponentWork.Component0.Low), A
                LD (ActionComponentWork.Component1.Low), A
                LD (ActionComponentWork.Component2.Low), A
                ; установка продолжения, которое восстановит CPU-стек после любого выхода AF43
                LD IY, Action.RestoreBodyStack.Entry
                JP Action.ComputePatchedVector.Entry

                endmodule
                endmodule
