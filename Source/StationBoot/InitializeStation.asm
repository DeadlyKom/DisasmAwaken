                module StationBoot
                module InitializeStation
                ; документация [перенос станционного ядра](../../Docs/StationBootstrap.md)
                ; документация [StationBoot](../../Docs/FunctionDetails/StationBoot.md)
                ; -----------------------------------------
                ; перенос ядра из #65CE в #6322 и очистка экрана банка 7
                ; исходная запись 4, файловые смещения #0319..#0342
                ; In:
                ;   загрузчик перенесён в #4000, исходное ядро доступно по #65CE, 7FFD разблокирован
                ;   стек в общей RAM, четыре байта под SP доступны и не перекрывают код, прерывания не вмешиваются в начальный перенос
                ; Out:
                ;   #1C6A байтов перенесены в #6322, #1B00 байтов экрана банка 7 обнулены
                ;   HL=#DAFF, DE=#DB00, BC=0, AF=#1860, выбран банк 0, IFF=0
                ;   альтернативные и индексные регистры, I, IM и SP сохранены, переход на StartStation
                ; Corrupt:
                ;   HL, DE, BC, AF, IFF, R, бордюр, ActiveItemState.Active, общая RAM, экран банка 7, тень и порт 7FFD, четыре временных байта стека
                ; Note:
                ;   R меняется за 28400 M1, младшие семь битов увеличиваются на 112 по модулю 128, бит 7 сохраняется
                ;   ActiveItemState.Active и бордюр обнулены, SP после обоих вызовов возвращён к входному значению
                ;   12 сценариев сверили размещение, два банковых перехода, регистры и экран
                ; -----------------------------------------
                ; пропуск ровно того загрузчика, который RelocateBootstrap уже перенёс на экран
Entry:          LD HL, BootstrapMoveConst.StationSource + BootstrapMoveConst.StationBytes
                LD DE, Station.BuildSpriteLineTable.Entry
                LD BC, BootstrapMoveConst.CoreBytes
                LDIR
                DI
                XOR A
                OUT (#FE), A
                ; сброс признака активного элемента в операнде CloseActiveItem
                ; [записи загрузчика в операнды станции](../../Docs/StationBootstrap.md#записи-загрузчика-в-операнды-станции)
                LD (ActiveItemState.Active), A
                LD A, ScreenUpdateConst.CopyPage
                CALL Station.SelectMemoryPage.Entry
                LD HL, ScreenUpdateConst.BankWindow
                LD DE, ScreenUpdateConst.BankWindow + 1
                LD BC, ScreenUpdateConst.ScreenBytes - 1
                LD (HL), L
                LDIR
                LD A, ScreenUpdateConst.HiddenPage
                CALL Station.SelectMemoryPage.Entry
                JR StationBoot.StartStation.Entry


                endmodule
                endmodule
