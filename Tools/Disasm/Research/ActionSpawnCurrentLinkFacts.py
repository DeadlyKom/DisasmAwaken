"""F255, общий создающий вход из координат текущего объекта и его связи."""
FUNCTIONS={0xF255:('CreateMissileFromCurrentLink','Подготовка компонент и индексов текущей записи для создания связанной ракеты')}
LOCAL={0xF27D:'CreateLinked'}
CONTRACTS={('Action',0xF255):(
    ['HL сохраняется до общего создателя, DE, BC и AF числовых аргументов не задают', 'IX указывает FActionRecord с Components, LinkedIndex и ReuseByte, запись может иметь любое исходное содержимое', 'действуют договоры RecordIXToIndex и CreateLinkedMissileRecord, список слотов и обычный целевой индекс LinkedIndex доступны', 'ACTION банка 0 и перенесённый код банка 5 доступны, шесть дополнительных байтов CPU-стека доступны, IRQ исключены'],
    ['HL при успехе равен 0040, при отсутствии слота сохраняет входное значение', 'DE при успехе указывает LinkedIndex цели по первоначальному LinkedIndex текущего IX, при отсутствии слота равен 0040', 'BC - B равен RecordIXToIndex текущего IX, C равен исходному LinkedIndex', 'AF при успехе содержит A=индекс ребёнка и F=45 OR (A AND 28), при отсутствии слота A=80/F=42', "HL', DE', BC' содержат три Components текущего IX, скопированные до вызова создателя", "AF'=0044 на всех путях", 'IX сохраняется, IY указывает ребёнка либо маркер при отказе', 'I, IM, IFF и paging сохраняются, SP после внешнего RET равен входному SP+2, дополнительных OUT нет', 'R добавляет 42 M1 при сброшенном бите 3 исходного ReuseByte либо 43 при установленном, затем полную стоимость общего создателя', 'создателю передаются EffectReserve=0A при сброшенном бите 3 либо 32 при установленном и начальный Unknown11=0', 'при успехе ребёнок класса 17 получает State08, скопированные Components, Phase0OrLink=индекс текущего IX, Phase2OrTarget=его первоначальный LinkedIndex', 'передача CreateLinkedMissileRecord выполняется настоящим JP без новой возвратной рамки, все эффекты поиска и связывания сохраняются', 'цель получает бит 1 LinkFlags и индекс ребёнка в LinkedIndex, при совпадении цели с ребёнком это его конечные LinkFlags=02 и собственный LinkedIndex'],
    ["HL, DE, BC, AF, HL', DE', BC', AF', IY, R, изменяемый параметр и поля записей из договора создателя, CPU-стек, SP внешним RET"],
    ['нулевой Unknown11 ребёнка является авторским LZS ракеты персонажа, это не всеобщая трактовка поля других классов', 'бит 3 здесь только выбирает числовой параметр EffectReserve, остальные его игровые роли не устанавливаются', 'исходная LinkFlags текущей записи не проверяется, FF в LinkedIndex передаётся как обычный индекс цели', '131072 сценария исполнили все сочетания байтов LinkedIndex, ReuseByte и вариантов поиска с реальным создателем до внешнего RET', 'полное число M1 всех сценариев сверено без потери кратных 128 в R, в 257 случаях совпадения цели и ребёнка отдельно проверены итоговые поля связи', 'проверены точные регистры, флаги, R, восемь банков и кратность записей, компоненты и позиции родителя изменялись по повторяемым формулам', 'полное произведение входов, аппаратные IRQ, время, сборка и нативная игра не проверялись'])}
COMMENTS={
    0xF255:(['Подготовка обычного индекса цели из текущего LinkedIndex перед переносом компонент.'],None),
    0xF258:(['Копирование трёх Components текущей записи в альтернативный набор для общего создателя.'],None),
    0xF26C:(['Обновление альтернативного A нулём для ракеты персонажа в Unknown11, альтернативные флаги становятся 44.'],None),
    0xF26F:(['Расчёт обычного индекса текущего IX для отдельного поля Phase0OrLink ребёнка.'],None),
    0xF273:(['Проверка бита 3 ReuseByte перед выбором начального EffectReserve.'],None),
    0xF279:([],'переход, если бит 3 ReuseByte сброшен, создать запись с параметром 0A'),
    0xF27B:(['Обновление параметра до 32 при установленном бите 3 без изменения самого ReuseByte.'],None),
    0xF27D:(['Создание и обратная связь выполняются общим хвостом без дополнительного CALL.'],None),
}


def name_operands(region,function_address,operation):
    if (region,function_address)!=('Action',0xF255):return operation
    for offset in range(6):
        name='Components.Component'+str(offset//2)+('.High' if offset&1 else '.Low')
        operation=operation.replace('(IX+#'+format(offset,'02X')+')','(IX + @FActionRecord.'+name+')')
    return (operation.replace('(IX+#0B)','(IX + @FActionRecord.LinkedIndex)')
            .replace('(IX+#18)','(IX + @FActionRecord.ReuseByte)')
            .replace('BIT 3,','BIT @ActionMissileCreateConst.ParamSelectBit,')
            .replace('CALL #E6B5','CALL @Action.RecordIXToIndex.Entry')
            .replace('JP #60E8','JP @Action.CreateLinkedMissileRecord.Entry')
            .replace('LD A, #0A','LD A, @ActionMissileCreateConst.FallbackParam')
            .replace('LD A, #32','LD A, @ActionMissileCreateConst.PreferredParam'))
