                ; -----------------------------------------
                ; запись 7, KARTA.C
                ; логическая длина 11776, полный секторный размер 11776
                ; -----------------------------------------
                assert $ == #0000
                disp #C000
                include "../Map/DrawMapScene.asm"
                ent
                assert $ == #0231
                disp #C231
                include "../Map/XorMapPointMarker.asm"
                ent
                assert $ == #0325
                disp #C325
                include "../Map/SelectMapPoint.asm"                             ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #0333
                disp #C333
                include "../Map/CenterMapView.asm"                              ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #0368
                disp #C368
                include "../Map/SumSquares8.asm"
                ent
                assert $ == #038C
                disp #C38C
                include "../Map/SelectNearestVisiblePoint.asm"                  ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #040F
                disp #C40F
                include "../Map/ReadStoredMapVariant.asm"                       ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #044A
                disp #C44A
                include "../Map/BuildMapQuadrantTables.asm"
                ent
                assert $ == #0474
                disp #C474
                include "../Map/BuildMapSectorTable.asm"
                ent
                assert $ == #049B
                disp #C49B
                include "../Map/BuildMapScreenTables.asm"
                ent
                assert $ == #04E5
                disp #C4E5
                include "../Map/BuildVisibleMapPoints.asm"
                ent
                assert $ == #05E8
                disp #C5E8
                include "../Map/SelectNearestMapVariant.asm"
                ent
                assert $ == #0653
                disp #C653
                include "../Map/UpdateMapDistanceMinimum.asm"
                ent
                assert $ == #0677
                disp #C677
                include "../Map/DrawVariantCluster.asm"                         ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #06C0
                disp #C6C0
                include "../Map/AnimateVariant0.asm"                            ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #06DD
                disp #C6DD
                include "../Map/AnimateVariant1.asm"                            ; (2) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #06FA
                disp #C6FA
                include "../Map/AnimateVariant2.asm"                            ; (3) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #0717
                disp #C717
                include "../Map/AnimateVariant3.asm"                            ; (4) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #0734
                disp #C734
                include "../Map/AnimateVariant4.asm"                            ; (5) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #0751
                disp #C751
                include "../Map/AnimateVariant5.asm"                            ; (6) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #076E
                disp #C76E
                include "../Map/SelectBlinkingVariant.asm"
                ent
                assert $ == #0781
                disp #C781
                include "../Map/PrepareVariantResources.asm"
                ent
                assert $ == #07B4
                disp #C7B4
                include "../Map/SelectVariantResource.asm"
                ent
                assert $ == #0827
                disp #C827
                include "../Map/XorVariantPhase.asm"
                ent
                assert $ == #088F
                disp #C88F
                include "../Map/FindSecondaryMapPoint.asm"
                ent
                assert $ == #0894
                disp #C894
                include "../Map/FindStoredMapPoint.asm"
                ent
                assert $ == #08C2
                disp #C8C2
                include "../Map/PrintSelectedVariantLabel.asm"                  ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #08C9
                disp #C8C9
                include "../Map/PrintVariantLabel.asm"                          ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #0908
                disp #C908
                include "../Map/XorSelectionBand.asm"
                ent
                assert $ == #09B9
                disp #C9B9
                include "../Map/DescribeKey.asm"
                ent
                assert $ == #09FB
                disp #C9FB
                include "../Map/RefreshSecondaryPointOrder.asm"
                ent
                assert $ == #0A45
                disp #CA45
                include "../Map/Data/VariantPath7.asm"
                ent
                assert $ == #0A7E
                disp #CA7E
                include "../Map/Data/VariantPath10.asm"
                ent
                assert $ == #0ACF
                disp #CACF
                include "../Map/Data/VariantPath13.asm"
                ent
                assert $ == #0B38
                disp #CB38
                include "../Map/Data/VariantPath16.asm"
                ent
                assert $ == #0BB9
                disp #CBB9
                include "../Map/Data/VariantPath19.asm"
                ent
                assert $ == #0C52
                disp #CC52
                include "../Map/Data/VariantPath22.asm"
                ent
                assert $ == #0D03
                disp #CD03
                include "../Map/Resources/VariantDefault.asm"
                ent
                assert $ == #0D33
                disp #CD33
                include "../Map/Resources/VariantCurrent.asm"
                ent
                assert $ == #0D63
                disp #CD63
                include "../Map/Resources/VariantRoute.asm"
                ent
                assert $ == #0D93
                disp #CD93
                include "../Map/Resources/VariantSelected.asm"
                ent
                assert $ == #0DC3
                disp #CDC3
                include "../Map/Resources/MarkerSelected.asm"
                ent
                assert $ == #0E43
                disp #CE43
                include "../Map/Resources/MarkerSecondary.asm"
                ent
                assert $ == #0EC3
                disp #CEC3
                include "../Map/Resources/MarkerActiveAux.asm"
                ent
                assert $ == #0F43
                disp #CF43
                include "../Map/Resources/MarkerCursor.asm"
                ent
                assert $ == #0FC3
                disp #CFC3
                include "../Map/Resources/MarkerPrimary.asm"
                ent
                assert $ == #1043
                disp #D043
                include "../Map/Resources/MarkerStored.asm"
                ent
                ; -----------------------------------------
                ; проверка шага рисунков, после двух пропусков фазы 7 начинается следующий ресурс
                ; [шесть вызовов рисователя](../../Docs/MapMarkerSprites.md#адрес-после-седьмой-строки)
                assert MapMarkerSprites.Selected.Phase7.StrideGap1 + 1 == MapMarkerSprites.Secondary.Phase0
                assert MapMarkerSprites.Secondary.Phase7.StrideGap1 + 1 == MapMarkerSprites.ActiveAux.Phase0
                assert MapMarkerSprites.ActiveAux.Phase7.StrideGap1 + 1 == MapMarkerSprites.Cursor.Phase0
                assert MapMarkerSprites.Cursor.Phase7.StrideGap1 + 1 == MapMarkerSprites.Primary.Phase0
                assert MapMarkerSprites.Primary.Phase7.StrideGap1 + 1 == MapMarkerSprites.Stored.Phase0
                ; проверка границы последней фазы перед SetupMapRasterWindow
                assert MapMarkerSprites.Stored.Phase7.StrideGap1 + 1 == #D0C3
                ; -----------------------------------------
                ; проверка адресов, по которым байты рисунка исполняются как код при изменении порядка точек
                ; [линии выполнения в банке 1](../../Docs/MapMarkerSprites.md#исполнение-рисунка-при-смещении-порядка)
                ; три входа из DispatchMapClipEdge ведут на правую половину нижней строки фазы 3
                assert MapMarkerSprites.Selected.Phase3.Row6Right == #CE00
                assert MapMarkerSprites.ActiveAux.Phase3.Row6Right == #CF00
                assert MapMarkerSprites.Primary.Phase3.Row6Right == #D000
                ; проверка чтения ПЗУ, записи в #FF01 и снятия первого подставного возврата
                assert MapMarkerSprites.Secondary.Phase2.Row3Left == #CE69
                assert MapMarkerSprites.Secondary.Phase4.Row3Left == #CE89
                assert MapMarkerSprites.Secondary.Phase6.Row2Right == #CEA8
                ; проверка трёх попыток записи в ПЗУ и общего выхода второго и третьего путей
                assert MapMarkerSprites.ActiveAux.Phase4.Row5Left == #CF0D
                assert MapMarkerSprites.Cursor.Phase1.Row2Left == #CF57
                assert MapMarkerSprites.Cursor.Phase1.Row4Left == #CF5B
                assert MapMarkerSprites.Cursor.Phase6.Row1Right == #CFA6
                ; проверка развилки по индексу и двух записей в верхнее окно
                assert MapMarkerSprites.Primary.Phase5.Row5Left == #D01D
                assert MapMarkerSprites.Primary.Phase5.Row5Right == #D01E
                assert MapMarkerSprites.Primary.Phase6.Row0Left == #D023
                ; проверка замены SP и двух переходов к конечному байту фазы 2 курсора
                assert MapMarkerSprites.Stored.Phase2.Row0Left == #D063
                assert MapMarkerSprites.Stored.Phase2.Row5Left == #D06D
                assert MapMarkerSprites.Primary.Phase2.Row6Left == #CFEF
                assert MapMarkerSprites.Cursor.Phase2.StrideGap0 == #CF71
                ; -----------------------------------------
                assert $ == #10C3
                disp #D0C3
                include "../Map/SetupMapRasterWindow.asm"
                ent
                assert $ == #11AC
                disp #D1AC
                include "../Map/DrawMapPointChain.asm"
                ent
                assert $ == #12EE
                disp #D2EE
                include "../Map/RasterizeMapLine.asm"
                ent
                assert $ == #1418
                ; заполнение до 16-байтовой границы таблицы масок ld1l
                ; документация [выравнивание масок](../../Docs/MapLine.md)
                incbin "../Map/Resources/LineMaskAlignment.bin"
                assert $ == #1420
                disp #D420
                include "../Map/Data/MapLineMasks.asm"
                ent
                assert $ == #1430
                disp #D430
                include "../Map/BuildMapPointOutcodes.asm"
                ent
                assert $ == #148B
                disp #D48B
                include "../Map/DispatchMapClipEdge.asm"
                ent
                assert $ == #14DD
                ; доказанные корни косвенной таблицы, семантический разбор входов продолжается
                disp #D4DD
                include "../Map/MapClipCases.asm"
                ent
                assert $ == #18E2
                disp #D8E2
                include "../Map/ComputeTopClipProduct.asm"
                ent
                assert $ == #1901
                disp #D901
                include "../Map/ComputeBottomClipProduct.asm"
                ent
                assert $ == #1920
                disp #D920
                include "../Map/ComputeLeftClipProduct.asm"
                ent
                assert $ == #193F
                disp #D93F
                include "../Map/ComputeRightClipProduct.asm"
                ent
                assert $ == #195E
                disp #D95E
                include "../Map/AppendTopClipIntersection.asm"
                ent
                assert $ == #19A9
                disp #D9A9
                include "../Map/AppendBottomClipIntersection.asm"
                ent
                assert $ == #19F4
                disp #D9F4
                include "../Map/AppendLeftClipIntersection.asm"
                ent
                assert $ == #1A52
                disp #DA52
                include "../Map/AppendRightClipIntersection.asm"
                ent
                assert $ == #1AB0
                disp #DAB0
                include "../Map/AppendTopLeftCorner.asm"
                ent
                assert $ == #1ABB
                disp #DABB
                include "../Map/AppendTopRightCorner.asm"
                ent
                assert $ == #1AC6
                disp #DAC6
                include "../Map/AppendBottomLeftCorner.asm"
                ent
                assert $ == #1AD1
                disp #DAD1
                include "../Map/AppendBottomRightCorner.asm"
                ent
                assert $ == #1ADC
                disp #DADC
                include "../Map/SubtractTopLeftProducts.asm"
                ent
                assert $ == #1AF0
                disp #DAF0
                include "../Map/SubtractTopRightProducts.asm"
                ent
                assert $ == #1B04
                disp #DB04
                include "../Map/SubtractBottomLeftProducts.asm"
                ent
                assert $ == #1B18
                disp #DB18
                include "../Map/SubtractBottomRightProducts.asm"
                ent
                assert $ == #1B2C
                disp #DB2C
                include "../Map/SubtractClipPointX.asm"
                ent
                assert $ == #1B37
                disp #DB37
                include "../Map/SubtractClipPointY.asm"
                ent
                assert $ == #1B42
                disp #DB42
                include "../Map/AppendSecondClipPoint.asm"
                ent
                assert $ == #1B59
                disp #DB59
                include "../Map/UnwindClipFrame.asm"
                ent
                assert $ == #1B63
                disp #DB63
                include "../Map/MultiplySigned16.asm"
                ent
                assert $ == #1CFB
                disp #DCFB
                include "../Map/DivideSigned32To16.asm"
                ent
                assert $ == #1DB0
                ; документация [таблицы и сохранённые промежутки](../../Docs/MapClipTablePages.md)
                ; заполнение ADRXX00 перед младшей страницей таблицы отсечения l95
                incbin "../Map/Resources/ClipPageAlignment.bin"
                assert $ == #1E00
                disp #DE00
                include "../Map/Data/ClipLowRow0.asm"
                ent
                assert $ == #1E0B
                disp #DE0B
                include "../Map/Data/CurrentMapChainPoint.asm"
                ent
                assert $ == #1E10
                ; документация [таблицы и сохранённые промежутки](../../Docs/MapClipTablePages.md)
                disp #DE10
                include "../Map/Data/ClipLowRow1.asm"
                ent
                assert $ == #1E1B
                disp #DE1B
                include "../Map/Data/PreviousMapChainPoint.asm"
                ent
                assert $ == #1E20
                ; документация [таблицы и сохранённые промежутки](../../Docs/MapClipTablePages.md)
                disp #DE20
                include "../Map/Data/ClipLowRow2.asm"
                ent
                assert $ == #1E2B
                disp #DE2B
                include "../Map/Data/MapLinePoints.asm"
                ent
                assert $ == #1E2F
                disp #DE2F
                include "../Map/Data/ClipEndpoints.asm"
                ent
                assert $ == #1E39
                disp #DE39
                include "../Map/Data/ClipCornerState.asm"
                ent
                assert $ == #1E3B
                disp #DE3B
                include "../Map/Data/ClipOutputSize.asm"
                ent
                assert $ == #1E3C
                disp #DE3C
                include "../Map/Data/MapLineMode.asm"
                ent
                assert $ == #1E3E
                ; документация [таблицы и сохранённые промежутки](../../Docs/MapClipTablePages.md)
                disp #DE3E
                include "../Map/Data/ClipLowTail3.asm"
                ent
                assert $ == #1E40
                disp #DE40
                include "../Map/Data/ClipLowRows45.asm"
                ent
                assert $ == #1E60
                disp #DE60
                include "../Map/Data/ClipLowRow6.asm"
                ent
                assert $ == #1E6B
                disp #DE6B
                include "../Map/Data/ClipProducts.asm"
                ent
                assert $ == #1E7B
                ; документация [таблицы и сохранённые промежутки](../../Docs/MapClipTablePages.md)
                disp #DE7B
                include "../Map/Data/ClipLowTail7.asm"
                ent
                assert $ == #1E80
                disp #DE80
                include "../Map/Data/ClipLowRows8F.asm"
                ent
                assert $ == #1F00
                disp #DF00
                include "../Map/Data/ClipHighRows09.asm"
                ent
                assert $ == #1FA0
                disp #DFA0
                include "../Map/Data/ClipHighRowA.asm"
                ent
                assert $ == #1FAB
                disp #DFAB
                include "../Map/Data/ArcWorkspace.asm"
                ent
                assert $ == #1FC3
                disp #DFC3
                include "../Map/DrawClippedMapArc.asm"
                ent
                assert $ == #2208
                disp #E208
                include "../Map/PrepareArcFullSpan.asm"
                ent
                assert $ == #2228
                disp #E228
                include "../Map/DrawClippedArcPair.asm"
                ent
                assert $ == #2248
                disp #E248
                include "../Map/PrepareArcLeftEdge.asm"
                ent
                assert $ == #2260
                disp #E260
                include "../Map/PrepareArcRightEdge.asm"
                ent
                assert $ == #2278
                disp #E278
                include "../Map/LoadArcRasterInputs.asm"
                ent
                assert $ == #2289
                disp #E289
                include "../Map/LoadHalfLimitArcInputs.asm"
                ent
                assert $ == #2299
                disp #E299
                include "../Map/LoadClippedArcInputs.asm"
                ent
                assert $ == #22AB
                disp #E2AB
                include "../Map/RasterizeArcEdges.asm"
                ent
                assert $ == #2514
                disp #E514
                include "../Map/PrepareLeftRasterPoint.asm"
                ent
                assert $ == #252E
                disp #E52E
                include "../Map/PrepareRightRasterPoint.asm"
                ent
                assert $ == #2554
                disp #E554
                include "../Map/SqrtSquareDiff.asm"
                ent
                assert $ == #257E
                disp #E57E
                include "../Map/PreviousRasterRow.asm"
                ent
                assert $ == #25AC
                disp #E5AC
                include "../Map/NextRasterRow.asm"
                ent
                assert $ == #25D8
                disp #E5D8
                include "../Map/ResetRasterSpanEdges.asm"
                ent
                assert $ == #25E3
                disp #E5E3
                include "../Map/SeekRasterRowUp.asm"
                ent
                assert $ == #2621
                disp #E621
                include "../Map/SeekRasterRowDown.asm"
                ent
                assert $ == #265D
                disp #E65D
                include "../Map/LookupSquare.asm"
                ent
                assert $ == #2666
                disp #E666
                include "../Map/ResetRasterDown.asm"
                ent
                assert $ == #2674
                disp #E674
                include "../Map/ResetRasterUp.asm"
                ent
                assert $ == #2681
                disp #E681
                include "../Map/DrawArcLeftDown.asm"
                ent
                assert $ == #2688
                disp #E688
                include "../Map/DrawArcLeftUp.asm"
                ent
                assert $ == #268F
                disp #E68F
                include "../Map/DrawArcRightDown.asm"
                ent
                assert $ == #2696
                disp #E696
                include "../Map/DrawArcRightUp.asm"
                ent
                assert $ == #269D
                disp #E69D
                include "../Map/DrawArcBothDown.asm"
                ent
                assert $ == #26A4
                disp #E6A4
                include "../Map/DrawArcBothUp.asm"
                ent
                assert $ == #26AB
                disp #E6AB
                include "../Map/BuildSystemName.asm"
                ent
                assert $ == #26F6
                disp #E6F6
                include "../Map/AppendCompactDecimal.asm"
                ent
                assert $ == #2721
                ; начальный LF и шестнадцать префиксов имени системы
                disp #E721
                include "../Map/Data/SystemPrefixes.asm"
                ent
                assert $ == #2779
                disp #E779
                include "../Map/ClassifyKeyRegion.asm"
                ent
                assert $ == #27BA
                disp #E7BA
                include "../Map/MeasureCoordinateDistance.asm"
                ent
                assert $ == #2838
                disp #E838
                include "../Map/SeededSqrt16.asm"
                ent
                assert $ == #28BE
                ; заполнение ADRXX00 перед таблицей квадратов CIRCL_TB.dat
                ; документация [размещение таблиц](../../Docs/MapMath.md)
                incbin "../Map/Resources/DistanceTableAlignment.bin"
                assert $ == #2900
                disp #E900
                include "../Map/Data/DistanceTables.asm"
                ent
                assert $ == #2E00
