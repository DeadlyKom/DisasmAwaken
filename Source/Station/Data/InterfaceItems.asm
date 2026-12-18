                module InterfaceItems
                ; исходная таблица #F0FD, шаг FInterfaceItem равен #10
                ; во всех 46 исходных Flags бит 3 сброшен, пять установленных собственных писателей меняют только бит 0.
                ; произвольные косвенные и стековые писатели этим свойством не исключаются.
                ; документация [исходные значения и локальный инвариант](../../../Docs/ItemToggle.md#исходные-flags-и-локальное-сохранение-бита-3)
Item00:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #80,                                                        ; FInterfaceItem.Flags, флаг, код группы #80, обычный контур, обычная форма указателя
                    #00,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleStatusPanelAction.Entry,                      ; FInterfaceItem.EventHandler
                    #00,                                                        ; FInterfaceItem.SavedX
                    #17,                                                        ; FInterfaceItem.SavedY
                    #1B,                                                        ; FInterfaceItem.SavedWidth
                    #01,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawPlayerStatus.Entry,                             ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item01:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #80,                                                        ; FInterfaceItem.Flags, флаг, код группы #80, обычный контур, обычная форма указателя
                    #00,                                                        ; FInterfaceItem.TextIndex
                    Station.IgnoreCounterEvent.Entry,                           ; FInterfaceItem.EventHandler
                    #1B,                                                        ; FInterfaceItem.SavedX
                    #17,                                                        ; FInterfaceItem.SavedY
                    #05,                                                        ; FInterfaceItem.SavedWidth
                    #01,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawStationCounter.Entry,                           ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item02:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #40,                                                        ; FInterfaceItem.Flags, флаг, код группы #40, обычный контур, обычная форма указателя
                    #01,                                                        ; FInterfaceItem.TextIndex
                    Station.InstallGalaxyNewsCallback.Entry,                    ; FInterfaceItem.EventHandler
                    #0A,                                                        ; FInterfaceItem.SavedX
                    #13,                                                        ; FInterfaceItem.SavedY
                    #05,                                                        ; FInterfaceItem.SavedWidth
                    #02,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawGalaxyNewsButton.Entry,                         ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item03:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #40,                                                        ; FInterfaceItem.Flags, флаг, код группы #40, обычный контур, обычная форма указателя
                    #02,                                                        ; FInterfaceItem.TextIndex
                    Station.InstallMapPanelsCallback.Entry,                     ; FInterfaceItem.EventHandler
                    #02,                                                        ; FInterfaceItem.SavedX
                    #13,                                                        ; FInterfaceItem.SavedY
                    #04,                                                        ; FInterfaceItem.SavedWidth
                    #02,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawGalaxyMapButton.Entry,                          ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item04:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #40,                                                        ; FInterfaceItem.Flags, флаг, код группы #40, обычный контур, обычная форма указателя
                    #03,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleContractsControl.Entry,                       ; FInterfaceItem.EventHandler
                    #05,                                                        ; FInterfaceItem.SavedX
                    #15,                                                        ; FInterfaceItem.SavedY
                    #05,                                                        ; FInterfaceItem.SavedWidth
                    #02,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawContractPanelsButton.Entry,                     ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item05:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #40,                                                        ; FInterfaceItem.Flags, флаг, код группы #40, обычный контур, обычная форма указателя
                    #04,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleTradeControl.Entry,                           ; FInterfaceItem.EventHandler
                    #06,                                                        ; FInterfaceItem.SavedX
                    #13,                                                        ; FInterfaceItem.SavedY
                    #04,                                                        ; FInterfaceItem.SavedWidth
                    #02,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawTradePanelsButton.Entry,                        ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item06:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #40,                                                        ; FInterfaceItem.Flags, флаг, код группы #40, обычный контур, обычная форма указателя
                    #05,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleEquipmentControl.Entry,                       ; FInterfaceItem.EventHandler
                    #0F,                                                        ; FInterfaceItem.SavedX
                    #14,                                                        ; FInterfaceItem.SavedY
                    #06,                                                        ; FInterfaceItem.SavedWidth
                    #03,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawEquipmentPanelsButton.Entry,                    ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item07:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #40,                                                        ; FInterfaceItem.Flags, флаг, код группы #40, обычный контур, обычная форма указателя
                    #07,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleShipControl.Entry,                            ; FInterfaceItem.EventHandler
                    #0A,                                                        ; FInterfaceItem.SavedX
                    #15,                                                        ; FInterfaceItem.SavedY
                    #05,                                                        ; FInterfaceItem.SavedWidth
                    #02,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawShipControl.Entry,                              ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item08:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #40,                                                        ; FInterfaceItem.Flags, флаг, код группы #40, обычный контур, обычная форма указателя
                    #09,                                                        ; FInterfaceItem.TextIndex
                    Station.PrepareFlightTransition.Entry,                      ; FInterfaceItem.EventHandler
                    #01,                                                        ; FInterfaceItem.SavedX
                    #15,                                                        ; FInterfaceItem.SavedY
                    #04,                                                        ; FInterfaceItem.SavedWidth
                    #02,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawLaunchButton.Entry,                             ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item09:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #40,                                                        ; FInterfaceItem.Flags, флаг, код группы #40, обычный контур, обычная форма указателя
                    #15,                                                        ; FInterfaceItem.TextIndex
                    Station.InstallHelpPanelsCallback.Entry,                    ; FInterfaceItem.EventHandler
                    #00,                                                        ; FInterfaceItem.SavedX
                    #13,                                                        ; FInterfaceItem.SavedY
                    #02,                                                        ; FInterfaceItem.SavedWidth
                    #02,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawHelpButton.Entry,                               ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item10:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #21,                                                        ; FInterfaceItem.Flags, флаг, код группы #20, внутренний контур
                    #14,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleQueuedMessageHover.Entry,                     ; FInterfaceItem.EventHandler
                    #07,                                                        ; FInterfaceItem.SavedX
                    #05,                                                        ; FInterfaceItem.SavedY
                    #12,                                                        ; FInterfaceItem.SavedWidth
                    #08,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawQueuedMessagePanel.Entry,                       ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item11:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #01,                                                        ; FInterfaceItem.Flags, флаг, код группы #00, внутренний контур
                    #03,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleGalaxyMapHover.Entry,                         ; FInterfaceItem.EventHandler
                    #0B,                                                        ; FInterfaceItem.SavedX
                    #00,                                                        ; FInterfaceItem.SavedY
                    #15,                                                        ; FInterfaceItem.SavedWidth
                    #0F,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawMapPanel.Entry,                                 ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item12:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #60,                                                        ; FInterfaceItem.Flags, флаг, код группы #60, обычный контур, обычная форма указателя
                    #0E,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleStoredPointToggle.Entry,                      ; FInterfaceItem.EventHandler
                    #0B,                                                        ; FInterfaceItem.SavedX
                    #0F,                                                        ; FInterfaceItem.SavedY
                    #05,                                                        ; FInterfaceItem.SavedWidth
                    #02,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawStoredPointToggle.Entry,                        ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item13:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #60,                                                        ; FInterfaceItem.Flags, флаг, код группы #60, обычный контур, обычная форма указателя
                    #0F,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleSecondaryPointToggle.Entry,                   ; FInterfaceItem.EventHandler
                    #10,                                                        ; FInterfaceItem.SavedX
                    #0F,                                                        ; FInterfaceItem.SavedY
                    #05,                                                        ; FInterfaceItem.SavedWidth
                    #02,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawSecondaryPointToggle.Entry,                     ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item14:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #60,                                                        ; FInterfaceItem.Flags, флаг, код группы #60, обычный контур, обычная форма указателя
                    #10,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleSecondaryClear.Entry,                         ; FInterfaceItem.EventHandler
                    #10,                                                        ; FInterfaceItem.SavedX
                    #11,                                                        ; FInterfaceItem.SavedY
                    #05,                                                        ; FInterfaceItem.SavedWidth
                    #02,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawClearRouteButton.Entry,                         ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item15:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #60,                                                        ; FInterfaceItem.Flags, флаг, код группы #60, обычный контур, обычная форма указателя
                    #11,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleStoredPointCycle.Entry,                       ; FInterfaceItem.EventHandler
                    #0B,                                                        ; FInterfaceItem.SavedX
                    #11,                                                        ; FInterfaceItem.SavedY
                    #05,                                                        ; FInterfaceItem.SavedWidth
                    #02,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawStoredPointCycleButton.Entry,                   ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item16:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #60,                                                        ; FInterfaceItem.Flags, флаг, код группы #60, обычный контур, обычная форма указателя
                    #12,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleSecondaryCursor.Entry,                        ; FInterfaceItem.EventHandler
                    #10,                                                        ; FInterfaceItem.SavedX
                    #13,                                                        ; FInterfaceItem.SavedY
                    #05,                                                        ; FInterfaceItem.SavedWidth
                    #02,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawRoutePositionButton.Entry,                      ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item17:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #60,                                                        ; FInterfaceItem.Flags, флаг, код группы #60, обычный контур, обычная форма указателя
                    #13,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleCurrentMapCenter.Entry,                       ; FInterfaceItem.EventHandler
                    #0B,                                                        ; FInterfaceItem.SavedX
                    #13,                                                        ; FInterfaceItem.SavedY
                    #05,                                                        ; FInterfaceItem.SavedWidth
                    #02,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawCurrentMapCenterButton.Entry,                   ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item18:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #60,                                                        ; FInterfaceItem.Flags, флаг, код группы #60, обычный контур, обычная форма указателя
                    #14,                                                        ; FInterfaceItem.TextIndex
                    Station.InstallContractMapCallback.Entry,                   ; FInterfaceItem.EventHandler
                    #0B,                                                        ; FInterfaceItem.SavedX
                    #15,                                                        ; FInterfaceItem.SavedY
                    #05,                                                        ; FInterfaceItem.SavedWidth
                    #02,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawContractButton.Entry,                           ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item19:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #01,                                                        ; FInterfaceItem.Flags, флаг, код группы #00, внутренний контур
                    #0D,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleSystemInfoHover.Entry,                        ; FInterfaceItem.EventHandler
                    #00,                                                        ; FInterfaceItem.SavedX
                    #00,                                                        ; FInterfaceItem.SavedY
                    #0B,                                                        ; FInterfaceItem.SavedWidth
                    #17,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawSystemInfoPanel.Entry,                          ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item20:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #02,                                                        ; FInterfaceItem.Flags, флаг, код группы #00, обычный контур, запрет нижней формы и изменения размеров по флагу
                    #0E,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleSystemMapHover.Entry,                         ; FInterfaceItem.EventHandler
                    #15,                                                        ; FInterfaceItem.SavedX
                    #0F,                                                        ; FInterfaceItem.SavedY
                    #09,                                                        ; FInterfaceItem.SavedWidth
                    #09,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawVariantPanel.Entry,                             ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item21:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #60,                                                        ; FInterfaceItem.Flags, флаг, код группы #60, обычный контур, обычная форма указателя
                    #28,                                                        ; FInterfaceItem.TextIndex
                    Station.InstallFlightButtonCallback.Entry,                  ; FInterfaceItem.EventHandler
                    #10,                                                        ; FInterfaceItem.SavedX
                    #15,                                                        ; FInterfaceItem.SavedY
                    #05,                                                        ; FInterfaceItem.SavedWidth
                    #02,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawFlightButton.Entry,                             ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item22:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #01,                                                        ; FInterfaceItem.Flags, флаг, код группы #00, внутренний контур
                    #0F,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleHelpIndexHover.Entry,                         ; FInterfaceItem.EventHandler
                    #00,                                                        ; FInterfaceItem.SavedX
                    #00,                                                        ; FInterfaceItem.SavedY
                    #0B,                                                        ; FInterfaceItem.SavedWidth
                    #0A,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawHelpContents.Entry,                             ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item23:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #01,                                                        ; FInterfaceItem.Flags, флаг, код группы #00, внутренний контур
                    #10,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleHelpTextHover.Entry,                          ; FInterfaceItem.EventHandler
                    #0B,                                                        ; FInterfaceItem.SavedX
                    #00,                                                        ; FInterfaceItem.SavedY
                    #15,                                                        ; FInterfaceItem.SavedWidth
                    #13,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawHelpText.Entry,                                 ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item24:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #01,                                                        ; FInterfaceItem.Flags, флаг, код группы #00, внутренний контур
                    #02,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleDecodedMessageHover.Entry,                    ; FInterfaceItem.EventHandler
                    #08,                                                        ; FInterfaceItem.SavedX
                    #03,                                                        ; FInterfaceItem.SavedY
                    #10,                                                        ; FInterfaceItem.SavedWidth
                    #10,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawDecodedMessagePanel.Entry,                      ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item25:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #01,                                                        ; FInterfaceItem.Flags, флаг, код группы #00, внутренний контур
                    #11,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleShipListHover.Entry,                          ; FInterfaceItem.EventHandler
                    #00,                                                        ; FInterfaceItem.SavedX
                    #00,                                                        ; FInterfaceItem.SavedY
                    #08,                                                        ; FInterfaceItem.SavedWidth
                    #0A,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawModelListPanel.Entry,                           ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item26:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #01,                                                        ; FInterfaceItem.Flags, флаг, код группы #00, внутренний контур
                    #13,                                                        ; FInterfaceItem.TextIndex
                    Station.IgnoreModelPreviewHover.Entry,                      ; FInterfaceItem.EventHandler
                    #15,                                                        ; FInterfaceItem.SavedX
                    #00,                                                        ; FInterfaceItem.SavedY
                    #0B,                                                        ; FInterfaceItem.SavedWidth
                    #0C,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawShipPreview.Entry,                              ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item27:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #01,                                                        ; FInterfaceItem.Flags, флаг, код группы #00, внутренний контур
                    #12,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleModelDescriptionHover.Entry,                  ; FInterfaceItem.EventHandler
                    #08,                                                        ; FInterfaceItem.SavedX
                    #00,                                                        ; FInterfaceItem.SavedY
                    #0D,                                                        ; FInterfaceItem.SavedWidth
                    #15,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawModelDescriptionPanel.Entry,                    ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item28:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #70,                                                        ; FInterfaceItem.Flags, флаг, код группы #60, обычный контур, обычная форма указателя, запрещено переключение контура
                    #0A,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleShipSaleButton.Entry,                         ; FInterfaceItem.EventHandler
                    #00,                                                        ; FInterfaceItem.SavedX
                    #0A,                                                        ; FInterfaceItem.SavedY
                    #05,                                                        ; FInterfaceItem.SavedWidth
                    #02,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawSaleModeButton.Entry,                           ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item29:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #71,                                                        ; FInterfaceItem.Flags, флаг, код группы #60, внутренний контур, обычная форма указателя, запрещено переключение контура
                    #0B,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleShipPurchaseButton.Entry,                     ; FInterfaceItem.EventHandler
                    #00,                                                        ; FInterfaceItem.SavedX
                    #0C,                                                        ; FInterfaceItem.SavedY
                    #05,                                                        ; FInterfaceItem.SavedWidth
                    #02,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawPurchaseModeButton.Entry,                       ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item30:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #60,                                                        ; FInterfaceItem.Flags, флаг, код группы #60, обычный контур, обычная форма указателя
                    #16,                                                        ; FInterfaceItem.TextIndex
                    Station.InstallShipTradeCallback.Entry,                     ; FInterfaceItem.EventHandler
                    #00,                                                        ; FInterfaceItem.SavedX
                    #0E,                                                        ; FInterfaceItem.SavedY
                    #05,                                                        ; FInterfaceItem.SavedWidth
                    #02,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawShipTradeConfirmButton.Entry,                   ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item31:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #01,                                                        ; FInterfaceItem.Flags, флаг, код группы #00, внутренний контур
                    #04,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleMissionHover.Entry,                           ; FInterfaceItem.EventHandler
                    #06,                                                        ; FInterfaceItem.SavedX
                    #0A,                                                        ; FInterfaceItem.SavedY
                    #0B,                                                        ; FInterfaceItem.SavedWidth
                    #04,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawMissionOfferName.Entry,                         ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item32:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #01,                                                        ; FInterfaceItem.Flags, флаг, код группы #00, внутренний контур
                    #04,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleContractHover.Entry,                          ; FInterfaceItem.EventHandler
                    #06,                                                        ; FInterfaceItem.SavedX
                    #0F,                                                        ; FInterfaceItem.SavedY
                    #11,                                                        ; FInterfaceItem.SavedWidth
                    #08,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawMissionConditions.Entry,                        ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item33:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #60,                                                        ; FInterfaceItem.Flags, флаг, код группы #60, обычный контур, обычная форма указателя
                    #06,                                                        ; FInterfaceItem.TextIndex
                    Station.InstallMissionOfferCallback.Entry,                  ; FInterfaceItem.EventHandler
                    #17,                                                        ; FInterfaceItem.SavedX
                    #14,                                                        ; FInterfaceItem.SavedY
                    #06,                                                        ; FInterfaceItem.SavedWidth
                    #03,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawNewMissionOfferButton.Entry,                    ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item34:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #01,                                                        ; FInterfaceItem.Flags, флаг, код группы #00, внутренний контур
                    #05,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleTradePanelHover.Entry,                        ; FInterfaceItem.EventHandler
                    #00,                                                        ; FInterfaceItem.SavedX
                    #00,                                                        ; FInterfaceItem.SavedY
                    #19,                                                        ; FInterfaceItem.SavedWidth
                    #13,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawTradePanel.Entry,                               ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item35:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #60,                                                        ; FInterfaceItem.Flags, флаг, код группы #60, обычный контур, обычная форма указателя
                    #0D,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleSellControl.Entry,                            ; FInterfaceItem.EventHandler
                    #19,                                                        ; FInterfaceItem.SavedX
                    #00,                                                        ; FInterfaceItem.SavedY
                    #05,                                                        ; FInterfaceItem.SavedWidth
                    #03,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawSellControl.Entry,                              ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item36:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #70,                                                        ; FInterfaceItem.Flags, флаг, код группы #60, обычный контур, обычная форма указателя, запрещено переключение контура
                    #0A,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleEquipmentSaleButton.Entry,                    ; FInterfaceItem.EventHandler
                    #1B,                                                        ; FInterfaceItem.SavedX
                    #00,                                                        ; FInterfaceItem.SavedY
                    #05,                                                        ; FInterfaceItem.SavedWidth
                    #02,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawEquipmentSale.Entry,                            ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item37:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #71,                                                        ; FInterfaceItem.Flags, флаг, код группы #60, внутренний контур, обычная форма указателя, запрещено переключение контура
                    #0B,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleEquipmentPurchaseButton.Entry,                ; FInterfaceItem.EventHandler
                    #1B,                                                        ; FInterfaceItem.SavedX
                    #02,                                                        ; FInterfaceItem.SavedY
                    #05,                                                        ; FInterfaceItem.SavedWidth
                    #02,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawEquipmentPurchase.Entry,                        ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item38:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #01,                                                        ; FInterfaceItem.Flags, флаг, код группы #00, внутренний контур
                    #06,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleEquipmentListHover.Entry,                     ; FInterfaceItem.EventHandler
                    #00,                                                        ; FInterfaceItem.SavedX
                    #00,                                                        ; FInterfaceItem.SavedY
                    #19,                                                        ; FInterfaceItem.SavedWidth
                    #10,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawEquipmentList.Entry,                            ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item39:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #01,                                                        ; FInterfaceItem.Flags, флаг, код группы #00, внутренний контур
                    #0C,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleEquipmentInfoHover.Entry,                     ; FInterfaceItem.EventHandler
                    #00,                                                        ; FInterfaceItem.SavedX
                    #10,                                                        ; FInterfaceItem.SavedY
                    #20,                                                        ; FInterfaceItem.SavedWidth
                    #07,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawEquipmentInfo.Entry,                            ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item40:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #26,                                                        ; FInterfaceItem.Flags, флаг, код группы #20, обычный контур, запрет верхней формы и перемещения по флагу, запрет нижней формы и изменения размеров по флагу
                    #00,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleContextMenuHover.Entry,                       ; FInterfaceItem.EventHandler
                    #08,                                                        ; FInterfaceItem.SavedX
                    #02,                                                        ; FInterfaceItem.SavedY
                    #09,                                                        ; FInterfaceItem.SavedWidth
                    #09,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawContextMenu.Entry,                              ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item41:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #01,                                                        ; FInterfaceItem.Flags, флаг, код группы #00, внутренний контур
                    #0A,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleEnvironmentHover.Entry,                       ; FInterfaceItem.EventHandler
                    #05,                                                        ; FInterfaceItem.SavedX
                    #02,                                                        ; FInterfaceItem.SavedY
                    #0B,                                                        ; FInterfaceItem.SavedWidth
                    #0C,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawEnvironmentPanel.Entry,                         ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item42:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #01,                                                        ; FInterfaceItem.Flags, флаг, код группы #00, внутренний контур
                    #0B,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleGameSettingsHover.Entry,                      ; FInterfaceItem.EventHandler
                    #05,                                                        ; FInterfaceItem.SavedX
                    #02,                                                        ; FInterfaceItem.SavedY
                    #11,                                                        ; FInterfaceItem.SavedWidth
                    #0C,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawGameSettings.Entry,                             ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item43:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #26,                                                        ; FInterfaceItem.Flags, флаг, код группы #20, обычный контур, запрет верхней формы и перемещения по флагу, запрет нижней формы и изменения размеров по флагу
                    #00,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleSaveSlotHover.Entry,                          ; FInterfaceItem.EventHandler
                    #05,                                                        ; FInterfaceItem.SavedX
                    #07,                                                        ; FInterfaceItem.SavedY
                    #07,                                                        ; FInterfaceItem.SavedWidth
                    #06,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawSaveSlotPanel.Entry,                            ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item44:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #26,                                                        ; FInterfaceItem.Flags, флаг, код группы #20, обычный контур, запрет верхней формы и перемещения по флагу, запрет нижней формы и изменения размеров по флагу
                    #00,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleLoadSlotHover.Entry,                          ; FInterfaceItem.EventHandler
                    #10,                                                        ; FInterfaceItem.SavedX
                    #07,                                                        ; FInterfaceItem.SavedY
                    #07,                                                        ; FInterfaceItem.SavedWidth
                    #06,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawLoadSlotPanel.Entry,                            ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
Item45:         FInterfaceItem {
                    #00,                                                        ; FInterfaceItem.X
                    #00,                                                        ; FInterfaceItem.Y
                    #00,                                                        ; FInterfaceItem.Width
                    #00,                                                        ; FInterfaceItem.Height
                    #03,                                                        ; FInterfaceItem.Flags, флаг, код группы #00, внутренний контур, запрет нижней формы и изменения размеров по флагу
                    #15,                                                        ; FInterfaceItem.TextIndex
                    Station.HandleWelcomeHover.Entry,                           ; FInterfaceItem.EventHandler
                    #06,                                                        ; FInterfaceItem.SavedX
                    #06,                                                        ; FInterfaceItem.SavedY
                    #14,                                                        ; FInterfaceItem.SavedWidth
                    #07,                                                        ; FInterfaceItem.SavedHeight
                    Station.DrawWelcomePanel.Entry,                             ; FInterfaceItem.DrawHandler
                    #0000                                                       ; FInterfaceItem.Reserved
                }
End:            DB #80                                                          ; ограничитель таблицы элементов
                endmodule
