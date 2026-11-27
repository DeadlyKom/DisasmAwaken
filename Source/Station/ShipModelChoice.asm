                module Station
                module ShipModelChoice
                ; Документация [единица после RepaintAndFlag, строка FF, сброс описания, пять ключей и физический хвост удаления](../../Docs/ShipModelActions.md)
                ; -----------------------------------------
                ; Пустая ветвь действия и отдельное применение выбранной строки с отложенной перерисовкой
                ; исходная запись 4, файловые смещения #0A55..#0A7B
                ; In:
                ;   Entry не принимает параметров и сразу возвращается, ApplyChoice является отдельным входом по 67AA
                ;   HL, DE, BC исходный контекст экранного обновления ApplyChoice, AF в нём не является параметром
                ;   для ApplyChoice PanelHoverState.ShipsRow содержит полный байт строки, код и слова описания доступны для записи
                ;   для ApplyChoice выполняются договоры BeginScreenUpdate, EndScreenUpdate, указателя и переключения банка без аппаратной блокировки
                ;   для ApplyChoice активные рамки CPU-стека не перекрывают код, экраны, копию банка 7 и изменяемое состояние
                ;   для обоих входов исходные команды и допустимый внешний возврат сохранены, IRQ и NMI не вмешиваются
                ; Out:
                ;   Entry сохраняет HL, DE, BC, AF, HL', DE', BC', AF', IX, IY, I, IM и IFF, память и порты, SP после RET равен входному+2
                ;   Entry сохраняет бит 7 R, младшие семь бит увеличены на один M1 по модулю 128
                ;   ApplyChoice возвращает HL=0, DE и BC сохранены, AF=010C
                ;   HL', DE', BC', IX и IY ApplyChoice сохранены, AF' зависит от ResumePointer, I, IM и IFF сохраняются
                ;   при ShipsRow!=FF в банк 4 записан байт RowOperand, при FF прежний байт сохранён
                ;   всё слово ModelDescriptionState.TopRow обнулено даже при FF, PendingRedraw=1
                ;   CurrentPage=10, выбран банк станции 0 и базовый экран, UpdateBlocked=0, SP после RET входному+2
                ;   после возврата EndScreenUpdate в ApplyChoice выполняются три M1, бит 7 R сохранён, младшие семь бит увеличены на три по модулю 128
                ; Corrupt:
                ;   Entry меняет SP и R по обычному возврату
                ;   ApplyChoice меняет HL, AF, AF' по указателю, SP, R, RowOperand банка 4 при непустой строке, TopRow, PendingRedraw, CurrentPage, порт 7FFD, временные рамки, экранную копию банка 7 и состояние указателя по договорам экранного обновления
                ; Note:
                ;   номер строки не ограничивается числом моделей, FF только запрещает конкретную запись, допустимость других значений обеспечивает вызывающий код
                ;   BeginScreenUpdate и EndScreenUpdate выполняются даже при FF, периодический callback здесь не меняется
                ;   модель не рисуется немедленно, PendingRedraw проверяет вызванный AnimateShipPreview, сам запрос не устанавливает callback
                ;   проверены все строки и два прежних байта модели, обе страницы, полное слово сброса и точная последовательность OUT
                ;   ApplyChoice имеет 14 собственных M1 при FF и 15 иначе, два SelectRamBank добавляют 26, внешний CALL и BeginScreenUpdate с EndScreenUpdate не включены
                ;   полный M1 экранных процедур в составной проверке не доказан, их изменение R наблюдается только по модулю 128
                ; -----------------------------------------
                ; пустая ветвь действия, применение выбранной строки начинается отдельно в ApplyChoice
Entry:          RET

                ; сохранение базового экрана в банке 7 и начало скрытого обновления состояния выбора
ApplyChoice:    CALL @Station.BeginScreenUpdate.Entry
                ; выбор банка 4 перед изменением операнда номера модели
                LD A, @ShipPreviewConst.PreviewPage
                CALL @Station.SelectRamBank.Entry
                ; чтение выбранной строки и проверка числового маркера отсутствия FF
                LD A, (@PanelHoverState.ShipsRow)
                CP @TradePanelConst.NoRow
                JR Z, @Station.ShipModelChoice.ReturnBank0                      ; переход, если строка равна FF, сохранить прежний номер модели

                ; запись строки в существующий операнд LD A по E146 именно банка 4
                LD (@D3DPreviewState.RowOperand), A
                ; возврат окна RAM в банк станции 0 при сохранённом скрытом экране
ReturnBank0:    LD A, @StationIrqConst.StationPage
                CALL @Station.SelectRamBank.Entry
                ; обнуление всего 16-битного начала описания независимо от наличия выбранной строки
                LD HL, #0000
                LD (@ModelDescriptionState.TopRow), HL
                ; возобновление указателя и возврат видимого базового экрана
                CALL @Station.EndScreenUpdate.Entry
                ; установка отложенного запроса, новый кадр здесь не рисуется
                LD A, #01
                LD (@ShipPanelState.PendingRedraw), A
                RET

                endmodule
                endmodule
