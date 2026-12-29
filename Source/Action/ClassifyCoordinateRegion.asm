                module Action
                module ClassifyCoordinateRegion
                ; документация [алгоритм и проверка](../../Docs/ActionRegionType.md)
                ; -----------------------------------------
                ; классификация пары H, L по трём непересекающимся прямоугольникам с кодом 3 вне них
                ; исходная запись 17, перенесённое ядро 6000..7F8E, смещения #1068..#10A8
                ; In:
                ;   HL задаёт независимые байтовые координаты H и L, DE и BC сохраняются, входной AF не влияет на результат
                ;   ядро ACTION перенесено из файлового смещения 023D в RAM 6000, на CPU-стеке внешний возврат, IRQ не вмешиваются
                ; Out:
                ;   HL, DE и BC сохраняются, A содержит числовой код области 0, 1, 2 или 3
                ;   код 0 при 4A<=H<4E и 36<=L<3A, код 1 при 47<=H<4A и 34<=L<38
                ;   код 2 при 47<=H<4A и 38<=L<3B, во всех остальных случаях код 3
                ;   F соответствует последнему CP выбранного пути, загрузка кода в A флаги не меняет, Z не проверяет возвращаемый код
                ;   HL', DE', BC', AF', IX, IY, I, IM и IFF сохраняются, SP=входной SP+2
                ;   R получает от 10 до 32 M1 по выбранным границам, точные варианты описаны в документации
                ; Corrupt:
                ;   AF, R
                ; Note:
                ;   области не пересекаются, сравнения беззнаковые, верхние границы исключены
                ;   код является числовым результатом, независимые флаговые биты ему не приписываются
                ;   RAM, порты и код не записываются, дополнительная рамка CPU-стека не создаётся
                ;   коды совпадают с политическими областями KARTA, применение в BuildSeededIndices описано отдельно
                ; -----------------------------------------
                ; проверка нижней границы H первой области
Entry:          LD A, H
                CP ActionRegionTypeConst.HMiddle
                JR C, Action.ClassifyCoordinateRegion.CheckSecond               ; переход, если H меньше HMiddle, проверить вторую область

                ; проверка исключённой верхней границы H первой области
                CP ActionRegionTypeConst.HUpper
                JR NC, Action.ClassifyCoordinateRegion.CheckSecond              ; переход, если H не меньше HUpper, проверить вторую область

                ; проверка нижней границы L первой области
                LD A, L
                CP ActionRegionTypeConst.LInset
                JR C, Action.ClassifyCoordinateRegion.CheckSecond               ; переход, если L меньше LInset, проверить вторую область

                ; проверка исключённой верхней границы L первой области, код загружается без изменения F
                CP ActionRegionTypeConst.LInsetEnd
                LD A, ActionRegionTypeConst.Federation
                RET C                                                           ; выход, если L меньше LInsetEnd при уже проверенных остальных границах, вернуть Federation

                ; проверка нижней границы H второй области
CheckSecond:    LD A, H
                CP ActionRegionTypeConst.HLower
                JR C, Action.ClassifyCoordinateRegion.CheckThird                ; переход, если H меньше HLower, проверить третью область

                ; проверка исключённой верхней границы H второй области
                CP ActionRegionTypeConst.HMiddle
                JR NC, Action.ClassifyCoordinateRegion.CheckThird               ; переход, если H не меньше HMiddle, проверить третью область

                ; проверка нижней границы L второй области
                LD A, L
                CP ActionRegionTypeConst.LLower
                JR C, Action.ClassifyCoordinateRegion.CheckThird                ; переход, если L меньше LLower, проверить третью область

                ; проверка исключённой верхней границы L второй области
                CP ActionRegionTypeConst.LMiddle
                LD A, ActionRegionTypeConst.Confederation
                RET C                                                           ; выход, если L меньше LMiddle при уже проверенных остальных границах, вернуть Confederation

                ; проверка нижней границы H третьей области, вне неё возвращается FreeLands
CheckThird:     LD A, H
                CP ActionRegionTypeConst.HLower
                LD A, ActionRegionTypeConst.FreeLands
                RET C                                                           ; выход, если H меньше HLower, вернуть FreeLands

                ; проверка исключённой верхней границы H третьей области
                LD A, H
                CP ActionRegionTypeConst.HMiddle
                LD A, ActionRegionTypeConst.FreeLands
                RET NC                                                          ; выход, если H не меньше HMiddle, вернуть FreeLands

                ; проверка нижней границы L третьей области
                LD A, L
                CP ActionRegionTypeConst.LMiddle
                LD A, ActionRegionTypeConst.FreeLands
                RET C                                                           ; выход, если L меньше LMiddle, вернуть FreeLands

                ; проверка исключённой верхней границы L третьей области
                LD A, L
                CP ActionRegionTypeConst.LUpper
                LD A, ActionRegionTypeConst.Commonwealth
                RET C                                                           ; выход, если L меньше LUpper при уже проверенных остальных границах, вернуть Commonwealth

                ; выбор FreeLands после отказа всех трёх областей, F от последнего CP сохраняется
                LD A, ActionRegionTypeConst.FreeLands
                RET

                endmodule
                endmodule
