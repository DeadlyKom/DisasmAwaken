                module Action
                module ResumeAfterRecordEffect
                ; документация [алгоритм и проверка](../../Docs/ActionRecordEffectResume.md)
                ; -----------------------------------------
                ; сброс флагов связи и продолжение обхода объектов
                ; исходная запись 17, адреса F7BF..F7C5
                ; In:
                ;   IX указывает исходную запись после PrepareLargeEffect, SP восстановлен
                ; Out:
                ;   LinkFlags получает ноль, управление передано F735 без нового возврата
                ; Corrupt:
                ;   LinkFlags и R, остальные регистры, AF и SP сохраняются
                ; Note:
                ;   семь исходных байтов выполняются непосредственно после CALL PrepareLargeEffect
                ; -----------------------------------------
                ; сброс флагов связи освобождённой записи перед продолжением обхода.
Entry:          LD (IX + FActionRecord.LinkFlags), #00
                JP Action.UpdateObjects.NextRecord

                endmodule
                endmodule
