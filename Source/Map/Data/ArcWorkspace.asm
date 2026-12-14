                module MapArcWork
                ; Документация [поля и исходные значения состояния дуги](../../../Docs/ArcWorkspace.md)
                assert $ == #DFAB
                ; AbsY=0, AbsX=0, QuadrantCode=0F по авторскому RDS, роль старших битов не установлена, Radius=28
                ; Два младших бита QuadrantCode задают признаки знака, C000 заменяет весь байт значением 0..3.
                ; В STARHIDE биты 2 и 3 сообщали, что соответствующий модуль координаты не превышает глубину.
                ; История [сравнения с глубиной в STARHIDE](../../../Docs/ArcWorkspace.md#сравнения-с-глубиной-в-раннем-starhide).
                ; Старшие разряды могут сохраняться в возвращённом A, биты 3 и 5 влияют также на F3 и F5 в проверенных профилях.
                ; [Старшие биты и остаточный AF](../../../Docs/ArcWorkspace.md#раздельное-влияние-старших-битов-на-af)
                ; OffsetY, OffsetX, RowY, CenterX, StartY исходно нулевые
                ; RasterStack=0, SqrtTarget=0, LeftMask=0, RasterDown=0
                ; UpperRow=4000, LowerRow=5800, это исходные адреса до настройки окна
                ; MaxY, ReferenceX, HalfY и обе копии HalfX исходно нулевые
State:          FMapArcWorkspace { #00, #00, #0F, #28, #00, #00, #00, #00, #00, #0000, #0000, #00, #00, #4000, #5800, #00, #00, #00, #00, #00 }
                assert $ == #DFC3
                endmodule
