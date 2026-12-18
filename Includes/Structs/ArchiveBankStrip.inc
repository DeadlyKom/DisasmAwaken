                ; тип физической таблицы маршрута экранных полос BANK
                struct FArchiveBankStripRoute
BankIndex       db #00                                                          ; индекс файла BANK, которому принадлежит маршрут
FrameCount      db #00                                                          ; число используемых кадров в каждом списке
Staged00        dw #0000                                                        ; указатель полосы через буфер для страницы 7
Staged01        dw #0000                                                        ; указатель полосы через буфер для страницы 7
Staged02        dw #0000                                                        ; указатель полосы через буфер для страницы 7
Staged03        dw #0000                                                        ; указатель полосы через буфер для страницы 7
Staged04        dw #0000                                                        ; указатель полосы через буфер для страницы 7
Staged05        dw #0000                                                        ; указатель полосы через буфер для страницы 7
Staged06        dw #0000                                                        ; указатель полосы через буфер для страницы 7
Staged07        dw #0000                                                        ; указатель полосы через буфер для страницы 7
Staged08        dw #0000                                                        ; указатель полосы через буфер для страницы 7
Staged09        dw #0000                                                        ; указатель полосы через буфер для страницы 7
Staged10        dw #0000                                                        ; указатель полосы через буфер для страницы 7
Staged11        dw #0000                                                        ; указатель полосы через буфер для страницы 7
Direct00        dw #0000                                                        ; указатель полосы прямого вывода в экран 4000
Direct01        dw #0000                                                        ; указатель полосы прямого вывода в экран 4000
Direct02        dw #0000                                                        ; указатель полосы прямого вывода в экран 4000
Direct03        dw #0000                                                        ; указатель полосы прямого вывода в экран 4000
Direct04        dw #0000                                                        ; указатель полосы прямого вывода в экран 4000
Direct05        dw #0000                                                        ; указатель полосы прямого вывода в экран 4000
Direct06        dw #0000                                                        ; указатель полосы прямого вывода в экран 4000
Direct07        dw #0000                                                        ; указатель полосы прямого вывода в экран 4000
Direct08        dw #0000                                                        ; указатель полосы прямого вывода в экран 4000
Direct09        dw #0000                                                        ; указатель полосы прямого вывода в экран 4000
Direct10        dw #0000                                                        ; указатель полосы прямого вывода в экран 4000
Direct11        dw #0000                                                        ; указатель полосы прямого вывода в экран 4000
                ends
                assert FArchiveBankStripRoute == 50
                assert FArchiveBankStripRoute.BankIndex == 0
                assert FArchiveBankStripRoute.FrameCount == 1
                assert FArchiveBankStripRoute.Staged00 == 2
                assert FArchiveBankStripRoute.Staged01 == 4
                assert FArchiveBankStripRoute.Staged02 == 6
                assert FArchiveBankStripRoute.Staged03 == 8
                assert FArchiveBankStripRoute.Staged04 == 10
                assert FArchiveBankStripRoute.Staged05 == 12
                assert FArchiveBankStripRoute.Staged06 == 14
                assert FArchiveBankStripRoute.Staged07 == 16
                assert FArchiveBankStripRoute.Staged08 == 18
                assert FArchiveBankStripRoute.Staged09 == 20
                assert FArchiveBankStripRoute.Staged10 == 22
                assert FArchiveBankStripRoute.Staged11 == 24
                assert FArchiveBankStripRoute.Direct00 == 26
                assert FArchiveBankStripRoute.Direct01 == 28
                assert FArchiveBankStripRoute.Direct02 == 30
                assert FArchiveBankStripRoute.Direct03 == 32
                assert FArchiveBankStripRoute.Direct04 == 34
                assert FArchiveBankStripRoute.Direct05 == 36
                assert FArchiveBankStripRoute.Direct06 == 38
                assert FArchiveBankStripRoute.Direct07 == 40
                assert FArchiveBankStripRoute.Direct08 == 42
                assert FArchiveBankStripRoute.Direct09 == 44
                assert FArchiveBankStripRoute.Direct10 == 46
                assert FArchiveBankStripRoute.Direct11 == 48
