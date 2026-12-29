                module D3D
                module InsertPreviewQueue
                ; документация [двухключевая очередь объектов](../../Docs/PreviewQueue.md)
                ; -----------------------------------------
                ; вставка четырнадцатибайтового узла по двум ключам с выбором по биту 7 и прекращением обхода при заполнении
                ; исходная запись 6, банк 4, файловые смещения #2E24..#2EED
                ; In:
                ;   Head содержит 1 либо индекс первого существующего узла в странице C7, цепочка бесцикловая и заканчивается индексом 1
                ;   NextFree равен 14*n при n=0..18, выделенные узлы имеют индексы 0, 14 и далее, все ссылки принадлежат им
                ;   PreviewTransformState.ResultThird и InputSecond содержат первый и второй ключи нового узла
                ;   ResultFirst, ResultSecond, Flags, ModelOffset и три Angle подготовлены для сохраняемой записи
                ;   банк 4 выбран и доступен для записи, доставка маскируемых прерываний на время вставки исключена, NMI и повторный вход исключены
                ;   продолжение ECAE принимает успешную вставку, EEEE принимает прекращение обхода при заполнении, CPU-возврат не используется
                ; Out:
                ;   HL после упаковки равен ModelOffset*256+Flags, DE содержит InputSecond, BC содержит ResultThird, A=AngleThird и F от ADD старый NextFree, 14
                ;   при полном буфере HL содержит последнюю обёрнутую разность старыйКлюч-новыйКлюч, DE и BC уже содержат новые ключи, AF=FC6A от CP FC
                ;   HL', DE', BC', AF', I, IM и IFF сохраняются
                ;   IX при непустой цепочке указывает прежнюю голову либо предшественника, IY меняется только при поиске после головы
                ;   при единственном старом узле и поиске хвоста IYH=C7 и IYL сохраняется, на пустой цепочке весь IX и IY сохраняется
                ;   при наличии места Head либо Next предшественника меняется, NextFree увеличивается на 14, новый узел получает 14 байтов FPreviewQueueNode
                ;   при успешной вставке выполнены ровно 17 записей памяти, поле AngleSecond записано дважды, временным F и настоящим параметром
                ;   SP после упаковки равен C700+старый NextFree+1, переход к ECAE без чтения CPU-стека
                ;   при NextFree=FC память не записывается, SP исходный, переход к EEEE прекращает обход
                ;   R соответствует полной формуле поиска и упаковки PreviewQueue.md с сохранением бита 7, продолжения ECAE и EEEE не исполнены
                ; Corrupt:
                ;   HL, DE, BC, AF, IX, IY, SP, ссылки очереди и новый физический узел, R
                ; Note:
                ;   если бит 7 хотя бы одного сравниваемого Flags установлен, берётся SecondInput, иначе ThirdResult
                ;   при разных значениях бита 7 результат может зависеть от порядка вставки, [сравнение трёх узлов](../../Docs/PreviewQueue.md#поиск-позиции)
                ;   биты 6..0 не выбирают ключ сравнения, при упаковке все восемь битов Flags сохраняются без маскирования
                ;   OR перед сравнением обнуляет перенос при любом Flags, временные Z и P/V от этого OR не проверяются
                ;   позиция выбирается только по S после SBC старыйКлюч, новыйКлюч, переполнение P/V не учитывается
                ;   равный ключ пропускает старый узел, новая запись идёт после уже встретившихся равных сравнений
                ;   проверка FC выполняется после поиска позиции, это точное равенство, не общая защита произвольного NextFree
                ;   PUSH AF временно пишет F в байт AngleSecond, следующий PUSH HL заменяет его настоящим параметром
                ;   полная очередь прекращает обход объектов через EEEE, а не только пропускает текущую запись
                ;   последующая растеризация и восстановление настоящего SP принадлежат другим участкам ядра
                ;   принудительный IM2 по EEEB после упаковки может изменить Next аппаратным PC и замкнуть обход, периодическая достижимость этой границы не доказана
                ; -----------------------------------------
                ; чтение первого ключа нового узла из третьего результата преобразования
Entry:          LD BC, (PreviewTransformState.ResultThird)
                ; чтение второго ключа из второй исходной координаты
                LD DE, (PreviewTransformState.InputSecond)
                ; чтение младшего индекса головы очереди
                LD A, (PreviewQueueState.Head)
                ; проверка пустой цепочки, для [единственной модели](../../Docs/PreviewQueue.md#граница-очереди-в-исходной-сцене) обе проверки ключей пропускаются
                CP PreviewQueueConst.EndMarker
                JR Z, .InsertHead                                               ; переход, если Head равен 1, новая запись станет головой

                ; выбор страницы узлов и прежней головы для первого сравнения
                LD IXH, PreviewQueueConst.Page
                LD IXL, A
                ; проверка общего бита 7 нового и существующего узла для выбора ключа
                LD A, (PreviewQueueState.Flags)
                OR (IX+FPreviewQueueNode.Flags)
                JP M, .HeadSecond                                               ; переход, если бит 7 установлен хотя бы у одного узла, сравнить второй ключ

                ; чтение первого ключа существующей головы
                LD L, (IX+FPreviewQueueNode.ThirdResult)
                LD H, (IX+FPreviewQueueNode.ThirdResult+#01)
                ; расчёт обёрнутой разности первого ключа головы и нового узла
                SBC HL, BC
                JP M, .InsertHead                                               ; переход, если разность первого ключа имеет знак минус, вставить перед головой

                JP .FindNext

                ; чтение второго ключа существующей головы
.HeadSecond     LD L, (IX+FPreviewQueueNode.SecondInput)
                ; при [индексе корабля 17](../../Docs/PreviewPrices.md#семь-разделителей-в-командах-d3d) DrawPreviewPrices временно меняет смещение по #EE54 с #0D на #0A
                assert $ + 2 == PreviewPricePatch.HeadKeyHigh
                LD H, (IX+FPreviewQueueNode.SecondInput+#01)
                ; расчёт обёрнутой разности второго ключа головы и нового узла
                SBC HL, DE
                JP M, .InsertHead                                               ; переход, если разность второго ключа имеет знак минус, вставить перед головой

                ; выбор страницы следующего узла без изменения младшего IYL
.FindNext       LD IYH, PreviewQueueConst.Page
                ; поиск следующей записи после текущего предшественника IX
.ReadNext       LD A, (IX+FPreviewQueueNode.Next)
                ; проверка конца цепочки перед чтением следующего узла
                CP PreviewQueueConst.EndMarker
                JR Z, .AppendTail                                               ; переход, если Next равен 1, добавить новый узел в хвост

                ; выбор следующего существующего узла в IY
                LD IYL, A
                ; проверка общего бита 7 для сравнения с последующим узлом
                LD A, (PreviewQueueState.Flags)
                OR (IY+FPreviewQueueNode.Flags)
                JP M, .NextSecond                                               ; переход, если бит 7 установлен хотя бы у одного узла, сравнить второй ключ

                ; чтение первого ключа следующего существующего узла
                LD L, (IY+FPreviewQueueNode.ThirdResult)
                LD H, (IY+FPreviewQueueNode.ThirdResult+#01)
                ; расчёт обёрнутой разности первого ключа следующего и нового узлов
                SBC HL, BC
                JP M, .InsertMiddle                                             ; переход, если разность первого ключа имеет знак минус, вставить после IX перед IY

                ; обновление предшественника до уже просмотренного узла
                LD A, IYL
                LD IXL, A
                JP .ReadNext

                ; чтение второго ключа следующего существующего узла
.NextSecond     LD L, (IY+FPreviewQueueNode.SecondInput)
                ; при [индексе корабля 18](../../Docs/PreviewPrices.md#семь-разделителей-в-командах-d3d) DrawPreviewPrices временно меняет смещение по #EE86 с #0D на #0A
                assert $ + 2 == PreviewPricePatch.NextKeyHigh
                LD H, (IY+FPreviewQueueNode.SecondInput+#01)
                ; расчёт обёрнутой разности второго ключа следующего и нового узлов
                SBC HL, DE
                JP M, .InsertMiddle                                             ; переход, если разность второго ключа имеет знак минус, вставить после IX перед IY

                ; обновление предшественника после сравнения второго ключа
                LD A, IYL
                LD IXL, A
                JP .ReadNext

                ; чтение свободного индекса перед вставкой новой головы
.InsertHead     LD A, (PreviewQueueState.NextFree)
                ; проверка полного буфера из 18 узлов
                CP PreviewQueueConst.FullIndex
                JP Z, D3D.RestorePreviewStack.Entry                             ; переход, если NextFree равен FC, прекратить обход объектов без записи

                LD L, A
                LD H, PreviewQueueConst.Page
                ; сохранение прежней головы как Next нового узла
                LD A, (PreviewQueueState.Head)
                LD (HL), A
                ; обновление Head индексом нового узла
                LD A, L
                LD (PreviewQueueState.Head), A
                JP .PackNode

                ; чтение свободного индекса перед добавлением в хвост
.AppendTail     LD A, (PreviewQueueState.NextFree)
                ; проверка полного буфера перед изменением ссылки хвоста
                CP PreviewQueueConst.FullIndex
                JR Z, D3D.RestorePreviewStack.Entry                             ; переход, если NextFree равен FC, прекратить обход объектов без записи

                ; обновление Next прежнего хвоста новым индексом
                LD (IX+FPreviewQueueNode.Next), A
                LD L, A
                LD H, PreviewQueueConst.Page
                ; запись маркера конца в Next нового хвоста
                LD (HL), PreviewQueueConst.EndMarker
                JP .PackNode

                ; чтение свободного индекса перед вставкой между существующими узлами
.InsertMiddle   LD A, (PreviewQueueState.NextFree)
                ; проверка полного буфера перед разрывом прежней ссылки
                CP PreviewQueueConst.FullIndex
                JR Z, D3D.RestorePreviewStack.Entry                             ; переход, если NextFree равен FC, прекратить обход объектов без записи

                LD L, A
                LD H, PreviewQueueConst.Page
                ; сохранение прежнего Next предшественника для нового узла
                LD A, (IX+FPreviewQueueNode.Next)
                ; обновление Next предшественника индексом новой записи
                LD (IX+FPreviewQueueNode.Next), L
                ; запись прежней ссылки в Next нового узла
                LD (HL), A
                LD A, L
                ; расчёт следующего свободного индекса с шагом физической структуры
.PackNode       ADD A, FPreviewQueueNode
                ; обновление NextFree до упаковки оставшихся полей
                LD (PreviewQueueState.NextFree), A
                ; выбор конца нового узла для обратной записи через PUSH
                LD L, A
                ; перевод SP в рабочий узел, настоящий CPU-стек не используется
                LD SP, HL
                ; сохранение второго ключа в SecondInput
                PUSH DE
                ; сохранение первого ключа в ThirdResult
                PUSH BC
                ; чтение второго результата преобразования для сохранения в узле
                LD HL, (PreviewTransformState.ResultSecond)
                PUSH HL
                ; чтение первого результата преобразования
                LD HL, (PreviewTransformState.ResultFirst)
                PUSH HL
                ; чтение третьего параметра ориентации для старшего байта PUSH AF
                LD A, (PreviewQueueState.AngleThird)
                ; запись третьего параметра и временного байта F
                PUSH AF
                ; пропуск временного F перед записью первых двух параметров
                INC SP
                ; чтение первых двух параметров ориентации
                LD HL, (PreviewQueueState.AngleFirst)
                PUSH HL
                ; чтение Flags и ModelOffset для двух первых байтов после Next
                LD HL, (PreviewQueueState.Flags)
                ; запись ModelOffset, затем [полного байта Flags](../../Docs/PreviewQueue.md#кто-читает-и-записывает-флаги-узла), итоговый SP указывает на Flags
                PUSH HL
                ; продолжение исходного обхода по ECAE после успешной вставки
                JP D3D.BuildPreviewQueue.NextRecord

                endmodule
                endmodule
