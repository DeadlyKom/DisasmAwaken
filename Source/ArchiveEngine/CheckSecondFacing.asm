                module ArchiveEngine
                module CheckSecondFacing
                ; Документация [кадры и действия](../../Docs/ArchiveEngineAnimation.md)
                ; Договор и проверка [сторона второго бойца](../../Docs/ArchiveEngineAnimation.md#договор-проверки-стороны-второго-бойца)
                ; -----------------------------------------
                ; запрос разворота второго бойца при несоответствии стороны взаимному X
                ; In:
                ;   обе записи бойцов содержат PositionX, вторая также содержит Side и Request
                ;   Request и TurnPending второй записи доступны для записи
                ;   внешнее слово возврата и два байта ниже входного SP доступны, не пересекаются с кодом и записями
                ; Out:
                ;   HL, DE и C сохранены, B равен исходному PositionX первого бойца
                ;   при ненулевой Side разворот проверен только если второй PositionX меньше первого
                ;   при нулевой Side разворот проверен только если второй PositionX не меньше первого
                ;   без вызова RequestFighterTurn A равен второму PositionX, F от CP второго X с первым, IX сохранён
                ;   при вызове IX указывает на вторую запись, AF и условные записи полей определены RequestFighterTurn
                ;   HL', DE', BC', AF', IY, I, IM, IFF и выбранные страницы сохранены
                ;   SP после RET равен входному+2, при вызове изменены два байта под входным SP
                ; Corrupt:
                ;   BC, AF, IX, R, SP, два байта CPU-стека и Request либо TurnPending второй записи по ветви
                ; Note:
                ;   при Request=34 или 35 вызов не пишет поля, но IX всё равно получает адрес второй записи
                ;   Side не меняется, Y здесь не проверяется, любой ненулевой Side выбирает одну и ту же ветвь
                ;   без вызова затраты равны 9 M1, 80 базовых тактов при ненулевой Side либо 85 при нулевой
                ;   вызов добавляет к затратам RequestFighterTurn 12 M1 и 106 тактов при ненулевой Side
                ;   при нулевой Side добавлены 13 M1 и 123 такта, задержки памяти не учтены
                ;   R сохраняет старший бит и увеличивает младшие семь на число M1 по модулю 128
                ; -----------------------------------------
                ; проверка текущей стороны второго бойца
Entry:          LD A, (@ArchiveFighters.Second)
                OR A
                JR Z, @ArchiveEngine.CheckSecondFacing.Direct                   ; переход, если сторона прямая, проверить противоположное условие

                ; сравнение X второго и первого бойцов для зеркальной стороны
                LD A, (@ArchiveFighters.First.PositionX)
                LD B, A
                LD A, (@ArchiveFighters.Second.PositionX)
                CP B
                JR NC, @ArchiveEngine.CheckSecondFacing.Done                    ; переход, если второй боец справа или на том же X, оставить сторону

                LD IX, @ArchiveFighters.Second
                CALL @ArchiveEngine.RequestFighterTurn.Entry
Done:           RET

                ; сравнение тех же X для прямой стороны
Direct:         LD A, (@ArchiveFighters.First.PositionX)
                LD B, A
                LD A, (@ArchiveFighters.Second.PositionX)
                CP B
                JR C, @ArchiveEngine.CheckSecondFacing.Done                     ; переход, если второй боец левее первого, оставить сторону

                LD IX, @ArchiveFighters.Second
                CALL @ArchiveEngine.RequestFighterTurn.Entry
                JR @ArchiveEngine.CheckSecondFacing.Done

                endmodule
                endmodule
