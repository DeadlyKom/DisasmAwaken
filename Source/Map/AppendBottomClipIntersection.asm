                module Map
                module AppendBottomClipIntersection
                ; документация [Map](../../Docs/FunctionDetails/Map.md)
                ; подробный разбор [полный и кэшированный входы, старое деление и точный байтовый выход](../../Docs/ClipIntersections.md)
                ; -----------------------------------------
                ; добавление пересечения с нижней границей окна в выходной список
                ; исходная запись 7, файловые смещения #19A9..#19F3
                ; In:
                ;   MinX, MinY, MaxX, MaxY обозначают изменяемые операнды границ, исходно 0, 0, 255, 255
                ;   после D0C3 они равны параметрам установщика, сравнение младшего Y с 192 остаётся неизменным
                ;   MapClipWork.FirstPoint и SecondPoint содержат координаты, KARTA выбран
                ;   делитель (SecondPoint.Y-FirstPoint.Y) modulo 65536 ненулевой, действует ограничение частного DivideSigned32To16
                ;   полный Entry сначала вызывает ComputeBottomClipProduct, UseProduct требует заранее правильного BottomProduct
                ;   для UseProduct BC является исходным контекстом деления, AF - исходный F передаёт Carry альтернативному набору делителя
                ;   IXH для UseProduct сохраняется делением, полный Entry может предварительно изменить IX через умножение
                ;   OutputSize является байтовым смещением, оба адресуемых байта страницы MapClipState.Output доступны для записи
                ; Out:
                ;   деление получает 32-битный BottomProduct и разность Y2-Y1 с исходными знаками и оборачиванием
                ;   к частному прибавлено FirstPoint.X modulo 65536, затем координата преобразована в выходной байт
                ;   для X, отрицательное слово даёт MinX, неотрицательное с ненулевым H даёт MaxX, иначе сохраняется L
                ;   в выходной список записаны два байта X=рассчитанный байт, Y=MaxY
                ;   HL=F900 OR новый OutputSize, DE содержит FirstPoint.Xhigh в D и выходной Xbyte в E при неотрицательном X, при отрицательном DE=FirstPoint.X
                ;   BC соответствует DivideSigned32To16, его исходный BC берётся от ComputeBottomClipProduct либо от вызывающего UseProduct
                ;   A и OutputSize равны (прежний OutputSize+2) modulo 256, F от второго INC L с сохранённым Carry ветви преобразования
                ;   Carry равен 0 во всех ветвях X
                ;   HL', DE', BC' сохранены, AF' соответствует DivideSigned32To16 с Carry от F перед начальным EX AF, AF'
                ;   IXH сохраняет вход делителя, IXL равно числу отрицательных аргументов деления минус один по модулю 256
                ;   IY, I и IFF сохранены, SP обычного возврата равен входному SP+2
                ; Corrupt:
                ;   HL, DE, BC, AF, AF', IX, SP, R, два байта MapClipState.Output и MapClipWork.OutputSize
                ;   BottomProduct только на полном Entry, до шести временных байтов CPU-стека на Entry либо два на UseProduct
                ; Note:
                ;   обе фазы проверены отдельно, [изменяемые операнды](../../Docs/MapRuntimeProfiles.md)
                ;   UseProduct находится сразу после трёхбайтового CALL и не пересчитывает произведение, оба входа используют обычный адрес возврата
                ;   деление сохраняет свои исходные особенности отрицательных значений, переставлять или упрощать формулу нельзя
                ;   в вертикальных пересечениях положительный старший байт Y не проверяется отдельно, допустимый младший байт может обернуть большое положительное Y
                ;   первый и второй выходные байты адресуются через INC L, переход размера через FF не меняет страницу F9
                ;   полный Entry изменяет только свой слот произведения, UseProduct сохраняет все слоты, координаты и ClipCodes точек не меняются
                ;   выходные флаги относятся к размеру списка и преобразованию байта, они не являются статусом геометрического принятия сегмента
                ; -----------------------------------------
                ; расчёт собственного произведения перед последовательным входом UseProduct
Entry:          CALL Map.ComputeBottomClipProduct.Entry
                ; загрузка младшего слова кэшированного произведения в A и альтернативный A для деления
UseProduct:     LD A, (MapClipWork.BottomProduct.LowWord)
                EX AF, AF'
                LD A, (MapClipWork.BottomProduct.LowWord + 1)
                LD HL, (MapClipWork.SecondPoint.Y)
                LD DE, (MapClipWork.FirstPoint.Y)
                ; очистка Carry перед расчётом полной разности координат для делителя
                OR A
                ; расчёт знакового делителя с исходным 16-битным оборачиванием
                SBC HL, DE
                EX DE, HL
                LD HL, (MapClipWork.BottomProduct.HighWord)
                ; вычисление частного настоящим DivideSigned32To16 с его исходной обработкой знаков
                CALL Map.DivideSigned32To16.Entry
                LD DE, (MapClipWork.FirstPoint.X)
                ; прибавление исходной координаты первой точки к частному по модулю 65536
                ADD HL, DE
                ; проверка старшей части рассчитанной координаты перед преобразованием в выходной байт
                LD A, H
                AND A
                JR Z, Map.AppendBottomClipIntersection.StoreX                   ; переход, если старший X равен нулю, сохранить младший X без верхнего насыщения

                JP P, Map.AppendBottomClipIntersection.ClampHighX               ; переход, если старший X положителен и ненулевой, ограничить X значением MaxX

                ; чтение текущего байтового смещения для добавления двухбайтовой выходной точки
                LD A, (MapClipWork.OutputSize)
                LD L, A
                LD H, MapClipConst.OutputPage
                ; выбор изменяемой границы MinX, исходное значение операнда сохранено
                assert $ + 1 == MapClipState.BottomMinX
                LD (HL), MapClipConst.MinCoordinate
                ; продвижение к байту Y той же выходной точки
                INC L
                ; выбор изменяемой границы MaxY, исходное значение операнда сохранено
                assert $ + 1 == MapClipState.BottomYWithMinX
                LD (HL), MapClipConst.ExcludedEnd
                ; расчёт следующего байтового размера с оборачиванием внутри страницы F9
                INC L
                LD A, L
                ; обновление OutputSize после записи двух байтов без проверки ёмкости страницы
                LD (MapClipWork.OutputSize), A
                RET

                ; выбор изменяемой границы MaxX, исходное значение операнда сохранено
                assert $ + 1 == MapClipState.BottomMaxX
ClampHighX:     LD L, MapClipConst.ExcludedEnd
                ; сохранение выходного X после нормированного ограничения
StoreX:         LD E, L
                ; чтение текущего байтового смещения для добавления двухбайтовой выходной точки
                LD A, (MapClipWork.OutputSize)
                LD L, A
                LD H, MapClipConst.OutputPage
                ; запись X выходной точки, значение рассчитанного байта E
                LD (HL), E
                ; продвижение к байту Y той же выходной точки
                INC L
                ; выбор изменяемой границы MaxY, исходное значение операнда сохранено
                assert $ + 1 == MapClipState.BottomYWithX
                LD (HL), MapClipConst.ExcludedEnd
                ; расчёт следующего байтового размера с оборачиванием внутри страницы F9
                INC L
                LD A, L
                ; обновление OutputSize после записи двух байтов без проверки ёмкости страницы
                LD (MapClipWork.OutputSize), A
                RET

                endmodule
                endmodule
