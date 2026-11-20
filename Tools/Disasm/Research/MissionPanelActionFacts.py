"""Связки генерации и рисования предложения, общего действия и закрытия миссионной группы."""
import re
FUNCTIONS={0xAA3D:('RefreshMissionOfferPanels','Генерация нового предложения и последовательное обновление цели, условий миссии и статуса'),
 0xAA58:('HandleMissionGroupAction','Общее действие панели миссии и условное закрытие трёх связанных панелей')}
RENAMES={'UnknownAA3D':'RefreshMissionOfferPanels','UnknownAA58':'HandleMissionGroupAction'}
LABELS={('Station',0xAA81):'ReturnUnchanged'}
LABEL_RENAMES={'HandleMissionGroupAction.PointAA81':'HandleMissionGroupAction.ReturnUnchanged'}
DOCUMENTS={('Station',a):('MissionPanelActions','порядок генерации и рисунка, селектор 1, строка закрытия и периодическая цель') for a in FUNCTIONS}
CONTRACTS={('Station',0xAA3D):(
 ['HL, DE, BC и AF исходный контекст генератора, числового селектора собственной обёртки нет',
  'выполнен договор GenerateMissionOffer, текущий ключ и RNG подготовлены, чтение ROM достигает ненулевого тоннажа',
  'станционный банк 0 и KARTA 1 доступны, для возможного завершения DrawMissionConditions также LANG 6',
  'действуют договоры BeginScreenUpdate, DrawMissionOfferName, DrawMissionConditions, DrawPlayerStatus и EndScreenUpdate',
  'рисователи имеют подготовленные индексы, видимую геометрию, шрифт и таблицы, IRQ сохраняет контекст в HALT'],
 ['сначала выполнен GenerateMissionOffer, перед рисованием подготовлены новый ключ, требуемый тоннаж, награда и MessageIndex=0',
  'затем строго последовательно исполнены BeginScreenUpdate, DrawMissionOfferName, DrawMissionConditions и DrawPlayerStatus',
  'хвостовой JP EndScreenUpdate показывает базовый экран, возобновляет указатель, возвращает A=10 с F последнего DrawPlayerStatus',
  'HL, DE, BC, альтернативные пары и рабочие данные соответствуют окончательному DrawPlayerStatus и предшествующим рисователям',
  'DrawMissionConditions может завершить активную миссию по собственному договору, включая награду, LANG и дополнительную генерацию',
  'после нормального возврата страница 10 и UpdateBlocked=0, IY, I, IFF и IM сохранены при договорах IRQ и помощников',
  'IX сохранён без пути LANG, при его выполнении соответствует интерпретатору, SP после общего возврата входному+2'],
 ["HL, DE, BC, AF, HL', DE', BC', AF', IX по возможному LANG, предложение, RNG, экран, список и рабочие данные рисователей"],
 ['собственного сброса ActiveCode нет, обновление предложения нельзя автоматически объявлять отменой активной миссии',
  'чтение ROM генератором используется как данные, ROM исследовательской модели не объявляется ROM Unreal',
  'последний JP не создаёт дополнительную стековую рамку, возврат EndScreenUpdate использует исходный адрес вызывающего',
  'модель связки проверяет 128 случаев без завершения миссии, отдельный путь завершения описан и проверен в MissionCompletion']),
 ('Station',0xAA58):(
 ['HL запасной рисователь текущей панели, DE её индекс, BC контекст, AF полный селектор, IX FInterfaceItem',
  'действуют договоры RepaintAndTrack.KeepSelector и CloseMenuOnRow, станционный банк выбран',
  'DrawItemState.Index31, Index32 и Index33 доступны, список и физические хвосты допускают удаления по DropItemDraw'],
 ['при Carry общего обработчика возвращён его результат без последующего закрытия',
  'при селекторе 1 после разрешённого общего пути A=0 и F от DEC, нет собственной записи callback и удаления группы',
  'при селекторе не 1 исполняется CloseMenuOnRow, если его Z=0 возвращён его контекст без изменения PeriodicCall',
  'при Z=1 текущая панель уже удалена, затем HL=EmptyCallback и PeriodicCall обновлён этим адресом',
  'последовательно удаляются первые совпадения Index31, Index32 и Index33, последний вызов является хвостовым JP',
  'на закрытии HL=EmptyCallback, DE последний Index33, BC сохранён от CloseMenuOnRow, AF по последнему DropItemDraw',
  'альтернативные и индексные пары соответствуют общему префиксу и его callback, собственная ветвь закрытия их сохраняет',
  'I, IFF и IM сохранены при договорах помощников, SP после RET либо хвостового удаления входному+2'],
 ['HL, DE, AF на закрытии, прочие пары только по общему префиксу, PeriodicCall, список и EventEnabled'],
 ['селектор 1 этой процедуры не запускает миссионный сценарий, назначение отдельного действия принятия разобрано в MissionActions',
  'если текущая панель уже имела один из трёх индексов, последующее повторное удаление может ничего не найти',
  'поиск и сдвиг каждого совпадения сохраняют исходные 128 физических байтов, а не логическую длину списка',
  'периодическая цель отключается только после разрешённого закрытия, несовпадение строк и селектор 1 её самостоятельно не меняют'])}
CONTRACTS['Station',0xAA3D][2][0]=CONTRACTS['Station',0xAA3D][2][0].replace('IX по возможному LANG,','IX по возможному LANG, R,')
CONTRACTS['Station',0xAA3D][2].extend([
 'MissionOffer.Entry, RandomStates.Seed1 и MapState.LastDistance по генератору, награда и состояние активной миссии по возможному завершению',
 'CurrentPage, порт #7FFD, снимок банка 7, поля и фон указателя по экранным обёрткам',
 'TextWindow, ItemIndex, DirtyCells, CellSpanSkip, текстовые и растровые операнды достигнутых рисователей',
 'временные слова собственных CALL, FScreenUpdateFrame, кадров панелей, генератора и возможного LANG на CPU-стеке'])
CONTRACTS['Station',0xAA3D][3].extend([
 'пять собственных CALL и последний JP дают 6 M1, вклад генератора, рисователей, HALT и ISR добавляется отдельно',
 'модель сверяет полные исходные собственные инструкции и каждый их шаг R в 128 случаях, полный R детей и ISR этой сверкой не подтверждён'])
CONTRACTS['Station',0xAA58][2][0]=CONTRACTS['Station',0xAA58][2][0].replace('HL, DE, AF на закрытии,','HL, DE, AF на закрытии, R,')
CONTRACTS['Station',0xAA58][2].extend([
 'экран, текстовые и растровые операнды, поля указателя и активного элемента по общему префиксу и его callback',
 'временные слова собственных CALL, RepaintAndTrack, CloseMenuOnRow и удалений на CPU-стеке'])
CONTRACTS['Station',0xAA58][3].extend([
 'собственный вклад равен 2 M1 при Carry общего префикса, 5 M1 для селектора 1, 7 M1 при разных строках либо 17 M1 при закрытии',
 'три LD DE читают слова индексов через ED и дают по два M1, вклад общих помощников добавляется отдельно',
 'модель сверяет полные исходные собственные команды и каждый шаг R всего действия без IRQ в 512 сценариях с пустым активным callback',
 'отдельный RET C после префикса проверен на всех AF с Carry, сохраняются все регистры кроме R и обычного состояния возврата, RAM не записывается'])
COMMENTS={0xAA3D:(['создание нового предложения исходным генератором, собственный ActiveCode здесь не сбрасывается'],None),
 0xAA40:(['создание снимка перед последовательным обновлением панелей'],None),0xAA43:(['обновление названия предлагаемого пункта'],None),
 0xAA46:(['обновление условий миссии с её собственным возможным завершением'],None),0xAA49:(['обновление статуса после возможных изменений награды и груза'],None),0xAA4C:(['показ результата и возврат напрямую вызывающему'],None),
 0xAA58:(['выполнение общего действия с сохранением полного селектора'],None),0xAA5B:([],'выход, если общий обработчик вернул Carry, не закрывать группу'),
 0xAA5C:(['проверка селектора 1, не выполняющего собственного действия этой панели'],None),0xAA5D:([],'переход, если селектор равен 1, вернуть результат DEC без закрытия'),
 0xAA60:(['проверка закрытия по совпадению символьных строк указателя и окна'],None),0xAA63:([],'переход, если строки различаются, сохранить результат CloseMenuOnRow'),
 0xAA66:(['выбор пустой периодической цели только после разрешённого закрытия'],None),0xAA69:(['обновление PeriodicCall адресом EmptyCallback'],None),
 0xAA6C:(['чтение индекса панели названия цели'],None),0xAA70:(['удаление первого совпадения панели названия'],None),
 0xAA73:(['чтение индекса панели условий'],None),0xAA77:(['удаление первого совпадения панели условий'],None),
 0xAA7A:(['чтение индекса панели действия миссии'],None),0xAA7E:(['удаление последней панели с исходным возвратом вызывающего'],None)}
TARGETS={0xAC14:'Station.GenerateMissionOffer.Entry',0xA49F:'Station.BeginScreenUpdate.Entry',0x6FC5:'Station.DrawMissionOfferName.Entry',0xAA85:'Station.DrawMissionConditions.Entry',0x7F35:'Station.DrawPlayerStatus.Entry',0xA496:'Station.EndScreenUpdate.Entry',
 0xCBE2:'Station.RepaintAndTrack.KeepSelector',0xC85E:'Station.CloseMenuOnRow.Entry',0x9A58:'Station.EmptyCallback.Entry',0x9A89:'MenuCommandState.PeriodicCall',
 0x6FC6:'DrawItemState.Index31',0xAA86:'DrawItemState.Index32',0xAA50:'DrawItemState.Index33',0xC873:'Station.DropItemDraw.Entry',0xAA81:'Station.HandleMissionGroupAction.ReturnUnchanged'}
MODIFIED_WRITES=((0xAA69,0x9A89,'Station',0x9A88,2,2),)


def name_operands(region,address,operation):
 if region!='Station' or address not in FUNCTIONS:return operation
 return re.sub(r'#([0-9A-F]{4})',lambda m:'@'+TARGETS[int(m[1],16)] if int(m[1],16) in TARGETS else m[0],operation)
