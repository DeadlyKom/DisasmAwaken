"""Генератор предложения, ROM как данные, частичный пересев Seed1 и оборачивание награды."""
FUNCTIONS={0xAC14:('GenerateMissionOffer','Генерация координат предложения, требуемого тоннажа и награды по расстоянию')}
DOCUMENTS={('Station',0xAC14):('MissionOffer','пересев RNG, чтение ROM и два произведения награды')}
LABELS={('Station',0xAC71):'Retry'}
CONTRACTS={('Station',0xAC14):(
 ['SignatureInput.Entry содержит текущие FirstWord и SecondWord, младший байт RandomStates.Seed1 доступен',
  'банковая тень и аппаратная страница согласованы, выбраны банк 0 и ROM 1, bit5 порта снят',
  'ROM[0..FF] читаема как данные и не меняется, выбранные страницы KARTA и Station доступны',
  'для возврата требуется, чтобы последовательность RNG встретила ROM-байт не меньше 8',
  'код и данные допускают запись полей предложения и трёх байтов Seed1, CPU-стек вне банкового окна'],
 ['HL старшее слово полного произведения distance*20*RequiredTonnage, DE младшее слово этого произведения',
  'BC содержит выход MeasureCoordinateDistance при distance*20<256, иначе B сохранён от этого выхода, C=0',
  'AF - A=(входная CurrentPage AND F8) OR 10, F от последнего OR банкового интерфейса',
  'MissionOffer.Entry.FirstWord=current.FirstWord, SecondWord=слово последнего принятого NextRandom1',
  'RequiredTonnage=ROM[lowT]>>3, значение 1..31, Reward=(distance*20*RequiredTonnage) AND FFFF',
  'MessageIndex=0, четыре UnknownWord04..UnknownWord0A между ключом и наградой не меняются',
  "HL'=адрес RandomStates.Seed1, DE'=current.FirstWord, BC'=current.SecondWord",
  "AF' соответствует MeasureCoordinateDistance, при нулевом расстоянии либо раннем переполнении сохранён",
  'IX, IY, I и IFF сохранены, SP обычного возврата равен входному SP+2',
  'аппаратная страница и тень выбирают сначала KARTA 1, затем Station 0 с сохранением старших битов и ROM 1',
  'Seed1 содержит последнее новое слово и HighByte, MapState.LastDistance результат вызванного измерителя'],
 ["HL, DE, BC, AF, HL', DE', BC', AF' по арифметическому пути, R",
  'Seed1, FirstWord, SecondWord, Reward, RequiredTonnage, MessageIndex, MapState.LastDistance',
  'StationState.CurrentPage, порт 7FFD и временные слова CPU-стека вложенных вызовов'],
 ['перед каждой попыткой current.SecondWord записывается в Seed1.LowWord+1 и Seed1.HighByte, младший байт Seed1 сохраняется',
  'после NextRandom1 альтернативный B равен нулю, C равен lowT, поэтому EXX и LD A, (BC) читают именно ROM[lowT]',
  'нулевой результат после трёх SRL отвергается, повтор выполняется без ограничения числа попыток',
  'оба ключа расстояния имеют одинаковый FirstWord, отличаются только словом текущего и случайного SecondWord',
  'код FF от MeasureCoordinateDistance не отвергается и участвует в награде как число 255',
  'старшее слово второго произведения не проверяется, максимальное 255*20*31 равно 158100 и может обернуть Reward',
  'четыре промежуточных слова остаются неустановленными, MessageIndex выбирает сообщение расшифровки, физическая структура этого не скрывает',
  'ROM из исследовательской модели не объявляется ROM эмулятора Unreal, нативный запуск генератора не подтверждён'])}
COMMENTS={
 0xAC14:(['чтение текущего первого слова ключа, оно остаётся общим для текущего и предлагаемого пункта'],None),
 0xAC17:(['сохранение первого слова в физическом состоянии предложения'],None),
 0xAC1A:(['чтение текущего второго слова для частичного пересева независимого потока 1'],None),
 0xAC1E:(['перезапись старших двух байтов Seed1, младший байт прежнего состояния не меняется'],None),
 0xAC22:(['расчёт следующего слова RNG с рабочими альтернативными HL, DE и BC'],None),
 0xAC25:(['сохранение нового второго слова предлагаемого пункта до проверки тоннажа'],None),
 0xAC28:(['обнуление MessageIndex перед проверкой каждого нового кандидата'],None),
 0xAC2C:(['выбор рабочего BC генератора, B=0 и C=lowT дают адрес первого ROM-страничного блока'],None),
 0xAC2D:(['чтение ROM[lowT] как исходного байта для требуемого тоннажа'],None),
 0xAC2E:(['расчёт пятибитного тоннажа тремя логическими сдвигами ROM-байта'],None),
 0xAC34:(['проверка ненулевого тоннажа перед принятием кандидата'],None),
 0xAC36:([], 'переход, если ROM-байт дал нулевой тоннаж, повторить генерацию с новым младшим байтом Seed1'),
 0xAC39:(['сохранение принятого тоннажа 1..31 в физическом состоянии предложения'],None),
 0xAC3C:(['выбор KARTA в банке 1 для арифметики расстояния'],None),
 0xAC41:(['подготовка текущего ключа и перенос его в альтернативные DE и BC'],None),
 0xAC4A:(['подготовка предлагаемого ключа в основных DE и BC по договору MeasureCoordinateDistance'],None),
 0xAC52:(['расчёт масштабированного расстояния, FF переполнения здесь остаётся числовым множителем'],None),
 0xAC55:(['расширение байтового расстояния в положительное слово для первого умножения'],None),
 0xAC58:(['выбор исходного коэффициента награды 20 за единицу расстояния и тоннажа'],None),
 0xAC5B:(['расчёт первого произведения distance*20 в младшем выходном слове DE'],None),
 0xAC5E:(['расширение принятого тоннажа в положительный множитель HL'],None),
 0xAC64:(['расчёт полного произведения первого результата на требуемый тоннаж'],None),
 0xAC67:(['сохранение только младшего слова награды, старшее HL не проверяется'],None),
 0xAC6B:(['возврат станционного банка 0, основной AF заменяется статусом выбора страницы'],None),
 0xAC71:(['повтор с новым младшим байтом Seed1, число попыток исходником не ограничивается'],None)}


def name_operands(region,address,operation):
 if region=='Station' and address==0xAC14:
  for raw,name in ((0x983F,'SignatureInput.Entry.FirstWord'),(0x9841,'SignatureInput.Entry.SecondWord'),
   (0x98B0,'MissionOffer.Entry.FirstWord'),(0x98B2,'MissionOffer.Entry.SecondWord'),
   (0x98BC,'MissionOffer.Entry.Reward'),(0x98BE,'MissionOffer.Entry.RequiredTonnage'),(0x98BF,'MissionOffer.Entry.MessageIndex')):
   operation=operation.replace('(#'+format(raw,'04X')+')','(@'+name+')')
  return operation.replace('(#A8B0)','(@RandomStates.Seed1.LowWord + 1)').replace('CALL #E7BA','CALL @Map.MeasureCoordinateDistance.Entry').replace('CALL #DB63','CALL @Map.MultiplySigned16.Entry').replace('LD DE, #0014','LD DE, @MissionOfferConst.RewardScale')
 return operation
