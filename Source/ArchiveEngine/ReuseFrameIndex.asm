                module ArchiveEngine
                module ReuseFrameIndex
                ; документация [кадры и действия](../../Docs/ArchiveEngineAnimation.md)
                ; -----------------------------------------
                ; перенос номера текущего шага в начальный индекс новой группы
                ; In:
                ;   IX - запись бойца
                ; Out:
                ;   BC - B, прежний индекс шага, C сохранён
                ; Corrupt:
                ;   BC
                ; Note:
                ;   при ударе на последнем шаге прыжка индекс 16 либо 12 совпадает с числом шагов удара
                ;   поэтому Steps + 14 × StepIndex указывает на [заголовок следующей группы](../../Docs/FighterAssets.md#перенос-индекса-прыжка-в-удар)
                ; -----------------------------------------
Entry:          LD B, (IX + FArchiveEngineFighter.StepIndex)
                RET

                endmodule
                endmodule
