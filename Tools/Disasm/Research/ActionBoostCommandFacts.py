"""74A3, проверка квантованной близости перед общим хвостом ускорения."""
TAG='ActionBoostCommand'
TITLE='проверка пространства перед ускорением'
CASES=69728
FUNCTIONS={0x74A3:('RequestBoost','Запрос ускорения с проверкой классов и квантованных старших байтов координат')}
ENDS={0x74A3:0x74FB}
KEYS={0x74A3:0x0F}
LOCAL={0x74B6:'CheckMarker',0x74BD:'NextRecord',0x74C8:'FirstFolded',0x74DA:'CheckOtherAxes',0x74E2:'SecondFolded',0x74EC:'ThirdFolded'}
MUTATIONS=((0x74AB,0x6F56,1,0x6F55,'Source/Action/LatchControlsAndDecay.asm'),)
CONTRACTS={('Action',0x74A3):(
 ['HL, DE, BC и AF числовых аргументов не задают, MotionOpcode=C9 запрещает команду до любых изменений',
  'список FActionRecord от A100 с шагом 40 имеет достижимый маркер 8080, доступны ClassCode и три старших байта компонент',
  'действуют договоры ReleaseBoostDebrisRecords и AdvanceBoost, банк 0 выбран, обычный стек допускает тридцать два дополнительных байта',
  'IRQ и повторный вход исключены, существующие операнды Request и фаз ускорения доступны для изменения'],
 ['при MotionOpcode=C9 HL, DE и BC сохраняются, A=C9, F=42, RAM и paging сохраняются',
  'иначе Request получает 1 до поиска, код не требует MotionOpcode=3A, остальные опкоды проходят первоначальный запрет',
  'проверяются активные записи ClassCode<10 либо ClassCode=12, другие классы и свободные записи пропускаются',
  'для каждой подходящей записи старший байт компоненты сохраняется при бите 7=0 либо инвертируется при бите 7=1',
  'три результата объединяются OR, значение меньше 30 немедленно передаёт управление ReleaseBoostDebrisRecords',
  'на этом пути HL указывает High первой компоненты препятствия, E=40, остальные выходы соответствуют ReleaseBoostDebrisRecords',
  'при конечном маркере управление передаётся AdvanceBoost по 7504, действуют его выходы и побочные эффекты',
  'сам запрос не записывает координаты просмотренных объектов, отказ не очищает уже установленный Request'],
 ['HL, DE, BC, AF, HL\', DE\', BC\', AF\', IY, R, Request, память и CPU-стек по выбранному дочернему пути'],
 ['это побитовое объединение квантованных байтов, не точное расстояние и не проверка сферической области',
  'порог 30 не заменяется сравнением каждого байта по отдельности, исходное OR сохранено',
  'хвост расположен после самостоятельной SelectFuelStock, переноса кода и новой памяти нет',
  '69728 сквозных сценариев включают настоящие поиск и освобождение класса 14, создание класса 20 и шестнадцать вызовов шкалы',
  'сверены регистры кроме R и тактов, все банки RAM и кратность записей вне тридцати двух временных байтов стека',
  'полное произведение входов, IRQ, сборка и нативная игра не проверялись'])}
COMMENTS={
 0x74A3:(['Проверка возвратного опкода координатной цепочки перед установкой запроса ускорения.'],None),
 0x74A8:([],'выход, если MotionOpcode равен C9, сохранить состояние'),
 0x74A9:(['Обновление общего Request до проверки пространства и доступного выбранного байта.'],None),
 0x74AE:(['Подготовка адреса перед первой записью списка, шаг равен размеру FActionRecord.'],None),
 0x74B6:(['Проверка младшего байта свободной записи, пара 8080 завершает поиск пространства.'],None),
 0x74BB:([],'переход, если Low свободной записи равен 80, продолжить в AdvanceBoost'),
 0x74BD:(['Поиск следующей записи, High=80 означает свободный слот.'],None),
 0x74C1:([],'переход, если High равен 80, проверить конечный маркер'),
 0x74C3:(['Расчёт свёртки старшего байта первой компоненты, отрицательный байт инвертируется без прибавления единицы.'],None),
 0x74C4:([],'переход, если старший байт неотрицательный, сохранить его'),
 0x74C9:(['Чтение ClassCode через исходное смещение младшего байта адреса.'],None),
 0x74D1:(['Проверка класса препятствия, допускаются значения меньше 10 и отдельный класс 12.'],None),
 0x74D4:([],'переход, если ClassCode равен 12, проверить остальные компоненты'),
 0x74D8:([],'переход, если ClassCode не меньше 10 и не равен 12, пропустить запись'),
 0x74DA:(['Расчёт свёртки второго старшего байта и объединение с первой компонентой.'],None),
 0x74DE:([],'переход, если второй старший байт неотрицательный, сохранить его'),
 0x74E4:(['Расчёт свёртки третьего старшего байта и объединение всех трёх результатов.'],None),
 0x74E8:([],'переход, если третий старший байт неотрицательный, сохранить его'),
 0x74EE:(['Восстановление адреса High первой компоненты и проверка объединённого квантованного признака.'],None),
 0x74F5:([],'переход, если объединённый байт не меньше 30, продолжить поиск'),
 0x74F8:(['Передача в освобождение всех записей класса 14, общий Request остаётся установленным.'],None)}


# Два CP #80 проверяют разные половины слова, две фазы имеют разные изменяемые операнды.
BOOST_INPUTS = {
    0x74A6: ('CP #C9', 'CP ActionFreeFlightConst.ReturnOpcode'),
    0x74A9: ('LD A, #01', 'LD A, ActionBoostConst.Request'),
    0x74B9: ('CP #80', 'CP ActionBoostConst.EndLow'),
    0x74BF: ('CP #80', 'CP ActionReuseConst.ReusableHigh'),
    0x74CA: ('ADD A, #11', 'ADD A, ActionBoostConst.HighToClass'),
    0x74CE: ('SUB #11', 'SUB ActionBoostConst.HighToClass'),
    0x74D2: ('CP #12', 'CP ActionBoostConst.ExtraClass'),
    0x74D6: ('CP #10', 'CP ActionBoostConst.ClassLimit'),
    0x74EF: ('SUB #04', 'SUB ActionBoostConst.HighSpan'),
    0x74F3: ('CP #30', 'CP ActionBoostConst.NearLimit'),
    0x750C: ('LD A, #00', 'LD A, ActionBoostConst.FastStart'),
    0x7514: ('LD A, #00', 'LD A, ActionBoostConst.SlowStart'),
    0x7517: ('AND #07', 'AND ActionBoostConst.SlowMask'),
    0x7526: ('LD A, #01', 'LD A, ActionBoostConst.RefreshFuel'),
    0x752B: ('LD A, #11', 'LD A, ActionBoostConst.FirstSeed'),
    0x7533: ('LD A, #88', 'LD A, ActionBoostConst.SecondSeed'),
    0x753C: ('LD HL, #1000', 'LD HL, ActionBoostConst.SpeedLimit'),
    0x7542: ('LD B, #10', 'LD B, ActionBoostConst.SpeedSteps'),
}


def name_boost_instruction(pc, operation):
    pair = BOOST_INPUTS.get(pc)
    return pair[1] if pair and pair[0] == operation else operation


def name_operands(region,function_address,operation):
    if (region,function_address)!=('Action',0x74A3):return operation
    replacements={'(#6E72)':'(@ActionGaugeWordKeysState.MotionOpcode)',
      '(#6F56)':'(@ActionControlDecayState.Request)',
      'LD DE, #0040':'LD DE, @FActionRecord',
      'JP #6172':'JP @Action.ReleaseBoostDebrisRecords.Entry',
      '#7504':'@Action.AdvanceBoost.Entry'}
    for address,name in LOCAL.items():replacements['#'+format(address,'04X')]='@Action.RequestBoost.'+name
    for before,after in replacements.items():operation=operation.replace(before,after)
    return operation
