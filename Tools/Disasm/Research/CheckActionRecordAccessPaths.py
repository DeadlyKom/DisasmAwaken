"""Проверка адресации полей при заданном начале записи и в обходах ACTION.

Документация: ../../../Docs/ActionObjectRecords.md#обращения-от-начала-записи
"""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckMusic import ROOT, Simulator, PC, SP, get_registers
from skoolkit.simutils import IXh, IXl, IYh, IYl, H, L
from InspectFlightIndexedAccesses import inspect as flight_sites
from VerifySources import structure_symbols

BASE, STEP, COUNT = 0xA100, 0x40, 26
END = BASE + STEP * COUNT
REPORTS = ROOT / 'Tools/Disasm/Reports'


class Observer(bytearray):
    """Регистрация фактических операций CPU, включая чтение пар через SP."""
    pc = None

    def observe(self, key, op):
        if self.pc is None:
            return
        for address in range(*key.indices(len(self))) if isinstance(key, slice) else (key,):
            if BASE <= address < END:
                self.events.append((self.pc, op, address))

    def __getitem__(self, key):
        self.observe(key, 'r')
        return super().__getitem__(key)

    def __setitem__(self, key, value):
        self.observe(key, 'w')
        super().__setitem__(key, value)


def indexed(sites, memory, cpu, original):
    """Сверка операндов исходников с байтами TRD и действиями одной инструкции."""
    symbols = structure_symbols()
    # Контекстные имена ссылаются на тот же байт, для каждого проверяем объявление в проекте.
    text = (ROOT/'Includes/Const/Include.inc').read_text('utf8')
    roles = text.split('module ActionRecordRole\n')[1].split('endmodule')[0]
    aliases = {'ActionRecordRole.'+name: target for name, target in re.findall(
        r'^([A-Za-z]+) +equ +(FActionRecord[.]\w+) +', roles, re.M)}
    assert len(aliases) == 4 and set(aliases.values()) == {'FActionRecord.Unknown11'}
    alias_sites = Counter()
    grouped, fields, census, other = defaultdict(list), {}, defaultdict(list), Counter()
    for row in sites:
        grouped[row['source']].append(row)
    for path, rows in grouped.items():
        lines = (ROOT / path).read_text('utf8').splitlines()
        operands = [match for line in lines if (match := re.search(
            r'\((I[XY])\s*([+-])\s*([^)]+)\)', line.split(';')[0]))]
        for operand, row in zip(operands, sorted(rows, key=lambda r: r['file_offset']), strict=True):
            register, sign, field = operand.groups()
            assert register == row['register'] and sign == ('-' if row['displacement'] < 0 else '+')
            if field in aliases:
                alias_sites[field] += 1
                field = aliases[field]
            if not field.startswith('FActionRecord.'):
                other[field.split('.')[0]] += 1
                continue
            offset = symbols[field.upper()]
            assert fields.setdefault(offset, field) == field
            assert offset == row['displacement'] and not row['registered_displacement_writers']
            pc, mode = row['PC'], row['mode']
            raw = bytes.fromhex(row['hex'])
            memory[pc:pc + len(raw)] = raw
            operations = {'read': 'r', 'write': 'w', 'read_write': 'rw'}[mode]
            # Вторая индексная пара вне пула. Неверный префикс не даст ожидаемого события.
            for base in range(BASE, END, STEP):
                memory[base + offset] = original[base - BASE + offset]
                cpu.registers[:] = get_registers({'PC': pc, register: base}, None, False)
                memory.events, memory.pc = [], pc
                cpu.run()
                memory.pc = None
                assert memory.events == [(pc, op, base + offset) for op in operations], row
                assert cpu.registers[PC] == pc + len(raw)
            census[offset].append((row['region'], pc, register, mode))
    assert set(fields) == set(range(0x27)) and symbols['FACTIONRECORD'] == STEP
    counts = Counter(mode for rows in census.values() for _, _, _, mode in rows)
    assert counts == {'read': 300, 'write': 332, 'read_write': 22}
    assert counts.total() + other.total() == len(sites) == 841
    assert alias_sites.total() == 11 and set(alias_sites) == set(aliases)
    assert alias_sites['ActionRecordRole.AttackThreshold'] == 5
    return dict(indexed_by_mode=counts, excluded_operands=other, role_aliases=alias_sites,
                single_instruction_cases=counts.total() * COUNT,
                events=(counts.total() + counts['read_write']) * COUNT,
                field_sites=[dict(offset=k, field=fields[k], sites=sorted(census[k]))
                             for k in sorted(fields)])


def execute():
    """PC в верхнем окне сопоставляется со своей фазой, независимо от совпадений адресов."""
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    pool, = [row for row in json.loads((REPORTS / 'SourceMap.json').read_bytes())
             if row['path'] == 'Source/Action/Data/ObjectRecords.asm']
    assert (pool['slot'], pool['origin'], pool['length']) == (17, BASE, END - BASE)
    start = entries[17]['offset'] + pool['offset']
    original = disk[start:start + pool['length']]
    assert sha256(original).hexdigest() == pool['sha256']
    census = flight_sites()
    assert census['original_disk_sha256'] == manifest['sha256']
    memory = Observer(65536)
    cpu = Simulator(memory)
    result = indexed(census['sites'], memory, cpu, original)
    memory[:] = bytes(65536)
    # ACTION загружается от #6000. Нижнее ядро поверх загрузчика переносится из #623D.
    begin = entries[17]['offset']
    binary = disk[begin:begin+0xA000]
    memory[0x6000:] = binary
    memory[0x6000:0x7F8F] = binary[0x23D:0x21CC]
    action, = [group for group in json.loads((REPORTS / 'ControlFlow.json').read_bytes())
               if group['name'] == 'Action']
    code, roots = {}, defaultdict(list)
    for row in action['instructions']:
        pc = row['address']
        raw = bytes.fromhex(row['hex'])
        begin = entries[row['slot']]['offset'] + row['offset']
        assert disk[begin:begin + len(raw)] == raw and pc not in code
        assert pc + len(raw) <= BASE or pc >= END
        if pc < 0x6000:
            # Реле загрузчика имеет собственное размещение, из проверяемых участков в него не входим.
            assert 0x4200 <= pc <= 0x4257 and row['offset'] == 0x1408 + pc - 0x4200
            continue
        assert memory[pc:pc + len(raw)] == raw, (hex(pc), row['operation'])
        code[pc] = raw
        if row['operation'] in ('CALL #E6A7', 'LD HL,#A0C1', 'LD HL,#A100'):
            roots[row['operation']].append(pc)
    image = bytes(memory)
    return result, memory, cpu, code, original, image, roots


# Вход, граница перед следующей инструкцией, содержимое выбранного слота.
# Все заданные вручную смещения и значения записаны шестнадцатерично.
CALLS = {
    0x60AF: (0x60C8, {}),
    0x6134: (0x6143, {}),
    0x64D2: (0x64DA, {}),
    0x7322: (0x740E, {0x0A: 4, 0x12: 0x13, 0x23: 2, 0x11: 5}),
    0xE69F: (0xE6A5, {}),
    0xE76D: (0xE775, {}),
    0xE9D6: (0xE9E3, {}),
    0xF00C: (0xF025, {0x12: 0x13}),
    0xF404: (0xF409, {}),
    0xF4DA: (0xF4E2, {}),
    0xF61E: (0xF629, {}),
}
SCANS = {
    0x62D1: (0x6307, {0x12: 3, 0x0A: 2}),
    0x7246: (0x72B8, {0x12: 0x11, 0x0F: 0x1A}),
    0x74AE: (0x74F8, {}),
    0xEA77: (0xEADB, {1: 0x80}),
    0xF4A9: (0xF4F2, {0x12: 0x11}),
}
STACK = {0xE0D4: (0xE16A, {}), 0xE5A8: (0xE604, {})}


def paths(memory, cpu, code, original, image, roots):
    assert set(roots['CALL #E6A7']) == CALLS.keys()
    assert set(roots['LD HL,#A0C1']) == SCANS.keys()
    assert roots['LD HL,#A100'] == [0xE0D4]
    # События до выбранного слота. Пары POP регистрируются двумя чтениями.
    previous = {
        0x62D1: [(0x62E2, 'r', 1), (0x62DB, 'r', 0)],
        0x7246: [(0x7256, 'r', 1), (0x7250, 'r', 0)],
        0x74AE: [(0x74BE, 'r', 1), (0x74B7, 'r', 0)],
        0xEA77: [(0xEA85, 'r', 1)],
        0xF4A9: [(0xF4BA, 'r', 1), (0xF4B3, 'r', 0)],
        0xE0D4: [(0xE0EC, 'w', 0x1B), (0xE0EF, 'r', 0), (0xE0EF, 'r', 1)],
    }
    cases = []
    for start, (stop, initial) in (CALLS | SCANS | STACK).items():
        observed = Counter()
        steps = 0
        for index, base in enumerate(range(BASE, END, STEP)):
            memory[:] = image
            memory[BASE:END] = original
            # Предыдущие записи пропускаются по #8000. Поиск свободной идёт через занятые.
            if start == 0xEA77:
                for earlier in range(BASE, base, STEP):
                    memory[earlier + 1] = 0
            memory[base:base + STEP] = bytes(STEP)
            for offset, value in initial.items():
                memory[base + offset] = value
            # Подготовка отдельных входов. Маркер в последнем опыте заменяется тестовой записью.
            assert (memory[0x9BD2], memory[0x9BD3], memory[0x9BD6], memory[0x741F]) == (0, 40, 2, 0)
            source = BASE + STEP * ((index + 1) % COUNT)
            if start == 0xF4A9:
                memory[base + 0x0F] = (index + 1) % COUNT
                memory[source + 0x12] = 0x12
            registers = {'PC': start, 'SP': 0x9900, 'A': index, 'BC': 0x40, 'IY': source,
                         'IX': source if start == 0xEA77 else base}
            if start == 0xE5A8:
                registers['BC'] = 0x7D00
            if start == 0xE0D4:
                registers['IX'] = 0
            cpu.registers[:] = get_registers(registers, None, False)
            memory.events = []
            for _ in range(2000):
                pc = cpu.registers[PC]
                if pc == stop:
                    break
                assert pc in code, (hex(start), index, hex(pc), memory.events[-6:])
                expected = code[pc]
                if pc == 0x73A3:
                    # Восстановление стека после PUSH HL и сохранения SP по #7344.
                    expected = bytes.fromhex('31fe98')
                assert memory[pc:pc + len(expected)] == expected, (hex(start), hex(pc), expected)
                memory.pc = pc
                cpu.run()
                memory.pc = None
                steps += 1
            else:
                raise AssertionError((hex(start), hex(stop), index, hex(cpu.registers[PC])))
            if start in (0xE69F, 0xE9D6, 0xF00C):
                assert cpu.registers[IYh] * 256 + cpu.registers[IYl] == base
            if start in (0x7246, 0xF4A9):
                assert cpu.registers[IXh] * 256 + cpu.registers[IXl] == base
            if start == 0xE76D:
                assert memory[0xE796:0xE798] == base.to_bytes(2, 'little')
            if start == 0x7322:
                assert (memory[0x9BD6], memory[0x9BD2], cpu.registers[SP]) == (7, 5, 0x9900)
            if start == 0xE0D4:
                assert cpu.registers[SP] == base + 0x1A
            if start == 0xEA77:
                assert cpu.registers[H] * 256 + cpu.registers[L] == base + 1
            # Сопоставление именно физических адресов, включая обе стороны LDI.
            prefix = [(pc, op, addr + offset) for addr in range(BASE, base, STEP)
                      for pc, op, offset in previous.get(start, ())]
            assert sorted(memory.events[:len(prefix)]) == sorted(prefix)
            relative = []
            for pc, op, address in memory.events[len(prefix):]:
                from_other = ((start == 0xEA77 and 0xEA97 <= pc <= 0xEAA1 and op == 'r')
                              or (start == 0xF4A9 and pc == 0xF4E1))
                offset = address - (source if from_other else base)
                assert 0 <= offset < 0x27, (hex(start), index, hex(pc), hex(address))
                relative.append((pc, op, offset))
            if index == 0:
                template = relative
                assert bool(template) == (start != 0xE69F)
            assert relative == template, (hex(start), index)
            for pc, op, address in memory.events:
                offset = (address - BASE) % STEP
                assert offset < 0x27, (hex(start), index, hex(pc), hex(address))
                observed[pc, op, offset] += 1
        cases.append(dict(start=start, stop_before=stop, selected_slot_bytes=initial,
                          cases=COUNT, steps=steps,
                          accesses=[[*key, n] for key, n in sorted(observed.items())]))
    return cases


def shifted(memory, cpu, code):
    """При искусственном сдвиге IX та же команда обязана обнаружить каждый байт хвоста."""
    pc, events = 0xF0BE, []
    assert memory[pc:pc + 3] == code[pc] == bytes.fromhex('dd4626')
    for base in range(BASE, END, STEP):
        for offset in range(0x27, STEP):
            address = base + offset
            cpu.registers[:] = get_registers({'PC': pc, 'IX': address - 0x26}, None, False)
            memory.pc, memory.events = pc, []
            cpu.run()
            memory.pc = None
            assert memory.events == [(pc, 'r', address)]
            events.append(address)
    assert len(set(events)) == 650
    return len(events)


def record_stride(memory, cpu, code, image):
    """Две исходные последовательности изменяют только L. Сверка всех положений внутри страницы."""
    symbols = structure_symbols()
    fields = tuple(symbols['FACTIONRECORD.'+field] for field in
                   ('STATECODE', 'CLASSCODE', 'PICKUPKIND', 'UNKNOWN11', 'WIDETARGETINDEX'))
    assert fields == (0x0A, 0x12, 0x23, 0x11, 0x26)
    state, kind, pickup, amount, last = fields
    # Независимое указание шага в растровом обходе. Не используем его как фильтр двух выборок.
    assert code[0xE0D1] == bytes.fromhex('014000') and code[0xE0D4] == bytes.fromhex('2100a1')
    assert code[0xE0E3] == b'\x09'
    memory[:] = image
    r = cpu.registers

    def observe(pc, stop, low):
        r[:] = get_registers(dict(HL=BASE+low, PC=pc), None, False)
        memory.events = []
        for _ in range(20):
            site = r[PC]
            if site == stop:
                break
            raw = code[site]
            assert memory[site:site+len(raw)] == raw
            memory.pc = site
            cpu.run()
            memory.pc = None
        assert r[PC] == stop and r[H] == BASE >> 8
        return [(pc, address-BASE) for pc, op, address in memory.events if op == 'r']

    good_state, good_cargo = set(), set()
    # Имитируем собранный груз только в копии данных. Оригинальные переходы и адреса чтений неизменны.
    for low in range(256):
        target = observe(0xF621, 0xF626, low)
        assert target == [(0xF625, low | state)]
        if target[0][1] == low+state:
            good_state.add(low)
        address = BASE + ((low + kind) & 255)
        memory[address] = 0x13
        actual = observe(0x73B1, 0x73D2, low)
        memory[address] = image[address]
        expected = [(0x73B5, low+kind), (0x73CD, low+pickup), (0x73D1, low+amount)]
        assert actual == [(pc, pos & 255) for pc, pos in expected]
        if actual == expected:
            good_cargo.add(low)
    assert bytes(memory) == image
    assert good_state == {lo for lo in range(256) if not lo & state}
    assert good_cargo == set(range(256-pickup))
    # Берём только 25 обычных слотов, без ограничителя и PLAYER.
    strides = range(last+1, STEP+1)
    slots = range(COUNT-1)
    state_steps = [s for s in strides if all((s*i & 255) in good_state for i in slots)]
    cargo_steps = [s for s in strides if all((s*i & 255) in good_cargo for i in slots)]
    assert state_steps == [48, 64] and cargo_steps == [64]
    rejected = []
    for s in strides:
        if s in cargo_steps:
            continue
        i = next(i for i in slots if s*i & 255 not in good_cargo)
        base = BASE + s*i
        field = kind if (base & 255)+kind > 255 else pickup
        rejected.append(dict(stride=s, index=i, base=base, field=field,
                             expected=base+field, actual=base+field-256))
    assert len(rejected) == 25
    # Проверка физических экземпляров вплоть до специальной записи с индексом #1A.
    physical = json.loads((REPORTS/'Symbols.json').read_bytes())
    for index in range(COUNT):
        record = 'ActionObjectRecords.'+(f'Record{index:02X}' if index < COUNT-1 else 'EndMarker')
        base = BASE+STEP*index
        assert physical[record] == base
        assert physical[record+'.WideTargetIndex'] == base+last
        for off in range(last+1, STEP):
            assert physical[record+f'.Unknown{off:02X}'] == base+off
    assert physical['ActionSpecialRecord.Value'] == END
    return dict(low_inputs_per_reader=256, ordinary_slots=COUNT-1, state_steps=state_steps,
                cargo_steps=cargo_steps, first_cargo_violations=rejected, observed_record_bytes=last+1,
                physical_stride=STEP, physical_tail_bytes=(STEP-1-last)*COUNT,
                alternate_strides_only_for_comparison=True, tail_nonuse_proved=False)


def main():
    result, memory, cpu, code, original, image, roots = execute()
    routes = paths(memory, cpu, code, original, image, roots)
    # Сопоставление двух независимых способов адресации по каждому байту.
    for op, excluded in (('r', 'write'), ('w', 'read')):
        indexed_offsets = {row['offset'] for row in result['field_sites']
                           if any(entry[-1] != excluded for entry in row['sites'])}
        through_routes = {offset for route in routes for _, kind, offset, _ in route['accesses']
                          if kind == op}
        missing = set(range(0x27)) - indexed_offsets
        assert missing == ({0x23} if op == 'r' else set(range(0x1A, 0x20)))
        assert missing <= through_routes
        result[op + '_outside_indexed_set'] = sorted(missing)
    assert sum(route['steps'] for route in routes) == 43758
    result.update(passed=True, original_disk_sha256=sha256(
        (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest(),
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_pool_sha256=sha256(original).hexdigest(),
        indexed_site_columns=['phase', 'PC', 'index', 'mode'],
        route_access_columns=['PC', 'operation', 'offset', 'count'],
        routes=routes, route_cases=len(routes) * COUNT,
        route_steps=sum(route['steps'] for route in routes),
        route_events=sum(n for row in routes for _, _, _, n in row['accesses']),
        shifted_IX_positive_controls=shifted(memory, cpu, code),
        address_stride=record_stride(memory, cpu, code, image),
        record_offsets_read_and_written=list(range(0x27)),
        limits=['single_indexed_opcodes_with_supplied_bases',
                'selected_paths_and_prepared_inputs_in_flat_memory',
                'slot_25_as_test_target_not_normal_allocation',
                'no_IRQ_no_TRDOS_no_native_execution',
                'no_global_exclusion_of_aliases_or_other_indirect_accesses'])
    output = REPORTS / 'ActionRecordAccessPathsVerification.json'
    output.write_text(json.dumps(result, ensure_ascii=False, separators=(',', ':')) + '\n', 'utf8')
    print(output.relative_to(ROOT), result['single_instruction_cases'],
          result['route_cases'], result['route_steps'], result['route_events'],
          result['shifted_IX_positive_controls'])


if __name__ == '__main__':
    main()
