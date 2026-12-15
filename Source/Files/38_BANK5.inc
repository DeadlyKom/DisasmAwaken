                ; -----------------------------------------
                ; запись 38, BANK5.C
                ; логическая длина 16384, полный секторный размер 16384
                ; -----------------------------------------
                assert $ == #0000
                ; документация [графические цепочки и разметка промежутка](../../Docs/BankScreenStrips.md)
                include "../Resources/38_BANK5/StripsPrefix.asm"
                assert $ == #1D16
                ; промежуток разделён на физические области с указанными ниже ролями.
                ; Unknown, оставшаяся часть промежутка сохраняется буквально
                ; документация [таблицы и сохранённые промежутки](../../Docs/BankArchiveRouteCopies.md)
                ; Unknown, соседние байты не объявляются свободными
                ; документация [чтения за концом полосы](../../Docs/BankStripArchiveConsumer.md)
                ; исходные байты, которые фиксированный LDIR читает за концом растра полосы
                incbin "../Resources/38_BANK5/StripStagingTail.bin"
                assert $ == #1D61
                ; документация [копия растрового слоя](../../Docs/BankArchiveTileLayers.md)
                ; копия третьего внекаталожного растрового слоя, значения и положение сохранены
                incbin "../Resources/38_BANK5/ArchiveTileLayerCopy.bin"
                assert $ == #1E12
                disp #1E12
                include "../Resources/38_BANK5/ArchiveRouteCopies.asm"
                ent
                assert $ == #2006
                ; неиспользуемое содержимое промежутка текущей версии, исходные байты сохранены.
                incbin "../Resources/38_BANK5/UnusedGap.bin"
                assert $ == #221E
                include "../Resources/38_BANK5/StripsAdditional.asm"
                assert $ == #265C
                include "../Resources/38_BANK5/PartialStripCopy.asm"
                assert $ == #26B0
                include "../Resources/38_BANK5/StripsSuffix.asm"
                assert $ == #4000
