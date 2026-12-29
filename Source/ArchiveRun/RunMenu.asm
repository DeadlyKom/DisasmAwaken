                module ArchiveRun
                module RunMenu
                ; документация [архивное меню](../../Docs/StartArchiveMenu.md)
                ; -----------------------------------------
                ; подготовка двух экранов и кадровый опрос клавиш архивного меню
                ; In:
                ;   RUN загружен по #6000, доступны страницы 5 и 7
                ;   исходные экраны, шрифт и таблицы сохранены, paging доступен, прежний Selected=0..2
                ;   Current=0..2 и ModeItem.Caption согласованы, NMI и посторонние писатели не вмешиваются
                ; Out:
                ;   обычного возврата нет, подтверждение Start передаёт управление загрузчику
                ;   до первого IRQ на входе FrameWait HL=#6179, DE=#5F01, BC=0, A=#5E, F от EnableMenuInterrupts, IX у конца Options
                ;   SP=#6000, I=#5E, IM 2, IFF=1, Selected=1, LastItem=2, Records у главного заголовка, Cursor=#D02E
                ;   Visible=1, в окне страница 7, бордюр чёрный, таблица IM2 и переходник подготовлены
                ; Corrupt:
                ;   HL, DE, BC, AF, AF', IX, SP, R, I, IM, IFF, обе экранные страницы и состояние меню
                ;   LastKey, Current, ModeItem.Caption, операнд BlinkCounter, векторы IM2, переходник и временные кадры CPU-стека
                ;   порты #FE и #7FFD, отображение памяти, при Start также MemoryMode и Descriptor, далее по договору ROM
                ; Note:
                ;   начальная фаза до первого HALT без принятого IRQ даёт 30190 M1, младшие семь битов R увеличены на это число, бит 7 сохранён
                ;   альтернативные и индексные регистры кроме IX сохранены начальной фазой, входной стек заменён без чтения его слова возврата
                ;   начальная фаза не сбрасывает LastKey, Current, ModeItem.Caption, MemoryMode и BlinkCounter, повторный вход сохраняет их
                ;   каждый клавиатурный проход начинает E=ArchiveRunConst.NoKeyCode, последний проверенный активный код задаёт LastKey
                ;   LastKey является числовым кодом, не набором битов
                ;   коды 1 и 2 означают направления, 3 подтверждение, подавление сравнивает код предыдущего прохода
                ;   несколько активных клавиш одного прохода обрабатываются последовательно, их вызовы не объединяются в одно действие
                ;   начальная фаза использует до двенадцати временных байтов под #6000, глубина клавиатурных вызовов и IRQ задаётся их договорами
                ; -----------------------------------------
                ; установка стека и чёрного бордюра
Entry:          DI
                LD SP, ArchiveRunConst.StackTop
                XOR A
                OUT (#FE), A

                ; копирование обоих исходных экранов в страницы 5 и 7
                LD A, #00
                CALL ArchiveRun.SetVisibleScreen.Entry
                LD HL, ArchiveRunImages.MainScreen
                CALL ArchiveRun.CopyScreen.Entry
                LD A, #01
                CALL ArchiveRun.SetVisibleScreen.Entry
                LD HL, ArchiveRunImages.ShadowScreen
                CALL ArchiveRun.CopyScreen.Entry

                ; вывод начального списка, стрелки выбора и подготовка IRQ
                LD HL, ArchiveRunMenus.MainCount
                CALL ArchiveRun.RenderMenu.Entry
                CALL ArchiveRun.ToggleSelectionMarker.Entry
                CALL ArchiveRun.EnableMenuInterrupts.Entry

                ; ожидание кадра и смена видимого экрана
FrameWait:      HALT
                LD A, (ArchiveRunState.Visible)
                XOR #01
                CALL ArchiveRun.SetVisibleScreen.Entry

                ; сброс кода действия кадра и проверка Caps Shift
                LD E, ArchiveRunConst.NoKeyCode
                LD BC, KeyboardConst.RowCapsV
                IN A, (C)
                BIT KeyBit.KeyCapsShift, A
                JR Z, ArchiveRun.RunMenu.CursorKeys                             ; переход, если нажат Caps Shift, проверить клавиши курсора

                ; проверка 9 и 8 в строке цифр
                LD BC, KeyboardConst.Row06
                IN A, (C)
                BIT KeyBit.Key9, A
                CALL Z, ArchiveRun.MoveSelectionUp.Entry                        ; вызов, если нажата 9, выбрать предыдущий пункт
                BIT KeyBit.Key8, A
                CALL Z, ArchiveRun.MoveSelectionDown.Entry                      ; вызов, если нажата 8, выбрать следующий пункт

                ; проверка 0 для подтверждения
ConfirmZero:    BIT KeyBit.Key0, A
                CALL Z, ArchiveRun.InvokeSelection.Entry                        ; вызов, если нажат 0, выполнить выбранный пункт

                ; проверка Enter
                LD BC, KeyboardConst.RowEnterH
                IN A, (C)
                BIT KeyBit.KeyEnter, A
                CALL Z, ArchiveRun.InvokeSelection.Entry                        ; вызов, если нажат Enter, выполнить выбранный пункт

                ; проверка Q и W для движения к предыдущему пункту
                LD BC, KeyboardConst.RowQT
                IN A, (C)
                BIT KeyBit.KeyQ, A
                CALL Z, ArchiveRun.MoveSelectionUp.Entry                        ; вызов, если нажата Q, выбрать предыдущий пункт
                BIT KeyBit.KeyW, A
                CALL Z, ArchiveRun.MoveSelectionUp.Entry                        ; вызов, если нажата W, выбрать предыдущий пункт

                ; проверка A и S для движения к следующему пункту
                LD BC, KeyboardConst.RowAG
                IN A, (C)
                BIT KeyBit.KeyA, A
                CALL Z, ArchiveRun.MoveSelectionDown.Entry                      ; вызов, если нажата A, выбрать следующий пункт
                BIT KeyBit.KeyS, A
                CALL Z, ArchiveRun.MoveSelectionDown.Entry                      ; вызов, если нажата S, выбрать следующий пункт

                ; проверка Space для подтверждения
                LD BC, KeyboardConst.FirstPort
                IN A, (C)
                BIT KeyBit.KeySpace, A
                CALL Z, ArchiveRun.InvokeSelection.Entry                        ; вызов, если нажат Space, выполнить выбранный пункт

                ; запись последнего кода действия для блокировки удерживаемой клавиши
                LD A, E
                LD (ArchiveRunState.LastKey), A
                JR ArchiveRun.RunMenu.FrameWait

                ; проверка цифровых курсоров при удержании Caps Shift
CursorKeys:     LD BC, KeyboardConst.Row06
                IN A, (C)
                BIT KeyBit.Key7, A
                CALL Z, ArchiveRun.MoveSelectionUp.Entry                        ; вызов, если нажата 7 вместе с Caps Shift, выбрать предыдущий пункт
                BIT KeyBit.Key6, A
                CALL Z, ArchiveRun.MoveSelectionDown.Entry                      ; вызов, если нажата 6 вместе с Caps Shift, выбрать следующий пункт
                JR ArchiveRun.RunMenu.ConfirmZero

                endmodule
                endmodule
