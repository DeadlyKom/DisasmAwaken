                module ArchiveEngine
                module RequestFighterTurn
                ; Документация [кадры и действия](../../Docs/ArchiveEngineAnimation.md)
                ; Договор и проверка [запрос разворота](../../Docs/ArchiveEngineAnimation.md#договор-запроса-разворота)
                ; -----------------------------------------
                ; запрос немедленного либо отложенного разворота бойца
                ; In:
                ;   IX - доступная запись бойца с Request и доступными для записи Request и TurnPending
                ;   внешнее слово возврата доступно на CPU-стеке и не пересекается с изменяемыми полями
                ; Out:
                ;   HL, DE, BC сохранены, AF определяется исходным Request
                ;   при Request=34 или 35 A равен исходному Request, F=#62, записи в RAM отсутствуют
                ;   при Request=0, 1, 2, 4, 9 или 11 A=34 и Request=34, прежний TurnPending сохранён
                ;   в этой ветви F=#42 для 0, 1, 2 и 4, F=#4A для 9 и 11
                ;   для остальных Request A=1 и TurnPending=1, Request сохранён, F от CP исходного Request с 11
                ; флаг, Z=1 при уже запрошенном либо немедленно запрошенном развороте, Z=0 при отложенном
                ;   HL', DE', BC', AF', IX, IY, I, IM, IFF и выбранные страницы сохранены
                ;   SP после RET равен входному+2, собственных записей CPU-стека и портов нет
                ; Corrupt:
                ;   AF, R, SP и Request либо TurnPending в соответствующей ветви
                ; Note:
                ;   немедленный запрос не сбрасывает прежний отложенный разворот, Side здесь не меняется
                ;   повторная запись того же значения также выполняется, Z не является признаком изменения RAM
                ;   Request=34 даёт 4 M1 и 37 базовых тактов, Request=35 даёт 6 M1 и 49 тактов
                ;   для списка 0, 1, 2, 4, 9, 11 затраты равны 12+2*n M1 и 98+14*n тактов, n от 0 до 5
                ;   отложенная ветвь даёт 22 M1 и 163 такта, задержки памяти не учтены
                ;   R сохраняет старший бит и увеличивает младшие семь на число M1 по модулю 128
                ; -----------------------------------------
                ; проверка, что разворот ещё не запрошен и не завершается
Entry:          LD A, (IX + @FArchiveEngineFighter.Request)
                CP @ArchiveFighterAction.TurnBegin
                RET Z                                                           ; выход, если уже запрошено начало разворота

                CP @ArchiveFighterAction.TurnFinish
                RET Z                                                           ; выход, если запрошено завершение разворота

                ; проверка списка действий, допускающих немедленный переход
                CP @ArchiveFighterAction.Idle
                JR Z, @ArchiveEngine.RequestFighterTurn.TurnNow                 ; переход, если действие Idle, запросить разворот сейчас

                CP @ArchiveFighterAction.WalkFwd
                JR Z, @ArchiveEngine.RequestFighterTurn.TurnNow                 ; переход, если действие WalkFwd, запросить разворот сейчас

                CP @ArchiveFighterAction.WalkBack
                JR Z, @ArchiveEngine.RequestFighterTurn.TurnNow                 ; переход, если действие WalkBack, запросить разворот сейчас

                CP @ArchiveFighterAction.DuckEnter
                JR Z, @ArchiveEngine.RequestFighterTurn.TurnNow                 ; переход, если действие DuckEnter, запросить разворот сейчас

                CP @ArchiveFighterAction.BlockStand
                JR Z, @ArchiveEngine.RequestFighterTurn.TurnNow                 ; переход, если действие BlockStand, запросить разворот сейчас

                CP @ArchiveFighterAction.BlockDuck
                JR Z, @ArchiveEngine.RequestFighterTurn.TurnNow                 ; переход, если действие BlockDuck, запросить разворот сейчас

                ; запоминание отложенного разворота
                LD A, #01
                LD (IX + @FArchiveEngineFighter.TurnPending), A
                RET

                ; установка запроса начала разворота
TurnNow:        LD A, @ArchiveFighterAction.TurnBegin
                LD (IX + @FArchiveEngineFighter.Request), A
                RET

                endmodule
                endmodule
