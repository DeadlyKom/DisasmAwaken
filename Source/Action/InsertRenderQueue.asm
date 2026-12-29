                module Action
                module InsertRenderQueue
                ; контексты трёх слов [общий тип и разные владельцы](../../Docs/ActionComponentContexts.md)
                ; физические поля [очередь и параметры](../../Docs/ActionQueueParameterPhysicalData.md)
                ; документация [алгоритм и проверка](../../Docs/ActionRenderQueueInsert.md)
                ; -----------------------------------------
                ; вставка снимка объекта в связанную очередь по исходному знаковому сравнению глубины
                ; исходная запись 17, код ACTION банка 0, адреса E40F..E4A5, смещения #840F..#84A5
                ; In:
                ;   HL, DE, BC и AF числовых аргументов не задают
                ;   IX и IY служат временными указателями на узлы, их исходные значения не задают список
                ;   Output0, Output1, Output2 задают три слова снимка, Input1 читается в DE и не участвует в сортировке
                ;   Head содержит младший байт первого узла либо 01, FreeOffset задаёт 00, 0E, ..., EE либо FC при исчерпании
                ;   узлы находятся в странице 8F, конечная цепочка Next не содержит циклов, глубина узла читается по смещению 0C
                ;   HeaderWord0 по 9B8D объединяет ModeBits и ModelByteOffset, PhasePair по 9B12 содержит Phase0/Phase1, Phase2 по 9B14 третью фазу
                ;   ACTION доступен в банке 0, IRQ не вмешиваются, SP используется для записи данных и не является возвращаемым стеком этого фрагмента
                ; Out:
                ;   HL после успеха равен HeaderWord0, при отказе пустого списка сохраняется, при отказе непустого содержит результат последнего сравнения глубины
                ;   DE равен Input1 по всем путям, это слово читается, но не участвует в сортировке
                ;   BC равен Output2 по всем путям, это ключ вставляемого снимка
                ;   AF при FreeOffset=FC равен FC6A, после успеха A=Phase2 и F от ADD старого FreeOffset, 0E
                ;   HL', DE', BC', AF' сохраняются
                ;   IX при пустом списке сохраняется, иначе указывает исходную голову либо последнего проверенного предшественника
                ;   IY сохраняется при пустом списке и отрицательной первой разности, иначе IYH=8F, IYL равен последнему проверенному следующему смещению либо исходному IYL, пока такого узла не было
                ;   I, IM и IFF сохраняются, вызовов процедур и портовых операций нет
                ;   при отказе записей RAM нет, SP сохраняется и продолжение начинается по E4A6
                ;   после успеха SP=адрес нового узла+3, продолжение по E0E2, исходный SP не восстанавливается, внешнего RET здесь нет
                ;   Carry перед каждым сравнением глубины равен результату CP смещения узла с 01, для смещения 00 он равен 1
                ;   проверяется только Sign обёрнутой разности word(depth_узла-Output2-Carry), первый отрицательный результат задаёт вставку перед узлом, иначе запись идёт в конец
                ;   при успехе новый узел получает Next, Head либо Next предшественника указывает на него, FreeOffset увеличен на 14
                ;   HeaderWord0, PhasePair, Phase2 и три слова Output0..2 записаны по смещениям 03..0D, байты 01 и 02 сохранены
                ;   после чтения снимка [линия St11](../../Docs/ActionRenderQueueInsert.md#полилиния-st11-в-занятом-узле) может изменить оба байта до чтения Next
                ;   R изменяется по полному M1 фактического пути до указанного продолжения, бит 7 сохраняется, сами продолжения не исполнены моделью
                ; Corrupt:
                ;   HL, DE, BC, AF, IX, IY, SP при успехе, R, Head либо связь предшественника, FreeOffset и данные нового узла
                ; Note:
                ;   это исходная очередь отрисовки, имя описывает наблюдаемые поля снимка и последующий потребитель, весь игровой цикл ещё не доказан
                ;   SBC не заменяется знаковым сравнением без оборачивания, Overflow отдельно не проверяется, равные глубины у смещения 00 дают отрицательный результат
                ;   PUSH AF пишет временный F по смещению 06, следующий PUSH HL заменяет этот байт старшим байтом PhasePair
                ;   SP после записи указывает внутрь узла, последующее E0E2 само меняет стек, обычного RET здесь нет
                ;   страница 8F в этой фазе является рабочей областью, исходные дисковые байты 8F00 не объявляются начальными узлами
                ;   вставка сохраняет GapAfterNext и GapBeforeMode, запись снимка начинается с HeaderWord0
                ; -----------------------------------------
                ; -----------------------------------------
                ; подготовка ключа очереди
                ; чтение глубины Output2, Input1 возвращается в DE и здесь не участвует в сравнении.
Entry:          LD BC, (ActionPatchedVectorState.Output2)
                LD DE, (ActionPatchedVectorState.Input1)
                ; проверка пустой цепочки по Head=01.
                LD A, (ActionRenderQueueInsertState.Head)
                CP ActionRenderQueueConst.EndLink
                JR Z, .InsertHead                                               ; переход, если Head равен 01, вставить узел перед пустой цепочкой

                ; создание указателя IX на голову очереди в странице 8F, Carry от CP сохраняется.
                LD IXH, ActionRenderQueueConst.Page
                LD IXL, A
                ; чтение глубины головы и расчёт разности с Output2 и сохранённым займом.
                LD L, (IX+FActionRenderNode.Components.Component2.Low)
                LD H, (IX+FActionRenderNode.Components.Component2.High)
                SBC HL, BC
                JP M, .InsertHead                                               ; переход, если бит Sign разности головы установлен, вставить перед головой

                ; подготовка страницы IY для последующих узлов.
                LD IYH, ActionRenderQueueConst.Page
                ; -----------------------------------------
                ; поиск места вставки
                ; чтение Next предшественника и проверка конца цепочки, CP также задаёт Carry следующего SBC.
.FindNext       LD A, (IX+FActionRenderNode.Next)
                CP ActionRenderQueueConst.EndLink
                JR Z, .InsertTail                                               ; переход, если Next равен 01, вставить после последнего узла

                ; создание указателя IY на следующий узел без изменения Carry.
                LD IYL, A
                ; чтение глубины следующего узла и расчёт исходной разности с займом, смещение 00 даёт дополнительную единицу.
                LD L, (IY+FActionRenderNode.Components.Component2.Low)
                LD H, (IY+FActionRenderNode.Components.Component2.High)
                SBC HL, BC
                JP M, .InsertMiddle                                             ; переход, если бит Sign разности следующего узла установлен, вставить между IX и IY

                ; обновление предшественника для следующей проверки.
                LD A, IYL
                LD IXL, A
                JP .FindNext

                ; -----------------------------------------
                ; вставка перед головой
                ; проверка свободного смещения на FC, отказ не меняет цепочку и стек.
.InsertHead     LD A, (ActionRenderQueueInsertState.FreeOffset)
                CP ActionRenderQueueConst.FullOffset
                JP Z, Action.ReadRenderQueue.Entry                              ; переход, если FreeOffset равен FC, очередь исчерпана

                ; создание нового узла с прежней головой в Next и обновление Head.
                LD L, A
                LD H, ActionRenderQueueConst.Page
                LD A, (ActionRenderQueueInsertState.Head)
                LD (HL), A
                LD A, L
                LD (ActionRenderQueueInsertState.Head), A
                JP .WritePayload

                ; -----------------------------------------
                ; вставка в конец
                ; проверка свободного смещения перед изменением Next последнего узла.
.InsertTail     LD A, (ActionRenderQueueInsertState.FreeOffset)
                CP ActionRenderQueueConst.FullOffset
                JR Z, Action.ReadRenderQueue.Entry                              ; переход, если FreeOffset равен FC, очередь исчерпана

                ; обновление Next предшественника и установка конечного маркера нового узла.
                LD (IX+FActionRenderNode.Next), A
                LD L, A
                LD H, ActionRenderQueueConst.Page
                LD (HL), ActionRenderQueueConst.EndLink
                JP .WritePayload

                ; -----------------------------------------
                ; вставка между узлами
                ; проверка свободного смещения до изменения двух связей.
.InsertMiddle   LD A, (ActionRenderQueueInsertState.FreeOffset)
                CP ActionRenderQueueConst.FullOffset
                JR Z, Action.ReadRenderQueue.Entry                              ; переход, если FreeOffset равен FC, очередь исчерпана

                ; сохранение прежнего Next в новом узле и замена Next предшественника.
                LD L, A
                LD H, ActionRenderQueueConst.Page
                LD A, (IX+FActionRenderNode.Next)
                LD (IX+FActionRenderNode.Next), L
                LD (HL), A
                LD A, L
                ; -----------------------------------------
                ; запись снимка через SP
                ; расчёт следующего свободного смещения с шагом 14, SP ставится за конец нового узла.
.WritePayload   ADD A, FActionRenderNode
                LD (ActionRenderQueueInsertState.FreeOffset), A
                LD L, A
                LD SP, HL
                ; запись трёх слов снимка в обратном порядке, Output2 затем Output1 и Output0.
                PUSH BC
                LD HL, (ActionPatchedVectorState.Output1)
                PUSH HL
                LD HL, (ActionPatchedVectorState.Output0)
                PUSH HL
                ; запись Phase2 через PUSH AF, временный F ниже него затем перекрывается.
                LD A, (ActionRenderQueueInsertState.Phase2)
                PUSH AF
                ; смещение SP на байт для упаковки трёх исходных полей без добавления выравнивания.
                INC SP
                ; запись PhasePair, его старший байт заменяет временный F.
                LD HL, (ActionRenderQueueInsertState.PhasePair)
                PUSH HL
                ; запись HeaderWord0, байты узла 01 и 02 остаются нетронутыми.
                LD HL, (ActionRenderQueueInsertState.HeaderWord0)
                PUSH HL
                JP Action.RenderSceneFrame.AdvanceRecord

                ; -----------------------------------------
                endmodule
                endmodule
