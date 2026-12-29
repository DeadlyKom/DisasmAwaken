                module InterfaceDrawList
                ; список рисователей с ограничителем #0101, соответствует архивному Sur1 по формату
                ; документация [список и граница хвоста](../../../Docs/Rendering.md#список-рисователей)
                assert $ == #F3DE
PlayerStatus:   FDrawListEntry { Station.DrawPlayerStatus.Entry }               ; Handler, панель состояния игрока
GalaxyNews:     FDrawListEntry { Station.DrawGalaxyNewsButton.Entry }           ; Handler, кнопка галактических новостей
GalaxyMap:      FDrawListEntry { Station.DrawGalaxyMapButton.Entry }            ; Handler, кнопка карты галактики
Contracts:      FDrawListEntry { Station.DrawContractPanelsButton.Entry }       ; Handler, кнопка контрактов
Trade:          FDrawListEntry { Station.DrawTradePanelsButton.Entry }          ; Handler, кнопка торговли
Equipment:      FDrawListEntry { Station.DrawEquipmentPanelsButton.Entry }      ; Handler, кнопка оснащения
ShipControl:    FDrawListEntry { Station.DrawShipControl.Entry }                ; Handler, управление кораблём
Launch:         FDrawListEntry { Station.DrawLaunchButton.Entry }               ; Handler, кнопка вылета
Help:           FDrawListEntry { Station.DrawHelpButton.Entry }                 ; Handler, кнопка справки
Welcome:        FDrawListEntry { Station.DrawWelcomePanel.Entry }               ; Handler, панель приветствия
End:            FDrawListEntry { #0101 }                                        ; Handler, старший байт #01 завершает обход
                assert $ == #F3F4
                endmodule
