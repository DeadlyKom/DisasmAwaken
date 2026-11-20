                module InterfaceDrawList
                ; Список рисователей с ограничителем #0101, соответствует архивному Sur1 по формату
                ; Документация [список и граница хвоста](../../../Docs/Rendering.md#список-рисователей)
                DW @Station.DrawPlayerStatus.Entry
                DW @Station.DrawGalaxyNewsButton.Entry
                DW @Station.DrawGalaxyMapButton.Entry
                DW @Station.DrawContractPanelsButton.Entry
                DW @Station.DrawTradePanelsButton.Entry
                DW @Station.DrawEquipmentPanelsButton.Entry
                DW @Station.DrawShipControl.Entry
                DW @Station.DrawLaunchButton.Entry
                DW @Station.DrawHelpButton.Entry
                DW @Station.DrawWelcomePanel.Entry
End:            DW #0101                                                        ; ограничитель списка обработчиков
                endmodule
