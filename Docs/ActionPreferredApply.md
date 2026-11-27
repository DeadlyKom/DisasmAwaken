# Общая проверка выбранной опоры

[ApplyPreferredToClass18](../Source/Action/ApplyPreferredToClass18.asm), F557..F571,
принимает выбранные A и F и проверяет запрет класса 3 и наличие класса 18.
[Полный алгоритм, контракт и проверка](ActionPreferredRecord.md).

При принятой опоре ActionPreferredRecordConst.SpawnState задаёт
StateCode=0B целевой записи класса 12h. Физическая таблица состояний
выбирает [SpawnPeriodicClass3Record](ActionPeriodicClass3State.md),
периодическую попытку создания дочерней записи класса 3. Это код
следующего обработчика, а не безусловное создание ребёнка внутри
ApplyPreferredToClass18.
