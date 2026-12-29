                module Action
                module ScheduleSpawn
                ; документация [алгоритм и проверка](../../Docs/ActionSpawnSchedule.md)
                ; -----------------------------------------
                ; генерируемые пороги [писатель и проверка](../../Docs/ControlsParameterTables.md)
                ; планирование создания объекта, выбор класса, модели и начальных координат
                ; исходная запись 17, перенесённое ядро 6000..7F8E, смещения #1D95..#2010
                ; In:
                ;   при исходном OpcodeGate=#3E Entry читает операнды фазы, счётчика и порога, аргументы в регистрах не нужны
                ;   при OpcodeGate=#02 и нулевом байте счётчика BC задаёт адрес записи повёрнутой фазы после допуска RET NC
                ;   доступны список FActionRecord, рабочий вектор, таблицы класса и модели, банки 0, 1, 3 и 4 и незаблокированный 7FFD
                ; Out:
                ;   фаза определяет ранний возврат, переход на SpawnAlternate или попытку выделения записи
                ;   после выделения задаются класс, модель, координаты и начальные поля, управление передаётся в FinishSpawnRecord
                ;   ветка BuildPosition без числа целей пропускает изменение индекса, при ненулевом числе проверяет индекс и вызывает шаг к выбранной цели
                ; Corrupt:
                ;   HL, DE, BC, AF, HL', DE', BC', AF', IX, IY, R, рабочие записи, операнды кода, состояния потоков, 7FFD
                ; Note:
                ;   договор основного алгоритма относится к исходному OpcodeGate=#3E, ResetFlightContext меняет границы команд
                ;   StartFlight вызывает BuildAndActivateParameters по DE0A после писателя DE07, этот вызов не выполняет свёртку и запись OpcodeGate префиксом ResetFlightContext
                ;   варианты входа [opcode из свёртки ключа](../../Docs/ModifiedOpcodeDomains.md#opcode-планировщика-из-свёртки-ключа)
                ;   для #02 модель подтвердила запись #80 при заданном BC=#688B, штатное получение такого BC не доказано
                ;   остальные изменённые opcode и ненулевой байт счётчика требуют отдельного договора исполнения
                ;   класс 3 недостижим только при исходных равных порогах #50, BuildParameterTables меняет все девять порогов, класс 8 проверяет #9B82
                ;   исходный выбор класса ограничивает C значениями 0..8 независимо от девяти байтов порогов CP
                ;   при исходных указателях и парах этих классов ModelOffset кратен четырём, ближний вариант с прибавлением 2 остаётся чётным
                ;   прямой вход SelectModel с подставленным классом 9 и более поздние писатели ModelOffset этим выводом не охвачены
                ;   доказательство [домен модели и копирования](../../Docs/ActionObjectStreamStorage.md#диапазон-выбора-модели-после-ограничения-класса)
                ;   BuildPosition зацикливается, если все три компоненты равны 0 или #8000, игровая достижимость не установлена
                ;   модели разделяют точки входа, полный выход регистров после диспетчера, IRQ и нативный игровой запуск не проверены
                ; -----------------------------------------
                ; вращение фазового операнда и проверка прежнего младшего бита.
                assert $ + 1 == ActionSpawnState.SpawnPhase
Entry:          LD A, #80
                RRCA
                LD (ActionSpawnState.SpawnPhase), A
                RET NC                                                          ; выход, если прежний младший бит фазы равен нулю

                NOP
                ; загрузка исходного счётчика, ResetFlightContext может заменить опкод по этому адресу.
                ; после INC BC или INC B сам счётчик может читать или менять байт по координатам последней записи радара
                ; [адрес из координат радара](../../Docs/ActionArchivedFileEnd.md#адрес-из-координат-радара)
OpcodeGate:     LD A, #00
                ; проверка счётчика после вычитания по модулю 256, при исходном LD A допускаются прежние коды #01..#80
                DEC A
                JP P, Action.SpawnAlternate.SetCountdown                        ; переход, если уменьшенный счётчик неотрицателен

                ; продвижение потока 0 только после допуска фазой и отказа ветви уменьшенного счётчика
                CALL Action.NextRandomWord0.Entry
                LD A, L
                ; проверка изменяемого SpawnLowLimit, исходное FD допускает к поиску только младшие байты FD..FF
                CP #FD
                JP C, Action.SpawnAlternate.CheckDistance                       ; переход, если младший байт потока 0 ниже порога

                ; поиск доступной записи до выбора класса, при отказе случайный поток 2 не меняется
                CALL Action.FindReusableRecord.Entry
                RET Z                                                           ; выход, если поиск свободной записи дошёл до маркера конца

                ; -----------------------------------------
                ; выбор класса по случайному старшему байту и табличной поправке
                ; перенос адреса записи в IX и сохранение прежнего HL до чтения нового случайного слова
                PUSH IY
                POP IX
                PUSH HL
                ; сохранение H потока 2 при получении максимума свёрнутых старших байтов в L
                CALL Action.NextRandomWord2.Entry
                CALL Action.MaxFoldedVectorHigh.Entry
                ; расчёт индекса 0..31 по максимуму 0..127, это свёртка старших байтов, не модуль всего вектора
                LD A, L
                SRL A
                SRL A
                LD D, #99
                LD E, A
                LD A, (DE)
                ; сохранение полного табличного байта в D для дальнейшего выбора способа размещения
                LD D, A
                ; расчёт поправки как младших трёх битов старшей тетрады табличного байта
                RRCA
                RRCA
                RRCA
                RRCA
                AND #07
                LD C, #00
                ; расчёт отрицательной разности для насыщения, при H не больше поправки выбирается ноль
                SUB H
                JR C, Action.ScheduleSpawn.CheckClassZero                       ; переход, если старший байт потока 2 больше поправки

                XOR A
                ; преобразование разности в max(0, H минус поправка), только класс 0 использует эту величину
CheckClassZero: NEG
                ; проверка первого изменяемого порога, последующий LD A, H сохраняет Carry этого сравнения
                CP #0A
                LD A, H
                NOP
                JR C, Action.ScheduleSpawn.CheckClassEight                      ; переход, если скорректированное значение меньше текущего порога класса 0, выбран класс 0

                ; проверка остальных восьми порогов по исходному H потока 2, порядок соответствует приоритету классов
                ; все девять операндов CP переписывает BuildParameterTables, равенство двух исходных 50 не является инвариантом
                CP #43
                LD C, #01
                JR C, Action.ScheduleSpawn.CheckClassEight                      ; переход, если старший байт потока меньше текущего порога класса 1, выбран класс 1

                CP #50
                LD C, #02
                JR C, Action.ScheduleSpawn.CheckClassEight                      ; переход, если старший байт потока меньше текущего порога класса 2, выбран класс 2

                CP #50
                LD C, #03
                JR C, Action.ScheduleSpawn.CheckClassEight                      ; переход, если старший байт потока меньше текущего порога класса 3, выбран класс 3

                CP #5A
                LD C, #04
                JR C, Action.ScheduleSpawn.CheckClassEight                      ; переход, если старший байт потока меньше текущего порога класса 4, выбран класс 4

                CP #5E
                LD C, #05
                JR C, Action.ScheduleSpawn.CheckClassEight                      ; переход, если старший байт потока меньше текущего порога класса 5, выбран класс 5

                CP #63
                LD C, #06
                JR C, Action.ScheduleSpawn.CheckClassEight                      ; переход, если старший байт потока меньше текущего порога класса 6, выбран класс 6

                CP #6B
                LD C, #07
                JR C, Action.ScheduleSpawn.CheckClassEight                      ; переход, если старший байт потока меньше текущего порога класса 7, выбран класс 7

                CP #70
                LD C, #08
                JR C, Action.ScheduleSpawn.CheckClassEight                      ; переход, если старший байт потока меньше текущего порога класса 8, выбран класс 8

                ; отказ по всем порогам, снятие сохранённого HL в DE уравновешивает стек
                POP DE
                RET

                ; проверка отдельного запрета только для числового класса 8
CheckClassEight:LD A, C
                CP #08
                JR NZ, Action.ScheduleSpawn.SelectModel                         ; переход, если выбран класс, отличный от 8

                LD A, (ActionGlyphIndicatorState.Control.ThirdGate)
                OR A
                JR Z, Action.ScheduleSpawn.SelectModel                          ; переход, если ThirdGate равен нулю и разрешает класс 8

                ; отказ из-за ThirdGate, выбранная свободная запись не инициализируется этим путём
                POP DE
                RET

                ; -----------------------------------------
                ; -----------------------------------------
                ; запись класса и выбор одной из восьми пар по младшим трём битам R.
                ; штатный селектор передаёт только классы 0..8, граница требует сохранного пути выбора и исходных таблиц
SelectModel:    LD (IX + FActionRecord.ClassCode), C
                ; расчёт смещения двухбайтового указателя, C остаётся удвоенным классом для последующих развилок
                SLA C
                LD B, #00
                LD HL, ActionSpawnModels.Class00
                ADD HL, BC
                LD A, (HL)
                INC HL
                LD H, (HL)
                LD L, A
                ; расчёт смещения пары как 2 умножить на младшие три бита R, это выборка R в данной точке исполнения
                LD A, R
                AND #07
                RLA
                ADD A, L
                LD L, A
                LD A, H
                ADC A, #00
                LD H, A
                ; перенос селектора модели и второго байта пары в поля создаваемого объекта
                LD A, (HL)
                LD (IX + FActionRecord.ModelOffset), A
                INC HL
                LD L, (HL)
                LD (IX + FActionRecord.Phase2OrTarget), L
                ; возврат полного табличного байта в H и сохранённого прежнего HL в DE
                LD H, D
                POP DE
                LD L, A
                ; проверка классов 6 и 7, они обходят дальнейшее сравнение размещения и всегда создают малый эффект
                LD A, (IX + FActionRecord.ClassCode)
                CP #06
                JR Z, Action.ScheduleSpawn.CreateEffect                         ; переход, если класс равен 6

                CP #07
                JR Z, Action.ScheduleSpawn.CreateEffect                         ; переход, если класс равен 7

                ; расчёт байтовой величины 80 минус табличный байт, обе разности выполняются по модулю 256
                LD A, #80
                SUB H
                LD H, A
                ; расчёт порога размещения по старшему байту прежнего HL, деление здесь беззнаковое
                LD A, #80
                SUB D
                SRL A
                ADD A, #19
                ; проверка выбора TryNearby, H теперь содержит разность, а не исходный табличный байт
                CP H
                JP C, Action.ScheduleSpawn.TryNearby                            ; переход, если байтовый порог ((#80−D) / 2) + #19 меньше #80−H до замены H

                ; проверка класса 8 по сохранённому удвоенному коду, этот класс также направляется в TryNearby
                LD A, C
                CP #10
                JP Z, Action.ScheduleSpawn.TryNearby                            ; переход, если удвоенный класс равен #10

                ; -----------------------------------------
                ; чтение ScaleExponent модели и подготовка случайных координат малого эффекта
CreateEffect:   LD A, L
                CALL Action.ReadObjectHeaderWord.Entry
                ; сохранение показателя масштаба в стеке, банковый вызов передаст его в Mode малого эффекта
                LD A, H
                PUSH AF
                ; расчёт третьей координаты как знаковой половины слова потока 4 с округлением вниз
                CALL Action.NextRandomWord4.Entry
                SRA H
                RR L
                LD (IX + FActionRecord.Components.Component2.Low), L
                LD (IX + FActionRecord.Components.Component2.High), H
                PUSH HL
                ; расчёт второй координаты по потоку 1, это другой поток, чем в SpawnAlternate
                CALL Action.NextRandomWord1.Entry
                SRA H
                RR L
                LD (IX + FActionRecord.Components.Component1.Low), L
                LD (IX + FActionRecord.Components.Component1.High), H
                PUSH HL
                ; расчёт первой координаты по потоку 5
                CALL Action.NextRandomWord5.Entry
                SRA H
                RR L
                LD (IX + FActionRecord.Components.Component0.Low), L
                LD (IX + FActionRecord.Components.Component0.High), H
                ; передача трёх координат через альтернативный набор, показатель модели через альтернативный AF
                POP DE
                POP BC
                POP AF
                EX AF, AF'
                LD A, #1A
                EXX
                LD HL, Voxel.CreateSmallEffect.Entry
                CALL Action.DispatchBank3Callback.Entry
                ; включение кадрового обхода после попытки создания эффекта независимо от свободного места
                LD A, #01
                LD (ActionVisualEffectListState.Enabled), A
                ; проверка остатка кадров, срок меньше 26 увеличивается до 26, больший срок сохраняется
                LD A, (ActionVisualEffectListState.Frames)
                CP #1A
                JR NC, Action.ScheduleSpawn.AimWithEffect                       ; переход, если остаток кадров обхода не меньше 26

                LD A, #1A
                LD (ActionVisualEffectListState.Frames), A
AimWithEffect:  LD (IX + FActionRecord.StateCode), #01
                ; выбор широкой цели и первоначальный шаг объекта после задания состояния движения
                CALL Action.SelectWideTargetAndStep.Entry
                JP Action.FinishSpawnRecord.Entry

                ; проверка режима копирования координат активной записи класса #12.
TryNearby:      LD A, R
                BIT 1, A
                JP Z, Action.ScheduleSpawn.BuildPosition                        ; переход, если считанный бит 1 регистра R сброшен

                ; поиск по прежнему D выполняется до проверки TemplateMode, результат Z здесь не проверяется
                CALL Action.FindRecordByCode.Entry
                LD A, (ActionGlyphIndicatorState.Control.TemplateMode)
                AND A
                JP Z, Action.ScheduleSpawn.BuildPosition                        ; переход, если TemplateMode равен нулю, выбрать общий расчёт позиции

                LD A, (IX + FActionRecord.ClassCode)
                CP #00
                JP Z, Action.ScheduleSpawn.BuildPosition                        ; переход, если создаваемая запись имеет класс 0

                CP #05
                JP NC, Action.ScheduleSpawn.BuildPosition                       ; переход, если создаваемая запись имеет класс не ниже 5

                ; поиск активного объекта класса 12, после успеха IY задаёт источник, IX остаётся создаваемым объектом
                LD D, #12
                CALL Action.FindRecordByCode.Entry
                JR Z, Action.ScheduleSpawn.BuildPosition                        ; переход, если поиск записи класса #12 завершился без совпадения

                ; перенос первой координаты выбранного объекта без случайной добавки
                LD L, (IY + FActionRecord.Components.Component0.Low)
                LD H, (IY + FActionRecord.Components.Component0.High)
                LD (IX + FActionRecord.Components.Component0.Low), L
                LD (IX + FActionRecord.Components.Component0.High), H
                ; расчёт второй координаты как исходной плюс 0180 либо 0280 по свежему младшему биту R
                LD L, (IY + FActionRecord.Components.Component1.Low)
                LD H, (IY + FActionRecord.Components.Component1.High)
                LD A, R
                AND #01
                INC A
                LD D, A
                LD E, #80
                ADD HL, DE
                LD (IX + FActionRecord.Components.Component1.Low), L
                LD (IX + FActionRecord.Components.Component1.High), H
                ; перенос третьей координаты без изменения и подготовка состояния 1 с фазами 40, 00, 00
                LD L, (IY + FActionRecord.Components.Component2.Low)
                LD H, (IY + FActionRecord.Components.Component2.High)
                LD (IX + FActionRecord.Components.Component2.Low), L
                LD (IX + FActionRecord.Components.Component2.High), H
                LD (IX + FActionRecord.StateCode), #01
                LD (IX + FActionRecord.OffsetPhase0), #40
                LD (IX + FActionRecord.OffsetPhase1), #00
                LD (IX + FActionRecord.OffsetPhase2), #00
                JP Action.FinishSpawnRecord.InitParameters

                ; чтение разрядов 23..8 каждой координаты звезды, младшие восемь разрядов в расчёт позиции не входят
BuildPosition:  LD HL, (ActionStarPosition.Value.Component0.LowWord + 1)
                LD DE, (ActionStarPosition.Value.Component1.LowWord + 1)
                LD BC, (ActionStarPosition.Value.Component2.LowWord + 1)
                ; проверка знака первой компоненты, модуль 8000 остаётся 8000 после отрицания
                BIT 7, H
                JR Z, Action.ScheduleSpawn.AbsSecond                            ; переход, если первая компонента неотрицательна

                ; расчёт модуля первой компоненты дополнением и прибавлением единицы
                LD A, L
                CPL
                LD L, A
                LD A, H
                CPL
                LD H, A
                INC HL
AbsSecond:      BIT 7, D
                JR Z, Action.ScheduleSpawn.AbsThird                             ; переход, если вторая компонента неотрицательна

                ; расчёт модуля второй компоненты без изменения остальных слов
                LD A, E
                CPL
                LD E, A
                LD A, D
                CPL
                LD D, A
                INC DE
AbsThird:       BIT 7, B
                JR Z, Action.ScheduleSpawn.ScaleWords                           ; переход, если третья компонента неотрицательна

                ; расчёт модуля третьей компоненты, исходные знаки будут прочитаны повторно из RAM
                LD A, C
                CPL
                LD C, A
                LD A, B
                CPL
                LD B, A
                INC BC
                ; сдвиг модулей в порядке HL, DE, BC до первого установленного старшего бита
                ; при трёх исходных компонентах из множества 0000 и 8000 все слова обнуляются и цикл не завершается
ScaleWords:     SLA L
                RL H
                JP M, Action.ScheduleSpawn.RestoreFirst                         ; переход, если после сдвига установлен бит 15 первого модуля

                SLA E
                RL D
                JP M, Action.ScheduleSpawn.RestoreSecond                        ; переход, если после сдвига установлен бит 15 второго модуля

                SLA C
                RL B
                JP P, Action.ScheduleSpawn.ScaleWords                           ; переход, если после сдвига бит 15 третьего модуля сброшен

                ; откат сдвига третьего слова только при достижении его проверки в последнем проходе
                RR B
                RR C
                AND A
                ; откат второго слова, AND A обеспечивает нулевой входной Carry следующей пары RR
RestoreSecond:  RR D
                RR E
                AND A
                ; откат последнего сдвига затронутых компонент и снятие бита #0200.
RestoreFirst:   RR H
                RR L
                ; снятие разряда 0200 у всех модулей перед восстановлением знаков
                RES 1, B
                RES 1, D
                RES 1, H
                ; проверка исходного знака первой компоненты, вычисленный масштаб сам по себе знак не хранит
                LD A, (ActionStarPosition.Value.Component0.High)
                AND A
                JP P, Action.ScheduleSpawn.SignSecond                           ; переход, если исходная первая компонента неотрицательна

                ; восстановление отрицательного знака первой масштабированной компоненты
                LD A, L
                CPL
                LD L, A
                LD A, H
                CPL
                LD H, A
                INC HL
SignSecond:     LD A, (ActionStarPosition.Value.Component1.High)
                AND A
                JP P, Action.ScheduleSpawn.SignThird                            ; переход, если исходная вторая компонента неотрицательна

                ; восстановление отрицательного знака второй компоненты по исходному старшему байту
                LD A, E
                CPL
                LD E, A
                LD A, D
                CPL
                LD D, A
                INC DE
SignThird:      LD A, (ActionStarPosition.Value.Component2.High)
                AND A
                JP P, Action.ScheduleSpawn.JitterPosition                       ; переход, если исходная третья компонента неотрицательна

                ; восстановление отрицательного знака третьей компоненты
                LD A, C
                CPL
                LD C, A
                LD A, B
                CPL
                LD B, A
                INC BC
                ; прибавление знаковых случайных поправок из потоков 4, 1 и 5.
JitterPosition: PUSH BC
                PUSH DE
                PUSH HL
                ; расчёт старшего байта первой поправки, младший байт слова потока 4 сохраняется
                CALL Action.NextRandomWord4.Entry
                LD A, H
                AND #0F
                JR NZ, Action.ScheduleSpawn.SignJitter0                         ; переход, если младшая тетрада старшего байта первой поправки ненулевая

                ; замена нулевой тетрады на 7, поправка не превращается в малое положительное слово
                OR #07
SignJitter0:    BIT 7, H
                JR Z, Action.ScheduleSpawn.StorePosition0                       ; переход, если исходное слово первой поправки неотрицательно

                ; дополнение только старшего байта при отрицательном случайном слове, это не отрицание всего HL
                CPL
StorePosition0: LD H, A
                ; сложение первой масштабированной компоненты с поправкой по модулю 65536
                POP DE
                ADD HL, DE
                LD (IX + FActionRecord.Components.Component0.Low), L
                LD (IX + FActionRecord.Components.Component0.High), H
                ; расчёт второй поправки по потоку 1 с теми же маской 0F и заменой нуля на 7
                CALL Action.NextRandomWord1.Entry
                LD A, H
                AND #0F
                JR NZ, Action.ScheduleSpawn.SignJitter1                         ; переход, если младшая тетрада старшего байта второй поправки ненулевая

                OR #07
SignJitter1:    BIT 7, H
                JR Z, Action.ScheduleSpawn.StorePosition1                       ; переход, если исходное слово второй поправки неотрицательно

                CPL
StorePosition1: LD H, A
                ; сложение второй компоненты с поправкой, дополнительная проверка переполнения отсутствует
                POP DE
                ADD HL, DE
                LD (IX + FActionRecord.Components.Component1.Low), L
                LD (IX + FActionRecord.Components.Component1.High), H
                ; расчёт третьей поправки по потоку 5, маска старшего байта 03 и замена нуля на 1
                CALL Action.NextRandomWord5.Entry
                LD A, H
                AND #03
                JR NZ, Action.ScheduleSpawn.SignJitter2                         ; переход, если два младших бита старшего байта третьей поправки ненулевые

                OR #01
SignJitter2:    BIT 7, H
                JR Z, Action.ScheduleSpawn.StorePosition2                       ; переход, если исходное слово третьей поправки неотрицательно

                CPL
StorePosition2: LD H, A
                ; сложение третьей компоненты с поправкой завершает снятие трёх сохранённых слов
                POP DE
                ADD HL, DE
                LD (IX + FActionRecord.Components.Component2.Low), L
                LD (IX + FActionRecord.Components.Component2.High), H
                LD (IX + FActionRecord.StateCode), #01
                ; выбор предварительного индекса цели от 0 до 7 по следующему слову потока 5
                CALL Action.NextRandomWord5.Entry
                LD A, L
                AND #07
                LD L, A
                ; проверка ненулевого числа целей, при нуле WideTargetIndex остаётся прежним
                LD A, (ControlsParameterTablesState.SeedIndex)
                OR A
                JR Z, Action.FinishSpawnRecord.Entry                            ; переход, если число доступных целей равно нулю

                LD H, A
                LD A, L
                ; деление индекса на два до попадания в доступный диапазон.
ReduceIndex:    CP H
                JR C, Action.ScheduleSpawn.SelectTarget                         ; переход, если индекс строго меньше числа доступных целей

                SRL A
                JR Action.ScheduleSpawn.ReduceIndex

                ; сохранение индекса и вычисление адреса широкой цели с шагом 12 байтов.
SelectTarget:   LD (IX + FActionRecord.WideTargetIndex), A
                LD IY, ActionWideStateConst.BeforeFirst
                LD DE, FActionWideVector
                LD B, A
                INC B
                ; первое сложение переводит BeforeFirst в Vector00, оставшиеся шаги выбирают запись с индексом WideTargetIndex
AdvanceTarget:  ADD IY, DE
                DJNZ Action.ScheduleSpawn.AdvanceTarget

                CALL Action.StepRecordTowardWideVector.Entry
                ; JP Action.FinishSpawnRecord.Entry, продолжение в FinishSpawnRecord.asm

                endmodule
                endmodule
