                module ArchiveRun
                module LoadStartFile
                ; Документация [архивное меню](../../Docs/StartArchiveMenu.md)
                ; -----------------------------------------
                ; сохранение режима памяти и передача управления загрузчику START.C
                ; In:
                ;   выбран режим памяти 0..2, TR-DOS доступен
                ;   исходный ключ доступен, первые девять байтов Descriptor, MemoryMode и слово по #5FFE доступны для записи
                ;   paging не заблокирован, код вне переключаемого окна, IRQ и NMI не вмешиваются
                ; Out:
                ;   договор описывает границу перед исполнением ROM по #3D13, обычного возврата к вызывающему нет
                ;   режим записан по #5F5E, IM 1, порт #7FFD=#10, в окне #C000 банк 0
                ;   ROM получает ключ START и адрес #6000, на стеке лежит адрес #6000
                ;   HL=#6000, DE=#5CE6, BC=#000E, A=#FF, F=(входной F AND #C1) OR #20
                ;   SP=#5FFE, альтернативные и индексные регистры, I и IFF сохранены до исполнения ROM
                ; Corrupt:
                ;   HL, DE, BC, AF, SP, R, IM, MemoryMode, первые девять байтов Descriptor и новое слово возврата по #5FFE
                ;   порт #7FFD и отображение памяти, дальнейшие изменения по договору ROM TR-DOS
                ; Note:
                ;   входной стек не читается и не восстанавливается, кадр InvokeSelection отбрасывается заменой SP
                ;   префикс даёт 35 M1, младшие семь битов R увеличены на 35, бит 7 сохранён, IRQ процедура не запрещает
                ;   LDIR сохраняет входные S, Z и Carry, очищает H, N и PV, биты 5 и 3 определены суммой #10+#43 последнего байта ключа
                ;   бит 5 F получает бит 1 этой суммы, бит 3 F получает бит 3 суммы, поэтому добавляется #20
                ; -----------------------------------------
                ; замена стека меню и сохранение режима для следующего блока
Entry:          LD SP, @ArchiveRunConst.StackTop
                IM 1
                LD A, (@ArchiveRunMenus.Memory.Current)
                LD (@ArchiveRunConst.MemoryMode), A

                ; возврат к базовой конфигурации страниц и подготовка ключа
                LD A, @ArchiveRunConst.LoadPage
                LD BC, @Hardware.PagingPort
                OUT (C), A
                LD HL, @ArchiveRunFileKey.Start
                LD DE, @TrDosState.Descriptor
                LD BC, @FTrDosFileKey
                LDIR

                ; подготовка адреса загрузки и продолжения, вход в TR-DOS
                LD HL, @ArchiveRun.RunMenu.Entry
                PUSH HL
                LD C, @TrDos.LoadFile
                LD A, @ArchiveRunConst.LoadByName
                JP @TrDos.Dispatch

                endmodule
                endmodule
