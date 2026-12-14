                module ArchiveStart
                module PrepareRightLayerUpdate
                ; Документация [растровые слои](../../Docs/BankArchiveTileLayers.md)
                ; -----------------------------------------
                ; подготовка перерисовки для прежнего выбора правой стороны
                ; In:
                ;   в окне #C000 находится код START, селекторы обеих сторон находятся в своих пределах
                ;   выполнены условия RedrawLayerSelection, рабочие операнды доступны, IRQ и NMI не вмешиваются
                ;   шестнадцать временных байтов под входным SP доступны и не пересекаются с данными плиток и изменяемыми операндами
                ; Out:
                ;   старый вариант правой стороны обработан, вывод правой полосы временно отключён
                ;   HL', DE', BC', IY, I, IM и IFF сохранены, SP обычного возврата равен входному SP+2
                ;   собственные и дочерние PUSH и CALL пишут только в диапазон от входного SP-16 до SP-1
                ; Corrupt:
                ;   HL, DE, BC, AF, AF', IX, SP, R
                ;   ArchiveStart.HandleBankFrame.SkipRight+1, операнды CoordSkipPatch и SourceSkipPatch в WriteLayerVariant
                ;   OriginX, OriginY и VariantOffset в ArchiveStartLayerWork, BlendLayerTile.DestPatch, InvertPatch и BlendPatch
                ;   ApplyOffsetTile.MaskOffsetPatch, ApplyLayerMasks.EndPairPatch, операнды трёх растровых слоёв и временный CPU-стек
                ; -----------------------------------------
                ; отключение правой полосы и выбор правой пары завершающих плиток
Entry:          LD A, #01
                LD (@ArchiveStart.HandleBankFrame.SkipRight + 1), A
                LD HL, @ArchiveStartConst.RightCoordSkip
                LD (@ArchiveStart.WriteLayerVariant.CoordSkipPatch + 1), HL
                LD HL, @ArchiveStartConst.RightTileSkip
                LD (@ArchiveStart.WriteLayerVariant.SourceSkipPatch + 1), HL

                ; вычисление базовых координат и номера варианта, 4 × старший индекс + младший
                LD HL, (@ArchiveStartData.Frame.RightMinor)
                CALL @ArchiveStart.CalculateLayerOrigin.Entry
                LD A, (@ArchiveStartData.Frame.RightMajor)
                ADD A, A
                ADD A, A
                LD HL, @ArchiveStartData.Frame.RightMinor
                ADD A, (HL)
                JR @ArchiveStart.RedrawLayerSelection.Entry

                endmodule
                endmodule
