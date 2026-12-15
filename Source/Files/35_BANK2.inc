                ; -----------------------------------------
                ; запись 35, BANK2.C
                ; логическая длина 16384, полный секторный размер 16384
                ; -----------------------------------------
                assert $ == #0000
                ; документация [графические цепочки и разметка промежутка](../../Docs/BankScreenStrips.md)
                include "../Resources/35_BANK2/StripsPrefix.asm"
                assert $ == #1CB6
                ; промежуток разделён на физические области с указанными ниже ролями.
                ; документация [таблицы и сохранённые промежутки](../../Docs/BankArchiveRouteCopies.md)
                ; Unknown, соседние байты не объявляются свободными
                ; документация [чтения за концом полосы](../../Docs/BankStripArchiveConsumer.md)
                ; исходные байты, которые фиксированный LDIR читает за концом растра полосы
                incbin "../Resources/35_BANK2/StripStagingTail.bin"
                assert $ == #1D07
                ; документация [копия растрового слоя](../../Docs/BankArchiveTileLayers.md)
                ; копия третьего внекаталожного растрового слоя, значения и положение сохранены
                incbin "../Resources/35_BANK2/ArchiveTileLayerCopy.bin"
                assert $ == #1E12
                disp #1E12
                include "../Resources/35_BANK2/ArchiveRouteCopies.asm"
                ent
                assert $ == #1EDA
                ; неиспользуемое содержимое промежутка текущей версии, исходные байты сохранены.
                incbin "../Resources/35_BANK2/UnusedGap.bin"
                assert $ == #242E
                include "../Resources/35_BANK2/StripsSuffix.asm"
                assert $ == #4000
