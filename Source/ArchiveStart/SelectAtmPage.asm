                module ArchiveStart
                module SelectAtmPage
                ; Документация [меню BANK](../../Docs/BankStripArchiveConsumer.md)
                ; -----------------------------------------
                ; переключение страницы ATM-2 стандартным и расширенным портами
                ; In:
                ;   AF - A, логический код 0..255, Visible равен 0 либо 1, CurrentCode доступен для записи
                ;   ROM TR-DOS допускает путь NOP и RET по #3D2F и OUT (C),A и RET по #2A53
                ; Out:
                ;   HL, DE восстановлены, BC=#FFF7
                ;   AF - A=(NOT входной A) OR #C0, Sign, Zero, P/V и Carry сохранены от входного F
                ;   H и N установлены, биты F3 и F5 взяты из инвертированного входного A до SET 6 и SET 7
                ;   HL', DE', BC', AF', IX, IY, I, IM и IFF сохранены для указанного пути ROM
                ;   SP обычного возврата равен входному SP+2, CurrentCode содержит полный входной A
                ;   сначала #7FFD получает (входной A AND 7) OR (Visible<<3) OR #10, затем #FFF7 получает итоговое A
                ; Corrupt:
                ;   BC, AF, R, CurrentCode, порты #7FFD и #FFF7 и отображение страниц, восемь временных байтов ниже входного SP
                ; Note:
                ;   внешний PUSH сохраняет HL и DE до вызова OutputThroughDos, восстановление выполняется после возврата ROM
                ;   шесть байтов от трёх PUSH частично переиспользуются рамкой CALL, дополнительный адрес #2A53 занимает ещё два байта
                ;   входное слово возврата не переписывается, всего выполняется 11 побайтовых записей RAM, включая CurrentCode
                ;   полный проверенный путь занимает 37 M1, из них 29 в этой процедуре, 3 в OutputThroughDos и 5 в ROM
                ;   стоимость и сохранение регистров относятся к указанным командам ROM без IRQ, иная ROM требует отдельной проверки
                ;   последовательность портов не доказывает физическую схему расширенной памяти ATM-2
                ; -----------------------------------------
                ; сохранение пар и формирование младшего номера страницы
Entry:          PUSH HL
                PUSH DE
                LD (@ArchiveStartData.Page.CurrentCode), A
                PUSH AF
                AND #07
                LD B, A
                LD A, (@ArchiveStartData.Page.Visible)
                SLA A
                SLA A
                SLA A
                OR @ArchiveStartConst.BaseRomBit
                OR B
                LD BC, @Hardware.PagingPort
                OUT (C), A
                POP AF

                ; инверсия полного кода и вывод через ROM
                LD BC, @ArchiveEngineConst.AtmWindowPort
                CPL
                SET 6, A
                SET 7, A
                CALL @ArchiveStart.OutputThroughDos.Entry
                POP DE
                POP HL
                RET

                endmodule
                endmodule
