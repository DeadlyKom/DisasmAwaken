                module ActionContextIndex
                ; документация [локальные поля контекста](../../../Docs/ActionLocalContextPhysicalData.md)
                ; выбор и перенос индекса [проверены после гиперперехода](../../../Docs/ActionWideVectors.md#записи-выбранные-ключом-системы-в-полёте).
                assert $ == #9BCA
                ; -----------------------------------------
                ; исходная физическая запись Value
Value:          FContextPublishIndex {
                    #02                                                         ; PlanetIndex, исходный индекс до восстановления выбранного ключа
                }
                assert $ == #9BCB
                endmodule
