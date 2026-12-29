                module EquipmentText
                ; документация [печать и выбор строки](../../../Docs/StationPanelTextResources.md#выбор-строки-по-адресу)
                assert $ == #D1BA
Entry:          db TextConst.LineFeed                                           ; первый разделитель для UpdateEquipmentInfo
FuelMRP:        incbin "../Resources/EquipmentDescriptions.bin", #0001, #B1     ; индекс 0, название по индексу, Топливо МРП
                db TextConst.LineFeed
FuelLNP:        incbin "../Resources/EquipmentDescriptions.bin", #00B3, #C3     ; индекс 1, название по индексу, Топливо ЛНП
                db TextConst.LineFeed
Missile1:       incbin "../Resources/EquipmentDescriptions.bin", #0177, #78     ; индекс 2, название по индексу, Ракета рп1
                db TextConst.LineFeed
Missile2:       incbin "../Resources/EquipmentDescriptions.bin", #01F0, #78     ; индекс 3, название по индексу, Ракета рп2
                db TextConst.LineFeed
Mine:           incbin "../Resources/EquipmentDescriptions.bin", #0269, #62     ; индекс 4, название по индексу, Мина
                db TextConst.LineFeed
LaserKsoniks:   incbin "../Resources/EquipmentDescriptions.bin", #02CC, #79     ; индекс 5, название по индексу, Лазер 'Ксоникс'
                db TextConst.LineFeed
LaserKorps:     incbin "../Resources/EquipmentDescriptions.bin", #0346, #96     ; индекс 6, название по индексу, Лазер 'Корпс'
                db TextConst.LineFeed
LaserDineiel:   incbin "../Resources/EquipmentDescriptions.bin", #03DD, #9B     ; индекс 7, название по индексу, Лазер 'Динейел'
                db TextConst.LineFeed
LaserMilenial:  incbin "../Resources/EquipmentDescriptions.bin", #0479, #8F     ; индекс 8, название по индексу, Лазер 'Милениал'
                db TextConst.LineFeed
LaserEpic:      incbin "../Resources/EquipmentDescriptions.bin", #0509, #63     ; индекс 9, название по индексу, Лазер 'Эпик'
                db TextConst.LineFeed
Defence1:       incbin "../Resources/EquipmentDescriptions.bin", #056D, #55     ; индекс 10, название по индексу, Противоракетная Система
                db TextConst.LineFeed
Defence2:       incbin "../Resources/EquipmentDescriptions.bin", #05C3, #3F     ; индекс 11, название по индексу, Противоракетная Система п2
                db TextConst.LineFeed
ShieldDifert:   incbin "../Resources/EquipmentDescriptions.bin", #0603, #54     ; индекс 12, название по индексу, Система Защиты 'Дифёрт'
                db TextConst.LineFeed
ShieldSurface:  incbin "../Resources/EquipmentDescriptions.bin", #0658, #51     ; индекс 13, название по индексу, Система Защиты 'Сёрфейс'
                db TextConst.LineFeed
ShieldSeismis:  incbin "../Resources/EquipmentDescriptions.bin", #06AA, #69     ; индекс 14, название по индексу, Система Защиты 'Сейсмис' с исходным глифом #15 по #D8C9
                db TextConst.LineFeed
BoostReal:      incbin "../Resources/EquipmentDescriptions.bin", #0714, #66     ; индекс 15, название по индексу, Форсаж Движок 'Риал'
                db TextConst.LineFeed
BoostVist:      incbin "../Resources/EquipmentDescriptions.bin", #077B, #54     ; индекс 16, название по индексу, Форсаж Движок 'Вист'
                db TextConst.LineFeed
Neon:           incbin "../Resources/EquipmentDescriptions.bin", #07D0, #14     ; индекс 17, название по индексу, Неон
                db TextConst.LineFeed
Artifact:       incbin "../Resources/EquipmentDescriptions.bin", #07E5, #4E     ; индекс 18, название по индексу, X артефакт
                db TextConst.LineFeed
Tuning:         incbin "../Resources/EquipmentDescriptions.bin", #0834, #1E     ; индекс 19, название по индексу, К-тюнинг
                db TextConst.LineFeed
Beam:           incbin "../Resources/EquipmentDescriptions.bin", #0853, #5F     ; индекс 20, название по индексу, Силовой Луч
                db TextConst.LineFeed
Guidance:       incbin "../Resources/EquipmentDescriptions.bin", #08B3, #4B     ; индекс 21, название по индексу, Система Наведения
                db TextConst.LineFeed
HyperTrack:     incbin "../Resources/EquipmentDescriptions.bin", #08FF, #3E     ; индекс 22, название по индексу, Система Гиперслед
                db TextConst.LineFeed
ReturnSystem:   incbin "../Resources/EquipmentDescriptions.bin", #093E, #9B     ; индекс 23, название по индексу, Система Возврата
                db TextConst.LineFeed
FreeFlight:     incbin "../Resources/EquipmentDescriptions.bin", #09DA, #8C     ; индекс 24, название по индексу, Система Свободного Полета
                db TextConst.LineFeed
FuelScoop:      incbin "../Resources/EquipmentDescriptions.bin", #0A67, #7D     ; индекс 25, название по индексу, Система Забора Топлива
                db TextConst.LineFeed
Additive:       incbin "../Resources/EquipmentDescriptions.bin", #0AE5, #30     ; индекс 26, название по индексу, Присадка к топливу
                db TextConst.LineFeed
Identify:       incbin "../Resources/EquipmentDescriptions.bin", #0B16, #70     ; индекс 27, название по индексу, Идентификатор Целей
                db TextConst.LineFeed
Accelerator:    incbin "../Resources/EquipmentDescriptions.bin", #0B87, #25     ; индекс 28, название по индексу, Система Ус-01
                db TextConst.LineFeed
Cryo:           incbin "../Resources/EquipmentDescriptions.bin", #0BAD, #5F     ; индекс 29, название по индексу, Криогенный Модуль
                db TextConst.LineFeed
AdviceSpace:    db TextConst.Space                                              ; индекс 30, название по индексу, Совет, вместо описания только пробелы
                db TextConst.LineFeed
JokeSpace1:     db TextConst.Space                                              ; индекс 31, название по индексу, Анекдот, вместо описания только пробелы
                db TextConst.LineFeed
JokeSpace2:     db TextConst.Space, TextConst.Space                             ; индекс 32, название по индексу, Анекдот, вместо описания только пробелы
                db TextConst.LineFeed
FuelMRPShort:   incbin "../Resources/EquipmentDescriptions.bin", #0C14, #84     ; индекс 33, начало описания топлива МРП без сведений о расходе
                db TextConst.LineFeed
                assert $ == #DE53
                endmodule
