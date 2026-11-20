                ; Кандидат, не подключён к обычной сборке.
                ; Документация [каталог в хвосте BAR](../../../../Docs/AllocatedSectorSuffixes.md#кандидат-физической-разметки-каталога-bar)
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
