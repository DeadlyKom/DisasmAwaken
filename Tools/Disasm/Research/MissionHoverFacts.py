"""Двухстрочное наведение миссии и обёртка, отдельные от ProcessMissionAction по Handler+3."""
FUNCTIONS={0x6F4D:('UpdateMissionRowHover','Обновление подсветки двух строк элемента миссии с хранением номера в операнде'),
 0x6E99:('HandleMissionHover','Вход наведения области миссии, хвостовое обновление подсветки двух строк')}
DOCUMENTS={('Station',a):('MissionHover','номер строки, Z и отдельный вход нажатия') for a in FUNCTIONS}
LABELS={}
CONTRACTS={('Station',0x6F4D):(
 ['IX запись FInterfaceItem элемента миссии, действуют UpdateRowHover, XorItemRow и ResumePointer',
  'список рисования непуст и имеет исходный ограничитель, PointerY=0..191, выбран станционный банк 0',
  'MissionHoverState.Row содержит прежнюю строку либо FF, операнд доступен для записи'],
 ['до вызова UpdateRowHover HL=DrawMissionOfferName.Entry, DE=0203, A=MissionHoverState.Row',
  'если UpdateRowHover вернул Z=1, обычный RET оставляет Row прежним, регистры и AF по его пути отказа либо совпадения',
  'если UpdateRowHover вернул Z=0, Row получает весь возвращённый A, прочие выходы по этому вызову',
  'для обычного попадания двухстрочной области новый A равен 0 либо 1, F=0 даже при A=0',
  "HL', DE', BC', IX, IY, I и IFF сохранены по договору дочернего входа, AF' рабочий при перерисовке указателя",
  'SP обычного возврата равен входному SP+2, повторный CALL обработчика не создаётся'],
 ["HL, DE, BC, AF, AF' на перерисовке"],
 ['D=2 задаёт запрос двух строк, он масштабируется и ограничивается ClampRowHeight, E=3 задаёт пиксельный верхний отступ',
  'обновление допускается только если DrawMissionOfferName является последним обработчиком списка',
  'поздний отказ второй проверки PointerY сохраняет исходный служебный результат высоты, а не превращается в FF',
  'RET Z важен, A=0 может обозначать как отказ без изменения, так и успешно выбранную строку 0 с Z=0',
  'DrawMissionOfferName сбрасывает Row в FF после перерисовки элемента, чтобы не снимать старую XOR-полосу с нового фона']),
 ('Station',0x6E99):(
 ['тот же входной контекст и предусловия, что у UpdateMissionRowHover'],
 ['хвостовой переход UpdateMissionRowHover с исходным адресом возврата, дальнейшие выходы по его договору'],
 ["HL, DE, BC, AF, AF' по UpdateMissionRowHover"],
 ['это только трёхбайтовый вход наведения из EventHandler элемента 31',
  'диспетчер нажатия использует EventHandler+3, это отдельный ProcessMissionAction.Entry по 6E9C',
  'описание наведения не считается разбором принятия или отмены миссии'])}
COMMENTS={
 0x6F4D:(['выбор двух строк и верхнего отступа 3 пикселя для подсветки элемента миссии'],None),
 0x6F50:(['выбор ожидаемого последнего обработчика списка, рисователя цели миссии'],None),
 0x6F53:(['чтение прежней строки из изменяемого операнда Row, FF означает отсутствие прежней полосы'],None),
 0x6F55:(['полный проход проверки положения указателя и возможной смены XOR-полосы'],None),
 0x6F58:([], 'выход, если UpdateRowHover вернул Z=1, не заменять сохранённую строку'),
 0x6F59:(['сохранение нового результата только по Z=0, строка 0 также должна быть записана'],None)}


def name_operands(region,address,operation):
 if region=='Station' and address==0x6F4D:
  return operation.replace('LD DE, #0203','LD DE, @MissionHoverConst.LimitAndOffset').replace('LD HL, #6FC5','LD HL, @Station.DrawMissionOfferName.Entry').replace('(#6F54)','(@MissionHoverState.Row)')
 return operation


# Миссия использует тот же дочерний вывод и собственный изменяемый номер строки.
from RowHoverFacts import HOVER_CORRUPT
for _address in (0x6F4D,0x6E99):
    _parts = list(CONTRACTS['Station',_address])
    _parts[2] = [*HOVER_CORRUPT, 'MissionHoverState.Row при возвращённом Z=0']
    CONTRACTS['Station',_address] = tuple(_parts)
