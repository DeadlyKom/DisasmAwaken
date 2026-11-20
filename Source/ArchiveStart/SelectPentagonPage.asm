                module ArchiveStart
                module SelectPentagonPage
                ; Документация [меню BANK](../../Docs/BankStripArchiveConsumer.md)
                ; -----------------------------------------
                ; выбор страницы Pentagon одним значением #7FFD
                ; In:
                ;   AF - A, логический код 0..255, Visible равен 0 либо 1, CurrentCode доступен для записи
                ; Out:
                ;   HL, DE сохранены, BC=#7FFD
                ;   AF - A=(входной A AND 7) OR ((входной A AND 8)<<3) OR (Visible<<3) OR #10
                ;   F задаётся последним OR B, Sign, Zero, Carry, Half Carry и N сброшены, P/V показывает чётность результата
                ;   HL', DE', BC', AF', IX, IY, I и IFF сохранены, SP обычного возврата равен входному SP+2
                ;   CurrentCode содержит полный входной A, в #7FFD записано итоговое A
                ; Corrupt:
                ;   BC, AF, R, CurrentCode, порт #7FFD и отображение страниц, два временных байта ниже входного SP
                ; Note:
                ;   биты 7..4 входного кода сохраняются в CurrentCode, но не входят в формирование выходного порта
                ;   бит 3 кода задаёт бит 6 порта, Visible задаёт бит 3, бит 4 всегда установлен
                ;   исходные A и F сохраняются PUSH AF и остаются в двух байтах RAM после POP, входное слово возврата не переписывается
                ;   собственное исполнение занимает 27 M1 без IRQ, аппаратное соответствие расширенных страниц проверяется отдельно
                ; -----------------------------------------
                ; сохранение логического кода и перенос разряда расширения
Entry:          LD (@ArchiveStartData.Page.CurrentCode), A
                PUSH AF
                AND #08
                SLA A
                SLA A
                SLA A
                LD B, A
                POP AF

                ; соединение расширения с младшими тремя разрядами
                AND #07
                OR B
                LD B, A

                ; добавление бита показа и запись итогового байта #7FFD
                LD A, (@ArchiveStartData.Page.Visible)
                SLA A
                SLA A
                SLA A
                OR @ArchiveStartConst.BaseRomBit
                OR B
                LD BC, @Hardware.PagingPort
                OUT (C), A
                RET

                endmodule
                endmodule
