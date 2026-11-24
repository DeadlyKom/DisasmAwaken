                module Action
                module ApplyPendingRecordLink
                ; Документация [алгоритм и проверка](../../Docs/ActionRecordLinkEvent.md)
                ; -----------------------------------------
                ; Установка бита 0 LinkFlags, связь с PLAYER по индексу 1A и условная поправка по ClassCode записи
                ; исходная запись 17, перенесённое ядро ACTION банка 5, адреса 635B..637F, далее возможен общий хвост 6380, смещения #0598..#05BC
                ; In:
                ;   HL, DE, BC и AF числовых аргументов не задают, DE сохраняется
                ;   PendingRecord в операнде LD HL,nn задаёт ноль либо базу доступной FActionRecord с исходным выравниванием на 64
                ;   доступность означает наличие памяти полей, активность записи по Component0 здесь не проверяется
                ;   действует договор ApplyIndexedDelta, доступен поток RecordRow00 банка 0 и его CursorA, банк 0 выбран
                ;   на CPU-стеке внешний возврат, IRQ не вмешиваются, CaptureProjectedRecord передаёт HL' в PendingRecord
                ;   локальный вход не проверяет границы указателя, действуют ограничения окружающего обхода
                ; Out:
                ;   при PendingRecord=0 HL=0000, DE и BC сохраняются, AF=0044, записей памяти нет
                ;   при ненулевом указателе бит 0 LinkFlags устанавливается, LinkedIndex получает 1A, остальные биты и поля сохраняются
                ;   после обработки PendingRecord=0000, CursorA=EF3B, эти изменения происходят до проверки старого LinkedIndex
                ;   если старый LinkedIndex равен 1A, HL=EF3B, DE сохраняется, B=ClassCode, C=1A, AF=1A42, ActionFlightStatus.Value.Code не меняется
                ;   иначе исполнение продолжается в ApplyIndexedDelta с B=ClassCode и C=старый LinkedIndex, результат определяется его договором
                ;   для класса не меньше 16 HL=EF3B, DE сохраняется, BC сохраняет ClassCode и старый LinkedIndex, A=ClassCode, F соответствует CP 16
                ;   для класса меньше 16 HL адрес поправки, DE сохраняется, B старый статус игрока, C и A новый статус, F соответствует CP старого статуса с 32
                ;   StateCode выбранной записи сохраняется, табличная поправка относится к ActionFlightStatus.Value.Code по 9BCD
                ;   HL', DE', BC', AF', IX, IY, I, IM и IFF сохраняются, SP=входной SP+2, дополнительных стековых записей и OUT нет
                ; Corrupt:
                ;   HL, BC и AF по пути, R, LinkFlags и LinkedIndex выбранной записи, PendingRecord, CursorA, ActionFlightStatus.Value.Code при допустимом классе и старом LinkedIndex не равном 1A
                ; Note:
                ;   проверка старого LinkedIndex=1A запрещает только повторную поправку, запись полей, сброс указателя и назначение звука всё равно выполняются
                ;   разность ClassCode и LinkedIndex равна 7, исходная адресация изменяет только L, выравнивание записи не допускает переноса в H
                ;   сам вызов не выводит AY-регистры, это сделает UpdateAyEffects позднее
                ;   проверены все 25 слотов на непрерывном пути от CALL RenderSceneFrame по A87D до CALL по A8E8 и возврата A8EB
                ;   указатель сохранён через промежуточные процедуры, фикстура задаёт Gate=0, один базис и геометрию, ClassCode=0
                ;   сквозной профиль не заменяет все условия In, другие состояния и IRQ не исчерпаны
                ;   проверка пути [непрерывный интервал потребителя](../../Docs/ActionRecordLinkEvent.md#непрерывный-интервал-вызова-потребителя)
                ;   в 25 профилях LinkFlags=4 эффект освобождает захваченную запись до потребителя, Component0=8000 и ReuseByte=FF не запрещают обработку
                ;   проверка [освобождение до потребления](../../Docs/ActionRecordLinkEvent.md#освобождение-записи-между-захватом-и-потребителем)
                ;   код #1A соответствует PLAYER по #A780, преобразование адреса равно #A100+#40*#1A
                ;   LoadLinkedRecordVectors для связи #1A выбирает #A780 и фиксированные наборы векторов
                ;   бит 0 LinkFlags запрашивает обработку атаки, для PLAYER тот же разряд является CostBit панели
                ;   CONTINUE после условного RET требует соседнего include ApplyIndexedDelta в жёстком порядке, новая команда JP не добавляется
                ;   проверка композиционная, реальный дочерний хвост исполнялся без подмен, игровой источник события и нативное поведение не доказаны
                ; -----------------------------------------
                ; Проверка изменяемого PendingRecord, ноль означает отсутствие записи для этой обработки.
Entry:          LD HL, #0000
                LD A, L
                OR H
                RET Z                                                           ; выход, если PendingRecord равен нулю, поля и звук не изменять

                ; -----------------------------------------
                ; Преобразование двух полей записи
                ; Расчёт адреса LinkFlags по базе физической FActionRecord.
                LD BC, FActionRecord.LinkFlags
                ADD HL, BC
                ; Запрос обработки атаки битом 0 LinkFlags, остальные семь разрядов сохраняются.
                SET @ActionLinkFlagsConst.BackLinkBit, (HL)
                ; Сохранение старого LinkedIndex в C и назначение связи с PLAYER по индексу #1A.
                DEC HL
                LD C, (HL)
                LD (HL), @ActionRecordIndexConst.PlayerIndex
                ; Расчёт адреса ClassCode через младший байт, выровненная база записи исключает перенос.
                LD A, L
                ADD A, FActionRecord.ClassCode - FActionRecord.LinkedIndex
                LD L, A
                LD B, (HL)
                ; -----------------------------------------
                ; Сброс указателя и подготовка звука
                ; Обнуление PendingRecord до проверки прежнего LinkedIndex.
                LD HL, #0000
                LD (@ActionRecordLinkEventState.PendingRecord), HL
                ; Назначение потока RecordRow00 для AY-канала A, фактического вывода здесь нет.
                LD HL, @ActionAyStreams.RecordRow00
                LD (@ActionAyEffectState.CursorA), HL
                ; Проверка прежнего LinkedIndex после уже выполненного преобразования полей.
                LD A, C
                CP @ActionRecordIndexConst.PlayerIndex
                RET Z                                                           ; выход, если прежний LinkedIndex равен 1A, поправку статуса игрока не выполнять

                ; JP @Action.ApplyIndexedDelta.Entry, продолжение в ApplyIndexedDelta.asm

                ; -----------------------------------------
                endmodule
                endmodule
