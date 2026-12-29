"""Переходы активного класса #12 и граница при наложении широких координат.

Документация: ../../../Docs/ActionObjectStateDispatch.md#переходы-класса-12
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckActionParameterActivation import RecordedBanks
from CheckMusic import PC, SP, Simulator, get_registers
from CheckScreenUpdate import PortTrace, put


ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'
TARGETS = {9: 0xF51E, 10: 0xF49C, 11: 0xF3F0}


def original():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    slots = {row['slot']: row for row in manifest['entries']}
    raw = {s: disk[row['offset']:row['offset']+row['allocated_length']] for s, row in slots.items()}
    # сверка каждой инструкции по смещению в исходном файле с учётом релокации
    flow = (REPORTS / 'ControlFlow.json').read_bytes()
    by_slot = {}
    ops = {}
    for group in json.loads(flow):
        for row in group['instructions']:
            slot, pos, pc = row['slot'], row['offset'], row['address']
            if slot not in (17, 19, 20, 21, 22, 23):
                continue
            data = bytes.fromhex(row['hex'])
            assert raw[slot][pos:pos+len(data)] == data
            by_slot[slot, pos] = (group['name'], pc)
            ops.setdefault(group['name'], {})[pc] = row['operation']
    assert sum(map(len, ops.values())) == 25702

    # поиск в каждом физическом файле, включая позиции за границами известных инструкций
    writes = {10: [], 18: []}
    for slot in (17, 19, 20, 21, 22, 23):
        data = raw[slot]
        for offset in range(len(data)-2):
            if data[offset] not in (0xDD, 0xFD) or data[offset+2] not in writes:
                continue
            op = data[offset+1]
            if op == 0xCB:
                if offset+3 == len(data) or data[offset+3] & 0xC0 == 0x40:
                    continue
            elif op not in (0x34, 0x35, 0x36, *range(0x70, 0x76), 0x77):
                continue
            region, pc = by_slot[slot, offset]
            assert ops[region][pc].startswith(('LD (IX+', 'LD (IY+'))
            writes[data[offset+2]].append((region, pc))
    assert Counter(name for name, _ in writes[10]) == {'Action': 49, 'Voxel': 1, 'Controls': 1}
    assert [r for r in writes[10] if r[0] != 'Action'] == [('Voxel', 0xEC61), ('Controls', 0xEC36)]
    assert writes[18] == [('Action', pc) for pc in
                          (0x6127, 0x61DE, 0x64A9, 0x65A8, 0x7915, 0x7A67, 0x7BDB, 0xE8FA, 0xF46E)]
    assert ops['Voxel'][0xEC61] == 'LD (IY+#0A),L' and ops['Action'][0x6CF7] == 'LD IY,#A783'
    assert ops['Controls'][0xEC36] == 'LD (IX+#0A),E' and ops['Controls'][0xEC1F] == 'LD IX,#ED19'

    assert ops['Controls'][0xDE1D] == 'LD (#688B),A'
    assert [ops['Controls'][pc] for pc in (0xDEA0, 0xDEA2, 0xDEA3, 0xDEA6, 0xDEA7, 0xDED9)] == [
        'AND #07', 'DEC A', 'JP P,#DEA7', 'XOR A', "EX AF,AF'", "EX AF,AF'"]
    assert [pc for pc, op in ops['Action'].items() if op.startswith('LD (IY+#0A)')] == [
        0x6113, 0x61E6, 0x6476, 0x6940, 0x78FC, 0xE8EE, 0xF462, 0xF566]

    # загрузка физических банков, верхние окна #C000 имеют разные источники
    banks = [bytearray(0x4000) for _ in range(8)]
    banks[5][0x2000:] = raw[17][:0x2000]
    banks[5][0x2000:0x3F8F] = raw[17][0x23D:0x21CC]
    banks[2][:], banks[0][:] = raw[17][0x2000:0x6000], raw[17][0x6000:]
    for slot, bank, pos in ((20, 3, 0), (21, 3, 0x2C00), (22, 1, 0), (23, 1, 0x1ADE), (24, 4, 0)):
        size = slots[slot]['length']
        banks[bank][pos:pos+size] = raw[slot][:size]
    assert all(len(bank) == 0x4000 for bank in banks)
    for state, target in TARGETS.items():
        start = 0x2F50 + 2*state
        assert int.from_bytes(banks[0][start:start+2], 'little') == target
    return banks, ops['Action'], dict(disk_sha256=manifest['sha256'], flow_sha256=sha256(flow).hexdigest(),
        checked_instructions=sum(map(len, ops.values())), indexed_state_and_class_writers=writes)


def state_edges(code):
    # проверка условий до JP (HL), при полном классе #12 сравнение эффекта не выполняется
    checks = {
        0x78FC: 'LD (IY+#0A),#09', 0x790F: 'LD (IY+#11),A', 0x7915: 'LD (IY+#12),#12',
        0xF75D: 'JP Z,#F843', 0xF760: 'BIT 1,A', 0xF762: 'JP NZ,#F7C6',
        0xF768: 'CP #12', 0xF76A: 'JR NZ,#F792', 0xF772: 'CALL #62CF', 0xF775: 'JP NC,#F843',
        0xF778: 'LD (IX+#0A),#0B', 0xF7C9: 'CP #12', 0xF7CB: 'JP Z,#F075',
        0xF075: 'LD (IX+#0A),#0A', 0xF079: 'JP #F843', 0xF847: 'LD A,(IX+#0A)',
        0xF84A: 'SLA A', 0xF84F: 'LD DE,#EF50', 0xF85D: 'JP (HL)',
        0xF55F: 'LD D,#12', 0xF561: 'CALL #E98D', 0xF564: 'JR Z,#F572',
        0xF4D6: 'JR NZ,#F4B9', 0xF4E2: 'CP #12', 0xF4E5: 'JR NZ,#F4B9', 0xF502: 'JR NC,#F572',
        0xF4D4: 'CP #11', 0xF4F0: 'POP IX', 0xF4F2: 'CALL #EA29', 0xF4F5: 'POP IX',
        0xF3FB: 'CALL #E9A1', 0xF3FE: 'JP Z,#F572', 0xE9AD: 'CP #80', 0xE9AF: 'JR NZ,#E9A8',
        0x624E: 'LD A,(IX+#0B)', 0x6251: 'CALL #E69E', 0x6254: 'LD A,(IY+#01)',
        0x62C7: 'LD (IX+#0A),#11', 0x68C9: 'LD IY,#9B27', 0x6940: 'LD (IY+#0A),L',
        0x6946: 'LD BC,#000C', 0x6949: 'ADD IY,BC', 0x691B: 'LD (IY+#07),H',
        0x68F3: 'LD (IY+#03),H', 0x68F0: 'LD (IY+#02),L',
        0xE65C: 'CALL #F394', 0xE67F: 'CALL #F03D', 0xF664: 'CALL #EA29', 0xEAE6: 'JP #F394',
        0xEA88: 'JP NZ,#EA84', 0xEAAC: 'LD (DE),A', 0xEACA: 'LD (DE),A'}
    for pc, op in checks.items():
        assert code[pc] == op, (pc, code[pc])
    # проверка единственного прямого входа раннего сближения и общей точки State02 и State05
    for address, expected in ((0x62B5, [0x6260]), (0x624B, [0xF201]), (0xF201, [0xF353])):
        assert [pc for pc, op in code.items()
                if re.fullmatch(rf'(CALL|JP|JR) (\w+,)?#{address:04X}', op)] == expected

    # полный перечень индексных записей трёх полей в непрерывном диапазоне трёх обработчиков
    inner = {pc: op for pc, op in code.items() if 0xF3F0 <= pc < 0xF57F
             and re.match(r'LD \(I[XY]\+#(0A|11|12)\),', op)}
    assert inner == {0xF40D: 'LD (IX+#0A),#09', 0xF45E: 'LD (IY+#11),#46',
        0xF462: 'LD (IY+#0A),#02', 0xF46E: 'LD (IY+#12),#03', 0xF495: 'LD (IX+#0A),#09',
        0xF504: 'LD (IX+#0A),#0B', 0xF566: 'LD (IY+#0A),#0B'}
    # консервативная оценка, пропускаем запись при отказе, разрешаем #F566 и для иной станции
    updates = {9: {9, 11}, 10: {10, 11}, 11: {9, 11}}
    transitions = {}
    for state in TARGETS:
        dispatched = {10 if flags & 2 else 11 if flags and count < 2 else state
                      for flags in range(256) for count in range(3)}
        exits = set().union(*(updates[t] for t in dispatched))
        assert exits <= set(TARGETS)
        transitions[state] = sorted(exits)
    return dict(handlers=TARGETS, direct_handler_stores=inner, possible_owner_exits=transitions,
                normal_aligned_record_and_unmodified_dispatch_required=True)


class Observed(RecordedBanks):
    """Физические чтения и записи трёх полей Record00 только во время исполнения CPU."""

    def __init__(self, banks):
        super().__init__(banks=[bank.copy() for bank in banks], out7ffd=16)
        self.cpu = None
        self.events = []

    def record(self, address, op, value):
        if self.cpu is None or not isinstance(address, int):
            return
        if address >= 0xC000 and self.o7ffd & 7 == 2:
            address -= 0x4000
        if address in (0xA10A, 0xA111, 0xA112):
            self.events.append((self.cpu.registers[PC], op, address, value))

    def __getitem__(self, address):
        value = super().__getitem__(address)
        self.record(address, 'read', value)
        return value

    def __setitem__(self, address, value):
        self.record(address, 'write', value)
        super().__setitem__(address, value)


def invoke(m, start, stop=0x3FFF):
    put(m, 0xBFFE, [0xFF, 0x3F])
    cpu = Simulator(m)
    cpu.set_tracer(PortTrace(cpu))
    cpu.registers[:] = get_registers(dict(PC=start, SP=0xBFFE), None, False)
    m.events.clear()
    m.cpu = cpu
    selected = []
    for _ in range(30000):
        pc = cpu.registers[PC]
        if pc == stop:
            break
        if pc == 0xF85D:
            selected.append(256*cpu.registers[6]+cpu.registers[7])
        cpu.run()
    else:
        raise AssertionError(('stop', start, pc))
    m.cpu = None
    assert m.o7ffd == 16
    if stop == 0x3FFF:
        assert cpu.registers[SP] == 0xC000
    return selected, cpu.registers


def create_station(banks):
    # исходный пул не меняется, подготовлены координаты, зерно и режим до вызова SpawnAlternate
    m = Observed(banks)
    put(m, 0x9B78, [0]*9)
    put(m, 0x9BC1, [0]*5)
    m[0x9B82] = m[0x9B83] = m[0x9BCD] = 0
    invoke(m, 0x7859)
    assert [(pc, a, v) for pc, op, a, v in m.events if op == 'write'] == [
        (0x78FC, 0xA10A, 9), (0x790F, 0xA111, 0), (0x7915, 0xA112, 18)]
    assert m[0xA101] != 128 and m[0xA141] == 128
    return [b.copy() for b in m.banks]


def check_owner(banks):
    counts = Counter()
    for state, initial_flags in ((9, 0), (10, 2), (11, 1)):
        # начальное состояние следующего обхода формирует сам предыдущий вызов
        first = Observed(banks)
        first[0xA10C] = initial_flags
        invoke(first, 0xF729)
        assert first[0xA10A] == state and not any(a == 0xA111 for _, _, a, _ in first.events)
        for flags in range(256):
            m = Observed(first.banks)
            m[0xA10C] = flags
            selected, _ = invoke(m, 0xF729)
            entry = 10 if flags & 2 else 11 if flags else state
            assert selected == [TARGETS[entry]] and m[0xA10A] in TARGETS
            assert m[0xA112] == 0x12 and m[0xA101] != 0x80
            assert not any(a == 0xA111 for _, _, a, _ in m.events)
            counts[f'{state:02X}/{entry:02X}/{m[0xA10A]:02X}'] += 1
    return dict(cases=sum(counts.values()), prepared_flags_per_state=256,
                initial_handler_final=counts, owner_byte11_accesses=0, full_UpdateObjects=True)


def check_wide_overlap(banks):
    # вычисление всех пересечений трёх полей 25 слотов с широким массивом
    first_counts = {}
    for field in (10, 17, 18):
        positions = [divmod(0xA100+64*i+field-0x9B27, 12) for i in range(25)]
        assert all(0 <= n < 255 for n, _ in positions)
        if field in (10, 18):
            assert {offset for n, offset in positions} == {3, 7, 11}
        first_counts[field] = min(n+1 for n, _ in positions)
    assert first_counts == {10: 126, 17: 127, 18: 127}
    results = []
    for count in (*range(7), 125, 126, 127, 128):
        m = Observed(banks)
        # отдельное воспроизведение граничных счётчиков, шаги после деления равны -1, +1, -1
        m[0x688B] = count
        for address, word in ((0xE5B3, 0xFFFC), (0xE5D2, 0), (0xE5ED, 0xFFFC)):
            put(m, address, [word & 255, word >> 8])
        invoke(m, 0x688A)
        writes = [(pc, a, v) for pc, op, a, v in m.events if op == 'write']
        expected = [(0x691B, 0xA10A, 8)] if count >= 126 else []
        if count >= 127:
            expected += [(0x68F0, 0xA111, 0), (0x68F3, 0xA112, 0x12)]
        assert writes == expected
        row = dict(count=count, stores=writes)
        if count == 128:
            # проверка без подмены состояния и кода объекта между двумя вызовами
            assert m[0xA101] != 128 and m[0xA10C] == 0 and m[0xA10F] == 1 and m[0xA112] == 18
            selected, r = invoke(m, 0xF729, stop=0xF5A2)
            assert selected == [0xF57F] and 256*r[10]+r[11] == 0xA140 and m[0xA141] == 128
            assert m[0xA101] != 128 and (0xF59F, 'read', 0xA111, 0) in m.events
            row['prepared_counter_example'] = dict(handler=0xF57F, target=0xA140,
                read_pc=0xF59F, read_value=0, stopped_before=0xF5A2, target_inactive=True)
        results.append(row)
    return dict(first_write_counts=first_counts, prepared_counts_and_motion_words=True,
                calls=results, production_of_counter_128_and_matching_steps_not_proven=True)


def main():
    banks, code, source = original()
    edges = state_edges(code)
    station = create_station(banks)
    checks = check_owner(station)
    overlap = check_wide_overlap(station)
    result = dict(passed=True, source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        source=source, local_rules=edges, station_checks=checks, wide_overlap=overlap,
        global_closure_proven=False, arbitrary_memory_aliases_exhausted=False,
        irq_executed=False, native_execution=False, assembly_executed=False)
    target = REPORTS / 'Class12StateClosureVerification.json'
    target.write_bytes((json.dumps(result, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    print(json.dumps(dict(passed=True, owner_calls=checks['cases'], wide_profiles=len(overlap['calls']))))


if __name__ == '__main__':
    main()
