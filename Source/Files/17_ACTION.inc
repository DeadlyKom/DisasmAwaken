                ; -----------------------------------------
                ; запись 17, ACTION.C
                ; логическая длина 40960, полный секторный размер 40960
                ; -----------------------------------------
                assert $ == #0000
                disp #6000
                include "../ActionBoot/RelocateBootstrap.asm"
                ent
                assert $ == #0043
                disp #4200
                include "../ActionBoot/InitializeFlight.asm"
                ent
                assert $ == #00EE
                disp #42AB
                include "../ActionBoot/GetFileLocation.asm"
                ent
                assert $ == #0109
                disp #42C6
                include "../ActionBoot/LoadFileToBank.asm"                      ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #010C
                disp #42C9
                include "../ActionBoot/LoadFileAtAddress.asm"                   ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #0113
                disp #42D0
                include "../ActionBoot/Data/FileKeys.asm"
                ent
                assert $ == #0149
                disp #4306
                include "../ActionBoot/InitializeRandomStates.asm"
                ent
                assert $ == #0198
                disp #4355
                include "../ActionBoot/BuildExponentialTable.asm"
                ent
                assert $ == #01D2
                disp #438F
                include "../ActionBoot/BuildLogarithmTable.asm"
                ent
                assert $ == #0212
                disp #43CF
                include "../ActionBoot/BuildBitmapTables.asm"
                ent
                assert $ == #023D
                disp #6000
                include "../Action/QueueNumberBank1.asm"
                ent
                assert $ == #024D
                disp #6010
                include "../Action/PrintByteAndScrollBank1.asm"
                ent
                assert $ == #0266
                disp #6029
                include "../Action/PrintByteBank1.asm"
                ent
                assert $ == #027D
                disp #6040
                include "../Action/QueueTextItemBank1.asm"
                ent
                assert $ == #0291
                disp #6054
                include "../Action/ShowNoiseBeforeReload.asm"
                ent
                assert $ == #02EB
                disp #60AE
                include "../Action/CreateMissileForTarget.asm"                  ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #0325
                disp #60E8
                include "../Action/CreateLinkedMissileRecord.asm"               ; (1) жёсткий порядок, общий вход создания
                ent
                assert $ == #0382
                disp #6145
                include "../Action/RefreshFlightPanel.asm"
                ent
                assert $ == #03AF
                disp #6172
                include "../Action/ReleaseBoostDebrisRecords.asm"
                ent
                assert $ == #03BA
                disp #617D
                include "../Action/CreateBoostDebrisRecord.asm"
                ent
                assert $ == #043E
                disp #6201
                include "../Action/StepRandomizedThirdPhase.asm"
                ent
                assert $ == #0488
                disp #624B
                include "../Action/CheckLinkedDistanceAndStepCodes.asm"         ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #04A2
                disp #6265
                include "../Action/StepRecordTargetCodes.asm"                   ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #04F2
                disp #62B5
                include "../Action/EnterTimedPhaseFromMotion.asm"
                ent
                assert $ == #050C
                disp #62CF
                include "../Action/CountClass3LinksUpToTwo.asm"
                ent
                assert $ == #054E
                disp #6311
                include "../Action/ApproachWordAndAccumulate.asm"
                ent
                assert $ == #0588
                disp #634B
                include "../Action/Data/TypeDeltas.asm"
                ent
                assert $ == #0598
                disp #635B
                include "../Action/ApplyPendingRecordLink.asm"                  ; (0) жёсткий порядок, последовательное исполнение
                include "../Action/ApplyIndexedDelta.asm"                       ; (1) жёсткий порядок, продолжение после условного RET Z
                ent
                assert $ == #05F3
                disp #63B6
                include "../Action/RequestPairedAimLines.asm"
                ent
                assert $ == #0654
                disp #6417
                include "../Action/CreateCargoAndUpdateList.asm"
                ent
                assert $ == #071C
                disp #64DF
                include "../Action/DispatchRecordClass.asm"
                ent
                assert $ == #072D
                disp #64F0
                include "../Action/Data/ClassHandlers.asm"
                ent
                assert $ == #0761
                disp #6524
                include "../Action/ReturnIgnoredRecordClass.asm"
                ent
                assert $ == #0762
                disp #6525
                include "../Action/ConfigureClass5Link.asm"
                ent
                assert $ == #0773
                disp #6536
                include "../Action/ConfigureClass8Link.asm"
                ent
                assert $ == #0786
                disp #6549
                include "../Action/ConfigureClass2Link.asm"
                ent
                assert $ == #07A3
                disp #6566
                include "../Action/ConfigureClass7Link.asm"
                ent
                assert $ == #07BC
                disp #657F
                include "../Action/ConfigureClass6Link.asm"
                ent
                assert $ == #07D1
                disp #6594
                include "../Action/ConfigureClass1Link.asm"
                ent
                assert $ == #07EA
                disp #65AD
                include "../Action/ConfigureClass4Link.asm"
                ent
                assert $ == #0803
                disp #65C6
                include "../Action/ConfigureClass9Link.asm"
                ent
                assert $ == #081B
                disp #65DE
                include "../Action/ConfigureClass3Link.asm"
                ent
                assert $ == #084B
                disp #660E
                include "../Action/ConfigureClass0Link.asm"
                ent
                assert $ == #0868
                disp #662B
                include "../Action/CopyRecordLinkOverride.asm"
                ent
                assert $ == #0876
                disp #6639
                include "../Action/DrawBankedGauge.asm"
                ent
                assert $ == #0886
                disp #6649
                include "../Action/UpdatePanelGauges.asm"
                ent
                assert $ == #090F
                disp #66D2
                include "../Action/SubtractScaledWorkVector.asm"
                ent
                assert $ == #0964
                disp #6727
                include "../Action/TransitionBodyMode.asm"
                ent
                assert $ == #09BD
                disp #6780
                include "../Action/UpdateBodyMotion.asm"
                ent
                assert $ == #0BBA
                ; документация [архивная ветвь и текущий RET](../../Docs/ActionArchivedBodyContext.md)
                ; байт #7B, остаток архивного LD A, E перед банковой обёрткой
                incbin "../Action/Resources/LegacyBodyIndexLoad.bin"
                assert $ == #0BBB
                disp #697E
                include "../Action/BuildBankedParameterSet.asm"
                ent
                assert $ == #0BC3
                disp #6986
                include "../Action/CompareContextWordPairs.asm"
                ent
                assert $ == #0BD9
                disp #699C
                include "../Action/MaxFoldedVectorHigh.asm"
                ent
                assert $ == #0BFB
                disp #69BE
                include "../Action/FindFirstNearWideVector.asm"
                ent
                assert $ == #0C66
                disp #6A29
                include "../Action/CheckThreeUpperWordsNear.asm"
                ent
                assert $ == #0CAB
                disp #6A6E
                include "../Action/PrepareBodyTransform.asm"
                ent
                assert $ == #0CEA
                disp #6AAD
                include "../Action/RestoreBodyStack.asm"                        ; (0) жёсткий порядок, восстановление SP перед проверкой P/V
                ent
                assert $ == #0CED
                disp #6AB0
                include "../Action/PublishTransformedBody.asm"                  ; (1) жёсткий порядок, продолжение после восстановления SP
                ent
                assert $ == #0D53
                disp #6B16
                include "../Action/ProjectWideVectors.asm"
                ent
                assert $ == #0E3C
                disp #6BFF
                include "../Action/CopyAndTransformComponents.asm"              ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #0E56
                disp #6C19
                include "../Action/TransformWorkComponents.asm"                 ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #0E7D
                disp #6C40
                include "../Action/RestoreComponentStack.asm"                   ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #0E80
                disp #6C43
                include "../Action/EncodeSignedComponents.asm"                  ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #0EBB
                disp #6C7E
                include "../Action/DrawBankedProjectedBody.asm"
                ent
                assert $ == #0ECC
                disp #6C8F
                include "../Action/UpdateThirdGlyphVector.asm"
                ent
                assert $ == #0EEE
                disp #6CB1
                include "../Action/RestoreThirdGlyphStack.asm"                  ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #0EF1
                disp #6CB4
                include "../Action/PublishThirdGlyphVector.asm"                 ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #0F13
                disp #6CD6
                include "../Action/InitializeBankedBufferPoints.asm"
                ent
                assert $ == #0F21
                disp #6CE4
                include "../Action/TransferToStationLoader.asm"
                ent
                assert $ == #0F2C
                disp #6CEF
                include "../Action/DispatchBank3Callback.asm"
                ent
                assert $ == #0F3D
                disp #6D00
                include "../Action/RestoreRuntimePage.asm"
                ent
                assert $ == #0F43
                disp #6D06
                include "../Action/ApplyObjectOffsetVector.asm"
                ent
                assert $ == #0F75
                disp #6D38
                include "../Action/UpdateVisualEffects.asm"
                ent
                assert $ == #100E
                disp #6DD1
                include "../Action/ResumeVisualEffect.asm"
                ent
                assert $ == #1068
                disp #6E2B
                include "../Action/ClassifyCoordinateRegion.asm"
                ent
                assert $ == #10A9
                disp #6E6C
                include "../Action/UpdateMotionFromControls.asm"
                ent
                assert $ == #10E9
                disp #6EAC
                include "../Action/StepNearZeroWord.asm"
                ent
                assert $ == #111B
                disp #6EDE
                include "../Action/ReverseScaledVector.asm"
                ent
                assert $ == #115A
                disp #6F1D
                include "../Action/ScanActionKeys.asm"
                ent
                assert $ == #118B
                ; подтверждённый хвост восстановления рамки клавиатуры
                disp #6F4E
                include "../Action/RestoreKeyScanFrame.asm"
                ent
                assert $ == #1192
                disp #6F55
                include "../Action/LatchControlsAndDecay.asm"
                ent
                assert $ == #1254
                disp #7017
                include "../Action/Data/KeyHandlerPointers.asm"
                ent
                assert $ == #1288
                disp #704B
                include "../Action/IgnoreKey.asm"
                ent
                assert $ == #1289
                disp #704C
                include "../Action/RequestMissile0.asm"                         ; (0) жёсткий порядок продолжения RequestMissile0
                include "../Action/CompleteMissileLaunch.asm"                   ; (1) жёсткий порядок продолжения RequestMissile0
                include "../Action/RequestMissile1.asm"
                include "../Action/RequestMissile2.asm"
                ent
                assert $ == #12D8
                disp #709B
                include "../Action/ReportMissingMissileTarget.asm"
                ent
                assert $ == #12E1
                disp #70A4
                include "../Action/CheckMissileLaunch.asm"
                ent
                assert $ == #1303
                disp #70C6
                include "../Action/ConsumeMissileStock.asm"
                ent
                assert $ == #132A
                disp #70ED
                include "../Action/SelectMissileStock.asm"
                ent
                assert $ == #1333
                disp #70F6
                include "../Action/RequestHyperJump.asm"                        ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #13B3
                disp #7176
                include "../Action/PrepareHyperJumpRelay.asm"                   ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #1408
                disp #4200
                include "../Action/ReloadActionAfterHyperJump.asm"
                ent
                assert $ == #1462
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionHyperReload.md)
                disp #425A
                include "../Action/Data/HyperReloadFileKey.asm"
                ent
                assert $ == #146B
                disp #722E
                include "../Action/ActivateAntimissileSystem.asm"
                ent
                assert $ == #14FB
                disp #72BE
                include "../Action/ClearMissileTargets.asm"
                ent
                assert $ == #151F
                disp #72E2
                include "../Action/ToggleTargetRequest.asm"
                ent
                assert $ == #1554
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionTractorCollect.md)
                disp #7317
                include "../Action/RequestAimOrCollectTarget.asm"
                ent
                assert $ == #165A
                disp #741D
                include "../Action/Data/TractorCargoRules.asm"
                ent
                assert $ == #1676
                disp #7439
                include "../Action/ToggleTractorMode.asm"
                ent
                assert $ == #16BD
                disp #7480
                include "../Action/CycleTargetOverlayMode.asm"
                ent
                assert $ == #16E0
                disp #74A3
                include "../Action/RequestBoost.asm"
                ent
                assert $ == #1738
                disp #74FB
                include "../Action/SelectFuelStock.asm"
                ent
                assert $ == #1741
                disp #7504
                include "../Action/AdvanceBoost.asm"
                ent
                assert $ == #1789
                disp #754C
                include "../Action/ToggleFreeFlightMode.asm"
                ent
                assert $ == #17D1
                disp #7594
                include "../Action/EjectCargo.asm"
                ent
                assert $ == #180C
                disp #75CF
                include "../Action/EjectMine.asm"
                ent
                assert $ == #1843
                disp #7606
                include "../Action/RequestStationReturn.asm"
                ent
                assert $ == #1867
                disp #762A
                include "../Action/ToggleViewDirection.asm"
                ent
                assert $ == #18BD
                disp #7680
                include "../Action/IncreaseGaugeWord.asm"
                ent
                assert $ == #18E0
                disp #76A3
                include "../Action/DecreaseGaugeWord.asm"
                ent
                assert $ == #1904
                disp #76C7
                include "../Action/RequestTurnNegative.asm"
                ent
                assert $ == #1927
                disp #76EA
                include "../Action/RequestTurnPositive.asm"
                ent
                assert $ == #194A
                disp #770D
                include "../Action/RequestXNegative.asm"
                ent
                assert $ == #196D
                disp #7730
                include "../Action/RequestXPositive.asm"
                ent
                assert $ == #1990
                disp #7753
                include "../Action/RequestYNegative.asm"
                ent
                assert $ == #19B3
                disp #7776
                include "../Action/RequestYPositive.asm"
                ent
                assert $ == #19D6
                disp #7799
                include "../Action/Data/SpawnTemplates.asm"
                ent
                assert $ == #1A96
                disp #7859
                include "../Action/SpawnAlternate.asm"
                ent
                assert $ == #1D03
                disp #7AC6
                include "../Action/Data/SpawnModelChoices.asm"
                ; [нечётный указатель на границе двух классов](../../Docs/ActionRecordScale.md#переходы-при-нечётных-смещениях)
                ; адрес #7ACB даёт старший байт ссылки Class02 и младший байт ссылки Class03
                assert ActionSpawnModels.Class02 + 1 == #7ACB
                assert ActionSpawnModels.Class03 == ActionSpawnModels.Class02 + FSpawnDataPointer
                assert HIGH(ActionSpawnModels.C7AF8_0) == #7A
                assert LOW(ActionSpawnModels.C7B08_0) == #08
                ent
                assert $ == #1D85
                ; восемь дополнительных пар, штатный указатель на строку не установлен.
                disp #7B48
                include "../Action/Data/DetachedSpawnModelChoices.asm"
                ent
                assert $ == #1D95
                disp #7B58
                include "../Action/ScheduleSpawn.asm"                           ; (0) жёсткий порядок продолжения
                ent
                assert $ == #2011
                disp #7DD4
                include "../Action/FinishSpawnRecord.asm"                       ; (1) жёсткий порядок продолжения
                ent
                assert $ == #20DA
                disp #7E9D
                include "../Action/SelectWideTargetAndStep.asm"                 ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #20F4
                disp #7EB7
                include "../Action/StepRecordTowardWideVector.asm"              ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #214B
                disp #7F0E
                include "../Action/ClampPatchedVectorWords.asm"
                ent
                assert $ == #21B3
                disp #7F76
                include "../Action/AbsSigned32.asm"
                ent
                assert $ == #21CC
                ; начальное содержимое 81CC..8BFF, хвост строки 14 с байта 12 и строки 15..95 линейного буфера
                incbin "../Action/Resources/InitialLinearBufferTail.bin"
                assert $ == #2C00
                ; документация [физические ячейки проекции](../../Docs/ActionProjectedPointsData.md)
                ; документация [физические входные состояния](../../Docs/ActionRasterWorkData.md)
                ; документация [таблицы и сохранённые промежутки](../../Docs/PolygonFillPhysicalData.md)
                disp #8C00
                include "../Action/Data/PolygonMasks/EvenLeft0.asm"
                ent
                assert $ == #2C0A
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8C0A
                include "../Action/Data/PolygonExtraMasks/EvenLeft0.asm"
                ent
                assert $ == #2C10
                disp #8C10
                include "../Action/Data/PolygonMasks/EvenRight0.asm"
                ent
                assert $ == #2C1A
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8C1A
                include "../Action/Data/PolygonExtraMasks/EvenRight0.asm"
                ent
                assert $ == #2C20
                disp #8C20
                include "../Action/Data/PolygonMasks/EvenLeft1.asm"
                ent
                assert $ == #2C2A
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8C2A
                include "../Action/Data/PolygonExtraMasks/EvenLeft1.asm"
                ent
                assert $ == #2C30
                disp #8C30
                include "../Action/Data/PolygonMasks/EvenRight1.asm"
                ent
                assert $ == #2C3A
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8C3A
                include "../Action/Data/PolygonExtraMasks/EvenRight1.asm"
                ent
                assert $ == #2C40
                disp #8C40
                include "../Action/Data/PolygonMasks/EvenLeft2.asm"
                ent
                assert $ == #2C4A
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8C4A
                include "../Action/Data/PolygonExtraMasks/EvenLeft2.asm"
                ent
                assert $ == #2C50
                disp #8C50
                include "../Action/Data/PolygonMasks/EvenRight2.asm"
                ent
                assert $ == #2C5A
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8C5A
                include "../Action/Data/PolygonExtraMasks/EvenRight2.asm"
                ent
                assert $ == #2C60
                disp #8C60
                include "../Action/Data/PolygonMasks/EvenLeft3.asm"
                ent
                assert $ == #2C6A
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8C6A
                include "../Action/Data/PolygonExtraMasks/EvenLeft3.asm"
                ent
                assert $ == #2C70
                disp #8C70
                include "../Action/Data/PolygonMasks/EvenRight3.asm"
                ent
                assert $ == #2C7A
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8C7A
                include "../Action/Data/PolygonExtraMasks/EvenRight3.asm"
                ent
                assert $ == #2C80
                disp #8C80
                include "../Action/Data/PolygonMasks/EvenLeft4.asm"
                ent
                assert $ == #2C8A
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8C8A
                include "../Action/Data/PolygonExtraMasks/EvenLeft4.asm"
                ent
                assert $ == #2C90
                disp #8C90
                include "../Action/Data/PolygonMasks/EvenRight4.asm"
                ent
                assert $ == #2C9A
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8C9A
                include "../Action/Data/PolygonExtraMasks/EvenRight4.asm"
                ent
                assert $ == #2CA0
                disp #8CA0
                include "../Action/Data/PolygonMasks/EvenLeft5.asm"
                ent
                assert $ == #2CAA
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8CAA
                include "../Action/Data/PolygonExtraMasks/EvenLeft5.asm"
                ent
                assert $ == #2CB0
                disp #8CB0
                include "../Action/Data/PolygonMasks/EvenRight5.asm"
                ent
                assert $ == #2CBA
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8CBA
                include "../Action/Data/PolygonExtraMasks/EvenRight5.asm"
                ent
                assert $ == #2CC0
                disp #8CC0
                include "../Action/Data/PolygonMasks/EvenLeft6.asm"
                ent
                assert $ == #2CCA
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8CCA
                include "../Action/Data/PolygonExtraMasks/EvenLeft6.asm"
                ent
                assert $ == #2CD0
                disp #8CD0
                include "../Action/Data/PolygonMasks/EvenRight6.asm"
                ent
                assert $ == #2CDA
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8CDA
                include "../Action/Data/PolygonExtraMasks/EvenRight6.asm"
                ent
                assert $ == #2CE0
                disp #8CE0
                include "../Action/Data/PolygonMasks/EvenLeft7.asm"
                ent
                assert $ == #2CEA
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8CEA
                include "../Action/Data/PolygonExtraMasks/EvenLeft7.asm"
                ent
                assert $ == #2CF0
                disp #8CF0
                include "../Action/Data/PolygonMasks/EvenRight7.asm"
                ent
                assert $ == #2CFA
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8CFA
                include "../Action/Data/PolygonExtraMasks/EvenRight7.asm"
                ent
                assert $ == #2D00
                disp #8D00
                include "../Action/Data/PolygonMasks/OddLeft0.asm"
                ent
                assert $ == #2D0A
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8D0A
                include "../Action/Data/PolygonExtraMasks/OddLeft0.asm"
                ent
                assert $ == #2D10
                disp #8D10
                include "../Action/Data/PolygonMasks/OddRight0.asm"
                ent
                assert $ == #2D1A
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8D1A
                include "../Action/Data/PolygonExtraMasks/OddRight0.asm"
                ent
                assert $ == #2D20
                disp #8D20
                include "../Action/Data/PolygonMasks/OddLeft1.asm"
                ent
                assert $ == #2D2A
                disp #8D2A
                include "../Action/Data/RasterPoints.asm"
                ent
                assert $ == #2D2E
                ; документация [таблицы и сохранённые промежутки](../../Docs/PolygonFillPhysicalData.md)
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8D2E
                include "../Action/Data/PolygonExtraMasks/OddLeft1.asm"
                ent
                assert $ == #2D30
                disp #8D30
                include "../Action/Data/PolygonMasks/OddRight1.asm"
                ent
                assert $ == #2D3A
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionClippedLineWorkData.md)
                disp #8D3A
                include "../Action/Data/ClipLineHead.asm"
                ent
                assert $ == #2D40
                disp #8D40
                include "../Action/Data/PolygonMasks/OddLeft2.asm"
                ent
                assert $ == #2D4A
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionClippedLineWorkData.md)
                disp #8D4A
                include "../Action/Data/ClipLineTail.asm"
                ent
                assert $ == #2D4E
                disp #8D4E
                include "../Action/Data/RasterMode.asm"
                ent
                assert $ == #2D50
                ; документация [таблицы и сохранённые промежутки](../../Docs/PolygonFillPhysicalData.md)
                disp #8D50
                include "../Action/Data/PolygonMasks/OddRight2.asm"
                ent
                assert $ == #2D5A
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionClippedLineWorkData.md)
                disp #8D5A
                include "../Action/Data/FaceGate.asm"
                ent
                assert $ == #2D5B
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                ; буквальный операнд OR при индексе 5, правой фазе 2 и странице 8D
                incbin "../Action/Resources/OddRightPhase2Mode5Or.bin"
                assert $ == #2D5C
                disp #8D5C
                include "../Action/Data/PolygonExtraMasks/OddRight2.asm"
                ent
                assert $ == #2D60
                disp #8D60
                include "../Action/Data/PolygonMasks/OddLeft3.asm"
                ent
                assert $ == #2D6A
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8D6A
                include "../Action/Data/PolygonExtraMasks/OddLeft3.asm"
                ent
                assert $ == #2D70
                disp #8D70
                include "../Action/Data/PolygonMasks/OddRight3.asm"
                ent
                assert $ == #2D7A
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8D7A
                include "../Action/Data/PolygonExtraMasks/OddRight3.asm"
                ent
                assert $ == #2D80
                disp #8D80
                include "../Action/Data/PolygonMasks/OddLeft4.asm"
                ent
                assert $ == #2D8A
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8D8A
                include "../Action/Data/PolygonExtraMasks/OddLeft4.asm"
                ent
                assert $ == #2D90
                disp #8D90
                include "../Action/Data/PolygonMasks/OddRight4.asm"
                ent
                assert $ == #2D9A
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8D9A
                include "../Action/Data/PolygonExtraMasks/OddRight4.asm"
                ent
                assert $ == #2DA0
                disp #8DA0
                include "../Action/Data/PolygonMasks/OddLeft5.asm"
                ent
                assert $ == #2DAA
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8DAA
                include "../Action/Data/PolygonExtraMasks/OddLeft5.asm"
                ent
                assert $ == #2DB0
                disp #8DB0
                include "../Action/Data/PolygonMasks/OddRight5.asm"
                ent
                assert $ == #2DBA
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8DBA
                include "../Action/Data/PolygonExtraMasks/OddRight5.asm"
                ent
                assert $ == #2DC0
                disp #8DC0
                include "../Action/Data/PolygonMasks/OddLeft6.asm"
                ent
                assert $ == #2DCA
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8DCA
                include "../Action/Data/PolygonExtraMasks/OddLeft6.asm"
                ent
                assert $ == #2DD0
                disp #8DD0
                include "../Action/Data/PolygonMasks/OddRight6.asm"
                ent
                assert $ == #2DDA
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8DDA
                include "../Action/Data/PolygonExtraMasks/OddRight6.asm"
                ent
                assert $ == #2DE0
                disp #8DE0
                include "../Action/Data/PolygonMasks/OddLeft7.asm"
                ent
                assert $ == #2DEA
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8DEA
                include "../Action/Data/PolygonExtraMasks/OddLeft7.asm"
                ent
                assert $ == #2DF0
                disp #8DF0
                include "../Action/Data/PolygonMasks/OddRight7.asm"
                ent
                assert $ == #2DFA
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonExtraMaskPairs.md)
                disp #8DFA
                include "../Action/Data/PolygonExtraMasks/OddRight7.asm"
                ent
                assert $ == #2E00
                disp #8E00
                include "../Action/Data/ProjectedPoints.asm"
                ent
                assert $ == #2EC8
                ; последние 56 байтов авторской страницы L9C после ста пар проекции
                incbin "../Action/Resources/ProjectedPointsPageTail.bin"
                assert $ == #2F00
                ; исходные 252 байта области восемнадцати рабочих узлов
                incbin "../Action/Resources/InitialRenderQueuePool.bin"
                assert $ == #2FFC
                ; последние четыре байта авторской страницы L9D за полными узлами очереди
                incbin "../Action/Resources/RenderQueuePageTail.bin"
                assert $ == #3000
                ; исходные 256 байтов рабочей страницы упакованных пар
                incbin "../Action/Resources/InitialClipOutputPage.bin"
                assert $ == #3100
                ; исходные байты страницы 9100, BuildLogarithmTable заменяет их младшими байтами результатов
                incbin "../Action/Resources/InitialLogarithmLow.bin"
                assert $ == #3200
                ; исходные байты страницы 9200, BuildLogarithmTable заменяет их старшими байтами результатов
                incbin "../Action/Resources/InitialLogarithmHigh.bin"
                assert $ == #3300
                ; исходные байты страницы 9300, BuildExponentialTable создаёт значения во время загрузки
                incbin "../Action/Resources/InitialExponential.bin"
                assert $ == #3400
                ; исходные байты страницы 9400, затем HIGH(8000+32*Y) для Y от 0 до 255
                incbin "../Action/Resources/InitialRowHigh.bin"
                assert $ == #3500
                ; исходные байты страницы 9500, затем LOW(32*Y) для Y от 0 до 255
                incbin "../Action/Resources/InitialRowLow.bin"
                assert $ == #3600
                ; исходные байты страницы 9600, затем X DIV 8 для X от 0 до 255
                incbin "../Action/Resources/InitialColumnByte.bin"
                assert $ == #3700
                ; исходные байты страницы 9700, затем 80 >> (X AND 7) для X от 0 до 255
                incbin "../Action/Resources/InitialColumnMask.bin"
                assert $ == #3800
                disp #9800
                include "../Action/Data/ProjectionSquares.asm"
                ent
                assert $ == #3900
                disp #9900
                include "../Action/Data/SineTable.asm"
                ent
                assert $ == #3A00
                disp #9A00
                include "../Action/Data/SignedRatioCodes.asm"
                ent
                assert $ == #3B00
                disp #9B00
                include "../Action/Data/RenderBasis.asm"
                ent
                assert $ == #3B12
                disp #9B12
                include "../Action/Data/RenderPhases.asm"
                ent
                assert $ == #3B15
                disp #9B15
                include "../Action/Data/WordRandomState.asm"
                ent
                assert $ == #3B19
                disp #9B19
                include "../Action/Data/AimPoint.asm"
                ent
                assert $ == #3B1B
                disp #9B1B
                include "../Action/Data/MissileTargets.asm"
                ent
                assert $ == #3B1E
                disp #9B1E
                include "../Action/Data/ComponentWork.asm"
                ent
                assert $ == #3B27
                disp #9B27
                include "../Action/Data/WideVectors.asm"
                ent
                assert $ == #3B6F
                disp #9B6F
                include "../Action/Data/StarPosition24.asm"
                ent
                assert $ == #3B78
                disp #9B78
                include "../Action/Data/WorkVector24.asm"
                ent
                assert $ == #3B81
                disp #9B81
                include "../Action/Data/GlyphIndicatorState.asm"
                ent
                assert $ == #3B8D
                ; документация [физические входные состояния](../../Docs/ActionInputContextData.md)
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionRenderHeaderPhysicalData.md)
                disp #9B8D
                include "../Action/Data/RenderHeader.asm"
                ent
                assert $ == #3B8F
                ; документация [таблицы и сохранённые промежутки](../../Docs/MapDistanceAndRenderState.md)
                disp #9B8F
                include "../Action/Data/RenderInputSnapshot.asm"
                ent
                assert $ == #3B95
                disp #9B95
                include "../Action/Data/FlightControls.asm"
                ent
                assert $ == #3B98
                disp #9B98
                include "../Action/Data/ArchivedEyeState.asm"
                ent
                assert $ == #3BA1
                disp #9BA1
                include "../Action/Data/RenderQueueCursor.asm"
                ent
                assert $ == #3BA3
                disp #9BA3
                include "../Action/Data/ClipOutputState.asm"
                ent
                assert $ == #3BA4
                disp #9BA4
                include "../Action/Data/ParameterSet.asm"
                ent
                assert $ == #3BB3
                disp #9BB3
                include "../Action/Data/ArchivedSpawnChances.asm"
                ent
                assert $ == #3BBD
                disp #9BBD
                include "../Action/Data/FlightCounter.asm"
                ent
                assert $ == #3BC1
                disp #9BC1
                include "../Action/Data/ParameterSeeds.asm"
                ent
                assert $ == #3BC6
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionLocalContextPhysicalData.md)
                disp #9BC6
                include "../Action/Data/OtherContext.asm"
                ent
                assert $ == #3BCA
                disp #9BCA
                include "../Action/Data/ContextIndex.asm"
                ent
                ; документация [перенос индексов](../../Docs/ActionTransferredPlayerFields.md)
                assert $ == #3BCB
                disp #9BCB
                include "../Action/Data/PlayerIndices.asm"
                ent
                assert $ == #3BCD
                disp #9BCD
                include "../Action/Data/FlightStatus.asm"
                ent
                assert $ == #3BCE
                disp #9BCE
                include "../Action/Data/RankScore.asm"
                ent
                ; документация [перенос суммы](../../Docs/ActionTransferredPlayerFields.md)
                assert $ == #3BD0
                disp #9BD0
                include "../Action/Data/PlayerMoney.asm"
                ent
                assert $ == #3BD2
                disp #9BD2
                include "../Action/Data/FlightTonnage.asm"
                ent
                assert $ == #3BD4
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionOwnedCargoPhysicalData.md)
                disp #9BD4
                include "../Action/Data/OwnedCargoRows.asm"
                ent
                assert $ == #3C10
                disp #9C10
                include "../Action/Data/PreferredByteState.asm"
                ent
                assert $ == #3C12
                disp #9C12
                include "../Action/Data/MissileStock.asm"
                ent
                assert $ == #3C14
                disp #9C14
                include "../Action/Data/ShipEquipment.asm"
                ent
                assert $ == #3C32
                disp #9C32
                include "../Action/Data/SkimmerEquipment.asm"
                ent
                assert $ == #3C41
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionNewsOrdersAndJumpCost.md)
                disp #9C41
                include "../Action/Data/NewsState.asm"
                ent
                assert $ == #3C48
                disp #9C48
                include "../Action/Data/DeliveryOrders.asm"
                ent
                assert $ == #3C88
                ; документация [таблицы и сохранённые промежутки](../../Docs/MapDistanceAndRenderState.md)
                disp #9C88
                include "../Action/Data/TransitionCounter.asm"
                ent
                assert $ == #3C89
                ; документация [раскладка SPEED и DALNO](../../Docs/ActionArchivedBodyContext.md)
                ; второй байт архивной пары SPEED, при вылете LDIR заменяет #64 байтом станции #9907 через #40CC
                ; [возврат в станцию](../../Docs/SavedStateLayout.md#ненулевые-байты-при-гиперпереходе-и-стыковке), самостоятельная роль в полёте неизвестна
                incbin "../Action/Resources/InitialArchivedSkimmerSpeed.bin"
                assert $ == #3C8A
                disp #9C8A
                include "../Action/Data/HyperJumpCost.asm"
                ent
                assert $ == #3C8B
                disp #9C8B
                include "../Action/Data/ContextMapAndOptions.asm"
                ent
                assert $ == #3D4C
                disp #9D4C
                include "../Action/Data/KeyScanInputs.asm"
                ; [повторное нажатие S и перекрытое слово](../../Docs/ActionKeyDispatchPrefix.md#строки-и-маски-клавиатуры)
                ; индекс последней пары совпадает с номером слова, составленного из RET и RET NZ
                assert ActionKeyScanInputs.Index1A - ActionKeyScanInputs.Index00 == (ActionKeyScanConst.ScanStart - 2) * FKeyScanInput
                assert ActionKeyHandlerPointers.Index00 + (ActionKeyScanConst.ScanStart - 2) * FKeyHandlerPointer == Action.IgnoreKey.Entry
                assert ActionKeyHandlerPointers.Index19.Target + FKeyHandlerPointer == Action.IgnoreKey.Entry
                assert Action.IgnoreKey.Entry + 1 == Action.RequestMissile0.Entry
                assert Action.ClipInsideToTopLeft.Entry == #C0C9
                ent
                assert $ == #3D82
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionContextTail.md)
                disp #9D82
                include "../Action/Data/ContextControlPairs.asm"
                ent
                assert $ == #3DA0
                ; исходные 29 байтов назначения после последних станционных настроек
                incbin "../Action/Resources/InitialTransferredContextTail.bin"
                assert $ == #3DBD
                ; остаток нулевого выравнивания ADRXX00 перед страницей указателей OBJECT3D
                incbin "../Action/Resources/ObjectTablePageAlignment.bin"
                assert $ == #3E00
                disp #9E00
                include "../Action/Data/ObjectPointers.asm"
                ent
                assert $ == #3F00
                disp #9F00
                include "../Action/Data/TailModelPointers.asm"
                ent
                assert $ == #3F1C
                ; документация [исходное содержимое буфера объекта](../../Docs/ActionObjectStreamStorage.md)
                ; исходные 238 байтов назначения CopyObjectData, подтверждённых всеми исходными чётными указателями
                incbin "../Action/Resources/InitialObjectStreamBuffer.bin"
                assert $ == #400A
                ; исходный хвост назначения, проверены нечётный индекс #57 и дополнительный пакет #E859
                incbin "../Action/Resources/InitialObjectStreamExtendedTail.bin"
                assert $ == #4017
                ; последние пять исходных байтов резерва OBJBUF
                ; документация [границы OBJBUF](../../Docs/ActionObjectStreamStorage.md)
                incbin "../Action/Resources/ObjectStreamBufferTail.bin"
                assert $ == #401C
                disp #A01C
                include "../Action/Data/CandidateList.asm"
                ent
                assert $ == #4027
                ; заполнение ADRXX00 после CARGS перед массивом CARSB
                ; документация [границы списка](../../Docs/ActionCandidateList.md)
                incbin "../Action/Resources/ObjectRecordsAlignment.bin"
                assert $ == #4100
                disp #A100
                include "../Action/Data/ObjectRecords.asm"
                ent
                ; -----------------------------------------
                ; проверка наложения векторов 125 и 126 на первую запись при изменённом счётчике
                ; [вызов обработчика ракеты для станции](../../Docs/ActionObjectStateDispatch.md#от-поворота-до-освобождения-станции)
                ; [переход через остаток банка 4](../../Docs/ActionRecordScale.md#переход-через-остаток-банка-4)
                ; обход 128 векторов одновременно изменяет оба края страницы указателей и индекс в первой записи
                assert ActionWideVectors.Vector00 + 60 * FActionWideVector + FActionWideVector.Component2 + FActionWideComponent.Byte1 == ActionObjectPointers.Offset00.Target
                assert ActionWideVectors.Vector00 + 82 * FActionWideVector + FActionWideVector.Component0 + FActionWideComponent.Byte0 == ActionObjectPointers.OffsetFE.Target + 1
                assert ActionWideVectors.Vector00 + 125 * FActionWideVector + FActionWideVector.Component0 + FActionWideComponent.Byte3 == ActionObjectRecords.Record00.ModelOffset
                assert ActionWideVectors.Vector00 + 125 * FActionWideVector + FActionWideVector.Component1 + FActionWideComponent.Byte3 == ActionObjectRecords.Record00.StateCode
                assert ActionWideVectors.Vector00 + 125 * FActionWideVector + FActionWideVector.Component2 + FActionWideComponent.Byte0 == ActionObjectRecords.Record00.LinkedIndex
                assert ActionWideVectors.Vector00 + 125 * FActionWideVector + FActionWideVector.Component2 + FActionWideComponent.Byte1 == ActionObjectRecords.Record00.LinkFlags
                assert ActionWideVectors.Vector00 + 126 * FActionWideVector + FActionWideVector.Component0 + FActionWideComponent.Byte0 == ActionObjectRecords.Record00.Phase2OrTarget
                assert ActionWideVectors.Vector00 + 126 * FActionWideVector + FActionWideVector.Component0 + FActionWideComponent.Byte2 == ActionObjectRecords.Record00.Unknown11
                assert ActionWideVectors.Vector00 + 126 * FActionWideVector + FActionWideVector.Component0 + FActionWideComponent.Byte3 == ActionObjectRecords.Record00.ClassCode
                assert ActionWideVectors.Vector00 + 126 * FActionWideVector + FActionWideVector.Component2 + FActionWideComponent.Byte1 == ActionObjectRecords.Record00.ReuseByte
                ; -----------------------------------------
                assert $ == #4780
                ; документация [раскладка панели PLAYER](../../Docs/ActionPanelPhysicalData.md)
                ; документация [поля и прямые записи в префикс](../../Docs/InterfaceEventAndSpecialRecord.md#прямые-записи-в-префикс-player)
                disp #A780
                include "../Action/Data/SpecialRecordPrefix.asm"
                ; -----------------------------------------
                ; проверка шага 25 обычных записей, ограничителя и начала PLAYER
                ; [оба способа адресации через L](../../Docs/ActionObjectRecords.md#почему-шаг-записи-равен-64)
                assert ActionObjectRecords.Record18 + FActionRecord == ActionObjectRecords.EndMarker
                assert ActionObjectRecords.EndMarker + FActionRecord == ActionSpecialRecord.Value
                assert ActionObjectRecords.Record00 + ActionRecordIndexConst.PlayerIndex * FActionRecord == ActionSpecialRecord.Value
                ; проверка перехода от ClassCode к PickupKind и обратно к количеству без изменения H
                assert FActionRecord.PickupKind < FActionRecord
                assert FActionRecord.StateCode == #0A
                assert ActionObjectRecords.Record03.PickupKind == #A1E3
                assert ActionObjectRecords.Record04.StateCode == #A20A
                ; -----------------------------------------
                ent
                assert $ == #478C
                disp #A78C
                include "../Action/Data/PanelEvents.asm"
                ent
                assert $ == #478D
                ; документация [слово после ACTION](../../Docs/ActionPanelPhysicalData.md#архивное-объявление-player)
                disp #A78D
                include "../Action/Data/PlayerPanelWord.asm"
                ent
                assert $ == #478F
                disp #A78F
                include "../Action/Data/PanelSignedWord.asm"
                ent
                assert $ == #4791
                ; документация [байты перед SHILD](../../Docs/ActionPanelPhysicalData.md#архивное-объявление-player)
                disp #A791
                include "../Action/Data/PlayerPanelType.asm"
                ent
                assert $ == #4794
                disp #A794
                include "../Action/Data/PanelFirstLevel.asm"
                ent
                assert $ == #4795
                disp #A795
                include "../Action/Data/VisualEffects.asm"
                ent
                assert $ == #482D
                disp #A82D
                include "../Action/StartFlight.asm"                             ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #4859
                disp #A859
                include "../Action/MainLoop.asm"                                ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #485E
                disp #A85E
                include "../Action/UpdateFrame.asm"
                ent
                assert $ == #4ACC
                disp #AACC
                include "../Action/ReadObjectHeaderWord.asm"
                ent
                assert $ == #4AE2
                disp #AAE2
                include "../Action/CopyObjectData.asm"
                ent
                assert $ == #4B1B
                disp #AB1B
                include "../Action/SelectMemoryPage.asm"
                ent
                assert $ == #4B23
                disp #AB23
                include "../Action/UnpackResource.asm"
                ent
                assert $ == #4C38
                disp #AC38
                include "../Action/ReadWordFromIX.asm"
                ent
                assert $ == #4C44
                disp #AC44
                include "../Action/ActivateParameterSet.asm"
                ent
                assert $ == #4C5D
                disp #AC5D
                include "../Action/ApplyParameterSet.asm"
                ent
                assert $ == #4CAB
                disp #ACAB
                include "../Action/QueueDiagnosticCounters.asm"
                ent
                assert $ == #4CD6
                disp #ACD6
                include "../Action/Data/DiagnosticMessages.asm"
                ent
                assert $ == #4CEA
                disp #ACEA
                include "../Action/TransformVectorTransposed.asm"
                ent
                assert $ == #4D1D
                disp #AD1D
                include "../Action/SwapCodePatchWords.asm"
                ent
                assert $ == #4D48
                disp #AD48
                include "../Action/SqrtWordBank1.asm"
                ent
                assert $ == #4D5A
                disp #AD5A
                include "../Action/EncodeHalfCoordinateDeltas.asm"
                ent
                assert $ == #4DB7
                disp #ADB7
                include "../Action/RotateBankedBasis.asm"
                ent
                assert $ == #4DC5
                disp #ADC5
                include "../Action/ProjectOverlayCoordinates.asm"
                ent
                assert $ == #4E15
                disp #AE15
                include "../Action/EncodeComponentDeltas.asm"                   ; (0) жёсткий порядок, последовательное исполнение AE15 затем AE24
                ent
                assert $ == #4E24
                disp #AE24
                include "../Action/EncodeSignedRatio.asm"                       ; (1) жёсткий порядок, последовательное исполнение AE15 затем AE24
                ent
                assert $ == #4E73
                disp #AE73
                include "../Action/DivideScaledLogarithmic.asm"
                include "../Action/ComputePatchedVector.asm"
                ent
                assert $ == #4FF5
                disp #AFF5
                include "../Action/NegateOuterBasisRows.asm"
                ent
                assert $ == #5044
                disp #B044
                include "../Action/BuildObjectOffsetCoefficients.asm"
                ent
                assert $ == #50E9
                disp #B0E9
                include "../Action/SqrtWordCached.asm"
                ent
                assert $ == #516F
                ; документация [фрагмент заметок о данных](../../Docs/ActionEmbeddedNotes.md)
                ; фрагмент токенизированной редакции 3DTABS.a, потребитель в игре не установлен
                ; документация [формат и происхождение](../../Docs/ActionEmbeddedNotes.md)
                incbin "../Resources/17_ACTION/EmbeddedAuthorNotes.bin"
                assert $ == #6000
                disp #C000
                include "../Action/ClipPolygon.asm"
                ent
                assert $ == #6071
                disp #C071
                include "../Action/ContinueClipPolygon.asm"                     ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #607A
                disp #C07A
                include "../Action/ReturnClipCase.asm"                          ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #607B
                disp #C07B
                include "../Action/ClipInsideToBottomRight.asm"                 ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #608A
                disp #C08A
                include "../Action/ClipRightToBottomRight.asm"                  ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #6095
                disp #C095
                include "../Action/ClipInsideToBottomLeft.asm"                  ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #60A4
                disp #C0A4
                include "../Action/ClipBottomToBottomLeft.asm"                  ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #60AF
                disp #C0AF
                include "../Action/ClipInsideToTopRight.asm"                    ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #60BE
                disp #C0BE
                include "../Action/ClipTopToTopRight.asm"                       ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #60C9
                disp #C0C9
                include "../Action/ClipInsideToTopLeft.asm"                     ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #60D8
                disp #C0D8
                include "../Action/ClipLeftToTopLeft.asm"                       ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #60E3
                disp #C0E3
                include "../Action/ClipRightToInside.asm"
                ent
                assert $ == #60E9
                disp #C0E9
                include "../Action/ClipRightToLeft.asm"
                ent
                assert $ == #60EF
                disp #C0EF
                include "../Action/ClipRightToBottom.asm"
                ent
                assert $ == #6101
                disp #C101
                include "../Action/ClipRightToBottomLeft.asm"
                ent
                assert $ == #6119
                disp #C119
                include "../Action/ClipRightToTop.asm"
                ent
                assert $ == #612B
                disp #C12B
                include "../Action/ClipRightToTopRight.asm"
                ent
                assert $ == #6132
                disp #C132
                include "../Action/ClipRightToTopLeft.asm"
                ent
                assert $ == #6144
                disp #C144
                include "../Action/ClipLeftToInside.asm"
                ent
                assert $ == #614A
                disp #C14A
                include "../Action/ClipLeftToRight.asm"
                ent
                assert $ == #6150
                disp #C150
                include "../Action/ClipLeftToBottom.asm"
                ent
                assert $ == #6162
                disp #C162
                include "../Action/ClipLeftToBottomRight.asm"
                ent
                assert $ == #6174
                disp #C174
                include "../Action/ClipLeftToBottomLeft.asm"
                ent
                assert $ == #617B
                disp #C17B
                include "../Action/ClipLeftToTop.asm"
                ent
                assert $ == #618D
                disp #C18D
                include "../Action/ClipLeftToTopRight.asm"
                ent
                assert $ == #61A5
                disp #C1A5
                include "../Action/ClipBottomToInside.asm"
                ent
                assert $ == #61AB
                disp #C1AB
                include "../Action/ClipBottomToRight.asm"
                ent
                assert $ == #61BD
                disp #C1BD
                include "../Action/ClipBottomToLeft.asm"
                ent
                assert $ == #61CF
                disp #C1CF
                include "../Action/ClipBottomToBottomRight.asm"
                ent
                assert $ == #61D6
                disp #C1D6
                include "../Action/ClipBottomToTop.asm"
                ent
                assert $ == #61DC
                disp #C1DC
                include "../Action/ClipBottomToTopRight.asm"
                ent
                assert $ == #61F1
                disp #C1F1
                include "../Action/ClipBottomToTopLeft.asm"
                ent
                assert $ == #620C
                disp #C20C
                include "../Action/ClipBottomRightToInside.asm"
                ent
                assert $ == #6228
                disp #C228
                include "../Action/ClipBottomRightToRight.asm"
                ent
                assert $ == #622F
                disp #C22F
                include "../Action/ClipBottomRightToLeft.asm"
                ent
                assert $ == #624E
                disp #C24E
                include "../Action/ClipBottomRightToBottom.asm"
                ent
                assert $ == #6259
                disp #C259
                include "../Action/ClipBottomRightToBottomLeft.asm"
                ent
                assert $ == #625F
                disp #C25F
                include "../Action/ClipBottomRightToTop.asm"
                ent
                assert $ == #6274
                disp #C274
                include "../Action/ClipBottomRightToTopLeft.asm"
                ent
                assert $ == #628D
                disp #C28D
                include "../Action/ClipBottomLeftToInside.asm"
                ent
                assert $ == #62A9
                disp #C2A9
                include "../Action/ClipBottomLeftToRight.asm"
                ent
                assert $ == #62BE
                disp #C2BE
                include "../Action/ClipBottomLeftToLeft.asm"
                ent
                assert $ == #62C9
                disp #C2C9
                include "../Action/ClipBottomLeftToBottom.asm"
                ent
                assert $ == #62D0
                disp #C2D0
                include "../Action/ClipBottomLeftToTop.asm"
                ent
                assert $ == #62EF
                disp #C2EF
                include "../Action/ClipBottomLeftToTopRight.asm"
                ent
                assert $ == #6308
                disp #C308
                include "../Action/ClipBottomLeftToTopLeft.asm"
                ent
                assert $ == #630E
                disp #C30E
                include "../Action/ClipTopToInside.asm"
                ent
                assert $ == #6314
                disp #C314
                include "../Action/ClipTopToRight.asm"
                ent
                assert $ == #6326
                disp #C326
                include "../Action/ClipTopToLeft.asm"
                ent
                assert $ == #6338
                disp #C338
                include "../Action/ClipTopToBottom.asm"
                ent
                assert $ == #633E
                disp #C33E
                include "../Action/ClipTopToBottomRight.asm"
                ent
                assert $ == #6359
                disp #C359
                include "../Action/ClipTopToBottomLeft.asm"
                ent
                assert $ == #636E
                disp #C36E
                include "../Action/ClipTopToTopLeft.asm"
                ent
                assert $ == #6375
                disp #C375
                include "../Action/ClipTopRightToInside.asm"
                ent
                assert $ == #6391
                disp #C391
                include "../Action/ClipTopRightToRight.asm"
                ent
                assert $ == #639C
                disp #C39C
                include "../Action/ClipTopRightToLeft.asm"
                ent
                assert $ == #63B1
                disp #C3B1
                include "../Action/ClipTopRightToBottom.asm"
                ent
                assert $ == #63D0
                disp #C3D0
                include "../Action/ClipTopRightToBottomRight.asm"
                ent
                assert $ == #63D6
                disp #C3D6
                include "../Action/ClipTopRightToBottomLeft.asm"
                ent
                assert $ == #63EF
                disp #C3EF
                include "../Action/ClipTopRightToTop.asm"
                ent
                assert $ == #63F6
                disp #C3F6
                include "../Action/ClipTopLeftToInside.asm"
                ent
                assert $ == #6412
                disp #C412
                include "../Action/ClipTopLeftToRight.asm"
                ent
                assert $ == #6431
                disp #C431
                include "../Action/ClipTopLeftToLeft.asm"
                ent
                assert $ == #6438
                disp #C438
                include "../Action/ClipTopLeftToBottom.asm"
                ent
                assert $ == #644D
                disp #C44D
                include "../Action/ClipTopLeftToBottomRight.asm"
                ent
                assert $ == #6466
                disp #C466
                include "../Action/ClipTopLeftToTop.asm"
                ent
                assert $ == #6471
                disp #C471
                include "../Action/ClipTopLeftToTopRight.asm"
                ent
                assert $ == #6477
                disp #C477
                include "../Action/ComputeTopClipProduct.asm"
                ent
                assert $ == #6496
                disp #C496
                include "../Action/ComputeBottomClipProduct.asm"
                ent
                assert $ == #64B5
                disp #C4B5
                include "../Action/ComputeLeftClipProduct.asm"
                ent
                assert $ == #64D4
                disp #C4D4
                include "../Action/ComputeRightClipProduct.asm"
                ent
                assert $ == #64F3
                disp #C4F3
                include "../Action/ClipInsideToTop.asm"                         ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #64F6
                disp #C4F6
                include "../Action/AppendTopClipIntersection.asm"               ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #653D
                disp #C53D
                include "../Action/ClipInsideToBottom.asm"                      ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #6540
                disp #C540
                include "../Action/AppendBottomClipIntersection.asm"            ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #6588
                disp #C588
                include "../Action/ClipInsideToLeft.asm"                        ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #658B
                disp #C58B
                include "../Action/AppendLeftClipIntersection.asm"              ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #65E4
                disp #C5E4
                include "../Action/ClipInsideToRight.asm"                       ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #65E7
                disp #C5E7
                include "../Action/AppendRightClipIntersection.asm"             ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #6641
                disp #C641
                include "../Action/AppendTopLeftClipCorner.asm"
                ent
                assert $ == #664C
                disp #C64C
                include "../Action/AppendTopRightClipCorner.asm"
                ent
                assert $ == #6657
                disp #C657
                include "../Action/AppendBottomLeftClipCorner.asm"
                ent
                assert $ == #6662
                disp #C662
                include "../Action/AppendBottomRightClipCorner.asm"
                ent
                assert $ == #666D
                disp #C66D
                include "../Action/CompareTopLeftProducts.asm"
                ent
                assert $ == #6681
                disp #C681
                include "../Action/CompareTopRightProducts.asm"
                ent
                assert $ == #6695
                disp #C695
                include "../Action/CompareBottomLeftProducts.asm"
                ent
                assert $ == #66A9
                disp #C6A9
                include "../Action/CompareBottomRightProducts.asm"
                ent
                assert $ == #66BD
                disp #C6BD
                include "../Action/ComputeSecondAxisDelta.asm"
                ent
                assert $ == #66C8
                disp #C6C8
                include "../Action/ComputeFirstAxisDelta.asm"
                ent
                assert $ == #66D3
                disp #C6D3
                include "../Action/AppendSecondClipPoint.asm"
                ent
                assert $ == #66EA
                disp #C6EA
                include "../Action/ExitClipContour.asm"
                ent
                assert $ == #66F4
                disp #C6F4
                include "../Action/MultiplySigned16.asm"
                ent
                assert $ == #688C
                disp #C88C
                include "../Action/DivideSigned32To16.asm"
                ent
                assert $ == #6941
                disp #C941
                include "../Action/ClipSingleEdge.asm"
                ent
                assert $ == #699B
                disp #C99B
                include "../Action/BuildRenderCoefficients.asm"
                ent
                assert $ == #6B23
                disp #CB23
                include "../Action/ComposeRenderMatrix.asm"
                ent
                assert $ == #6EE3
                ; выравнивание ADRXX00 перед младшей страницей L95
                incbin "../Action/Resources/ClipDispatchAlignment.bin"
                assert $ == #6F00
                ; документация [префикс таблицы и два рабочих байта](../../Docs/ClipDispatchPrefixData.md)
                disp #CF00
                include "../Action/Data/ClipDispatchPrefix.asm"
                ent
                assert $ == #6F08
                disp #CF08
                include "../Action/Data/ClipTargetLowAlias.asm"
                ent
                assert $ == #6F0B
                disp #CF0B
                include "../Action/Data/ClipFirstPoint.asm"
                ent
                assert $ == #6F10
                ; соседние байты таблицы, поэлементная разметка ещё не оформлена
                ; документация [таблицы и сохранённые промежутки](../../Docs/ClipTargetLowPhysicalData.md)
                disp #CF10
                include "../Action/Data/ClipTargetLowRow1.asm"
                ent
                assert $ == #6F1B
                disp #CF1B
                include "../Action/Data/ClipSecondPoint.asm"
                ent
                assert $ == #6F20
                ; соседние байты таблицы, поэлементная разметка ещё не оформлена
                ; документация [таблицы и сохранённые промежутки](../../Docs/ClipTargetLowPhysicalData.md)
                disp #CF20
                include "../Action/Data/ClipTargetLowRow2.asm"
                ent
                assert $ == #6F2B
                disp #CF2B
                include "../Action/Data/ClipProducts.asm"
                ent
                assert $ == #6F3B
                ; документация [таблицы и сохранённые промежутки](../../Docs/PolygonFillPhysicalData.md)
                ; документация [таблицы и сохранённые промежутки](../../Docs/ClipTargetLowPhysicalData.md)
                disp #CF3B
                include "../Action/Data/ClipTargetLowTail3.asm"
                ent
                assert $ == #6F40
                disp #CF40
                include "../Action/Data/ClipTargetLowRows4F.asm"
                ent
                assert $ == #7000
                disp #D000
                include "../Action/Data/ClipTargetHigh.asm"
                ent
                assert $ == #7100
                disp #D100
                include "../Action/Data/PolygonPatterns.asm"
                ent
                assert $ == #710A
                disp #D10A
                include "../Action/ClearWorkBuffer.asm"
                ent
                assert $ == #712C
                disp #D12C
                include "../Action/MultiplySignedScaled.asm"
                ent
                assert $ == #7194
                ; переход к смещению C0 внутри страницы перед записью пролёта
                ; документация [авторское выравнивание 3DPART](../../Docs/ThreeDOverlayMirror.md)
                incbin "../Action/Resources/PolygonRowsAlignment.bin"
                assert $ == #71C0
                disp #D1C0
                include "../Action/PolygonFillRows.asm"
                ent
                assert $ == #7268
                disp #D268
                include "../Action/SelectPolygonRightEdge.asm"
                ent
                assert $ == #726B
                disp #D26B
                include "../Action/WrapPolygonLeftEdge.asm"
                ent
                assert $ == #7272
                disp #D272
                include "../Action/UpdatePolygonLeftEdge.asm"
                ent
                assert $ == #73A8
                disp #D3A8
                include "../Action/WrapPolygonRightEdge.asm"
                ent
                assert $ == #73AD
                disp #D3AD
                include "../Action/UpdatePolygonRightEdge.asm"                  ; (0) жёсткий порядок, отрицательный длинный путь продолжается в (1)
                ent
                assert $ == #74C1
                disp #D4C1
                include "../Action/SelectPolygonRowLimit.asm"                   ; (1) жёсткий порядок, общий хвост после (0)
                ent
                assert $ == #74F5
                disp #D4F5
                include "../Action/SetShortNegativeRightStep.asm"
                ent
                assert $ == #7503
                disp #D503
                include "../Action/WrapPolygonLeftTop.asm"
                ent
                assert $ == #750A
                disp #D50A
                include "../Action/WrapPolygonRightTop.asm"
                ent
                assert $ == #750F
                disp #D50F
                include "../Action/ReturnPolygonFill.asm"
                ent
                assert $ == #7511
                disp #D511
                include "../Action/PreparePolygonFill.asm"
                ent
                assert $ == #75C9
                disp #D5C9
                include "../Action/TransformObjectVertices.asm"
                ent
                assert $ == #75F9
                disp #D5F9
                include "../Action/PrepareRenderVertexProducts.asm"             ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #7694
                disp #D694
                include "../Action/ProjectRenderVertexGroup.asm"                ; (1) жёсткий порядок, продолжение подготовителя
                ent
                assert $ == #77A0
                disp #D7A0
                include "../Action/ProjectRenderVertex.asm"
                ent
                assert $ == #7BBD
                disp #DBBD
                include "../Action/RenderClippedRecords.asm"
                ent
                assert $ == #7D23
                disp #DD23
                include "../Action/RenderInsideRecords.asm"
                ent
                assert $ == #7DD1
                disp #DDD1
                include "../Action/CombineListedVertexCodes.asm"
                ent
                assert $ == #7DF0
                disp #DDF0
                include "../Action/DrawLinearLine.asm"
                ent
                assert $ == #7EF0
                disp #DEF0
                include "../Action/AbortProjectedVertexScan.asm"
                ent
                assert $ == #7EF3
                disp #DEF3
                include "../Action/ClassifyProjectedVertices.asm"
                ent
                assert $ == #7FB6
                disp #DFB6
                include "../Action/CheckFaceOrientation.asm"
                ent
                assert $ == #8009
                ; заполнение до 16-байтовой границы масок MASKS
                incbin "../Action/Resources/LineMasksAlignment.bin"
                assert $ == #8010
                disp #E010
                include "../Action/Data/LineMasks.asm"
                ent
                assert $ == #8020
                disp #E020
                include "../Action/RenderSceneFrame.asm"                        ; (0) жёсткий порядок продолжения E020
                ent
                assert $ == #81B9
                disp #E1B9
                include "../Action/PrepareProjectionScale.asm"                  ; (1) жёсткий порядок продолжения E020
                ent
                assert $ == #81D1
                disp #E1D1
                include "../Action/CheckCloseRecordBounds.asm"                  ; (2) жёсткий порядок продолжения E020
                ent
                assert $ == #8213
                disp #E213
                include "../Action/ClipProjectionBounds.asm"                    ; (3) жёсткий порядок продолжения E020
                ent
                assert $ == #8299
                disp #E299
                include "../Action/PrepareProjectedBounds.asm"                  ; (4) жёсткий порядок продолжения E020
                ent
                assert $ == #830F
                disp #E30F
                include "../Action/CaptureProjectedRecord.asm"                  ; (5) жёсткий порядок продолжения E020
                ent
                assert $ == #836A
                disp #E36A
                include "../Action/FollowProjectedTarget.asm"                   ; (6) жёсткий порядок продолжения E020
                ent
                assert $ == #840F
                disp #E40F
                include "../Action/InsertRenderQueue.asm"                       ; (7) жёсткий порядок продолжения E020
                ent
                assert $ == #84A6
                disp #E4A6
                include "../Action/ReadRenderQueue.asm"                         ; (0) жёсткий порядок чтения очереди
                ent
                assert $ == #84DB
                disp #E4DB
                include "../Action/RenderQueuedObject.asm"                      ; (1) жёсткий порядок чтения очереди
                ent
                assert $ == #84FF
                disp #E4FF
                include "../Action/SelectRenderQueueNode.asm"                   ; (2) жёсткий порядок чтения очереди
                ent
                assert $ == #8506
                disp #E506
                include "../Action/DispatchCloseRecord.asm"
                ent
                assert $ == #851F
                disp #E51F
                include "../Action/CheckCloseRecordComponents.asm"              ; (0) жёсткий порядок дополнительного входа E51F
                ent
                assert $ == #854A
                disp #E54A
                include "../Action/ReverseCloseRecordState.asm"                 ; (1) жёсткий порядок дополнительного входа E51F
                ent
                assert $ == #855C
                disp #E55C
                include "../Action/PrepareRecordScale.asm"
                ; для повторных входов смещение отсчитывается от следующего за JR байта
                ; проверка относительной ветви внутри BIT и возврата через смещение на саму команду JR
                assert ActionRecordScaleConst.ReuseBranch + 2 + #66 == ActionRecordScaleConst.RotateAgain
                assert $ - #7E == ActionRecordScaleConst.ReuseBranch
                assert $ - #57 == ActionRecordScaleConst.EnterRomCall
                assert $ + #27 == ActionRecordScaleConst.ReturnDirect
                assert $ + #73 == ActionRecordScaleConst.JumpByScale
                assert $ - #13 == ActionRecordScaleConst.ReloadLoop
                assert $ - #0E == ActionRecordScaleConst.ReadAgain
                assert $ - #0D == ActionRecordScaleConst.KeepShift
                assert $ - #09 == ActionRecordScaleConst.SubtractZero
                assert $ - #07 == ActionRecordScaleConst.SkipReturn
                assert $ - #02 == Action.PrepareRecordScale.DispatchScale
                ent
                assert $ == #859F
                disp #E59F
                include "../Action/DoubleRecordScale.asm"                       ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #85A0
                disp #E5A0
                include "../Action/UpdateRecordComponents.asm"                  ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #8655
                disp #E655
                include "../Action/FinishRecordWarning.asm"                     ; (2) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #8658
                disp #E658
                include "../Action/RejectRecordUpdate.asm"                      ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #865F
                disp #E65F
                include "../Action/ReleaseStationPartsOrRestoreOffsets.asm"     ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #8685
                disp #E685
                include "../Action/RestoreHalvedOffsets.asm"
                ent
                assert $ == #869E
                disp #E69E
                include "../Action/SelectRecordByIndex.asm"
                ent
                assert $ == #86A7
                disp #E6A7
                include "../Action/RecordIndexToAddress.asm"
                ent
                assert $ == #86B5
                disp #E6B5
                include "../Action/RecordIXToIndex.asm"
                ent
                assert $ == #86BE
                disp #E6BE
                include "../Action/RecordIYToIndex.asm"
                ent
                assert $ == #86C7
                disp #E6C7
                include "../Action/RecordAddressToIndex.asm"
                ent
                assert $ == #86D1
                disp #E6D1
                include "../Action/NextActiveRecord.asm"
                ent
                assert $ == #86E2
                disp #E6E2
                include "../Action/FindFilteredRecordOrPlayer.asm"
                ent
                assert $ == #870D
                disp #E70D
                include "../Action/FindRecordExcept6And7.asm"
                ent
                assert $ == #8729
                disp #E729
                include "../Action/FindRecordClass6Or7.asm"
                ent
                assert $ == #8745
                disp #E745
                include "../Action/FindRecordClass5Or14.asm"
                ent
                assert $ == #8761
                disp #E761
                include "../Action/PrepareLinkedRecordContext.asm"
                ent
                assert $ == #8794
                disp #E794
                include "../Action/LoadLinkedRecordVectors.asm"
                ent
                assert $ == #8804
                disp #E804
                include "../Action/CheckAndToggleLinkedOverlay.asm"
                ent
                assert $ == #8863
                disp #E863
                include "../Action/SpawnClass9ForClass8.asm"                    ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #886B
                disp #E86B
                include "../Action/SpawnLinkedClass9Records.asm"                ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #891E
                disp #E91E
                include "../Action/CheckLinkedTargetTransition.asm"
                ent
                assert $ == #8935
                disp #E935
                include "../Action/CheckObjectPhaseTransition.asm"
                ent
                assert $ == #897C
                disp #E97C
                include "../Action/SelectClass8ForRecord.asm"
                ent
                assert $ == #898D
                disp #E98D
                include "../Action/FindRecordByCode.asm"
                ent
                assert $ == #89A1
                disp #E9A1
                include "../Action/FindReusableRecord.asm"
                ent
                assert $ == #89C2
                disp #E9C2
                include "../Action/FindNearestListedRecord.asm"
                ent
                assert $ == #8A00
                disp #EA00
                include "../Action/CheckCandidateListClass.asm"
                ent
                assert $ == #8A15
                disp #EA15
                include "../Action/CheckCandidateListReady.asm"
                ent
                assert $ == #8A29
                disp #EA29
                include "../Action/PrepareLargeEffect.asm"                      ; (0) жёсткий порядок продолжения EA29
                ent
                assert $ == #8A3D
                disp #EA3D
                include "../Action/AllocateLargeEffect.asm"                     ; (1) жёсткий порядок продолжения EA29
                ent
                assert $ == #8AE9
                disp #EAE9
                include "../Action/MaxRecordDeltaHigh.asm"
                ent
                assert $ == #8B41
                disp #EB41
                include "../Action/ToggleTargetOverlay.asm"
                ent
                assert $ == #8B6E
                disp #EB6E
                include "../Action/Data/OverlayLine.asm"
                ent
                assert $ == #8B72
                disp #EB72
                include "../Action/NextRandomWord0.asm"
                ent
                assert $ == #8B79
                disp #EB79
                include "../Action/NextRandomWord3.asm"
                ent
                assert $ == #8B80
                disp #EB80
                include "../Action/NextRandomWord4.asm"
                ent
                assert $ == #8B87
                disp #EB87
                include "../Action/NextRandomWord1.asm"
                ent
                assert $ == #8B8E
                disp #EB8E
                include "../Action/NextRandomWord5.asm"
                ent
                assert $ == #8B95
                disp #EB95
                include "../Action/NextRandomWord6.asm"
                ent
                assert $ == #8B9C
                disp #EB9C
                include "../Action/NextRandomWord7.asm"
                ent
                assert $ == #8BA3
                disp #EBA3
                include "../Action/NextRandomWord8.asm"
                ent
                assert $ == #8BAA
                disp #EBAA
                include "../Action/NextRandomWord9.asm"
                ent
                assert $ == #8BB1
                disp #EBB1
                include "../Action/NextRandomWord10.asm"
                ent
                assert $ == #8BB8
                disp #EBB8
                include "../Action/NextRandomWord2.asm"
                ent
                assert $ == #8BBF
                ; соседние исходные байты, назначение не установлено
                disp #EBBF
                include "../Action/NextRandomWord11.asm"
                ent
                assert $ == #8BC6
                disp #EBC6
                include "../Action/NextRandomWord12.asm"
                ent
                assert $ == #8BCD
                disp #EBCD
                include "../Action/NextRandomWord13.asm"
                ent
                assert $ == #8BD4
                disp #EBD4
                include "../Action/NextRandomWord14.asm"
                ent
                assert $ == #8BDB
                disp #EBDB
                include "../Action/Data/FoldRandomStream3.asm"
                ent
                assert $ == #8BDE
                disp #EBDE
                include "../Action/Data/FoldRandomStream0.asm"
                ent
                assert $ == #8BE1
                ; соседние исходные байты, назначение не установлено
                disp #EBE1
                include "../Action/Data/FoldRandomStream8.asm"
                ent
                assert $ == #8BE4
                disp #EBE4
                include "../Action/Data/FoldRandomStream9.asm"
                ent
                assert $ == #8BE7
                disp #EBE7
                include "../Action/Data/FoldRandomStream10.asm"
                ent
                assert $ == #8BEA
                disp #EBEA
                include "../Action/Data/FoldRandomStream2.asm"
                ent
                assert $ == #8BED
                ; соседние исходные байты, назначение не установлено
                disp #EBED
                include "../Action/Data/FoldRandomStream11.asm"
                ent
                assert $ == #8BF0
                disp #EBF0
                include "../Action/Data/FoldRandomStream12.asm"
                ent
                assert $ == #8BF3
                disp #EBF3
                include "../Action/Data/FoldRandomStream13.asm"
                ent
                assert $ == #8BF6
                disp #EBF6
                include "../Action/Data/FoldRandomStream14.asm"
                ent
                assert $ == #8BF9
                disp #EBF9
                include "../Action/Data/FoldRandomStream6.asm"
                ent
                assert $ == #8BFC
                disp #EBFC
                include "../Action/Data/FoldRandomStream7.asm"
                ent
                assert $ == #8BFF
                disp #EBFF
                include "../Action/Data/FoldRandomStream4.asm"
                ent
                assert $ == #8C02
                disp #EC02
                include "../Action/Data/FoldRandomStream1.asm"
                ent
                assert $ == #8C05
                ; соседние исходные байты, назначение не установлено
                disp #EC05
                include "../Action/Data/FoldRandomStream5.asm"
                ent
                assert $ == #8C08
                disp #EC08
                include "../Action/StepFoldedRandom.asm"
                ent
                assert $ == #8C54
                disp #EC54
                include "../Action/ClassifyProjectedPair.asm"
                ent
                assert $ == #8CA8
                disp #ECA8
                include "../Action/UpdateAyEffects.asm"
                ent
                assert $ == #8D8F
                disp #ED8F
                include "../Action/Data/AyStreamsFirst.asm"
                ent
                assert $ == #8DC1
                disp #EDC1
                include "../Action/Data/AyAntimissileStream.asm"
                ent
                assert $ == #8E02
                disp #EE02
                include "../Action/Data/AyCaptureStreams.asm"
                ent
                assert $ == #8E34
                disp #EE34
                include "../Action/Data/AyPairedAimStream.asm"
                ent
                assert $ == #8E4D
                disp #EE4D
                include "../Action/Data/AyStreamsLater.asm"
                ent
                assert $ == #8F50
                disp #EF50
                include "../Action/Data/ObjectStateHandlers.asm"
                ent
                assert $ == #8F7C
                disp #EF7C
                include "../Action/ReturnFromObjectState.asm"
                ent
                assert $ == #8F7D
                disp #EF7D
                include "../Action/AdvanceObjectOffsetRise.asm"
                ent
                assert $ == #8F9A
                disp #EF9A
                include "../Action/AdvanceObjectOffsetFall.asm"
                ent
                assert $ == #8FB5
                disp #EFB5
                include "../Action/AdvanceObjectPhaseWait.asm"
                ent
                assert $ == #9003
                disp #F003
                include "../Action/RefreshRecordClassAndOffsets.asm"
                ent
                assert $ == #9009
                disp #F009
                include "../Action/HandleLinkedRecordProximity.asm"
                ent
                assert $ == #903D
                disp #F03D
                include "../Action/MarkIYRecordForReuse.asm"
                ent
                assert $ == #904A
                disp #F04A
                include "../Action/HandleSelectedRecordProximity.asm"
                ent
                assert $ == #9075
                disp #F075
                include "../Action/SetClass18ObjectState.asm"
                ent
                assert $ == #907C
                disp #F07C
                include "../Action/UpdatePhaseAndNearVector.asm"
                ent
                assert $ == #9081
                disp #F081
                include "../Action/UpdateLinkedOrNearPhase.asm"                 ; (0) жёсткий порядок, продолжение после невыполненного JP C
                ent
                assert $ == #9087
                disp #F087
                include "../Action/UpdateNearVectorPhase.asm"                   ; (1) жёсткий порядок, продолжение после невыполненного JP C
                ent
                assert $ == #90BE
                disp #F0BE
                include "../Action/StepSelectedWideVector.asm"                  ; (0) жёсткий порядок, последовательное исполнение после CALL
                ent
                assert $ == #90F8
                disp #F0F8
                include "../Action/PrepareObjectOffsetTransform.asm"            ; (1) жёсткий порядок, последовательное исполнение после CALL
                ent
                assert $ == #9138
                disp #F138
                include "../Action/HandleLinkedTargetState.asm"
                ent
                assert $ == #9222
                disp #F222
                include "../Action/CheckMissileSpawnWindow.asm"
                ent
                assert $ == #924F
                disp #F24F
                include "../Action/CreateMissileAndContinueOffsets.asm"
                ent
                assert $ == #9255
                disp #F255
                include "../Action/CreateMissileFromCurrentLink.asm"
                ent
                assert $ == #9280
                disp #F280
                include "../Action/Data/ClassSpawnValues.asm"
                ent
                assert $ == #9289
                disp #F289
                include "../Action/HandleLinkedPhaseState.asm"
                ent
                assert $ == #9356
                disp #F356
                include "../Action/HandleClass18Proximity.asm"
                ent
                assert $ == #936B
                disp #F36B
                include "../Action/StepCodesTowardRecord.asm"
                ent
                assert $ == #9394
                disp #F394
                include "../Action/MarkRecordForReuse.asm"
                ent
                assert $ == #93A1
                disp #F3A1
                include "../Action/StepTimedPhasePattern.asm"
                ent
                assert $ == #93C8
                disp #F3C8
                include "../Action/StepTimedLinkedOverlay.asm"
                ent
                assert $ == #93F0
                disp #F3F0
                include "../Action/SpawnPeriodicClass3Record.asm"
                ent
                assert $ == #949C
                disp #F49C
                include "../Action/SweepClass17AndPrepareSpawn.asm"
                ent
                assert $ == #951E
                disp #F51E
                include "../Action/UpdatePreferredClass18.asm"                  ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #9527
                disp #F527
                include "../Action/CheckPreferredRandomWord.asm"                ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #9535
                disp #F535
                include "../Action/FindPreferredClass0.asm"                     ; (2) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #953F
                disp #F53F
                include "../Action/ContinuePreferredClass0.asm"                 ; (3) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #9541
                disp #F541
                include "../Action/FindPreferredClass7.asm"                     ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #954B
                disp #F54B
                include "../Action/ContinuePreferredClass7.asm"                 ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #954D
                disp #F54D
                include "../Action/FindPreferredClass5.asm"                     ; (0) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #9557
                disp #F557
                include "../Action/ApplyPreferredToClass18.asm"                 ; (1) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #9572
                disp #F572
                include "../Action/ResetRecordUpdateBases.asm"                  ; (2) жёсткий порядок, последовательное исполнение
                ent
                assert $ == #957F
                disp #F57F
                include "../Action/ApproachTargetRecordAndResolve.asm"
                ent
                assert $ == #966A
                disp #F66A
                include "../Action/StepTimedRecordDecay.asm"
                ent
                assert $ == #967F
                disp #F67F
                include "../Action/StepIdleObjectOffset.asm"
                ent
                assert $ == #968E
                disp #F68E
                include "../Action/EnterRandomClassGate.asm"
                ent
                assert $ == #9691
                disp #F691
                include "../Action/ResetIdleRecordBases.asm"
                ent
                assert $ == #969E
                disp #F69E
                include "../Action/DispatchClassOnHighRandomWord.asm"
                ent
                assert $ == #96AB
                disp #F6AB
                include "../Action/StepFastRecordPhases.asm"
                ent
                assert $ == #96BD
                disp #F6BD
                include "../Action/AcquireLinkAndApplyOffsets.asm"              ; (0) жёсткий порядок, последовательное исполнение после CALL
                ent
                assert $ == #96CD
                disp #F6CD
                include "../Action/ApplyRecordLocalOffsets.asm"                 ; (1) жёсткий порядок, последовательное исполнение после CALL
                ent
                assert $ == #96EC
                disp #F6EC
                include "../Action/StartSmallRecordEffect.asm"
                ent
                assert $ == #9729
                disp #F729
                include "../Action/UpdateObjects.asm"
                ent
                assert $ == #9792
                disp #F792
                include "../Action/CheckRecordEffectThreshold.asm"              ; (0) жёсткий порядок возврата большого эффекта
                ent
                assert $ == #97BF
                disp #F7BF
                include "../Action/ResumeAfterRecordEffect.asm"                 ; (1) жёсткий порядок возврата большого эффекта
                ent
                assert $ == #97C6
                disp #F7C6
                include "../Action/DispatchObjectState.asm"
                ent
                assert $ == #9866
                module ActionNoiseIrq
                disp #F866
                ; [привязка к словам ПЗУ](../../Docs/ActionNoiseExit.md#связь-байтов-растра-с-обращениями-пзу)
                ; исходный хвост банка 0 от #F866 до #FFFF занимает 1946 нулевых байтов
                ; [адрес из координат радара](../../Docs/ActionArchivedFileEnd.md#адрес-из-координат-радара)
                ; до слова заливки #FFDE границы промежутков задают 41 адрес обращения ROM при смещённом IY
                ; [происхождение границ](../../Docs/ActionArchivedFileEnd.md#физическая-разметка-всего-хвоста)
                ; документация [таблицы и сохранённые промежутки](../../Docs/ActionPolygonFill.md)
                ; для 12 адресов последующих промежутков проверен условный выбор регистра букв через ROM.
                ; [поля и условия чтения](../../Docs/ActionNoiseExit.md#фактическая-работа-двенадцати-операндов-rom).
                ; назначения соседних байтов не установлены
                incbin "../Resources/17_ACTION/Unclassified9866_9A21.bin"
                assert $ == NoiseRasterIY.RE2 + NoiseIrqOffset.Flags
                ; исходный байт #FA21, ROM 128K проверяет бит 4, обе ROM читают байт и ставят бит 5 при декодировании клавиши
FlagsRE2:       incbin "../Action/Resources/InitialNoiseIrqByteFA21.bin"
                assert $ == #FA22
                ; назначение соседних байтов не установлено
                incbin "../Resources/17_ACTION/Unclassified9A22_9A27.bin"
                assert $ == NoiseRasterIY.RE2 + NoiseIrqOffset.Mode
                ; исходный байт #FA27, ROM читает его через IY+7 при декодировании клавиши
ModeRE2:        incbin "../Action/Resources/InitialNoiseIrqByteFA27.bin"
                assert $ == #FA28
                ; для соседних байтов роль остаётся открытой, условие чтения флага в обычном полёте не подтверждено
                incbin "../Resources/17_ACTION/Unclassified9A28_9A60.bin", #00, #28
                assert $ == NoiseRasterIY.RE2 + NoiseIrqOffset.Caps
                assert $ == FlagsRE2 + NoiseIrqOffset.Caps - NoiseIrqOffset.Flags
                ; проверка регистра буквы по #035A, если установлен бит 3 в FlagsRE2 по #FA21
CapsRE2:        db #00                                                          ; бит 3 сброшен, при B=#FF буква переводится в нижний регистр
                incbin "../Resources/17_ACTION/Unclassified9A28_9A60.bin", #29, #0F
                assert $ == NoiseRasterIY.RE2 + NoiseIrqOffset.FramesHi
                ; исходный байт #FA60, ROM увеличивает байт при переполнении FRAMES и смещённом IY
FramesHiRE2:    incbin "../Action/Resources/InitialNoiseIrqByteFA60.bin"
                assert $ == #FA61
                ; назначения соседних байтов не установлены
                incbin "../Resources/17_ACTION/Unclassified9A61_9D01.bin"
                assert $ == NoiseRasterIY.R6A + NoiseIrqOffset.Flags
                ; исходный байт #FD01, ROM 128K проверяет бит 4, обе ROM читают байт и ставят бит 5 при декодировании клавиши
FlagsR6A:       incbin "../Action/Resources/InitialNoiseIrqByteFD01.bin"
                assert $ == #FD02
                ; назначения соседних байтов не установлены
                incbin "../Resources/17_ACTION/Unclassified9D02_9D04.bin"
                assert $ == NoiseRasterIY.R73 + NoiseIrqOffset.Flags
                ; исходный байт #FD04, ROM 128K проверяет бит 4, обе ROM читают байт и ставят бит 5 при декодировании клавиши
FlagsR73:       incbin "../Action/Resources/InitialNoiseIrqByteFD04.bin"
                assert $ == #FD05
                ; назначение соседних байтов не установлено
                incbin "../Resources/17_ACTION/Unclassified9D05_9D07.bin"
                assert $ == NoiseRasterIY.R6A + NoiseIrqOffset.Mode
                ; исходный байт #FD07, ROM читает его через IY+7 при декодировании клавиши
ModeR6A:        incbin "../Action/Resources/InitialNoiseIrqByteFD07.bin"
                assert $ == #FD08
                ; назначение соседних байтов не установлено
                incbin "../Resources/17_ACTION/Unclassified9D08_9D0A.bin"
                assert $ == NoiseRasterIY.R73 + NoiseIrqOffset.Mode
                ; исходный байт #FD0A, ROM читает его через IY+7 при декодировании клавиши
ModeR73:        incbin "../Action/Resources/InitialNoiseIrqByteFD0A.bin"
                assert $ == #FD0B
                ; назначение соседних байтов не установлено
                incbin "../Resources/17_ACTION/Unclassified9D0B_9D0E.bin"
                assert $ == NoiseRasterIY.R21 + NoiseIrqOffset.Flags
                ; исходный байт #FD0E, ROM 128K проверяет бит 4, обе ROM читают байт и ставят бит 5 при декодировании клавиши
FlagsR21:       incbin "../Action/Resources/InitialNoiseIrqByteFD0E.bin"
                assert $ == #FD0F
                ; назначение соседних байтов не установлено
                incbin "../Resources/17_ACTION/Unclassified9D0F_9D14.bin"
                assert $ == NoiseRasterIY.R21 + NoiseIrqOffset.Mode
                ; исходный байт #FD14, ROM читает его через IY+7 при декодировании клавиши
ModeR21:        incbin "../Action/Resources/InitialNoiseIrqByteFD14.bin"
                assert $ == #FD15
                ; для соседних байтов роль остаётся открытой, условие чтения флага в обычном полёте не подтверждено
                incbin "../Resources/17_ACTION/Unclassified9D15_9D3D.bin", #00, #1B
                assert $ == NoiseRasterIY.R6A + NoiseIrqOffset.Caps
                assert $ == FlagsR6A + NoiseIrqOffset.Caps - NoiseIrqOffset.Flags
                ; проверка регистра буквы по #035A, если установлен бит 3 в FlagsR6A по #FD01
CapsR6A:        db #00                                                          ; бит 3 сброшен, при B=#FF буква переводится в нижний регистр
                incbin "../Resources/17_ACTION/Unclassified9D15_9D3D.bin", #1C, #02
                assert $ == NoiseRasterIY.R73 + NoiseIrqOffset.Caps
                assert $ == FlagsR73 + NoiseIrqOffset.Caps - NoiseIrqOffset.Flags
                ; проверка регистра буквы по #035A, если установлен бит 3 в FlagsR73 по #FD04
CapsR73:        db #00                                                          ; бит 3 сброшен, при B=#FF буква переводится в нижний регистр
                incbin "../Resources/17_ACTION/Unclassified9D15_9D3D.bin", #1F, #09
                assert $ == NoiseRasterIY.R06 + NoiseIrqOffset.Flags
                assert $ == NoiseRasterIY.R21 + NoiseIrqOffset.Caps
                ; исходный байт #FD3D, ROM 128K проверяет бит 4, обе ROM читают байт и ставят бит 5 при декодировании клавиши
                ; при IY=#FD0D тот же байт задаёт регистр буквы, если в #FD0E установлен бит 3
                ; при исходном нуле #FD0E сам обработчик прерывания этот бит не устанавливает
FlagsR06:       ; флаги клавиатуры при R=#06
CapsR21:        incbin "../Action/Resources/InitialNoiseIrqByteFD3D.bin"
                assert $ == #FD3E
                ; назначения соседних байтов не установлены
                incbin "../Resources/17_ACTION/Unclassified9D3E_9D40.bin"
                assert $ == NoiseRasterIY.R6A + NoiseIrqOffset.FramesHi
                ; исходный байт #FD40, ROM увеличивает байт при переполнении FRAMES и смещённом IY
FramesHiR6A:    incbin "../Action/Resources/InitialNoiseIrqByteFD40.bin"
                assert $ == #FD41
                ; назначения соседних байтов не установлены
                incbin "../Resources/17_ACTION/Unclassified9D41_9D43.bin"
                assert $ == NoiseRasterIY.R06 + NoiseIrqOffset.Mode
                assert $ == NoiseRasterIY.R73 + NoiseIrqOffset.FramesHi
                ; исходный байт #FD43, ROM читает его через IY+7 либо увеличивает при переполнении FRAMES
ModeR06:        ; режим клавиатуры при R=#06
FramesHiR73:    incbin "../Action/Resources/InitialNoiseIrqByteFD43.bin"
                assert $ == #FD44
                ; назначения соседних байтов не установлены
                incbin "../Resources/17_ACTION/Unclassified9D44_9D4D.bin"
                assert $ == NoiseRasterIY.R21 + NoiseIrqOffset.FramesHi
                ; исходный байт #FD4D, ROM увеличивает байт при переполнении FRAMES и смещённом IY
FramesHiR21:    incbin "../Action/Resources/InitialNoiseIrqByteFD4D.bin"
                assert $ == #FD4E
                ; назначения соседних байтов не установлены
                incbin "../Resources/17_ACTION/Unclassified9D4E_9D5D.bin"
                assert $ == NoiseRasterIY.R8C + NoiseIrqOffset.Flags
                assert $ == NoiseRasterIY.R9A + NoiseIrqOffset.Flags
                ; исходный байт #FD5D, ROM 128K проверяет бит 4, обе ROM читают байт и ставят бит 5 при декодировании клавиши
FlagsR8C:       ; флаги клавиатуры при R=#8C
FlagsR9A:       incbin "../Action/Resources/InitialNoiseIrqByteFD5D.bin"
                assert $ == #FD5E
                ; назначение соседних байтов не установлено
                incbin "../Resources/17_ACTION/Unclassified9D5E_9D63.bin"
                assert $ == NoiseRasterIY.R8C + NoiseIrqOffset.Mode
                assert $ == NoiseRasterIY.R9A + NoiseIrqOffset.Mode
                ; исходный байт #FD63, ROM читает его через IY+7 при декодировании клавиши
ModeR8C:        ; режим клавиатуры при R=#8C
ModeR9A:        incbin "../Action/Resources/InitialNoiseIrqByteFD63.bin"
                assert $ == #FD64
                ; для соседних байтов роль остаётся открытой, условие чтения флага в обычном полёте не подтверждено
                incbin "../Resources/17_ACTION/Unclassified9D64_9D7C.bin", #00, #08
                assert $ == NoiseRasterIY.R06 + NoiseIrqOffset.Caps
                assert $ == FlagsR06 + NoiseIrqOffset.Caps - NoiseIrqOffset.Flags
                ; проверка регистра буквы по #035A, если установлен бит 3 в FlagsR06 по #FD3D
CapsR06:        db #00                                                          ; бит 3 сброшен, при B=#FF буква переводится в нижний регистр
                incbin "../Resources/17_ACTION/Unclassified9D64_9D7C.bin", #09, #0F
                assert $ == NoiseRasterIY.R5A + NoiseIrqOffset.Flags
                assert $ == NoiseRasterIY.R06 + NoiseIrqOffset.FramesHi
                ; исходный байт #FD7C, ROM обрабатывает флаги клавиатуры либо увеличивает байт при переполнении FRAMES
FlagsR5A:       ; флаги клавиатуры при R=#5A
FramesHiR06:    incbin "../Action/Resources/InitialNoiseIrqByteFD7C.bin"
                assert $ == #FD7D
                ; назначение соседних байтов не установлено
                incbin "../Resources/17_ACTION/Unclassified9D7D_9D82.bin"
                assert $ == NoiseRasterIY.R5A + NoiseIrqOffset.Mode
                ; исходный байт #FD82, обе ROM читают его через IY+7 при декодировании клавиши
ModeR5A:        incbin "../Action/Resources/InitialNoiseIrqByteFD82.bin"
                assert $ == #FD83
                ; для соседних байтов роль остаётся открытой, условие чтения флага в обычном полёте не подтверждено
                incbin "../Resources/17_ACTION/Unclassified9D83_9D9C.bin", #00, #09
                assert $ == NoiseRasterIY.R8C + NoiseIrqOffset.Caps
                assert $ == FlagsR8C + NoiseIrqOffset.Caps - NoiseIrqOffset.Flags
                assert $ == NoiseRasterIY.R9A + NoiseIrqOffset.Caps
                assert $ == FlagsR9A + NoiseIrqOffset.Caps - NoiseIrqOffset.Flags
                ; проверка регистра буквы по #035A, если установлен бит 3 в FlagsR8C по #FD5D
CapsR8C:        ; тот же байт при R=#8C
CapsR9A:        db #00                                                          ; бит 3 сброшен, при B=#FF буква переводится в нижний регистр
                incbin "../Resources/17_ACTION/Unclassified9D83_9D9C.bin", #0A, #0F
                assert $ == NoiseRasterIY.R8C + NoiseIrqOffset.FramesHi
                assert $ == NoiseRasterIY.R9A + NoiseIrqOffset.FramesHi
                ; исходный байт #FD9C, ROM увеличивает байт при переполнении FRAMES и смещённом IY
FramesHiR8C:    ; перенос из младшего слова FRAMES при R=#8C
FramesHiR9A:    incbin "../Action/Resources/InitialNoiseIrqByteFD9C.bin"
                assert $ == #FD9D
                ; два исходных нуля загружаются в #FD9D и #FD9E банка 0, назначение не установлено.
                ; [адреса при перезагрузке ACTION](../../Docs/ActionHyperReload.md#последний-байт-контекста-и-одноимённое-смещение-файла)
                incbin "../Resources/17_ACTION/Unclassified9D9D_9D9F.bin"
                assert $ == NoiseRasterIY.R25 + NoiseIrqOffset.Flags
                ; исходный байт #FD9F, ROM 128K проверяет бит 4, обе ROM читают байт и ставят бит 5 при декодировании клавиши
FlagsR25:       incbin "../Action/Resources/InitialNoiseIrqByteFD9F.bin"
                assert $ == #FDA0
                ; назначение соседних байтов не установлено
                incbin "../Resources/17_ACTION/Unclassified9DA0_9DA5.bin"
                assert $ == NoiseRasterIY.R25 + NoiseIrqOffset.Mode
                ; исходный байт #FDA5, ROM читает его через IY+7 при декодировании клавиши
ModeR25:        incbin "../Action/Resources/InitialNoiseIrqByteFDA5.bin"
                assert $ == #FDA6
                ; назначение соседних байтов не установлено
                incbin "../Resources/17_ACTION/Unclassified9DA6_9DAB.bin"
                assert $ == NoiseRasterIY.R5A + NoiseIrqOffset.Caps
                ; исходный байт #FDAB, ROM проверяет бит 3 через IY+#30 при вводе буквы
CapsR5A:        incbin "../Action/Resources/InitialNoiseIrqByteFDAB.bin"
                assert $ == #FDAC
                ; назначение соседних байтов не установлено
                incbin "../Resources/17_ACTION/Unclassified9DAC_9DBB.bin"
                assert $ == NoiseRasterIY.R5A + NoiseIrqOffset.FramesHi
                ; исходный байт #FDBB, ROM увеличивает байт при переполнении FRAMES и смещённом IY
FramesHiR5A:    incbin "../Action/Resources/InitialNoiseIrqByteFDBB.bin"
                assert $ == #FDBC
                ; для соседних байтов роль остаётся открытой, условие чтения флага в обычном полёте не подтверждено
                incbin "../Resources/17_ACTION/Unclassified9DBC_9DDE.bin", #00, #12
                assert $ == NoiseRasterIY.R25 + NoiseIrqOffset.Caps
                assert $ == FlagsR25 + NoiseIrqOffset.Caps - NoiseIrqOffset.Flags
                ; проверка регистра буквы по #035A, если установлен бит 3 в FlagsR25 по #FD9F
CapsR25:        db #00                                                          ; бит 3 сброшен, при B=#FF буква переводится в нижний регистр
                incbin "../Resources/17_ACTION/Unclassified9DBC_9DDE.bin", #13, #0F
                assert $ == NoiseRasterIY.R25 + NoiseIrqOffset.FramesHi
                ; исходный байт #FDDE, ROM увеличивает байт при переполнении FRAMES и смещённом IY
FramesHiR25:    incbin "../Action/Resources/InitialNoiseIrqByteFDDE.bin"
                assert $ == #FDDF
                ; назначения соседних байтов не установлены
                incbin "../Resources/17_ACTION/Unclassified9DDF_9E24.bin"
                assert $ == NoiseRasterIY.RB3 + NoiseIrqOffset.Flags
                ; исходный байт #FE24, ROM 128K проверяет бит 4, обе ROM читают байт и ставят бит 5 при декодировании клавиши
FlagsRB3:       incbin "../Action/Resources/InitialNoiseIrqByteFE24.bin"
                assert $ == #FE25
                ; назначение соседних байтов не установлено
                incbin "../Resources/17_ACTION/Unclassified9E25_9E2A.bin"
                assert $ == NoiseRasterIY.RB3 + NoiseIrqOffset.Mode
                ; исходный байт #FE2A, ROM читает его через IY+7 при декодировании клавиши
ModeRB3:        incbin "../Action/Resources/InitialNoiseIrqByteFE2A.bin"
                assert $ == #FE2B
                ; для соседних байтов роль остаётся открытой, условие чтения флага в обычном полёте не подтверждено
                incbin "../Resources/17_ACTION/Unclassified9E2B_9E5F.bin", #00, #28
                assert $ == NoiseRasterIY.RB3 + NoiseIrqOffset.Caps
                assert $ == FlagsRB3 + NoiseIrqOffset.Caps - NoiseIrqOffset.Flags
                ; проверка регистра буквы по #035A, если установлен бит 3 в FlagsRB3 по #FE24
CapsRB3:        db #00                                                          ; бит 3 сброшен, при B=#FF буква переводится в нижний регистр
                incbin "../Resources/17_ACTION/Unclassified9E2B_9E5F.bin", #29, #0B
                assert $ == NoiseRasterIY.R6C + NoiseIrqOffset.Flags
                ; исходный байт #FE5F, ROM 128K проверяет бит 4, обе ROM читают байт и ставят бит 5 при декодировании клавиши
FlagsR6C:       incbin "../Action/Resources/InitialNoiseIrqByteFE5F.bin"
                assert $ == #FE60
                ; назначения соседних байтов не установлены
                incbin "../Resources/17_ACTION/Unclassified9E60_9E63.bin"
                assert $ == NoiseRasterIY.RB3 + NoiseIrqOffset.FramesHi
                ; исходный байт #FE63, ROM увеличивает байт при переполнении FRAMES и смещённом IY
FramesHiRB3:    incbin "../Action/Resources/InitialNoiseIrqByteFE63.bin"
                assert $ == #FE64
                ; назначение соседних байтов не установлено
                incbin "../Resources/17_ACTION/Unclassified9E64_9E65.bin"
                assert $ == NoiseRasterIY.R6C + NoiseIrqOffset.Mode
                ; исходный байт #FE65, ROM читает его через IY+7 при декодировании клавиши
ModeR6C:        incbin "../Action/Resources/InitialNoiseIrqByteFE65.bin"
                assert $ == #FE66
                ; назначение соседних байтов не установлено
                incbin "../Resources/17_ACTION/Unclassified9E66_9E7F.bin"
                assert $ == NoiseRasterIY.RA9 + NoiseIrqOffset.Flags
                ; исходный байт #FE7F, ROM 128K проверяет бит 4, обе ROM читают байт и ставят бит 5 при декодировании клавиши
FlagsRA9:       incbin "../Action/Resources/InitialNoiseIrqByteFE7F.bin"
                assert $ == #FE80
                ; назначение соседних байтов не установлено
                incbin "../Resources/17_ACTION/Unclassified9E80_9E85.bin"
                assert $ == NoiseRasterIY.RA9 + NoiseIrqOffset.Mode
                ; исходный байт #FE85, ROM читает его через IY+7 при декодировании клавиши
ModeRA9:        incbin "../Action/Resources/InitialNoiseIrqByteFE85.bin"
                assert $ == #FE86
                ; для соседних байтов роль остаётся открытой, условие чтения флага в обычном полёте не подтверждено
                incbin "../Resources/17_ACTION/Unclassified9E86_9E9E.bin", #00, #08
                assert $ == NoiseRasterIY.R6C + NoiseIrqOffset.Caps
                assert $ == FlagsR6C + NoiseIrqOffset.Caps - NoiseIrqOffset.Flags
                ; проверка регистра буквы по #035A, если установлен бит 3 в FlagsR6C по #FE5F
CapsR6C:        db #00                                                          ; бит 3 сброшен, при B=#FF буква переводится в нижний регистр
                incbin "../Resources/17_ACTION/Unclassified9E86_9E9E.bin", #09, #0F
                assert $ == NoiseRasterIY.R6C + NoiseIrqOffset.FramesHi
                ; исходный байт #FE9E, ROM увеличивает байт при переполнении FRAMES и смещённом IY
FramesHiR6C:    incbin "../Action/Resources/InitialNoiseIrqByteFE9E.bin"
                assert $ == #FE9F
                ; для соседних байтов роль остаётся открытой, условие чтения флага в обычном полёте не подтверждено
                incbin "../Resources/17_ACTION/Unclassified9E9F_9EBE.bin", #00, #0F
                assert $ == NoiseRasterIY.RA9 + NoiseIrqOffset.Caps
                assert $ == FlagsRA9 + NoiseIrqOffset.Caps - NoiseIrqOffset.Flags
                ; проверка регистра буквы по #035A, если установлен бит 3 в FlagsRA9 по #FE7F
CapsRA9:        db #00                                                          ; бит 3 сброшен, при B=#FF буква переводится в нижний регистр
                incbin "../Resources/17_ACTION/Unclassified9E9F_9EBE.bin", #10, #0F
                assert $ == NoiseRasterIY.RA9 + NoiseIrqOffset.FramesHi
                ; исходный байт #FEBE, ROM увеличивает байт при переполнении FRAMES и смещённом IY
FramesHiRA9:    incbin "../Action/Resources/InitialNoiseIrqByteFEBE.bin"
                assert $ == #FEBF
                ; назначения соседних байтов не установлены
                incbin "../Resources/17_ACTION/Unclassified9EBF_9ED4.bin"
                assert $ == NoiseRasterIY.RD0 + NoiseIrqOffset.Flags
                ; исходный байт #FED4, ROM 128K проверяет бит 4, обе ROM читают байт и ставят бит 5 при декодировании клавиши
FlagsRD0:       incbin "../Action/Resources/InitialNoiseIrqByteFED4.bin"
                assert $ == #FED5
                ; назначение соседних байтов не установлено
                incbin "../Resources/17_ACTION/Unclassified9ED5_9EDA.bin"
                assert $ == NoiseRasterIY.RD0 + NoiseIrqOffset.Mode
                ; исходный байт #FEDA, ROM читает его через IY+7 при декодировании клавиши
ModeRD0:        incbin "../Action/Resources/InitialNoiseIrqByteFEDA.bin"
                assert $ == #FEDB
                ; назначение соседних байтов не установлено
                incbin "../Resources/17_ACTION/Unclassified9EDB_9F01.bin"
                assert $ == NoiseRasterIY.R76 + NoiseIrqOffset.Flags
                ; исходный байт #FF01, ROM 128K проверяет бит 4, обе ROM читают байт и ставят бит 5 при декодировании клавиши
FlagsR76:       incbin "../Action/Resources/InitialNoiseIrqByteFF01.bin"
                assert $ == #FF02
                ; для соседних байтов роль остаётся открытой, условие чтения флага в обычном полёте не подтверждено
                incbin "../Resources/17_ACTION/Unclassified9F02_9F07.bin", #00, #01
                assert $ == NoiseRasterIY.RD0 + NoiseIrqOffset.Caps
                assert $ == FlagsRD0 + NoiseIrqOffset.Caps - NoiseIrqOffset.Flags
                ; проверка регистра буквы по #035A, если установлен бит 3 в FlagsRD0 по #FED4
CapsRD0:        db #00                                                          ; бит 3 сброшен, при B=#FF буква переводится в нижний регистр
                incbin "../Resources/17_ACTION/Unclassified9F02_9F07.bin", #02, #03
                assert $ == NoiseRasterIY.R76 + NoiseIrqOffset.Mode
                ; исходный байт #FF07, ROM читает его через IY+7 при декодировании клавиши
ModeR76:        incbin "../Action/Resources/InitialNoiseIrqByteFF07.bin"
                assert $ == #FF08
                ; назначение соседних байтов не установлено
                incbin "../Resources/17_ACTION/Unclassified9F08_9F13.bin"
                assert $ == NoiseRasterIY.RD0 + NoiseIrqOffset.FramesHi
                ; исходный байт #FF13, ROM увеличивает байт при переполнении FRAMES и смещённом IY
FramesHiRD0:    incbin "../Action/Resources/InitialNoiseIrqByteFF13.bin"
                assert $ == #FF14
                ; для соседних байтов роль остаётся открытой, условие чтения флага в обычном полёте не подтверждено
                incbin "../Resources/17_ACTION/Unclassified9F14_9F3F.bin", #00, #1C
                assert $ == NoiseRasterIY.R76 + NoiseIrqOffset.Caps
                assert $ == FlagsR76 + NoiseIrqOffset.Caps - NoiseIrqOffset.Flags
                ; проверка регистра буквы по #035A, если установлен бит 3 в FlagsR76 по #FF01
CapsR76:        db #00                                                          ; бит 3 сброшен, при B=#FF буква переводится в нижний регистр
                incbin "../Resources/17_ACTION/Unclassified9F14_9F3F.bin", #1D, #0E
                assert $ == NoiseRasterIY.RBA + NoiseIrqOffset.Flags
                ; исходный байт #FF3F, ROM 128K проверяет бит 4, обе ROM читают байт и ставят бит 5 при декодировании клавиши
FlagsRBA:       incbin "../Action/Resources/InitialNoiseIrqByteFF3F.bin"
                assert $ == NoiseRasterIY.R76 + NoiseIrqOffset.FramesHi
                ; исходный байт #FF40, ROM увеличивает байт при переполнении FRAMES и смещённом IY
FramesHiR76:    incbin "../Action/Resources/InitialNoiseIrqByteFF40.bin"
                assert $ == #FF41
                ; назначение соседних байтов не установлено
                incbin "../Resources/17_ACTION/Unclassified9F41_9F45.bin"
                assert $ == NoiseRasterIY.RBA + NoiseIrqOffset.Mode
                ; исходный байт #FF45, ROM читает его через IY+7 при декодировании клавиши
ModeRBA:        incbin "../Action/Resources/InitialNoiseIrqByteFF45.bin"
                assert $ == #FF46
                ; для соседних байтов роль остаётся открытой, условие чтения флага в обычном полёте не подтверждено
                incbin "../Resources/17_ACTION/Unclassified9F46_9F7E.bin", #00, #28
                assert $ == NoiseRasterIY.RBA + NoiseIrqOffset.Caps
                assert $ == FlagsRBA + NoiseIrqOffset.Caps - NoiseIrqOffset.Flags
                ; проверка регистра буквы по #035A, если установлен бит 3 в FlagsRBA по #FF3F
CapsRBA:        db #00                                                          ; бит 3 сброшен, при B=#FF буква переводится в нижний регистр
                incbin "../Resources/17_ACTION/Unclassified9F46_9F7E.bin", #29, #0F
                assert $ == NoiseRasterIY.RBA + NoiseIrqOffset.FramesHi
                ; исходный байт #FF7E, ROM увеличивает байт при переполнении FRAMES и смещённом IY
FramesHiRBA:    incbin "../Action/Resources/InitialNoiseIrqByteFF7E.bin"
                assert $ == #FF7F
                ; назначение байта #FF7F не установлено, знаковое расширение координаты даёт адреса от #FF80
                ; [пределы временного стека](../../Docs/UnclassifiedRanges.md#промежуток-action-между-шумовым-irq-и-временным-стеком)
                incbin "../Resources/17_ACTION/Unclassified9F7F_9F80.bin"
                ent
                endmodule
                assert $ == #9F80
                ; при переходе на второй байт SLL L выполняется [уменьшение по HL](../../Docs/ActionArchivedFileEnd.md#уменьшение-байтов-через-второй-байт-sll-l)
                ; отрицательные значения от −128 до −35 адресуют эти 94 байта перед временным словом заливки
                incbin "../Action/Resources/InitialVertexDecrementLow.bin"
                assert $ == #9FDE
                disp #FFDE
                include "../Action/Data/PolygonScratch.asm"
                ent
                assert $ == #9FE0
                ; последние 32 исходных байта #FFE0..#FFFF банка 0
                ; вершина временного стека #FFE0 даёт поправку минус 32, PUSH пишет ниже вершины
                ; при подстановке StateCode подтверждена выборка этих байтов как NOP
                ; [границы использования хвоста](../../Docs/ActionArchivedFileEnd.md#последние-32-байта-action)
                ; при [входе внутрь SLL L](../../Docs/ActionArchivedFileEnd.md#уменьшение-байтов-через-второй-байт-sll-l) значения от −32 до −1 адресуют эти байты через HL
                incbin "../Action/Resources/InitialVertexDecrementHigh.bin"
                assert $ == #A000
