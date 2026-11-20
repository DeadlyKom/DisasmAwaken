                module ActionPlayerPanelWord
                ; Документация [исходное объявление PLAYER](../../../Docs/ActionPanelPhysicalData.md#архивное-объявление-player)
                assert $ == #A78D
                ; -----------------------------------------
                ; исходная физическая запись Initial
Initial:        FArchivedPlayerPanelWord {
                    #0000                                                       ; Value, слово PLAYER по A78D после ActionPanelEvents.Value.Flags, текущий потребитель неизвестен
                }
                assert $ == #A78F
                endmodule
