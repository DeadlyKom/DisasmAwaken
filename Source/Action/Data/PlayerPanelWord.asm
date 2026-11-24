                module ActionPlayerPanelWord
                ; Документация [исходное объявление PLAYER](../../../Docs/ActionPanelPhysicalData.md#архивное-объявление-player)
                ; Условный читатель [две фазы при прямом IX=PLAYER](../../../Docs/ActionPanelPhysicalData.md#слово-player-как-две-фазы-при-прямом-входе)
                assert $ == #A78D
                ; -----------------------------------------
                ; исходная физическая запись Initial
Initial:        FArchivedPlayerPanelWord {
                    #0000                                                       ; Value, при прямом IX=PLAYER байты задают фазу 0 и фазу 1 с поправкой 128, самостоятельное штатное назначение не установлено
                }
                assert $ == #A78F
                endmodule
