                module ArchiveStart
                module ApplyEndMasks
                ; Документация [растровые слои](../../Docs/BankArchiveTileLayers.md)
                ; -----------------------------------------
                ; применение двух завершающих масок выбранной стороны
                ; In:
                ;   заданы координаты сетки, режим объединения, слой, смещение группы и пропуск пары
                ;   выполнены условия ApplyMaskTile, двенадцать временных байтов под SP доступны, IRQ и NMI не вмешиваются
                ; Out:
                ;   обновлены операнды двух плиток целевого слоя, указатели продвинуты за обработанную пару
                ;   выполнены 16 побайтовых записей операндов, SP равен входному SP+2
                ; Corrupt:
                ;   HL, DE, BC, AF, AF', IX, SP, R, операнды двух плиток и двенадцать временных байтов CPU-стека
                ; -----------------------------------------
                ; выбор завершающей пары указателей масок и соответствующих координат
Entry:          LD HL, @ArchiveStartMaskPointers.LeftEnd0
                LD IX, @ArchiveStartTileOffsets.LeftEnd0
                LD DE, (@ArchiveStart.ApplyLayerMasks.EndPairPatch + 1)
                ADD HL, DE
                ADD IX, DE

                ; объединение двух масок с операндами текущего слоя
                CALL @ArchiveStart.ApplyMaskTile.Entry
                CALL @ArchiveStart.ApplyMaskTile.Entry
                RET

                endmodule
                endmodule
