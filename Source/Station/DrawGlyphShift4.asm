                module Station
                module DrawGlyphShift4
                ; Документация [Station](../../Docs/FunctionDetails/Station.md)
                ; Подробный разбор [GlyphRendering.md](../../Docs/GlyphRendering.md)
                ; -----------------------------------------
                ; XOR строк глифа, сдвиг вправо на 4 пикселей, до двух соседних байтов
                ; исходная запись 4, файловые смещения #5456..#5513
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
                ;   сдвиг по X равен 4, в каждой строке первый вклад равен байту глифа SHR 4
                ;   второй вклад равен младшим восьми битам байта глифа SHL (8-сдвиг), при нулевом сдвиге второй байт не требуется
                ;   Entry выводит восемь строк, вход RowsN начинает с нужного места развёрнутого блока и выводит N строк
                ;   индексные регистры, I и IFF сохраняются, атрибуты не записываются
                ;   контракт относится к исходным XOR-инструкциям и кадру DrawGlyph, отдельного самостоятельного интерфейса здесь нет
                ;   собственный код даёт 23*N-2 M1 при N=1..8, четыре RR C учитывают по две M1
                ;   после EXX по B513 исполнение последовательно продолжается в ReturnGlyph по B514, настоящего JP нет
                ;   ReturnGlyph добавляет 13 M1, полная цепочка даёт 23*N+11 M1, бит 7 R сохраняется
                ;   первый XOR-вклад равен старшему полубайту глифа, второй равен младшему полубайту в разрядах 7..4 соседнего байта
                ;   стек только читается, SP после возврата увеличен на 16, порядок include DrawGlyphShift4 и ReturnGlyph жёсткий
                ; -----------------------------------------
                ; вывод восьми строк глифа, сдвиг вправо на 4 пикселей, до двух соседних байтов, дополнительные входы RowsN выводят последние N строк
Entry:          LD C, #00
                LD A, (DE)
                RRA
                RR C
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
                RRA
                RR C
                XOR (HL)
                LD (HL), A
                INC L
                LD A, C
                XOR (HL)
                LD (HL), A
                EXX
                ; JP @Station.ReturnGlyph.Entry, продолжение в ReturnGlyph.asm

                endmodule
                endmodule
