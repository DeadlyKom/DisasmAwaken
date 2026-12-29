                module EnvLabels
                ; документация [печать и выбор строки](../../../Docs/StationPanelTextResources.md#выбор-строки-по-адресу)
                assert $ == #DECB
Entry:          db TextConst.CarriageReturn                                     ; первый разделитель для PrintEnvironmentRows
Mouse:          incbin "../Resources/EnvironmentLabels.bin", #0001, #05         ; индекс 0, подпись «Мышка»
                db TextConst.CarriageReturn
Joystick:       incbin "../Resources/EnvironmentLabels.bin", #0007, #08         ; индекс 1, подпись «Джойстик»
                db TextConst.CarriageReturn
Music:          incbin "../Resources/EnvironmentLabels.bin", #0010, #06         ; индекс 2, подпись «Музыка»
                db TextConst.CarriageReturn
Invert:         incbin "../Resources/EnvironmentLabels.bin", #0017, #08         ; индекс 3, подпись «Инверсия»
                db TextConst.CarriageReturn
Up:             incbin "../Resources/EnvironmentLabels.bin", #0020, #05         ; индекс 4, подпись «Вверх»
                db TextConst.CarriageReturn
Down:           incbin "../Resources/EnvironmentLabels.bin", #0026, #04         ; индекс 5, подпись «Вниз»
                db TextConst.CarriageReturn
Left:           incbin "../Resources/EnvironmentLabels.bin", #002B, #05         ; индекс 6, подпись «Влево»
                db TextConst.CarriageReturn
Right:          incbin "../Resources/EnvironmentLabels.bin", #0031, #06         ; индекс 7, подпись «Вправо»
                db TextConst.CarriageReturn
Confirm:        incbin "../Resources/EnvironmentLabels.bin", #0038, #05         ; индекс 8, подпись «Выбор»
                db TextConst.CarriageReturn
Cancel:         incbin "../Resources/EnvironmentLabels.bin", #003E, #06         ; индекс 9, подпись «Отмена»
                db TextConst.CarriageReturn
Ink:            incbin "../Resources/EnvironmentLabels.bin", #0045, #0C         ; индекс 10, подпись «Ink объектов»
                db TextConst.CarriageReturn
Paper:          incbin "../Resources/EnvironmentLabels.bin", #0052, #0E         ; индекс 11, подпись «Paper объектов»
                db TextConst.CarriageReturn
Bright:         incbin "../Resources/EnvironmentLabels.bin", #0061, #0F         ; индекс 12, подпись «Bright объектов»
                db TextConst.LineFeed
                assert $ == #DF3C
                endmodule
