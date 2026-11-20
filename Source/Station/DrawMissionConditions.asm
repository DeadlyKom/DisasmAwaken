                module Station
                module DrawMissionConditions
                ; Документация [Station](../../Docs/FunctionDetails/Station.md)
                ; Подробный разбор [выдача награды внутри рисователя и ограничение рекурсивной перерисовки](../../Docs/MissionCompletion.md)
                ; -----------------------------------------
                ; Вывод условий миссии и однократное завершение с наградой при достижении цели
                ; исходная запись 4, файловые смещения #4A85..#4B65
                ; In:
                ;   DrawItemState.Opcode32 равен 21 для исполнения либо C9 для отключения, Index32 содержит индекс FInterfaceItem
                ;   действует договор DrawCaptionItem с видимой геометрией, готовыми таблицами и свободной индексной парой
                ;   загружены исходные KARTA в банк 1 и LANG в банк 6, станционный код в банке 0
                ;   MissionOffer, SignatureInput, MissionState, OwnedCargoRows.Row00 и PlayerSaveHeader.Entry доступны для чтения и записи
                ;   при завершении дополнительно действуют договоры DrawPlayerStatus, GenerateMissionOffer, DrawMissionOfferName и ScreenUpdate
                ;   генератор должен достигать ROM-байта с ненулевым тоннажем, пробуждение HALT сохраняет контекст
                ;   стек вне экранов и банкового окна, прерывания не нарушают страницу и промежуточное состояние
                ; Out:
                ;   HL, DE, BC и AF при завершении соответствуют последнему DrawPlayerStatus, конечный EndScreenUpdate заменяет A на #10 и сохраняет F
                ;   без активной миссии HL', DE', BC' сохранены, AF' по DrawCaptionItem
                ;   активная миссия изменяет HL', DE', BC' через BuildSystemName, при завершении также через LANG и генератор
                ;   окончательные альтернативные пары на завершении задаются вложенным DrawMissionOfferName и AF' последующими рисователями
                ;   IX сохраняется без завершения, при завершении содержит позицию после команды FinishScript исходного LANG
                ;   IY, I и IFF сохранены при договоре пробуждения, SP обычного возврата равен входному SP+2
                ;   при активном коде регистрирует рамку, выводит требование и награду, затем выбирает ветвь по целому ActiveCode
                ;   при ActiveCode не равном 1 выполняет хвостовой PrintText приглашения, его HL, DE и AF являются результатом
                ;   при ActiveCode=1 строит имя предлагаемого пункта и проверяет оба слова текущего ключа
                ;   при различии ключа, CompletionCode=1 или Row00.QuantityAndMark меньше RequiredTonnage выполняет хвостовой PrintText напоминания
                ;   при завершении прибавляет Reward к PlayerSaveHeader.Entry.Money, только при переносе за FFFF заменяет сумму на FDE8
                ;   уменьшает Row00.QuantityAndMark на прежнее требование, исполняет исходный LANG с событием 11 и дважды пересчитывает UsedTonnage
                ;   перерисовывает статус, генерирует новое предложение, печатает сообщение успеха, пишет CompletionCode=1 и ActiveCode=0
                ;   после этого один раз вызывает себя внутри обновления экрана, повторный вход не начисляет награду
                ;   возврат после завершения выбирает страницу 10 и снимает блокировку указателя, без завершения старшие биты страницы сохраняются
                ;   при Opcode32=C9 обычные пары, I, IM, IFF и память сохранены, R получает один M1 с сохранением бита 7, SP после RET входному+2
                ; Corrupt:
                ;   HL, DE, BC, AF, HL', DE', BC', AF', R, IX только при завершении
                ;   побочные записи DrawCaptionItem, PrintText и BuildSystemName, включая регистрацию, окно, курсор, bitmap, изменяемые операнды и временный CPU-стек
                ;   при завершении Money, Row00.QuantityAndMark, MissionState.ActiveCode и CompletionCode, UsedTonnage и побочные записи LANG, GenerateMissionOffer, DrawPlayerStatus, DrawMissionOfferName и ScreenUpdate
                ; Note:
                ;   это игровая операция внутри рисователя, повторный вызов может завершать миссию при изменившихся условиях
                ;   Carry перед ADC очищен успешным CP количества, перенос от сравнения ключа туда не доходит
                ;   FDE8 применяется только при переполнении, суммы FDE9..FFFF без переноса сохраняются
                ;   CompletionCode и ActiveCode сравниваются как коды 1, назначение прочих значений не приписывается отдельным битам
                ;   требование 0 допустимо для данного кода, генератор штатно создаёт 1..31, байты алгоритма не исправлены
                ;   проверка модели включает настоящий сценарий и все вложенные процедуры, HALT пробуждается фикстурой без IRQ
                ;   ROM модели не сверена с Unreal, сборка и нативное прохождение этим разбором не подтверждены
                ; -----------------------------------------
                ; чтение изменяемого индекса элемента условий миссии, RET в первом байте отключает всю операцию
Entry:          LD HL, #0000
                ; регистрация прямоугольника, рисование рамки и заголовка
                CALL @Station.DrawCaptionItem.Entry
                ; вывод пояснения перед требуемым количеством свободного тоннажа
                LD HL, @MissionTexts.TonnageCaption
                CALL @Station.PrintText.Entry
                ; печать байтового требования через четырёхразрядное числовое ядро
                LD A, (@MissionOffer.Entry.RequiredTonnage)
                LD C, A
                LD B, #00
                CALL @Station.Print4DigitCore.Entry
                ; вывод подписи награды, исходного денежного слова и суффикса
                LD HL, @MissionTexts.RewardCaption
                CALL @Station.PrintText.Entry
                LD BC, (@MissionOffer.Entry.Reward)
                CALL @Station.PrintWord.Entry
                LD HL, @MissionTexts.CurrencySuffix
                CALL @Station.PrintText.Entry
                ; проверка кода активной миссии после общей части условий
                LD A, (@MissionState.ActiveCode)
                CP #01
                JP Z, @Station.DrawMissionConditions.ActiveMission              ; переход, если ActiveCode равен 1, показать цель и проверить завершение

                ; выбор приглашения к заключению миссии при любом другом коде состояния
                LD HL, @MissionTexts.Invitation
                JP @Station.PrintText.Entry

                ; чтение упакованного ключа цели и выбор KARTA для построения имени
ActiveMission:  LD HL, (@MissionOffer.Entry.FirstWord)
                LD DE, (@MissionOffer.Entry.SecondWord)
                LD A, #11
                CALL @Station.SelectRamBank.Entry
                ; построение имени с обменом основных наборов регистров по BuildSystemName
                CALL @Map.BuildSystemName.Entry
                ; возврат банка станции для печати подписи цели и общего буфера имени
                LD A, #10
                CALL @Station.SelectRamBank.Entry
                LD HL, @MissionTexts.TargetCaption
                CALL @Station.PrintText.Entry
                LD HL, @SystemNameState.Buffer
                CALL @Station.PrintText.Entry
                ; сравнение первого слова текущего пункта с первым словом цели
                LD HL, (@SignatureInput.Entry.FirstWord)
                LD DE, (@MissionOffer.Entry.FirstWord)
                XOR A
                SBC HL, DE
                JP NZ, @Station.DrawMissionConditions.PrintReminder             ; переход, если первые слова различаются, вывести напоминание без награды

                ; сравнение второго слова текущего пункта с вторым словом цели
                LD HL, (@SignatureInput.Entry.SecondWord)
                LD DE, (@MissionOffer.Entry.SecondWord)
                XOR A
                SBC HL, DE
                JP NZ, @Station.DrawMissionConditions.PrintReminder             ; переход, если вторые слова различаются, вывести напоминание без награды

                ; проверка защиты от повторного завершения в текущем состоянии
                LD A, (@MissionState.CompletionCode)
                CP #01
                JP Z, @Station.DrawMissionConditions.PrintReminder              ; переход, если CompletionCode равен 1, вывести напоминание без повторной награды

                ; проверка сырого Row00.QuantityAndMark против RequiredTonnage, соседний MessageIndex загружается, но не сравнивается
                LD HL, (@MissionOffer.Entry.RequiredTonnage)
                LD A, (@OwnedCargoRows.Row00 + FOwnedCargoRow.QuantityAndMark)
                CP L
                JP C, @Station.DrawMissionConditions.PrintReminder              ; переход, если Row00.QuantityAndMark меньше RequiredTonnage, вывести напоминание без награды

                ; расчёт денежной суммы, успешный CP количества оставил Carry равным нулю
                LD HL, (@PlayerSaveHeader.Entry + FPlayerSaveHeader.Money)
                LD DE, (@MissionOffer.Entry.Reward)
                ADC HL, DE
                JP C, @Station.DrawMissionConditions.RewardOverflow             ; переход, если сумма денег и награды превысила FFFF, заменить её на 65000

                LD (@PlayerSaveHeader.Entry + FPlayerSaveHeader.Money), HL
                ; обновление Row00.QuantityAndMark вычитанием прежнего RequiredTonnage до генерации нового предложения
RemoveLoad:     LD A, (@OwnedCargoRows.Row00 + FOwnedCargoRow.QuantityAndMark)
                LD HL, @MissionOffer.Entry.RequiredTonnage
                SUB (HL)
                LD (@OwnedCargoRows.Row00 + FOwnedCargoRow.QuantityAndMark), A
                ; выбор полного байта страницы LANG и события 11 для двух пересчётов тоннажа
                LD A, #16
                CALL @Station.SelectMemoryPage.Entry
                LD A, #11
                LD (@ScriptCallState.EventCode), A
                CALL @Text.RunMarketScript.Entry
                ; возврат станции, обновление статуса и замена предложения настоящим генератором
                LD A, #10
                CALL @Station.SelectRamBank.Entry
                CALL @Station.DrawPlayerStatus.Entry
                CALL @Station.GenerateMissionOffer.Entry
                ; вывод исходного сообщения о полученной награде
                LD HL, @MissionTexts.Success
                CALL @Station.PrintText.Entry
                ; установка защиты завершения и снятие активности перед вложенной перерисовкой
                LD A, #01
                LD (@MissionState.CompletionCode), A
                XOR A
                LD (@MissionState.ActiveCode), A
                ; обновление цели, условий и статуса под снимком экрана, вложенный DrawMissionConditions уже видит ActiveCode=0
                CALL @Station.BeginScreenUpdate.Entry
                CALL @Station.DrawMissionOfferName.Entry
                CALL @Station.DrawMissionConditions.Entry
                CALL @Station.DrawPlayerStatus.Entry
                CALL @Station.EndScreenUpdate.Entry
                RET

                ; замена только переполнившейся денежной суммы исходным числом 65000
RewardOverflow: LD HL, @MissionOfferConst.RewardOverflow
                LD (@PlayerSaveHeader.Entry + FPlayerSaveHeader.Money), HL
                JP @Station.DrawMissionConditions.RemoveLoad

                ; выбор исходного напоминания при невыполненных условиях завершения
PrintReminder:  LD HL, @MissionTexts.Reminder
                JP @Station.PrintText.Entry

                endmodule
                endmodule
