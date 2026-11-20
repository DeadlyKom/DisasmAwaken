                module Station
                module SplitGlyphShift5
                ; Документация [Station](../../Docs/FunctionDetails/Station.md)
                ; Подробный разбор [GlyphRendering.md](../../Docs/GlyphRendering.md)
                ; -----------------------------------------
                ; XOR префикса глифа до следующего знакоместа, сдвиг вправо на 5 пикселей, до двух соседних байтов
                ; исходная запись 4, файловые смещения #5735..#57D5
                ; In:
                ;   HL - рабочий адрес экранной строки, DE - рабочий адрес строки глифа
                ;   CPU-стек содержит FGlyphFrame, подготовленный DrawGlyph, обычный CALL с одним адресом возврата недопустим
                ;   восемь строк либо RowsN должны соответствовать выбранному слову FGlyphRoute, правый край соответствует варианту процедуры
                ;   первая байтовая колонка равна 0..30, N=1..7 завершает текущее знакоместо, входной Carry произволен
                ;   HL' указывает на второе слово FGlyphRoute с адресом оставшихся 8-N строк DrawGlyphShift5
                ; Out:
                ;   выведенные пиксели объединены с bitmap через XOR, управление завершается общим ReturnGlyph
                ;   AF=#0045, обычные и альтернативные регистры восстановлены из FGlyphFrame, SP увеличен на размер этого кадра
                ; Corrupt:
                ;   HL, DE, BC, AF, HL', DE', BC', AF', R, bitmap, GlyphState.DispatchTarget, регистры заменяются сохранёнными значениями кадра
                ; Note:
                ;   сдвиг по X равен 5, в каждой строке первый вклад равен байту глифа SHR 5
                ;   второй вклад равен младшим восьми битам байта глифа SHL (8-сдвиг), при нулевом сдвиге второй байт не требуется
                ;   префикс завершает текущее знакоместо, корректирует HL и через второе слово FGlyphRoute передаёт управление остатку
                ;   индексные регистры, I и IFF сохраняются, атрибуты не записываются
                ;   контракт относится к исходным XOR-инструкциям и кадру DrawGlyph, отдельного самостоятельного интерфейса здесь нет
                ;   XOR A обнуляет накопитель и Carry перед тремя парами RL C и RLA, каждая строка записывает два XOR-байта bitmap
                ;   собственный префикс даёт 21*N+6 M1 при переполнении L+32, иначе 21*N+9 M1, три RL C учитывают по две M1
                ;   NextRoute, остаток DrawGlyphShift5 и ReturnGlyph доводят цепочку до 195 либо 198 M1 соответственно
                ;   R сохраняет бит 7, CPU-стек только читается, SP после возврата увеличен на 16
                ; -----------------------------------------
                ; вывод семи строк до границы знакоместа, сдвиг вправо на 5 пикселей, до двух соседних байтов, RowsN сокращают префикс до N строк
Entry:          LD A, (DE)
                LD C, A
                XOR A
                RL C
                RLA
                RL C
                RLA
                RL C
                RLA
                XOR (HL)
                LD (HL), A
                INC L
                INC E
                LD A, C
                XOR (HL)
                LD (HL), A
                DEC L
                INC H
Rows6:          LD A, (DE)
                LD C, A
                XOR A
                RL C
                RLA
                RL C
                RLA
                RL C
                RLA
                XOR (HL)
                LD (HL), A
                INC L
                INC E
                LD A, C
                XOR (HL)
                LD (HL), A
                DEC L
                INC H
Rows5:          LD A, (DE)
                LD C, A
                XOR A
                RL C
                RLA
                RL C
                RLA
                RL C
                RLA
                XOR (HL)
                LD (HL), A
                INC L
                INC E
                LD A, C
                XOR (HL)
                LD (HL), A
                DEC L
                INC H
Rows4:          LD A, (DE)
                LD C, A
                XOR A
                RL C
                RLA
                RL C
                RLA
                RL C
                RLA
                XOR (HL)
                LD (HL), A
                INC L
                INC E
                LD A, C
                XOR (HL)
                LD (HL), A
                DEC L
                INC H
Rows3:          LD A, (DE)
                LD C, A
                XOR A
                RL C
                RLA
                RL C
                RLA
                RL C
                RLA
                XOR (HL)
                LD (HL), A
                INC L
                INC E
                LD A, C
                XOR (HL)
                LD (HL), A
                DEC L
                INC H
Rows2:          LD A, (DE)
                LD C, A
                XOR A
                RL C
                RLA
                RL C
                RLA
                RL C
                RLA
                XOR (HL)
                LD (HL), A
                INC L
                INC E
                LD A, C
                XOR (HL)
                LD (HL), A
                DEC L
                INC H
Rows1:          LD A, (DE)
                LD C, A
                XOR A
                RL C
                RLA
                RL C
                RLA
                RL C
                RLA
                XOR (HL)
                LD (HL), A
                INC L
                INC E
                LD A, C
                XOR (HL)
                LD (HL), A
                DEC L
                INC H
                ; расчёт адреса следующей строки знакомест после завершения текущей восьмистрочной группы
WrapRow:        LD A, L
                ADD A, @ScreenConst.ByteColumns
                LD L, A
                JR C, @Station.SplitGlyphShift5.NextPart                        ; переход, если младший байт переполнился, старшая часть уже соответствует следующей трети экрана

                LD A, H
                SUB @ScreenConst.PixelsPerChar
                LD H, A
                ; возврат к табличному указателю второго слова и выбор оставшихся строк глифа
NextPart:       EXX
                JP @Station.DrawGlyph.NextRoute

                endmodule
                endmodule
