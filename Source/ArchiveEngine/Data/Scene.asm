                module ArchiveEngineScene
                ; документация [шаг и область вывода](../../../Docs/Scene1PixelPairs.md#полный-фон-кадра)
                ; документация [разбор полей сцены и бойцов](../../../Docs/ArchiveEngineAnimation.md#семь-байтов-сцены-и-бойцов)
                ; документация [условное чтение полей растеризатором](../../../Docs/Scene1PixelPairs.md#условный-читатель-полей-при-ошибочной-геометрии)
                ; разметка [полезная ширина и битовая адресация ENGINE](../../../Docs/Scene1PixelPairs.md#полезная-ширина-и-битовая-адресация-engine)
                ; при прыжках предел окна задаёт MaxVertical, см. [сравнение с SourceRows](../../../Docs/Scene1PixelPairs.md#сравнение-sourcerows-и-maxvertical-при-прыжках)
                ; длину загрузки задаёт каталог, см. [чтение через TR-DOS](../../../Docs/Scene1PixelPairs.md#длина-файла-при-чтении-через-tr-dos)
View:           FArchiveEngineScene {
                    #005C,                                                      ; RowBytes, полный шаг строки 92 байта
                    #005A,                                                      ; SourceWidth, полезная ширина 90 байтов, 720 битов
                    #003A,                                                      ; MaxHorizontal, 58 байтов
                    #00CB,                                                      ; SourceRows, 203 строки по 92 байта, при ошибочной геометрии младший байт читается как маска, старший как рисунок
                    #000B,                                                      ; MaxVertical, 11 строк
                    #00,                                                        ; VerticalOffset
                    #00,                                                        ; VerticalGap, при обычном сдвиге окна не используется, при ошибочном чтении от #00FF задаёт рисунок
                    #A100,                                                      ; ViewColumn, инициализация заменяет на #771D
                    #0B,                                                        ; SpriteYBias, 11 строк
                    #0000                                                       ; MeterGapSource, заполняется перед выводом середины кадра
                }
                endmodule
