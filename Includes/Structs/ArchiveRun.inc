                ; структуры архивного меню RUN и выбора конфигурации памяти
                struct FArchiveRunMenuState
Cursor          dw #0000                                                        ; текущий адрес рисования подписи
Selected        db #00                                                          ; индекс выбранной записи, заголовок имеет индекс 0
LastItem        db #00                                                          ; максимальный индекс текущего списка
Records         dw #0000                                                        ; адрес первой четырёхбайтовой записи списка
                ends
                assert FArchiveRunMenuState == 6

                struct FArchiveRunModeState
Current         db #00                                                          ; выбранный режим, 0..2
Count           db #00                                                          ; число режимов для замыкания цикла
                ends
                assert FArchiveRunModeState == 2

                struct FArchiveRunCaption
Target          dw #0000                                                        ; адрес нуль-терминированной подписи
                ends
                assert FArchiveRunCaption == 2

                struct FArchiveRunMenuItem
Caption         dw #0000                                                        ; адрес нуль-терминированной строки пункта
Handler         dw #0000                                                        ; процедура подтверждения пункта
                ends
                assert FArchiveRunMenuItem == 4
                assert FArchiveRunMenuItem.Handler == 2
