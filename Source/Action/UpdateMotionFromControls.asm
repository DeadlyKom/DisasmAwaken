                module Action
                module UpdateMotionFromControls
                ; документация [алгоритм и проверка](../../Docs/ActionMotionVectorTail.md)
                ; проверка [поворот через обработчики клавиш](../../Docs/ActionObjectStateDispatch.md#поворот-через-обработчики-клавиш)
                ; -----------------------------------------
                ; обработка управления и расчёт трёх смещений из знакового слова
                ; исходная запись 17, перенесённое ядро 6000..7F8E, смещения #10A9..#10E8
                ; In:
                ;   SpeedWord, коэффициенты C20..C22 и состояние управления доступны, банк 0 выбран, пары направления согласованы как 0000 либо ED44
                ;   входные порты и обработчики удовлетворяют договору ScanActionKeys, стек находится в общей RAM
                ; Out:
                ;   при MotionOpcode=3A после двух первых вызовов Component0..2 получают произведения SpeedWord на эффективные коэффициенты C20..C22
                ;   для пар 0000 коэффициент не меняется, для ED44 берётся его восьмибитное отрицание, исходное 80 остаётся 80
                ;   при MotionOpcode=3A IX содержит StoreThird, SP восстанавливается, окончательный RET снимает внешний возврат
                ;   при MotionOpcode=C9 после двух первых вызовов следует RET без пересчёта Component0..2, IX и регистры остаются от вызываемых процедур
                ; Corrupt:
                ;   HL, DE, BC, AF, HL', DE', BC', AF', IX, IY, R, управление и три слова результата
                ; Note:
                ;   хвост с исходным опкодом 3A проверен для всех 65536 значений слова, сквозной вариант без клавиш проверен отдельно
                ;   для знакового SpeedWord w и эффективного знакового коэффициента a от -127 до 127 результат равен w*a/128 с усечением к нулю
                ;   для байта коэффициента 80 результат равен нулю по исходной особенности MultiplySignedScaled, это не насыщение
                ;   внутренний масштаб описывает смещение за обновление, физическая единица скорости и длительность шага не установлены
                ;   входные и выходные эффекты отдельных клавиатурных обработчиков определяются их договорами
                ;   произвольный опкод не покрывается договором, [команда свободного полёта](../../Docs/ActionFreeFlightCommand.md) записывает только 3A или C9
                ;   [переключатель вида](../../Docs/ActionViewDirectionCommand.md) создаёт три согласованные пары, задний хвост проверен отдельно на всех 65536 словах
                ; -----------------------------------------
                ; обработка слова около нуля и опрос клавиатуры перед расчётом смещений.
Entry:          CALL Action.StepNearZeroWord.Entry
                CALL Action.ScanActionKeys.Entry
                ; масштабирование слова первым коэффициентом третьей строки.
ScaleMotion:    LD A, (ActionPatchedVectorCoeffs.C20)
                ; пара изменяемого кода, 0000 даёт две NOP, ED44 даёт NEG загруженного коэффициента.
NegateFirst:    NOP
                NOP
                LD DE, (ActionPanelGaugesState.SpeedWord)
                LD IX, Action.UpdateMotionFromControls.StoreFirst
                JP Action.MultiplySignedScaled.Entry

StoreFirst:     LD (ActionScaledVectorState.Component0), HL
                ; масштабирование того же слова вторым коэффициентом.
                LD A, (ActionPatchedVectorCoeffs.C21)
                ; пара изменяемого кода, 0000 даёт две NOP, ED44 даёт NEG загруженного коэффициента.
NegateSecond:   NOP
                NOP
                LD DE, (ActionPanelGaugesState.SpeedWord)
                LD IX, Action.UpdateMotionFromControls.StoreSecond
                JP Action.MultiplySignedScaled.Entry

StoreSecond:    LD (ActionScaledVectorState.Component1), HL
                ; масштабирование того же слова третьим коэффициентом.
                LD A, (ActionPatchedVectorCoeffs.C22)
                ; пара изменяемого кода, 0000 даёт две NOP, ED44 даёт NEG загруженного коэффициента.
NegateThird:    NOP
                NOP
                LD DE, (ActionPanelGaugesState.SpeedWord)
                LD IX, Action.UpdateMotionFromControls.StoreThird
                JP Action.MultiplySignedScaled.Entry

StoreThird:     LD (ActionScaledVectorState.Component2), HL
                RET

                endmodule
                endmodule
