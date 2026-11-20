"""Точные колонки оборудования и сохранённая числовая характеристика ключа."""
import re
FUNCTIONS={0x733F:('SetupEquipmentColumns','Подготовка четырёх X-колонок оснащения и сохранение характеристики L текущего ключа')}
RENAMES={'Unknown733F':'SetupEquipmentColumns'}
LABELS={}
DOCUMENTS={('Station',0x733F):('EquipmentListSetup','четыре исходных операнда X, формула 1..16 и точные флаги банкового вызова')}
CONTRACTS={('Station',0x733F):(['SignatureInput.Entry содержит физический пятибайтовый FSignatureInput, действуют условия DescribeCurrentKey', 'банк станции 0 выбран, CurrentPage равен 10 либо 18, реальные переключения банка разрешены', 'операнды колонок и EquipmentListState.KeySize доступны для записи, обычный CPU-возврат доступен', 'временная область CPU-стека DescribeCurrentKey доступна вне банкового окна, действует его договор сохранения возврата'],
 ['HL содержит H код строя 0..4 и L числовой уровень 1..16, DE содержит D код политической области 0..3 и E код типа экономики 0..3', 'BC сохранён, AF содержит A=L результата, F сохранён от числа планет DescribeCurrentKey', "HL', DE', BC', IX, IY, I, IFF и IM сохранены, AF' содержит восстановленную страницу и флаги её OR", 'Style=0, Column2X=116, Column3X=134, Column4X=156, Column5X=174 пикселя относительно окна', 'KeySize равен L результата, рабочий FSignatureKey по 631C изменён согласно DescribeCurrentKey', 'банк 1 выбран для расчёта, затем восстановлен банк 0 с исходным экранным битом, SP после RET входному+2'],
 ["HL, DE, AF, AF', R, Style, четыре операнда X, KeySize, рабочий FSignatureKey и порт страницы", 'StationState.CurrentPage и временные слова CPU-стека банкового вызова, восстановление SP не очищает эти записи RAM'],
 ['F=#44 для исходного XOR AND 7 равного нулю, F=#42 для единицы, иначе F=#02', 'флаг, Z установлен при нулевом числе планет, выходной A содержит уровень', 'KeySize вычисляется из инвертированной контрольной суммы после Variant+1 шагов как ((inverted >> 2) AND 15)+1', 'по 72DC KeySize сравнивается с порогом модели станции, при меньшем значении колонка веса получает дефис', 'процедура не выводит текст и не меняет bitmap, не создаёт новый адрес или участок памяти', 'имена результатов H, D и E подтверждены потребителями исходных таблиц строя, политической области и экономики в WorldSignature', 'собственные 14 инструкций без префиксов дают 14 M1, полный R дополнительно зависит от DescribeCurrentKey, Variant и области', 'числовой уровень используется также как номер модели орбитальной станции, его физические единицы этим разбором не установлены'])}
COMMENTS={0x733F:(['обновление режима текста, для списка оборудования автоматический перенос выключен'],None),
 0x7343:(['подготовка X второй колонки в пикселях относительно окна'],None),
 0x7348:(['подготовка X третьей колонки'],None),0x734D:(['подготовка X четвёртой колонки'],None),
 0x7352:(['подготовка X пятой колонки'],None),0x7357:(['расчёт характеристики фактического текущего пятибайтового ключа'],None),
 0x735A:(['сохранение результата L в операнд сравнения таблицы, флаги DescribeCurrentKey остаются прежними'],None)}
TARGETS={0xA464:'Station.DescribeCurrentKey.Entry',0x72DD:'EquipmentListState.KeySize'}
MODIFIED_WRITES=((0x735B,0x72DD,'Station',0x72DC,1,5),)


def name_operands(region,address,operation):
 if region!='Station' or address not in FUNCTIONS:return operation
 operation=re.sub(r'#([0-9A-F]{4})',lambda m:'@'+TARGETS[int(m[1],16)] if int(m[1],16) in TARGETS else m[0],operation)
 for value,name in (('74','Column2X'),('86','Column3X'),('9C','Column4X'),('AE','Column5X')):
  operation=operation.replace('LD A, #'+value,'LD A, @EquipmentListConst.'+name)
 return operation
