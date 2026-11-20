                module Station
                module SplitGlyphEdge2
                ; Документация [Station](../../Docs/FunctionDetails/Station.md)
                ; Подробный разбор [GlyphRendering.md](../../Docs/GlyphRendering.md)
                ; -----------------------------------------
                ; XOR префикса глифа до следующего знакоместа, сдвиг вправо на 2 пикселей, только крайний байт экрана
                ; исходная запись 4, файловые смещения #5220..#5265
                ; In:
                ;   HL - рабочий адрес экранной строки, DE - рабочий адрес строки глифа, Carry=0
                ;   CPU-стек содержит FGlyphFrame, подготовленный DrawGlyph, обычный CALL с одним адресом возврата недопустим
                ;   восемь строк либо RowsN должны соответствовать выбранному слову FGlyphRoute, правый край соответствует варианту процедуры
                ;   HL указывает на колонку 31, N=1..7 завершает текущее знакоместо
                ;   HL' указывает на второе слово FGlyphRoute с адресом оставшихся 8-N строк DrawGlyphEdge2
                ; Out:
                ;   выведенные пиксели объединены с bitmap через XOR, управление завершается общим ReturnGlyph
                ;   AF=#0045, обычные и альтернативные регистры восстановлены из FGlyphFrame, SP увеличен на размер этого кадра
                ; Corrupt:
                ;   HL, DE, BC, AF, HL', DE', BC', AF', R, bitmap, GlyphState.DispatchTarget, регистры заменяются сохранёнными значениями кадра
                ; Note:
                ;   сдвиг по X равен 2, в каждой строке первый вклад равен байту глифа SHR 2
                ;   второй байт экрана не записывается, пиксели правее 255 отсекаются
                ;   префикс завершает текущее знакоместо, корректирует HL и через второе слово FGlyphRoute передаёт управление остатку
                ;   индексные регистры, I и IFF сохраняются, атрибуты не записываются
                ;   контракт относится к исходным XOR-инструкциям и кадру DrawGlyph, отдельного самостоятельного интерфейса здесь нет
                ;   собственный префикс даёт 8*N+6 M1 при переполнении L+32, иначе 8*N+9 M1, SRL A учитывает две M1
                ;   NextRoute, остаток DrawGlyphEdge2 и ReturnGlyph доводят цепочку до 92 либо 95 M1 соответственно
                ;   каждая строка записывает один XOR-байт глифа SHR 2, два правых пикселя отсекаются, NextRoute обнуляет Carry перед остатком
                ;   R сохраняет бит 7, CPU-стек только читается, SP после возврата увеличен на 16
                ; -----------------------------------------
                ; вывод семи строк до границы знакоместа, сдвиг вправо на 2 пикселей, только крайний байт экрана, RowsN сокращают префикс до N строк
Entry:          LD A, (DE)
                RRA
                SRL A
                XOR (HL)
                LD (HL), A
                INC E
                INC H
Rows6:          LD A, (DE)
                RRA
                SRL A
                XOR (HL)
                LD (HL), A
                INC E
                INC H
Rows5:          LD A, (DE)
                RRA
                SRL A
                XOR (HL)
                LD (HL), A
                INC E
                INC H
Rows4:          LD A, (DE)
                RRA
                SRL A
                XOR (HL)
                LD (HL), A
                INC E
                INC H
Rows3:          LD A, (DE)
                RRA
                SRL A
                XOR (HL)
                LD (HL), A
                INC E
                INC H
Rows2:          LD A, (DE)
                RRA
                SRL A
                XOR (HL)
                LD (HL), A
                INC E
                INC H
Rows1:          LD A, (DE)
                RRA
                SRL A
                XOR (HL)
                LD (HL), A
                INC E
                INC H
                ; расчёт адреса следующей строки знакомест после завершения текущей восьмистрочной группы
WrapRow:        LD A, L
                ADD A, @ScreenConst.ByteColumns
                LD L, A
                JR C, @Station.SplitGlyphEdge2.NextPart                         ; переход, если младший байт переполнился, старшая часть уже соответствует следующей трети экрана

                LD A, H
                SUB @ScreenConst.PixelsPerChar
                LD H, A
                ; возврат к табличному указателю второго слова и выбор оставшихся строк глифа
NextPart:       EXX
                JP @Station.DrawGlyph.NextRoute

                endmodule
                endmodule
