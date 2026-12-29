                module FuelAndDelivery
                ; документация [строки станции](../../../Docs/StationDetachedText.md)
                ; процедура PrintSecondaryRows передаёт в общий поиск указатель на первый CR
                ; подписи доставки следуют за строкой топлива в том же потоке
                assert $ == #F066
Entry:          db TextConst.CarriageReturn
Fuel:           incbin "../Resources/FuelAndDeliveryLabels.bin", #0001, #0C     ; подпись, Топливо СМРП
                db TextConst.LineFeed
Delivery:       incbin "../Resources/FuelAndDeliveryLabels.bin", #000E, #1A     ; подпись, Доставка грузов ко времени
                db TextConst.CarriageReturn
Star:           incbin "../Resources/FuelAndDeliveryLabels.bin", #0029, #07     ; подпись, Звезда
                db TextConst.Column2
Planet:         incbin "../Resources/FuelAndDeliveryLabels.bin", #0031, #08     ; подпись, Планета
                db TextConst.Column3
Weight:         incbin "../Resources/FuelAndDeliveryLabels.bin", #003A, #04     ; подпись, Вес
                db TextConst.Column4
Time:           incbin "../Resources/FuelAndDeliveryLabels.bin", #003F, #06     ; подпись, Время
                db TextConst.Column5
Price:          incbin "../Resources/FuelAndDeliveryLabels.bin", #0046, #05     ; подпись, Цена
                db TextConst.LineFeed
                assert $ == #F0B2
                endmodule
