                module Action
                module DispatchObjectState
                ; документация [алгоритм и проверка](../../Docs/ActionObjectStateDispatch.md)
                ; [условное исполнение нулевого хвоста](../../Docs/ActionArchivedFileEnd.md#исполнение-нулевого-хвоста-до-окна-rom)
                ; -----------------------------------------
                ; выбор состояния объекта, косвенный вызов обработчика и последующее обновление записи
                ; исходная запись 17, код ACTION банка 0, смещения #97C6..#9865
                ; In:
                ;   AF, A передаёт разность только на входе StoreRemainder, IX указывает запись
                ;   R участвует в выборе перехода, банк 0 выбран, на стеке доступны слова рамки обработчика
                ;   для обычного игрового вызова состояние выбирает существующий обработчик таблицы, IRQ не вмешиваются
                ; Out:
                ;   по входу и классу выбирается байт состояния, LinkFlags обнуляется
                ;   вызов выполняется по слову таблицы с исходным байтовым удвоением состояния, на стеке возврат ResumeUpdate и сохранённый IX
                ;   при штатном возврате обработчика IX восстанавливается, выполняется PrepareRecordScale и управление передаётся обходчику по F735
                ; Corrupt:
                ;   HL, DE, BC, AF, R, поля записи и стек, далее изменения зависят от выбранного обработчика и обновления
                ; Note:
                ;   входы и точный выбор проверены до первой инструкции цели, состояние за пределами таблицы не считается допустимым
                ;   проверки диапазона StateCode здесь нет, 26 подставленных кодов дают цели в исходном нулевом хвосте F866..FFFF
                ;   при сохранённом нулевом хвосте и без доставляемых IRQ эти цели проходят NOP до PC=0000, слова IX и ResumeUpdate остаются на стеке
                ;   продолжение по 0000 в проверенных ROM 48 и 128-1 без IRQ заполняет RAM байтом 02, затирает ResumeUpdate и сохранённую рамку, полная инициализация ROM не проверена
                ;   после условной полной копии модели #8F класс #2F сохраняет скопированный StateCode=#1D, слово по #EF8A выбирает адрес ROM #1777
                ;   это фрагмент инструкции за таблицей, [связанная проверка до JP (HL) без исполнения ROM](../../Docs/ActionLinkFlagWrites.md#диспетчеризация-скопированного-состояния-1d)
                ;   от входа в кадр при X2=640 и X4=2 подтверждён переход из ПЗУ в экранную память по #448D
                ;   [выход из очереди и код состояния #1D](../../Docs/ActionObjectStreamStorage.md#выход-из-очереди-и-код-состояния-1d)
                ;   прямые индексные назначения константами и начальные записи таких кодов не содержат, полные восстановления байта диапазон не ограничивают
                ;   возврат проверен с настоящим обновлением для всех классов и исходных чётных указателей
                ;   отдельно проверен полный возврат трёх фазовых обработчиков на записи с маркером доступности, прочие цели разбираются отдельно
                ; -----------------------------------------
                ; проверка класса перед начальной установкой состояния.
Entry:          LD A, (IX + FActionRecord.ClassCode)
                CP #12
                JP Z, Action.SetClass18ObjectState.Entry                        ; переход, если класс равен #12, назначить состояние #0A

                ; проверка границы классов, сохраняющих исходное состояние
                CP #10
                JR NC, Action.DispatchObjectState.CallHandler                   ; переход, если класс не меньше #10, сохранить состояние

                ; проверка состояния #07 перед начальным назначением #05
                LD A, (IX + FActionRecord.StateCode)
                CP #07
                JP Z, Action.DispatchObjectState.CallHandler                    ; переход, если состояние #07 нужно сохранить

                ; проверка второго состояния, сохраняемого при начальном назначении
                CP #06
                JP Z, Action.DispatchObjectState.CallHandler                    ; переход, если состояние #06 нужно сохранить

                ; назначение начального состояния #05 для остальных состояний записи
                LD (IX + FActionRecord.StateCode), #05
                JP Action.DispatchObjectState.CallHandler

                ; запись остатка после вычитания порога и проверка класса.
StoreRemainder: LD (IX + FActionRecord.EffectReserve), A
                LD A, (IX + FActionRecord.ClassCode)
                CP #10
                JP NC, Action.DispatchObjectState.CallHandler                   ; переход, если класс не меньше #10, сохранить состояние

                ; проверка состояния #02, у него допуск зависит от индекса связи
                LD A, (IX + FActionRecord.StateCode)
                CP #02
                JP NZ, Action.DispatchObjectState.CheckState                    ; переход, если состояние отличается от #02

                ; проверка наличия связи у записи в состоянии #02
                LD C, (IX + FActionRecord.LinkedIndex)
                INC C
                JR Z, Action.DispatchObjectState.ChooseThreshold                ; переход, если индекс связи равен #FF, проверить смену состояния

                ; проверка допуска связанной записи к выбору нового состояния
                LD A, R
                CP #0A
                JR C, Action.DispatchObjectState.ChooseThreshold                ; переход, если прочитанное R меньше #0A, проверить смену состояния

                JP Action.DispatchObjectState.CallHandler

                ; проверка диапазонов состояний, допускающих замену.
CheckState:     CP #04
                JP C, Action.DispatchObjectState.ChooseThreshold                ; переход, если состояние ниже #04, проверить смену

                ; проверка верхней границы сохраняемого диапазона #04..#09
                CP #0A
                JP C, Action.DispatchObjectState.CallHandler                    ; переход, если состояние от #04 до #09, сохранить его

                ; выбор порога R по младшей тетраде класса.
ChooseThreshold:LD A, (IX + FActionRecord.ClassCode)
                AND #0F
                CP #03
                LD C, #70
                JP Z, Action.DispatchObjectState.CheckTransition                ; переход, если класс #03 использует порог #70

                ; проверка класса #00 для порога #75
                CP #00
                LD C, #75
                JP Z, Action.DispatchObjectState.CheckTransition                ; переход, если класс #00 использует порог #75

                ; проверка класса #01, остальные классы доходят до того же порога #50
                CP #01
                LD C, #50
                JP Z, Action.DispatchObjectState.CheckTransition                ; переход, если класс #01 использует порог #50

                ; проверка состояния #07 перед сравнением R с выбранным порогом
CheckTransition:LD A, (IX + FActionRecord.StateCode)
                CP #07
                JR Z, Action.DispatchObjectState.CallHandler                    ; переход, если текущее состояние #07 сохраняется

                ; проверка второго состояния, для которого выбранный порог не применяется
                CP #06
                JR Z, Action.DispatchObjectState.CallHandler                    ; переход, если текущее состояние #06 сохраняется

                ; выбор нового состояния #02 или #05 по сравнению R с порогом в C
                LD A, R
                CP C
                LD A, #02
                JR C, Action.DispatchObjectState.StoreState                     ; переход, если R ниже порога, записать состояние #02

                LD A, #05
                ; сохранение выбранного кода перед вызовом его обработчика
StoreState:     LD (IX + FActionRecord.StateCode), A
                ; сброс LinkFlags и чтение слова таблицы по удвоенному коду состояния.
CallHandler:    LD (IX + FActionRecord.LinkFlags), #00
                LD A, (IX + FActionRecord.StateCode)
                SLA A
                LD L, A
                LD H, #00
                LD DE, ActionObjectStateHandlers.State00.Handler
                ADD HL, DE
                LD A, (HL)
                INC HL
                LD H, (HL)
                LD L, A
                ; сохранение IX и создание возврата для косвенного перехода.
                PUSH IX
                LD DE, Action.DispatchObjectState.ResumeUpdate
                PUSH DE
                JP (HL)

                ; восстановление IX после обработчика и вызов обновления компонент.
ResumeUpdate:   POP IX
                CALL Action.PrepareRecordScale.Entry
                JP Action.UpdateObjects.NextRecord

                endmodule
                endmodule
