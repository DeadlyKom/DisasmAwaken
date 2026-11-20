                module Station
                module HandleEquipmentControl
                ; Документация [Station](../../Docs/FunctionDetails/Station.md)
                ; Подробный разбор [продажа выбранного груза, отложенные callback и порядок групп панелей](../../Docs/ControlPanelGroups.md)
                ; -----------------------------------------
                ; Подготовка отложенного callback открытия панелей оснащения
                ; исходная запись 4, файловые смещения #2067..#2070
                ; In:
                ;   DE - индекс элемента, BC - сохраняемый контекст, AF - селектор по договору ActivateInterfaceCallback
                ;   действуют условия TrackItemGeometry, ToggleItemBounds и ActivateItem для реально выбранной ветви, FlagsCache подготовлен
                ;   Entry содержит исходный JP в Action, диспетчер может входить сразу через Action=Entry+3
                ; Out:
                ;   HL заменён адресом OpenEquipmentPanels.Entry, затем выполняется настоящий ActivateInterfaceCallback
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
                ;   на нулевом селекторе сохранённый NextCallback сам по себе не означает, что действие callback было исполнено
                ;   префикс Entry даёт 3 M1 до общего помощника, вход Action даёт 2 M1, собственный завершающий RET добавляет 1 M1
                ;   CALL записывает адрес собственного RET в два байта CPU-стека, полный вклад R помощников зависит от выбранной ветви
                ;   модель проверяет исходные префиксы и отдельные RET, выполнение общего помощника и аппаратный ввод этим не доказываются
                ; -----------------------------------------
                ; передача с внешней трёхбайтовой обёртки во вход Action
Entry:          JP @Station.HandleEquipmentControl.Action

                ; сохранение адреса OpenEquipmentPanels через общий обработчик, прямого вызова действия здесь нет
Action:         LD HL, @Station.OpenEquipmentPanels.Entry
                CALL @Station.ActivateInterfaceCallback.Entry
                RET

                endmodule
                endmodule
