                module ArchiveStart
                module LoadBankFile
                ; Документация [меню BANK](../../Docs/BankStripArchiveConsumer.md)
                ; -----------------------------------------
                ; перенос ключа и загрузка одного BANK в окно #C000
                ; In:
                ;   HL - адрес одного из девятибайтовых ключей Bank0..Bank5, страница назначения выбрана
                ;   Descriptor по #5CDD и NextKey по #653A доступны для записи, TR-DOS по #3D13 доступен
                ; Out:
                ;   до вызова ROM в Descriptor скопированы девять байтов, NextKey содержит входной HL+9
                ;   на входе #3D13 HL=#C000, DE=#5CE6, BC=#000E, A=#FF, верхнее слово стека равно #6551
                ;   после обычного возврата ROM выполняется собственный RET, итоговый SP равен входному SP+2
                ;   результат чтения и статус по #5D0F определяет ROM, процедура его не проверяет
                ; Corrupt:
                ;   HL, DE, BC, AF, R, Descriptor, NextKey, временный CPU-стек и состояние TR-DOS согласно ПЗУ
                ; Note:
                ;   NextKey обновляется до запроса файла, ошибка чтения не отменяет продвижение ключа
                ;   длина девять включает восемь байтов имени и байт расширения, длина файла берётся из каталога ROM
                ;   после RET из ROM собственный код не восстанавливает регистры и не меняет полученные флаги
                ;   побочные изменения альтернативных и индексных регистров, I, IFF и страниц определяются ROM
                ;   собственные команды дают 25 M1 до входа #3D13 и ещё одну M1 на завершающем RET, без IRQ и команд ROM
                ; -----------------------------------------
                ; копирование ключа и сохранение следующего адреса до вызова ROM
Entry:          LD DE, @TrDosState.Descriptor
                LD BC, @FTrDosFileKey
                LDIR
                LD (@ArchiveStartLoadState.Value.NextKey), HL

                ; чтение логических байтов файла в выбранное окно
                LD HL, @ArchiveStartConst.Window
                LD A, @ArchiveStartConst.LoadByName
                LD C, @TrDos.LoadFile
                CALL @TrDos.Dispatch
                RET

                endmodule
                endmodule
