                ; -----------------------------------------
                ; запись 23, CONTROL.C
                ; логическая длина 6474, полный секторный размер 6656
                ; -----------------------------------------
                assert $ == #0000
                disp #DADE
                include "../Controls/RunTemporaryModule.asm"
                ent
                assert $ == #007F
                disp #5E1F
                include "../Controls/LoadLegacyPackedBlock.asm"
                ent
                assert $ == #00AD
                disp #5E4D
                include "../Controls/ReadLegacySectors.asm"
                ent
                assert $ == #0132
                disp #5ED2
                include "../Controls/WriteLegacyDiskPort.asm"                   ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #0136
                disp #5ED6
                include "../Controls/CallLegacyDosRom.asm"                      ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #013B
                ; совпадающие байты счётчика и двух ключей STATIONF, потребитель CONTROL неизвестен
                ; документация [префикс станционного контекста](../../Docs/ControlsTemporaryModule.md)
                incbin "../Controls/Resources/LegacyContextPrefix.bin"
                assert $ == #0148
                ; изменённая часть заголовка исходного NDATA, потребители полей не установлены
                incbin "../Controls/Resources/LegacyResetRevisedHeader.bin"
                assert $ == #0150
                ; хвост шаблона NDATA для сброса перед возвратом на станцию в раннем CONTROL
                ; документация [происхождение шаблона](../../Docs/ControlsTemporaryModule.md)
                incbin "../Controls/Resources/LegacyResetContextTail.bin"
                assert $ == #01BD
                disp #DC9B
                include "../Controls/RelocateStationReload.asm"
                ent
                assert $ == #01CB
                ; загрузчик для прямого возврата на станцию, начало копии по #4000
                disp #4000
                include "../Controls/LoadStationDirectRelay.asm"
                ent
                assert $ == #01FC
                ; ключ прямой загрузки STATIONF, в перенесённой копии начинается по #4031
                ; документация [прямой возврат на станцию](../../Docs/ControlsDirectStationRelay.md)
                disp #4031
                include "../Controls/Data/DirectStationKey.asm"
                ent
                assert $ == #0205
                disp #DCE3
                include "../Controls/PrepareStationReload.asm"
                ent
                assert $ == #0245
                ; загрузчик для возврата с сохранённым полётным состоянием, начало копии по #4200
                disp #4200
                include "../Controls/LoadStationStateRelay.asm"
                ent
                assert $ == #0276
                ; ключ загрузки STATIONF с восстановлением состояния, в перенесённой копии начинается по #4231
                ; документация [возврат с сохранённым состоянием](../../Docs/ControlsStateStationRelay.md)
                disp #4231
                include "../Controls/Data/StateStationKey.asm"
                ent
                assert $ == #027F
                disp #DD5D
                include "../Controls/StepWordRandom.asm"
                ent
                assert $ == #02A9
                disp #DD87
                include "../Controls/ResetFlightContext.asm"                    ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #032C
                disp #DE0A
                include "../Controls/BuildAndActivateParameters.asm"            ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #0332
                disp #DE10
                include "../Controls/BuildParameterTables.asm"
                ent
                assert $ == #03BC
                disp #DE9A
                include "../Controls/BuildSeededIndices.asm"
                ent
                assert $ == #03FE
                ; документация [таблицы и сохранённые промежутки](../../Docs/ControlsParameterTables.md)
                disp #DEDC
                include "../Controls/Data/ParameterRowGroups.asm"
                ent
                assert $ == #043E
                disp #DF1C
                include "../Controls/Data/ParameterLastRowGroup.asm"
                ent
                assert $ == #0447
                disp #DF25
                include "../Controls/Data/ParameterValueGroups.asm"
                ent
                assert $ == #0477
                disp #DF55
                include "../Controls/Data/ParameterLastValueGroup.asm"
                ent
                assert $ == #0486
                disp #DF64
                include "../Controls/Data/ParameterCoefficients.asm"
                ent
                assert $ == #04B3
                ; документация [таблицы и сохранённые промежутки](../../Docs/ControlsResetFlightContext.md)
                disp #DF91
                include "../Controls/Data/VectorsNoDiablo.asm"
                ent
                assert $ == #04FB
                disp #DFD9
                include "../Controls/Data/VectorsWithDiablo.asm"
                ent
                assert $ == #0543
                disp #E021
                include "../Controls/UpdateGlyphIndicators.asm"                 ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #0670
                disp #E14E
                include "../Controls/OrThreeRowGlyph.asm"                       ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #06D3
                ; четыре трёхстрочных знака, восемь исходных фаз каждого
                disp #E1B1
                include "../Controls/Data/ThreeRowGlyphs.asm"
                ent
                assert $ == #0793
                ; физические адреса для перенаправленного RET, полный рисователь ещё Unknown
                disp #E271
                include "../Controls/Data/RasterReturns.asm"
                ent
                assert $ == #07B3
                disp #E291
                include "../Controls/DrawRadar.asm"
                ent
                assert $ == #0B7F
                ; физические записи ControlsObjectGlyphPointers
                disp #E65D
                include "../Controls/Data/ObjectGlyphPointers.asm"
                ent
                assert $ == #0BA7
                ; физические записи ControlsObjectPixelMasks
                disp #E685
                include "../Controls/Data/ObjectPixelMasks.asm"
                ent
                assert $ == #0BAF
                ; физические записи ControlsObjectClearMasks
                disp #E68D
                include "../Controls/Data/ObjectClearMasks.asm"
                ent
                assert $ == #0BDF
                ; физические записи ControlsObjectGlyphs
                disp #E6BD
                include "../Controls/Data/ObjectGlyphs.asm"
                ; -----------------------------------------
                ; проверка общего шага фазы масок и фазы значка, BC используется для обеих таблиц
                ; [выбор после фильтра классов](../../Docs/ControlsObjectProjection.md#различие-классов-14-и-94)
                assert FObjectGlyphClearPhase == FThreeRowGlyphPhase
                assert ControlsObjectClearMasks.Phase07 + FObjectGlyphClearPhase == ControlsObjectGlyphs.BarI00
                assert ControlsObjectGlyphPointers.Kind00 + ControlsRadarConst.ForcedGlyph * FObjectGlyphPointer == ControlsObjectGlyphPointers.Kind01
                ; проверка слов за двадцатью адресами, индекс после удвоения теряет старший бит
                assert ControlsObjectGlyphPointers.Kind00 + #14 * FObjectGlyphPointer == ControlsObjectPixelMasks.Phase00
                assert ControlsObjectGlyphPointers.Kind00 + #15 * FObjectGlyphPointer == ControlsObjectPixelMasks.Phase02
                assert ControlsObjectGlyphPointers.Kind00 + #19 * FObjectGlyphPointer == ControlsObjectClearMasks.Phase00.StrideWord0
                assert ControlsObjectGlyphPointers.Kind00 + #1A * FObjectGlyphPointer == ControlsObjectClearMasks.Phase00.StrideWord1
                assert ControlsObjectGlyphPointers.Kind00 + #1C * FObjectGlyphPointer == ControlsObjectClearMasks.Phase01.StrideWord0
                assert ControlsObjectGlyphPointers.Kind00 + #1D * FObjectGlyphPointer == ControlsObjectClearMasks.Phase01.StrideWord1
                assert ControlsObjectGlyphPointers.Kind00 + #1F * FObjectGlyphPointer == ControlsObjectClearMasks.Phase02.StrideWord0
                assert ControlsObjectGlyphPointers.Kind00 + #20 * FObjectGlyphPointer == ControlsObjectClearMasks.Phase02.StrideWord1
                assert ControlsObjectGlyphPointers.Kind00 + #22 * FObjectGlyphPointer == ControlsObjectClearMasks.Phase03.StrideWord0
                assert ControlsObjectGlyphPointers.Kind00 + #23 * FObjectGlyphPointer == ControlsObjectClearMasks.Phase03.StrideWord1
                assert ControlsObjectGlyphPointers.Kind00 + #25 * FObjectGlyphPointer == ControlsObjectClearMasks.Phase04.StrideWord0
                assert ControlsObjectGlyphPointers.Kind00 + #26 * FObjectGlyphPointer == ControlsObjectClearMasks.Phase04.StrideWord1
                assert ControlsObjectGlyphPointers.Kind00 + #28 * FObjectGlyphPointer == ControlsObjectClearMasks.Phase05.StrideWord0
                assert ControlsObjectGlyphPointers.Kind00 + #29 * FObjectGlyphPointer == ControlsObjectClearMasks.Phase05.StrideWord1
                assert ControlsObjectGlyphPointers.Kind00 + #2B * FObjectGlyphPointer == ControlsObjectClearMasks.Phase06.StrideWord0
                assert ControlsObjectGlyphPointers.Kind00 + #2C * FObjectGlyphPointer == ControlsObjectClearMasks.Phase06.StrideWord1
                assert ControlsObjectGlyphPointers.Kind00 + #2E * FObjectGlyphPointer == ControlsObjectClearMasks.Phase07.StrideWord0
                assert ControlsObjectGlyphPointers.Kind00 + #2F * FObjectGlyphPointer == ControlsObjectClearMasks.Phase07.StrideWord1
                ; -----------------------------------------
                ent
                assert $ == #0E1F
                disp #E8FD
                include "../Controls/DrawSixRowGauge.asm"
                ent
                assert $ == #0E95
                ; семь физических масок частичного столбца шкалы
                disp #E973
                include "../Controls/Data/GaugeMasks.asm"
                ent
                assert $ == #0E9C
                disp #E97A
                include "../Controls/ToggleTargetOverlay.asm"
                ent
                assert $ == #1030
                disp #EB0E
                include "../Controls/Data/OverlayGlyphs.asm"
                ent
                assert $ == #1130
                disp #EC0E
                include "../Controls/InitializeTextWindow.asm"
                ent
                assert $ == #1178
                disp #EC56
                include "../Controls/QueueNumber.asm"                           ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #117B
                disp #EC59
                include "../Controls/QueueTextItem.asm"                         ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #11A2
                disp #EC80
                include "../Controls/Data/TextQueue.asm"
                ent
                assert $ == #11C4
                disp #ECA2
                include "../Controls/ConsumeTextQueue.asm"
                ent
                assert $ == #1215
                disp #ECF3
                include "../Controls/PrintByteDecimal.asm"
                ent
                assert $ == #124A
                disp #ED28
                include "../Controls/ScrollTextWindow.asm"
                ent
                assert $ == #14E6
                disp #EFC4
                include "../Controls/PrintTextGlyph.asm"                        ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #1513
                disp #EFF1
                include "../Controls/DrawGlyphRows.asm"                         ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #15B6
                disp #F094
                include "../Controls/XorBufferMarker.asm"
                ent
                assert $ == #160F
                disp #F0ED
                include "../Controls/Data/MarkerPhaseMasks.asm"
                ent
                assert $ == #162F
                disp #F10D
                include "../Controls/TickBcdCounter.asm"                        ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #1664
                disp #F142
                include "../Controls/DrawBcdCounter.asm"                        ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #16AA
                disp #F188
                include "../Controls/DrawCounterNibble.asm"                     ; (2) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #16CD
                ; документация [29 сообщений и секторный хвост](../../Docs/ControlsFlightMessages.md)
                incbin "../Controls/Resources/FlightMessages.bin"
                assert $ == #194A
                ; Unknown, 182 байта хвоста секторов после логического конца CONTROL
                ; физический суффикс выделенных секторов, неиспользуемость не установлена
                ; документация [границы и сохранение суффиксов](../../Docs/AllocatedSectorSuffixes.md)
                incbin "../Resources/23_CONTROL/SectorTail.bin"
                assert $ == #1A00
