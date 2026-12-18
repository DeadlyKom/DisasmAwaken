                module Map
                module SetupMapRasterWindow
                ; документация [Map](../../Docs/FunctionDetails/Map.md)
                ; подробный разбор [69 изменяемых байтов и проверенные профили потребителей](../../Docs/MapRuntimeProfiles.md)
                ; -----------------------------------------
                ; настройка границ отсечения, половин размеров и крайних адресов растрового окна
                ; исходная запись 7, файловые смещения #10C3..#11AB
                ; In:
                ;   HL - H=MaxY, L=MaxX, DE - D=MinY, E=MinX, параметры беззнаковые байты
                ;   MapScreenTables по EE00, EF00 и F000 построены, банк KARTA выбран и доступен для самомодификации
                ;   исходный код, четыре угловые пары и все 69 назначений записей доступны, минимумы и максимумы не проверяются
                ;   IRQ не вмешиваются, адрес обычного возврата не перекрывает 69 назначений записей
                ; Out:
                ;   четыре угла получают пары MinX/MaxX и MinY/MaxY, произведения и выходные пересечения получают соответствующие границы
                ;   пороги классификатора равны (MaxX+1)&FF и (MaxY+1)&FF, сравнение младшего Y с 192 в пересечениях не меняется
                ;   HalfX=((MaxX+1)&FF) SHR 1, HalfY=(((MaxY+1)&FF) SHR 1) OR (80 при HalfX<2)
                ;   операнды растрового ядра получают HalfX, HalfX-2 modulo 256, HalfY, MaxY и MaxX+1 modulo 256
                ;   MapState.UpperRow=RowHigh[0]:RowLow[0], LowerRow=RowHigh[(MaxY+1)&FF]:RowLow[(MaxY+1)&FF]
                ;   левые колонки получают ColumnByte[0], правые и колонки поиска получают ColumnByte[MaxX]
                ;   HL=F000+MaxX, DE=MapState.UpperRow, BC - B сохранён, C=MaxX
                ;   AF - A=ColumnByte[MaxX], F=B0 OR ((MaxY+1)&1)
                ;   HL', DE', BC', AF', IX, IY, I, IM и IFF сохранены, SP обычного возврата равен входному SP+2
                ; Corrupt:
                ;   HL, DE, BC только C, AF, R, 69 байтов операндов и состояния окна
                ; Note:
                ;   R меняется за 102 M1, младшие семь битов увеличены на 102 по модулю 128, бит 7 сохраняется
                ;   собственных записей CPU-стека нет, RET снимает обычный адрес возврата
                ;   после SUB 2 перенос не сбрасывается перед RRA для HalfY, при HalfX<2 он устанавливает бит 7
                ;   проверены все пары максимальных границ при Min=0 и все пары минимальных границ при MaxX=239, MaxY=175
                ;   механика настройки не доказывает корректность произвольного прямоугольника, классификатор не сдвигает нижний предел с нуля
                ;   вызов из станционного действия установлен по [новым входам интерфейса](../../Docs/StationEventActions.md)
                ;   точный каталог назначений, модели потребителей и их ограничения приведены в [фазах исполнения](../../Docs/MapRuntimeProfiles.md)
                ;   эта процедура не выполняет рисование и не устанавливает режим четырёх изменяемых JR хвостов дуги
                ; -----------------------------------------
                ; обновление изменяемых пар нижнего правого и верхнего левого углов из входных HL и DE
Entry:          LD (MapClipState.CornerBottomR), HL
                LD (MapClipState.CornerTopLeft), DE
                ; перестановка только X между двумя парами для нижнего левого и верхнего правого углов
                LD A, L
                LD L, E
                LD E, A
                ; обновление двух оставшихся пар углов без изменения исходных значений Y
                LD (MapClipState.CornerBottomL), HL
                LD (MapClipState.CornerTopRight), DE
                ; выбор MaxY для нижнего произведения и значений насыщения выходных пересечений
                LD A, H
                LD (MapClipState.ProductBottomY), A
                LD (MapClipState.BottomYWithMinX), A
                LD (MapClipState.BottomYWithX), A
                LD (MapClipState.LeftMaxY), A
                LD (MapClipState.RightMaxY), A
                ; расчёт исключённого порога Y как MaxY+1 по модулю 256
                INC A
                LD (MapClipState.StopY), A
                ; выбор MinY для верхнего произведения и нижнего насыщения отрицательных Y
                LD A, D
                LD (MapClipState.ProductTopY), A
                LD (MapClipState.TopYWithMinX), A
                LD (MapClipState.TopYWithX), A
                LD (MapClipState.LeftMinY), A
                LD (MapClipState.RightMinY), A
                ; выбор MaxX для правого произведения и положительного насыщения X
                LD A, E
                LD (MapClipState.ProductRightX), A
                LD (MapClipState.TopMaxX), A
                LD (MapClipState.BottomMaxX), A
                LD (MapClipState.RightXAtMaxY), A
                LD (MapClipState.RightXAtMinY), A
                LD (MapClipState.RightXWithY), A
                ; расчёт исключённого порога X как MaxX+1 по модулю 256
                INC A
                LD (MapClipState.StopX), A
                ; выбор MinX для левого произведения и отрицательного насыщения X
                LD A, L
                LD (MapClipState.ProductLeftX), A
                LD (MapClipState.TopMinX), A
                LD (MapClipState.BottomMinX), A
                LD (MapClipState.LeftXAtMaxY), A
                LD (MapClipState.LeftXAtMinY), A
                LD (MapClipState.LeftXWithY), A
                ; расчёт индекса исключённой нижней строки, H=(MaxY+1)&FF
                INC H
                ; восстановление MaxY только в A для изменяемых ограничений растрового ядра
                LD A, H
                DEC A
                LD (MapArcState.MaxY), A
                LD (MapArcPatch.LeftStartMaxY), A
                LD (MapArcPatch.RightStartMaxY), A
                ; расчёт оборачиваемого MaxX+1 для двух ограничений ядра дуги
                LD A, E
                INC A
                LD (MapArcPatch.OutsideWidth), A
                LD (MapArcPatch.FarCornerWidth), A
                ; сброс переноса перед делением оборачиваемой ширины пополам
                OR A
                ; расчёт HalfX без входного переноса, значение размножается по рабочим операндам
                RRA
                LD (MapArcPatch.HalfXEdgeBias), A
                LD (MapArcState.ReferenceX), A
                LD (MapArcPatch.CenterHalfX), A
                LD (MapArcPatch.NearHalfX), A
                LD (MapArcPatch.FarHalfX), A
                LD (MapArcPatch.OutsideHalfX), A
                LD (MapArcPatch.CornerHalfX), A
                LD (MapArcPatch.HalfXWideBack), A
                LD (MapArcPatch.HalfXFarBack), A
                LD (MapArcPatch.HalfXRestore), A
                LD (MapArcPatch.HalfXNearBack), A
                LD (MapArcState.HalfXSquare), A
                LD (MapArcState.HalfXLimit), A
                LD (MapArcPatch.HalfXLeftStart), A
                ; расчёт HalfX-2 по модулю 256, заём намеренно остаётся входом следующего RRA
                SUB #02
                LD (MapArcPatch.FarEdgeBias), A
                LD (MapArcPatch.LimitBias), A
                LD (MapArcPatch.OneEdgeBias), A
                ; расчёт HalfY из оборачиваемого MaxY+1 и переноса сравнения HalfX с двумя
                LD A, H
                RRA
                LD (MapArcState.HalfY), A
                LD (MapArcPatch.HalfYCompare), A
                LD (MapArcPatch.OutsideHalfY), A
                LD (MapArcPatch.CornerHalfY), A
                ; сохранение MaxX в C для заключительного обращения к таблице колонок
                LD C, E
                ; поиск адреса исключённой нижней строки по двум разнесённым таблицам
                LD L, H
                LD H, MapMarkerConst.RowHighPage
                LD D, (HL)
                INC H
                LD E, (HL)
                ; обновление MapState.LowerRow без добавления горизонтальной колонки
                LD (MapState.LowerRow), DE
                ; поиск адреса верхней строки с индексом ноль независимо от MinY
                LD HL, #EE00
                LD D, (HL)
                INC H
                LD E, (HL)
                ; выбор страницы ColumnByte и нулевого X для левых колонок
                INC H
                LD L, #00
                ; обновление MapState.UpperRow без горизонтальной колонки
                LD (MapState.UpperRow), DE
                ; чтение ColumnByte[0] и обновление трёх левых операндов OR
                LD A, (HL)
                LD (MapArcPatch.ArcLeftColumn), A
                LD (MapArcPatch.PrepLeftColumn), A
                LD (MapArcPatch.SpanLeftColumn), A
                ; чтение ColumnByte[MaxX] и обновление правых колонок и обоих поисков строки
                LD L, C
                LD A, (HL)
                LD (MapArcPatch.ArcRightColumn), A
                LD (MapArcPatch.PrepRightColumn), A
                LD (MapArcPatch.SeekUpColumn), A
                LD (MapArcPatch.SeekDownColumn), A
                RET

                endmodule
                endmodule
