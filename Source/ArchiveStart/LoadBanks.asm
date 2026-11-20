                module ArchiveStart
                module LoadBanks
                ; Документация [меню BANK](../../Docs/BankStripArchiveConsumer.md)
                ; -----------------------------------------
                ; последовательная загрузка BANK0..BANK5 в выбранные страницы
                ; In:
                ;   селектор страниц настроен, таблица Bank0..Bank5 и NextKey доступны, TR-DOS доступен
                ;   загрузчик каждого файла возвращается с сохранением собственных стековых рамок цикла
                ; Out:
                ;   при успехе все шесть страниц содержат исходные файлы, NextKey указывает за таблицу
                ;   BC - B=0, C сохранён от входа, хотя SelectBankIndex и LoadBankFile используют BC
                ;   AF - A=6, F=0, итоговые флаги задаёт INC A после восстановления AF шестой итерации
                ;   SP обычного возврата равен входному SP+2, входное слово возврата использовано собственным RET
                ; Corrupt:
                ;   HL, DE, BC, AF, R, NextKey, отображение страниц и состояние TR-DOS согласно ПЗУ
                ;   временный CPU-стек, исходные файлы записываются в выбранные страницы
                ; Note:
                ;   каждый новый запрос следует без проверки статуса предыдущего
                ;   возврат с A=6 не является результатом проверки шести загрузок, счётчик продвигается и после ошибки ROM
                ;   PUSH BC и PUSH AF сохраняют C, индекс A и Carry вокруг обоих вызовов каждой итерации
                ;   XOR A перед циклом задаёт Carry=0, INC сохраняет его, DJNZ не меняет флаги
                ;   побочные изменения альтернативных и индексных регистров, I и IFF определяются вызванной ROM
                ; -----------------------------------------
                ; установка начального индекса, счётчика и указателя таблицы
Entry:          LD B, @ArchiveStartConst.BankCount
                XOR A
                LD HL, @ArchiveStartBankKeys.Bank0
                LD (@ArchiveStartLoadState.Value.NextKey), HL

                ; сохранение индекса и выбор страницы очередного файла
NextBank:       PUSH BC
                PUSH AF
                CALL @ArchiveStart.SelectBankIndex.Entry
                LD HL, (@ArchiveStartLoadState.Value.NextKey)
                CALL @ArchiveStart.LoadBankFile.Entry

                ; восстановление счётчиков и переход к следующему индексу
                POP AF
                POP BC
                INC A
                DJNZ @ArchiveStart.LoadBanks.NextBank

                RET

                endmodule
                endmodule
