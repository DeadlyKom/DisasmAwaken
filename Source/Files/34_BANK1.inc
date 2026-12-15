                ; -----------------------------------------
                ; запись 34, BANK1.C
                ; логическая длина 16384, полный секторный размер 16384
                ; -----------------------------------------
                assert $ == #0000
                ; документация [графические цепочки и разметка промежутка](../../Docs/BankScreenStrips.md)
                include "../Resources/34_BANK1/StripsPrefix.asm"
                assert $ == #1CFE
                ; промежуток разделён на физические области с указанными ниже ролями.
                ; документация [таблицы и сохранённые промежутки](../../Docs/BankArchiveRouteCopies.md)
                ; Unknown, соседние байты не объявляются свободными
                ; документация [чтения за концом полосы](../../Docs/BankStripArchiveConsumer.md)
                ; исходные байты, которые фиксированный LDIR читает за концом растра полосы
                incbin "../Resources/34_BANK1/StripStagingTail.bin"
                assert $ == #1D49
                ; документация [копия растрового слоя](../../Docs/BankArchiveTileLayers.md)
                ; копия третьего внекаталожного растрового слоя, значения и положение сохранены
                incbin "../Resources/34_BANK1/ArchiveTileLayerCopy.bin"
                assert $ == #1E12
                disp #1E12
                include "../Resources/34_BANK1/ArchiveRouteCopies.asm"
                ent
                assert $ == #1E76
                ; неиспользуемое содержимое промежутка текущей версии, исходные байты сохранены.
                incbin "../Resources/34_BANK1/UnusedGap.bin"
                assert $ == #23DA
                include "../Resources/34_BANK1/StripsSuffix.asm"
                assert $ == #4000
