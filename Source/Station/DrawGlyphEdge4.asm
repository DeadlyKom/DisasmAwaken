                module Station
                module DrawGlyphEdge4
                ; Документация [Station](../../Docs/FunctionDetails/Station.md)
                ; Подробный разбор [GlyphRendering.md](../../Docs/GlyphRendering.md)
                ; -----------------------------------------
                ; XOR строк глифа, сдвиг вправо на 4 пикселей, только крайний байт экрана
                ; исходная запись 4, файловые смещения #55D7..#5630
                ; In:
                ;   HL - рабочий адрес экранной строки, DE - рабочий адрес строки глифа
                ;   CPU-стек содержит FGlyphFrame, подготовленный DrawGlyph, обычный CALL с одним адресом возврата недопустим
                ;   восемь строк либо RowsN должны соответствовать выбранному слову FGlyphRoute, правый край соответствует варианту процедуры
                ;   HL указывает на колонку 31, N строк не пересекают границу знакоместа, входной Carry произволен
                ; Out:
                ;   выведенные пиксели объединены с bitmap через XOR, управление завершается общим ReturnGlyph
                ;   AF=#0045, обычные и альтернативные регистры восстановлены из FGlyphFrame, SP увеличен на размер этого кадра
                ; Corrupt:
                ;   HL, DE, BC, AF, HL', DE', BC', AF', R, bitmap, регистры заменяются сохранёнными значениями кадра
                ; Note:
                ;   сдвиг по X равен 4, в каждой строке первый вклад равен байту глифа SHR 4
                ;   второй байт экрана не записывается, пиксели правее 255 отсекаются
                ;   Entry выводит восемь строк, вход RowsN начинает с нужного места развёрнутого блока и выводит N строк
                ;   индексные регистры, I и IFF сохраняются, атрибуты не записываются
                ;   контракт относится к исходным XOR-инструкциям и кадру DrawGlyph, отдельного самостоятельного интерфейса здесь нет
                ;   четыре RRA и AND #0F дают SHR 4 независимо от входного Carry, младший полубайт глифа за экраном отсекается
                ;   для N=1..8 собственный код даёт 10*N M1, настоящий JP ведёт в ReturnGlyph и учтён в этом числе
                ;   ReturnGlyph добавляет 13 M1, бит 7 R сохранён, каждая строка записывает один XOR-байт
                ;   CPU-стек только читается, SP после возврата увеличен на 16
                ; -----------------------------------------
                ; вывод восьми строк глифа, сдвиг вправо на 4 пикселей, только крайний байт экрана, дополнительные входы RowsN выводят последние N строк
Entry:          LD A, (DE)
                RRA
                RRA
                RRA
                RRA
                AND #0F
                XOR (HL)
                LD (HL), A
                INC E
                INC H
Rows7:          LD A, (DE)
                RRA
                RRA
                RRA
                RRA
                AND #0F
                XOR (HL)
                LD (HL), A
                INC E
                INC H
Rows6:          LD A, (DE)
                RRA
                RRA
                RRA
                RRA
                AND #0F
                XOR (HL)
                LD (HL), A
                INC E
                INC H
Rows5:          LD A, (DE)
                RRA
                RRA
                RRA
                RRA
                AND #0F
                XOR (HL)
                LD (HL), A
                INC E
                INC H
Rows4:          LD A, (DE)
                RRA
                RRA
                RRA
                RRA
                AND #0F
                XOR (HL)
                LD (HL), A
                INC E
                INC H
Rows3:          LD A, (DE)
                RRA
                RRA
                RRA
                RRA
                AND #0F
                XOR (HL)
                LD (HL), A
                INC E
                INC H
Rows2:          LD A, (DE)
                RRA
                RRA
                RRA
                RRA
                AND #0F
                XOR (HL)
                LD (HL), A
                INC E
                INC H
Rows1:          LD A, (DE)
                RRA
                RRA
                RRA
                RRA
                AND #0F
                XOR (HL)
                LD (HL), A
                EXX
                JP @Station.ReturnGlyph.Entry

                endmodule
                endmodule
