                module ActionPlayerPanelType
                ; Документация [исходное объявление PLAYER](../../../Docs/ActionPanelPhysicalData.md#архивное-объявление-player)
                ; Документация [прежняя роль позиции Byte0 в SPACE](../../../Docs/ActionPanelPhysicalData.md#статус-игрока-в-space-и-его-перенос-из-записи-player)
                ; Условные писатели [создание груза при повреждённом маркере](../../../Docs/ActionPanelPhysicalData.md#записи-при-повреждённом-маркере-массива)
                assert $ == #A791
                ; -----------------------------------------
                ; исходная физическая запись Initial
Initial:        FArchivedPlayerPanelType {
                    #00,                                                        ; Byte0, условная запись через BC либо параметр Unknown11 при обработке PLAYER как груза, штатное назначение неизвестно
                    #FF,                                                        ; TypeCode, полный класс игрока, большой эффект выбирает маску и допуск дочерних записей
                    #00                                                         ; Byte2, при обработке PLAYER как груза получает EffectReserve=#14, штатное назначение неизвестно
                }
                assert $ == #A794
                endmodule
