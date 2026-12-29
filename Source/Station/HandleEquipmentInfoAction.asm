                module Station
                module HandleEquipmentInfoAction
                ; документация [LF-описание, сохранённый указатель, полный счётчик и байтовый пропуск](../../Docs/EquipmentInfo.md)
                ; -----------------------------------------
                ; закрытие либо прокрутка документации оснащения, выбор единицей пустой
                ; исходная запись 4, файловые смещения #0D32..#0D59
                ; In:
                ;   HL, DE, BC, AF и IX удовлетворяют RepaintAndFlag и CloseMenuOnRow
                ;   для прокрутки выполняются договоры UpdateEquipmentInfo, PrintEquipmentInfo и ScrollWindowRows
                ;   TopRow допустим для списка строк, окно безопасно для очистки, ввод и IRQ удовлетворяют прокрутке
                ; Out:
                ;   при Carry RepaintAndFlag немедленно возвращается его контекст, включая обязательный Carry после настоящего рисования
                ;   при Carry=0 и его A=1 выполняется пустая ветвь после DEC A с основным AF=0042
                ;   при совпадении символьных строк CloseMenuOnRow удаляет только текущий ключ, после его Z=1 выполняется RET
                ;   иначе UpdateEquipmentInfo заново ищет запись и считает строки, RenderCall=PrintEquipmentInfo, EndLimit=LineCount
                ;   ScrollWindowRows получает A=8 и HL=TopRow, полный результат HL сохраняется в TopRow
                ;   выходные регистры прокрутки соответствуют её договору, обычный выход даёт DE исходного PointerXY, AF=0044 и страницу 10
                ;   SP после обычного возврата входному+2, альтернативные и индексные регистры согласно фактически исполненным помощникам
                ; Corrupt:
                ;   HL, DE, BC, AF, BC' по прокрутке, AF', список, экраны, указатель, окно, SourcePointer, LineCount, TopRow и операнды, R и временные слова CPU-стека
                ; Note:
                ;   в отличие от справки действие не удаляет связанные панели оснащения, закрывается только документация
                ;   верхний индекс хранится словом, но callback использует его младший байт для числа пропусков
                ;   исходные ранние выходы, байтовые переполнения и ограничения геометрии не исправлены
                ; -----------------------------------------
                ; перерисовка и обработка геометрии до действия документации
Entry:          CALL Station.RepaintAndFlag.Entry
                RET C                                                           ; выход, если RepaintAndFlag вернул Carry, дальнейшее действие подавлено

                ; проверка селектора 1, выбор в документации не выполняется
                DEC A
                JP Z, Station.HandleEquipmentInfoAction.NoSelection             ; переход, если возвращённый селектор равен 1, завершить без выбора

                ; условное закрытие текущей панели по совпадению символьных строк Y
                CALL Station.CloseMenuOnRow.Entry
                RET Z                                                           ; выход, если CloseMenuOnRow совпал со строкой и выполнил удаление

                ; обновление начала текущего LF-описания и его числа визуальных строк
                CALL Station.UpdateEquipmentInfo.Entry
                ; обновление callback прокрутки на печать сохранённого описания
                LD HL, Station.PrintEquipmentInfo.Entry
                LD (ScrollState.RenderCall), HL
                ; чтение полного предела строк из операнда LineCount
                LD HL, #0000
                LD (ScrollState.EndLimit), HL
                ; подготовка отступа 8 и сохранённого слова TopRow
                LD A, #08
                LD HL, #0000
                CALL Station.ScrollWindowRows.Entry
                ; сохранение полного итогового индекса прокрутки
                LD (EquipmentInfoState.TopRow), HL
                RET

                ; пустая ветвь выбора документации
NoSelection:    RET

                endmodule
                endmodule
