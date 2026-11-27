                module ArchiveEngine
                module EnableSceneInterrupts
                ; Документация [настройка IM2](../../Docs/ArchiveEngineStartup.md#прерывание)
                ; Договор [флаги, записи и стоимость IM2](../../Docs/ArchiveEngineStartup.md#договор-настройки-im2)
                ; -----------------------------------------
                ; установка таблицы IM2 и включение кадровых прерываний сцены
                ; In:
                ;   AF - произвольные входные A/F, они определяют сохраняемые и недокументированные разряды конечного F
                ;   RAM #5E00..#5F00 и #5F5F..#5F61 доступна для записи
                ;   внешнее слово возврата не пересекается с таблицей и переходником, NMI не вмешивается
                ; Out:
                ;   HL=#463F, DE=#5F01, BC=0, A=#5E, входные S/Z/Carry сохранены, H/N/PV сброшены
                ;   F3 равен биту 3 суммы входного A+#5F, F5 равен биту 1 этой суммы
                ;   HL', DE', BC', AF', IX и IY сохранены, I=#5E, IM=2, IFF=1
                ;   таблица #5E00..#5F00 заполнена #5F, #5F5F содержит JP на Interrupt
                ;   выбранные страницы сохранены, SP после RET равен входному+2, RAM стека не записывается
                ; Corrupt:
                ;   HL, DE, BC, AF, R, I, IM, IFF, 257 байтов таблицы IM2 и три байта переходника
                ; Note:
                ;   первое DI защищает построение от маскируемых IRQ, EI перед RET разрешает их после следующей инструкции
                ;   собственных CALL, PUSH и портов нет, выполняются ровно 260 записей RAM без временного стека
                ;   без внешних задержек выполняются 530 M1 и 5503 базовых такта
                ;   R сохраняет бит 7, младшие семь увеличены на 530 по модулю 128
                ; -----------------------------------------
                ; заполнение всех 257 байтов, включая второй байт вектора для значения шины #FF
Entry:          DI
                LD HL, @ArchiveEngineConst.VectorAddress
                LD D, H
                LD E, L
                INC DE
                LD (HL), @ArchiveEngineConst.VectorValue
                LD BC, @ArchiveEngineConst.VectorTail
                LDIR

                ; формирование переходника, выбор таблицы и разрешение IRQ после возврата
                LD A, @ArchiveEngineConst.JumpOpcode
                LD (@ArchiveEngineState.VectorJump), A
                LD HL, @ArchiveEngine.Interrupt.Entry
                LD (@ArchiveEngineState.VectorTarget), HL
                LD A, @ArchiveEngineConst.VectorPage
                LD I, A
                IM 2
                EI
                RET

                endmodule
                endmodule
