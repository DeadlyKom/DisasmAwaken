                module ActionPlayerPanelWord
                ; документация [исходное объявление PLAYER](../../../Docs/ActionPanelPhysicalData.md#архивное-объявление-player)
                ; условный читатель [две фазы при прямом IX=PLAYER](../../../Docs/ActionPanelPhysicalData.md#слово-player-как-две-фазы-при-прямом-входе)
                ; адресные совпадения [границы инструкций и авторские данные](../../../Docs/ActionPanelPhysicalData.md#буквальные-адреса-соседних-полей-в-четырёх-редакциях)
                assert $ == #A78D
                ; -----------------------------------------
                ; исходная физическая запись Initial
Initial:        FArchivedPlayerPanelWord {
                    #0000                                                       ; Value, при прямом IX=PLAYER байты задают фазу 0 и фазу 1 с поправкой 128, самостоятельное штатное назначение не установлено
                }
                assert $ == #A78F
                endmodule
