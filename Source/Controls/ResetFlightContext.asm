                module Controls
                module ResetFlightContext
                ; документация [сброс полётного контекста и активация параметров](../../Docs/ControlsResetFlightContext.md)
                ; -----------------------------------------
                ; сброс рабочих векторов, списков объектов и эффектов и перенос ключа перед активацией параметров
                ; исходная запись 23, исходное окно CONTROL банка 1, адреса DD87..DE09
                ; In:
                ;   HL, DE, BC и AF числовых аргументов не задают, доступен HyperDiablo.Value, две таблицы широких векторов и OtherContext
                ;   список объектов с шагом FActionRecord имеет маркер 8080, список эффектов с шагом FVisualEffect имеет отрицательный State
                ;   верхнее окно показывает банк 1, общее ядро ACTION доступно на запись, на CPU-стеке действительный внешний адрес возврата
                ;   для последовательного продолжения действуют договоры BuildAndActivateParameters и незаблокированный paging, IRQ не вмешиваются
                ; Out:
                ;   старшие слова первых двух компонент ActionTransformWorkVector обнулены, третье получает 0200 при HyperDiablo.Value=FF и 1100 иначе
                ;   в ActionWideVectors скопирован один из двух исходных шаблонов, FF выбирает DF91, прочие значения DFD9
                ;   до маркера объектов каждая запись получает Component0=8000 и ReuseByte=FF, до отрицательного маркера эффектов обнуляются State
                ;   OtherContext и PlanetIndex скопированы в ParameterSeeds, по ScheduleSpawn.OpcodeGate записан XOR четырёх байтов ключа AND 7 либо C9 при нуле
                ;   на границе DE0A HL=OtherSecond, DE=OtherFirst, BC=значение опкода, A равен этому же байту, F от AND 07, даже при подстановке C9
                ;   HL', DE', BC', AF' сохранены до DE0A, IX указывает маркер эффектов, IY указывает маркер объектов, SP и банк 1 на этой границе сохранены
                ;   полный выход через BuildAndActivateParameters: HL=0000, DE=входной DE', BC=средний четырёхбитный индекс BuildSeededIndices, AF=0044
                ;   на полном выходе выбран банк 0, первоначальный внешний возврат снят, выбранный опкод планировщика сохранён
                ; Corrupt:
                ;   HL, DE, BC, AF, HL', DE', BC', AF', IX, IY, R, указанные векторы, записи до маркеров, ParameterSeeds, опкод и состояние дочерней активации
                ; Note:
                ;   StartFlight в обычной инициализации ACTION вызывает DE0A после этого префикса, его вызов не подтверждает исполнение Entry по DD87
                ;   исходный контроль окончания списка объектов проверяет полный маркер 8080, текущая запись с любым иным заголовком сбрасывается
                ;   запись в планировщик меняет байт инструкции, его прежний непосредственный операнд не перезаписывается
                ;   2048 сценариев проверили все байты оборудования, восемь результатов свёртки, выбор шаблона и обе границы списков
                ;   регистры префикса сверены кроме R и тактов, все банки и последовательность записей сверены до полного возврата через настоящий дочерний код
                ;   остаточный загрузчик содержит прямой CALL DD87, его перенос в настоящей игре и нативный запуск не доказаны
                ;   отдельная модель исполнила записанный #02 как LD (BC), A в префиксе ScheduleSpawn, BC задан моделью
                ;   разбор вариантов [opcode планировщика](../../Docs/ModifiedOpcodeDomains.md#opcode-планировщика-из-свёртки-ключа)
                ;   полный планировщик после подмены, остальные opcode и штатное значение BC этой моделью не доказаны
                ; -----------------------------------------
                ; -----------------------------------------
                ; подготовка полётных векторов
                ; проверка кода оборудования, только FF выбирает исходный набор без гиперсистемы.
Entry:          LD A, (ActionShipEquipment.HyperDiablo.Value)
                INC A
                LD BC, ControlsResetFlightConst.NoDiabloWord
                JR Z, .StoreVector                                              ; переход, если HyperDiablo.Value равен FF, сохранить старшее слово 0200

                LD B, ControlsResetFlightConst.DiabloHigh
                ; обновление старших слов трёх компонент, младшие байты остаются прежними.
.StoreVector    LD HL, #0000
                LD (ActionTransformWorkVector.Value.Component2.LowWord + 1), BC
                LD (ActionTransformWorkVector.Value.Component0.LowWord + 1), HL
                LD (ActionTransformWorkVector.Value.Component1.LowWord + 1), HL
                ; выбор одного из двух исходных шаблонов широких векторов по сохранённому Z.
                LD HL, ControlsVectorsNoDiablo.Vector00
                JR Z, .CopyVectors                                              ; переход, если HyperDiablo.Value равен FF, копировать шаблон DF91

                LD HL, ControlsVectorsWithDiablo.Vector00
                ; копирование шести широких векторов в рабочий список.
.CopyVectors    LD DE, ActionWideVectors.Vector00
                LD BC, ControlsResetFlightConst.VectorBytes
                LDIR
                ; -----------------------------------------
                ; освобождение записей объектов
                ; подготовка позиции перед первой физической записью и размера шага.
                LD IY, ActionObjectRecords.Record00 - FActionRecord
                LD DE, FActionRecord
.NextObject     ADD IY, DE
                ; проверка обоих байтов маркера 8080 перед сбросом текущей записи.
                LD A, (IY + FActionRecord.Components.Component0.Low)
                CP ActionReuseConst.ReusableHigh
                JR NZ, .ClearObject                                             ; переход, если младший байт компоненты отличается от 80, освободить запись

                CP (IY + FActionRecord.Components.Component0.High)
                JR Z, .BeginEffects                                             ; переход, если оба байта равны 80, закончить обход объектов

                ; установка заголовка доступной записи и признака однократного пропуска.
.ClearObject    LD (IY + FActionRecord.Components.Component0.Low), #00
                LD (IY + FActionRecord.Components.Component0.High), #80
                LD (IY + FActionRecord.ReuseByte), ActionReuseConst.SkipOnce
                JR .NextObject

                ; -----------------------------------------
                ; освобождение записей эффектов
                ; выбор позиции до первого эффекта.
.BeginEffects   LD IX, ActionBankedCallbackState.ContextBase
                LD DE, FVisualEffect
.NextEffect     ADD IX, DE
                ; проверка знака полного байта State до очистки текущего эффекта.
                LD A, (IX + FVisualEffect.State)
                AND A
                JP M, .CopyContext                                              ; переход, если State отрицателен, закончить обход эффектов

                ; освобождение записи эффекта без изменения остальных полей.
                LD (IX + FVisualEffect.State), #00
                JR .NextEffect

                ; -----------------------------------------
                ; перенос ключа и запись опкода
                ; копирование двух слов ключа и связанного байта в активный контекст.
.CopyContext    LD HL, (ActionOtherContext.Value.OtherFirst)
                LD (ActionParameterSeeds.Value.SeedFirst), HL
                EX DE, HL
                LD HL, (ActionOtherContext.Value.OtherSecond)
                LD (ActionParameterSeeds.Value.SeedSecond), HL
                LD A, (ActionContextIndex.Value.PlanetIndex)
                LD (ActionParameterSeeds.Value.StepControl), A
                ; расчёт трёхбитной свёртки четырёх байтов двух слов.
                LD A, L
                XOR H
                XOR E
                XOR D
                AND ControlsResetFlightConst.FoldMask
                LD C, A
                JR NZ, .StoreOpcode                                             ; переход, если свёртка ненулевая, сохранить её как байт опкода

                LD C, ControlsResetFlightConst.ZeroFoldOpcode
.StoreOpcode    LD A, C
                ; обновление опкода планировщика в общей RAM, байт непосредственного операнда остаётся прежним.
                LD (Action.ScheduleSpawn.OpcodeGate), A
                ; -----------------------------------------
                ; JP Controls.BuildAndActivateParameters.Entry, продолжение в BuildAndActivateParameters.asm

                ; -----------------------------------------
                endmodule
                endmodule
