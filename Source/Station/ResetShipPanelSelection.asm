                module Station
                module ResetShipPanelSelection
                ; документация [Station](../../Docs/FunctionDetails/Station.md)
                ; подробный разбор [продажа выбранного груза, отложенные callback и порядок групп панелей](../../Docs/ControlPanelGroups.md)
                ; -----------------------------------------
                ; сброс режима списка, рамок выбора и первого компонента индекса банка 4
                ; исходная запись 4, файловые смещения #20CB..#20FE
                ; In:
                ;   AF - A сохраняемый селектор корабельных панелей, рабочие индексы DrawItemState.Index28 и Index29 допустимы
                ;   тень CurrentPage и аппаратный порт согласованы, bit5 снят, CPU-стек вне сменяемого окна
                ; Out:
                ;   HL - адрес FInterfaceItem.Flags элемента Index28, DE и BC сохранены
                ;   AF - A=(прежняя CurrentPage AND F8) OR 10, F от логического OR итоговой страницы
                ;   ShipPanelState.Selector получает входной A, PendingRedraw=1, OwnedMode=0, PanelHoverState.ShipsRow=FF
                ;   бит InterfaceFlags.FrameBit у Index29 установлен, затем у Index28 сброшен, прочие биты сохранены
                ;   байт E146 именно банка 4 равен нулю, итоговый банк 0 с сохранёнными старшими управляющими разрядами
                ;   альтернативные и индексные регистры, I и IFF сохранены, SP обычного возврата равен входному SP+2
                ; Corrupt:
                ;   HL, AF, R, Selector, PendingRedraw, OwnedMode и PanelHoverState.ShipsRow
                ;   бит FrameBit записей Index29 и Index28, D3DPreviewState.RowOperand именно банка 4, CurrentPage и порт #7FFD
                ;   четыре временных байта CPU-стека последнего CALL и сохранения BC
                ; Note:
                ;   при одинаковых индексах последующий RES выигрывает, итоговый бит 0 сброшен
                ;   Selector не нормализуется до 0 или 1, все входные байты записываются без проверки
                ;   PendingRedraw является операндом периодического входа 68EA, ненулевое значение выбирает обновление через 68CC
                ;   OwnedMode выбирает источник списка, ноль использует таблицу доступности системы, ненулевое значение использует текущие индексы 9849 или 984A
                ;   назначение всех категорий Selector и полного алгоритма банка 4 этим договором не объявляется установленным
                ;   вызов не рисует экран, прежний номер банка не восстанавливается
                ;   собственные инструкции дают 24 M1, два GetItemField по 15 M1 и два SelectRamBank по 13 M1, всего 80 M1 без IRQ
                ;   модель сверяет каждый шаг полного R и все восемь банков, включая точные четыре остаточных байта стека, минимальный SP равен входному минус четыре
                ; -----------------------------------------
                ; при возврате прерывания в Entry + 1 на месте адреса Selector выполняется LD B, #69
                ; [повтор до следующего прерывания](../../Docs/RepaintChain.md#исполнение-кадров-на-экране)
                ; сохранение полного селектора списка без нормализации
Entry:          LD (ShipPanelState.Selector), A
                ; запрос отложенного обновления периодическим входом 68EA
                LD A, #01
                LD (ShipPanelState.PendingRedraw), A
                ; отмена прежней полосы наведения списка кораблей
                LD A, #FF
                LD (PanelHoverState.ShipsRow), A
                ; выбор доступного в системе списка вместо текущего владения
                XOR A
                LD (ShipPanelState.OwnedMode), A
                ; расчёт адреса флагов управляющего элемента 29 для установки формы рамки
                LD HL, (DrawItemState.Index29)
                LD A, FInterfaceItem.Flags
                CALL Station.GetItemField.Entry
                SET InterfaceFlags.FrameBit, (HL)
                ; расчёт адреса флагов управляющего элемента 28 для сброса формы рамки
                LD HL, (DrawItemState.Index28)
                LD A, FInterfaceItem.Flags
                CALL Station.GetItemField.Entry
                RES InterfaceFlags.FrameBit, (HL)
                ; выбор банка D3D и сброс номера строки модели
                LD A, #14
                CALL Station.SelectRamBank.Entry
                XOR A
                LD (D3DPreviewState.RowOperand), A
                ; возврат в банк станционного кода с сохранением старших разрядов страницы
                LD A, #10
                CALL Station.SelectRamBank.Entry
                RET

                endmodule
                endmodule
