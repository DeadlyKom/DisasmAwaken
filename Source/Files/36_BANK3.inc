                ; -----------------------------------------
                ; запись 36, BANK3.C
                ; логическая длина 16384, полный секторный размер 16384
                ; -----------------------------------------
                assert $ == #0000
                ; документация [графические цепочки и разметка промежутка](../../Docs/BankScreenStrips.md)
                include "../Resources/36_BANK3/StripsPrefix.asm"
                assert $ == #1B66
                ; промежуток разделён на физические области с указанными ниже ролями.
                ; документация [чтения за концом полосы](../../Docs/BankStripArchiveConsumer.md)
                ; исходные байты, которые фиксированный LDIR читает за концом растра полосы
                incbin "../Resources/36_BANK3/StripStagingTail.bin"
                assert $ == #1BD5
                ; неиспользуемое содержимое промежутка текущей версии, исходные байты сохранены.
                incbin "../Resources/36_BANK3/UnusedGap.bin"
                assert $ == #221E
                include "../Resources/36_BANK3/StripsSuffix.asm"
                assert $ == #4000
