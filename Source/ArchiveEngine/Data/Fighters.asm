                module ArchiveFighters
                ; документация [физическая запись бойца](../../../Docs/FighterAssets.md#физические-записи-бойцов)
                ; при Width=Height=0, FrameSource=#00FF и FrameDest=#7700 ошибочный поток достигает обоих экземпляров.
                ; при зеркальном ударе таблица отражения может измениться до чтения этих байтов.
                ; [проверка шести переходов](../../../Docs/ArchiveEngineAnimation.md#семь-байтов-сцены-и-бойцов) останавливается при первой порче инструкции.
                ; разбор [соседние поля в ошибочном пиксельном потоке](../../../Docs/FighterAssets.md#соседние-поля-в-ошибочном-пиксельном-потоке)
First:          FArchiveEngineFighter {
                    #00,                                                        ; Side, сторона бойца
                    {                                                           ; FrameSource, адрес кадра
                        #00,                                                    ; Low
                        #00                                                     ; High
                    },
                    {                                                           ; FrameDest, адрес рабочего растра
                        #00,                                                    ; Low
                        #00                                                     ; High
                    },
                    #00,                                                        ; Request, запрошенное действие
                    #FF,                                                        ; LoadedAction, FF требует первичной загрузки
                    #00,                                                        ; PreviousWidth, ширина прежнего кадра
                    #00,                                                        ; WidthGap, рисунок пары с маской PreviousWidth, чтение по #47E0 либо #4799, в прямой ветви ноль не добавляет биты
                    #00,                                                        ; PreviousHeight, высота прежнего кадра
                    #00,                                                        ; HeightGap, рисунок пары с маской PreviousHeight, чтение по #47E0 либо #4799, в прямой ветви ноль не добавляет биты
                    {                                                           ; PreviousAddress, прежний адрес рисования
                        #00,                                                    ; Low
                        #00                                                     ; High
                    },
                    {                                                           ; BarBase, база таблицы BAR
                        #00,                                                    ; Low
                        #C0                                                     ; High
                    },
                    #00,                                                        ; StepIndex, номер шага
                    #00,                                                        ; StepTicks, задержка шага
                    #00,                                                        ; FrameWidth, ширина кадра
                    #00,                                                        ; FrameHeight, высота кадра
                    #00,                                                        ; PreviousMirror, сторона предыдущего кадра
                    #25,                                                        ; PositionX, начальный X
                    #0C,                                                        ; PositionY, начальный Y
                    #00,                                                        ; PreviousY, прежняя рисуемая строка
                    #00,                                                        ; SpriteBank, индекс BD
                    #00,                                                        ; StepCount, число шагов
                    {                                                           ; Steps, адрес шагов
                        #00,                                                    ; Low
                        #00                                                     ; High
                    },
                    #23,                                                        ; DrawX, начальный рисуемый X
                    #00,                                                        ; DrawY, рисуемая строка
                    #00,                                                        ; ActionFlags, флаг, бит 6 задаёт повтор
                    {                                                           ; Primary0, W, прыжок
                        KeyboardConst.RowQT,                                    ; строка клавиши W
                        KeyMask.KeyW                                            ; маска нажатия W
                    },
                    {                                                           ; Primary1, S, приседание
                        KeyboardConst.RowAG,                                    ; строка клавиши S
                        KeyMask.KeyS                                            ; маска нажатия S
                    },
                    {                                                           ; Primary2, D, движение вправо
                        KeyboardConst.RowAG,                                    ; строка клавиши D
                        KeyMask.KeyD                                            ; маска нажатия D
                    },
                    {                                                           ; Primary3, A, движение влево
                        KeyboardConst.RowAG,                                    ; строка клавиши A
                        KeyMask.KeyA                                            ; маска нажатия A
                    },
                    {                                                           ; Primary4, V, блок
                        KeyboardConst.RowCapsV,                                 ; строка клавиши V
                        KeyMask.KeyV                                            ; маска нажатия V
                    },
                    {                                                           ; Mirror0, клавиша W
                        KeyboardConst.RowQT,                                    ; строка клавиши W
                        KeyMask.KeyW                                            ; маска нажатия W
                    },
                    {                                                           ; Mirror1, клавиша S
                        KeyboardConst.RowAG,                                    ; строка клавиши S
                        KeyMask.KeyS                                            ; маска нажатия S
                    },
                    {                                                           ; Mirror2, клавиша A
                        KeyboardConst.RowAG,                                    ; строка клавиши A
                        KeyMask.KeyA                                            ; маска нажатия A
                    },
                    {                                                           ; Mirror3, клавиша D
                        KeyboardConst.RowAG,                                    ; строка клавиши D
                        KeyMask.KeyD                                            ; маска нажатия D
                    },
                    {                                                           ; Mirror4, клавиша V
                        KeyboardConst.RowCapsV,                                 ; строка клавиши V
                        KeyMask.KeyV                                            ; маска нажатия V
                    },
                    {                                                           ; Extra0, C, нижний удар рукой
                        KeyboardConst.RowCapsV,                                 ; строка клавиши C
                        KeyMask.KeyC                                            ; маска нажатия C
                    },
                    {                                                           ; Extra1, F, верхний удар рукой
                        KeyboardConst.RowAG,                                    ; строка клавиши F
                        KeyMask.KeyF                                            ; маска нажатия F
                    },
                    {                                                           ; Extra2, B, нижний удар ногой
                        KeyboardConst.FirstPort,                                ; строка клавиши B
                        KeyMask.KeyB                                            ; маска нажатия B
                    },
                    {                                                           ; Extra3, G, верхний удар ногой
                        KeyboardConst.RowAG,                                    ; строка клавиши G
                        KeyMask.KeyG                                            ; маска нажатия G
                    },
                    #00,                                                        ; RepeatStep, шаг повтора
                    #00,                                                        ; PrimaryBits, пока нет основных нажатий
                    #00,                                                        ; ExtraBits, пока нет дополнительных нажатий
                    {                                                           ; Rules, таблица правил перехода
                        LOW(ArchiveFighterRules.Action00),                      ; Low
                        HIGH(ArchiveFighterRules.Action00)                      ; High
                    },
                    #00,                                                        ; FramePending, ожидание шага
                    #00,                                                        ; PreviousExtra, предыдущие дополнительные нажатия
                    #00,                                                        ; NextAction, следующее действие
                    {                                                           ; MoveX, знаковое смещение
                        #00,                                                    ; Low
                        #00                                                     ; High
                    },
                    #00                                                         ; TurnPending, отложенный разворот
                }

Second:         FArchiveEngineFighter {
                    #01,                                                        ; Side, сторона бойца
                    {                                                           ; FrameSource, адрес кадра
                        #00,                                                    ; Low
                        #00                                                     ; High
                    },
                    {                                                           ; FrameDest, адрес рабочего растра
                        #00,                                                    ; Low
                        #00                                                     ; High
                    },
                    #00,                                                        ; Request, запрошенное действие
                    #FF,                                                        ; LoadedAction, FF требует первичной загрузки
                    #00,                                                        ; PreviousWidth, ширина прежнего кадра
                    #00,                                                        ; WidthGap, маска пары с рисунком PreviousHeight, чтение по #47DE либо #4794, в прямой ветви ноль отбрасывает прежний пиксель
                    #00,                                                        ; PreviousHeight, высота прежнего кадра
                    #00,                                                        ; HeightGap, маска пары с рисунком PreviousAddress.Low, чтение по #47DE либо #4794, в прямой ветви ноль отбрасывает прежний пиксель
                    {                                                           ; PreviousAddress, прежний адрес рисования
                        #00,                                                    ; Low
                        #00                                                     ; High
                    },
                    {                                                           ; BarBase, база таблицы BAR
                        #00,                                                    ; Low
                        #D0                                                     ; High
                    },
                    #00,                                                        ; StepIndex, номер шага
                    #00,                                                        ; StepTicks, задержка шага
                    #00,                                                        ; FrameWidth, ширина кадра
                    #00,                                                        ; FrameHeight, высота кадра
                    #00,                                                        ; PreviousMirror, сторона предыдущего кадра
                    #34,                                                        ; PositionX, начальный X
                    #0C,                                                        ; PositionY, начальный Y
                    #00,                                                        ; PreviousY, прежняя рисуемая строка
                    #00,                                                        ; SpriteBank, индекс BD
                    #00,                                                        ; StepCount, число шагов
                    {                                                           ; Steps, адрес шагов
                        #00,                                                    ; Low
                        #00                                                     ; High
                    },
                    #36,                                                        ; DrawX, начальный рисуемый X
                    #00,                                                        ; DrawY, рисуемая строка
                    #00,                                                        ; ActionFlags, флаг, бит 6 задаёт повтор
                    {                                                           ; Primary0, 7, прыжок
                        KeyboardConst.Row06,                                    ; строка клавиши 7
                        KeyMask.Key7                                            ; маска нажатия 7
                    },
                    {                                                           ; Primary1, U, приседание
                        KeyboardConst.RowPY,                                    ; строка клавиши U
                        KeyMask.KeyU                                            ; маска нажатия U
                    },
                    {                                                           ; Primary2, I, движение вправо
                        KeyboardConst.RowPY,                                    ; строка клавиши I
                        KeyMask.KeyI                                            ; маска нажатия I
                    },
                    {                                                           ; Primary3, Y, движение влево
                        KeyboardConst.RowPY,                                    ; строка клавиши Y
                        KeyMask.KeyY                                            ; маска нажатия Y
                    },
                    {                                                           ; Primary4, Enter, блок
                        KeyboardConst.RowEnterH,                                ; строка клавиши Enter
                        KeyMask.KeyEnter                                        ; маска нажатия Enter
                    },
                    {                                                           ; Mirror0, клавиша 7
                        KeyboardConst.Row06,                                    ; строка клавиши 7
                        KeyMask.Key7                                            ; маска нажатия 7
                    },
                    {                                                           ; Mirror1, клавиша U
                        KeyboardConst.RowPY,                                    ; строка клавиши U
                        KeyMask.KeyU                                            ; маска нажатия U
                    },
                    {                                                           ; Mirror2, клавиша Y
                        KeyboardConst.RowPY,                                    ; строка клавиши Y
                        KeyMask.KeyY                                            ; маска нажатия Y
                    },
                    {                                                           ; Mirror3, клавиша I
                        KeyboardConst.RowPY,                                    ; строка клавиши I
                        KeyMask.KeyI                                            ; маска нажатия I
                    },
                    {                                                           ; Mirror4, клавиша Enter
                        KeyboardConst.RowEnterH,                                ; строка клавиши Enter
                        KeyMask.KeyEnter                                        ; маска нажатия Enter
                    },
                    {                                                           ; Extra0, K, нижний удар рукой
                        KeyboardConst.RowEnterH,                                ; строка клавиши K
                        KeyMask.KeyK                                            ; маска нажатия K
                    },
                    {                                                           ; Extra1, O, верхний удар рукой
                        KeyboardConst.RowPY,                                    ; строка клавиши O
                        KeyMask.KeyO                                            ; маска нажатия O
                    },
                    {                                                           ; Extra2, L, нижний удар ногой
                        KeyboardConst.RowEnterH,                                ; строка клавиши L
                        KeyMask.KeyL                                            ; маска нажатия L
                    },
                    {                                                           ; Extra3, P, верхний удар ногой
                        KeyboardConst.RowPY,                                    ; строка клавиши P
                        KeyMask.KeyP                                            ; маска нажатия P
                    },
                    #00,                                                        ; RepeatStep, шаг повтора
                    #00,                                                        ; PrimaryBits, пока нет основных нажатий
                    #00,                                                        ; ExtraBits, пока нет дополнительных нажатий
                    {                                                           ; Rules, таблица правил перехода
                        LOW(ArchiveFighterRules.Action00),                      ; Low
                        HIGH(ArchiveFighterRules.Action00)                      ; High
                    },
                    #00,                                                        ; FramePending, ожидание шага
                    #00,                                                        ; PreviousExtra, предыдущие дополнительные нажатия
                    #00,                                                        ; NextAction, следующее действие
                    {                                                           ; MoveX, знаковое смещение
                        #00,                                                    ; Low
                        #00                                                     ; High
                    },
                    #00                                                         ; TurnPending, отложенный разворот
                }

                endmodule
