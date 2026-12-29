                module Station
                module UpdateShipListHover
                ; документация [Station](../../Docs/FunctionDetails/Station.md)
                ; подробный разбор [точные ограничения, изменяемые строки и различие пиксельного и строчного входов](../../Docs/PanelHover.md)
                ; -----------------------------------------
                ; обновление XOR-полосы списка Корабли с сохранением номера только по Z=0
                ; исходная запись 4, файловые смещения #0A7C..#0A8B
                ; In:
                ;   IX - допустимая FInterfaceItem списка Корабли, подготовлены указатель, шрифт, таблицы адресации и банковое XOR-ядро
                ;   список рисования непуст и завершается исходным маркером, PointerY=0..191, выбран станционный банк 0
                ;   PanelHoverState.ShipsRow содержит прежний номер либо FF, его операнд доступен для записи
                ;   действуют договоры UpdateRowHover, XorItemRow, XorPointerRow, SuspendPointer и ResumePointer
                ; Out:
                ;   HL, DE, BC и AF принадлежат UpdateRowHover
                ;   HL', DE', BC' сохраняются, AF' рабочий только на обновлении указателя, IX и IY сохраняются
                ;   перед UpdateRowHover установлены HL=DrawModelListPanel.Entry, DE с младшим отступом 1B и старшим ModelListState.HoverRows, A прежний номер
                ;   перед ClampRowHeight D содержит число строк, E=27 пикселей
                ;   при позднем отказе повторной проверки D остаётся высотой в пикселях, она попадает в ShipsRow
                ;   [границы индексов рынка](../../Docs/StationTransportTradeTables.md#какие-индексы-даёт-список-кораблей)
                ;   при Z=1 возвращённого UpdateRowHover сохранённый номер не меняется, выходные регистры принадлежат соответствующей ветви отказа или совпадения
                ;   при Z=0 весь возвращённый A записан в PanelHoverState.ShipsRow, даже если A=0 либо повторная проверка вернула высоту
                ;   при соблюдении договоров SP обычного возврата равен входному SP+2, I, IFF и IM не меняются
                ; Corrupt:
                ;   HL, DE, BC, AF, AF', R
                ;   bitmap полосы, MapHighlightState.WidthSkip банка 1, StationState.CurrentPage, управление 7FFD и временные слова CPU-стека
                ;   PointerState.UpdateBlocked, PointerState.RestoredFlag, PointerState.SpriteBase, PointerState.BackgroundAddr и PointerState.VisibleRows
                ;   InterfaceState.HoverItem, InterfaceState.HoverCallback и строки PointerBackground
                ;   PanelHoverState.ShipsRow при возвращённом Z=0
                ; Note:
                ;   обновление допускается лишь для точного адреса рисователя в последнем слове списка
                ;   Z показывает отсутствие обновления, он не равнозначен нулю A
                ;   две проверки PointerY не атомарны, обёртка не исправляет служебный результат позднего отказа
                ;   при [повторном попадании](../../Docs/PreviewSetup.md#выбор-из-исходного-каталога) в текущий каталог номер строки меньше свежего счётчика ModelListState.HoverRows
                ;   рисователь сбрасывает свой операнд строки в FF после замены фона, эта обёртка сама фон панели не рисует
                ;   названия списков взяты из исходных заголовков и текстов, назначение действий их строк этим контрактом не устанавливается
                ;   DrawModelListPanel записывает вычисленный счётчик в 67D2, поэтому во время игры D не обязан равняться исходному 30
                ; -----------------------------------------
                ; выбор отступа 27 пикселей и текущего счётчика ModelListState.HoverRows, исходно 30
Entry:          LD DE, PanelHoverConst.IndentedRows
                ; выбор точного рисователя, который должен быть последним в списке
                LD HL, Station.DrawModelListPanel.Entry
                ; чтение изменяемого номера прежней XOR-полосы, FF означает её отсутствие
                LD A, TradePanelConst.NoRow
                ; проверка положения указателя и обновление полосы через UpdateRowHover
                CALL Station.UpdateRowHover.Entry
                RET Z                                                           ; выход, если UpdateRowHover вернул Z=1, сохранить прежний номер

                ; сохранение полного результата A только по Z=0, нулевая строка тоже допустима
                LD (PanelHoverState.ShipsRow), A
                RET

                endmodule
                endmodule
