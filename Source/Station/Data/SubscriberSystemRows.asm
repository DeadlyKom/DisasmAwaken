                module SubscriberRows
                ; документация [строки станции](../../../Docs/StationDetachedText.md)
                ; в каждой строке за кодом второй колонки следует название системы
                ; номера строк не задают соответствие с маркерами карты
                assert $ == #E0E4
NameCaption:    incbin "../Resources/SubscriberSystemRows.bin", #0000, #0D      ; подпись, Имя абонента
                db TextConst.Column2
SysCaption:     incbin "../Resources/SubscriberSystemRows.bin", #000E, #08      ; подпись, Система
                db TextConst.CarriageReturn, TextConst.CarriageReturn, TextConst.LineFeed
Grek:           incbin "../Resources/SubscriberSystemRows.bin", #0019, #09      ; абонент, Петр Грек
                db TextConst.Column2
GrekSystem:     incbin "../Resources/SubscriberSystemRows.bin", #0023, #04      ; система, Миир
                db TextConst.CarriageReturn, TextConst.LineFeed
Vorsin:         incbin "../Resources/SubscriberSystemRows.bin", #0029, #0E      ; абонент, Алексей Ворсин
                db TextConst.Column2
VorsinSystem:   incbin "../Resources/SubscriberSystemRows.bin", #0038, #04      ; система, Пика
                db TextConst.CarriageReturn, TextConst.LineFeed
Gromov:         incbin "../Resources/SubscriberSystemRows.bin", #003E, #0E      ; абонент, Николай Громов
                db TextConst.Column2
GromovSystem:   incbin "../Resources/SubscriberSystemRows.bin", #004D, #04      ; система, Сули
                db TextConst.CarriageReturn, TextConst.LineFeed
Simonov:        incbin "../Resources/SubscriberSystemRows.bin", #0053, #0D      ; абонент, Борис Симонов
                db TextConst.Column2
SimonovSystem:  incbin "../Resources/SubscriberSystemRows.bin", #0061, #04      ; система, Лолэ
                db TextConst.CarriageReturn, TextConst.LineFeed
Eremeev:        incbin "../Resources/SubscriberSystemRows.bin", #0067, #0E      ; абонент, Сергей Еремеев
                db TextConst.Column2
EremeevSystem:  incbin "../Resources/SubscriberSystemRows.bin", #0076, #06      ; система, Редиво
                db TextConst.CarriageReturn, TextConst.LineFeed
Pokrovsky:      incbin "../Resources/SubscriberSystemRows.bin", #007E, #12      ; абонент, Евгений Покровский
                db TextConst.Column2
PokrovskySystem:incbin "../Resources/SubscriberSystemRows.bin", #0091, #06      ; система, Каалис
                db TextConst.CarriageReturn, TextConst.LineFeed
Oporsky:        incbin "../Resources/SubscriberSystemRows.bin", #0099, #11      ; абонент, Григорий Опорский
                db TextConst.Column2
OporskySystem:  incbin "../Resources/SubscriberSystemRows.bin", #00AB, #05      ; система, Амиго
                db TextConst.CarriageReturn, TextConst.LineFeed
Smirnov:        incbin "../Resources/SubscriberSystemRows.bin", #00B2, #0F      ; абонент, Дмитрий Смирнов
                db TextConst.Column2
SmirnovSystem:  incbin "../Resources/SubscriberSystemRows.bin", #00C2, #05      ; система, Руокр
                db TextConst.CarriageReturn, TextConst.LineFeed
Ruslov:         incbin "../Resources/SubscriberSystemRows.bin", #00C9, #0D      ; абонент, Максим Руслов
                db TextConst.Column2
RuslovSystem:   incbin "../Resources/SubscriberSystemRows.bin", #00D7, #07      ; система, Ювегацз
                db TextConst.CarriageReturn, TextConst.LineFeed
Khlopotin:      incbin "../Resources/SubscriberSystemRows.bin", #00E0, #0E      ; абонент, Вадим Хлопотин
                db TextConst.Column2
KhlopotinSystem:incbin "../Resources/SubscriberSystemRows.bin", #00EF, #06      ; система, Пикасо
                db TextConst.CarriageReturn, TextConst.LineFeed
Bordov:         incbin "../Resources/SubscriberSystemRows.bin", #00F7, #0E      ; абонент, Виталий Бордов
                db TextConst.Column2
BordovSystem:   incbin "../Resources/SubscriberSystemRows.bin", #0106, #04      ; система, Тера
                db TextConst.CarriageReturn, TextConst.LineFeed
Zemersky:       incbin "../Resources/SubscriberSystemRows.bin", #010C, #12      ; абонент, Владимир Земерский
                db TextConst.Column2
ZemerskySystem: incbin "../Resources/SubscriberSystemRows.bin", #011F, #06      ; система, Аргона
                db TextConst.CarriageReturn, TextConst.LineFeed
Tipovsky:       incbin "../Resources/SubscriberSystemRows.bin", #0127, #0F      ; абонент, Денис Типовский
                db TextConst.Column2
TipovskySystem: incbin "../Resources/SubscriberSystemRows.bin", #0137, #04      ; система, Цоки
                db TextConst.CarriageReturn, TextConst.LineFeed
Vorozhin:       incbin "../Resources/SubscriberSystemRows.bin", #013D, #0D      ; абонент, Павел Ворожин
                db TextConst.Column2
VorozhinSystem: incbin "../Resources/SubscriberSystemRows.bin", #014B, #06      ; система, Резера
                db TextConst.CarriageReturn, TextConst.LineFeed
Rimanov:        incbin "../Resources/SubscriberSystemRows.bin", #0153, #0E      ; абонент, Кирил Риманов`
                db TextConst.Column2
RimanovSystem:  incbin "../Resources/SubscriberSystemRows.bin", #0162, #06      ; система, Рубина
                db TextConst.CarriageReturn, TextConst.LineFeed
Efremov:        incbin "../Resources/SubscriberSystemRows.bin", #016A, #0C      ; абонент, Иван Ефремов
                db TextConst.Column2
EfremovSystem:  incbin "../Resources/SubscriberSystemRows.bin", #0177, #06      ; система, Ипраби
                ; перевод строки LF лежит в начале DecodedMessages по #E262
                db TextConst.CarriageReturn
                assert $ == #E262
                endmodule
