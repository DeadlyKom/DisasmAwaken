                ; -----------------------------------------
                ; проверка переноса из будущей области JP в операнд экранного адреса LoadAction
                ; [два переноса до вылета](../Docs/StationExit.md#как-код-вылета-переживает-установку-im-2)
                assert StationTables.InterruptJump - BootstrapMoveConst.StationSource - BootstrapMoveConst.StationBytes + Station.BuildSpriteLineTable.Entry == BootstrapMoveConst.ExitSource + StationExitConst.PixelOperand - StationExit.LoadAction.Entry
                ; -----------------------------------------
                ; [совпадение товара и оснащения в предложении миссии](../Docs/MissionOffer.md#продажа-груза-после-покупки-оснащения)
                ; при выходе за таблицу груза два количества оснащения попадают в одну строку груза
                ; остаток на складе меняет старший байт цены, а соседняя цена груза читается из следующей строки
                assert EquipmentQuantityCodes.Item00 + 38 * FEquipmentQuantityCode == MissionOffer.Entry.UnknownWord04
                assert EquipmentQuantityCodes.Item00 + 39 * FEquipmentQuantityCode == MissionOffer.Entry.UnknownWord04 + 1
                assert OwnedCargoRows.Row00 + 49 * FOwnedCargoRow + FOwnedCargoRow.QuantityAndMark == MissionOffer.Entry.UnknownWord04
                assert OwnedCargoRows.Row00 + 49 * FOwnedCargoRow + FOwnedCargoRow.Price == MissionOffer.Entry.UnknownWord04 + 1
                assert MarketRows.Row00 + 49 * FMarketRow + FMarketRow.StockAndSaleBan == EquipmentPrices.Row12.Price + 1
                assert MarketRows.Row00 + 49 * FMarketRow + FMarketRow.Price == EquipmentPrices.Row13.Price
                assert EquipmentQuantityCodes.Item00 + 40 * FEquipmentQuantityCode == MissionOffer.Entry.UnknownWord06
                assert EquipmentQuantityCodes.Item00 + 41 * FEquipmentQuantityCode == MissionOffer.Entry.UnknownWord06 + 1
                assert OwnedCargoRows.Row00 + 50 * FOwnedCargoRow + FOwnedCargoRow.QuantityAndMark == MissionOffer.Entry.UnknownWord06
                assert OwnedCargoRows.Row00 + 50 * FOwnedCargoRow + FOwnedCargoRow.Price == MissionOffer.Entry.UnknownWord06 + 1
                assert MarketRows.Row00 + 50 * FMarketRow + FMarketRow.StockAndSaleBan == EquipmentPrices.Row13.Price + 1
                assert MarketRows.Row00 + 50 * FMarketRow + FMarketRow.Price == EquipmentPrices.Row14.Price
                assert EquipmentQuantityCodes.Item00 + 42 * FEquipmentQuantityCode == MissionOffer.Entry.UnknownWord08
                assert EquipmentQuantityCodes.Item00 + 43 * FEquipmentQuantityCode == MissionOffer.Entry.UnknownWord08 + 1
                assert OwnedCargoRows.Row00 + 51 * FOwnedCargoRow + FOwnedCargoRow.QuantityAndMark == MissionOffer.Entry.UnknownWord08
                assert OwnedCargoRows.Row00 + 51 * FOwnedCargoRow + FOwnedCargoRow.Price == MissionOffer.Entry.UnknownWord08 + 1
                assert MarketRows.Row00 + 51 * FMarketRow + FMarketRow.StockAndSaleBan == EquipmentPrices.Row14.Price + 1
                assert MarketRows.Row00 + 51 * FMarketRow + FMarketRow.Price == EquipmentPrices.Row15.Price
                assert EquipmentQuantityCodes.Item00 + 44 * FEquipmentQuantityCode == MissionOffer.Entry.UnknownWord0A
                assert EquipmentQuantityCodes.Item00 + 45 * FEquipmentQuantityCode == MissionOffer.Entry.UnknownWord0A + 1
                assert OwnedCargoRows.Row00 + 52 * FOwnedCargoRow + FOwnedCargoRow.QuantityAndMark == MissionOffer.Entry.UnknownWord0A
                assert OwnedCargoRows.Row00 + 52 * FOwnedCargoRow + FOwnedCargoRow.Price == MissionOffer.Entry.UnknownWord0A + 1
                assert MarketRows.Row00 + 52 * FMarketRow + FMarketRow.StockAndSaleBan == EquipmentPrices.Row15.Price + 1
                assert MarketRows.Row00 + 52 * FMarketRow + FMarketRow.Price == EquipmentPrices.Row16.Price
                ; -----------------------------------------
                ; проверка смещений при переносе от StationTimer.Counter к ActionFlightCounter.Value
                ; разбор [индексы и загрузка после возврата](../Docs/ActionTransferredPlayerFields.md#загрузка-после-изменения-индекса-скиммера)
                assert CurrentModels.ShipIndex == PlayerSaveHeader.Entry + FPlayerSaveHeader.ShipIndex
                assert CurrentModels.SkimmerIndex == PlayerSaveHeader.Entry + FPlayerSaveHeader.SkimmerIndex
                assert CurrentModels.ShipIndex - StationTimer.Counter == ActionPlayerIndices.Initial.ShipIndex - ActionFlightCounter.Value
                assert CurrentModels.SkimmerIndex - StationTimer.Counter == ActionPlayerIndices.Initial.SkimmerIndex - ActionFlightCounter.Value
                assert PlayerSaveHeader.Entry + FPlayerSaveHeader.StatusCode - StationTimer.Counter == ActionFlightStatus.Value.Code - ActionFlightCounter.Value
                assert PlayerSaveHeader.Entry + FPlayerSaveHeader.RankScore - StationTimer.Counter == ActionRankScore.Value - ActionFlightCounter.Value
                assert PlayerSaveHeader.Entry + FPlayerSaveHeader.Money - StationTimer.Counter == ActionPlayerMoney.Initial.Money - ActionFlightCounter.Value
                assert PlayerSaveHeader.Entry + FPlayerSaveHeader.UsedTonnage - StationTimer.Counter == ActionFlightTonnage.Value.Used - ActionFlightCounter.Value
                assert PlayerSaveHeader.Entry + FPlayerSaveHeader.Capacity - StationTimer.Counter == ActionFlightTonnage.Value.Capacity - ActionFlightCounter.Value
                ; проверка наложения глубины четырнадцатого вектора на пару индексов, статус и младший байт ранга
                assert ActionWideVectors.Vector00 + 13 * FActionWideVector + FActionWideVector.Component2 == ActionPlayerIndices.Initial
                assert ActionPlayerIndices.Initial + FActionWideComponent.Byte1 == ActionPlayerIndices.Initial.SkimmerIndex
                assert ActionPlayerIndices.Initial + FActionWideComponent.Byte2 == ActionFlightStatus.Value.Code
                assert ActionPlayerIndices.Initial + FActionWideComponent.Byte3 == ActionRankScore.Value
                ; -----------------------------------------
                ; проверка адресов предложения, которое вылет пишет поверх дисковых кодов оснащения
                ; [награда, номер вектора и разряды координат](../Docs/MissionOffer.md#изменение-награды-и-выбор-кнопки-после-полёта)
                assert MissionOffer.Entry - StationTimer.Counter + ActionFlightCounter.Value == ActionSkimmerEquipment.FuelBenzol
                assert MissionOffer.Entry.UnknownWord04 - StationTimer.Counter + ActionFlightCounter.Value == ActionSkimmerEquipment.LaserHurr1
                assert MissionOffer.Entry.UnknownWord06 - StationTimer.Counter + ActionFlightCounter.Value == ActionSkimmerEquipment.ShieldArmor1
                assert MissionOffer.Entry.UnknownWord08 - StationTimer.Counter + ActionFlightCounter.Value == ActionSkimmerEquipment.JumpFar1
                assert MissionOffer.Entry.UnknownWord0A - StationTimer.Counter + ActionFlightCounter.Value == ActionSkimmerEquipment.AntiMissile
                assert MissionOffer.Entry.Reward - StationTimer.Counter + ActionFlightCounter.Value == ActionSkimmerEquipment.DriveModule
                assert MissionOffer.Entry.RequiredTonnage - StationTimer.Counter + ActionFlightCounter.Value == ActionSkimmerEquipment.EndMarker
                ; проверка восьми байтов предложения, при длинном обходе запись 22 меняет Y и глубину
                ; [изменение загрузки и цены](../Docs/MissionOffer.md#чтение-восьми-байтов-после-стыковки)
                assert ActionWideVectors.Vector00 + 22 * FActionWideVector + FActionWideVector.Component1 + FActionWideComponent.Byte3 == ActionSkimmerEquipment.LaserHurr1
                assert ActionWideVectors.Vector00 + 22 * FActionWideVector + FActionWideVector.Component2 == ActionSkimmerEquipment.LaserHurr2
                assert ActionSkimmerEquipment.LaserHurr2 + FActionWideComponent.Byte1 == ActionSkimmerEquipment.ShieldArmor1
                assert ActionSkimmerEquipment.LaserHurr2 + FActionWideComponent.Byte2 == ActionSkimmerEquipment.ShieldArmor2
                assert ActionSkimmerEquipment.LaserHurr2 + FActionWideComponent.Byte3 == ActionSkimmerEquipment.JumpFar1
                ; при длине от 24 три младших байта X следующей записи попадают в конец четырёх слов
                assert ActionSkimmerEquipment.JumpFar2 + FActionWideComponent.Byte1 == ActionSkimmerEquipment.AntiMissile
                assert ActionSkimmerEquipment.JumpFar2 + FActionWideComponent.Byte2 == ActionSkimmerEquipment.DockingNode
                ; проверка выходов за семь строк каталога, цена строки 36 пересекает границу слов
                assert StationShipTradeRows.Ship0.SaleField + 35 * FStationShipTradeRow == MissionOffer.Entry.UnknownWord04 + 1
                assert StationShipTradeRows.Ship0.Capacity + 36 * FStationShipTradeRow == MissionOffer.Entry.UnknownWord06
                assert StationShipTradeRows.Ship0.Price + 36 * FStationShipTradeRow == MissionOffer.Entry.UnknownWord06 + 1
                assert StationShipTradeRows.Ship0.Price + 36 * FStationShipTradeRow + 1 == MissionOffer.Entry.UnknownWord08
                assert StationShipTradeRows.Ship0.SaleField + 36 * FStationShipTradeRow == MissionOffer.Entry.UnknownWord0A
                assert StationShipTradeRows.Ship0.Capacity + 37 * FStationShipTradeRow == MissionOffer.Entry.UnknownWord0A + 1
                assert StationShipTradeRows.Ship0.Price + 37 * FStationShipTradeRow == MissionOffer.Entry.Reward
                ; проверка границы займа, старший байт X и младший байт Y образуют слово награды
                assert ActionWideVectors.Vector00 + 23 * FActionWideVector + FActionWideVector.Component0 == ActionSkimmerEquipment.JumpFar2
                assert ActionSkimmerEquipment.JumpFar2 + FActionWideComponent.Byte3 == ActionSkimmerEquipment.DriveModule
                assert ActionWideVectors.Vector00 + 23 * FActionWideVector + FActionWideVector.Component1 == ActionSkimmerEquipment.BombBr0910
                ; проверка границы десяти ключей и кодов при переносе из ACTION на станцию
                ; [чтение кодов как координат после стыковки](../Docs/AuxiliaryMapPoints.md#одиннадцатый-ключ-после-движения-и-стыковки)
                assert MapAuxiliaryPoints.Key00 + 10 * FMapCoordinateKey == MapAuxiliaryCodes.State
                assert ActionContextMapAndOptions.Aux00 + 10 * FMapCoordinateKey == ActionContextMapAndOptions.Codes00
                assert MapAuxiliaryCodes.State - StationTimer.Counter + ActionFlightCounter.Value == ActionContextMapAndOptions.Codes00
                assert MapAuxiliaryCodes.State + FMapMarkerCodes == InterfaceChoices.MouseOption
                assert ActionContextMapAndOptions.Codes00 + FMapMarkerCodes == ActionContextMapAndOptions.MouseOption
                ; проверка [координат из кодов](../Docs/AuxiliaryMapPoints.md#координаты-из-кодов-при-длинном-обходе), ключи 10..12 начинаются внутри массива кодов
                assert MapAuxiliaryPoints.Key00 + 10 * FMapCoordinateKey + FMapCoordinateKey.FirstWord == MapAuxiliaryCodes.State.ActiveCode
                assert MapAuxiliaryPoints.Key00 + 10 * FMapCoordinateKey + FMapCoordinateKey.FirstWord + 1 == MapAuxiliaryCodes.State.CompletionCode
                assert MapAuxiliaryPoints.Key00 + 10 * FMapCoordinateKey + FMapCoordinateKey.SecondWord == MapAuxiliaryCodes.State.Unknown02
                assert MapAuxiliaryPoints.Key00 + 10 * FMapCoordinateKey + FMapCoordinateKey.SecondWord + 1 == MapAuxiliaryCodes.State.Unknown03
                assert MapAuxiliaryPoints.Key00 + 11 * FMapCoordinateKey + FMapCoordinateKey.FirstWord == MapAuxiliaryCodes.State.Unknown04
                assert MapAuxiliaryPoints.Key00 + 11 * FMapCoordinateKey + FMapCoordinateKey.FirstWord + 1 == MapAuxiliaryCodes.State.Unknown05
                assert MapAuxiliaryPoints.Key00 + 11 * FMapCoordinateKey + FMapCoordinateKey.SecondWord == MapAuxiliaryCodes.State.Unknown06
                assert MapAuxiliaryPoints.Key00 + 11 * FMapCoordinateKey + FMapCoordinateKey.SecondWord + 1 == MapAuxiliaryCodes.State.Unknown07
                assert MapAuxiliaryPoints.Key00 + 12 * FMapCoordinateKey + FMapCoordinateKey.FirstWord == MapAuxiliaryCodes.State.Unknown08
                assert MapAuxiliaryPoints.Key00 + 12 * FMapCoordinateKey + FMapCoordinateKey.FirstWord + 1 == MapAuxiliaryCodes.State.Unknown09
                assert MapAuxiliaryPoints.Key00 + 12 * FMapCoordinateKey + FMapCoordinateKey.SecondWord == MapAuxiliaryCodes.State.Unknown10
                assert MapAuxiliaryPoints.Key00 + 12 * FMapCoordinateKey + FMapCoordinateKey.SecondWord + 1 == InterfaceChoices.MouseOption + FSettingWord.ValueOrRow
                ; проверка двух кодов допуска в слове мыши и адреса следующей проверки знака
                assert MapAuxiliaryCodes.State + 12 == InterfaceChoices.MouseOption + FSettingWord.KeyMask
                assert MapAuxiliaryCodes.State + 13 == InterfaceChoices.JoyOption + FSettingWord.ValueOrRow
                ; проверка наложения старшего слова Y42, всей глубины Z42, X43 и младшего слова Y43
                assert ActionWideVectors.Vector00 + 42 * FActionWideVector + FActionWideVector.Component1 + FActionWideComponent.Byte2 == ActionContextMapAndOptions.Codes00 + FMapMarkerCodes.ActiveCode
                assert ActionWideVectors.Vector00 + 42 * FActionWideVector + FActionWideVector.Component2 == ActionContextMapAndOptions.Codes00 + FMapMarkerCodes.Unknown02
                assert ActionWideVectors.Vector00 + 43 * FActionWideVector + FActionWideVector.Component0 == ActionContextMapAndOptions.Codes00 + FMapMarkerCodes.Unknown06
                assert ActionWideVectors.Vector00 + 43 * FActionWideVector + FActionWideVector.Component1 == ActionContextMapAndOptions.Codes00 + FMapMarkerCodes.Unknown10
                assert ActionWideVectors.Vector00 + 43 * FActionWideVector + FActionWideVector.Component1 + FActionWideComponent.Byte1 == ActionContextMapAndOptions.MouseOption + FSettingWord.ValueOrRow
                ; проверка переноса младшего байта глубины в маску направления вправо
                assert ActionWideVectors.Vector00 + 44 * FActionWideVector + FActionWideVector.Component2 == ActionContextMapAndOptions.PointerRight + FKeyBinding.KeyMask
                assert PointerKeys.Right + FKeyBinding.KeyMask - StationTimer.Counter + ActionFlightCounter.Value == ActionContextMapAndOptions.PointerRight + FKeyBinding.KeyMask
                ; -----------------------------------------
                ; проверка переноса NEWS, первый байт находится в предложении миссии, ещё шесть в отдельной записи
                ; разбор [перенос тела NEWS](../Docs/StationNewsTransfer.md)
                assert MissionOffer.Entry.MessageIndex - StationTimer.Counter == ActionNewsState.Initial.MessageIndex - ActionFlightCounter.Value
                assert StationNewsTransfer.Initial.EndHour - StationTimer.Counter == ActionNewsState.Initial.EndHour - ActionFlightCounter.Value
                assert StationNewsTransfer.Initial.SystemWord0 - StationTimer.Counter == ActionNewsState.Initial.SystemWord0 - ActionFlightCounter.Value
                assert StationNewsTransfer.Initial.SystemWord1 - StationTimer.Counter == ActionNewsState.Initial.SystemWord1 - ActionFlightCounter.Value
                assert StationNewsTransfer.Initial.PlanetIndex - StationTimer.Counter == ActionNewsState.Initial.PlanetIndex - ActionFlightCounter.Value
                ; -----------------------------------------
                ; проверка наложения четырнадцати количеств на четвёртую запись ORDER
                ; разбор [перенос записей и количеств](../Docs/StationOrderCompatibleSlots.md)
                assert StationOrderSlots.Slot0 - StationTimer.Counter == ActionDeliveryOrders.Order0 - ActionFlightCounter.Value
                assert StationOrderSlots.Slot1 - StationTimer.Counter == ActionDeliveryOrders.Order1 - ActionFlightCounter.Value
                assert StationOrderSlots.Slot2 - StationTimer.Counter == ActionDeliveryOrders.Order2 - ActionFlightCounter.Value
                assert StationSecondaryQuantities.Item00.Code - StationTimer.Counter == ActionDeliveryOrders.Order3.Marker - ActionFlightCounter.Value
                assert StationSecondaryQuantities.Item01.Code - StationTimer.Counter == ActionDeliveryOrders.Order3.Byte01 - ActionFlightCounter.Value
                assert StationSecondaryQuantities.Item02.Code - StationTimer.Counter == ActionDeliveryOrders.Order3.Byte02 - ActionFlightCounter.Value
                assert StationSecondaryQuantities.Item03.Code - StationTimer.Counter == ActionDeliveryOrders.Order3.Byte03 - ActionFlightCounter.Value
                assert StationSecondaryQuantities.Item04.Code - StationTimer.Counter == ActionDeliveryOrders.Order3.Byte04 - ActionFlightCounter.Value
                assert StationSecondaryQuantities.Item05.Code - StationTimer.Counter == ActionDeliveryOrders.Order3.Byte05 - ActionFlightCounter.Value
                assert StationSecondaryQuantities.Item06.Code - StationTimer.Counter == ActionDeliveryOrders.Order3.Byte06 - ActionFlightCounter.Value
                assert StationSecondaryQuantities.Item07.Code - StationTimer.Counter == ActionDeliveryOrders.Order3.Byte07 - ActionFlightCounter.Value
                assert StationSecondaryQuantities.Item08.Code - StationTimer.Counter == ActionDeliveryOrders.Order3.Byte08 - ActionFlightCounter.Value
                assert StationSecondaryQuantities.Item09.Code - StationTimer.Counter == ActionDeliveryOrders.Order3.Byte09 - ActionFlightCounter.Value
                assert StationSecondaryQuantities.Item0A.Code - StationTimer.Counter == ActionDeliveryOrders.Order3.Byte10 - ActionFlightCounter.Value
                assert StationSecondaryQuantities.Item0B.Code - StationTimer.Counter == ActionDeliveryOrders.Order3.Byte11 - ActionFlightCounter.Value
                assert StationSecondaryQuantities.Item0C.Code - StationTimer.Counter == ActionDeliveryOrders.Order3.Byte12 - ActionFlightCounter.Value
                assert StationSecondaryQuantities.Item0D.Code - StationTimer.Counter == ActionDeliveryOrders.Order3.Byte13 - ActionFlightCounter.Value
                ; проверка числа строк трёх слагаемых относительно физических границ таблиц
                assert OwnedCargoRows.Row29 - OwnedCargoRows.Row00 + FOwnedCargoRow == WeightedLoadConst.CargoRows * FOwnedCargoRow
                assert StationCargoScale.Row1D - StationCargoScale.Row00 + FCargoLoadScale == WeightedLoadConst.CargoRows * FCargoLoadScale
                ; проверка границы обхода весов, три последние строки Row1E..Row20 остаются за пределами цикла
                assert EquipmentWeights.Row1E - EquipmentWeights.Row00 == WeightedLoadConst.EquipmentRows * FEquipmentWeight
                assert EquipmentWeights.Row20 + FEquipmentWeight == SecondWeightFactors.Row00
                assert EquipmentQuantityCodes.Item29 - EquipmentQuantityCodes.Item00 + FEquipmentQuantityCode == WeightedLoadConst.EquipmentRows * FEquipmentQuantityCode
                assert SecondWeightFactors.Row0D - SecondWeightFactors.Row00 + FSecondWeightFactor == WeightedLoadConst.SecondRows * FSecondWeightFactor
                assert StationSecondaryQuantities.Item0D - StationSecondaryQuantities.Item00 + FEquipmentQuantityCode == WeightedLoadConst.SecondRows * FEquipmentQuantityCode
                ; проверка границы, два последних байта Order3 лежат за четырнадцатью кодами количества
                assert ActionDeliveryOrders.Order3.Byte14 - ActionDeliveryOrders.Order3 == WeightedLoadConst.SecondRows * FEquipmentQuantityCode
                assert ActionDeliveryOrders.Order3.Byte15 + 1 == ActionDeliveryOrders.Order3 + FActionOrderRecord
                assert ActionDeliveryOrders.Order3 + FActionOrderRecord - ActionFlightCounter.Value <= ControlsStationPrepareConst.RestoreBytes
                assert ControlsStationPrepareConst.RestoreBytes == ActionHyperReloadConst.StateLength
                ; -----------------------------------------
