                module Station
                module SelectPurchaseMode
                ; Документация [исходные кнопки продажи и покупки, FF собственного типа, банк 4 и общий вход](../../Docs/ModelTradeMode.md)
                ; -----------------------------------------
                ; Выбор каталога покупки, сброс строки просмотра и переключение контура кнопок
                ; исходная запись 4, файловые смещения #1D10..#1D2D
                ; In:
                ;   DE содержит индекс выбранной новой кнопки, штатно 29, HL входа отдельного параметра не задаёт
                ;   BC сохраняемый контекст, AF содержит Carry запрета действия, при Carry=1 других условий не требуется
                ;   при Carry=0 банк станции 0 выбран, CurrentPage=10 либо 18, реальные переключения банка не заблокированы
                ;   D3D загружен в банк 4, RowOperand доступен, обе записи кнопок удовлетворяют SwitchItemContour и DrawCenteredItem
                ;   Selector и текущие собственные типы доступны, допустимость последующего 3D-показа обеспечивает вызывающий код
                ; Out:
                ;   при входном Carry=1 сохранены регистры кроме R, флаги, память, страницы и порты, SP после RET входному+2
                ;   при Carry=0 RowOperand банка 4=0, PendingRedraw=1, банк возвращён в 0 с сохранением экранного бита
                ;   OwnedMode=0, старый индекс всегда DrawItemState.Index28, новый индекс равен входному DE
                ;   HL и DE содержат индекс новой кнопки, BC сохранён, AF содержит A=C3 и F последнего текстового прохода SwitchItemContour
                ;   H', DE', BC', IX, IY, I, IFF и IM сохранены, L' и AF' рабочие по SwitchItemContour
                ;   у старой кнопки сброшен только Flags.bit0, у новой установлен, обе рамки перерисованы, UpdateBlocked=0
                ;   SP обычного возврата входному+2, собственного немедленного 3D-кадра нет, запрос обслужит последующий периодический проход
                ; Corrupt:
                ;   HL, DE, AF, L', AF', R, RowOperand банка 4, PendingRedraw, OwnedMode, Flags двух кнопок, bitmap, курсор и карта владельцев
                ;   StationState.CurrentPage и порт #7FFD, текстовое окно, растровые и текстовые операнды по SwitchItemContour
                ;   временные слова CPU-стека CALL и FCenteredItemFrame, на раннем RET C записей RAM нет
                ; Note:
                ;   OwnedMode является целым режимом, здесь записываются только 0 покупки либо 1 продажи, независимые флаговые биты не вводятся
                ;   SelectRamBank объединяет весь аргумент со старшими битами тени, страницы 10/18 переходят в 14/1C и обратно
                ;   договоры указателя и центрируемых элементов сохраняются, модель не объявляет независимый oracle всего итогового bitmap
                ;   ранний RET C даёт 1 M1, вклад SwitchItemContour и прочих детей в R учитывается отдельно
                ;   разрешённый Entry даёт 13 собственных M1, прямой ApplyMode только 4 M1 и не выполняет банковый сброс
                ;   ApplyMode по 7A78 принимает DE новой кнопки, обходит RET C, не сбрасывает RowOperand и PendingRedraw
                ;   в ApplyMode HL заменяется Index28, OwnedMode=0 и выполняется тот же SwitchItemContour, этот хвост использует SelectSaleMode при собственном FF
                ; -----------------------------------------
Entry:          RET C                                                           ; выход, если входной Carry установлен, действие запрещено

                ; выбор банка 4 для сброса будущей строки просмотра
                LD A, @ShipPreviewConst.PreviewPage
                CALL @Station.SelectRamBank.Entry
                ; обновление только RowOperand, остальные байты D3D не меняются
                XOR A
                LD (@D3DPreviewState.RowOperand), A
                ; возврат банка станции с сохранённым экранным битом
                LD A, @StationIrqConst.StationPage
                CALL @Station.SelectRamBank.Entry
                ; установка запроса периодического обновления
                LD A, #01
                LD (@ShipPanelState.PendingRedraw), A
                ; ApplyMode обходит защиту Carry и сброс строки, ноль выбирает каталог покупки
ApplyMode:      XOR A
                LD (@ShipPanelState.OwnedMode), A
                ; чтение старого индекса кнопки продажи, DE новой кнопки передаётся без изменения
                LD HL, (@DrawItemState.Index28)
                JP @Station.SwitchItemContour.Entry

                endmodule
                endmodule
