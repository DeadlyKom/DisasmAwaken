                module Action
                module UpdateBodyMotion
                ; [перекрытие 512 байтов при обходе широких векторов](../../Docs/ActionNewsOrdersAndJumpCost.md#обход-перенесённого-состояния)
                ; физические поля [локальный контекст](../../Docs/ActionLocalContextPhysicalData.md)
                ; документация [алгоритм и проверка](../../Docs/ActionWideMotionPrefix.md)
                ; условный путь [от движения четырнадцатого вектора до записи загрузки](../../Docs/ActionTransferredPlayerFields.md#загрузка-после-изменения-индекса-скиммера)
                ; документация [сравнение завершающей ветви с SP.C](../../Docs/ActionArchivedBodyContext.md)
                ; -----------------------------------------
                ; фазовое обновление рабочего вектора, запросов панели и широких целей
                ; исходная запись 17, перенесённое ядро 6000..7F8E, смещения #09BD..#0BB9
                ; In:
                ;   PhaseWord и FirstMode задают фазу обработки тела, активные слова смещения и рабочий вектор доступны
                ;   SeedIndex задаёт число широких записей, для всех указанных записей доступна RAM
                ;   выбран банк 0, стек доступен для генератора и поиска, IRQ не вмешиваются
                ; Out:
                ;   чётная фаза пропускает обработку тела, нечётная выбирает обработку по FirstMode
                ;   последовательное вычитание может частично изменить вектор до перехода на TransitionBodyMode
                ;   после оценки вектора изменяются запросы панели и порог либо счётчик, по достигнутому пути
                ;   MoveWideList смещает широкие записи и обновляет вторую пару операндов индикатора
                ; Corrupt:
                ;   HL, DE, BC, AF, HL', DE', BC', AF', IY, R, фазовые операнды, векторы и 12*N байтов от ActionWideVectors.Vector00 при N=SeedIndex>0, панель, состояние потока и временные слова стека
                ; Note:
                ;   формулы и граничные проверки всех участков приведены в документации
                ;   от MoveWideList до #6950 при N>0 выполняется 46+Z+N*(85+S) выборок M1, Z число нулевых частных до замены, S число отрицательных шагов
                ;   при N=0 MoveWideList возвращает AF=#0044 за три M1, остальные общие регистры сохраняются, SP увеличивается на два
                ;   сквозной вход проверен при нулевом широком списке, хвост широкого списка отдельно при длине от нуля до шести
                ;   широкий цикл не ограничивает N шестью, при счётчике 128 в подготовленном станционном контексте ShipIndex меняется 06 на 05, SkimmerIndex сохраняет FF
                ;   проверка [исходные индексы и широкий счётчик](../../Docs/ActionTransferredPlayerFields.md#счётчик-128-с-подготовленным-станционным-контекстом)
                ;   при сохранённом счётчике 128 в семи последовательных кадрах модели ShipIndex проходит от 06 до FF, заём последнего шага меняет SkimmerIndex с FF на FE
                ;   проверка [последовательные кадры и заём](../../Docs/ActionTransferredPlayerFields.md#семь-последовательных-кадров-и-заём-в-индекс-скиммера)
                ; -----------------------------------------
                ; расчёт очередной фазы из изменяемого слова.
Entry:          LD HL, #8000
                SRL H
                RR L
                LD (ActionBodyMotionState.PhaseWord), HL
                JP NC, Action.UpdateBodyMotion.MoveWideList                     ; переход, если исходная фаза чётная, обработать только широкий список

                RR H
                LD (ActionBodyMotionState.PhaseWord), HL
                LD A, (ActionGlyphIndicatorState.Control.FirstMode)
                DEC A
                JR Z, Action.TransitionBodyMode.CheckRandom                     ; переход, если режим 1 ожидает случайного слова

                DEC A
                JR Z, Action.TransitionBodyMode.LowerWords                      ; переход, если режим 2 требует предварительного уменьшения старших слов

                ; вычитание знакового смещения из первой 24-битной компоненты.
SubtractMotion: LD HL, (ActionStarPosition.Value.Component0.LowWord)
                LD A, (ActionStarPosition.Value.Component0.High)
                LD DE, (ActionScaledVectorState.Component0)
                BIT 7, D
                LD C, #00
                JR Z, .SubtractX                                                ; переход, если смещение X неотрицательно и его знаковое расширение равно нулю

                DEC C
.SubtractX      OR A
                SBC HL, DE
                LD (ActionStarPosition.Value.Component0.LowWord), HL
                SBC A, C
                JP PE, Action.TransitionBodyMode.Entry                          ; переход, если первая компонента переполнилась после записи младшего слова

                LD (ActionStarPosition.Value.Component0.High), A
                ; вычитание смещения из второй компоненты.
                LD HL, (ActionStarPosition.Value.Component1.LowWord)
                LD A, (ActionStarPosition.Value.Component1.High)
                LD DE, (ActionScaledVectorState.Component1)
                BIT 7, D
                LD C, #00
                JR Z, .SubtractY                                                ; переход, если смещение Y неотрицательно и его знаковое расширение равно нулю

                DEC C
.SubtractY      OR A
                SBC HL, DE
                LD (ActionStarPosition.Value.Component1.LowWord), HL
                SBC A, C
                JP PE, Action.TransitionBodyMode.Entry                          ; переход, если вторая компонента переполнилась после записи младшего слова

                LD (ActionStarPosition.Value.Component1.High), A
                ; вычитание смещения из третьей компоненты.
                LD HL, (ActionStarPosition.Value.Component2.LowWord)
                LD DE, (ActionScaledVectorState.Component2)
                LD A, (ActionStarPosition.Value.Component2.High)
                BIT 7, D
                LD C, #00
                JR Z, .SubtractDepth                                            ; переход, если смещение глубины неотрицательно и его знаковое расширение равно нулю

                DEC C
.SubtractDepth  OR A
                SBC HL, DE
                LD (ActionStarPosition.Value.Component2.LowWord), HL
                SBC A, C
                JP PE, Action.TransitionBodyMode.Entry                          ; переход, если третья компонента переполнилась после записи младшего слова

                LD (ActionStarPosition.Value.Component2.High), A
                ; оценка свёрнутых старших байтов для выбора ветки панели.
                CALL Action.MaxFoldedVectorHigh.Entry
                LD A, L
                AND A
                JR NZ, .ClearGauge                                              ; переход, если максимум свёрнутых старших байтов ненулевой

                ; расчёт трёх модулей средних байтов и их максимума.
                LD HL, (ActionStarPosition.Value.Component0.LowWord + 1)
                BIT 7, H
                LD A, L
                JR Z, .SaveMidX                                                 ; переход, если первая компонента неотрицательна

                NEG
.SaveMidX       LD E, A
                LD HL, (ActionStarPosition.Value.Component1.LowWord + 1)
                BIT 7, H
                LD A, L
                JR Z, .CompareMidY                                              ; переход, если вторая компонента неотрицательна

                NEG
.CompareMidY    CP E
                JR C, .ReadMidDepth                                             ; переход, если модуль среднего байта Y меньше текущего максимума

                LD E, A
.ReadMidDepth   LD HL, (ActionStarPosition.Value.Component2.LowWord + 1)
                BIT 7, H
                LD A, L
                JR Z, .CompareDepth                                             ; переход, если третья компонента неотрицательна

                NEG
.CompareDepth   CP E
                JR C, .ScaleGauge                                               ; переход, если модуль среднего байта глубины меньше текущего максимума

                LD E, A
                ; расчёт температуры по максимальной средней компоненте вектора звезды.
.ScaleGauge     LD A, E
                NEG
                SRL A
                CP #2F
                JR C, .SaveGauge                                                ; переход, если значение шкалы меньше #2F

                LD A, #2E
.SaveGauge      LD (ActionPanelGaugesState.Temperature), A
                LD A, #01
                LD (ActionPanelGaugesState.FourthRequest), A
                ; проверка блокировки пополнения счётчика.
                LD A, (ActionShipEquipment.RefuelSystem.Value)
                INC A
                RET Z                                                           ; выход, если байт блокировки равен #FF

                ; вращение фазы пополнения и проверка её младшего бита.
                assert $ + 1 == ActionBodyMotionState.RefuelPhase
                LD A, #80
                RRCA
                LD (ActionBodyMotionState.RefuelPhase), A
                JP NC, Action.UpdateBodyMotion.MoveWideList                     ; переход, если прежний младший бит фазы пополнения равен нулю

                ; выбор байта и проверка кандидата счётчика относительно лимита.
                CALL Action.SelectFuelStock.Entry
                INC A
                LD C, A
                LD DE, (ActionFlightTonnage.Value.Used)
                INC E
                LD A, D
                CP E
                JR C, .RequestGauge                                             ; переход, если кандидат счётчика превышает лимит

                LD (ActionFlightTonnage.Value.Used), DE
                LD (HL), C
.RequestGauge   LD A, #01
                LD (ActionPanelGaugesState.SecondRequest), A
                JP Action.UpdateBodyMotion.MoveWideList

                ; сброс температуры с запросом перерисовки.
.ClearGauge     LD A, (ActionPanelGaugesState.Temperature)
                AND A
                JR Z, .CheckBias                                                ; переход, если прежнее значение четвёртой шкалы равно нулю

                LD (ActionPanelGaugesState.FourthRequest), A
                XOR A
                LD (ActionPanelGaugesState.Temperature), A
                ; проверка порога пересчёта SpawnLowLimit.
.CheckBias      LD A, L
                CP #1C
                JR C, .CheckMode                                                ; переход, если максимум ниже #1C и пересчитывать порог не нужно

                SUB #1B
                ; расчёт нового SpawnLowLimit с изменяемой базой SpawnBiasBase и насыщением FF.
                ADD A, #00
                JR NC, .SaveBias                                                ; переход, если сумма порога с поправкой помещается в байт

                LD A, #FF
.SaveBias       LD (ActionApplyParametersState.SpawnLowLimit), A
                ; проверка необходимости смены режима тела.
.CheckMode      LD A, L
                CP #40
                JP C, Action.UpdateBodyMotion.MoveWideList                      ; переход, если максимум ниже #40

                LD A, (ActionGlyphIndicatorState.Control.FirstMode)
                CP #02
                JP NZ, Action.TransitionBodyMode.Entry                          ; переход, если режим отличается от 2 и максимум требует перехода

                ; проверка длины списка, после переноса ядра она нулевая, BuildParameterTables задаёт от 0 до 6 векторов.
                ; при шести записях последняя компонента заканчивается в #9B6E, сам цикл длину не ограничивает.
                ; [источники длины и границы записи](../../Docs/ActionWideMotionPrefix.md#перенос-ядра-и-границы-записей-в-счётчик)
                ; при длине от 24 X и Y записи 23 меняют награду, от 45 глубина записи 44 меняет маску Right
                ; [границы в перенесённом состоянии](../../Docs/MissionOffer.md#изменение-награды-и-выбор-кнопки-после-полёта)
                ; [при длине 44 Y43 изменяет код за последним ключом карты и настройку мыши](../../Docs/AuxiliaryMapPoints.md#одиннадцатый-ключ-после-движения-и-стыковки)
                ; при 128 записях вектор 125 может сменить StateCode станции с #09 на #08, вектор 126 задаёт номер цели
                ; [от поворота до освобождения станции](../../Docs/ActionObjectStateDispatch.md#от-поворота-до-освобождения-станции)
                assert $ + 1 == ControlsParameterTablesState.SeedIndex
MoveWideList:   LD A, #00
                OR A
                RET Z                                                           ; выход, если широкий список пуст

                PUSH AF
                ; расчёт шага X как знаковой четверти с заменой нуля единицей.
                LD HL, (ActionScaledVectorState.Component0)
                SRA H
                RR L
                SRA H
                RR L
                LD A, H
                OR L
                JR NZ, .StoreStepX                                              ; переход, если первый шаг уже ненулевой

                INC L
.StoreStepX     LD (ActionBodyMotionState.WideStepX), HL
                ; расчёт шага Y по тому же правилу.
                LD HL, (ActionScaledVectorState.Component1)
                SRA H
                RR L
                SRA H
                RR L
                LD A, H
                OR L
                JR NZ, .StoreStepY                                              ; переход, если второй шаг уже ненулевой

                INC L
.StoreStepY     LD (ActionBodyMotionState.WideStepY), HL
                ; расчёт шага глубины по тому же правилу.
                LD HL, (ActionScaledVectorState.Component2)
                SRA H
                RR L
                SRA H
                RR L
                LD A, H
                OR L
                JR NZ, .StoreStepDepth                                          ; переход, если третий шаг уже ненулевой

                INC L
.StoreStepDepth LD (ActionBodyMotionState.WideStepDepth), HL
                POP AF
                LD IY, ActionWideVectors.Vector00
                ; смещение всех трёх знаковых 32-битных компонент записи.
.MoveWideRecord EX AF, AF'
                LD L, (IY + FActionWideVector.Component0.Byte0)
                LD H, (IY + FActionWideVector.Component0.Byte1)
                assert $ + 1 == ActionBodyMotionState.WideStepX
                LD DE, #0000
                BIT 7, D
                LD BC, #0000
                JR Z, .MoveWideX                                                ; переход, если шаг X неотрицателен

                DEC BC
.MoveWideX      OR A
                SBC HL, DE
                LD (IY + FActionWideVector.Component0.Byte0), L
                LD (IY + FActionWideVector.Component0.Byte1), H
                LD L, (IY + FActionWideVector.Component0.Byte2)
                LD H, (IY + FActionWideVector.Component0.Byte3)
                SBC HL, BC
                LD (IY + FActionWideVector.Component0.Byte2), L
                LD (IY + FActionWideVector.Component0.Byte3), H
                LD L, (IY + FActionWideVector.Component1.Byte0)
                LD H, (IY + FActionWideVector.Component1.Byte1)
                assert $ + 1 == ActionBodyMotionState.WideStepY
                LD DE, #0000
                BIT 7, D
                LD BC, #0000
                JR Z, .MoveWideY                                                ; переход, если шаг Y неотрицателен

                DEC BC
.MoveWideY      OR A
                SBC HL, DE
                LD (IY + FActionWideVector.Component1.Byte0), L
                LD (IY + FActionWideVector.Component1.Byte1), H
                LD L, (IY + FActionWideVector.Component1.Byte2)
                LD H, (IY + FActionWideVector.Component1.Byte3)
                SBC HL, BC
                LD (IY + FActionWideVector.Component1.Byte2), L
                LD (IY + FActionWideVector.Component1.Byte3), H
                LD L, (IY + FActionWideVector.Component2.Byte0)
                LD H, (IY + FActionWideVector.Component2.Byte1)
                assert $ + 1 == ActionBodyMotionState.WideStepDepth
                LD DE, #0000
                BIT 7, D
                LD BC, #0000
                JR Z, .MoveWideDepth                                            ; переход, если шаг глубины неотрицателен

                DEC BC
.MoveWideDepth  OR A
                SBC HL, DE
                LD (IY + FActionWideVector.Component2.Byte0), L
                LD (IY + FActionWideVector.Component2.Byte1), H
                LD L, (IY + FActionWideVector.Component2.Byte2)
                LD H, (IY + FActionWideVector.Component2.Byte3)
                SBC HL, BC
                LD (IY + FActionWideVector.Component2.Byte2), L
                LD (IY + FActionWideVector.Component2.Byte3), H
                LD BC, FActionWideVector
                ADD IY, BC
                EX AF, AF'
                DEC A
                JP NZ, .MoveWideRecord                                          ; переход, если остались записи для смещения

                ; поиск близкого вектора после смещения списка.
                CALL Action.FindFirstNearWideVector.Entry
                ; проверка, что все три компоненты первой допущенной записи лежат от -65536 до 65535
                LD A, L
                AND A
                JR NZ, .ClearWideGauge                                          ; переход, если поиск вернул ненулевой байт L

                ; расчёт уровня из младшего байта свёрнутого среднего слова третьей компоненты, все старшие байты равны нулю
                LD A, H
                NEG
                SRL A
                CP #2F
                JR C, .SaveWideGauge                                            ; переход, если значение индикатора меньше #2F

                LD A, #2E
.SaveWideGauge  LD (ActionPanelGaugesState.PlanetProximity), A
                LD A, #01
                LD (ActionPanelGaugesState.FifthRequest), A
                RET

.ClearWideGauge LD A, (ActionPanelGaugesState.PlanetProximity)
                AND A
                JR Z, .CompareIndex                                             ; переход, если прежнее значение индикатора равно нулю

                LD (ActionPanelGaugesState.FifthRequest), A
                XOR A
                LD (ActionPanelGaugesState.PlanetProximity), A
.CompareIndex   LD A, (ActionParameterSeeds.Value.StepControl)
                CP E
                RET

                endmodule
                endmodule
