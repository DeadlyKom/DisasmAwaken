"""Фиксированная подготовка станционного перехода и команда W до перенесённого входа."""
STATION_FUNCTIONS={0x7E53:('PrepareFlightTransition','Подготовка перехода со станции к полёту через активацию элемента или прямой вход')}
TEXT_FUNCTIONS={0xC103:('RequestFlightTransition','Команда W, установка байта события и вход в станционный переход')}
LABELS={('Station',0x7E56):'Activate',('Station',0x7E5A):'BeginTransition',
 ('Station',0x7E63):'Prepare',('Station',0x7E86):'ClearAttributes'}
DOCUMENTS={('Station',0x7E53):('StationTransition','проверка выбора, две страницы экрана и копирование перехода'),
 ('Text',0xC103):('StationTransition','команда W и переход в фиксированный код')}
CONTRACTS={('Station',0x7E53):(
 ['на Entry HL задаёт callback и запасную цель, DE выбранный индекс, AF селектор, выполнены предусловия ActivateInterfaceCallback',
  'на BeginTransition доступен CurrentModels.ShipIndex, стек вне изменяемых экранных и банковых областей',
  'при выборе не FF физический #7FFD допускает смену страницы, фиксированный код 7EC0..7FBF доступен',
  'исходный контекст 983B..9A3A доступен, область 4000..42FF допускает замену'],
 ['Entry передаёт ActivateInterfaceCallback входной контекст, затем возвращается при его Carry=1',
  'иначе либо через прямой BeginTransition проверяется CurrentModels.ShipIndex, FF возвращает с A=FF, F=6A',
  'на FF HL, DE, BC и остальные пары, I и IFF сохранены относительно BeginTransition, SP обычного возврата',
  'при выборе не FF хвостовой переход 4200, SP сохранён относительно BeginTransition',
  'выбран #7FFD=1F напрямую, тень CurrentPage не обновлена, IFF=0, IM=1, I=3F',
  'очищены 768 байтов D800..DAFF банка 7 и 5800..5AFF фиксированного экрана',
  'если 98AA не FF, байт 9906 увеличен на 30 по модулю 256, иначе сохранён',
  'байты 983D и 983E переставлены, 512 байтов 983B..9A3A скопированы в 4000..41FF',
  '256 байтов 7EC0..7FBF скопированы в 4200..42FF, HL=7FC0, DE=4300, BC=0',
  'A равен исходному 983D, F сохраняет S, Z, C от проверки 98AA либо ADD счётчика, P/V=H=N=0',
  'X/Y финального F от суммы A с последним перенесённым байтом по правилу LDIR',
  'альтернативные и индексные регистры на Prepare сохранены, на Entry сначала действуют эффекты ActivateInterfaceCallback'],
 ["HL, DE, BC, AF, I, IM, IFF на Prepare, HL', AF', IX дополнительно по ActivateInterfaceCallback"],
 ['BeginTransition обходит активацию элемента, этим входом пользуется команда W',
  'новых адресов или буферов не выделяется, копируются исходные области игры',
  'описанный выход ограничен входом 4200, дальнейший перенесённый загрузчик имеет отдельный контракт',
  'часть копии 4200..42FF является кодом и именем ACTION, часть содержит последующие исходные байты',
  'локальная модель проверяет BeginTransition и W, вызов активации разобран композиционно по его договору']),
 ('Text',0xC103):(
 ['LANG выбран, выполнены предусловия Station.PrepareFlightTransition.BeginTransition',
  'при обычном диспетчере SP уже восстановлен в сохранённое состояние сценария'],
 ['MainLoopState.TransitionCode установлен FF, затем хвостовой вход Station.PrepareFlightTransition.BeginTransition с A=FF',
  'до получателя HL, DE, BC, F, альтернативные и индексные регистры сохранены',
  'при 9849=FF немедленный RET по текущему стеку, обычный сценарий завершается без NextCommand',
  'при 9849 не FF переход в скопированный код 4200 по договору PrepareFlightTransition, без возврата в LANG'],
 ['AF и эффекты Station.PrepareFlightTransition.BeginTransition'],
 ['W не вызывает ActivateInterfaceCallback и не создаёт дополнительного адреса возврата',
  'FF сохраняется при проверке MainLoop, DEC даёт FE и переход к опросу действий без повторного BeginTransition',
  'передача управления 4200 не доказывает загрузку ACTION либо игровой запуск'])}
CONTRACTS['Station',0x7E53][2][:]=[
 "HL, DE, BC, AF, L', AF', IX, R по достигнутому пути, альтернативные и IX меняются только через ActivateInterfaceCallback",
 'I, IM и IFF на Prepare, аппаратный #7FFD без обновления CurrentPage',
 'атрибуты банка 7 и фиксированного экрана, 4000..42FF, StationTimer.Counter.MidLow и Low, условно StationTransitionCounter.Value.Count',
 'NextCallback, выбранное состояние интерфейса и временный CPU-стек только на пути ActivateInterfaceCallback']
CONTRACTS['Station',0x7E53][3].extend([
 'от BeginTransition ранний FF даёт 4 M1, путь до 4200 даёт 4642 M1 при коде Item28=FF либо 4645 M1 после прибавления счётчика',
 'ROM-профиль кнопки 8 выполняет активацию и загрузку ACTION при имеющемся корабле, callback закрытия не вызывается',
 'при подготовленном ShipIndex=FF отпускание вызывает callback с AF=0044 и HL рисователя, геометрический путь возвращает Carry=1',
 'тот же возврат callback получен после продажи исходного корабля 06, проверка ограничена ROM-моделью и конкретным вводом',
 'Проверка [три профиля кнопки вылета и условия подготовки](../../Docs/StationExit.md#callback-вылета-при-подготовленном-отсутствии-корабля)',
 'Цепочка [исходная продажа, удаление сообщения и callback вылета](../../Docs/StationExit.md#непрерывная-продажа-и-callback-кнопки-вылета)',
 'собственный переход от BeginTransition стек не записывает, ранний RET лишь читает исходный адрес возврата',
 'модель сверяет исходные инструкции и каждый шаг R всех LDIR, сравнивает все восемь банков до 4200, без интерфейсной активации и IRQ'])
CONTRACTS['Text',0xC103][2][:]=['AF, R, MainLoopState.TransitionCode и эффекты Station.PrepareFlightTransition.BeginTransition']
CONTRACTS['Text',0xC103][3].append('собственные три команды W добавляют 3 M1 до BeginTransition, копируемый загрузчик 4200 этой проверкой не исполняется')
CONTRACTS['Text',0xC103][3].append('при исходном выборе "W" через DispatchToken HL=Text.RequestFlightTransition.Entry (#C103), ранний возврат без корабля сохраняет этот HL')
COMMENTS={
 0x7E56:(['активация элемента по общему договору интерфейса до проверки возможности перехода'],None),
 0x7E59:([], 'выход, если активация вернула Carry, переход из станции не выполняется'),
 0x7E5A:(['проверка отсутствующего выбора по специальному коду FF'],None),
 0x7E5F:([], 'переход, если выбор не FF, подготовить копируемый переход'),
 0x7E63:(['запрет прерываний перед непосредственной заменой страницы и экранной памяти'],None),
 0x7E64:(['выбор банка 7, теневого экрана и ROM 1 без обновления программной тени страницы'],None),
 0x7E6B:(['очистка атрибутов теневого экрана банка 7 копированием нулевого байта'],None),
 0x7E77:(['проверка системы Ус-01, код FF пропускает прибавление к StationTransitionCounter'],None),
 0x7E7B:([], 'переход, если исходный байт 98AA равен FF, не увеличивать счётчик'),
 0x7E7E:(['расчёт увеличенного на 30 счётчика с байтовым оборачиванием'],None),
 0x7E86:(['очистка атрибутов фиксированного экрана перед заменой его начала'],None),
 0x7E92:(['фиксация запрета прерываний и режима IM 1 для передаваемого состояния'],None),
 0x7E99:(['перестановка младших пар BCD в физический порядок FFlightBcdCounter перед вылетом'],None),
 0x7EA7:(['копирование 512 байтов контекста в начало фиксированного экрана'],None),
 0x7EB2:(['копирование исходных 256 байтов перехода на исполняемый адрес 4200'],None),
 0x7EBD:(['передача управления скопированной версии кода, продолжение в банк LANG не предусматривается'],None),
 0xC103:(['выбор исходного кода события FF перед станционным переходом'],None),
 0xC105:(['обновление байта события 9AB7 без вызова интерфейсной активации'],None)}
STATION_COMMENTS={a:v for a,v in COMMENTS.items() if a<0xC000}
TEXT_COMMENTS={a:v for a,v in COMMENTS.items() if a>=0xC000}


def name_operands(region,address,operation):
 if region=='Text' and address==0xC103:return operation.replace('JP #7E5A','JP @Station.PrepareFlightTransition.BeginTransition')
 if region=='Station' and address==0x7E53:
  return (operation.replace('#983D','@StationTimer.Counter.MidLow').replace('#983E','@StationTimer.Counter.Low')
          .replace('#983B','@StationTimer.Counter').replace('#98AA','@EquipmentQuantityCodes.Item28.Code').replace('#9849','@CurrentModels.ShipIndex'))
 return operation
