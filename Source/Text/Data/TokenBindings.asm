                module ScriptTokens
                ; документация [торговый язык](../../../Docs/ScriptLanguage.md)
                ; физические записи FScriptToken, исходный диапазон #C935..#CA66
                ; подтаблицы разделены по фактическим входам и границам поиска FindToken
                assert $ == #C935

                module Commands
Question:       FScriptToken {
                    #3F,                                                        ; Symbol, исходный ASCII-код
                    Text.TestExpression.Entry                                   ; Handler, адрес из исходной записи
                }
Colon:          FScriptToken {
                    #3A,                                                        ; Symbol, исходный ASCII-код
                    Text.ApplyCondition.Entry                                   ; Handler, адрес из исходной записи
                }
OpenBrace:      FScriptToken {
                    #7B,                                                        ; Symbol, исходный ASCII-код
                    Text.BeginBlock.Entry                                       ; Handler, адрес из исходной записи
                }
CloseBrace:     FScriptToken {
                    #7D,                                                        ; Symbol, исходный ASCII-код
                    Text.EndBlock.Entry                                         ; Handler, адрес из исходной записи
                }
At:             FScriptToken {
                    #40,                                                        ; Symbol, исходный ASCII-код
                    Text.ApplyInverseCondition.Entry                            ; Handler, адрес из исходной записи
                }
Plus:           FScriptToken {
                    #2B,                                                        ; Symbol, исходный ASCII-код
                    Text.ApplyAddFieldOperation.Entry                           ; Handler, адрес из исходной записи
                }
Minus:          FScriptToken {
                    #2D,                                                        ; Symbol, исходный ASCII-код
                    Text.ApplyRemoveFieldOperation.Entry                        ; Handler, адрес из исходной записи
                }
Equal:          FScriptToken {
                    #3D,                                                        ; Symbol, исходный ASCII-код
                    Text.AssignValue.Entry                                      ; Handler, адрес из исходной записи
                }
Comma:          FScriptToken {
                    #2C,                                                        ; Symbol, исходный ASCII-код
                    Text.ContinueAfterComma.Entry                               ; Handler, адрес из исходной записи
                }
UpperT:         FScriptToken {
                    #54,                                                        ; Symbol, исходный ASCII-код
                    Text.RecomputeTonnage.Entry                                 ; Handler, адрес из исходной записи
                }
UpperM:         FScriptToken {
                    #4D,                                                        ; Symbol, исходный ASCII-код
                    Text.QueueTextAndStopAtLine.Entry                           ; Handler, адрес из исходной записи
                }
LowerM:         FScriptToken {
                    #6D,                                                        ; Symbol, исходный ASCII-код
                    Text.QueueTextCommand.Entry                                 ; Handler, адрес из исходной записи
                }
Caret:          FScriptToken {
                    #5E,                                                        ; Symbol, исходный ASCII-код
                    Text.FinishScript.Entry                                     ; Handler, адрес из исходной записи
                }
Hash:           FScriptToken {
                    #23,                                                        ; Symbol, исходный ASCII-код
                    Text.ContinueAfterHash.Entry                                ; Handler, адрес из исходной записи
                }
UpperW:         FScriptToken {
                    #57,                                                        ; Symbol, исходный ASCII-код
                    Text.RequestFlightTransition.Entry                          ; Handler, адрес из исходной записи
                }
                assert $ == Question + ScriptConst.CommandCount * FScriptToken
                endmodule

                module Operators
Equal:          FScriptToken {
                    #3D,                                                        ; Symbol, исходный ASCII-код
                    Text.CompareEqual.Entry                                     ; Handler, адрес из исходной записи
                }
Multiply:       FScriptToken {
                    #2A,                                                        ; Symbol, исходный ASCII-код
                    Text.MultiplyWithChecks.Entry                               ; Handler, адрес из исходной записи
                }
Plus:           FScriptToken {
                    #2B,                                                        ; Symbol, исходный ASCII-код
                    Text.AddSaturated.Entry                                     ; Handler, адрес из исходной записи
                }
Minus:          FScriptToken {
                    #2D,                                                        ; Symbol, исходный ASCII-код
                    Text.SubtractSaturated.Entry                                ; Handler, адрес из исходной записи
                }
Less:           FScriptToken {
                    #3C,                                                        ; Symbol, исходный ASCII-код
                    Text.CompareLess.Entry                                      ; Handler, адрес из исходной записи
                }
Greater:        FScriptToken {
                    #3E,                                                        ; Symbol, исходный ASCII-код
                    Text.CompareGreater.Entry                                   ; Handler, адрес из исходной записи
                }
NotGreater:     FScriptToken {
                    #5B,                                                        ; Symbol, исходный ASCII-код
                    Text.CompareNotGreater.Entry                                ; Handler, адрес из исходной записи
                }
NotLess:        FScriptToken {
                    #5D,                                                        ; Symbol, исходный ASCII-код
                    Text.CompareNotLess.Entry                                   ; Handler, адрес из исходной записи
                }
And:            FScriptToken {
                    #26,                                                        ; Symbol, исходный ASCII-код
                    Text.AndWords.Entry                                         ; Handler, адрес из исходной записи
                }
Or:             FScriptToken {
                    #21,                                                        ; Symbol, исходный ASCII-код
                    Text.OrWords.Entry                                          ; Handler, адрес из исходной записи
                }
Colon:          FScriptToken {
                    #3A,                                                        ; Symbol, исходный ASCII-код
                    Text.CopyRightOperand.Entry                                 ; Handler, адрес из исходной записи
                }
                assert $ == Equal + ScriptConst.OperatorCount * FScriptToken
                endmodule

                module Fields
LowerC:         FScriptToken {
                    #63,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadCredits.Entry                                      ; Handler, адрес из исходной записи
                }
LowerO:         FScriptToken {
                    #6F,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldLowero.Entry                                  ; Handler, адрес из исходной записи
                }
LowerI:         FScriptToken {
                    #69,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldLoweri.Entry                                  ; Handler, адрес из исходной записи
                }
LowerK:         FScriptToken {
                    #6B,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldLowerk.Entry                                  ; Handler, адрес из исходной записи
                }
LowerR:         FScriptToken {
                    #72,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldLowerr.Entry                                  ; Handler, адрес из исходной записи
                }
LowerJ:         FScriptToken {
                    #6A,                                                        ; Symbol, исходный ASCII-код
                    Text.PushUsedTonnage.Entry                                  ; Handler, адрес из исходной записи
                }
UpperJ:         FScriptToken {
                    #4A,                                                        ; Symbol, исходный ASCII-код
                    Text.PushTonnageCapacity.Entry                              ; Handler, адрес из исходной записи
                }
LowerY:         FScriptToken {
                    #79,                                                        ; Symbol, исходный ASCII-код
                    Text.PushTrue.Entry                                         ; Handler, адрес из исходной записи
                }
LowerN:         FScriptToken {
                    #6E,                                                        ; Symbol, исходный ASCII-код
                    Text.PushFalse.Entry                                        ; Handler, адрес из исходной записи
                }
UpperX:         FScriptToken {
                    #58,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadEventCode.Entry                                    ; Handler, адрес из исходной записи
                }
LowerU:         FScriptToken {
                    #75,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldLoweru.Entry                                  ; Handler, адрес из исходной записи
                }
UpperG:         FScriptToken {
                    #47,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldUpperG.Entry                                  ; Handler, адрес из исходной записи
                }
UpperO:         FScriptToken {
                    #4F,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldUpperO.Entry                                  ; Handler, адрес из исходной записи
                }
UpperI:         FScriptToken {
                    #49,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldUpperI.Entry                                  ; Handler, адрес из исходной записи
                }
UpperK:         FScriptToken {
                    #4B,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldUpperK.Entry                                  ; Handler, адрес из исходной записи
                }
UpperR:         FScriptToken {
                    #52,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldUpperR.Entry                                  ; Handler, адрес из исходной записи
                }
LowerG:         FScriptToken {
                    #67,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldLowerg.Entry                                  ; Handler, адрес из исходной записи
                }
LowerE:         FScriptToken {
                    #65,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldLowere.Entry                                  ; Handler, адрес из исходной записи
                }
LowerM:         FScriptToken {
                    #6D,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldLowerm.Entry                                  ; Handler, адрес из исходной записи
                }
LowerP:         FScriptToken {
                    #70,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldLowerp.Entry                                  ; Handler, адрес из исходной записи
                }
LowerT:         FScriptToken {
                    #74,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldLowert.Entry                                  ; Handler, адрес из исходной записи
                }
OpenParen:      FScriptToken {
                    #28,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldCode28.Entry                                  ; Handler, адрес из исходной записи
                }
Digit1:         FScriptToken {
                    #31,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldCode1.Entry                                   ; Handler, адрес из исходной записи
                }
Digit2:         FScriptToken {
                    #32,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldCode1.Entry                                   ; Handler, адрес из исходной записи
                }
Digit3:         FScriptToken {
                    #33,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldCode1.Entry                                   ; Handler, адрес из исходной записи
                }
Digit4:         FScriptToken {
                    #34,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldCode1.Entry                                   ; Handler, адрес из исходной записи
                }
Digit5:         FScriptToken {
                    #35,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldCode1.Entry                                   ; Handler, адрес из исходной записи
                }
Digit6:         FScriptToken {
                    #36,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldCode1.Entry                                   ; Handler, адрес из исходной записи
                }
Digit7:         FScriptToken {
                    #37,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldCode1.Entry                                   ; Handler, адрес из исходной записи
                }
Digit8:         FScriptToken {
                    #38,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldCode1.Entry                                   ; Handler, адрес из исходной записи
                }
Digit9:         FScriptToken {
                    #39,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldCode1.Entry                                   ; Handler, адрес из исходной записи
                }
Digit0:         FScriptToken {
                    #30,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldCode1.Entry                                   ; Handler, адрес из исходной записи
                }
UpperL:         FScriptToken {
                    #4C,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldUpperL.Entry                                  ; Handler, адрес из исходной записи
                }
LowerL:         FScriptToken {
                    #6C,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldLowerl.Entry                                  ; Handler, адрес из исходной записи
                }
UpperY:         FScriptToken {
                    #59,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldUpperY.Entry                                  ; Handler, адрес из исходной записи
                }
LowerY2:        FScriptToken {
                    #79,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadFieldLowery.Entry                                  ; Handler, адрес из исходной записи
                }
                assert $ == LowerC + ScriptConst.ReaderCount * FScriptToken
                endmodule

                module ShipStock
Threshold:      FScriptToken {
                    #73,                                                        ; Symbol, исходный ASCII-код
                    Text.CheckThresholdSet30.Entry                              ; Handler, адрес из исходной записи
                }
Neighbor:       FScriptToken {
                    #6E,                                                        ; Symbol, исходный ASCII-код
                    Text.HasActiveNeighbor.Entry                                ; Handler, адрес из исходной записи
                }
                assert $ == Threshold + ScriptConst.ShipStockCount * FScriptToken
                endmodule

                module SkimmerStock
Threshold:      FScriptToken {
                    #73,                                                        ; Symbol, исходный ASCII-код
                    Text.CheckThresholdSet14.Entry                              ; Handler, адрес из исходной записи
                }
Neighbor:       FScriptToken {
                    #6E,                                                        ; Symbol, исходный ASCII-код
                    Text.HasSecondActiveNeighbor.Entry                          ; Handler, адрес из исходной записи
                }
                assert $ == Threshold + ScriptConst.SkimStockCount * FScriptToken
                endmodule

                module ShipGear
Price:          FScriptToken {
                    #63,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadStridedWord.Entry                                  ; Handler, адрес из исходной записи
                }
Weight:         FScriptToken {
                    #76,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadStridedByte.Entry                                  ; Handler, адрес из исходной записи
                }
MissingType:    FScriptToken {
                    #73,                                                        ; Symbol, исходный ASCII-код
                    Text.IsShipTypeMissingFromRow.Entry                         ; Handler, адрес из исходной записи
                }
Limit:          FScriptToken {
                    #6B,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadShipEquipmentLimit.Entry                           ; Handler, адрес из исходной записи
                }
                assert $ == Price + ScriptConst.ShipGearCount * FScriptToken
                endmodule

                module SkimmerGear
Price:          FScriptToken {
                    #63,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadSecondaryEquipmentPrice.Entry                      ; Handler, адрес из исходной записи
                }
Weight:         FScriptToken {
                    #76,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadSecondaryEquipmentWeight.Entry                     ; Handler, адрес из исходной записи
                }
MissingType:    FScriptToken {
                    #73,                                                        ; Symbol, исходный ASCII-код
                    Text.IsSkimmerTypeMissingFromRow.Entry                      ; Handler, адрес из исходной записи
                }
Limit:          FScriptToken {
                    #6B,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadSkimmerEquipmentLimit.Entry                        ; Handler, адрес из исходной записи
                }
                assert $ == Price + ScriptConst.SkimGearCount * FScriptToken
                endmodule

                module Cargo
Price:          FScriptToken {
                    #63,                                                        ; Symbol, исходный ASCII-код
                    Text.GetCargoSecondByte.Entry                               ; Handler, адрес из исходной записи
                }
                assert $ == Price + ScriptConst.CargoCount * FScriptToken
                endmodule

                module Market
Price:          FScriptToken {
                    #63,                                                        ; Symbol, исходный ASCII-код
                    Text.GetMarketPrice.Entry                                   ; Handler, адрес из исходной записи
                }
LegalSale:      FScriptToken {
                    #73,                                                        ; Symbol, исходный ASCII-код
                    Text.IsMarketSaleLegal.Entry                                ; Handler, адрес из исходной записи
                }
Load:           FScriptToken {
                    #6D,                                                        ; Symbol, исходный ASCII-код
                    Text.GetIndexedLoad.Entry                                   ; Handler, адрес из исходной записи
                }
                assert $ == Price + ScriptConst.MarketCount * FScriptToken
                endmodule

                module Ships
Price:          FScriptToken {
                    #63,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadStrideFiveWord.Entry                               ; Handler, адрес из исходной записи
                }
Capacity:       FScriptToken {
                    #74,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadStrideFiveByte.Entry                               ; Handler, адрес из исходной записи
                }
SaleField:      FScriptToken {
                    #73,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadShipSaleField.Entry                                ; Handler, адрес из исходной записи
                }
                assert $ == Price + ScriptConst.ShipCount * FScriptToken
                endmodule

                module KeyParts
Major:          FScriptToken {
                    #73,                                                        ; Symbol, исходный ASCII-код
                    Text.GetKeyMajor.Entry                                      ; Handler, адрес из исходной записи
                }
Minor:          FScriptToken {
                    #63,                                                        ; Symbol, исходный ASCII-код
                    Text.GetKeyMinor.Entry                                      ; Handler, адрес из исходной записи
                }
KeySize:        FScriptToken {
                    #75,                                                        ; Symbol, исходный ASCII-код
                    Text.GetKeySize.Entry                                       ; Handler, адрес из исходной записи
                }
                assert $ == Major + ScriptConst.KeyPartCount * FScriptToken
                endmodule

                module KeyCodes
Fingerprint:    FScriptToken {
                    #70,                                                        ; Symbol, исходный ASCII-код
                    Text.GetKeyFingerprint.Entry                                ; Handler, адрес из исходной записи
                }
Region:         FScriptToken {
                    #67,                                                        ; Symbol, исходный ASCII-код
                    Text.GetKeyRegion.Entry                                     ; Handler, адрес из исходной записи
                }
                assert $ == Fingerprint + ScriptConst.KeyCodeCount * FScriptToken
                endmodule

                module Skimmers
Price:          FScriptToken {
                    #63,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadSkimmerPriceField.Entry                            ; Handler, адрес из исходной записи
                }
LoadAddend:     FScriptToken {
                    #76,                                                        ; Symbol, исходный ASCII-код
                    Text.ReadSkimmerLoadAddend.Entry                            ; Handler, адрес из исходной записи
                }
                assert $ == Price + ScriptConst.SkimmerCount * FScriptToken
                endmodule

                module Writers
WordC:          FScriptToken {
                    #63,                                                        ; Symbol, исходный ASCII-код
                    Text.PushWordFieldWriter.Entry                              ; Handler, адрес из исходной записи
                }
ByteU:          FScriptToken {
                    #75,                                                        ; Symbol, исходный ASCII-код
                    Text.PushByteUWriter.Entry                                  ; Handler, адрес из исходной записи
                }
Cargo:          FScriptToken {
                    #67,                                                        ; Symbol, исходный ASCII-код
                    Text.PushCargo7BitWriter.Entry                              ; Handler, адрес из исходной записи
                }
Market:         FScriptToken {
                    #47,                                                        ; Symbol, исходный ASCII-код
                    Text.PushMarket7BitWriter.Entry                             ; Handler, адрес из исходной записи
                }
ShipStock:      FScriptToken {
                    #6F,                                                        ; Symbol, исходный ASCII-код
                    Text.PushEquipmentQuantityWriter.Entry                      ; Handler, адрес из исходной записи
                }
SkimmerStock:   FScriptToken {
                    #69,                                                        ; Symbol, исходный ASCII-код
                    Text.PushSecondQuantityWriter.Entry                         ; Handler, адрес из исходной записи
                }
ByteJ:          FScriptToken {
                    #4A,                                                        ; Symbol, исходный ASCII-код
                    Text.PushByteJWriter.Entry                                  ; Handler, адрес из исходной записи
                }
                assert $ == WordC + ScriptConst.WriterCount * FScriptToken
                endmodule

                module Unary
Resource:       FScriptToken {
                    #74,                                                        ; Symbol, исходный ASCII-код
                    Text.ActivateResourceRecord.Entry                           ; Handler, адрес из исходной записи
                }
ModeP:          FScriptToken {
                    #70,                                                        ; Symbol, исходный ASCII-код
                    Text.WriteIndexedPMode.Entry                                ; Handler, адрес из исходной записи
                }
ModeV:          FScriptToken {
                    #76,                                                        ; Symbol, исходный ASCII-код
                    Text.WriteIndexedVMode.Entry                                ; Handler, адрес из исходной записи
                }
ModeM:          FScriptToken {
                    #6D,                                                        ; Symbol, исходный ASCII-код
                    Text.WriteIndexedMMode.Entry                                ; Handler, адрес из исходной записи
                }
ModeE:          FScriptToken {
                    #65,                                                        ; Symbol, исходный ASCII-код
                    Text.WriteIndexedEMode.Entry                                ; Handler, адрес из исходной записи
                }
SelectShip:     FScriptToken {
                    #4B,                                                        ; Symbol, исходный ASCII-код
                    Text.SetPrimarySelection.Entry                              ; Handler, адрес из исходной записи
                }
SelectSkimmer:  FScriptToken {
                    #52,                                                        ; Symbol, исходный ASCII-код
                    Text.SetSecondarySelection.Entry                            ; Handler, адрес из исходной записи
                }
                assert $ == Resource + ScriptConst.UnaryCount * FScriptToken
                endmodule
                assert $ == #CA67
                endmodule
