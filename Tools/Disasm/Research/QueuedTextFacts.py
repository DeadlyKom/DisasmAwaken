"""Подготовка строки окна через восстановление геометрии и команды M/m."""
STATION_FUNCTIONS={0xA85F:('QueueTextRow','Выбор строки текста DrawQueuedMessagePanel и восстановление элемента в списке'),
 0xA86B:('QueueTextRowForLang','Подготовка строки текста в банке 0 с возвратом банка языка 6')}
TEXT_FUNCTIONS={0xC0EC:('QueueTextAndStopAtLine','Подготовка строки текста с завершением сценария на следующем CR'),
 0xC100:('QueueTextCommand','Подготовка строки текста без изменения признака завершения строки')}
DOCUMENTS={**{('Station',a):('QueuedText','строка, геометрия, список и возврат LANG') for a in STATION_FUNCTIONS},
 **{('Text',a):('QueuedText','числовой номер строки, M/m и отложенная перерисовка') for a in TEXT_FUNCTIONS}}
LABELS={('Text',0xC0F1):'ReadRow'}
CONTRACTS={('Station',0xA85F):(
 ['AF - A байтовый индекс строки, F сохраняемый контекст, станционный банк 0 выбран',
  'DrawQueuedMessagePanel.Entry содержит исходную обёртку с корректным индексом в двух операндах, выполнен договор RestoreItemBounds'],
 ['HL выбранный существующий либо входной обработчик после MoveItemToTail, DE индекс из обёртки DrawQueuedMessagePanel',
  'BC и AF сохранены, операнд TextRowState.Row получает исходный A',
  'геометрия записи восстановлена из SavedX..SavedHeight, указатель выбранного обработчика в конце списка, EventEnabled=0',
  'альтернативные и индексные регистры, I и IFF сохранены, SP обычного возврата равен входному SP+2'],
 ['HL, DE'],
 ['код рисования DrawQueuedMessagePanel не исполняется, перерисовка зависит от дальнейшего RebuildInterface',
  'при существующем другом обработчике того же индекса MoveItemToTail возвращает его, исходная индексная логика сохранена',
  'строка лишь записывается в операнд, существование строки в текстовом ресурсе этим входом не проверяется']),
 ('Station',0xA86B):(
 ['AF - A индекс строки, тень страницы согласована с #7FFD и bit5 снят',
  'выполнен договор QueueTextRow после выбора банка 0, стек вне сменяемого окна',
  'возврат находится в фиксированной памяти либо в банке LANG 6'],
 ['HL, DE и изменения списка/геометрии по QueueTextRow, BC сохранён',
  'AF - A=(старое CurrentPage AND #F8) OR #16, F от последнего OR выбора страницы',
  'альтернативные и индексные регистры, I и IFF сохранены, SP обычного возврата равен входному SP+2',
  'порт и тень выбирают сначала банк 0 с ROM 1, затем банк 6 с ROM 1, старшие биты сохраняются'],
 ['HL, DE, AF'],
 ['A строки сохраняется через первый выбор банка, затем передаётся QueueTextRow',
  'последний выбор страницы заменяет основной AF, исходный RAM-банк не восстанавливается'])}
for address in TEXT_FUNCTIONS:
 CONTRACTS['Text',address]=(
  ['IX у первой проверенной цифры номера строки, действует ReadDecimal5',
   'LANG в банке 6, выполнен договор QueueTextRowForLang и исходного элемента/списка'],
  ['хвостовой вход в NextCommand, IX после не более пяти цифр номера строки',
   'TextRowState.Row=(младший_байт_числа-1) AND FF, вычет не переносится в старший H',
   'HL выбранный обработчик, DE индекс обёртки, BC рабочий выход ReadDecimal5',
   'AF - финальный банковый результат QueueTextRowForLang, SP перед NextCommand равен входному SP',
   'альтернативные регистры, IY, I и IFF сохранены, IX восстановлен после вызова подготовки',
   ('StopAtLine=1 установлен перед чтением номера' if address==0xC0EC else 'StopAtLine не изменяется, он не принудительно обнуляется')],
  ['HL, DE, BC, AF, IX'],
  ['числовой ноль и числа с нулевым младшим байтом выбирают строку FF, проверки диапазона ресурса нет',
   'M задаёт завершение при следующем CR через StopAtLine, m только сохраняет прежнее значение флага',
   'эта команда подготавливает элемент, само рисование требует дальнейшего прохода интерфейса'])
# Команда M, собственная подготовка плюс настоящий парсер и банковая очередь.
command=CONTRACTS['Text',0xC0EC]
command[1][:]=[line.replace('I и IFF сохранены','I, IM и IFF сохранены') for line in command[1]]
command[2][:]=['HL, DE, BC, AF, IX, R, ScriptRuntimeState.StopAtLine, TextRowState.Row, EventEnabled',
 'первые четыре поля FInterfaceItem, физический список рисования, CurrentPage, порт #7FFD и временные слова CPU-стека']
command[3].extend(['собственный вклад равен 11 M1, PUSH IX и POP IX учитывают по две M1, парсер и банковая подготовка добавляются отдельно',
 'до входа NextCommand R учитывает всю настоящую цепочку без IRQ, бит 7 сохраняется, код NextCommand ещё не исполняется',
 'числовой парсер и подготовка используют временный CPU-стек, восстановление SP не очищает записанные байты'])
# Команда m сохраняет любой исходный байт StopAtLine и входит в общий ReadRow.
command=CONTRACTS['Text',0xC100]
command[1][:]=[line.replace('I и IFF сохранены','I, IM и IFF сохранены') for line in command[1]]
command[2][:]=['HL, DE, BC, AF, IX, R, TextRowState.Row, EventEnabled',
 'первые четыре поля FInterfaceItem, физический список рисования, CurrentPage, порт #7FFD и временные слова CPU-стека']
command[3].extend(['единственный JP даёт 1 M1, общий ReadRow добавляет 9 собственных M1, парсер и банковая подготовка учитываются отдельно',
 'до входа NextCommand R учитывает всю настоящую цепочку без IRQ, бит 7 сохраняется, код NextCommand ещё не исполняется',
 'StopAtLine сохраняется как полный байт 00..FF, временная память стека не очищается восстановлением SP'])
for address in (0xA85F,0xA86B):
 contract=CONTRACTS['Station',address]
 contract[1][:]=[line.replace('I и IFF сохранены','I, IM и IFF сохранены') for line in contract[1]]
 contract[2][:]=(['HL, DE, R'] if address==0xA85F else ['HL, DE, AF, R'])+[
  'TextRowState.Row, EventEnabled, первые четыре поля выбранной FInterfaceItem и список с физическим хвостом',
  'временные слова AF, FRestoreBoundsFrame, MoveItemToTail и адресов CALL на CPU-стеке']
CONTRACTS['Station',0xA85F][3].extend(['шесть собственных команд дают 6 M1, сохранение и восстановление AF не восстанавливает R',
 'модель сверяет исходные собственные инструкции и каждый шаг R полного вызова без IRQ, полный список и все поля выбранной записи'])
CONTRACTS['Station',0xA86B][2].append('CurrentPage и порт #7FFD по двум SelectRamBank, прежний банк заменяется банком 6')
CONTRACTS['Station',0xA86B][3].extend(['восемь собственных команд дают 8 M1, QueueTextRow добавляет свой вклад, два SelectRamBank добавляют по 13 M1',
 'полный вклад банкового вызова на 34 M1 больше соответствующего QueueTextRow, состояние LANG и команд M/m имеет отдельные границы проверки'])
COMMENTS={
 0xA85F:(['сохранение строки и всего F перед изменением списка и геометрии'],None),
 0xA860:(['обновление операнда Row в DrawQueuedMessagePanel без исполнения рисователя'],None),
 0xA863:(['выбор обёртки текстового элемента для восстановления её геометрии'],None),
 0xA866:(['перенос выбранного обработчика в конец списка и восстановление сохранённых границ'],None),
 0xA869:(['восстановление исходного AF, результат внутренних вычислений флагов не возвращается'],None),
 0xA86B:(['сохранение строки вокруг выбора станционного банка'],None),
 0xA86C:(['выбор банка 0 с ROM 1 перед работой со списком и записью элемента'],None),
 0xA871:(['возврат исходного A строки и F перед основным вызовом'],None),
 0xA872:(['подготовка строки и геометрии настоящими станционными процедурами'],None),
 0xA875:(['возврат LANG в банк 6, финальный AF будет результатом выбора страницы'],None),
 0xC0EC:(['выбор завершения сценария на следующем обработанном CR'],None),
 0xC0EE:(['обновление исходного операнда StopAtLine в SkipLine'],None),
 0xC0F1:(['чтение номера строки в диапазоне одной-пяти цифр без насыщения'],None),
 0xC0F4:(['расчёт нулевого байтового индекса строки, заём в H не переносится'],None),
 0xC0F6:(['сохранение курсора после числа перед станционным вызовом'],None),
 0xC0F8:(['подготовка текстовой строки с настоящими переключениями страниц'],None),
 0xC0FB:(['восстановление курсора для следующей команды сценария'],None)}
STATION_COMMENTS={a:v for a,v in COMMENTS.items() if a<0xC000}
TEXT_COMMENTS={a:v for a,v in COMMENTS.items() if a>=0xC000}


def name_operands(region,address,operation):
 if region=='Station' and address in STATION_FUNCTIONS:
  return operation.replace('(#6E91)','(@TextRowState.Row)').replace('LD HL, #6E8A','LD HL, @Station.DrawQueuedMessagePanel.Entry').replace('CALL #CBA9','CALL @Station.RestoreItemBounds.Entry').replace('CALL #6396','CALL @Station.SelectRamBank.Entry').replace('CALL #A85F','CALL @Station.QueueTextRow.Entry')
 if region=='Text' and address in TEXT_FUNCTIONS:
  return operation.replace('(#C028)','(@ScriptRuntimeState.StopAtLine)').replace('CALL #A86B','CALL @Station.QueueTextRowForLang.Entry')
 return operation
