                module Station
                module HandleSecondaryPointToggle
                ; Документация [Station](../../Docs/FunctionDetails/Station.md)
                ; Подробный разбор [событие с входом Entry+3, отложенный callback и общая развилка активации](../../Docs/StoredPointEdits.md)
                ; -----------------------------------------
                ; Подготовка callback переключения B через общий выбор геометрии либо активации
                ; исходная запись 4, файловые смещения #1E62..#1E6B
                ; In:
                ;   DE - индекс элемента, BC - сохраняемый контекст, AF - селектор по договору ActivateInterfaceCallback
                ;   действуют условия TrackItemGeometry, ToggleItemBounds и ActivateItem для реально выбранной ветви, FlagsCache подготовлен
                ;   Entry содержит исходный JP в Action, диспетчер может входить сразу через Action=Entry+3
                ; Out:
                ;   HL заменён адресом ToggleSecondaryMapPoint.Entry, затем выполняется настоящий ActivateInterfaceCallback
                ;   NextCallback получает этот адрес до выбора ветви, новое действие этим обработчиком немедленно не вызывается
                ;   при A=0 возможны интерактивная геометрия либо переключение границ, ненулевой A активирует элемент по общему договору
                ;   DE и BC сохранены, HL, AF и IX соответствуют выбранному пути ActivateInterfaceCallback с новым callback
                ;   H', DE', BC', IY, I и IFF сохраняются по договорам помощников, L' и AF' рабочие на пути рисунка
                ;   RET после общего помощника возвращает тому же вызывающему коду, SP обычного возврата равен входному SP+2
                ; Corrupt:
                ;   HL, AF, L', AF', IX, R и графическое состояние выбранного общего пути
                ;   NextCallback и побочные записи TrackItemGeometry, ToggleItemBounds либо ActivateItem, включая RAM стека
                ; Note:
                ;   первый JP не создаёт стекового адреса возврата, вход Action пропускает только этот трёхбайтовый префикс
                ;   на нулевом селекторе сохранённый NextCallback сам по себе не означает, что операция списка была исполнена
                ;   префикс Entry даёт 3 M1 до общего помощника, вход Action даёт 2 M1, собственный завершающий RET добавляет 1 M1
                ;   CALL записывает адрес собственного RET в два байта CPU-стека, полный вклад R помощников зависит от выбранной ветви
                ;   модель проверяет исходные префиксы и отдельные RET, выполнение общего помощника и аппаратный ввод этим не доказываются
                ; -----------------------------------------
                ; передача с внешней трёхбайтовой обёртки в доступный диспетчеру вход Action
Entry:          JP @Station.HandleSecondaryPointToggle.Action

                ; выбор адреса ToggleSecondaryMapPoint для сохранения в NextCallback, прямого вызова операции здесь нет
Action:         LD HL, @Station.ToggleSecondaryMapPoint.Entry
                ; общий выбор геометрии, контура либо активации с новым callback
                CALL @Station.ActivateInterfaceCallback.Entry
                RET

                endmodule
                endmodule
