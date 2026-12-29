                module ArchiveEngine
                module ShowViewport
                ; документация [полный фон кадра](../../Docs/Scene1PixelPairs.md#полный-фон-кадра)
                ; договор и проверка [регистры и стоимость окна](../../Docs/Scene1PixelPairs.md#полный-договор-вывода-окна)
                ; -----------------------------------------
                ; вывод рабочего окна сцены снизу вверх в теневой экран
                ; In:
                ;   регистры числовых аргументов не задают, действует договор настроенного SelectPage
                ;   ViewColumn равен 7700+X при X=0..58, VerticalOffset задаёт Y=0..11, RowBytes=92
                ;   исходная сцена содержит 203 строки, AdvanceSource в CopyViewportRows равен 60
                ;   источник окна по #7700..#BFF3 находится в фиксированной RAM, подготовленные копии в страницах 13 и 14 отдельно сверены
                ;   назначение выбранной страницы не меняет источник, код или CPU-стек, IRQ и NMI не вмешиваются
                ;   под входным SP доступны четыре байта для Pentagon, шесть для Scorpion либо десять для ATM-2, внешнее слово возврата доступно
                ; Out:
                ;   HL - P+176*92+17, DE - C731, где P=ViewColumn+92*VerticalOffset
                ;   BC - 005A, AF - A=0, F=44 OR (v AND 08) OR ((v AND 02)<<4), v является последним скопированным байтом
                ; флаг, S/H/N/C сброшены, Z/PV установлены, P/V относится к ненулевому BC после LDI
                ;   HL', DE', BC' сохранены, AF'=C790, IX и IY сохранены, I, IM и IFF сохранены
                ;   перенесены 5844 байта растра, в строках индикаторов сохранены боковые столбцы
                ;   SelectPage получает код 7, CurrentCode=7, MeterGapSource=P+167*92, атрибуты не меняются
                ;   SP после RET равен входному SP плюс 2, под входным SP остаются слова C000 и 49CC в порядке от нижнего адреса
                ;   старший бит R сохраняется, младшие семь бит увеличены по модулю 128 на 13457+popcount(Y) для Pentagon
                ;   для Scorpion приращение равно 13454+popcount(Y), для ATM-2 равно 13465+popcount(Y)
                ; Corrupt:
                ;   HL, DE, BC, AF, AF', R, SP, растр назначения, MeterGapSource, CurrentCode, отображение страницы и временная рамка стека
                ; Note:
                ;   v читается по P+176*92+16, возвращаемый HL относится к верхней двухбайтовой вставке между индикаторами
                ;   общая стоимость равна 13436+popcount(Y)+M1(SelectPage) и 108044+6*popcount(Y)+T(SelectPage) без внешнего CALL
                ;   базовые такты равны 108181+6*popcount(Y) для Pentagon, 108192+6*popcount(Y) для Scorpion, 108290+6*popcount(Y) для ATM-2
                ;   [все три селектора](../../Docs/Scene1PixelPairs.md#полный-вывод-окна-с-тремя-селекторами) проверены по 708 штатным положениям каждый, аппаратные задержки памяти не учитываются
                ; -----------------------------------------
                ; вычисление начала окна из выбранных строки и столбца в фиксированной RAM
Entry:          LD A, ArchiveEngineConst.ScreenPage
                CALL ArchiveEngine.SelectPage.Entry
                LD A, (ArchiveEngineScene.View.VerticalOffset)
                LD DE, (ArchiveEngineScene.View.RowBytes)
                CALL ArchiveEngine.MultiplyByteWord.Entry
                LD DE, (ArchiveEngineScene.View.ViewColumn)
                ADD HL, DE
                LD DE, ArchiveEngineConst.ScreenBottom

                ; перенос двадцати групп по восемь строк, счётчик групп хранится в AF'
                LD A, ArchiveEngineConst.ScreenGroups
.FullGroup      EX AF, AF'
                LD A, ArchiveEngineConst.MeterHeight
                CALL ArchiveEngine.CopyViewportRows.Entry
                LD A, E
                SUB ArchiveEngineConst.CharRowBytes
                LD E, A
                JR C, .CountGroup                                               ; переход, если переход в предыдущую треть уже учтён в адресе

                LD A, D
                ADD A, ArchiveEngineConst.MeterHeight
                LD D, A
.CountGroup     EX AF, AF'
                DEC A
                JR NZ, .FullGroup                                               ; переход, если остались полные группы строк ниже индикаторов

                ; перенос последних семи строк снизу и сохранение начала строк индикаторов
                LD A, ArchiveEngineConst.BelowMeters
                CALL ArchiveEngine.CopyViewportRows.Entry
                LD BC, (ArchiveEngineScene.View.RowBytes)
                LD (ArchiveEngineScene.View.MeterGapSource), HL

                ; пропуск десяти строк, в которых полные строки заменены индикаторами
                ADD HL, BC
                ADD HL, BC
                SLA C
                RL B
                SLA C
                RL B
                SLA C
                RL B
                ADD HL, BC

                ; вывод оставшихся пятнадцати полных строк над индикаторами
                LD DE, ArchiveEngineConst.AboveMeters
                LD A, ArchiveEngineConst.BelowMeters
                CALL ArchiveEngine.CopyViewportRows.Entry
                LD DE, ArchiveEngineConst.ScreenTopGroup
                LD A, ArchiveEngineConst.MeterHeight
                CALL ArchiveEngine.CopyViewportRows.Entry

                ; перенос двух байтов между полосами в нижней строке области индикаторов
                LD HL, (ArchiveEngineScene.View.MeterGapSource)
                LD BC, ArchiveEngineConst.MeterGapColumn
                ADD HL, BC
                LD DE, ArchiveEngineConst.MeterGapBottom
                LDI
                LD A, (HL)
                LD (DE), A
                DEC HL
                LD BC, (ArchiveEngineScene.View.RowBytes)
                ADD HL, BC

                ; перенос двух байтов в каждой из восьми внутренних строк области
                LD DE, ArchiveEngineConst.MeterGapMiddle
                LD A, ArchiveEngineConst.MeterHeight
                LD C, #FF
.GapRow         LDI
                LDI
                DEC DE
                DEC DE
                DEC D
                DEC HL
                DEC HL
                LD BC, (ArchiveEngineScene.View.RowBytes)
                ADD HL, BC
                DEC A
                JR NZ, .GapRow                                                  ; переход, если остались внутренние строки между полосами

                ; перенос двух байтов верхней строки области индикаторов
                LD DE, ArchiveEngineConst.MeterGapTop
                LDI
                LDI
                RET

                endmodule
                endmodule
