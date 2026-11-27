                module ActionObjectStateHandlers
                ; Документация [выбор обработчика состояния](../../../Docs/ActionObjectStateDispatch.md)
                assert $ == #EF50
                ; -----------------------------------------
                ; исходная физическая запись State00
State00:        FObjectStateHandler {
                    @Action.StepIdleObjectOffset.Entry                          ; Handler, условный расчёт смещений State00 после двойного декремента управляющего байта
                }
                ; -----------------------------------------
                ; исходная физическая запись State01
State01:        FObjectStateHandler {
                    @Action.StepSelectedWideVector.Entry                        ; Handler, шаг к выбранному широкому вектору и проверка переходов состояния
                }
                ; -----------------------------------------
                ; исходная физическая запись State02
State02:        FObjectStateHandler {
                    @Action.HandleLinkedTargetState.Entry                       ; Handler, сопровождение связи, дочерние действия и геометрический шаг State02
                }
                ; -----------------------------------------
                ; исходная физическая запись State03
State03:        FObjectStateHandler {
                    @Action.UpdateLinkedOrNearPhase.Entry                       ; Handler, проверка перехода к связи и условная обработка близкого вектора
                }
                ; -----------------------------------------
                ; исходная физическая запись State04
State04:        FObjectStateHandler {
                    @Action.StepFastRecordPhases.Entry                          ; Handler, увеличение второй и третьей фаз на 2 и 3, затем локальные смещения
                }
                ; -----------------------------------------
                ; исходная физическая запись State05
State05:        FObjectStateHandler {
                    @Action.HandleLinkedPhaseState.Entry                        ; Handler, обновление связи, отдельное случайное окно и шаг третьей фазы
                }
                ; -----------------------------------------
                ; исходная физическая запись State06
State06:        FObjectStateHandler {
                    @Action.StartSmallRecordEffect.Entry                        ; Handler, создание малого эффекта и перевод текущей записи в StateCode=07
                }
                ; -----------------------------------------
                ; исходная физическая запись State07
State07:        FObjectStateHandler {
                    @Action.StepTimedRecordDecay.Entry                          ; Handler, таймер затухания, освобождение при истечении и деление управляющего байта на два
                }
                ; -----------------------------------------
                ; исходная физическая запись State08
State08:        FObjectStateHandler {
                    @Action.ApproachTargetRecordAndResolve.Entry                ; Handler, сближение с целью, условные уведомления и завершение большим эффектом
                }
                ; -----------------------------------------
                ; исходная физическая запись State09
State09:        FObjectStateHandler {
                    @Action.UpdatePreferredClass18.Entry                        ; Handler, выбор опоры, обновление класса #12 и обнуление Base0..2
                }
                ; -----------------------------------------
                ; исходная физическая запись State0A
State0A:        FObjectStateHandler {
                    @Action.SweepClass17AndPrepareSpawn.Entry                   ; Handler, обход до трёх записей класса #11 и подготовка порождения
                }
                ; -----------------------------------------
                ; исходная физическая запись State0B
State0B:        FObjectStateHandler {
                    @Action.SpawnPeriodicClass3Record.Entry                     ; Handler, периодическая попытка создания класса 3 и обнуление Base0..2
                }
                ; -----------------------------------------
                ; исходная физическая запись State0C
State0C:        FObjectStateHandler {
                    @Action.HandleClass18Proximity.Entry                        ; Handler, поиск класса #12 и освобождение текущей записи при близости
                }
                ; -----------------------------------------
                ; исходная физическая запись State0D
State0D:        FObjectStateHandler {
                    @Action.HandleSelectedRecordProximity.Entry                 ; Handler, обработка близости выбранной записи с резервным поиском класса 8
                }
                ; -----------------------------------------
                ; исходная физическая запись State0E
State0E:        FObjectStateHandler {
                    @Action.HandleLinkedRecordProximity.Entry                   ; Handler, проверка связанной записи и условный эффект при близости
                }
                ; -----------------------------------------
                ; исходная физическая запись State0F
State0F:        FObjectStateHandler {
                    @Action.UpdatePhaseAndNearVector.Entry                      ; Handler, фазовый переход, затем обязательная обработка близкого широкого вектора
                }
                ; -----------------------------------------
                ; исходная физическая запись State10
State10:        FObjectStateHandler {
                    @Action.StepTimedLinkedOverlay.Entry                        ; Handler, таймер возврата, обновление связанного сегмента либо создание класса #11
                }
                ; -----------------------------------------
                ; исходная физическая запись State11
State11:        FObjectStateHandler {
                    @Action.StepTimedPhasePattern.Entry                         ; Handler, таймер и две фазы с переходом в StateCode=#10 при истечении
                }
                ; -----------------------------------------
                ; исходная физическая запись State12
State12:        FObjectStateHandler {
                    @Action.AcquireLinkAndApplyOffsets.Entry                    ; Handler, выбор связи, попытка дочернего создания и обязательные локальные смещения
                }
                ; -----------------------------------------
                ; исходная физическая запись State13
State13:        FObjectStateHandler {
                    @Action.AdvanceObjectPhaseWait.Entry                        ; Handler, фазовый счётчик и завершение ожидания по классу и компонентам
                }
                ; -----------------------------------------
                ; исходная физическая запись State14
State14:        FObjectStateHandler {
                    @Action.AdvanceObjectOffsetRise.Entry                       ; Handler, увеличение байта смещения и переход к обратному ходу по таймеру
                }
                ; -----------------------------------------
                ; исходная физическая запись State15
State15:        FObjectStateHandler {
                    @Action.AdvanceObjectOffsetFall.Entry                       ; Handler, уменьшение байта смещения и возврат сохранённого состояния по таймеру
                }
                assert $ == #EF7C
                endmodule
