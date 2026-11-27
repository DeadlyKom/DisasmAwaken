                module ArchiveEngine
                module PollFighterKeys
                ; Документация [клавиши и выбор действия](../../Docs/FighterAssets.md#клавиши-и-выбор-действия)
                ; Договор [регистры, порты и накопление](../../Docs/FighterAssets.md#договор-опроса-клавиш-бойца)
                ; -----------------------------------------
                ; преобразование девяти клавиш в биты двух накопителей бойца
                ; In:
                ;   IX - доступная FArchiveEngineFighter с исходными тройками портов и однобитовыми масками клавиш
                ;   Side=0 выбирает Primary0..Primary4, любое ненулевое значение Mirror0..Mirror4
                ;   PrimaryBits и ExtraBits доступны для накопления, слово возврата не пересекается с записью бойца
                ; Out:
                ;   HL=IX+#48, DE содержит D=IXH и E=#10, BC равен порту последней дополнительной клавиши
                ;   AF=#0042, A' равен итоговому ExtraBits при последней нажатой клавише, иначе её маске, F'=0
                ;   HL', DE', BC', IX, IY, I, IM, IFF и выбранные страницы сохранены
                ;   PrimaryBits и ExtraBits содержат прежние биты OR новые нажатия, старшие разряды не очищены
                ;   SP после RET равен входному+2, RAM CPU-стека не записывается
                ; Corrupt:
                ;   HL, DE, BC, AF, AF', R, PrimaryBits и ExtraBits по нажатым клавишам
                ; Note:
                ;   выполняются пять чтений основной и четыре дополнительной группы, ноль в маске порта означает нажатие
                ;   каждая нажатая клавиша вызывает запись накопленного OR, даже если соответствующий бит уже был установлен
                ;   дополнительная раскладка Extra0..Extra3 не зависит от Side, PreviousExtra и Request не меняются
                ;   собственных CALL, PUSH, записей CPU-стека и вывода в порты нет, состояние клавиатуры может меняться между IN
                ;   для исходных таблиц число M1 равно 156+5*K при Side=0, иначе 157+5*K, где K число сработавших клавиш
                ;   R увеличивается на число M1 с сохранением бита 7, подавление повторных дополнительных клавиш делает селектор
                ; -----------------------------------------
                ; проверка стороны и выбор первой строки раскладки
Entry:          LD HL, @FArchiveEngineFighter.Primary0
                LD A, (IX + @FArchiveEngineFighter.Side)
                OR A
                JR Z, @ArchiveEngine.PollFighterKeys.Primary                    ; переход, если сторона прямая, оставить исходный порядок клавиш

                LD HL, @FArchiveEngineFighter.Mirror0
Primary:        LD D, IXH
                LD E, IXL
                ADD HL, DE
                LD A, @ArchiveEngineConst.PrimaryKeyCount
                LD E, #01

                ; чтение порта основной клавиши и проверка её активного нуля
PrimaryKey:     EX AF, AF'
                LD C, (HL)
                INC HL
                LD B, (HL)
                INC HL
                IN A, (C)
                AND (HL)
                INC HL
                JR NZ, @ArchiveEngine.PollFighterKeys.NextPrimary               ; переход, если основная клавиша отпущена, пропустить запись бита

                LD A, E
                OR (IX + @FArchiveEngineFighter.PrimaryBits)
                LD (IX + @FArchiveEngineFighter.PrimaryBits), A
NextPrimary:    SLA E
                EX AF, AF'
                DEC A
                JR NZ, @ArchiveEngine.PollFighterKeys.PrimaryKey                ; переход, если остались основные клавиши

                ; дополнительная группа использует одну раскладку для обеих сторон
                LD HL, @FArchiveEngineFighter.Extra0
                LD D, IXH
                LD E, IXL
                ADD HL, DE
                LD A, @ArchiveEngineConst.ExtraKeyCount
                LD E, #01

                ; чтение дополнительной клавиши и проверка её активного нуля
ExtraKey:       EX AF, AF'
                LD C, (HL)
                INC HL
                LD B, (HL)
                INC HL
                IN A, (C)
                AND (HL)
                INC HL
                JR NZ, @ArchiveEngine.PollFighterKeys.NextExtra                 ; переход, если дополнительная клавиша отпущена, пропустить запись бита

                LD A, E
                OR (IX + @FArchiveEngineFighter.ExtraBits)
                LD (IX + @FArchiveEngineFighter.ExtraBits), A
NextExtra:      SLA E
                EX AF, AF'
                DEC A
                JR NZ, @ArchiveEngine.PollFighterKeys.ExtraKey                  ; переход, если остались дополнительные клавиши

                RET

                endmodule
                endmodule
