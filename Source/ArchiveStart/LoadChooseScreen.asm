                module ArchiveStart
                module LoadChooseScreen
                ; Документация [меню BANK](../../Docs/BankStripArchiveConsumer.md)
                ; -----------------------------------------
                ; загрузка экранного файла и одноцветная настройка атрибутов
                ; In:
                ;   HL - девятибайтовый ключ choose1 или choose2, нужная экранная страница выбрана
                ;   Descriptor и атрибуты выбранной страницы доступны для записи, TR-DOS возвращается в продолжение #6512
                ; Out:
                ;   при успешном чтении растр загружен по #C000, после любого обычного возврата ROM атрибуты #D800..#DAFF равны #07
                ;   HL=#DAFF, DE=#DB00, BC=0 после заполнения, A сохраняет результат ROM
                ;   F сохраняет S, Z и Carry от ROM, H, N и P/V сброшены, биты 5 и 3 задаёт последнее LDIR
                ;   SP обычного возврата равен входному SP+2
                ; Corrupt:
                ;   HL, DE, BC, AF, R, Descriptor, 768 атрибутов, временный CPU-стек и состояние TR-DOS согласно ПЗУ
                ; Note:
                ;   запись атрибутов следует и после возврата ошибки чтения
                ;   собственное продолжение после ROM не пишет #C000..#D7FF, но не отменяет изменений растра, сделанных самой ROM
                ;   последний LDIR формирует биты F3 и F5 из битов 3 и 1 байтовой суммы A+#07
                ;   продолжение от #6512 до RET даёт 1539 M1, включая 767 повторений LDIR, без IRQ и команд ROM
                ;   побочные изменения альтернативных и индексных регистров, I, IFF и страниц определяются ROM
                ; -----------------------------------------
                ; перенос ключа и чтение экранного файла по #C000
Entry:          LD DE, @TrDosState.Descriptor
                LD BC, @FTrDosFileKey
                LDIR
                LD HL, @ArchiveStartConst.Window
                LD A, @ArchiveStartConst.LoadByName
                LD C, @TrDos.LoadFile
                CALL @TrDos.Dispatch

                ; заполнение атрибутов без записи пиксельной области
                LD HL, @ArchiveStartConst.FirstAttributes
                LD DE, @ArchiveStartConst.NextAttribute
                LD (HL), @ArchiveStartConst.BlankAttribute
                LD BC, @ArchiveStartConst.AttributeTail
                LDIR
                RET

                endmodule
                endmodule
