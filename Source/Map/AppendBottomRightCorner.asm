                module Map
                module AppendBottomRightCorner
                ; документация [Map](../../Docs/FunctionDetails/Map.md)
                ; подробный разбор [самостоятельные входы, точные флаги, байтовый курсор и специальный стековый кадр](../../Docs/ClipTail.md)
                ; -----------------------------------------
                ; условное добавление нижнего правого угла окна
                ; исходная запись 7, файловые смещения #1AD1..#1ADB
                ; In:
                ;   пара угла находится в изменяемом LD DE, исходно Min=0, Max=255, после D0C3 равна параметрам окна
                ;   MapClipState.CornerBlock по DE3A разрешает углы только при нуле, ненулевое значение блокирует запись
                ;   MapClipWork.OutputSize содержит байтовое смещение в MapClipState.Output, страница F9 доступна для записи
                ; Out:
                ;   при CornerBlock!=0 основные HL, DE, BC сохранены, A=CornerBlock, F соответствует AND A, Carry=0
                ;   при CornerBlock=0 добавлена пара X=MaxX, Y=MaxY через AppendSecondClipPoint.FromDE
                ;   после добавления HL=F900|новый OutputSize, DE содержит эту пару, BC сохранён
                ;   AF содержит A=новый OutputSize, F соответствует второму INC L, Carry=0, размер оборачивается по модулю 256
                ;   HL', DE', BC', AF', IX, IY, I, IM и IFF сохранены, SP обычного возврата равен входному SP+2
                ;   R получает 3 M1 при ненулевом CornerBlock и 15 M1 при добавлении угла
                ; Corrupt:
                ;   HL, DE, AF при записи, AF при блокировке, R
                ; Note:
                ;   MinX, MinY, MaxX, MaxY описывают операнды, [обе фазы исполнения](../../Docs/MapRuntimeProfiles.md) проверены отдельно
                ;   процедура не устанавливает и не сбрасывает CornerBlock, смысл всех внешних фаз его заполнения ещё разбирается
                ; -----------------------------------------
                ; проверка разрешения добавлять угол в текущей фазе отсечения
Entry:          LD A, (MapClipState.CornerBlock)
                AND A
                RET NZ                                                          ; выход, если CornerBlock ненулевой, выходной список не менять

                ; подготовка изменяемой пары X, Y этого угла в E, D
                assert $ + 1 == MapClipState.CornerBottomR
                LD DE, #FFFF
                ; продолжение в общем писателе двух байтов без нового адреса возврата
                JP Map.AppendSecondClipPoint.FromDE

                endmodule
                endmodule
