                module ArchiveStart
                module SetupInterrupts
                ; Документация [меню BANK](../../Docs/BankStripArchiveConsumer.md)
                ; -----------------------------------------
                ; установка IM2 с общим вектором обработчика меню BANK
                ; In:
                ;   RAM #5E00..#5F00 и #5F5F..#5F61 доступна для записи, FrameInterrupt загружен по #67A4
                ;   входной стек не пересекает таблицу и переходник
                ; Out:
                ;   таблица #5E00..#5F00 заполнена #5F, по #5F5F записан JP #67A4
                ;   HL=#67A4, DE=#5F01, BC=0, A=#5E
                ;   F сохраняет входные S, Z и Carry, H, N и P/V сброшены, F3 и F5 заданы последним LDIR
                ;   HL', DE', BC', AF', IX и IY сохранены, SP обычного возврата равен входному SP+2
                ;   I=#5E, IM 2, IFF включены после EI, входное слово возврата не переписано
                ; Corrupt:
                ;   HL, DE, BC, AF, R, I, IM, IFF, 257 байтов таблицы и три байта переходника
                ; Note:
                ;   257-й байт нужен для старшего байта адреса при векторе #FF, все 256 значений вектора читают адрес #5F5F
                ;   F3 и F5 взяты из битов 3 и 1 байтовой суммы входного A+#5F, последующие загрузки A флаги не меняют
                ;   собственных CALL и PUSH нет, выполнены 260 побайтовых записей RAM и 530 M1 без принятых IRQ
                ;   EI перед RET разрешает прерывание после выполнения следующей команды RET, не между EI и RET
                ; -----------------------------------------
                ; заполнение 257 байтов общего вектора
Entry:          DI
                LD HL, @ArchiveStartConst.VectorBase
                LD D, H
                LD E, L
                INC DE
                LD (HL), @ArchiveStartConst.VectorFill
                LD BC, @ArchiveStartConst.VectorTail
                LDIR

                ; запись переходника и включение прерываний перед возвратом
                LD A, #C3
                LD (@ArchiveStartConst.VectorJump), A
                LD HL, @ArchiveStart.FrameInterrupt.Entry
                LD (@ArchiveStartConst.VectorOperand), HL
                LD A, @ArchiveStartConst.VectorPage
                LD I, A
                IM 2
                EI
                RET

                endmodule
                endmodule
