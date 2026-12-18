"""Доказанные побайтовые операции над объединённым кодом ввода и битом контура."""


def initial_flags_comment(value):
    parts = ['FInterfaceItem.Flags', 'флаг', f'код группы #{value & 0xE0:02X}',
             'внутренний контур' if value & 1 else 'обычный контур']
    if value & 0xC0:
        parts.append('обычная форма указателя')
    if value & 0x10:
        parts.append('запрещено переключение контура')
    if value & 4:
        parts.append('запрет верхней формы и перемещения по флагу')
    if value & 2:
        parts.append('запрет нижней формы и изменения размеров по флагу')
    return ', '.join(parts)


FUNCTIONS = {
    0x9C43: ("MergeActionInputs", "Объединение четырёх входных байтов с удвоением первой пары по модулю 256"),
    0x9E97: ("GetItemFrameBit", "Чтение бита 0 Flags элемента по индексу в DE с сохранением контекста"),
}
DOCUMENTS = {("Station", a): ("InterfaceInput", "объединение входов и чтение бита контура") for a in FUNCTIONS}
LABELS = {}
CONTRACTS = {
    ("Station", 0x9C43): (
        ["InputFlags.State.Action2 и MouseInput.State.Action2 доступны для чтения",
         "InputFlags.State.Action1 и MouseInput.State.Action1 доступны для чтения"],
        ["HL, DE и BC сохранены, A=(((InputFlags.State.Action2 OR MouseInput.State.Action2)<<1) OR InputFlags.State.Action1 OR MouseInput.State.Action1) AND #FF",
         "F соответствует OR A, Carry=0, H=0, N=0, Z=1 ровно при нулевом объединённом коде"],
        ["AF, R и два байта сохранённого BC на CPU-стеке"],
        ["альтернативные и индексные регистры, I и IFF сохраняются, SP восстанавливается",
         "состояние входных байтов не очищается, старший бит первой объединённой пары отбрасывается",
         "при флагах 0/1 Action2 формирует бит 1 результата, Action1 бит 0",
         "полная байтовая формула действует и для остальных значений, проверки диапазона нет"]),
    ("Station", 0x9E97): (
        ["HL - произвольное сохраняемое значение, DE - индекс, BC сохраняется",
         "адрес (StationState.Items+16*DE+FInterfaceItem.Flags) AND #FFFF доступен для чтения"],
        ["HL, DE и BC сохранены, A=Flags AND 1",
         "при нулевом бите AF=#0054, при установленном AF=#0110"],
        ["AF, R и временные слова CPU-стека"],
        ["альтернативные и индексные регистры, I и IFF сохраняются, SP восстанавливается",
         "нет проверки диапазона индекса, переполнение адреса сохраняется по модулю 65536",
         "бит 0 является выбором контура, не признаком наличия или валидности записи",
         "собственные PUSH сохраняют HL/DE/BC, вызов GetItemFlags добавляет аппаратный возврат и сохранённый BC"]),
}
COMMENTS = {
    0x9C43: (["сохранение BC, временные B и C используются для объединения четырёх байтов"], None),
    0x9C44: (["чтение Action2 клавиатуры, джойстика и мыши для формирования бита 1"], None),
    0x9C4C: (["расчёт удвоенного OR первой пары, старший разряд теряется"], None),
    0x9C4E: (["чтение Action1 клавиатуры, джойстика и мыши для формирования бита 0"], None),
    0x9C56: (["объединение прямой пары со сдвинутой, итоговые флаги относятся к этому OR"], None),
    0x9E97: (["сохранение HL, DE, BC перед адресацией записи по индексу DE"], None),
    0x9E9A: (["передача DE-индекса в GetItemFlags через HL"], None),
    0x9E9E: (["чтение физического Flags до восстановления исходного контекста"], None),
    0x9EA2: (["выделение только бита 0, используемого выбором контура"], None),
}


def name_operands(region, address, operation):
    if region == "Station" and address == 0x9C43:
        for literal, operand in (
                ("#66EC", "@InputFlags.State + FInputFlags.Action2"),
                ("#6585", "@MouseInput.State + FMouseInput.Action2"),
                ("#66ED", "@InputFlags.State + FInputFlags.Action1"),
                ("#658A", "@MouseInput.State + FMouseInput.Action1")):
            operation = operation.replace(literal, operand)
    if (region, address) == ("Station", 0x9E97):
        operation = operation.replace("AND #01", "AND @InterfaceFlags.FrameBitMask")
    return operation
