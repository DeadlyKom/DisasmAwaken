                module Action
                module ApproachTargetRecordAndResolve
                ; физические поля [локальный контекст](../../Docs/ActionLocalContextPhysicalData.md)
                ; документация [алгоритм и проверка](../../Docs/ActionArrivalState.md)
                ; -----------------------------------------
                ; сближение с выбранной записью, обновление связи и завершение через большой эффект
                ; исходная запись 17, адреса F57F..F669
                ; In:
                ;   HL, DE, BC и AF числовых аргументов не задают, IX указывает текущую FActionRecord
                ;   Phase2OrTarget задаёт обычный полный индекс цели, доступны поля целевой записи и три текущих Components
                ;   действуют договоры SelectRecordByIndex, RecordIXToIndex, ApproachWordAndAccumulate, QueueTextItemBank1 и большого эффекта
                ;   OBJECT3D банка 4, эффект банка 3, Controls банка 1 и исходные списки игровых и эффектных записей доступны
                ;   ROM выбрана по фактическому paging, код в общей RAM и ACTION доступны, до 18 дополнительных байтов CPU-стека доступны, IRQ исключены
                ; Out:
                ;   до проверки активности цели у неё устанавливается бит 1 LinkFlags, LinkOverride получает текущий Phase0OrLink, LinkedIndex индекс текущего IX
                ;   при Component0.High цели=80 ненулевой PlayerMissile пытается поставить текст F248 в очередь Controls, затем большой эффект выполняется на текущем IX
                ;   при доступной цели три Components приближаются настоящим ApproachWordAndAccumulate с общим OR-накопителем в C'
                ;   первая и вторая рассчитанные Components записываются сразу, третья только при ненулевом накопителе остаточных старших байтов
                ;   на дальнем пути все три результата сохранены, фазы увеличены на 1, 2 и 3, Base0/1/2 UpdateRecordComponents обнулены, затем внешний RET
                ;   на ближнем пути третья рассчитанная компонента не сохраняется, при StateCode цели, отличном от FF, текущая запись помечается для повторного использования
                ;   затем у цели устанавливается бит 2 LinkFlags, ненулевой PlayerMissile вызывает очередь текста F293
                ;   только при таком уведомлении и полном классе цели 0, 5, 6 или 7 RankScore увеличивается на один по модулю 65536
                ;   ближний путь вызывает большой эффект на выбранной цели с сохранением исходного IX, потерянный путь на текущей записи
                ;   на дальнем пути HL=0, DE адрес цели, BC её третья компонента, A=C' общий накопитель, F от последнего INC OffsetPhase2, остальные альтернативные пары и AF' сохраняются
                ;   после эффекта HL, DE, BC, AF, HL', DE', BC', AF', IY и R определяются полным эффектом и игровыми детьми, IX, I/IM/IFF сохраняются
                ;   все пути выполняют внешний RET, SP=входной SP+2, дальний путь paging не меняет, очередь и эффект заканчиваются полной страницей 10
                ; Corrupt:
                ;   HL, DE, BC, AF, C', IY, R, поля связи цели, компоненты и фазы текущей записи, операнды, CPU-стек, условно остальные альтернативные пары, очередь, эффектные и игровые записи, RankScore и 7FFD
                ; Note:
                ;   ближняя область задаётся нулём OR свёрнутых старших байтов остатка, это не точное совпадение трёх координат
                ;   проверка StateCode цели выполняется через обычный индекс повторно, FF пропускает освобождение текущей записи, у цели 1A это PlayerMarker
                ;   бит 2 LinkFlags цели устанавливается и при StateCode=FF, очередь может молча отклонить сообщение, счётчик от успешности приёма не зависит
                ;   70256 сценариев включили все полные классы эффекта, все разности первого слова, 26 физических целей, самовыбор, уведомления и полные эффектные списки
                ;   сверены точные регистры, флаги, R, восемь банков, кратность записей и настоящие OUT, пути эффекта включают игровые дочерние записи классов ниже 16
                ;   ROM в модели синтетическая, значения 0000 и 0100 различаются, реальные игровые сообщения не отрисовывались потребителем очереди
                ;   индексы вне физических записей, полное произведение входов, аппаратные IRQ, точные T, сборка и нативная игра не проверялись
                ; -----------------------------------------
                ; поиск обычной целевой записи по Phase2OrTarget, специальной обработки FF здесь нет.
Entry:          LD A, (IX + FActionRecord.Phase2OrTarget)
                CALL Action.SelectRecordByIndex.Entry
                ; обновление флага ракетной атаки, LinkOverride и LinkedIndex цели до проверки её активности.
                SET ActionArrivalConst.RocketAttackBit, (IY + FActionRecord.LinkFlags)
                LD A, (IX + FActionRecord.Phase0OrLink)
                LD (IY + FActionRecord.LinkOverride), A
                CALL Action.RecordIXToIndex.Entry
                LD (IY + FActionRecord.LinkedIndex), A
                ; проверка полного старшего байта первой компоненты цели, C уже содержит младший байт.
                LD C, (IY + FActionRecord.Components.Component0.Low)
                LD A, (IY + FActionRecord.Components.Component0.High)
                CP ActionReuseConst.ReusableHigh
                JR NZ, .Approach                                                ; переход, если Component0.High цели не равен 80, начать три шага сближения

                ; при изменении состояния через широкий вектор проверка затрагивает и байт живой станции класса #12
                ; [от поворота до освобождения станции](../../Docs/ActionObjectStateDispatch.md#от-поворота-до-освобождения-станции)
                ; проверка ненулевого PlayerMissile для уведомления о потерянной цели.
                LD A, (IX + ActionRecordRole.PlayerMissile)
                AND A
                JR Z, .EffectCurrent                                            ; переход, если PlayerMissile равен нулю, пропустить очередь потерянной цели

                ; создание запроса текста F248 в очереди банка 1 с сохранением DE, приём не гарантирован.
                PUSH DE
                LD DE, ActionArrivalConst.MissingText
                CALL Action.QueueTextItemBank1.Entry
                POP DE
                ; выбор текущего IX для большого эффекта при недоступной цели.
.EffectCurrent  LD D, IXH
                LD E, IXL
                JP .EffectTarget

                ; подготовка первой базовой компоненты и очистка только альтернативного накопителя C'.
.Approach       LD B, A
                EXX
                LD C, #00
                EXX
                ; расчёт первой текущей компоненты и немедленная запись результата независимо от итоговой близости.
                LD L, (IX + FActionRecord.Components.Component0.Low)
                LD H, (IX + FActionRecord.Components.Component0.High)
                CALL Action.ApproachWordAndAccumulate.Entry
                LD (IX + FActionRecord.Components.Component0.Low), L
                LD (IX + FActionRecord.Components.Component0.High), H
                ; расчёт второй компоненты относительно цели и немедленная запись результата.
                LD C, (IY + FActionRecord.Components.Component1.Low)
                LD B, (IY + FActionRecord.Components.Component1.High)
                LD L, (IX + FActionRecord.Components.Component1.Low)
                LD H, (IX + FActionRecord.Components.Component1.High)
                CALL Action.ApproachWordAndAccumulate.Entry
                LD (IX + FActionRecord.Components.Component1.Low), L
                LD (IX + FActionRecord.Components.Component1.High), H
                ; расчёт третьей компоненты с общим накопителем остатка, запись пока отложена.
                LD C, (IY + FActionRecord.Components.Component2.Low)
                LD B, (IY + FActionRecord.Components.Component2.High)
                LD L, (IX + FActionRecord.Components.Component2.Low)
                LD H, (IX + FActionRecord.Components.Component2.High)
                CALL Action.ApproachWordAndAccumulate.Entry
                ; проверка общего C' после трёх шагов, DE сохраняет адрес выбранной записи.
                LD E, IYL
                LD D, IYH
                EXX
                LD A, C
                EXX
                AND A
                JR Z, .Reached                                                  ; переход, если общий накопитель равен нулю, обработать ближнюю область без записи третьего результата

                ; обновление третьей компоненты только на дальнем пути.
                LD (IX + FActionRecord.Components.Component2.Low), L
                LD (IX + FActionRecord.Components.Component2.High), H
                ; обновление циклических фаз шагами 1, 2 и 3, байтовое оборачивание сохраняется.
                INC (IX + FActionRecord.OffsetPhase0)
                INC (IX + FActionRecord.OffsetPhase1)
                INC (IX + FActionRecord.OffsetPhase1)
                INC (IX + FActionRecord.OffsetPhase2)
                INC (IX + FActionRecord.OffsetPhase2)
                INC (IX + FActionRecord.OffsetPhase2)
                ; обновление трёх существующих базовых операндов нулевым словом перед внешним возвратом.
                LD HL, #0000
                LD (ActionRecordUpdateState.Base0), HL
                LD (ActionRecordUpdateState.Base1), HL
                LD (ActionRecordUpdateState.Base2), HL
                RET

                ; повторный поиск адреса StateCode цели по полному Phase2OrTarget текущей записи.
.Reached        LD A, (IX + FActionRecord.Phase2OrTarget)
                CALL Action.RecordIndexToAddress.Entry
                LD A, L
                ; у всех слотов биты 3 и 1 адреса свободны, OR выбирает StateCode без переноса в H
                ; [адресация внутри страницы](../../Docs/ActionObjectRecords.md#почему-шаг-записи-равен-64)
                OR FActionRecord.StateCode
                LD L, A
                LD A, (HL)
                INC A
                JR Z, .MarkArrival                                              ; переход, если StateCode цели равен FF, не освобождать текущую запись

                ; обновление текущей записи до кода доступности 8000 с однократным FF-пропуском повторного поиска.
                CALL Action.MarkRecordForReuse.Entry
                ; обновление флага ракетного поражения цели после достижения ближней области.
.MarkArrival    SET ActionArrivalConst.RocketHitBit, (IY + FActionRecord.LinkFlags)
                ; проверка PlayerMissile перед уведомлением и отдельным учётом выбранных полных классов.
                LD A, (IX + ActionRecordRole.PlayerMissile)
                AND A
                JR Z, .EffectTarget                                             ; переход, если PlayerMissile равен нулю, пропустить уведомление и счётчик

                ; постановка сообщения об уничтожении цели в очередь Controls банка 1.
                PUSH DE
                LD DE, ControlsFlightText.TargetDestroyed
                CALL Action.QueueTextItemBank1.Entry
                POP DE
                ; проверка полного класса цели для увеличения RankScore независимо от принятия текста.
                LD A, (IY + FActionRecord.ClassCode)
                CP #00
                JP Z, .ScoreTarget                                              ; переход, если полный ClassCode цели равен 0, начислить очко ранга

                ; проверка класса 5 перед начислением очка RankScore
                CP #05
                JP Z, .ScoreTarget                                              ; переход, если полный ClassCode цели равен 5, начислить очко ранга

                ; проверка класса 6 перед начислением очка RankScore
                CP #06
                JP Z, .ScoreTarget                                              ; переход, если полный ClassCode цели равен 6, начислить очко ранга

                ; проверка последнего класса, дающего очко RankScore
                CP #07
                JP NZ, .EffectTarget                                            ; переход, если полный ClassCode цели не равен 7, пропустить увеличение счётчика

                ; обновление слова RankScore на один по модулю 65536 с сохранением рабочего HL.
.ScoreTarget    PUSH HL
                LD HL, (ActionArrivalState.RankScore)
                INC HL
                LD (ActionArrivalState.RankScore), HL
                POP HL
                ; выбор IX из сохранённого DE для полного большого эффекта и восстановление исходного IX после возврата.
.EffectTarget   PUSH IX
                LD IXH, D
                LD IXL, E
                CALL Action.PrepareLargeEffect.Entry
                POP IX
                RET

                endmodule
                endmodule
