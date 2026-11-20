"""Рисователь 32 и завершение миссии, доказанные условия и последовательность побочных эффектов."""
FUNCTIONS={0xAA85:('DrawMissionConditions','Вывод условий миссии и однократное завершение с наградой при достижении цели')}
DOCUMENTS={('Station',0xAA85):('MissionCompletion','выдача награды внутри рисователя и ограничение рекурсивной перерисовки')}
LABELS={('Station',0xAABB):'ActiveMission',('Station',0xAB16):'RemoveLoad',('Station',0xAB57):'RewardOverflow',('Station',0xAB60):'PrintReminder'}
CONTRACTS={('Station',0xAA85):(
 ['DrawItemState.Opcode32 равен 21 для исполнения либо C9 для отключения, Index32 содержит индекс FInterfaceItem',
  'действует договор DrawCaptionItem с видимой геометрией, готовыми таблицами и свободной индексной парой',
  'загружены исходные KARTA в банк 1 и LANG в банк 6, станционный код в банке 0',
  'MissionOffer, SignatureInput, MissionState, OwnedCargoRows.Row00 и PlayerSaveHeader.Entry доступны для чтения и записи',
  'при завершении дополнительно действуют договоры DrawPlayerStatus, GenerateMissionOffer, DrawMissionOfferName и ScreenUpdate',
  'генератор должен достигать ROM-байта с ненулевым тоннажем, пробуждение HALT сохраняет контекст',
  'стек вне экранов и банкового окна, прерывания не нарушают страницу и промежуточное состояние'],
 ['HL, DE, BC и AF при завершении соответствуют последнему DrawPlayerStatus, конечный EndScreenUpdate заменяет A на #10 и сохраняет F',
  "без активной миссии HL', DE', BC' сохранены, AF' по DrawCaptionItem",
  "активная миссия изменяет HL', DE', BC' через BuildSystemName, при завершении также через LANG и генератор",
  "окончательные альтернативные пары на завершении задаются вложенным DrawMissionOfferName и AF' последующими рисователями",
  'IX сохраняется без завершения, при завершении содержит позицию после команды FinishScript исходного LANG',
  'IY, I и IFF сохранены при договоре пробуждения, SP обычного возврата равен входному SP+2',
  'при активном коде регистрирует рамку, выводит требование и награду, затем выбирает ветвь по целому ActiveCode',
  'при ActiveCode не равном 1 выполняет хвостовой PrintText приглашения, его HL, DE и AF являются результатом',
  'при ActiveCode=1 строит имя предлагаемого пункта и проверяет оба слова текущего ключа',
  'при различии ключа, CompletionCode=1 или Row00.QuantityAndMark меньше RequiredTonnage выполняет хвостовой PrintText напоминания',
  'при завершении прибавляет Reward к PlayerSaveHeader.Entry.Money, только при переносе за FFFF заменяет сумму на FDE8',
  'уменьшает Row00.QuantityAndMark на прежнее требование, исполняет исходный LANG с событием 11 и дважды пересчитывает UsedTonnage',
  'перерисовывает статус, генерирует новое предложение, печатает сообщение успеха, пишет CompletionCode=1 и ActiveCode=0',
  'после этого один раз вызывает себя внутри обновления экрана, повторный вход не начисляет награду',
  'возврат после завершения выбирает страницу 10 и снимает блокировку указателя, без завершения старшие биты страницы сохраняются',
  'при Opcode32=C9 обычные пары, I, IM, IFF и память сохранены, R получает один M1 с сохранением бита 7, SP после RET входному+2'],
 ["HL, DE, BC, AF, HL', DE', BC', AF', R, IX только при завершении",
  'побочные записи DrawCaptionItem, PrintText и BuildSystemName, включая регистрацию, окно, курсор, bitmap, изменяемые операнды и временный CPU-стек',
  'при завершении Money, Row00.QuantityAndMark, MissionState.ActiveCode и CompletionCode, UsedTonnage и побочные записи LANG, GenerateMissionOffer, DrawPlayerStatus, DrawMissionOfferName и ScreenUpdate'],
 ['это игровая операция внутри рисователя, повторный вызов может завершать миссию при изменившихся условиях',
  'Carry перед ADC очищен успешным CP количества, перенос от сравнения ключа туда не доходит',
  'FDE8 применяется только при переполнении, суммы FDE9..FFFF без переноса сохраняются',
  'CompletionCode и ActiveCode сравниваются как коды 1, назначение прочих значений не приписывается отдельным битам',
  'требование 0 допустимо для данного кода, генератор штатно создаёт 1..31, байты алгоритма не исправлены',
  'проверка модели включает настоящий сценарий и все вложенные процедуры, HALT пробуждается фикстурой без IRQ',
  'ROM модели не сверена с Unreal, сборка и нативное прохождение этим разбором не подтверждены'])}
COMMENTS={
 0xAA85:(['чтение изменяемого индекса элемента условий миссии, RET в первом байте отключает всю операцию'],None),
 0xAA88:(['регистрация прямоугольника, рисование рамки и заголовка'],None),
 0xAA8B:(['вывод пояснения перед требуемым количеством свободного тоннажа'],None),
 0xAA91:(['печать байтового требования через четырёхразрядное числовое ядро'],None),
 0xAA9A:(['вывод подписи награды, исходного денежного слова и суффикса'],None),
 0xAAAD:(['проверка кода активной миссии после общей части условий'],None),
 0xAAB2:([], 'переход, если ActiveCode равен 1, показать цель и проверить завершение'),
 0xAAB5:(['выбор приглашения к заключению миссии при любом другом коде состояния'],None),
 0xAABB:(['чтение упакованного ключа цели и выбор KARTA для построения имени'],None),
 0xAAC7:(['построение имени с обменом основных наборов регистров по BuildSystemName'],None),
 0xAACA:(['возврат банка станции для печати подписи цели и общего буфера имени'],None),
 0xAADB:(['сравнение первого слова текущего пункта с первым словом цели'],None),
 0xAAE5:([], 'переход, если первые слова различаются, вывести напоминание без награды'),
 0xAAE8:(['сравнение второго слова текущего пункта с вторым словом цели'],None),
 0xAAF2:([], 'переход, если вторые слова различаются, вывести напоминание без награды'),
 0xAAF5:(['проверка защиты от повторного завершения в текущем состоянии'],None),
 0xAAFA:([], 'переход, если CompletionCode равен 1, вывести напоминание без повторной награды'),
 0xAAFD:(['проверка сырого Row00.QuantityAndMark против RequiredTonnage, соседний MessageIndex загружается, но не сравнивается'],None),
 0xAB04:([], 'переход, если Row00.QuantityAndMark меньше RequiredTonnage, вывести напоминание без награды'),
 0xAB07:(['расчёт денежной суммы, успешный CP количества оставил Carry равным нулю'],None),
 0xAB10:([], 'переход, если сумма денег и награды превысила FFFF, заменить её на 65000'),
 0xAB16:(['обновление Row00.QuantityAndMark вычитанием прежнего RequiredTonnage до генерации нового предложения'],None),
 0xAB20:(['выбор полного байта страницы LANG и события 11 для двух пересчётов тоннажа'],None),
 0xAB2D:(['возврат станции, обновление статуса и замена предложения настоящим генератором'],None),
 0xAB38:(['вывод исходного сообщения о полученной награде'],None),
 0xAB3E:(['установка защиты завершения и снятие активности перед вложенной перерисовкой'],None),
 0xAB47:(['обновление цели, условий и статуса под снимком экрана, вложенный DrawMissionConditions уже видит ActiveCode=0'],None),
 0xAB57:(['замена только переполнившейся денежной суммы исходным числом 65000'],None),
 0xAB60:(['выбор исходного напоминания при невыполненных условиях завершения'],None)}


def name_operands(region,address,operation):
 if region=='Station' and address==0xAA85:
  for raw,name in ((0x9852,'OwnedCargoRows.Row00 + FOwnedCargoRow.QuantityAndMark'),(0x98B0,'MissionOffer.Entry.FirstWord'),(0x98B2,'MissionOffer.Entry.SecondWord'),
   (0x98BC,'MissionOffer.Entry.Reward'),(0x98BE,'MissionOffer.Entry.RequiredTonnage'),
   (0x983F,'SignatureInput.Entry.FirstWord'),(0x9841,'SignatureInput.Entry.SecondWord'),
   (0x99A3,'MissionState.ActiveCode'),(0x99A4,'MissionState.CompletionCode')):
   operation=operation.replace('(#'+format(raw,'04X')+')','(@'+name+')')
  for raw,name in ((0xAB66,'Reminder'),(0xAB82,'Invitation'),(0xAB9E,'Success'),(0xABB1,'TargetCaption'),(0xABC2,'TonnageCaption'),(0xABF8,'RewardCaption'),(0xAC0E,'CurrencySuffix')):
   operation=operation.replace('LD HL, #'+format(raw,'04X'),'LD HL, @MissionTexts.'+name)
  return operation.replace('LD HL, #98BE','LD HL, @MissionOffer.Entry.RequiredTonnage').replace('CALL #C287','CALL @Station.DrawCaptionItem.Entry').replace('CALL #E6AB','CALL @Map.BuildSystemName.Entry').replace('CALL #C000','CALL @Text.RunMarketScript.Entry').replace('LD HL, #630B','LD HL, @SystemNameState.Buffer')
 return operation
