                module Station
                module DrawGlyphShift3
                ; Документация [Station](../../Docs/FunctionDetails/Station.md)
                ; Подробный разбор [GlyphRendering.md](../../Docs/GlyphRendering.md)
                ; -----------------------------------------
                ; XOR строк глифа, сдвиг вправо на 3 пикселей, до двух соседних байтов
                ; исходная запись 4, файловые смещения #5266..#530E
                ; In:
                ;   HL - рабочий адрес экранной строки, DE - рабочий адрес строки глифа, Carry=0
                ;   CPU-стек содержит FGlyphFrame, подготовленный DrawGlyph, обычный CALL с одним адресом возврата недопустим
                ;   восемь строк либо RowsN должны соответствовать выбранному слову FGlyphRoute, правый край соответствует варианту процедуры
                ;   первая байтовая колонка равна 0..30, N строк не пересекают границу знакоместа
                ; Out:
                ;   выведенные пиксели объединены с bitmap через XOR, управление завершается общим ReturnGlyph
                ;   AF=#0045, обычные и альтернативные регистры восстановлены из FGlyphFrame, SP увеличен на размер этого кадра
                ; Corrupt:
                ;   HL, DE, BC, AF, HL', DE', BC', AF', R, bitmap, регистры заменяются сохранёнными значениями кадра
                ; Note:
                ;   сдвиг по X равен 3, в каждой строке первый вклад равен байту глифа SHR 3
                ;   второй вклад равен младшим восьми битам байта глифа SHL (8-сдвиг), при нулевом сдвиге второй байт не требуется
                ;   Entry выводит восемь строк, вход RowsN начинает с нужного места развёрнутого блока и выводит N строк
                ;   индексные регистры, I и IFF сохраняются, атрибуты не записываются
                ;   контракт относится к исходным XOR-инструкциям и кадру DrawGlyph, отдельного самостоятельного интерфейса здесь нет
                ;   для N=1..8 собственный код даёт 20*N-1 M1, три RR C учитывают по две M1, ReturnGlyph добавляет 13 M1
                ;   первая запись равна XOR байта глифа SHR 3, вторая равна XOR трёх младших битов глифа в разрядах 7..5
                ;   первой RRA нужен Carry=0, нулевой C обеспечивает нулевой Carry для последующих RRA строки, между строками его обнуляет XOR
                ;   R учитывает 20*N+12 M1 полной цепочки, бит 7 сохранён, стек только читается, SP после выхода увеличен на 16
                ; -----------------------------------------
                ; вывод восьми строк глифа, сдвиг вправо на 3 пикселей, до двух соседних байтов, дополнительные входы RowsN выводят последние N строк
Entry:          LD C, #00
                LD A, (DE)
                RRA
                RR C
                RRA
                RR C
                RRA
                RR C
                XOR (HL)
                LD (HL), A
                INC L
                INC E
                LD A, C
                XOR (HL)
                LD (HL), A
                DEC L
                INC H
Rows7:          LD C, #00
                LD A, (DE)
                RRA
                RR C
                RRA
                RR C
                RRA
                RR C
                XOR (HL)
                LD (HL), A
                INC L
                INC E
                LD A, C
                XOR (HL)
                LD (HL), A
                DEC L
                INC H
Rows6:          LD C, #00
                LD A, (DE)
                RRA
                RR C
                RRA
                RR C
                RRA
                RR C
                XOR (HL)
                LD (HL), A
                INC L
                INC E
                LD A, C
                XOR (HL)
                LD (HL), A
                DEC L
                INC H
Rows5:          LD C, #00
                LD A, (DE)
                RRA
                RR C
                RRA
                RR C
                RRA
                RR C
                XOR (HL)
                LD (HL), A
                INC L
                INC E
                LD A, C
                XOR (HL)
                LD (HL), A
                DEC L
                INC H
Rows4:          LD C, #00
                LD A, (DE)
                RRA
                RR C
                RRA
                RR C
                RRA
                RR C
                XOR (HL)
                LD (HL), A
                INC L
                INC E
                LD A, C
                XOR (HL)
                LD (HL), A
                DEC L
                INC H
Rows3:          LD C, #00
                LD A, (DE)
                RRA
                RR C
                RRA
                RR C
                RRA
                RR C
                XOR (HL)
                LD (HL), A
                INC L
                INC E
                LD A, C
                XOR (HL)
                LD (HL), A
                DEC L
                INC H
Rows2:          LD C, #00
                LD A, (DE)
                RRA
                RR C
                RRA
                RR C
                RRA
                RR C
                XOR (HL)
                LD (HL), A
                INC L
                INC E
                LD A, C
                XOR (HL)
                LD (HL), A
                DEC L
                INC H
Rows1:          LD C, #00
                LD A, (DE)
                RRA
                RR C
                RRA
                RR C
                RRA
                RR C
                XOR (HL)
                LD (HL), A
                INC L
                LD A, C
                XOR (HL)
                LD (HL), A
                EXX
                JP @Station.ReturnGlyph.Entry

                endmodule
                endmodule
