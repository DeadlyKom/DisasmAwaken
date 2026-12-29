                module Station
                module PrepareFlightTransition
                ; документация [Station](../../Docs/FunctionDetails/Station.md)
                ; подробный разбор [проверка выбора, две страницы экрана и копирование перехода](../../Docs/StationTransition.md)
                ; документация [физические поля переносимого состояния](../../Docs/MapDistanceAndRenderState.md)
                ; -----------------------------------------
                ; подготовка перехода со станции к полёту через активацию элемента или прямой вход
                ; исходная запись 4, файловые смещения #20FF..#216B
                ; In:
                ;   на Entry HL задаёт callback и запасную цель, DE выбранный индекс, AF селектор, выполнены предусловия ActivateInterfaceCallback
                ;   на BeginTransition доступен CurrentModels.ShipIndex, стек вне изменяемых экранных и банковых областей
                ;   при выборе не FF физический #7FFD допускает смену страницы, фиксированный код 7EC0..7FBF доступен
                ;   исходный контекст 983B..9A3A доступен, область 4000..42FF допускает замену
                ; Out:
                ;   Entry передаёт ActivateInterfaceCallback входной контекст, затем возвращается при его Carry=1
                ;   иначе либо через прямой BeginTransition проверяется CurrentModels.ShipIndex, FF возвращает с A=FF, F=6A
                ;   на FF HL, DE, BC и остальные пары, I и IFF сохранены относительно BeginTransition, SP обычного возврата
                ;   при выборе не FF хвостовой переход 4200, SP сохранён относительно BeginTransition
                ;   выбран #7FFD=1F напрямую, тень CurrentPage не обновлена, IFF=0, IM=1, I=3F
                ;   очищены 768 байтов D800..DAFF банка 7 и 5800..5AFF фиксированного экрана
                ;   если 98AA не FF, байт 9906 увеличен на 30 по модулю 256, иначе сохранён
                ;   байты 983D и 983E переставлены, 512 байтов 983B..9A3A скопированы в 4000..41FF
                ;   256 байтов 7EC0..7FBF скопированы в 4200..42FF, HL=7FC0, DE=4300, BC=0
                ;   A равен исходному 983D, F сохраняет S, Z, C от проверки 98AA либо ADD счётчика, P/V=H=N=0
                ;   X/Y финального F от суммы A с последним перенесённым байтом по правилу LDIR
                ;   альтернативные и индексные регистры на Prepare сохранены, на Entry сначала действуют эффекты ActivateInterfaceCallback
                ; Corrupt:
                ;   HL, DE, BC, AF, L', AF', IX, R по достигнутому пути, альтернативные и IX меняются только через ActivateInterfaceCallback
                ;   I, IM и IFF на Prepare, аппаратный #7FFD без обновления CurrentPage
                ;   атрибуты банка 7 и фиксированного экрана, 4000..42FF, StationTimer.Counter.MidLow и Low, условно StationTransitionCounter.Value.Count
                ;   NextCallback, выбранное состояние интерфейса и временный CPU-стек только на пути ActivateInterfaceCallback
                ; Note:
                ;   BeginTransition обходит активацию элемента, этим входом пользуется команда W
                ;   новых адресов или буферов не выделяется, копируются исходные области игры
                ;   описанный выход ограничен входом 4200, дальнейший перенесённый загрузчик имеет отдельный контракт
                ;   часть копии 4200..42FF является кодом и именем ACTION, часть содержит последующие исходные байты
                ;   локальная модель проверяет BeginTransition и W, вызов активации разобран композиционно по его договору
                ;   от BeginTransition ранний FF даёт 4 M1, путь до 4200 даёт 4642 M1 при коде Item28=FF либо 4645 M1 после прибавления счётчика
                ;   ROM-профиль кнопки 8 выполняет активацию и загрузку ACTION при имеющемся корабле, callback закрытия не вызывается
                ;   при подготовленном ShipIndex=FF отпускание вызывает callback с AF=0044 и HL рисователя, геометрический путь возвращает Carry=1
                ;   тот же возврат callback получен после продажи исходного корабля 06, проверка ограничена ROM-моделью и конкретным вводом
                ;   проверка [три профиля кнопки вылета и условия подготовки](../../Docs/StationExit.md#callback-вылета-при-подготовленном-отсутствии-корабля)
                ;   цепочка [исходная продажа, удаление сообщения и callback вылета](../../Docs/StationExit.md#непрерывная-продажа-и-callback-кнопки-вылета)
                ;   собственный переход от BeginTransition стек не записывает, ранний RET лишь читает исходный адрес возврата
                ;   модель сверяет исходные инструкции и каждый шаг R всех LDIR, сравнивает все восемь банков до 4200, без интерфейсной активации и IRQ
                ; -----------------------------------------
Entry:          JP Station.PrepareFlightTransition.Activate

                ; активация элемента по общему договору интерфейса до проверки возможности перехода
Activate:       CALL Station.ActivateInterfaceCallback.Entry
                RET C                                                           ; выход, если активация вернула Carry, переход из станции не выполняется

                ; проверка отсутствия корабля по коду FF в CurrentModels.ShipIndex
BeginTransition:LD A, (CurrentModels.ShipIndex)
                CP #FF
                JP NZ, Station.PrepareFlightTransition.Prepare                  ; переход, если CurrentModels.ShipIndex не равен FF, подготовить копируемый переход

                RET

                ; запрет прерываний перед непосредственной заменой страницы и экранной памяти
Prepare:        DI
                ; выбор банка 7, теневого экрана и ROM 1 без обновления программной тени страницы
                LD A, #1F
                LD BC, Hardware.PagingPort
                OUT (C), A
                ; очистка атрибутов теневого экрана банка 7 копированием нулевого байта
                LD HL, ScreenUpdateConst.BankAttributes
                LD DE, ScreenUpdateConst.BankAttributes + 1
                LD BC, ScreenUpdateConst.AttributeBytes - 1
                LD (HL), L
                LDIR
                ; проверка системы Ус-01, код FF пропускает прибавление к StationTransitionCounter.
                LD A, (EquipmentQuantityCodes.Item28)
                INC A
                JP Z, Station.PrepareFlightTransition.ClearAttributes           ; переход, если исходный байт 98AA равен FF, не увеличивать счётчик

                ; расчёт увеличенного на 30 счётчика с байтовым оборачиванием
                LD A, (StationTransitionCounter.Value.Count)
                ADD A, #1E
                LD (StationTransitionCounter.Value.Count), A
                ; очистка атрибутов фиксированного экрана перед заменой его начала
ClearAttributes:LD HL, ScreenUpdateConst.BaseAttributes
                LD DE, ScreenUpdateConst.BaseAttributes + 1
                LD BC, ScreenUpdateConst.AttributeBytes - 1
                LD (HL), L
                LDIR
                ; фиксация запрета прерываний и режима IM 1 для передаваемого состояния
                DI
                IM 1
                LD A, #3F
                LD I, A
                ; перестановка младших пар BCD в физический порядок FFlightBcdCounter перед вылетом
                LD A, (StationTimer.Counter.MidLow)
                LD B, A
                LD A, (StationTimer.Counter.Low)
                LD (StationTimer.Counter.MidLow), A
                LD A, B
                LD (StationTimer.Counter.Low), A
                ; копирование 512 байтов контекста в начало фиксированного экрана
                LD HL, StationTimer.Counter
                LD DE, ScreenUpdateConst.BaseScreen
                LD BC, BootstrapMoveConst.StateBytes
                LDIR
                ; копирование [двух частей страницы перехода](../../Docs/StationExit.md#из-чего-собирается-страница-перехода)
                ; LoadAction и ключ файла занимают первые 81 байт, дальше копируется код других процедур станции
                assert Station.DrawLaunchButton.Entry == BootstrapMoveConst.ExitSource + #51
                LD HL, BootstrapMoveConst.ExitSource
                LD DE, StationExit.LoadAction.Entry
                LD BC, BootstrapMoveConst.ExitBytes
                LDIR
                ; передача управления скопированной версии кода, продолжение в банк LANG не предусматривается
                JP StationExit.LoadAction.Entry

                endmodule
                endmodule
