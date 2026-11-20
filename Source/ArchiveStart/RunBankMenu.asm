                module ArchiveStart
                module RunBankMenu
                ; Документация [меню BANK](../../Docs/BankStripArchiveConsumer.md)
                ; -----------------------------------------
                ; Запуск архивного меню BANK, загрузка двух экранов и шести банков, установка IRQ и основной цикл
                ; In:
                ;   START загружен по #6000, банк 0 содержит его продолжение от #C000
                ;   MemoryMode по #5F5E содержит 0..2, таблицы, операнды и рабочие буферы START доступны для записи
                ;   TR-DOS по #3D13 доступен, choose1, choose2 и BANK0..BANK5 доступны по исходным ключам
                ;   аппаратное переключение страниц соответствует выбранному MemoryMode
                ; Out:
                ;   обычного RET нет, входной стек заменён на SP=#6000, адрес возврата вызывающего кода не используется
                ;   перед первым HALT по #6053 подключены оба маршрута, I=#5E, IM 2, IFF включены
                ;   основной цикл готовит левую и правую полосы и опрашивает клавиши, вывод выполняет кадровый IRQ
                ;   подтверждение Enter в IRQ уводит к LoadEngine, тот передаёт TR-DOS ключ ENGINE и адрес #4000 с IM 1
                ; Corrupt:
                ;   HL, DE, BC, AF, HL', DE', BC', AF', IX, IY, R передаются самостоятельной программе без договора возврата
                ;   SP, I, IM, IFF, экранные страницы, отображение банков, порт #FE и состояние TR-DOS
                ;   таблица IM2, переходник IRQ, селектор страниц, возвраты динамических слоёв, маршруты и рабочее состояние меню
                ; Note:
                ;   три адреса RestoreLayerStack записываются в физические программы слоёв до запуска кадровой работы
                ;   установка IM2 заполняет #5E00..#5F00 и записывает JP FrameInterrupt по #5F5F
                ;   загрузчики не проверяют статусы файлов, достижение запроса ENGINE не означает успешную загрузку ENGINE
                ;   у исходной архивной записи ENGINE первый байт имени нулевой, проверенная ROM возвращает ошибку поиска
                ;   меню относится к архивной демонстрации, вход из активного кода Awaken не установлен
                ;   полный путь и границы модели описаны в BankStripArchiveConsumer.md, произвольные IRQ и аппаратура не доказаны
                ; -----------------------------------------
                ; настройка стека, чёрного бордюра и аппаратного селектора по коду RUN
Entry:          LD SP, @ArchiveStart.RunBankMenu.Entry
                XOR A
                OUT (#FE), A
                LD A, (@ArchiveStartConst.MemoryMode)
                ADD A, A
                LD E, A
                LD D, #00
                LD HL, @ArchiveStartModes.Targets
                ADD HL, DE
                LD E, (HL)
                INC HL
                LD D, (HL)
                LD (@ArchiveStart.SelectPage.Dispatch + 1), DE

                ; загрузка первого экрана в текущую экранную страницу
                LD A, (@ArchiveStartData.Page.NextVisible)
                CALL @ArchiveStart.ShowScreen.Entry
                LD HL, @ArchiveStartFileKeys.Choose1
                CALL @ArchiveStart.LoadChooseScreen.Entry

                ; загрузка второго экрана после переключения показа
                LD A, (@ArchiveStartData.Page.NextVisible)
                XOR #01
                CALL @ArchiveStart.ShowScreen.Entry
                LD HL, @ArchiveStartFileKeys.Choose2
                CALL @ArchiveStart.LoadChooseScreen.Entry

                ; запись адреса возврата перед тремя динамическими областями
                LD HL, @ArchiveStart.RestoreLayerStack.Entry
                LD (@ArchiveStartLayerPrograms.First.Restore + 1), HL
                LD (@ArchiveStartLayerPrograms.Second.Restore + 1), HL
                LD (@ArchiveStartLayerPrograms.Third.Restore + 1), HL

                ; загрузка шести BANK и возврат к рабочей странице меню
                CALL @ArchiveStart.LoadBanks.Entry
                XOR A
                OUT (#FE), A
                LD A, (@ArchiveStartData.Page.DefaultCode)
                CALL @ArchiveStart.SelectPage.Dispatch

                ; подключение двух маршрутов и кадрового прерывания
                CALL @ArchiveStart.CommitLeftRoute.Entry
                CALL @ArchiveStart.CommitRightRoute.Entry
                CALL @ArchiveStart.SetupInterrupts.Entry

                ; ожидание первого IRQ перед циклом
InitialHalt:    HALT

                ; подготовка полос и обработка клавиш в основном цикле
Frame:          CALL @ArchiveStart.StageLeftStrip.Entry
                CALL @ArchiveStart.StageRightStrip.Entry
                CALL @ArchiveStart.ScanLeftKeys.Entry
                CALL @ArchiveStart.ScanRightKeys.Entry
                JR @ArchiveStart.RunBankMenu.Frame

                endmodule
                endmodule
