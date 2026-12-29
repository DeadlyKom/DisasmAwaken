                module Action
                module FinishSpawnRecord
                ; документация [алгоритм и проверка](../../Docs/ActionSpawnRecordFinish.md)
                ; -----------------------------------------
                ; заполнение параметров новой записи и передача диспетчеру класса
                ; исходная запись 17, перенесённое ядро 6000..7F8E, смещения #2011..#20D9
                ; In:
                ;   IX указывает создаваемую запись, класс, модель и начальное состояние уже заданы
                ;   доступны потоки случайных слов 12, 13 и состояние потока 3, OBJECT3D находится в странице 4
                ;   SpawnField11, SpawnValueMask и SpawnValueCap являются изменяемыми операндами, ApplyParameterSet задаёт их полями 0E, 0C и 0D
                ;   запись и потоки не перекрывают код и стек, SP вне сменяемого окна, доступны шесть байтов ниже SP, порт 7FFD не заблокирован, IRQ не вмешиваются
                ; Out:
                ;   Entry обнуляет байт 07, InitParameters заполняет поля по классу, потоку и R
                ;   ReadHeader может вызываться отдельно, байт 25 получает 1 при показателе 4, иначе 2
                ;   передача в DispatchRecordClass без нового возврата, настоящий SP сохранён, выбрана страница 0
                ;   на границе перед первой командой DispatchRecordClass сохраняются D, B, AF', IX, IY, I, IM и IFF, дальнейшие выходы принадлежат обработчику класса
                ; Corrupt:
                ;   HL, DE, BC, AF, HL', DE', BC', R, поля записи, потоки, шесть байтов временных кадров CPU-стека и 7FFD
                ; Note:
                ;   пересечение масок #55 и #2A равно нулю, поле 11 на основном пути получает SpawnField11, исходно 20
                ;   кандидат поля 13 равен L OR SpawnValueMask, при кандидате не меньше SpawnValueCap записывается cap-1 по модулю 256
                ;   исходные mask=32 и cap=64 дают min(99, L OR 32), изменяемый cap=00 даёт FF, класс 8 позже заменяет поле 13 на F0
                ;   проверки классов #06 и #07 используют тот же A, переход к .StoreState обходит четыре специальные записи
                ;   у классов #06 и #07 после диспетчера остаётся значение SpawnField11, дальнейшие состояния в эту проверку не входят
                ;   [пять путей до внешнего RET](../../Docs/ActionSpawnRecordFinish.md#параметр-11-после-диспетчера-нло)
                ; -----------------------------------------
                ; сброс первого байта смещения перед инициализацией.
Entry:          LD (IX + FActionRecord.OffsetPhase0), #00
                ; продвижение потока 12, непересекающиеся маски оставляют изменяемый SpawnField11.
InitParameters: CALL Action.NextRandomWord12.Entry
                LD A, L
                AND #55
                LD L, A
                LD A, H
                AND #2A
                AND L
                ; подстановка SpawnField11, исходно 20, поле 0E ApplyParameterSet меняет операнд.
                ; для индексов построителя H=0..3 таблица даёт #37+C, для H=4 даёт #73+C, C=0..15
                ; [порог после установки параметров](../../Docs/ActionObjectRecords.md#порог-после-установки-параметров)
                OR #20
                ; у классов 0..7 этот параметр может служить порогом атаки, класс 8 обходит сравнение в State02
                ; [первое чтение по классам](../../Docs/ActionObjectRecords.md#первое-чтение-по-классам)
                LD (IX + FActionRecord.Unknown11), A
                ; подготовка нулевых флагов связи и задержки, коды FF означают исходные значения двух полей связи
                LD (IX + FActionRecord.LinkFlags), #00
                LD (IX + FActionRecord.MissileDelay), #00
                LD (IX + FActionRecord.LinkOverride), #FF
                LD (IX + FActionRecord.LinkedIndex), #FF
                ; копирование слова потока 3 до обнуления его FoldByte, сам LowWord здесь не продвигается
                LD HL, (ActionRandomStreams.Stream3.LowWord)
                LD (IX + FActionRecord.Phase0OrLink), L
                LD (IX + FActionRecord.LocalPhase1), H
                ; получение параметров из потока 13 и проверка верхней границы.
                CALL Action.NextRandomWord13.Entry
                ; сохранение случайного старшего байта для независимого ReserveCeiling, DE сохранён самим генератором
                LD E, H
                LD A, L
                ; расчёт кандидата через SpawnValueMask и чтение SpawnValueCap, исходно 32 и 64.
                OR #32
                LD H, #64
                ; проверка строгой границы, кандидат равный SpawnValueCap также заменяется на предел минус один
                CP H
                JR C, .StoreLimit                                               ; переход, если кандидат меньше текущего SpawnValueCap, сохранить кандидата

                ; расчёт предельного значения по модулю 256, SpawnValueCap=00 даёт FF
                LD A, H
                DEC A
.StoreLimit     LD (IX + FActionRecord.EffectReserve), A
                ; расчёт ReserveCeiling из старшего байта потока 13, независимо от ограниченного EffectReserve
                LD A, E
                OR #A0
                LD (IX + FActionRecord.ReserveCeiling), A
                ; установка младшего байта масштаба, OffsetScaleHigh на этом пути сохраняется
                LD A, #20
                LD (IX + FActionRecord.OffsetScaleLow), A
                ; обновление только байта свёртки потока 3, сохранённые Phase0OrLink и LocalPhase1 не меняются
                XOR A
                LD (ActionRandomStreams.Stream3.FoldByte), A
                ; проверка специальной инициализации класса 8 после заполнения общих полей
                LD A, (IX + FActionRecord.ClassCode)
                CP #08
                JR NZ, .CheckClassSix                                           ; переход, если класс отличается от #08, сохранить общие поля

                ; замена обоих резервов класса 8 и копирование начальных фаз вместо прежних значений потока 3
                LD (IX + FActionRecord.EffectReserve), #F0
                LD (IX + FActionRecord.ReserveCeiling), #FA
                LD A, (IX + FActionRecord.OffsetPhase0)
                LD (IX + FActionRecord.Phase0OrLink), A
                LD A, (IX + FActionRecord.OffsetPhase1)
                LD (IX + FActionRecord.LocalPhase1), A
                LD A, (IX + FActionRecord.OffsetPhase2)
                LD (IX + FActionRecord.Phase2OrTarget), A
.CheckClassSix  LD A, (IX + FActionRecord.ClassCode)
                CP #06
                JR NZ, .StoreState                                              ; переход, если класс отличается от #06

                ; проверка того же A без промежуточного изменения, при A=6 сравнение с 7 всегда даст NZ
                CP #07
                JR NZ, .StoreState                                              ; переход, если тот же класс отличается от #07, после предыдущей проверки переход всегда выполняется

                ; недостижимый по исходным последовательным проверкам блок сохранён с первоначальными байтами
                ; в OBJGENER этот набор следует за проверками класса #06 T_UFO и класса #07 T_UFO2.
                LD (IX + FActionRecord.EffectReserve), #F0
                LD (IX + FActionRecord.ReserveCeiling), #FA
                LD (IX + FActionRecord.Unknown11), #6E
                LD (IX + FActionRecord.OffsetScaleHigh), #00
                ; сохранение начального состояния и выбор байта повторного использования по R.
.StoreState     LD A, (IX + FActionRecord.StateCode)
                LD (IX + FActionRecord.SavedStateCode), A
                ; расчёт ReuseByte как следующего младшего полубайта R, значение 15 переходит в ноль
                LD A, R
                AND #0F
                INC A
                AND #0F
                LD C, A
                ; проверка дополнительного разряда ReuseByte только для класса 8
                LD A, (IX + FActionRecord.ClassCode)
                CP #08
                JR NZ, .StoreReuse                                              ; переход, если класс отличается от #08, оставить исходную выборку

                ; повторное чтение R выполняется позже первой выборки, бит 6 относится к этому новому значению
                LD A, R
                AND #40
                JR Z, .StoreReuse                                               ; переход, если бит 6 второго чтения R сброшен, оставить исходную выборку

                ; запретить запрос детей класса 9 и попытку создания груза в State05, сохранив счётчик в битах 1..0
                SET ActionReuseConst.SpawnBlockBit, C
.StoreReuse     LD (IX + FActionRecord.ReuseByte), C
                ; подготовка нулевого таймера движения и отсутствия ближайшего индекса и класса
                LD (IX + FActionRecord.PhaseMoveTimer), #00
                LD (IX + FActionRecord.ProximityIndex), #FF
                LD (IX + FActionRecord.ProximityClass), #FF
                ; чтение ScaleExponent модели для выбора шага TargetCodeStep
ReadHeader:     LD A, (IX + FActionRecord.ModelOffset)
                CALL Action.ReadObjectHeaderWord.Entry
                ; проверка ScaleExponent, при #04 шаг TargetCodeStep уменьшается до единицы
                LD A, H
                CP #04
                LD A, #02
                JR NZ, .StoreScale                                              ; переход, если показатель отличается от 4, записать 2

                DEC A
.StoreScale     LD (IX + FActionRecord.TargetCodeStep), A
                ; передача диспетчеру без нового адреса возврата, его выбранный обработчик продолжает внешний вызов
                JP Action.DispatchRecordClass.Entry

                endmodule
                endmodule
