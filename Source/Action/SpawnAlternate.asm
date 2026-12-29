                module Action
                module SpawnAlternate
                ; проверка [непрерывные кадры и слово потока 0](../../Docs/ActionContinuousKeyClip.md)
                ; изменяемые поля записи [общие параметры обоих создателей](../../Docs/ActionSpawnRecordFinish.md)
                ; документация [алгоритм и проверка](../../Docs/ActionSpawnSchedule.md)
                ; ограничитель [чтение двухбайтового конца шаблона](../../Docs/ActionSpawnPhysicalRows.md#чтение-ограничителя-хвостом-обработчика)
                ; -----------------------------------------
                ; создание записей по шаблону либо по альтернативной ветке планировщика
                ; исходная запись 17, перенесённое ядро 6000..7F8E, смещения #1A96..#1D02
                ; In:
                ;   Entry читает TemplateMode, в шаблонной ветке читает координаты и зерно из общего состояния
                ;   TemplateMode и ThirdGate доступны для записи, сохранённое слово задано операндом CheckSavedWord+1
                ;   CheckDistance принимает слово потока 0 в HL, SetCountdown принимает счётчик в A и младший байт сохранённого слова в E
                ;   доступны список FActionRecord, оригинальные шаблоны, банки 0, 1, 3 и 4, порт 7FFD разблокирован
                ; Out:
                ;   Entry создаёт записи класса #12 по строкам шаблона либо проверяет сохранённое слово
                ;   CheckDistance выбирает Entry, возврат или альтернативное создание, SetCountdown сохраняет счётчик и выбирает параметры альтернативной записи
                ;   BuildRandom при успехе передаёт IX на FinishSpawnRecord.ReadHeader, при отсутствии записи возвращается
                ; Corrupt:
                ;   HL, DE, BC, AF, HL', DE', BC', AF', IX, IY, R, рабочие записи, операнды кода, состояния потоков, 7FFD
                ; Note:
                ;   авторский STATTB задаёт блоки станции, IST1..IST15 выбирают St1..St15, байтовый IST16=00 выбирает KN01pol1 вместо St16
                ;   при входе в шаблонный цикл EXX выполняется на каждой успешной аллокации, поиск перед обменом заменяет DE на #0040
                ;   при переполнении помечается запись, первые две суммы успевают записаться, дальнейшие строки не обрабатываются
                ;   четыре исходных участка проверены отдельно, дополнительный режим исполняет BuildRandom до внешнего возврата через класс 0 либо 6
                ;   в 1728 дополнительных сценариях фаза класса сверена по регистрам кроме T, всей RAM и кратности записей
                ;   префикс сверяет запись, эффекты, потоки и OUT, все его регистры и вся RAM независимо не сопоставлялись
                ;   в этих сценариях хвост созданной записи 27..3F не читается и сохраняется, его глобальное назначение остаётся открытым
                ;   полный шаблонный Entry отдельно исполнен в 3072 сценариях всех 16 исходных шаблонов, включая отказ и пропуск FF
                ;   при отказе TemplateMode и ThirdGate уже равны 1, операнд InitialReuse+3 сохраняет 16, при создании он обнуляется
                ;   шаблонная серия сверяет весь пул, SP, IX, AF и успешные HL, DE, BC, остальные регистры и вся RAM независимо не сопоставлялись
                ;   ветка Entry с сохранённым словом отдельно исполнена в 1728 сценариях создания и 1536 ранних отказах
                ;   при отказах проверены все регистры кроме T, точный R, вся RAM и отсутствие записей и OUT
                ;   при TemplateMode ненулевом ThirdGate сохраняется, после допуска счётчик получает FF, затем 5 плюс младшие два бита слова
                ;   в серии Entry слово задано до входа, полные регистры и RAM принятого префикса независимо не сопоставлялись
                ;   писатель CheckDistance отдельно доведён до создания и возврата в 5184 сценариях трёх профилей расстояния
                ;   локальный CheckDistance проверяет abs(floor(координата станции / 256)) < 112 по всем трём осям
                ;   197337 сценариев до Entry или CheckStream сверены по прямому условию, записи слова потока 0, SP и приращению R
                ;   близкий профиль сохраняет Stream1, профили с третьей компонентой 112 и минус 112 исполняют генератор с равными байтами результата
                ;   перед выбором модели и класса R прочитан через 50, 110 либо 117 M1 от CheckDistance для проверенных профилей
                ;   происхождение входного HL из игрового потока 0, аппаратные IRQ и нативный игровой цикл этими составными сериями не доказаны
                ;   в двух непрерывных профилях по 64 кадра модель с подменой TR-DOS проследила слово Stream0 из NextRandomWord0 через ScheduleSpawn в CheckDistance и CheckSavedWord+1
                ; -----------------------------------------
                ; проверка шаблонного режима перед выбором очередной группы.
Entry:          LD A, (ActionGlyphIndicatorState.Control.TemplateMode)
                AND A
                JP NZ, Action.SpawnAlternate.CheckSavedWord                     ; переход, если TemplateMode ненулевой, шаблон не читать

                ; -----------------------------------------
                ; подготовка координат и выбор станционного шаблона
                ; сохранение трёх слов с шагом три в другом наборе до банкового вызова генератора
                LD BC, (ActionWorkVector.Value.Component2.LowWord)
                LD DE, (ActionWorkVector.Value.Component1.LowWord)
                LD HL, (ActionWorkVector.Value.Component0.LowWord)
                LD A, #01
                ; включение режима до поиска первой доступной записи шаблонной группы.
                LD (ActionGlyphIndicatorState.Control.TemplateMode), A
                LD (ActionGlyphIndicatorState.Control.ThirdGate), A
                EXX
                LD A, ActionSpawnTemplateConst.FirstReuse
                ; установка особого ReuseByte только для первой успешно созданной записи группы
                LD (ActionSpawnState.InitialReuse), A
                ; чтение двух слов зерна и управляющего байта BuildSeededIndices
                LD HL, (ActionParameterSeeds.Value.SeedFirst)
                LD DE, (ActionParameterSeeds.Value.SeedSecond)
                LD A, (ActionParameterSeeds.Value.StepControl)
                EX AF, AF'
                LD A, ActionBankPage.Controls
                CALL Action.SelectMemoryPage.Entry
                EX AF, AF'
                CALL Controls.BuildSeededIndices.Entry
                LD A, ActionBankPage.Runtime
                CALL Action.SelectMemoryPage.Entry
                ; расчёт байтового смещения двухбайтового указателя по результату генератора от 1 до 16
                DEC L
                LD H, #00
                ADD HL, HL
                LD DE, ActionSpawnTemplates.Seed00
                ADD HL, DE
                LD A, (HL)
                INC HL
                LD IXL, A
                LD A, (HL)
                LD IXH, A
                ; -----------------------------------------
                ; -----------------------------------------
                ; создание записи по текущей строке шаблона
                ; поиск записи для очередной восьмибайтовой строки шаблона.
NextTemplate:   CALL Action.FindReusableRecord.Entry
                RET Z                                                           ; выход, если поиск дошёл до маркера конца

                ; выбор координатного набора, поиск уже заменил DE прежнего активного набора на размер записи
                EXX
                ; сохранение трёх координат для общего выхода, дополнительная копия BC нужна для третьей суммы
                PUSH HL
                PUSH DE
                PUSH BC
                PUSH BC
                ; расчёт первой знаковой суммы без входного переноса, A=1 накапливает отсутствие переполнений
                LD C, (IX + FSpawnTemplateRow.Delta0)
                LD B, (IX + FSpawnTemplateRow.Delta0 + 1)
                XOR A
                INC A
                ADC HL, BC
                JP PO, Action.SpawnAlternate.StoreFirst                         ; переход, если первая знаковая сумма не переполнилась

                ; сброс накопленного признака успеха, первая сумма всё равно будет записана
                XOR A
StoreFirst:     LD (IY + FActionRecord.Components.Component0.Low), L
                LD (IY + FActionRecord.Components.Component0.High), H
                ; расчёт второй суммы, OR A очищает Carry и сохраняет прежний признак в A
                EX DE, HL
                LD C, (IX + FSpawnTemplateRow.Delta1)
                LD B, (IX + FSpawnTemplateRow.Delta1 + 1)
                OR A
                ADC HL, BC
                JP PO, Action.SpawnAlternate.StoreSecond                        ; переход, если вторая знаковая сумма не переполнилась

                ; сброс признака успеха при переполнении второй суммы, ноль уже не станет единицей
                XOR A
StoreSecond:    LD (IY + FActionRecord.Components.Component1.Low), L
                LD (IY + FActionRecord.Components.Component1.High), H
                ; расчёт третьей суммы по дополнительной копии исходного BC, три слова рамки остаются в стеке
                POP HL
                LD C, (IX + FSpawnTemplateRow.Delta2)
                LD B, (IX + FSpawnTemplateRow.Delta2 + 1)
                OR A
                ADC HL, BC
                JP PO, Action.SpawnAlternate.CheckOverflow                      ; переход, если третья знаковая сумма не переполнилась

                ; сброс признака при переполнении третьей суммы, её результат ещё не записан
                XOR A
CheckOverflow:  OR A
                JR Z, Action.SpawnAlternate.ReleaseRecord                       ; переход, если хотя бы одна знаковая сумма переполнилась

                ; сохранение третьей координаты допускается только при трёх знаковых суммах без переполнения
                LD (IY + FActionRecord.Components.Component2.Low), L
                LD (IY + FActionRecord.Components.Component2.High), H
                ; перенос селектора модели и первой фазы из строки в создаваемую запись
                LD A, (IX + FSpawnTemplateRow.ModelOffset)
                LD (IY + FActionRecord.ModelOffset), A
                LD A, (IX + FSpawnTemplateRow.OffsetPhase1)
                LD (IY + FActionRecord.OffsetPhase1), A
                ; подготовка класса 12 в состоянии 09 без связей, с исходными кодами FF у трёх полей
                XOR A
                LD (IY + FActionRecord.OffsetPhase0), A
                LD (IY + FActionRecord.OffsetPhase2), A
                LD (IY + FActionRecord.StateCode), ActionSpawnTemplateConst.StartState
                LD (IY + FActionRecord.LinkedIndex), A
                LD (IY + FActionRecord.LinkFlags), A
                LD (IY + FActionRecord.Phase0OrLink), A
                LD (IY + FActionRecord.Phase2OrTarget), A
                LD (IY + FActionRecord.OffsetScaleLow), A
                ; нулевая инициализация Unknown11 записи класса #12, универсальный таймер здесь не задан.
                ; все 16 исходных шаблонов проверены от Entry до первого полного UpdateObjects, прежний байт заменён нулём.
                ; в проверенных цепочках State09, State0A и State0B поле родителя не читается и не изменяется.
                ; State0B задаёт ребёнку собственный порог #46, нулевой байт родителя не переносится.
                ; полный обход с обработкой детей также проверен, это ограниченные профили, не все игровые состояния.
                ; разбор [Unknown11 класса 12 и границы проверки](../../Docs/ActionObjectRecords.md#unknown11-у-класса-12-в-state09)
                ; проверка [происхождение нуля](../../Docs/ActionObjectRecords.md#источник-нулевого-unknown11-шаблонного-класса-12)
                ; проверка [полный обход списка](../../Docs/ActionObjectRecords.md#полный-обход-updateobjects-в-той-же-цепочке)
                ; при штатном появлении ST16k ноль заменяет прежний SpawnField11 из повторно выделенного слота, [трасса стыковки](../../Docs/ActionStationTransfer.md#стыковка-с-st16k-после-гиперперехода).
                LD (IY + FActionRecord.Unknown11), A
                ; повтор исходной записи OffsetScaleLow сохраняется, алгоритм не сокращается
                LD (IY + FActionRecord.OffsetScaleLow), A
                LD (IY + FActionRecord.ClassCode), ActionSpawnTemplateConst.ClassCode
                LD (IY + FActionRecord.EffectReserve), ActionSpawnTemplateConst.StartReserve
                LD (IY + FActionRecord.MissileDelay), ActionSpawnTemplateConst.MissileDelay
                LD (IY + FActionRecord.LinkOverride), ActionSpawnTemplateConst.NoOverride
                LD (IY + FActionRecord.SavedStateCode), A
                LD (IY + FActionRecord.PhaseMoveTimer), A
                assert $ + 3 == ActionSpawnState.InitialReuse
InitialReuse:   LD (IY + FActionRecord.ReuseByte), ActionSpawnTemplateConst.FirstReuse
                ; обновление операнда для остальных строк, после первого успеха их ReuseByte будет нулевым
                LD (ActionSpawnState.InitialReuse), A
                ; TargetCodeStep прежнего владельца не сбрасывается, при #A9 он выбирает длину блока
                ; проверка [повторное выделение Record07 после ракеты](../../Docs/ActionObjectRecords.md#повторное-выделение-record07-после-ракеты)
                LD (IY + FActionRecord.OffsetScaleHigh), A
                ; расчёт адреса следующей строки с шагом ровно восемь байтов
                LD BC, FSpawnTemplateRow
                ADD IX, BC
                ; чтение только EndCode следующей строки, младший байт ограничителя не участвует
                LD A, (IX + FSpawnTemplateEnd.EndCode)
                ; проверка числового кода конца, другие значения продолжают шаблонный цикл
                CP ActionSpawnTemplateConst.EndCode
RestorePairs:   POP BC
                POP DE
                POP HL
                RET Z                                                           ; выход, если обнаружен конец шаблона либо запись помечена после переполнения

                JP Action.SpawnAlternate.NextTemplate

                ; пометка освобождает текущую запись, её Component0 становится 8000, ReuseByte становится FF
                ; MarkIYRecordForReuse сохраняет Z от проверки A, поэтому RestorePairs завершит всю группу
ReleaseRecord:  CALL Action.MarkIYRecordForReuse.Entry
                JR Action.SpawnAlternate.RestorePairs

                ; -----------------------------------------
                ; сохранение слова потока 0 и проверка покомпонентной близости к станции
CheckDistance:  LD (Action.SpawnAlternate.CheckSavedWord + 1), HL
                ; получение знакового старшего слова координаты X станции
                LD HL, (ActionWorkVector.Value.Component0.LowWord + 1)
                LD A, H
                OR A
                JP P, Action.SpawnAlternate.FirstAbs                            ; переход, если первое слово неотрицательно

                ; расчёт модуля первого слова в 16 битах, для 8000 сохраняется модуль 8000
                CPL
                LD H, A
                LD A, L
                CPL
                LD L, A
                INC HL
                LD A, H
FirstAbs:       LD B, L
                LD C, A
                ; получение знакового старшего слова координаты Y, BC хранит младший и старший байты модуля X
                LD HL, (ActionWorkVector.Value.Component1.LowWord + 1)
                LD A, H
                OR A
                JP P, Action.SpawnAlternate.SecondAbs                           ; переход, если второе слово неотрицательно

                ; расчёт модуля второго слова, переполнение знакового отрицания 8000 не скрывается
                CPL
                LD H, A
                LD A, L
                CPL
                LD L, A
                INC HL
                LD A, H
SecondAbs:      LD E, L
                ; объединение старших байтов модулей, E сохраняет младший байт второго модуля
                OR C
                LD C, A
                ; получение знакового старшего слова координаты Z
                LD HL, (ActionWorkVector.Value.Component2.LowWord + 1)
                LD A, H
                OR A
                JP P, Action.SpawnAlternate.CheckMagnitudes                     ; переход, если третье слово неотрицательно

                ; расчёт модуля третьего слова по модулю 65536
                CPL
                LD H, A
                LD A, L
                CPL
                LD L, A
                INC HL
                LD A, H
CheckMagnitudes:OR C
                JR NZ, Action.SpawnAlternate.CheckStream                        ; переход, если старший байт хотя бы одного модуля ненулевой

                ; проверка трёх младших байтов допустима после подтверждения нулевых старших байтов
                LD A, L
                CP #70
                JR NC, Action.SpawnAlternate.CheckStream                        ; переход, если третий модуль не меньше #70

                LD A, E
                CP #70
                JR NC, Action.SpawnAlternate.CheckStream                        ; переход, если второй модуль не меньше #70

                LD A, B
                CP #70
                JR NC, Action.SpawnAlternate.CheckStream                        ; переход, если первый модуль не меньше #70

                ; все три модуля строго меньше 112, поток 1 не продвигается
                JP Action.SpawnAlternate.Entry

                ; проверка совпадения байтов следующего слова потока 1.
CheckStream:    CALL Action.NextRandomWord1.Entry
                LD A, H
                XOR L
                RET NZ                                                          ; выход, если байты слова потока 1 различаются

                ; проверка старшего байта 23 и изменяемого нижнего предела SavedLowLimit.
CheckSavedWord: LD DE, #0000
                LD A, D
                CP #23
                RET NZ                                                          ; выход, если старший байт сохранённого слова отличается от #23

                LD A, E
                ; проверка изменяемого нижнего предела только при совпавшем старшем байте сохранённого слова
                CP #F2
                RET C                                                           ; выход, если младший байт сохранённого слова меньше текущего SavedLowLimit

                LD A, #FF
                ; обновление счётчика и при отрицательном входе двух операндов модели и класса.
SetCountdown:   LD (Action.ScheduleSpawn.OpcodeGate + 1), A
                AND A
                JP P, Action.SpawnAlternate.BuildRandom                         ; переход, если входной счётчик неотрицателен, параметры оставить прежними

                ; расчёт задержки от 5 до 8 по двум младшим битам сохранённого E
                LD A, E
                AND #03
                ADD A, #05
                LD (Action.ScheduleSpawn.OpcodeGate + 1), A
                ; выбор связанной пары параметров по одному считанному биту R, RRA переносит его в Carry
                LD A, R
                RRA
                LD A, #20
                JR C, Action.SpawnAlternate.StoreModelBias                      ; переход, если считанный младший бит R установлен, сохранить прибавку #20

                LD A, #00
StoreModelBias: LD (ActionSpawnState.ModelBias), A
                ; LD и запись прибавки не меняют Carry, тот же выбор задаёт класс 0 либо 6
                LD A, #06
                JR C, Action.SpawnAlternate.StoreClass                          ; переход, если считанный младший бит R установлен, сохранить класс 6

                LD A, #00
StoreClass:     LD (ActionSpawnState.ClassCode), A
                ; поиск свободной записи для альтернативного объекта.
BuildRandom:    CALL Action.FindReusableRecord.Entry
                RET Z                                                           ; выход, если поиск свободной записи дошёл до маркера конца

                ; преобразование принятого адреса IY в IX для общих полей создаваемой записи
                PUSH IY
                POP IX
                ; выбор одного из восьми селекторов 40..5C, изменяемая прибавка расширяет набор до 60..7C
                CALL Action.NextRandomWord7.Entry
                LD A, L
                XOR H
                AND #1C
                OR #40
                assert $ + 1 == ActionSpawnState.ModelBias
                ADD A, #00
                LD (IX + FActionRecord.ModelOffset), A
                LD L, A
                LD (IX + FActionRecord.Phase2OrTarget), #64
                ; чтение ScaleExponent выбранной модели, сохранить H для поля Mode малого эффекта
                LD A, L
                CALL Action.ReadObjectHeaderWord.Entry
                LD A, H
                PUSH AF
                ; расчёт третьей координаты знаковым делением слова потока 4 на два с округлением вниз
                CALL Action.NextRandomWord4.Entry
                SRA H
                RR L
                LD (IX + FActionRecord.Components.Component2.Low), L
                LD (IX + FActionRecord.Components.Component2.High), H
                PUSH HL
                ; расчёт второй координаты по следующему слову того же потока, повторное чтение меняет состояние
                CALL Action.NextRandomWord4.Entry
                SRA H
                RR L
                LD (IX + FActionRecord.Components.Component1.Low), L
                LD (IX + FActionRecord.Components.Component1.High), H
                PUSH HL
                ; расчёт первой координаты по третьему последовательному слову потока 4
                CALL Action.NextRandomWord4.Entry
                SRA H
                RR L
                LD (IX + FActionRecord.Components.Component0.Low), L
                LD (IX + FActionRecord.Components.Component0.High), H
                ; восстановление координат эффекта в HL, DE, BC и показателя масштаба в альтернативном A
                POP DE
                POP BC
                POP AF
                EX AF, AF'
                LD A, #1A
                EXX
                LD HL, Voxel.CreateSmallEffect.Entry
                CALL Action.DispatchBank3Callback.Entry
                ; включение кадрового обхода после попытки создания эффекта, даже если его пул заполнен
                LD A, #01
                LD (ActionVisualEffectListState.Enabled), A
                ; проверка минимального остатка кадров, больший срок сохраняется
                LD A, (ActionVisualEffectListState.Frames)
                CP #1A
                JR NC, Action.SpawnAlternate.SetOffsets                         ; переход, если остаток кадров обхода не меньше 26

                LD A, #1A
                LD (ActionVisualEffectListState.Frames), A
                ; расчёт начальных смещений по потокам 9 и 10.
SetOffsets:     LD (IX + FActionRecord.OffsetPhase0), #00
                ; расчёт OffsetPhase1 как H плюс или минус младшие два бита L по знаку L
                CALL Action.NextRandomWord9.Entry
                LD A, L
                AND #03
                BIT 7, L
                JR Z, Action.SpawnAlternate.StoreOffset                         ; переход, если бит 7 младшего байта потока 9 сброшен, смещение не отрицать

                NEG
StoreOffset:    ADD A, H
                LD (IX + FActionRecord.OffsetPhase1), A
                ; расчёт OffsetPhase2 в диапазоне 0..31 по младшим битам следующего потока
                CALL Action.NextRandomWord10.Entry
                LD A, L
                AND #1F
                LD (IX + FActionRecord.OffsetPhase2), A
                ; продвижение потока 12 сохраняется, пересечение непересекающихся масок 55 и 2A обнуляет L
                CALL Action.NextRandomWord12.Entry
                LD A, L
                AND #55
                LD L, A
                LD A, H
                AND #2A
                AND L
                LD L, A
                ; установка порога связанной атаки для классов 0 и 6, нулевой L не вносит случайной добавки
                ; [два порога планировщика и первое чтение](../../Docs/ActionSpawnSchedule.md#совместное-условие-двух-порогов)
                ; для индексов построителя H=0..3 таблица даёт #37+C, для H=4 даёт #73+C, C=0..15
                ; [порог после установки параметров](../../Docs/ActionObjectRecords.md#порог-после-установки-параметров)
                LD A, (ActionApplyParametersState.SpawnField11)
                OR L
                LD (IX + ActionRecordRole.AttackThreshold), A
                ; продвижение потока 2 и установка исходных параметров выбранного класса
                CALL Action.NextRandomWord2.Entry
                assert $ + 3 == ActionSpawnState.ClassCode
                LD (IX + FActionRecord.ClassCode), #00
                LD (IX + FActionRecord.LinkFlags), #00
                LD (IX + FActionRecord.MissileDelay), #00
                LD (IX + FActionRecord.LinkOverride), #FF
                LD (IX + FActionRecord.LinkedIndex), #FF
                ; сохранение прежнего слова потока 3 в двух полях до его последующего продвижения
                LD HL, (ActionRandomStreams.Stream3.LowWord)
                LD (IX + FActionRecord.Phase0OrLink), L
                LD (IX + FActionRecord.LocalPhase1), H
                ; расчёт кандидата EffectReserve объединением байта потока 13 с параметром SpawnValueMask
                CALL Action.NextRandomWord13.Entry
                LD A, (ActionApplyParametersState.SpawnValueMask)
                OR L
                LD L, A
                LD A, (ActionApplyParametersState.SpawnValueCap)
                LD H, A
                LD A, L
                ; проверка строгой верхней границы SpawnValueCap, при нулевом пределе замена даст FF
                CP H
                JR C, Action.SpawnAlternate.StoreLimit                          ; переход, если кандидат EffectReserve меньше SpawnValueCap

                ; замена недопустимого кандидата на предел минус один по модулю 256
                LD A, H
                DEC A
StoreLimit:     LD (IX + FActionRecord.EffectReserve), A
                ; подготовка масштаба 0020, нулевого таймера движения и отсутствия ближайшей записи
                LD (IX + FActionRecord.OffsetScaleLow), #20
                XOR A
                LD (IX + FActionRecord.OffsetScaleHigh), A
                LD (IX + FActionRecord.PhaseMoveTimer), A
                LD (IX + FActionRecord.ProximityIndex), #FF
                LD (IX + FActionRecord.ProximityClass), #FF
                ; обнуление байта свёртки потока 3 перед продвижением, ранее сохранённые поля остаются прежними
                LD (ActionRandomStreams.Stream3.FoldByte), A
                CALL Action.NextRandomWord3.Entry
                ; сохранение текущего StateCode до завершающей инициализации и диспетчера класса
                LD A, (IX + FActionRecord.StateCode)
                LD (IX + FActionRecord.SavedStateCode), A
                ; расчёт ReuseByte как следующего младшего полубайта R с переходом 15 в ноль
                LD A, R
                AND #0F
                INC A
                AND #0F
                LD B, A
                LD (IX + FActionRecord.ReuseByte), B
                JP Action.FinishSpawnRecord.ReadHeader

                endmodule
                endmodule
