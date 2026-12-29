                module QueuedMessageText
                ; документация [печать и выбор строки](../../../Docs/StationPanelTextResources.md#выбор-строки-по-адресу)
                assert $ == #CE19
Entry:          db TextConst.LineFeed                                           ; первый разделитель для DrawQueuedMessagePanel
NoCredits:      incbin "../Resources/QueuedMessages.bin", #0001, #16            ; индекс 0, отказ при нехватке кредитов
                db TextConst.LineFeed
Owned:          incbin "../Resources/QueuedMessages.bin", #0018, #16            ; индекс 1, оснащение уже установлено
                db TextConst.LineFeed
Overload:       incbin "../Resources/QueuedMessages.bin", #002F, #13            ; индекс 2, превышение тоннажа
                db TextConst.LineFeed
Wanted:         incbin "../Resources/QueuedMessages.bin", #0043, #20            ; индекс 3, корабль в розыске
                db TextConst.LineFeed
NoBase:         incbin "../Resources/QueuedMessages.bin", #0064, #20            ; индекс 4, нет объекта для модернизации
                db TextConst.LineFeed
Limit:          incbin "../Resources/QueuedMessages.bin", #0085, #21            ; индекс 5, превышено допустимое количество
                db TextConst.LineFeed
CantInstall:    incbin "../Resources/QueuedMessages.bin", #00A7, #24            ; индекс 6, установка невозможна
                db TextConst.LineFeed
NotSold:        incbin "../Resources/QueuedMessages.bin", #00CC, #2D            ; индекс 7, в этой системе нет продажи
                db TextConst.LineFeed
OutOfStock:     incbin "../Resources/QueuedMessages.bin", #00FA, #0E            ; индекс 8, товара нет в наличии
                db TextConst.LineFeed
Illegal:        incbin "../Resources/QueuedMessages.bin", #0109, #11            ; индекс 9, незаконная сделка и штраф
                db TextConst.CarriageReturn                                     ; перенос внутри того же уведомления
                incbin "../Resources/QueuedMessages.bin", #011B, #27
                db TextConst.LineFeed
AmountLimit:    incbin "../Resources/QueuedMessages.bin", #0143, #2A            ; индекс 10, превышение разрешённой суммы
                db TextConst.LineFeed
Deal:           incbin "../Resources/QueuedMessages.bin", #016E, #16            ; индекс 11, успешная сделка
                db TextConst.LineFeed
Duplicate:      incbin "../Resources/QueuedMessages.bin", #0185, #23            ; индекс 12, уже установлен такой тип
                db TextConst.LineFeed
Evicted:        incbin "../Resources/QueuedMessages.bin", #01A9, #37            ; индекс 13, высылка за неоплату стоянки
                db TextConst.LineFeed
Disarm:         incbin "../Resources/QueuedMessages.bin", #01E1, #18            ; индекс 14, розыск, демонтаж вооружения и штраф
                db TextConst.CarriageReturn                                     ; перенос внутри того же уведомления
                incbin "../Resources/QueuedMessages.bin", #01FA, #51
                db TextConst.CarriageReturn                                     ; перенос внутри того же уведомления
                incbin "../Resources/QueuedMessages.bin", #024C, #35
                db TextConst.LineFeed
Warning:        incbin "../Resources/QueuedMessages.bin", #0282, #62            ; индекс 15, предупреждение полиции и штраф
                db TextConst.CarriageReturn                                     ; перенос внутри того же уведомления
                incbin "../Resources/QueuedMessages.bin", #02E5, #3C
                db TextConst.LineFeed
ContractFine:   incbin "../Resources/QueuedMessages.bin", #0322, #3E            ; индекс 16, штраф за срыв контракта
                db TextConst.CarriageReturn                                     ; перенос внутри того же уведомления
                incbin "../Resources/QueuedMessages.bin", #0361, #3F
                db TextConst.LineFeed
                assert $ == #D1BA
                endmodule
