                module Action
                module RenderSceneFrame
                ; физические поля [заголовок модели](../../Docs/ActionRenderHeaderPhysicalData.md)
                ; физические поля [очередь и параметры](../../Docs/ActionQueueParameterPhysicalData.md)
                ; физические поля [снимок исходных компонент](../../Docs/MapDistanceAndRenderState.md)
                ; документация [алгоритм и проверка](../../Docs/ActionRenderFrameSetup.md)
                ; -----------------------------------------
                ; подготовка кадра, проекция объектов и передача в очередь отрисовки
                ; исходная запись 17, код ACTION банка 0, смещения #8020..#81B8
                ; In:
                ;   CompanionMask, Position, тройка углов и FirstMode задают подготовку кадра
                ;   доступны широкий список, объектные записи с конечным маркером, таблицы ACTION и ресурс OBJECT3D
                ;   банк 0 выбран, страницы 1, 3 и 4 загружены, SP в общей RAM, IRQ не вмешиваются
                ; Out:
                ;   базис и девять коэффициентов обновляются, выполняются проекция тела по режиму и обход широких векторов
                ;   объекты перебираются с шагом #40, выходные слова сохраняются в допущенных записях
                ;   при конечном маркере ReadRenderQueue восстанавливает настоящий SP и читает очередь
                ;   при допуске очередной записи управление продолжается в PrepareProjectionScale после чтения заголовка
                ; Corrupt:
                ;   HL, DE, BC, AF, HL', DE', BC', AF', IX, IY, SP на участке чтения и записи, R
                ;   состояние базиса, матрицы, проекции, записей, очереди, временные слова и регистр 7FFD
                ; Note:
                ;   по E142 ModeBits полностью заменяется на 1 при Phase0=Phase2=0, иначе на 0, Phase1 в этой проверке не участвует
                ;   это присваивание не сохраняет прежние биты 7..1 ModeBits, восстановление полного байта из очереди является отдельным путём
                ;   точные условия отдельных путей приведены в документации, байты очереди проверяются независимо от графического вывода
                ;   модель покрывает полный возврат с пустой и непустой очередью на исходных ресурсах
                ;   точные все регистры и записи всего кадра, игровые IRQ и нативный вывод не заявляются
                ; -----------------------------------------
                ; проверка допуска приближения точки к центру.
Entry:          LD A, #00
                AND A
                JR NZ, .ResetFrame                                              ; переход, если CompanionMask ненулевая, сохранить положение

                ; расчёт шага X к #77 по знаку байтовой разности.
                LD HL, (ActionAimFollowState.Position)
                LD A, L
                SUB #77
                NEG
                JR Z, .ApproachY                                                ; переход, если X уже равен #77

                INC L
                OR A
                JP P, .ApproachY                                                ; переход, если разность положительна и шаг X уже выполнен

                DEC L
                DEC L
                ; расчёт шага Y к #2B по тому же правилу.
.ApproachY      LD A, H
                SUB #2B
                NEG
                JR Z, .SavePosition                                             ; переход, если Y уже равен #2B

                INC H
                OR A
                JP P, .SavePosition                                             ; переход, если разность положительна и шаг Y уже выполнен

                DEC H
                DEC H
.SavePosition   LD (ActionAimFollowState.Position), HL
                ; сброс допуска и уровня AY, подготовка углов поворота базиса.
.ResetFrame     XOR A
                LD (ActionProjectedBoundsState.CompanionMask), A
                LD (ActionAyEffectsState.ChannelCLevel), A
                LD HL, (ActionFlightControls.Value.YControl)
                LD (ActionRenderPhases.Value.Phase0), HL
                LD A, (ActionFlightControls.Value.TurnControl)
                LD (ActionRenderPhases.Value.Phase2), A
                CALL Action.RotateBankedBasis.Entry
                LD A, (ActionRenderBasis.C00.High)
                CP #80
                JR NZ, .StoreC00                                                ; переход, если коэффициент отличается от #80, сохранить его

                INC A
.StoreC00       LD (ActionPatchedVectorCoeffs.C00), A
                LD A, (ActionRenderBasis.C10.High)
                CP #80
                JR NZ, .StoreC10                                                ; переход, если коэффициент отличается от #80, сохранить его

                INC A
.StoreC10       LD (ActionPatchedVectorCoeffs.C10), A
                LD A, (ActionRenderBasis.C20.High)
                CP #80
                JR NZ, .StoreC20                                                ; переход, если коэффициент отличается от #80, сохранить его

                INC A
.StoreC20       LD (ActionPatchedVectorCoeffs.C20), A
                LD A, (ActionRenderBasis.C01.High)
                CP #80
                JR NZ, .StoreC01                                                ; переход, если коэффициент отличается от #80, сохранить его

                INC A
.StoreC01       LD (ActionPatchedVectorCoeffs.C01), A
                LD A, (ActionRenderBasis.C11.High)
                CP #80
                JR NZ, .StoreC11                                                ; переход, если коэффициент отличается от #80, сохранить его

                INC A
.StoreC11       LD (ActionPatchedVectorCoeffs.C11), A
                LD A, (ActionRenderBasis.C21.High)
                CP #80
                JR NZ, .StoreC21                                                ; переход, если коэффициент отличается от #80, сохранить его

                INC A
.StoreC21       LD (ActionPatchedVectorCoeffs.C21), A
                LD A, (ActionRenderBasis.C02.High)
                CP #80
                JR NZ, .StoreC02                                                ; переход, если коэффициент отличается от #80, сохранить его

                INC A
.StoreC02       LD (ActionPatchedVectorCoeffs.C02), A
                LD A, (ActionRenderBasis.C12.High)
                CP #80
                JR NZ, .StoreC12                                                ; переход, если коэффициент отличается от #80, сохранить его

                INC A
.StoreC12       LD (ActionPatchedVectorCoeffs.C12), A
                LD A, (ActionRenderBasis.C22.High)
                CP #80
                JR NZ, .StoreC22                                                ; переход, если коэффициент отличается от #80, сохранить его

                INC A
.StoreC22       LD (ActionPatchedVectorCoeffs.C22), A
                ; проверка режима перед проекцией тела.
                LD A, (ActionGlyphIndicatorState.Control.FirstMode)
                CP #01
                CALL NZ, Action.PrepareBodyTransform.Entry                      ; вызов, если FirstMode отличается от 1
                CALL Action.ProjectWideVectors.Entry
                ; инициализация пустой очереди и сохранение настоящего SP.
                LD HL, #0001
                LD (ActionRenderQueueCursor.Value.Head), HL
                LD BC, FActionRecord
                LD HL, ActionObjectRecords.Record00
                LD (ActionRenderQueueControlState.SavedEntrySP), SP
                JR Action.RenderSceneFrame.AdvanceRecord.ReadRecord

                ; проверка признака конца в младшем байте маркера.
.CheckMarker    LD A, L
                AND A
                JP M, Action.ReadRenderQueue.Entry                              ; переход, если бит 7 младшего байта маркера установлен

                ; после успешной вставки SP ещё указывает на узел+3, EXX и ADD стек не используют.
                ; следующая LD SP, HL заменяет временный стек адресом очередной записи до её чтения.
AdvanceRecord:  EXX
                ADD HL, BC
                ; чтение текущей записи через SP после установки маркера в ViewPosition.X.High.
.ReadRecord     LD SP, HL
                EX DE, HL
                LD HL, FActionRecord.ViewPosition.X.High
                ADD HL, DE
                LD A, #80
                LD (HL), A
                EX DE, HL
                EXX
                POP HL
                CP H
                JR Z, Action.RenderSceneFrame.Entry.CheckMarker                 ; переход, если старший байт первого слова равен #80

                ; сохранение исходного X перед проверкой модуля его старшего байта.
                LD (ActionRenderInputSnapshot.Value.InputX), HL
                LD A, H
                AND A
                JP P, .CheckX                                                   ; переход, если старший байт X неотрицателен

                NEG
.CheckX         CP #70
                JR NC, Action.RenderSceneFrame.AdvanceRecord                    ; переход, если модуль старшего байта X не меньше #70

                LD (ActionPatchedVectorState.Input0), HL
                POP HL
                ; сохранение исходного Y перед проверкой модуля его старшего байта.
                LD (ActionRenderInputSnapshot.Value.InputY), HL
                LD A, H
                AND A
                JP P, .CheckY                                                   ; переход, если старший байт Y неотрицателен

                NEG
.CheckY         CP #70
                JR NC, Action.RenderSceneFrame.AdvanceRecord                    ; переход, если модуль старшего байта Y не меньше #70

                LD (ActionPatchedVectorState.Input1), HL
                POP HL
                ; сохранение исходной глубины перед проверкой модуля её старшего байта.
                LD (ActionRenderInputSnapshot.Value.InputDepth), HL
                LD A, H
                AND A
                JP P, .CheckDepth                                               ; переход, если старший байт глубины неотрицателен

                NEG
.CheckDepth     CP #70
                JR NC, Action.RenderSceneFrame.AdvanceRecord                    ; переход, если модуль старшего байта глубины не меньше #70

                LD (ActionPatchedVectorState.Input2), HL
                POP HL
                LD A, L
                LD (ActionObjectVerticesState.ModelByteOffset), A
                LD A, H
                LD (ActionRenderPhases.Value.Phase0), A
                POP HL
                LD (ActionRenderPhases.Value.Phase1), HL
                ; формирование режима из первой и третьей фаз, Phase1 не ограничивается
                ; [фаза вместо индекса модели](../../Docs/ActionObjectStreamStorage.md#фаза-поворота-вместо-индекса-модели)
                ; ModeBits целиком заменяется на 1 при двух нулевых фазах либо на 0, прежние биты не сохраняются.
                ; на границе записи A содержит режим, F=#44, B содержит Phase2.
                ; проверка [производитель ModeBits](../../Docs/ActionRenderHeaderPhysicalData.md#производитель-modebits)
                LD A, (ActionRenderPhases.Value.Phase2)
                LD B, A
                LD A, (ActionRenderPhases.Value.Phase0)
                OR B
                LD A, #01
                JR Z, .StorePhaseFlag                                           ; переход, если первый и третий углы равны нулю

                XOR A
.StorePhaseFlag LD (ActionRenderHeader.Value.ModeBits), A
                LD IY, .ResumeXform
                JP Action.ComputePatchedVector.Entry

                ; проверка результата арифметического преобразования.
.ResumeXform    JP PE, Action.RenderSceneFrame.AdvanceRecord                    ; переход, если преобразование переполнилось

                EXX
                LD A, L
                EXX
                LD L, A
                EXX
                LD A, H
                EXX
                LD H, A
                ; подготовка SP за последним словом ViewPosition для нисходящей записи Depth, Y и X.
                LD DE, FActionRecord.ViewPosition.Depth + FActionWord
                ADD HL, DE
                LD SP, HL
                LD DE, (ActionPatchedVectorState.Output2)
                PUSH DE
                LD HL, (ActionPatchedVectorState.Output1)
                PUSH HL
                LD B, H
                LD HL, (ActionPatchedVectorState.Output0)
                PUSH HL
                LD A, H
                AND A
                JP P, .SaveAbsX                                                 ; переход, если старший байт результата X неотрицателен

                NEG
.SaveAbsX       LD C, A
                LD A, D
                AND A
                JP P, .SaveAbsDepth                                             ; переход, если старший байт результата глубины неотрицателен

                NEG
.SaveAbsDepth   LD E, A
                LD A, B
                AND A
                JP P, .CompareDepth                                             ; переход, если старший байт результата Y неотрицателен

                NEG
.CompareDepth   CP E
                JR NC, .CompareX                                                ; переход, если модуль Y не меньше модуля глубины

                LD A, E
.CompareX       CP C
                JR NC, .ScaleLevel                                              ; переход, если накопленный максимум не меньше модуля X

                LD A, C
                ; расчёт уровня из максимального модуля.
.ScaleLevel     SRL A
                SUB #0F
                JR NC, .ClearLevel                                              ; переход, если половина максимума не меньше #0F, обнулить кандидат

                NEG
                JP .CompareLevel

.ClearLevel     XOR A
                ; сохранение [уровня объекта](../../Docs/ActionProjectionClip.md#уровень-объекта-и-допуски-обеих-осей) для обеих осей отсечения
.CompareLevel   LD C, A
                ; проверка накопленного максимума канала C, в регистре C остаётся уровень только текущего объекта
                LD A, (ActionAyEffectsState.ChannelCLevel)
                CP C
                JR NC, .SaveLevel                                               ; переход, если прежний уровень не меньше кандидата

                LD A, C
.SaveLevel      LD (ActionAyEffectsState.ChannelCLevel), A
                LD A, D
                AND A
                JP M, Action.RenderSceneFrame.AdvanceRecord                     ; переход, если глубина отрицательна, пропустить запись

                ; выбор указателя по преобразованной глубине, вторая запись пары относится к ближнему варианту.
                CP ActionObjectCopyConst.NearDepthEnd
                LD A, (ActionObjectVerticesState.ModelByteOffset)
                JP P, .ReadModelHead                                            ; переход, если старший байт глубины не меньше порога, сохранить исходное смещение

                ADD A, FObjectDataPointer
                LD (ActionObjectVerticesState.ModelByteOffset), A
                ; восстановление настоящего SP перед чтением заголовка модели.
.ReadModelHead  LD SP, (ActionRenderQueueControlState.SavedEntrySP)
                CALL Action.ReadObjectHeaderWord.Entry
                ; JP Action.PrepareProjectionScale.Entry, продолжение в PrepareProjectionScale.asm

                endmodule
                endmodule
