                ; -----------------------------------------
                ; запись 33, BANK0.C
                ; логическая длина 16384, полный секторный размер 16384
                ; -----------------------------------------
                assert $ == #0000
                ; документация [графические цепочки и разметка промежутка](../../Docs/BankScreenStrips.md)
                include "../Resources/33_BANK0/StripsPrefix.asm"
                assert $ == #1C92
                ; промежуток разделён на физические области с указанными ниже ролями.
                ; документация [чтения за концом полосы](../../Docs/BankStripArchiveConsumer.md)
                ; исходные байты, которые фиксированный LDIR читает за концом растра полосы
                incbin "../Resources/33_BANK0/StripStagingTail.bin"
                assert $ == #1CE3
                ; документация [копия растрового слоя](../../Docs/BankArchiveTileLayers.md)
                ; копия третьего внекаталожного растрового слоя, значения и положение сохранены
                incbin "../Resources/33_BANK0/ArchiveTileLayerCopy.bin"
                assert $ == #1DF7
                ; неиспользуемое содержимое промежутка текущей версии, исходные байты сохранены.
                incbin "../Resources/33_BANK0/UnusedGap.bin"
                assert $ == #1E40
                include "../Resources/33_BANK0/StripsSuffix.asm"
                assert $ == #4000
