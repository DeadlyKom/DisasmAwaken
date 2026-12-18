                ; -----------------------------------------
                ; запись каталога TR-DOS, исходный формат диска
                ; поле Parameter зависит от типа файла и фактического загрузчика
                ; -----------------------------------------
                struct FTrDosEntry
Name            text 8, { #00 }                                                 ; восемь исходных байтов имени
Extension       db #00                                                          ; байт типа файла
Parameter       dw #0000                                                        ; параметр записи, не универсальный адрес загрузки
Length          dw #0000                                                        ; логическая длина в байтах
SectorCount     db #00                                                          ; число выделенных физических секторов
FirstSector     db #00                                                          ; первый сектор, отсчёт от нуля
FirstTrack      db #00                                                          ; первая логическая дорожка
                ends
                assert FTrDosEntry == #10

                ; сохранившиеся 12 байтов каталожной записи в секторном хвосте BAR.
                ; первые четыре байта имени отсутствуют и не выделяются в этом типе.
                ; документация [каталог BAR](../../Docs/AllocatedSectorSuffixes.md#фрагмент-каталога-tr-dos-в-хвосте-bar)
                struct FTrDosPartialEntry
NameSuffix      text 4, { #00 }                                                 ; последние четыре исходных байта имени, первая часть отсутствует
Extension       db #00                                                          ; исходный байт типа файла
Parameter       dw #0000                                                        ; параметр записи, смысл зависит от типа
Length          dw #0000                                                        ; логическая длина в байтах
SectorCount     db #00                                                          ; число выделенных секторов
FirstSector     db #00                                                          ; первый сектор, отсчёт от нуля
FirstTrack      db #00                                                          ; первая логическая дорожка
                ends
                assert FTrDosPartialEntry == #0C
                assert FTrDosPartialEntry.Extension == FTrDosEntry.Extension - 4
                assert FTrDosPartialEntry.Parameter == FTrDosEntry.Parameter - 4
                assert FTrDosPartialEntry.Length == FTrDosEntry.Length - 4
                assert FTrDosPartialEntry.SectorCount == FTrDosEntry.SectorCount - 4
                assert FTrDosPartialEntry.FirstSector == FTrDosEntry.FirstSector - 4
                assert FTrDosPartialEntry.FirstTrack == FTrDosEntry.FirstTrack - 4

                ; девять байтов ключа файлового запроса TR-DOS, без терминатора
                struct FTrDosFileKey
Name            text 8, { #00 }                                                 ; восемь символов имени с исходными пробелами
Extension       db #00                                                          ; байт типа файла
                ends
                assert FTrDosFileKey == #09
