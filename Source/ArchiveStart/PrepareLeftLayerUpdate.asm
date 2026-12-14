                module ArchiveStart
                module PrepareLeftLayerUpdate
                ; Документация [растровые слои](../../Docs/BankArchiveTileLayers.md)
                ; -----------------------------------------
                ; подготовка перерисовки для прежнего выбора левой стороны
                ; In:
                ;   в окне #C000 находится код START, селекторы обеих сторон находятся в своих пределах
                ;   выполнены условия RedrawLayerSelection, рабочие операнды доступны, IRQ и NMI не вмешиваются
                ;   шестнадцать временных байтов под входным SP доступны и не пересекаются с данными плиток и изменяемыми операндами
                ; Out:
                ;   старый вариант левой стороны обработан, вывод левой полосы временно отключён
                ;   HL', DE', BC', IY, I, IM и IFF сохранены, SP обычного возврата равен входному SP+2
                ;   собственные и дочерние PUSH и CALL пишут только в диапазон от входного SP-16 до SP-1
                ; Corrupt:
                ;   HL, DE, BC, AF, AF', IX, SP, R
                ;   ArchiveStart.HandleBankFrame.SkipLeft+1, операнды CoordSkipPatch и SourceSkipPatch в WriteLayerVariant
                ;   OriginX, OriginY и VariantOffset в ArchiveStartLayerWork, BlendLayerTile.DestPatch, InvertPatch и BlendPatch
                ;   ApplyOffsetTile.MaskOffsetPatch, ApplyLayerMasks.EndPairPatch, операнды трёх растровых слоёв и временный CPU-стек
                ; -----------------------------------------
                ; отключение левой полосы и выбор левой пары завершающих плиток без пропуска
Entry:          LD A, #01
                LD (@ArchiveStart.HandleBankFrame.SkipLeft + 1), A
                LD HL, #0000
                LD (@ArchiveStart.WriteLayerVariant.CoordSkipPatch + 1), HL
                LD (@ArchiveStart.WriteLayerVariant.SourceSkipPatch + 1), HL

                ; вычисление базовых координат и номера варианта, 4 × старший индекс + младший
                LD HL, (@ArchiveStartData.Frame.LeftMinor)
                CALL @ArchiveStart.CalculateLayerOrigin.Entry
                LD A, (@ArchiveStartData.Frame.LeftMajor)
                ADD A, A
                ADD A, A
                LD HL, @ArchiveStartData.Frame.LeftMinor
                ADD A, (HL)

                ; JP RedrawLayerSelection, продолжение в RedrawLayerSelection.asm

                endmodule
                endmodule
