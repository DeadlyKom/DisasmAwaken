                module StationExit
                module LoadAction
                ; документация [StationExit](../../Docs/FunctionDetails/StationExit.md)
                ; подробный разбор [адресный контекст 4200 и границы TR-DOS](../../Docs/StationExit.md)
                ; -----------------------------------------
                ; повторная инициализация музыки, запрос ACTION и передача сохранённого контекста
                ; исходная запись 4, файловые смещения #216C..#21B3
                ; In:
                ;   исходные 256 байтов 7EC0..7FBF уже скопированы в 4200..42FF, выполняется фиксированная копия
                ;   банк 3 содержит загруженный MUZ1 с модулем E700, действует Music.Initialize
                ;   512 байтов сохранённого контекста находятся в 4000..41FF, стек не пересекается с ними либо с копией кода
                ;   аппаратная блокировка paging снята, бит 5 CurrentPage сброшен, после W тень может отличаться от порта, TR-DOS доступен и принимает имя/тип по 5CDD
                ; Out:
                ;   банк 3 и ROM 1 выбраны перед полной инициализацией музыки, AY 13..0 обнулены
                ;   затем банк 0 выбран через SelectRamBank, прямой OUT 18 включает теневой экран
                ;   перед TR-DOS аппаратная страница 18, CurrentPage=(входная CurrentPage AND F8) OR 10, нулевой байт записан только по 5000
                ;   перед CALL TrDos.Dispatch A=0, BC=000E, HL=4251, DE=5CE6, IY=5C3A, 5CF9=0
                ;   по 5CDD..5CE5 находятся девять байтов ACTION и типа C, на CPU-стеке возврат AfterLoad
                ;   если TR-DOS успешно вернулся в AfterLoad и сохранил копию кода и контекст, IFF сбрасывается
                ;   AfterLoad копирует 4000..41FF в 9BBD..9DBC загруженного ACTION, HL=4200, DE=9DBD, BC=0
                ;   затем SP=6000 и хвостовой вход ActionBoot.RelocateBootstrap.Entry, A сохраняет выход TR-DOS
                ;   F после копирования сохраняет S, Z, C от TR-DOS, сбрасывает H, N, P/V и задаёт X/Y по последнему LDIR
                ;   после TR-DOS IX, IY и альтернативные регистры сохраняют его выход, ошибочные пути определяет TR-DOS
                ; Corrupt:
                ;   HL, DE, BC, AF, R, SP, IFF, IY, дополнительные эффекты внешнего TR-DOS
                ; Note:
                ;   собственный код до границы TR-DOS даёт 40 M1, инициализация исходного MUZ1 и два SelectRamBank доводят число до 661 M1
                ;   AfterLoad добавляет 1030 M1 после фактического возврата TR-DOS, бит 7 R этого выходного контекста сохраняется
                ;   R самого TR-DOS модель успешного постусловия не определяет, непрерывный итоговый R через DOS ею не подтверждён
                ;   кроме регистров меняются страницы, AY и состояние Music.Initialize, системный ключ DOS, байт 5000, 512 байтов ACTION и временный CPU-стек
                ;   новый регион отражает доказанный адрес исполнения, это не новое размещение кода
                ;   LD DE, 5001 и LD BC, 02FF не сопровождаются LDIR, область 5001..52FF здесь не очищается
                ;   вызов DB00 именно повторно инициализирует проигрыватель, он не является кадровым тиком
                ;   AfterLoad не проверяет флаг ошибки, исполнение продолжения обусловлено фактическим возвратом TR-DOS
                ;   модель исполняет настоящий музыкальный и банковый код до TR-DOS, далее задаёт постусловие успешной загрузки
                ;   изолированная модель проверяет границу DOS, отдельный сквозной прогон с ROM читает ACTION и запускает полёт
                ;   [дисковый прогон и дополнительное чтение DATAS](../../Docs/StationFlightCycle.md#сквозной-прогон-с-rom-tr-dos)
                ;   отдельный путь ROM от подготовленного заголовка до возврата читателя сохраняет IY=5C3A, читает 160 секторов ACTION и следующий сектор в буфер 5D25
                ;   [непрерывное чтение после подготовки CODE](../../Docs/ActionNewsOrdersAndJumpCost.md#чтение-action-после-подготовки-code)
                ;   отдельный прогон от 421E исполняет копирование имени, поиск каталога и C=0E до AfterLoad без подстановки найденного заголовка, IY после каждой инструкции равен 5C3A
                ;   [полный файловый запрос от игрового префикса](../../Docs/ActionNewsOrdersAndJumpCost.md#полный-файловый-запрос-от-игрового-префикса)
                ;   непрерывное продолжение до 6000 заменяет все 512 байтов контекста, дисковые NEWS/ORDER до этой замены не читаются, SP=6000 и IFF=0
                ;   [загрузка с восстановлением подготовленного контекста](../../Docs/ActionNewsOrdersAndJumpCost.md#от-файлового-запроса-до-восстановления-контекста)
                ; -----------------------------------------
                ; выбор банка 3 с уже загруженным проигрывателем MUZ1
Entry:          LD A, StationIrqConst.MusicPage
                CALL Station.SelectRamBank.Entry
                ; повторная полная инициализация музыки и обнуление AY, это не кадровый вход
                CALL Music.Initialize.Entry
                ; возврат банка 0 перед обращением к диску
                LD A, StationIrqConst.StationPage
                CALL Station.SelectRamBank.Entry
                ; выбор теневого экрана прямым OUT, тень сохраняет (входная CurrentPage AND F8) OR 10
                LD A, StationExitConst.ShadowPage
                LD BC, Hardware.PagingPort
                OUT (C), A
                ; подготовка адресов и длины, исходник не выполняет по ним LDIR
                ; проверка места, куда из прежнего #8181 попали операнд HL и код следующей команды
                ; [два переноса до вылета](../../Docs/StationExit.md#как-код-вылета-переживает-установку-im-2)
                assert $ + 1 == StationExitConst.PixelOperand
                LD HL, StationExitConst.LowerPixels
                LD DE, StationExitConst.LowerPixels + 1
                LD BC, StationExitConst.UnusedCount
                ; запись только одного нулевого байта по 5000, остальная область не очищается
                LD (HL), L
                ; восстановление указателя системных переменных ROM для вызова TR-DOS
                LD IY, LoaderConst.SystemIY
                ; копирование девяти байтов имени и типа ACTION из перенесённой записи
                LD HL, ActionFileName.Entry
                LD DE, TrDosState.Descriptor
                LD BC, FTrDosFileKey
                LDIR
                ; выбор исходного режима A=0 для файлового запроса
                XOR A
                ; обнуление системного байта TR-DOS 5CF9 перед запросом
                ; [ветвь чтения CODE](../../Docs/ActionNewsOrdersAndJumpCost.md#режим-чтения-code)
                LD (TrDosState.LoadMode), A
                ; выбор файловой функции 0E, адрес загрузки задаёт фактический договор TR-DOS
                LD C, TrDos.LoadFile
                CALL TrDos.Dispatch
                ; запрет прерываний после возврата DOS, явной проверки ошибки нет
AfterLoad:      DI
                ; копирование сохранённых 512 байтов контекста в состояние загруженного ACTION
                LD HL, ScreenUpdateConst.BaseScreen
                LD DE, ActionFlightCounter.Value
                LD BC, BootstrapMoveConst.StateBytes
                LDIR
                ; замена стека исходным значением для входа загрузчика ACTION
                LD SP, ActionBoot.RelocateBootstrap.Entry
                JP ActionBoot.RelocateBootstrap.Entry

                endmodule
                endmodule
