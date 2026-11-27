                module ArchiveEngine
                module ComposeCombatFrame
                ; Документация [запуск и цикл ENGINE](../../Docs/ArchiveEngineStartup.md)
                ; Документация [составной договор](../../Docs/ArchiveEngineTimerRaster.md#составной-договор-кадра)
                ; -----------------------------------------
                ; наложение кадров второго и первого бойцов, затем цифр таймера
                ; In:
                ;   рабочий растр и текущие записи бойцов подготовлены
                ;   FrameWidth и FrameHeight ненулевые, SpriteBank каждого бойца в пределах 0..3
                ;   таблица зеркальных битов построена, договоры DrawFighter и DrawTimerDigits соблюдены
                ;   доставка IRQ и NMI исключена, изменяемые операнды не используются повторным входом
                ;   ниже входного SP свободны 8 байтов для Pentagon, 10 для Scorpion либо 14 для ATM-2, рамка не перекрывает данные и код
                ; Out:
                ;   на рабочем растре обновлены оба бойца и цифры, прежний фон цифр сохранён
                ;   фон цифр сохраняется после обоих бойцов, первый боец накладывается поверх второго
                ;   PreviousMirror=Side, PreviousAddress=FrameDest, PreviousY=DrawY, PreviousWidth=FrameWidth и PreviousHeight=FrameHeight обеих записей
                ;   HL = (Background + 1 - 16 * RowBytes) AND #FFFF
                ;   DE = ArchiveTimerRaster.Font + 32 * (Seconds AND #0F) + 32
                ;   BC = RowBytes, AF = #0042, IX = ArchiveTimerRaster.Buffer + 33
                ;   AF' содержит последний правый пиксель цифры и флаги последнего вычитания шага
                ;   выбрана страница SpriteBank первого бойца, таймер её не переключает
                ;   ArchiveEnginePages.State.CurrentCode=8+SpriteBank первого бойца, Background содержит рассчитанный адрес левой цифры
                ;   IY, I, IM и IFF сохранены, SP после обычного RET равен входному плюс два
                ;   под входным SP остаётся возврат DrawTimerDigits #4071, временные байты не очищены
                ; Corrupt:
                ;   HL, DE, BC, AF, HL', DE', BC', AF', IX, R, банковое окно и временная рамка стека
                ;   рабочий растр, поля PreviousMirror/Address/Y/Width/Height обеих записей, ArchiveTimerRaster.Buffer и Address.Background
                ;   ArchiveEnginePages.State.CurrentCode, временная рамка до 8, 10 либо 14 байтов по селектору
                ; Note:
                ;   HL', DE' и BC' сохраняются при двух прямых бойцах
                ;   иначе в них остаётся результат последнего зеркального DrawFighter
                ;   порядок вызовов фиксирован, второй боец, первый боец, затем две цифры
                ;   число M1 равно сумме четырёх вложенных вызовов плюс 9 собственных выборок
                ;   собственные команды обёртки добавляют 106 базовых тактов к четырём вложенным вызовам
                ;   R сохраняет бит 7, младшие семь бит увеличены на число M1 modulo 128
                ; -----------------------------------------
Entry:          CALL @ArchiveEngine.CalculateTimerAddress.Entry
                LD IX, @ArchiveFighters.Second
                CALL @ArchiveEngine.DrawFighter.Entry
                LD IX, @ArchiveFighters.First
                CALL @ArchiveEngine.DrawFighter.Entry
                CALL @ArchiveEngine.DrawTimerDigits.Entry
                RET

                endmodule
                endmodule
