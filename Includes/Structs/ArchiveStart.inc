                ; структуры архивной заставки START и вывода её полос
                struct FArchiveStartPaging
CurrentCode     db #00                                                          ; последний полный код страницы
Visible         db #00                                                          ; индекс видимого экрана 0 или 1
IrqSavedCode    db #00                                                          ; код страницы до кадровой работы
NextVisible     db #00                                                          ; индекс показа на следующем IRQ
Bank0           db #00                                                          ; код страницы BANK0
Bank1           db #00                                                          ; код страницы BANK1
Bank2           db #00                                                          ; код страницы BANK2
Bank3           db #00                                                          ; код страницы BANK3
Bank4           db #00                                                          ; код страницы BANK4
Bank5           db #00                                                          ; код страницы BANK5
DefaultCode     db #00                                                          ; рабочая страница меню после временного переключения
                ends
                assert FArchiveStartPaging == #0B
                assert FArchiveStartPaging.Bank0 == 4

                struct FArchiveStartFrame
LeftMinor       db #00                                                          ; младший индекс левого набора
LeftMajor       db #00                                                          ; старший индекс левого набора
RightMinor      db #00                                                          ; младший индекс правого набора
RightMajor      db #00                                                          ; старший индекс правого набора
LeftKeyLatch    db #00                                                          ; защёлка повторного нажатия для левой стороны
RightKeyLatch   db #00                                                          ; защёлка повторного нажатия для правой стороны
StripPhase      db #00                                                          ; фаза вывода полос 0..3
LayerPhase      db #00                                                          ; фаза динамического слоя 0..2
                ends
                assert FArchiveStartFrame == 8

                struct FArchiveStartKey
LatchCode       db #00                                                          ; код удерживаемой клавиши, 1..4
Limit           db #00                                                          ; значение селектора, блокирующее шаг
Latch           dw #0000                                                        ; адрес фиксатора нажатия стороны
Selector        dw #0000                                                        ; адрес изменяемого селектора
Step            db #00                                                          ; знаковый шаг, +1 или −1
Commit          dw #0000                                                        ; подключение полосы для нового значения
Redraw          dw #0000                                                        ; перерисовка слоёв со старым значением
Side            db #00                                                          ; 0 для левой стороны, 1 для правой
                ends
                assert FArchiveStartKey == #0C

                struct FArchiveTileOffset
X               db #00                                                          ; горизонтальное смещение плитки в знакоместах
Y               db #00                                                          ; вертикальное смещение плитки в знакоместах
                ends
                assert FArchiveTileOffset == 2

                struct FArchiveTileRaster
Row0            db #00                                                          ; верхняя строка плитки
Row1            db #00
Row2            db #00
Row3            db #00
Row4            db #00
Row5            db #00
Row6            db #00
Row7            db #00                                                          ; нижняя строка плитки
                ends
                assert FArchiveTileRaster == 8

                struct FArchiveStartLoadState
NextKey         dw #0000                                                        ; адрес следующего файлового ключа
                ends
                assert FArchiveStartLoadState == 2
