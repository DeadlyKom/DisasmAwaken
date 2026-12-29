                module Map
                module LoadHalfLimitArcInputs
                ; документация [подготовка альтернативных счётчиков дуги от полуширины окна](../../Docs/ArcHalfLimitInputs.md)
                ; -----------------------------------------
                ; загрузка смещений и разности полуширины окна для счётчиков дуги
                ; исходная запись 7, образ KARTA по C000, адреса E289..E298
                ; In:
                ;   MapArcState.OffsetX, OffsetY, HalfXLimit и StartY читаемы, на стеке внешний возврат
                ; Out:
                ;   HL, DE сохранены, BC содержит B=OffsetX и C=OffsetY
                ;   AF содержит A=StartY и F от вычитания HalfXLimit минус OffsetX
                ;   E' содержит StartY, C' содержит разность по модулю 256
                ;   SP увеличен на два, R получает десять M1, записей в RAM нет
                ; Corrupt:
                ;   BC, AF, E', C', R
                ; Note:
                ;   остальные альтернативные и индексные регистры, I, IM и IFF сохранены
                ;   арифметика байтовая, Carry от вычитания сохраняется при чтении StartY
                ;   в разобранных ветвях DrawClippedMapArc не используется, все четыре вызова идут в LoadClippedArcInputs
                ; -----------------------------------------
                ; [различие формул и загрузок банка 1](../../Docs/ArcHalfLimitInputs.md#вызовы-и-разные-владельцы-верхнего-окна)
                ; загрузка смещений без изменения HL и DE.
Entry:          LD BC, (MapArcState.OffsetY)
                ; расчёт разности полуширины окна и горизонтального смещения.
                LD A, (MapArcState.HalfXLimit)
                SUB B
                ; подготовка начального горизонтального счётчика в альтернативном C.
                EXX
                LD C, A
                ; загрузка начальной строки в альтернативный E с сохранением флагов вычитания.
                LD A, (MapArcState.StartY)
                LD E, A
                EXX
                RET

                assert Map.LoadHalfLimitArcInputs.Entry == Map.LoadArcRasterInputs.Entry + #11

                endmodule
                endmodule
