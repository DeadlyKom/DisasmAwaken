                module Text
                module RequestFlightTransition
                ; документация [Text](../../Docs/FunctionDetails/Text.md)
                ; подробный разбор [команда W и переход в фиксированный код](../../Docs/StationTransition.md)
                ; возврат HL [событие стоянки и исходная таблица команд](../../Docs/StationScripts.md#возвращаемый-hl-события-16)
                ; вызов W после [переполнения BCD и проверки платы](../../Docs/StationNewsTransfer.md#повторное-копирование-после-открытия-новостей)
                ; -----------------------------------------
                ; команда W, установка байта события и вход в станционный переход
                ; исходная запись 5, файловые смещения #0103..#010A
                ; In:
                ;   LANG выбран, выполнены предусловия Station.PrepareFlightTransition.BeginTransition
                ;   при обычном диспетчере SP уже восстановлен в сохранённое состояние сценария
                ; Out:
                ;   MainLoopState.TransitionCode установлен FF, затем хвостовой вход Station.PrepareFlightTransition.BeginTransition с A=FF
                ;   до получателя HL, DE, BC, F, альтернативные и индексные регистры сохранены
                ;   при 9849=FF немедленный RET по текущему стеку, обычный сценарий завершается без NextCommand
                ;   при 9849 не FF переход в скопированный код 4200 по договору PrepareFlightTransition, без возврата в LANG
                ; Corrupt:
                ;   AF, R, MainLoopState.TransitionCode и эффекты Station.PrepareFlightTransition.BeginTransition
                ; Note:
                ;   W не вызывает ActivateInterfaceCallback и не создаёт дополнительного адреса возврата
                ;   FF сохраняется при проверке MainLoop, DEC даёт FE и переход к опросу действий без повторного BeginTransition
                ;   передача управления 4200 не доказывает загрузку ACTION либо игровой запуск
                ;   собственные три команды W добавляют 3 M1 до BeginTransition, копируемый загрузчик 4200 этой проверкой не исполняется
                ;   при исходном выборе "W" через DispatchToken HL=Text.RequestFlightTransition.Entry (#C103), ранний возврат без корабля сохраняет этот HL
                ; -----------------------------------------
                ; выбор исходного кода события FF перед станционным переходом
Entry:          LD A, #FF
                ; обновление байта события 9AB7 без вызова интерфейсной активации
                LD (MainLoopState.TransitionCode), A
                JP Station.PrepareFlightTransition.BeginTransition

                endmodule
                endmodule
