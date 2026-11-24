                module ArchiveEngine
                module CompareFighterPositions
                ; Документация [кадры и действия](../../Docs/ArchiveEngineAnimation.md)
                ; Договор и проверка [прямой вход, сохранённые C и IX](../../Docs/ArchiveEngineAnimation.md#прямой-договор-сравнения-положений)
                ; -----------------------------------------
                ; разведение близких бойцов по X при равных базовых Y
                ; In:
                ;   обе исходные записи бойцов доступны для чтения PositionX/Y, Side, MoveX.Low и Request
                ;   PositionX, Request и TurnPending доступны для условных записей, входной IX не задаёт адрес текущего бойца
                ;   под входным SP доступны четыре временных байта, внешнее слово возврата не пересекается с изменяемыми полями
                ; Out:
                ;   HL и DE сохранены, при равных Y B содержит прежний X второго, C прежний X первого, IX сохранён
                ;   при расстоянии не меньше ApartThreshold A содержит расстояние, F от CP с порогом, позиции не меняются
                ;   при меньшем расстоянии каждый ненулевой MoveX.Low разрешает смещение соответствующего X на один от соседа
                ;   при близких X AF=#0044 для нулевого MoveX.Low второго, иначе AF от его INC/DEC с Carry=0
                ;   при разных Y B содержит X второго, входной C сохранён, проверены сначала второй, затем первый боец
                ;   AF разных Y от сравнения X первого со вторым либо вызванного RequestFighterTurn первого бойца
                ;   IX разных Y равен первому при вызванном его запросе, иначе второму при вызванном запросе второго, иначе сохранён
                ;   HL', DE', BC', AF', IY, I, IM, IFF и выбранные страницы сохранены
                ;   SP после полного возврата равен входному+2, внешнее слово возврата в RAM сохранено
                ; Corrupt:
                ;   BC, AF, IX, R, PositionX, Request и TurnPending обеих записей по выбранным ветвям, временный CPU-стек
                ; Note:
                ;   признак движения берётся из младшего байта MoveX, равные X направляют первого вправо, второго влево
                ;   ApartThreshold=#05, расстояние равно abs(X1-X2) без циклического сокращения, X=0 и X=255 считаются далёкими
                ;   знак и величина MoveX не задают раздвижение, любой ненулевой младший байт разрешает ровно один шаг
                ;   оба новых X вычислены из прежних B/C по модулю 256, старший MoveX не читается
                ;   разные Y не меняют позиции и Side, могут измениться только Request либо TurnPending при проверке сторон
                ;   вызов RequestFighterTurn назначает IX даже при кодах 34/35, когда сам запрос не записывается
                ;   VerticalOffset, DrawX/Y, FrameDest, LoadedAction и FramePending здесь не изменяются, bitmap не рисуется
                ;   при разных Y JP передаёт внешний возврат в ReconcileFacing, отдельной рамки возврата этого хвоста нет
                ;   для равных Y дальний путь даёт 15 M1, близкий 22 без сдвигов, 26 при одном либо 30 при двух
                ;   R сохраняет старший бит и увеличивает младшие семь на число M1 всего выбранного пути по модулю 128
                ;   вложенные CALL могут записать четыре байта ниже входного SP, своих подмен SP и OUT нет
                ;   итоговые Z и Carry не являются общими признаками изменения положения или запроса разворота
                ; -----------------------------------------
                ; сравнение базовых вертикальных координат
Entry:          LD A, (@ArchiveFighters.First.PositionY)
                LD B, A
                LD A, (@ArchiveFighters.Second.PositionY)
                CP B
                JP NZ, @ArchiveEngine.ReconcileFacing.Entry                     ; переход, если базовые Y различаются, проверить стороны бойцов

                ; выбор порядка бойцов по X
                LD A, (@ArchiveFighters.Second.PositionX)
                LD B, A
                LD A, (@ArchiveFighters.First.PositionX)
                LD C, A
                CP B
                JR C, @ArchiveEngine.CompareFighterPositions.FirstAtLeft        ; переход, если первый боец левее второго

                ; расчёт расстояния, первый боец справа или на том же X
                LD A, C
                SUB B
                CP @ArchiveEngineConst.ApartThreshold
                RET NC                                                          ; выход, если расстояние не меньше ApartThreshold

                ; проверка движения первого и второго бойцов перед раздвижением
                LD A, (@ArchiveFighters.First.MoveX.Low)
                OR A
                CALL NZ, @ArchiveEngine.MoveFirstApartRight.Entry               ; вызов, если первый боец движется, сдвинуть его вправо
                LD A, (@ArchiveFighters.Second.MoveX.Low)
                OR A
                CALL NZ, @ArchiveEngine.MoveSecondApartLeft.Entry               ; вызов, если второй боец движется, сдвинуть его влево
                RET

                ; расчёт расстояния, первый боец слева
FirstAtLeft:    LD A, B
                SUB C
                CP @ArchiveEngineConst.ApartThreshold
                RET NC                                                          ; выход, если расстояние не меньше ApartThreshold

                ; проверка движения обоих бойцов для обратного порядка
                LD A, (@ArchiveFighters.First.MoveX.Low)
                OR A
                CALL NZ, @ArchiveEngine.MoveFirstApartLeft.Entry                ; вызов, если первый боец движется, сдвинуть его влево
                LD A, (@ArchiveFighters.Second.MoveX.Low)
                OR A
                CALL NZ, @ArchiveEngine.MoveSecondApartRight.Entry              ; вызов, если второй боец движется, сдвинуть его вправо
                RET

                endmodule
                endmodule
