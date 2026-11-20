                module Station
                module DescribeCurrentKey
                ; Документация [Station](../../Docs/FunctionDetails/Station.md)
                ; Подробный разбор [точная формула ключа и банковый договор](../../Docs/WorldSignature.md)
                ; -----------------------------------------
                ; Чтение текущего пятибайтового ключа и получение его банковой характеристики
                ; исходная запись 4, файловые смещения #4464..#446D
                ; In:
                ;   SignatureInput.Entry содержит физический FSignatureInput, выполняется договор DescribeKeyBanked
                ; Out:
                ;   HL - H код строя 0..3 внутри трёх политических областей либо 4 вне них, L уровень 1..16
                ;   DE - D код политической области 0..3, E код типа экономики 0..3, BC сохранён
                ;   AF - A число планет системы 0..6, max((((FirstWord.high XOR FirstWord.low XOR SecondWord.high XOR SecondWord.low) AND 7)-1),0)
                ;   если XOR AND 7 равен 0, F=#44, если 1, F=#42, иначе F=#02, Z означает A=0
                ;   рабочий FSignatureKey по #631C содержит состояние после Variant+1 шагов
                ;   HL', DE', BC' сохранены
                ;   AF' - страница (входная CurrentPage AND #F8) OR #10 и F от её OR, AF результата сохранён
                ;   IX, IY, I и IFF сохранены, SP восстановлен
                ;   порт и тень выбирают сначала (старое AND #F8) OR #11, затем (старое AND #F8) OR #10
                ; Corrupt:
                ;   HL, DE, AF, AF', R, WorkKey, CurrentPage, порт #7FFD и временный CPU-стек
                ; Note:
                ;   через ядро MAP меняются четыре байта WorkKey, два раза CurrentPage и соответствующий порт, временные CALL и сохранения пишут CPU-стек
                ;   исходный возврат сохраняется, POP не очищает временные байты, полный R зависит от области и Variant
                ;   собственный префикс DescribeCurrentKey читает три поля за четыре M1 и последовательно входит в DescribeKeyBanked без записи RAM
                ;   входные HL, DE и A заменяются тремя физическими полями текущего ключа
                ;   последовательное исполнение идёт в DescribeKeyBanked.asm без дополнительного CALL
                ;   H=0..4 выбирает Демократия, Диктатура, Анархия, Необитаемая, Неизвестный, E=0..3 выбирает агрокультурная, культурная, технологическая, общая
                ; -----------------------------------------
                ; чтение двух исходных слов текущего пятибайтового ключа
Entry:          LD HL, (@SignatureInput.Entry + FSignatureInput.FirstWord)
                LD DE, (@SignatureInput.Entry + FSignatureInput.SecondWord)
                ; чтение Variant, задающего 1..256 шагов характеристики
                LD A, (@SignatureInput.Entry + FSignatureInput.Variant)
                ; JP @Station.DescribeKeyBanked.Entry, продолжение в DescribeKeyBanked.asm

                endmodule
                endmodule
