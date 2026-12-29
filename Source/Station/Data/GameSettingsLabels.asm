                module FlightLabels
                ; документация [печать и выбор строки](../../../Docs/StationPanelTextResources.md#выбор-строки-по-адресу)
                assert $ == #DF3C
Entry:          db TextConst.CarriageReturn                                     ; первый разделитель для PrintGameSettingsRows
Mouse:          incbin "../Resources/GameSettingsLabels.bin", #0001, #05        ; индекс 0, подпись «Мышка»
                db TextConst.CarriageReturn
Up:             incbin "../Resources/GameSettingsLabels.bin", #0007, #05        ; индекс 1, подпись «Вверх»
                db TextConst.CarriageReturn
Down:           incbin "../Resources/GameSettingsLabels.bin", #000D, #04        ; индекс 2, подпись «Вниз»
                db TextConst.CarriageReturn
Left:           incbin "../Resources/GameSettingsLabels.bin", #0012, #05        ; индекс 3, подпись «Влево»
                db TextConst.CarriageReturn
Right:          incbin "../Resources/GameSettingsLabels.bin", #0018, #06        ; индекс 4, подпись «Вправо»
                db TextConst.CarriageReturn
RollLeft:       incbin "../Resources/GameSettingsLabels.bin", #001F, #0A        ; индекс 5, подпись «Влево крен»
                db TextConst.CarriageReturn
RollRight:      incbin "../Resources/GameSettingsLabels.bin", #002A, #0B        ; индекс 6, подпись «Вправо крен»
                db TextConst.CarriageReturn
Laser:          incbin "../Resources/GameSettingsLabels.bin", #0036, #05        ; индекс 7, подпись «Лазер»
                db TextConst.CarriageReturn
Faster:         incbin "../Resources/GameSettingsLabels.bin", #003C, #0E        ; индекс 8, подпись «Набор скорости»
                db TextConst.CarriageReturn
Slower:         incbin "../Resources/GameSettingsLabels.bin", #004B, #0E        ; индекс 9, подпись «Сброс скорости»
                db TextConst.CarriageReturn
Computer:       incbin "../Resources/GameSettingsLabels.bin", #005A, #12        ; индекс 10, подпись «Бортовой компьютер»
                db TextConst.CarriageReturn
Target:         incbin "../Resources/GameSettingsLabels.bin", #006D, #10        ; индекс 11, подпись «Наведение ракеты»
                db TextConst.CarriageReturn
ReleaseTarget:  incbin "../Resources/GameSettingsLabels.bin", #007E, #10        ; индекс 12, подпись «Забыть наведения»
                db TextConst.CarriageReturn
Launch1:        incbin "../Resources/GameSettingsLabels.bin", #008F, #0D        ; индекс 13, подпись «Пуск ракеты 1»
                db TextConst.CarriageReturn
Launch2:        incbin "../Resources/GameSettingsLabels.bin", #009D, #0D        ; индекс 14, подпись «Пуск ракеты 2»
                db TextConst.CarriageReturn
Launch3:        incbin "../Resources/GameSettingsLabels.bin", #00AB, #0D        ; индекс 15, подпись «Пуск ракеты 3»
                db TextConst.CarriageReturn
Boost:          incbin "../Resources/GameSettingsLabels.bin", #00B9, #06        ; индекс 16, подпись «Форсаж»
                db TextConst.CarriageReturn
FreeFlight:     incbin "../Resources/GameSettingsLabels.bin", #00C0, #19        ; индекс 17, подпись «Система свободного полета»
                db TextConst.CarriageReturn
Guidance:       incbin "../Resources/GameSettingsLabels.bin", #00DA, #11        ; индекс 18, подпись «Система наведения»
                db TextConst.CarriageReturn
ReturnSystem:   incbin "../Resources/GameSettingsLabels.bin", #00EC, #10        ; индекс 19, подпись «Система возврата»
                db TextConst.CarriageReturn
Beam:           incbin "../Resources/GameSettingsLabels.bin", #00FD, #0C        ; индекс 20, подпись «Силовой лучь»
                db TextConst.CarriageReturn
Defence:        incbin "../Resources/GameSettingsLabels.bin", #010A, #17        ; индекс 21, подпись «Противоракетная система»
                db TextConst.CarriageReturn
DropCargo:      incbin "../Resources/GameSettingsLabels.bin", #0122, #10        ; индекс 22, подпись «Сброс контейнера»
                db TextConst.CarriageReturn
DropMine:       incbin "../Resources/GameSettingsLabels.bin", #0133, #0A        ; индекс 23, подпись «Сброс мины»
                db TextConst.CarriageReturn
HyperJump:      incbin "../Resources/GameSettingsLabels.bin", #013E, #0C        ; индекс 24, подпись «Гиперпереход»
                db TextConst.CarriageReturn
Neon:           incbin "../Resources/GameSettingsLabels.bin", #014B, #0F        ; индекс 25, подпись «Включение неона»
                db TextConst.CarriageReturn
ChangeView:     incbin "../Resources/GameSettingsLabels.bin", #015B, #15        ; индекс 26, подпись «Передний и задний вид»
                db TextConst.CarriageReturn
Radiation:      incbin "../Resources/GameSettingsLabels.bin", #0171, #18        ; индекс 27, подпись «Защита от косм.излучений»
                db TextConst.CarriageReturn
Blank28:        db TextConst.Space                                              ; индекс 28, пустая подпись, пробел сохраняет строку
                db TextConst.CarriageReturn
Blank29:        db TextConst.Space                                              ; индекс 29, пустая подпись, пробел сохраняет строку
                db TextConst.CarriageReturn
Blank30:        db TextConst.Space                                              ; индекс 30, пустая подпись, пробел сохраняет строку
                db TextConst.CarriageReturn
Blank31:        db TextConst.Space                                              ; индекс 31, пустая подпись, пробел сохраняет строку
                db TextConst.CarriageReturn
Blank32:        db TextConst.Space                                              ; индекс 32, пустая подпись, пробел сохраняет строку
                db TextConst.CarriageReturn
Blank33:        db TextConst.Space                                              ; индекс 33, пустая подпись, пробел сохраняет строку
                db TextConst.CarriageReturn
Blank34:        db TextConst.Space                                              ; индекс 34, пустая подпись, пробел сохраняет строку
                db TextConst.CarriageReturn
Blank35:        db TextConst.Space                                              ; индекс 35, пустая подпись, пробел сохраняет строку
                db TextConst.CarriageReturn
Blank36:        db TextConst.Space                                              ; индекс 36, пустая подпись, пробел сохраняет строку
                db TextConst.CarriageReturn
Blank37:        db TextConst.Space                                              ; индекс 37, пустая подпись, пробел сохраняет строку
                db TextConst.CarriageReturn
Blank38:        db TextConst.Space                                              ; индекс 38, пустая подпись, пробел сохраняет строку
                db TextConst.CarriageReturn
Blank39:        db TextConst.Space                                              ; индекс 39, пустая подпись, пробел сохраняет строку
                db TextConst.CarriageReturn
Blank40:        db TextConst.Space                                              ; индекс 40, пустая подпись, пробел сохраняет строку
                db TextConst.CarriageReturn
Blank41:        db TextConst.Space                                              ; индекс 41, пустая подпись, пробел сохраняет строку
                db TextConst.CarriageReturn
Blank42:        db TextConst.Space                                              ; индекс 42, пустая подпись, пробел сохраняет строку
                db TextConst.LineFeed
                assert $ == #E0E4
                endmodule
