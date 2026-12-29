                module MapClipWork
                ; документация [состояние углов](../../../Docs/ClipCases.md)
                assert $ == #DE39
                ; исходные SeenFlags=0, BlockCode=0, это дисковый снимок до вызовов
                ; [проверка углов](../../../Docs/ArcWorkspace.md#обращения-ко-всей-рабочей-странице-карты) читает разряды 0..3, при отметке угла остальные разряды сохраняются
                ; [накопление отметок](../../../Docs/ClipCases.md#накопление-углов-карты-и-сброс-в-предпросмотре) продолжается между цепочками, загрузка KARTA обнуляет их
                ; запрос угла зависит от прежней отметки, при обычном возврате CP по #D4E2 задаёт [новые флаги](../../../Docs/ClipDispatchPrefixData.md#побочные-разряды-регистра-f)
Corners:        FClipCornerState { #00, #00 }
                assert MapClipState.CornerBlock == Corners.BlockCode
                assert $ == #DE3B
                endmodule
