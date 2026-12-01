                module ArchiveStart
                module ApplyLayerMasks
                ; Документация [растровые слои](../../Docs/BankArchiveTileLayers.md)
                ; -----------------------------------------
                ; применение двадцати общих и двух завершающих масок к одному слою
                ; In:
                ;   заданы координаты сетки, режим объединения, слой, смещение группы и пропуск пары
                ;   выполнены условия ApplyMaskTile, четырнадцать временных байтов под SP доступны, IRQ и NMI не вмешиваются
                ; Out:
                ;   обновлены операнды 22 плиток целевого слоя
                ;   выполнены 176 побайтовых записей операндов, EndPairPatch и операнды режима сохранены, SP равен входному SP+2
                ; Corrupt:
                ;   HL, DE, BC, AF, AF', IX, SP, R, операнды 22 плиток и четырнадцать временных байтов CPU-стека
                ; -----------------------------------------
                ; подключение таблицы масок, координат и счётчика общих плиток
Entry:          LD HL, @ArchiveStartMaskPointers.Cell00
                LD IX, @ArchiveStartTileOffsets.Cell00
                LD A, @ArchiveStartConst.CommonTileCount

                ; объединение очередной маски и проверка числа оставшихся плиток
NextMask:       PUSH AF
                CALL @ArchiveStart.ApplyMaskTile.Entry
                POP AF
                DEC A
                JR NZ, @ArchiveStart.ApplyLayerMasks.NextMask                   ; переход, если остались общие маски, продолжить цикл

                ; выбор завершающей пары масок и координат
EndPairPatch:   LD DE, #0000
                ADD HL, DE
                ADD IX, DE

                ; объединение двух завершающих масок с операндами слоя
                CALL @ArchiveStart.ApplyMaskTile.Entry
                CALL @ArchiveStart.ApplyMaskTile.Entry
                RET

                endmodule
                endmodule
