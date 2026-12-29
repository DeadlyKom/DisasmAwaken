                module MarketRules
                ; документация [генерация рынка](../../../Docs/MarketGeneration.md) и [сделки по фиксированным ценам](../../../Docs/MarketGeneration.md#сделки-по-трём-фиксированным-ценам)
                assert $ == #9518
Rule00:         FMarketRule { #13, #01 }                                        ; BasePrice, StockRule
Rule01:         FMarketRule { #14, #01 }                                        ; BasePrice, StockRule
Rule02:         FMarketRule { #5A, #01 }                                        ; BasePrice, StockRule
Rule03:         FMarketRule { #15, #01 }                                        ; BasePrice, StockRule
Rule04:         FMarketRule { #5F, #01 }                                        ; BasePrice, StockRule
Rule05:         FMarketRule { #11, #01 }                                        ; BasePrice, StockRule
Rule06:         FMarketRule { #1B, #02 }                                        ; BasePrice, StockRule
Rule07:         FMarketRule { #1C, #02 }                                        ; BasePrice, StockRule
Rule08:         FMarketRule { #12, #02 }                                        ; BasePrice, StockRule
Rule09:         FMarketRule { #1E, #00 }                                        ; BasePrice, StockRule
Rule10:         FMarketRule { #3C, #01 }                                        ; BasePrice, StockRule
Rule11:         FMarketRule { #41, #01 }                                        ; BasePrice, StockRule
Rule12:         FMarketRule { #46, #01 }                                        ; BasePrice, StockRule
Rule13:         FMarketRule { #50, #01 }                                        ; BasePrice, StockRule
Rule14:         FMarketRule { #37, #01 }                                        ; BasePrice, StockRule
Rule15:         FMarketRule { #48, #02 }                                        ; BasePrice, StockRule
Rule16:         FMarketRule { #43, #01 }                                        ; BasePrice, StockRule
Rule17:         FMarketRule { #50, #01 }                                        ; BasePrice, StockRule
Rule18:         FMarketRule { #64, #01 }                                        ; BasePrice, StockRule
Rule19:         FMarketRule { #78, #01 }                                        ; BasePrice, StockRule
Rule20:         FMarketRule { #6E, #02 }                                        ; BasePrice, StockRule
Rule21:         FMarketRule { #50, #01 }                                        ; BasePrice, StockRule
Rule22:         FMarketRule { #7D, #02 }                                        ; BasePrice, StockRule
Rule23:         FMarketRule { #8C, #03 }                                        ; BasePrice, StockRule
Rule24:         FMarketRule { #82, #03 }                                        ; BasePrice, StockRule
Rule25:         FMarketRule { #78, #03 }                                        ; BasePrice, StockRule
Rule26:         FMarketRule { #AA, #03 }                                        ; BasePrice, StockRule
Rule27:         FMarketRule { #E6, #03 }                                        ; уникумы, BasePrice задаёт цену 230, генератор пропускает StockRule
Rule28:         FMarketRule { #F0, #00 }                                        ; технологии, BasePrice задаёт цену 240, генератор пропускает StockRule
Rule29:         FMarketRule { #FA, #00 }                                        ; артефакты, BasePrice задаёт цену 250, генератор пропускает StockRule
TrailingZero:   db #00                                                          ; отдельный байт после правил, генератор рынка не читает
                assert $ == #9555
                endmodule
