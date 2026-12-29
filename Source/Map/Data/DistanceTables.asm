                module MapMathTables
                ; документация [квадраты](../../../Docs/MapMath.md#таблица-квадратов) и [оценка корня](../../../Docs/SeededRoot.md#граница-прямого-представления)
                ; -----------------------------------------
                ; квадрат байта, индекс L остаётся тем же после INC H
                assert $ == #E900
SquareLow:      incbin "../Resources/Squares.bin", #0000, #0100                 ; младшие байты квадратов
SquareHigh:     incbin "../Resources/Squares.bin", #0100, #0100                 ; старшие байты квадратов
                assert SquareLow == MapConst.SquareLowPage * #100
                assert SquareHigh == SquareLow + #100 * FSquareTableByte
                ; -----------------------------------------
                ; выбор по старшему байту D, исходное приближение r и его квадрат
                ; до #E9 хранятся дополнение r и отрицательный квадрат
                ; от #E9 хранятся сам r и положительный квадрат, инструкции чтения прежние
                assert $ == #EB00
Seed:           incbin "../Resources/RootSeeds.bin", #0000, #00E9               ; дополнение r, исключения при индексах #09, #A9 и #E1
DirectSeed:     incbin "../Resources/RootSeeds.bin", #00E9, #0017               ; прямое значение r до CPL
OffsetLow:      incbin "../Resources/RootSeeds.bin", #0100, #00E9               ; младший байт отрицательного квадрата
DirectLow:      incbin "../Resources/RootSeeds.bin", #01E9, #0017               ; младший байт положительного квадрата
OffsetHigh:     incbin "../Resources/RootSeeds.bin", #0200, #00E9               ; старший байт отрицательного квадрата
DirectHigh:     incbin "../Resources/RootSeeds.bin", #02E9, #0017               ; старший байт положительного квадрата
                ; проверка трёх страниц и одинаковой границы смены представления
                assert Seed == MapRootConst.SeedPage * #100
                assert OffsetLow == MapRootConst.OffsetLowPage * #100
                assert OffsetHigh == MapRootConst.OffsetHighPage * #100
                assert DirectSeed - Seed == MapRootConst.DirectStart
                assert DirectLow - OffsetLow == MapRootConst.DirectStart
                assert DirectHigh - OffsetHigh == MapRootConst.DirectStart
                assert $ == Seed + 3 * #100 * FRootCacheByte
                assert $ == #EE00
                ; -----------------------------------------
                endmodule
