                module Action
                module UpdateObjects
                ; Внутренние входы [алгоритм](../../Docs/GraphicsStateInternalLabels.md)
                ; Документация [обход записей](../../Docs/ActionObjectWalk.md)
                ; Документация [Action](../../Docs/FunctionDetails/Action.md)
                ; -----------------------------------------
                ; Обход записей по #40 байт от #A100 с ограничителем #80 и обновление состояний
                ; исходная запись 17, файловые смещения #9729..#9791
                ; In:
                ;   Entry не принимает числовых аргументов, доступен список FActionRecord от #A100 с маркером #80,#80
                ;   вход NextRecord по #F735 принимает IX предыдущей записи, в окне #C000 выбран банк 0, IRQ не вмешиваются
                ;   состояния активных записей выбирают допустимые входы таблицы обработчиков
                ;   каждый выбранный обработчик обязан вернуть управление по рамке DispatchObjectState либо выполнить свой выход из режима
                ; Out:
                ;   при маркере IX указывает на маркер, AF=#8042, DE=#0040, SP увеличен на 2 при RET
                ;   остальные регистры содержат результат последнего обработчика и PrepareRecordScale, при пустом списке сохраняют входные значения
                ;   при полностью неактивном списке HL, BC, HL', DE', BC', AF', IY, I, IM и IFF сохранены, записей в память нет
                ;   на активной записи IX передаётся выбранному обработчику, предварительные изменения EffectReserve и полей класса #12 зависят от пути
                ; Corrupt:
                ;   HL, DE, BC, AF, HL', DE', BC', AF', IX, IY, R по выбранным обработчикам
                ;   поля активных записей, рабочие операнды, эффекты, очередь, paging и временный стек по дочерним договорам
                ; Note:
                ;   при k неактивных записях Entry требует 14+11k M1, NextRecord требует 11+11k M1, бит 7 R сохраняется
                ;   13312 проходов сверили оба входа, k=0..25 и все R, чтение обработчика и расчёт масштаба на этих путях отсутствуют
                ;   1024 полных прохода проверили списки до 25 записей с настоящими обработчиками трёх фаз
                ;   в модели от ROM-загрузки пять захватов Record00 класса #12 дали на следующих кадрах вызовы AdjustMode по F78C
                ;   при C=8 и TemplateMode=1 эффективная поправка равна 18, статус игрока меняется 0, 50, 68, 86, 104, 122
                ;   достигнутый путь [поправки после захвата](../../Docs/ActionTypeDelta.md#достигнутые-поправки-после-захвата-записи-класса-12)
                ;   прочие обработчики имеют отдельные договоры, их произвольные совместные состояния и нативный игровой проход не исчерпаны
                ; -----------------------------------------
Entry:          LD IX, @ActionObjectRecords.Record00 - @FActionRecord
                JR @Action.UpdateObjects.NextRecord


                ; Проверка первого байта записи с кодом доступности во втором байте.
CheckEnd:       LD A, (IX + @FActionRecord.Components.Component0.Low)
                CP #80
                RET Z                                                           ; выход, если оба первых байта записи равны #80

                ; Продвижение к следующей записи и проверка её второго байта.
NextRecord:     LD DE, #0040
                ADD IX, DE
                LD A, (IX + @FActionRecord.Components.Component0.High)
                CP #80
                JP Z, @Action.UpdateObjects.CheckEnd                            ; переход, если второй байт равен #80, проверить конец списка


                ; Проверка класса перед восстановлением запаса.
                LD A, (IX + @FActionRecord.ClassCode)
                CP #10
                JP NC, @Action.UpdateObjects.CheckLinks                         ; переход, если класс не меньше 16, пропустить восстановление запаса


                ; Расчёт предела восстановления с исходным оборачиванием нуля до #FF.
                LD A, (IX + @FActionRecord.ReserveCeiling)
                DEC A
                LD H, A
                ; Проверка текущего запаса перед прибавлением единицы.
                LD A, (IX + @FActionRecord.EffectReserve)
                CP H
                JR NC, @Action.UpdateObjects.CheckLinks                         ; переход, если запас не меньше предела восстановления, оставить запас


                ; Восстановление одной единицы запаса до диспетчеризации.
                INC A
                LD (IX + @FActionRecord.EffectReserve), A
                ; Выбор пути по байту LinkFlags и классу записи.
CheckLinks:     LD A, (IX + @FActionRecord.LinkFlags)
                ; Проверка всего байта, ненулевая старшая тетрада также не допускает прямой нулевой путь.
                AND A
                JP Z, @Action.DispatchObjectState.CallHandler                   ; переход, если LinkFlags равен нулю, вызвать текущий обработчик


                BIT @ActionArrivalConst.RocketAttackBit, A
                JP NZ, @Action.DispatchObjectState.Entry                        ; переход, если бит 1 LinkFlags установлен, выбрать состояние


                LD A, (IX + @FActionRecord.ClassCode)
                CP #12
                JR NZ, @Action.CheckRecordEffectThreshold.Entry                 ; переход, если класс отличается от #12, проверить порог эффекта


                LD A, (IX + @FActionRecord.LinkedIndex)
                LD (IX + @FActionRecord.Phase0OrLink), A
                CALL @Action.CountClass3LinksUpToTwo.Entry
                ; Проверка числа совпадающих связей класса 3 после возврата из счётчика.
                JP NC, @Action.DispatchObjectState.CallHandler                  ; переход, если найдены две связи, сохранить текущее состояние

                ; Назначение State0B при числе совпадающих связей класса 3 меньше двух.
                LD (IX + @FActionRecord.StateCode), #0B
                ; Расчёт счётчика 2 или 3 по младшему биту прочитанного R, здесь SavedStateCode задаёт число созданий детей.
                LD A, R
                AND #01
                ADD A, #02
                LD (IX + @FActionRecord.SavedStateCode), A
                ; Проверка связи с PLAYER перед поправкой ActionFlightStatus.Value.Code, поля Unknown11 она не меняет.
                ; При нулевом TemplateMode поправка равна 8, при ненулевом 18, затем применяются ограничение и правило бита 5.
                ; Проверка [все индексы и поправка PLAYER](../../Docs/ActionObjectStateDispatch.md#все-индексы-связи-и-особая-поправка-player)
                LD A, (IX + @FActionRecord.Phase0OrLink)
                CP @ActionRecordIndexConst.PlayerIndex
                LD C, #08
                CALL Z, @Action.ApplyIndexedDelta.AdjustMode                    ; вызов, если сохранённый индекс равен PlayerIndex, применить поправку

                JP @Action.DispatchObjectState.CallHandler

                endmodule
                endmodule
