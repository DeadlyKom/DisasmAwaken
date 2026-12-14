                module ArchiveStart
                module WriteLastLayerTiles
                ; Документация [растровые слои](../../Docs/BankArchiveTileLayers.md)
                ; -----------------------------------------
                ; запись двух завершающих плиток выбранной стороны
                ; In:
                ;   BC - указатель сразу после двадцати общих плиток, смещение варианта уже прибавлено
                ;   пропуски стороны, MaskOffsetPatch и режим объединения подготовлены
                ;   для обеих плиток выполнен договор ApplyOffsetTile, под входным SP доступны двенадцать временных байтов
                ; Out:
                ;   HL - исходное BC плюс SourceSkipPatch, DE - HL плюс 16 и удвоенное MaskOffsetPatch
                ;   BC=#002A, AF и AF' от второй плитки, IX указывает за второй парой координат выбранной стороны
                ;   HL', DE', BC', IY, I, IM и IFF сохранены, SP после RET равен входному SP+2
                ;   изменены шестнадцать байтов операндов двух знакомест
                ; Corrupt:
                ;   HL, DE, BC, AF, AF', IX, R, SP, операнды двух знакомест и двенадцать временных байтов CPU-стека
                ; Note:
                ;   второй вызов получает адрес после первого растра и заново прибавляет MaskOffsetPatch
                ;   последовательные восьмибайтовые растры читаются при нулевом MaskOffsetPatch
                ; -----------------------------------------
                ; применение пропусков стороны к указателю растров и пар координат
Entry:          LD IX, @ArchiveStartTileOffsets.LeftEnd0
                LD HL, (@ArchiveStart.WriteLayerVariant.SourceSkipPatch + 1)
                ADD HL, BC
                LD B, H
                LD C, L
                LD DE, (@ArchiveStart.WriteLayerVariant.CoordSkipPatch + 1)
                ADD IX, DE

                ; запись первой плитки и передача следующего адреса второй плитке
                CALL @ArchiveStart.ApplyOffsetTile.Entry
                LD B, D
                LD C, E
                CALL @ArchiveStart.ApplyOffsetTile.Entry
                RET

                endmodule
                endmodule
