                module Action
                module AllocateLargeEffect
                ; документация [алгоритм и проверка](../../Docs/ActionLargeEffectContinuation.md)
                ; -----------------------------------------
                ; выделение большого эффекта и создание дочерних записей перед освобождением объекта
                ; исходная запись 17, адреса EA3D..EAE8
                ; In:
                ;   HL содержит заголовок модели, DE и BC числовых аргументов не задают, альтернативный AF учитывается при отказе выделения эффекта
                ;   IX указывает исходную FActionRecord, ChildMask уже задан, H содержит ScaleExponent для поля Mode эффекта
                ;   страницы ACTION и VOXAL доступны, игровые и эффектные списки имеют конечные маркеры, ROM по фактическому paging доступна для двух соседних чтений
                ;   SP в общей RAM, IRQ не вмешиваются во временные рамки, смену страниц и чтения R
                ; Out:
                ;   при наличии слота создан большой эффект с ресурсом C400, State=8 и параметрами 14/14/0280, обход включён и Frames не меньше 16 даже при отказе
                ;   для полного класса ниже 16 запрашиваются от двух до пяти игровых детей по R, фактически создаётся столько, сколько найдено слотов до маркера
                ;   игровой поиск проверяет High=80 и Low=80 напрямую, ReuseByte не проверяется и не очищается
                ;   дети получают Components источника, ModelOffset=#B8, StateCode=#04, LinkFlags=#00, ClassCode=#10, EffectReserve=#10, MissileDelay=#FF, LinkOverride=#FF, SavedStateCode=#00
                ;   Phase0OrLink и LocalPhase1 получают соседние байты ROM по R и R+1, OffsetScaleLow равен ChildMask OR (отдельный R AND 1F), прочие поля сохраняются
                ;   HL=EE4D, курсор AY-канала B обновлён, исходная запись получает Component0=8000 и ReuseByte=FF после создания детей
                ;   при классе не меньше 16 DE=0280, BC=0012, A=класс, F от CP класса с 10
                ;   при полном выполнении запроса детей DE=IX+6, BC=FFEB, A=0/F=42, при достижении маркера DE=0040, BC=0012 до первого ребёнка либо FFEB после него, A=80/F=42
                ;   HL', DE', BC' содержат исходные Components, AF' определяется выделением эффекта либо счётчиком и указателем последнего игрового ребёнка, точный результат задан числовой моделью
                ;   IY указывает выбранную запись эффекта либо его маркер, IX, I/IM/IFF сохраняются, SP после внешнего RET равен входному SP+2
                ;   собственные OUT выбирают 13 и 10, дополнительный вход PrepareLargeEffect перед этим выбирает 14 и 10 для OBJECT3D
                ; Corrupt:
                ;   HL, DE, BC, AF, HL', DE', BC', AF', IY, R, регистр страницы, записи эффектов и объектов, временная рамка стека
                ; Note:
                ;   режим эффекта берётся из старшего байта заголовка, IX восстанавливается перед дочерними записями
                ;   полная цепь EA29 проверена в 51840 сценариях классов 16..255 и 16384 сценариях классов 0..15, включая все R и разные свободные списки
                ;   сверены точные регистры, флаги, R, восемь банков, кратность записей и четыре OUT полного входа, State08 проверен дополнительно до внешнего RET
                ;   ROM синтетическая, значения 0000 и 0100 различаются, соседний адрес после образца FF равен 0100, а не 0000
                ;   полное произведение входов, аппаратные IRQ, точные T, сборка и нативная игра не доказаны
                ; -----------------------------------------
                ; передача показателя масштаба из заголовка и трёх слов исходной записи в VOXAL
Entry:          LD A, H
                EX AF, AF'
                LD L, (IX + FActionRecord.Components.Component0.Low)
                LD H, (IX + FActionRecord.Components.Component0.High)
                LD E, (IX + FActionRecord.Components.Component1.Low)
                LD D, (IX + FActionRecord.Components.Component1.High)
                LD C, (IX + FActionRecord.Components.Component2.Low)
                LD B, (IX + FActionRecord.Components.Component2.High)
                LD A, #08
                EXX
                LD HL, Voxel.CreateLargeEffect.Entry
                PUSH IX
                CALL Action.DispatchBank3Callback.Entry
                POP IX
                ; включение кадрового обхода эффектов независимо от результата выделения.
                LD A, #01
                LD (ActionVisualEffectListState.Enabled), A
                ; проверка оставшейся длительности обхода.
                LD A, (ActionVisualEffectListState.Frames)
                CP #10
                JR NC, .CheckClass                                              ; переход, если общий счётчик уже не меньше #10

                LD A, #10
                LD (ActionVisualEffectListState.Frames), A
                ; проверка класса перед созданием дочерних записей.
.CheckClass     LD A, (IX + FActionRecord.ClassCode)
                CP #10
                JP NC, .ReleaseObject                                           ; переход, если класс не меньше #10, дочерние записи не создаются

                ; подготовка сканирования списка и счётчика от двух до пяти по R.
                LD HL, ActionObjectRecords.Record00.Components.Component0.High - FActionRecord
                LD A, R
                AND #03
                ADD A, #02
.SaveCount      EX AF, AF'
                LD DE, FActionRecord
                ; поиск записи со старшим байтом первой компоненты #80.
.FindSlot       ADD HL, DE
                LD A, (HL)
                CP #80
                JP NZ, .FindSlot                                                ; переход, если проверенная запись занята

                ; проверка младшего байта найденного маркера.
                DEC HL
                LD A, (HL)
                CP #80
                JP Z, .ReleaseObject                                            ; переход, если достигнут конечный маркер #8080

                ; копирование трёх слов исходного объекта в найденную запись.
                LD D, IXH
                LD E, IXL
                EX DE, HL
                LDI
                LDI
                LDI
                LDI
                LDI
                LDI
                ; инициализация постоянных полей дочерней записи.
                LD A, #B8
                LD (DE), A
                INC E
                INC E
                INC E
                INC E
                LD A, #04
                LD (DE), A
                INC E
                INC E
                ; сброс LinkFlags ребёнка перед записью локальных фаз.
                XOR A
                LD (DE), A
                INC E
                ; выбор двух соседних байтов ROM по текущему R.
                LD A, R
                LD C, A
                LD B, #00
                LD A, (BC)
                LD (DE), A
                INC E
                INC BC
                LD A, (BC)
                LD (DE), A
                INC E
                INC E
                ; формирование кода из пяти младших битов R и ChildMask.
                LD A, R
                AND #1F
                OR #A0
                LD (DE), A
                INC E
                INC E
                LD A, #10
                ; запись класса #10, DE указывает ClassCode по смещению #12 созданной записи.
                LD (DE), A
                INC E
                LD (DE), A
                INC E
                LD A, #FF
                LD (DE), A
                INC E
                LD (DE), A
                XOR A
                INC E
                LD (DE), A
                ; возврат указателя к старшему байту первой компоненты созданной записи.
                LD BC, #FFEB
                EX DE, HL
                ADD HL, BC
                EX AF, AF'
                DEC A
                JP NZ, .SaveCount                                               ; переход, если запрошены ещё дочерние записи

                ; выбор звукового потока канала B и передача в освобождение объекта.
.ReleaseObject  LD HL, ActionAyStreams.WaitLoopRow00
                LD (ActionAyEffectsState.CursorB), HL
                JP Action.MarkRecordForReuse.Entry

                endmodule
                endmodule
