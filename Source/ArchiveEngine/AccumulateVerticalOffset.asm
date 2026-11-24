                module ArchiveEngine
                module AccumulateVerticalOffset
                ; Документация [кадры и действия](../../Docs/ArchiveEngineAnimation.md)
                ; Договор и проверка [произвольный максимум и условная запись](../../Docs/ArchiveEngineAnimation.md#договор-накопления-вертикального-кандидата)
                ; -----------------------------------------
                ; расчёт требуемого вертикального смещения по нижней строке кадра
                ; In:
                ;   BC - B, прежний байтовый максимум, исходный C не используется, IX - доступная запись с DrawY и FrameHeight
                ;   младший MaxVertical доступен для сравнения, VerticalOffset доступен для записи
                ;   внешнее слово возврата доступно на CPU-стеке и не пересекается с VerticalOffset
                ; Out:
                ;   HL сохранён ниже ScrollYTrigger, иначе равен адресу MaxVertical, DE сохранён
                ;   C содержит исходный DrawY, B сохранён при отказе либо получает записанный кандидат
                ;   ниже порога A=(DrawY+FrameHeight) AND #FF, F от CP с ScrollYTrigger, VerticalOffset сохранён
                ;   иначе A=min(нижняя строка-ScrollYTrigger, младший байт MaxVertical), F от CP кандидата с входным B
                ;   кандидат не ниже входного B записан в VerticalOffset и B, иначе оба прежних значения сохранены
                ; флаг, Carry=0 означает выполненную запись VerticalOffset, Carry=1 означает отказ
                ; флаг, Z=1 означает запись кандидата, равного входному B
                ;   HL', DE', BC', AF', IX, IY, I, IM, IFF и выбранные страницы сохранены
                ;   SP после RET равен входному+2, собственных записей CPU-стека и портов нет
                ; Corrupt:
                ;   HL, BC, AF, R, SP и VerticalOffset при принятом кандидате
                ; Note:
                ;   ScrollYTrigger=#A6, перенос суммы DrawY+FrameHeight отбрасывается до сравнения
                ;   кандидат не выше 89, но входной B не ограничивается и может остаться больше 89
                ;   отсутствие кандидата не обнуляет старый VerticalOffset, при равенстве входному B запись всё равно выполняется
                ;   старший MaxVertical не читается, кандидат, равный пределу, также выбирает ветвь чтения младшего байта MaxVertical
                ;   ранний отказ даёт 8 M1 и 64 базовых такта, задержки памяти не учтены
                ;   без чтения предела отказ по B даёт 14 M1 и 109 тактов, запись 17 M1 и 130
                ;   с чтением предела отказ по B даёт 15 M1 и 111 тактов, запись 18 M1 и 132
                ;   R сохраняет старший бит и увеличивает младшие семь на число M1 по модулю 128
                ; -----------------------------------------
                ; вычисление байтовой нижней строки кадра и проверка ScrollYTrigger
Entry:          LD A, (IX + @FArchiveEngineFighter.DrawY)
                LD C, A
                LD A, (IX + @FArchiveEngineFighter.FrameHeight)
                ADD A, C
                CP @ArchiveEngineConst.ScrollYTrigger
                RET C                                                           ; выход, если нижняя строка меньше порога 166

                ; ограничение кандидата максимальным смещением окна
                SUB @ArchiveEngineConst.ScrollYTrigger
                LD HL, @ArchiveEngineScene.View.MaxVertical
                CP (HL)
                JR C, @ArchiveEngine.AccumulateVerticalOffset.CompareMaximum    ; переход, если кандидат меньше предела, оставить его

                LD A, (HL)

                ; проверка накопленного максимума перед записью
CompareMaximum: CP B
                RET C                                                           ; выход, если кандидат меньше ранее найденного смещения

                LD (@ArchiveEngineScene.View.VerticalOffset), A
                LD B, A
                RET

                endmodule
                endmodule
