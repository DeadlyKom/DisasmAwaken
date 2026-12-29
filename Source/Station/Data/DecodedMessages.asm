                module DecodedMessageText
                ; документация [печать и выбор строки](../../../Docs/StationPanelTextResources.md#выбор-строки-по-адресу)
                assert $ == #E262
Entry:          db TextConst.LineFeed                                           ; начальный LF, он же конец списка абонентов
Zeta:           incbin "../Resources/DecodedMessages.bin", #0001, #22           ; индекс 0, расшифрована система Дзета-43/78-Д
                db TextConst.LineFeed
Transmission:   incbin "../Resources/DecodedMessages.bin", #0024, #A7           ; индекс 1, предупреждение из сообщения прошлых поколений
                db TextConst.LineFeed
                assert $ == #E32E
                endmodule
