                module Intro
                module RunAttributeWriter
                ; документация [Intro](../../Docs/FunctionDetails/Intro.md)
                ; документация [алгоритм и проверка](../../Docs/IntroPresentAttributes.md)
                ; -----------------------------------------
                ; выполнение 32 генерируемых пар POP HL и LD (nn), HL с восстановлением SP
                ; исходная запись 3, файловые смещения #05A4..#062C
                ; In:
                ;   HL - адрес 32 последовательных little-endian слов, DE, BC и AF сохраняемый контекст
                ;   128 байтов 68A9..6928 уже заменены на 32 пары POP HL и LD (nn), HL
                ;   SP указывает внешний возврат, SavedSP доступен для записи, назначения не повреждают код, источники и CPU-стек
                ;   IRQ и NMI не вмешиваются во временный SP, для IRQ требуется DI либо проверенный вызов сразу после кадрового IRQ
                ; Out:
                ;   HL - последнее прочитанное слово, DE, BC и AF сохранены
                ;   HL', DE', BC', AF', IX и IY, I/IM/IFF и paging сохраняются собственным кодом
                ;   64 байта источника перенесены по адресам созданного кода, SavedSP содержит входной SP
                ;   SP восстановлен перед RET, после RET равен входному SP+2, CPU-стек не записывается
                ;   R получает 69 M1, младшие семь битов оборачиваются по модулю 128, бит 7 сохраняется
                ; Corrupt:
                ;   HL, R, SavedSP и 64 байта назначений
                ; Note:
                ;   NOP в исходном файле является исходным содержимым будущего исполняемого писателя, эти NOP не являются рабочим вариантом переноса
                ;   LD SP, HL превращает источник в поток POP, последний LD SP, nn восстанавливает исходный CPU-стек
                ;   все POP HL и LD (nn), HL сохраняют AF, специальный запрет IRQ сам код не выполняет
                ;   69 M1 составляют 3 подготовки, 32*2 созданного писателя и 2 восстановления SP и RET, исходные NOP в этот рабочий путь не входят
                ;   2304 изолированных профиля проверили настоящий созданный код, все регистры кроме T, R после каждой команды, восемь банков RAM и точный порядок записей
                ;   PresentAttributes проверен с IFF=1 после реального IM 1, поэтому обязательный DI не является точным описанием всех штатных вызовов
                ;   условие отсутствия IRQ во временный SP остаётся обязательным, произвольный несинхронизированный вызов с IFF=1 не доказан
                ; -----------------------------------------
                ; сохранение исходного CPU SP перед чтением 32 слов через POP.
Entry:          LD (IntroAttrState.SavedSP), SP
                LD SP, HL
                ; 128 байтов места для 32 генерируемых пар POP HL и LD (nn), HL
                ; исходные 128 NOP заменяются BuildAttributeWriter на 32 пары POP HL и LD (nn), HL.
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                NOP
                ; восстановление исходного CPU SP из SavedSP перед внешним RET.
                LD SP, #3131
                RET


                endmodule
                endmodule
