                module Action
                module ScanActionKeys
                ; проверка [индексные чтения и отрицательная адресация маски](../../Docs/ActionObjectRecords.md#все-индексные-чтения-и-записи-полётных-фаз)
                ; проверка [тройки клавиш и состояние IFF](../../Docs/ControlsTemporaryModule.md#тройки-клавиш-в-одном-проходе-сканера)
                ; проверка [непрерывное удержание и общие точки отсечения](../../Docs/ActionContinuousKeyClip.md)
                ; документация [алгоритм и проверка](../../Docs/ActionMotionVectorTail.md)
                ; проверка [поворот через обработчики клавиш](../../Docs/ActionObjectStateDispatch.md#поворот-через-обработчики-клавиш)
                ; -----------------------------------------
                ; обход 27 клавиатурных условий и программные вызовы обработчиков
                ; исходная запись 17, перенесённое ядро 6000..7F8E, смещения #115A..#118A
                ; In:
                ;   доступны 27 входных условий и соответствующие слова целей, на стеке внешний возврат
                ;   B задаётся строкой порта, младший байт порта равен #FE, доступен байт режима по #A85F
                ;   при допуске обработчик должен вернуть управление на RestoreKeyScanFrame либо выполнить свой явный переход
                ; Out:
                ;   при ненулевом результате AND сканирование продолжается, при нулевом вызывается выбранный обработчик
                ;   программный вызов сохраняет HL, DE, BC и IX, возвратная рамка восстанавливается в RestoreKeyScanFrame
                ;   после последнего условия хвост LatchControlsAndDecay завершает обработку
                ; Corrupt:
                ;   HL, DE, BC, AF, IX, R и стек, далее изменения зависят от обработчика и хвоста затухания
                ; Note:
                ;   27-е слово цели физически пересекается с кодом, отдельная запись не добавлена
                ;   двадцать шесть отдельных целей описаны, последний шаг использует перекрытое слово C0C9
                ;   при постоянном условии FD, 02 и исходном банке 0 последний шаг входит в ClipInsideToTopLeft
                ;   в непрерывной модели 128 кадров FD, 02 скрытый вызов оборачивает OutputSize с FE на 02 в кадре 120, допустимость геометрического входа не доказана
                ;   [клавиатурная рамка и проверенные возвраты](../../Docs/ActionKeyDispatchPrefix.md)
                ; -----------------------------------------
                ; подготовка указателей условий и целей, первый шаг сдвигает адрес цели на два.
Entry:          LD IX, ActionKeyScanInputs.Index00.RowSelect
                LD DE, ActionKeyHandlerPointers.Index00 - FKeyHandlerPointer
                LD L, ActionKeyScanConst.ScanStart
                LD C, KeyboardConst.Input
                ; проверка окончания 27 входных условий.
ScanNext:       DEC L
                JR Z, Action.LatchControlsAndDecay.Entry                        ; переход, если все условия просмотрены, завершить затуханием

                ; чтение порта выбранной строки и проверка маски допуска.
                LD B, (IX + FKeyScanInput.RowSelect)
                INC IX
                INC IX
                INC DE
                INC DE
                IN A, (C)
                ; проверка маски предыдущей записи, IX уже указывает на следующую пару.
                AND (IX - ActionKeyScanConst.PrevMaskBack)
                JR NZ, Action.ScanActionKeys.ScanNext                           ; переход, если маскированный результат ненулевой, пропустить обработчик

                ; создание рамки и программного возврата перед JP (HL).
                PUSH HL
                PUSH DE
                PUSH BC
                PUSH IX
                LD A, (DE)
                LD L, A
                INC DE
                LD A, (DE)
                LD H, A
                LD A, (ActionMissileLaunchState.CommandDelay)
                AND A
                LD DE, Action.RestoreKeyScanFrame.Entry
                PUSH DE
                JP (HL)

                endmodule
                endmodule
