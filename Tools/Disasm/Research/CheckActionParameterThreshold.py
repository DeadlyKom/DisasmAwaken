"""От параметров #DE0A до выбора атаки и наследования байта обломком.

Документация: ../../../Docs/ActionObjectRecords.md#порог-после-установки-параметров
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckActionMissileCreation import COEFFICIENTS
from CheckActionParameterActivation import RecordedBanks, flat_action
from CheckControlsParameterTables import indices
from CheckMusic import PC, SP, Simulator, get_registers
from CheckScreenUpdate import PortTrace, put


ROOT = Path(__file__).resolve().parents[3]
FIELD = 0xA111
RETURN = 0x3FFF


class FieldMemory(RecordedBanks):
    """Журнал обращений к Record00 и его второму отображению в банке 2."""

    def __init__(self, banks, page):
        super().__init__(banks=[bytearray(bank) for bank in banks], out7ffd=page)
        self.events = []
        self.cpu = None

    def watched(self, address):
        return address == FIELD or (address == FIELD + 0x4000 and self.o7ffd & 7 == 2)

    def __getitem__(self, address):
        value = super().__getitem__(address)
        if self.cpu is not None and self.watched(address):
            self.events.append(('read', self.cpu.registers[PC], value))
        return value

    def __setitem__(self, address, value):
        if self.cpu is not None and self.watched(address):
            self.events.append(('write', self.cpu.registers[PC], value))
        super().__setitem__(address, value)


def prepare():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    slots = {entry['slot']: entry for entry in manifest['entries']}
    resources = {}
    for slot in (17, 20, 21, 22, 23, 24):
        entry = slots[slot]
        start = entry['offset']
        resources[slot] = (ROOT / (entry['path']+'.bin')).read_bytes()
        assert disk[start:start+entry['length']] == resources[slot]

    # проверка последней тройки коэффициентов и пяти добавок в перекрытых таблицах
    delta = slots[23]['offset'] - 0xDADE
    offsets = [delta + 0xDF33 + h * 16 for h in range(5)]
    assert disk[delta+0xDF8E:delta+0xDF91] == bytes.fromhex('37 02 01')
    assert [disk[offset] for offset in offsets] == [0, 0, 0, 0, 0x3C]
    assert slots[17]['offset'] + 0x2021 == 0x3BB21 and disk[0x3BB21] == 0x20

    # перенос общего ядра ACTION в банк 5, CONTROL0 и CONTROL остаются в банке 1
    flat = flat_action()
    assert flat[0x7DE4] == 0x20 and flat[0xACA7:0xACAA] == [0x32, 0xE4, 0x7D]
    assert flat[0xEF58:0xEF5A] == [0xAB, 0xF6]
    banks = [bytearray(0x4000) for _ in range(8)]
    for bank, start in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        banks[bank][:] = bytes(flat[start:start+0x4000])
    assert bytes(flat[0x6000:0x7F8F]) == resources[17][0x23D:0x21CC]
    assert bytes(flat[0x7F8F:0x10000]) == resources[17][0x1F8F:]
    for slot, bank, start in ((20, 3, 0), (21, 3, 0x2C00), (22, 1, 0), (23, 1, 0x1ADE), (24, 4, 0)):
        raw = resources[slot]
        banks[bank][start:start+len(raw)] = raw
    assert all(len(bank) == 0x4000 for bank in banks)
    return banks, dict(disk_sha256=manifest['sha256'], coefficient_offset=delta+0xDF8E,
                       template_offsets=offsets, coefficient=[0x37, 2, 1], additions=[0, 0, 0, 0, 0x3C])


def run(memory, entry, stops=(RETURN,), *, hl=0, capture=(), pair=None, limit=50000):
    # подготовка внешнего вызова или автономного участка с тем же IX
    put(memory, 0xBFFE, [0xFF, 0x3F])
    cpu = Simulator(memory)
    cpu.set_tracer(PortTrace(cpu))
    cpu.registers[:] = get_registers(dict(PC=entry, SP=0xBFFE, IX=0xA100, IY=0x5C3A, HL=hl), None, False)
    memory.events.clear()
    memory.cpu = cpu
    hits = []
    for _ in range(limit):
        pc = cpu.registers[PC]
        if pc in stops:
            break
        if pc == 0xDE3F and pair is not None:
            # в начале поля 00 проверяются действительный указатель группы и средний индекс
            h, c = pair
            assert cpu.registers[3] == c and 256*cpu.registers[4] + cpu.registers[5] == 0xDF25 + 16*h
            pair = None
        if pc in capture:
            hits.append(pc)
        cpu.run()
    else:
        raise AssertionError(('step_limit', entry, pc))
    memory.cpu = None
    assert pair is None
    assert cpu.registers[SP] == (0xC000 if pc == RETURN else 0xBFFE)
    return pc, hits


def seed_pairs():
    # подбор воспроизводимых входов, байты результата получает сам процессор
    seeds = {}
    for first in (0x4A36, 0x4734, 0x4738, 0):
        for second in range(65536):
            result = indices(first, second, 0)
            h = result['h'] if result['hash_index'] else 3
            seeds.setdefault((h, result['c']), (first, second, 0))
        for control in range(1, 256):
            second = (first + 25173 * control) & 65535
            result = indices(first, second, control)
            h = result['h'] if result['hash_index'] else 3
            seeds.setdefault((h, result['c']), (first, second, control))
    assert set(seeds) == {(h, c) for h in range(5) for c in range(16)}
    return seeds


def check_gate(memory, threshold, counts):
    # стенд отдельно задаёт старший байт, класс и задержку перед двумя сравнениями
    # значения поля после записи создателем больше не подставляются
    profiles = [(0x5F, threshold-1, 0, 0, 'attack'), (0x5F, threshold, 0, 0, 'low'),
                (0x5E, 0xF0, 0, 0, 'high'), (0x5F, 0xF0, 9, 0, 'class'),
                (0x5F, 0xF0, 0, 1, 'delay')]
    profiles += [(0x5F, 0xF0, cls, 0, 'missile') for cls in range(9)]
    for entry, attack in ((0xF211, 0xF217), (0xF3E3, 0xF3EA)):
        for high, low, cls, delay, result in profiles:
            memory[0xA112], memory[0xA114] = cls, delay
            pc, hits = run(memory, entry, (attack, 0xF0F8, 0xF23C), hl=256*high+low,
                           capture=(0xF222, 0xF224, 0xF22A, 0xF232, 0xF239), limit=25)
            assert memory.events == [('read', entry+1, threshold)]
            assert pc == (attack if result == 'attack' else 0xF23C if result == 'missile' else 0xF0F8)
            assert (0xF222 in hits) == (low >= threshold)
            if pc == 0xF0F8:
                assert hits[-1] == {'low': 0xF224, 'high': 0xF22A, 'class': 0xF232, 'delay': 0xF239}[result]
            counts[result] += 1


def parameter_paths(banks):
    counts = Counter()
    witnesses = []
    values = set()
    for (h, c), (x, y, control) in sorted(seed_pairs().items()):
        memory = FieldMemory(banks, 0x11)
        put(memory, 0x9BC1, [x & 255, x >> 8, y & 255, y >> 8, control])
        _, hits = run(memory, 0xDE0A, capture=(0xDE10, 0xAC5D, 0xACA7), pair=(h, c))
        assert hits == [0xDE10, 0xAC5D, 0xACA7] and not memory.events and memory.o7ffd == 0x10
        value = 0x37 + c + (0x3C if h == 4 else 0)
        assert memory[0x9BB2] == memory[0x7DE4] == value < 0xF0
        values.add(value)
        witnesses.append([h, c, x, y, control, value])

        # у обоих создателей сохраняем тот же активированный операнд и проверяем точное место записи
        for start, stop, writer in ((0x7DD8, 0x7DE8, 0x7DE5), (0x7A51, 0x7A64, 0x7A61)):
            memory[FIELD] = 0xFE
            run(memory, start, (stop,))
            assert memory.events == [('write', writer, value)] and memory[FIELD] == value
            check_gate(memory, value, counts)
    assert values == set(range(0x37, 0x47)) | set(range(0x73, 0x83))
    assert counts == {'attack': 320, 'low': 320, 'high': 320, 'class': 320, 'delay': 320, 'missile': 2880}
    return dict(pairs=len(witnesses), writer_prefixes=2*len(witnesses), values=sorted(values),
                witness_columns=['H', 'C', 'X', 'Y', 'control', 'value'], witnesses=witnesses,
                gate_counts=dict(counts), gate_cases=sum(counts.values()), gate_entries=[0xF211, 0xF3E3],
                low_f0_reaches_window_for_all_pairs=True, writer_and_gate_entries_prepared_separately=True,
                attack_and_missile_calls_executed=False)


def debris_paths(banks):
    # три подготовленных режима, во всех случаях первый слот свободен и хранит заданный прежний байт
    groups = []
    for flags in (0, 2, 1):
        counts = Counter()
        for value in range(256):
            m = FieldMemory(banks, 0x10)
            for row in range(3):
                for col in range(3):
                    m[COEFFICIENTS[row][col]] = 127 if row == col else 0
            m[FIELD] = value

            def invoke(entry, expected):
                # контролируем само отсутствие обращений, включая запись прежнего значения
                _, hits = run(m, entry, capture=(0x61DE, 0xF85D, 0xF6AB, 0xF03D, 0xF7BC, 0xEA29, 0xF394, 0xF7BF))
                assert hits == expected and m.o7ffd == 0x10
                assert not m.events and m[FIELD] == value
                counts[f'{entry:04X}'] += 1

            invoke(0x617D, [0x61DE])
            assert (m[0xA10A], m[0xA10C], m[0xA112], m[0xA113]) == (4, 0, 0x14, 0xFA)
            assert m[0xA101] != 0x80 and m[0xA10B] == 0
            if flags == 1:
                # повторное задание внешнего запроса позволяет исчерпать запас без подмены самого запаса
                for step in range(1, 26):
                    m[0xA10C] = 1
                    invoke(0xF729, [0xF85D, 0xF6AB])
                    assert m[0xA113] == 250-10*step and m[0xA10C] == 0 and m[0xA10A] == 4
                m[0xA10C] = 1
                invoke(0xF729, [0xF7BC, 0xEA29, 0xF394, 0xF7BF])
            else:
                # нулевая ветвь сохраняет исходный байт, вторая проверяет установленный бит 1
                if flags:
                    m[0xA10C] = flags
                invoke(0xF729, [0xF85D, 0xF6AB])
                assert (m[0xA10A], m[0xA10C], m[0xA113]) == (4, 0, 0xFA)
                invoke(0x6172, [0xF03D])
            assert m[0xA100:0xA102] == [0, 0x80] and m[0xA118] == 0xFF
            # при первом поиске Record00 пропускается, при втором выделяется снова
            invoke(0x617D, [0x61DE])
            assert m[0xA101] == 0x80 and m[0xA118] == 0 and m[0xA141] != 0x80 and m[0xA152] == 0x14
            invoke(0x617D, [0x61DE])
            assert m[0xA101] != 0x80 and m[0xA112] == 0x14 and m[0xA10A] == 4
        groups.append(dict(link_flags=flags, repeated_external_requests=26 if flags == 1 else 0,
                           previous_values=256, calls=dict(counts), field_reads=0, field_writes=0,
                           release_entry=0xEA29 if flags == 1 else 0x6172))
    return dict(groups=groups, slot=0xA100, field=FIELD, class_code=0x14, state=4,
                prepared_unit_matrix=True, original_effect_threshold=10,
                inherited_byte_preserved_through_second_allocation=True, complete_frames=False)


def main():
    banks, source = prepare()
    parameters = parameter_paths(banks)
    debris = debris_paths(banks)
    report = dict(passed=True, source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  original=source, parameters=parameters, debris=debris,
                  all_object_classes_and_all_indirect_pointers_proved=False,
                  irq_executed=False, assembly_executed=False, native_execution=False)
    path = ROOT / 'Tools/Disasm/Reports/ActionParameterThresholdVerification.json'
    path.write_bytes((json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    print(json.dumps(dict(passed=True, pairs=parameters['pairs'], gate_cases=parameters['gate_cases'],
                          debris_cases=sum(group['previous_values'] for group in debris['groups']))))


if __name__ == '__main__':
    main()
