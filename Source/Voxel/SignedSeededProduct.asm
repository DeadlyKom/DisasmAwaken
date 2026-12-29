                module Voxel
                module SignedSeededProduct
                ; внутренние входы [алгоритм](../../Docs/ArithmeticFinalInternalLabels.md)
                ; документация [Voxel](../../Docs/FunctionDetails/Voxel.md)
                ; подробный разбор [накопитель, точные выходы и исходные M1](../../Docs/Effects.md)
                ; -----------------------------------------
                ; знаковое табличное произведение с использованием входного IY как младшей части накопителя
                ; исходная запись 20, файловые смещения #28A1..#2964
                ; In:
                ;   HL - первое знаковое слово, BC - второе знаковое слово, X и Y их беззнаковые модули
                ;   AF' - исходный Carry влияет только на два младших бита записываемого операнда E913, результат от него не зависит
                ;   IY - U, исходная беззнаковая младшая часть накопителя, W определён формулой Effects.md
                ; Out:
                ;   HL - M либо -M по модулю 65536, M=(W SHR 15) AND FFFF, знак берётся из XOR исходных старших байтов
                ;   DE - X, BC=0, модули 8000 трактуются как беззнаковые 32768
                ;   AF - при неотрицательном знаке A равен XOR исходных старших байтов, F от этого XOR
                ;   при отрицательном знаке A равен NOT старший_байт_M, F после CPL сохраняет S, Z, P/V, C от XOR знаков
                ;   HL', DE', BC' сохранены, AF' содержит удвоенный старший байт итогового IY и F последнего ADC HL, HL
                ;   IX сохранён, IY=W AND FFFF остаётся беззнаковым даже при отрицательном знаке результата
                ;   I, IM и IFF сохранены, SP после RET равен входному+2
                ; Corrupt:
                ;   HL, DE, BC, AF, AF', IY, R и байт изменяемого операнда E913
                ; Note:
                ;   входной IY влияет на результат, младшая часть первой стадии заменяется этим входным значением
                ;   младшие шесть битов модуля BC и следующие восемь битов обрабатываются двумя стадиями, биты 15 и 14 игнорируются
                ;   знак определяется XOR исходных знаков даже при нулевом модуле одного из слов
                ;   байт E913 равен ((Y SHL 2) OR (2*K) OR (Y SHR 15)) AND FF, K исходный Carry альтернативного AF
                ;   два младших бита E913 не входят в шесть проверяемых битов второй стадии, арифметический результат от K не зависит
                ;   выполняются 115+7*NHL+7*NBC+8*NS+2*U8+4*L6 M1, NHL и NBC признаки отрицательных входов, NS их XOR
                ;   U8 число единиц в (Y SHR 6) AND FF, L6 число единиц в Y AND 3F, бит 7 R сохраняется без прерываний
                ;   RAM меняется только одной записью E913, CPU-стек только читается, внешний адрес возврата сохранён
                ; -----------------------------------------
                ; сохранение знака результата отдельно от модулей входных слов
Entry:          LD A, B
                XOR H
                EX AF, AF'
                BIT 7, H
                JR Z, Voxel.SignedSeededProduct.CheckBCSign                     ; переход, если первый множитель неотрицателен, его модуль уже готов


                LD A, L
                CPL
                LD L, A
                LD A, H
                CPL
                LD H, A
                INC HL
CheckBCSign:    BIT 7, B
                JR Z, Voxel.SignedSeededProduct.SplitMagnitude                  ; переход, если второй множитель неотрицателен, его модуль уже готов


                LD A, C
                CPL
                LD C, A
                LD A, B
                CPL
                LD B, A
                INC BC
SplitMagnitude: LD A, C
                RLA
                RL B
                RLA
                RL B
                LD (VoxelBasisState.LowerBits), A
                EX DE, HL
                XOR A
                LD C, A
                LD H, C
                LD L, C
                RL B
                JR NC, Voxel.SignedSeededProduct.UpperShift1                    ; переход, если разряд 13 модуля BC нулевой, слагаемое DE пропускается


                ADD HL, DE
                ADC A, C
UpperShift1:    ADD HL, HL
                ADC A, A
                RL B
                JR NC, Voxel.SignedSeededProduct.UpperShift2                    ; переход, если разряд 12 модуля BC нулевой, слагаемое DE пропускается


                ADD HL, DE
                ADC A, C
UpperShift2:    ADD HL, HL
                ADC A, A
                RL B
                JR NC, Voxel.SignedSeededProduct.UpperShift3                    ; переход, если разряд 11 модуля BC нулевой, слагаемое DE пропускается


                ADD HL, DE
                ADC A, C
UpperShift3:    ADD HL, HL
                ADC A, A
                RL B
                JR NC, Voxel.SignedSeededProduct.UpperShift4                    ; переход, если разряд 10 модуля BC нулевой, слагаемое DE пропускается


                ADD HL, DE
                ADC A, C
UpperShift4:    ADD HL, HL
                ADC A, A
                RL B
                JR NC, Voxel.SignedSeededProduct.UpperShift5                    ; переход, если разряд 9 модуля BC нулевой, слагаемое DE пропускается


                ADD HL, DE
                ADC A, C
UpperShift5:    ADD HL, HL
                ADC A, A
                RL B
                JR NC, Voxel.SignedSeededProduct.UpperShift6                    ; переход, если разряд 8 модуля BC нулевой, слагаемое DE пропускается


                ADD HL, DE
                ADC A, C
UpperShift6:    ADD HL, HL
                ADC A, A
                RL B
                JR NC, Voxel.SignedSeededProduct.UpperShift7                    ; переход, если разряд 7 модуля BC нулевой, слагаемое DE пропускается


                ADD HL, DE
                ADC A, C
UpperShift7:    ADD HL, HL
                ADC A, A
                RL B
                JR NC, Voxel.SignedSeededProduct.UpperShift8                    ; переход, если разряд 6 модуля BC нулевой, слагаемое DE пропускается


                ADD HL, DE
                ADC A, C
UpperShift8:    ADD HL, HL
                EX DE, HL
                ; чтение входного IY вместо младшего результата первой стадии, зависимость накопителя от вызывающего кода
                LD E, IYL
                LD D, IYH
                EX DE, HL
                LD L, A
                LD H, C
                ADC HL, HL
                assert $ + 1 == VoxelBasisState.LowerBits
                LD A, #00
                RLA
                JR NC, Voxel.SignedSeededProduct.LowerShift1                    ; переход, если разряд 5 модуля BC нулевой, слагаемое DE пропускается


                ADD IY, DE
                ADC HL, BC
LowerShift1:    ADD IY, IY
                ADC HL, HL
                RLA
                JR NC, Voxel.SignedSeededProduct.LowerShift2                    ; переход, если разряд 4 модуля BC нулевой, слагаемое DE пропускается


                ADD IY, DE
                ADC HL, BC
LowerShift2:    ADD IY, IY
                ADC HL, HL
                RLA
                JR NC, Voxel.SignedSeededProduct.LowerShift3                    ; переход, если разряд 3 модуля BC нулевой, слагаемое DE пропускается


                ADD IY, DE
                ADC HL, BC
LowerShift3:    ADD IY, IY
                ADC HL, HL
                RLA
                JR NC, Voxel.SignedSeededProduct.LowerShift4                    ; переход, если разряд 2 модуля BC нулевой, слагаемое DE пропускается


                ADD IY, DE
                ADC HL, BC
LowerShift4:    ADD IY, IY
                ADC HL, HL
                RLA
                JR NC, Voxel.SignedSeededProduct.LowerShift5                    ; переход, если разряд 1 модуля BC нулевой, слагаемое DE пропускается


                ADD IY, DE
                ADC HL, BC
LowerShift5:    ADD IY, IY
                ADC HL, HL
                RLA
                JR NC, Voxel.SignedSeededProduct.LowerShift6                    ; переход, если разряд 0 модуля BC нулевой, слагаемое DE пропускается


                ADD IY, DE
                ADC HL, BC
LowerShift6:    ADD IY, IY
                ADC HL, HL
                LD A, IYH
                ADD A, A
                ADC HL, HL
                EX AF, AF'
                RET P                                                           ; выход, если знаки исходных множителей совпадают, отрицание результата не требуется

                LD A, L
                CPL
                LD L, A
                LD A, H
                CPL
                LD H, A
                INC HL
                RET


                endmodule
                endmodule
