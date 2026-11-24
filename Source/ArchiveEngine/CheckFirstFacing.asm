                module ArchiveEngine
                module CheckFirstFacing
                ; Документация [кадры и действия](../../Docs/ArchiveEngineAnimation.md)
                ; Договор и проверка [сторона первого бойца](../../Docs/ArchiveEngineAnimation.md#договор-проверки-стороны-первого-бойца)
                ; -----------------------------------------
                ; запрос разворота первого бойца при несоответствии стороны взаимному X
                ; In:
                ;   обе записи бойцов содержат PositionX, первая также содержит Side и Request
                ;   Request и TurnPending первой записи доступны для записи
                ;   внешнее слово возврата и два байта ниже входного SP доступны, не пересекаются с кодом и записями
                ; Out:
                ;   HL, DE и C сохранены, B равен исходному PositionX второго бойца
                ;   при ненулевой Side разворот проверен только если первый PositionX меньше второго
                ;   при нулевой Side разворот проверен только если первый PositionX не меньше второго
                ;   без вызова RequestFighterTurn A равен первому PositionX, F от CP первого X со вторым, IX сохранён
                ;   при вызове IX указывает на первую запись, AF и условные записи полей определены RequestFighterTurn
                ;   HL', DE', BC', AF', IY, I, IM, IFF и выбранные страницы сохранены
                ;   SP после RET равен входному+2, при вызове изменены два байта под входным SP
                ; Corrupt:
                ;   BC, AF, IX, R, SP, два байта CPU-стека и Request либо TurnPending первой записи по ветви
                ; Note:
                ;   при Request=34 или 35 вызов не пишет поля, но IX всё равно получает адрес первой записи
                ;   Side не меняется, Y здесь не проверяется, любой ненулевой Side выбирает одну и ту же ветвь
                ;   без вызова затраты равны 9 M1, 80 базовых тактов при ненулевой Side либо 85 при нулевой
                ;   вызов добавляет к затратам RequestFighterTurn 12 M1 и 106 тактов при ненулевой Side
                ;   при нулевой Side добавлены 13 M1 и 123 такта, задержки памяти не учтены
                ;   R сохраняет старший бит и увеличивает младшие семь на число M1 по модулю 128
                ; -----------------------------------------
                ; проверка текущей стороны первого бойца
Entry:          LD A, (@ArchiveFighters.First)
                OR A
                JR Z, @ArchiveEngine.CheckFirstFacing.Direct                    ; переход, если сторона прямая, проверить противоположное условие

                ; сравнение X первого и второго бойцов для зеркальной стороны
                LD A, (@ArchiveFighters.Second.PositionX)
                LD B, A
                LD A, (@ArchiveFighters.First.PositionX)
                CP B
                JR NC, @ArchiveEngine.CheckFirstFacing.Done                     ; переход, если первый боец справа или на том же X, оставить сторону

                LD IX, @ArchiveFighters.First
                CALL @ArchiveEngine.RequestFighterTurn.Entry
Done:           RET

                ; сравнение тех же X для прямой стороны
Direct:         LD A, (@ArchiveFighters.Second.PositionX)
                LD B, A
                LD A, (@ArchiveFighters.First.PositionX)
                CP B
                JR C, @ArchiveEngine.CheckFirstFacing.Done                      ; переход, если первый боец левее второго, оставить сторону

                LD IX, @ArchiveFighters.First
                CALL @ArchiveEngine.RequestFighterTurn.Entry
                JR @ArchiveEngine.CheckFirstFacing.Done

                endmodule
                endmodule
