                module ArchiveRun
                module XorMenuText
                ; Документация [архивное меню](../../Docs/StartArchiveMenu.md)
                ; -----------------------------------------
                ; наложение строки с нулевым терминатором исходным шрифтом
                ; In:
                ;   IX - начало строки, Cursor - адрес первого экранного знакоместа
                ;   достижим нулевой терминатор, байты выбранных глифов доступны в исходном шрифте
                ;   экран выбран, адреса вывода не пересекают текст, шрифт, код и кадр возврата, IRQ и NMI не вмешиваются
                ; Out:
                ;   подпись изменена XOR, IX указывает на терминатор, Cursor восстановлен
                ;   HL равен входному Cursor, BC сохранён, AF=0044 после проверки нулевого терминатора
                ;   DE у следующей восьмипиксельной строки последнего глифа, при пустом тексте входной DE сохранён
                ;   альтернативные регистры, IY, I, IM и IFF сохранены, SP равен входному SP+2
                ; Corrupt:
                ;   HL, DE, AF, IX, SP, R, байты bitmap подписи и ArchiveRunState.Menu.Cursor
                ;   два временных байта CPU-стека с сохранённым начальным адресом строки
                ; Note:
                ;   младший байт адреса увеличивается без переноса, строки меню помещаются в одной строке экрана
                ;   Cursor изменяется после каждого глифа, FinishMenuText восстанавливает его исходное слово
                ;   входной IX продвинут на число ненулевых символов, нулевой байт не потребляется
                ;   полный путь даёт 9+59*n M1 для n символов, включая FinishMenuText, бит 7 R сохранён
                ;   младшие семь битов R увеличены на это число по модулю 128
                ; -----------------------------------------
                ; сохранение начального адреса строки
Entry:          LD HL, (@ArchiveRunState.Menu.Cursor)
                PUSH HL

                ; проверка терминатора и выбор восьми строк глифа
NextGlyph:      LD A, (IX + #00)
                OR A
                JR Z, @ArchiveRun.FinishMenuText.Entry                          ; переход, если найден нулевой терминатор, восстановить начало строки

                INC IX
                SUB @ArchiveRunConst.GlyphBaseCode
                LD L, A
                LD H, #00
                ADD HL, HL
                ADD HL, HL
                ADD HL, HL
                LD DE, @ArchiveRunImages.Font
                ADD HL, DE
                LD DE, (@ArchiveRunState.Menu.Cursor)

                ; развёрнутое XOR наложение восьми строк глифа
                LD A, (DE)
                XOR (HL)
                LD (DE), A
                INC HL
                INC D
                LD A, (DE)
                XOR (HL)
                LD (DE), A
                INC HL
                INC D
                LD A, (DE)
                XOR (HL)
                LD (DE), A
                INC HL
                INC D
                LD A, (DE)
                XOR (HL)
                LD (DE), A
                INC HL
                INC D
                LD A, (DE)
                XOR (HL)
                LD (DE), A
                INC HL
                INC D
                LD A, (DE)
                XOR (HL)
                LD (DE), A
                INC HL
                INC D
                LD A, (DE)
                XOR (HL)
                LD (DE), A
                INC HL
                INC D
                LD A, (DE)
                XOR (HL)
                LD (DE), A
                INC HL
                INC D

                ; продвижение к следующему экранному столбцу
                LD HL, @ArchiveRunState.Menu.Cursor
                INC (HL)
                JR @ArchiveRun.XorMenuText.NextGlyph

                endmodule
                endmodule
