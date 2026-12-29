                module Action
                module StartFlight
                ; документация [вход и кадры](../../Docs/ActionFlightCycle.md)
                ; документация [Action](../../Docs/FunctionDetails/Action.md)
                ; -----------------------------------------
                ; вывод панели из страницы 6 и инициализация полётного режима
                ; исходная запись 17, файловые смещения #482D..#4858
                ; In:
                ;   загружены ACTION, CONTROL и распакованная панель в банке 6
                ;   доступны контекст параметров, очередь и экран, порт 7FFD разблокирован
                ;   SP находится в общей RAM и допускает рабочие рамки дочерних процедур
                ; Out:
                ;   скопировано #1B00 байтов панели, обновлены шкалы и счётчик, активированы параметры
                ;   созданы 35 точек, в очередь передан элемент #F1AB, после вызова восстановлен прежний DE
                ;   HL=#C546, AF=#1042, страница #10, прерывания выключены
                ;   SP равен входному, исполнение продолжается в MainLoop
                ; Corrupt:
                ;   HL, DE, BC, AF, HL', DE', BC', AF', IX, R, IFF, экран, контекст параметров, точки, очередь, 7FFD и стек
                ; Note:
                ;   DE на выходе берётся из состояния после активации параметров, а не из входа StartFlight
                ;   исходный JP из InitializeFlight не создаёт возврата, MainLoop начинается последовательно
                ;   модель проверяет копирование и страницы с подменённым чтением TR-DOS
                ; -----------------------------------------
Entry:          DI
                ; вывод распакованной панели в банк 5, пока виден экран банка 7
                ; [байт панели по #50D2](../../Docs/ActionPerspective.md#переходы-при-чтении-фазы-вместо-индекса) копируется из #D0D2 банка 6
                LD A, ActionBankPage.LoadPanel
                CALL Action.SelectMemoryPage.Entry
                LD HL, ScreenUpdateConst.BankWindow
                LD DE, ScreenUpdateConst.BaseScreen
                LD BC, ScreenUpdateConst.ScreenBytes
                LDIR
                ; включение заполненного экрана банка 5 и возврат к коду ACTION в банке 0
                LD A, ActionBankPage.Runtime
                CALL Action.SelectMemoryPage.Entry
                CALL Action.RefreshFlightPanel.Entry
                LD A, ActionBankPage.Controls
                CALL Action.SelectMemoryPage.Entry
                CALL Controls.BuildAndActivateParameters.Entry
                CALL Action.InitializeBankedBufferPoints.Entry
                PUSH DE
                LD DE, ControlsFlightText.SystemsReady
                CALL Action.QueueTextItemBank1.Entry
                POP DE
                ; JP Action.MainLoop.Entry, продолжение в MainLoop.asm

                endmodule
                endmodule
