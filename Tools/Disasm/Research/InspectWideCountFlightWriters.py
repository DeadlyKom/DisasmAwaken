"""Счётчик полётных векторов от загрузчика до записей координат.

Документация: ../../../Docs/ActionWideMotionPrefix.md#перенос-ядра-и-границы-записей-в-счётчик
"""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckActionParameterActivation import RecordedBanks
from CheckMusic import Simulator, PC, SP, get_registers
from CheckScreenUpdate import PortTrace
from CheckWideVectorCountDomain import PATHS, validate
from InspectActionIndexedStoreInventory import destination
from InspectInterfaceFlagAccessors import memory_store_kind
from InspectSavedUnknownLiteralAliases import classify_flight_writes
from StationLegacyReturnPublication import inspect_delta

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'
COUNT = 0x688B
# Для совпадения в верхнем окне дополнительно нужен банк 5.
WATCHED = {COUNT, COUNT + 0x8000}


def machine(banks, registers, page=0x10):
    mem = RecordedBanks(banks=banks, out7ffd=page)
    cpu = Simulator(mem)
    cpu.registers[:] = get_registers(registers, None, False)
    trace = PortTrace(cpu)
    cpu.set_tracer(trace)
    mem.writes = []
    mem.recording = True
    return cpu, mem, trace


def relocate(payload, code):
    """Исполняет конец RelocateBootstrap и первый LDIR InitializeFlight в одной RAM."""
    banks = [bytearray(0x4000) for _ in range(8)]
    banks[5][0x2000:] = payload[:0x2000]
    banks[2][:] = payload[0x2000:0x6000]
    banks[0][:] = payload[0x6000:]
    cpu, mem, trace = machine(banks, {'PC': 0x6036, 'SP': 0xBFFE})
    stores = []
    for _ in range(9000):
        pc = cpu.registers[PC]
        if pc == 0x420C:
            break
        row = code['ActionBoot', pc]
        raw = bytes.fromhex(row['hex'])
        assert bytes(mem[pc:pc+len(raw)]) == raw
        pos = len(mem.writes)
        cpu.run()
        for bank, offset, value in mem.writes[pos:]:
            if bank == 5 and offset == COUNT - 0x4000:
                stores.append((pc, value))
    else:
        raise AssertionError('Нет выхода после переноса ядра')
    assert not trace.writes and cpu.registers[SP] == 0xBFFE
    assert bytes(mem[0x4200:0x43FA]) == payload[0x43:0x23D]
    assert bytes(mem[0xBFFE:0xC000]) == bytes.fromhex('3D62')
    assert bytes(mem[0x6000:0x7F8F]) == payload[0x23D:0x21CC]
    source = 0x23D + COUNT - 0x6000
    assert source == code['Action', COUNT-1]['offset'] + 1 == 0xAC8
    assert stores == [(0x420A, 0)] and payload[source] == 0 and mem[COUNT] == 0
    return banks, dict(start=0x6036, stop_before=0x420C, slot=17, slot_offset=source,
                       source_address=0x6000+source, bytes_copied=[0x1FA, 0x1F8F],
                       initial_byte_before_relocation=payload[COUNT-0x6000], counter_stores=stores)


def gauges(banks, code):
    """Исполняет исходный LD HL, вызов обёртки, два переключения банков и все записи шкалы."""
    calls = {0x6654: 0x49A1, 0x6667: 0x49E1, 0x6675: 0x5121,
             0x6686: 0x5181, 0x6697: 0x51C1, 0x66CE: 0x49B9}
    targets = {0x6639, 0xE8FD, *calls}
    edges = set()
    for key, row in code.items():
        edge = re.fullmatch(r'(?:CALL|JP|JR|DJNZ) (?:[A-Z]+,)?#([0-9A-F]{4})', row['operation'])
        if edge and int(edge[1], 16) in targets:
            edges.add((*key, int(edge[1], 16)))
    assert edges == {('Action', p, 0x6639) for p in calls} | {('Action', 0x6640, 0xE8FD)}
    actual = defaultdict(set)
    widths = Counter()
    for pc, start in calls.items():
        assert code['Action', pc-3]['operation'] == f'LD HL,#{start:04X}'
        for value in range(256):
            cpu, mem, trace = machine([bytearray(bank) for bank in banks],
                                      {'PC': pc-3, 'SP': 0xBFFE, 'AF': value*256})
            for _ in range(500):
                site = cpu.registers[PC]
                if site == pc+3:
                    break
                before = len(mem.writes)
                cpu.run()
                for bank, offset, _ in mem.writes[before:]:
                    if bank == 2:
                        assert 0x3FF8 <= offset < 0x3FFE
                    else:
                        assert bank == 5 and mem.o7ffd == 0x11
                        actual[site].add(0x4000 + offset)
            else:
                raise AssertionError((pc, value))
            assert cpu.registers[SP] == 0xBFFE and trace.writes == [(0x7FFD, 0x11), (0x7FFD, 0x10)]
            # Число столбцов считается отдельно от адресов, включая оборачивание округлённого значения.
            v = (value+1) & 255 if value % 8 == 7 else value
            solid, tail = divmod(v, 8)
            used = solid % 8 + int(bool(tail))
            width = used + max(6 - used % 8, 0)
            expected = [start + 256*y + x for x in range(width) for y in range(6)]
            sequence = [offset+0x4000 for bank, offset, _ in mem.writes if bank == 5]
            assert sequence == expected and not WATCHED.intersection(sequence)
            widths[width] += 1
    locations = set.union(*actual.values())
    assert len(actual) == 18 and sum(widths.values()) == 1536
    return dict(calls=calls, cases_by_column_count=dict(widths), distinct_screen_bytes=len(locations),
                screen_min=min(locations), screen_max=max(locations), store_PCs=sorted(actual),
                original_LD_HL_and_both_OUT_executed=True, arbitrary_computed_entries_excluded=False)

def indexed_profile(code, owners, patches):
    """Области адресов при сохранных базах полётных структур. Не доказывает достижимость всех баз."""
    action = {pc: r['operation'] for (phase, pc), r in code.items() if phase == 'Action'}
    assert [action[pc] for pc in (0xE6A7, 0xE6A9, 0xE6AB, 0xE6AD, 0xE6AF, 0xE6B1, 0xE6B3, 0xE6B4)] == [
        'LD L,#00', 'SRL A', 'RR L', 'SRL A', 'RR L', 'ADD A,#A1', 'LD H,A', 'RET']
    records = range(0xA100, 0xE100, 64)
    assert len(records) == 256 and records[-1] == 0xE0C0
    for n, address in enumerate(records):
        assert address == (((n >> 2)+0xA1) << 8) | ((n & 3) << 6)
    # Проверка входов и шагов специальных таблиц, которым нельзя приписывать формат FActionRecord.
    roots = {
        'ActionBoot': {0x4355: 'LD IX,#9300', 0x438A: 'INC IXL', 0x438C: 'JR NZ,#435C'},
        'Action': {0x6CF7: 'LD IY,#A783', 0x6D48: 'LD IX,#A783', 0x6D4C: 'LD DE,#0012',
                   0x6D4F: 'ADD IX,DE', 0x6D55: 'RET M', 0xE41E: 'LD IXH,#8F',
                   0x68C9: 'LD IY,#9B27', 0x6946: 'LD BC,#000C', 0x6949: 'ADD IY,BC',
                   0x694B: "EX AF,AF'", 0x694C: 'DEC A', 0x694D: 'JP NZ,#68CD'},
        'Voxel': {0xEC33: 'LD BC,#0012', 0xEC36: 'ADD IY,BC', 0xEC3C: 'RET M'},
        'Controls': {0xDDAF: 'LD IY,#A0C0', 0xDDB3: 'LD DE,#0040', 0xDDB6: 'ADD IY,DE',
                     0xDDD2: 'LD IX,#A783', 0xDDD6: 'LD DE,#0012', 0xDDD9: 'ADD IX,DE',
                     0xDDDF: 'JP M,#DDE8', 0xDE39: 'LD IX,#9BA4', 0xDE3D: 'LD A,#0F',
                     0xDE6D: 'INC IX', 0xEC1F: 'LD IX,#ED19', 0xEC23: 'LD BC,#0014',
                     0xEC2C: 'LD A,#1E', 0xEC2E: 'ADD IX,BC', 0xEC53: 'JR NZ,#EC2E'}}
    for phase, sites in roots.items():
        for pc, op in sites.items():
            assert code[phase, pc]['operation'] == op, (phase, pc)
    pools = dict(record=records, effect=range(0xA795, 0xA825, 18),
                 wide=range(0x9B27, 0x9B27+255*12, 12), queue=range(0x8F00, 0x9000),
                 exponential=range(0x9300, 0x9400), coefficients=range(0x9BA4, 0x9BB3),
                 scroll=range(0xED2D, 0xED2D+30*20, 20), reset=range(0, 65536, 64))
    families = dict(BuildExponentialTable='exponential', InitializeTextWindow='scroll',
                    BuildParameterTables='coefficients', UpdateVisualEffects='effect',
                    AllocateEffect='effect', InsertRenderQueue='queue', UpdateBodyMotion='wide')
    groups = defaultdict(list)
    equal_residue = []
    positions = defaultdict(set)
    changed = {(m['target_slot'], m['target_offset']+i) for m in patches for i in range(m['size'])}
    for (phase, pc), row in code.items():
        index = destination(bytes.fromhex(row['hex']))
        if index is None:
            continue
        register, displacement, pos = index
        assert not any((row['slot'], row['offset']+i) in changed for i in range(pos+1))
        name, = [Path(s['path']).stem for s in owners[row['slot']]
                 if s['offset'] <= row['offset'] < s['offset'] + s['length']]
        if name == 'ResetFlightContext':
            family = 'effect' if pc == 0xDDE2 else 'reset'
        elif name in families:
            family = families[name]
        else:
            assert phase == 'Action' and 0 <= displacement <= 0x26
            family = 'record'
        effective = {(base+displacement) & 65535 for base in pools[family]}
        assert not effective.intersection(WATCHED), (phase, pc, name)
        if family == 'record' and displacement % 64 == COUNT % 64:
            assert displacement == 11
            equal_residue.append(pc)
        groups[family].append((phase, pc, register, displacement))
        positions[family].update(effective)
    assert positions['wide'] == set(range(0x9B27, 0x9B27 + 12*255))
    assert len(equal_residue) == 28 and sum(map(len, groups.values())) == 404
    assert len(groups['record']) == 351
    return dict(sites_by_base={k: len(v) for k, v in groups.items()},
                record_counter_residue_matches=sorted(equal_residue),
                bases_required_for_record_offset_11=sorted(target-11 for target in WATCHED),
                record_code_domain=[0, 255], assumed_record_base_bounds=[records[0], records[-1]],
                all_255_wide_iterations_checked_without_count_assumption=True,
                preserves_terminal_state_at_A82C_required=True, IXH_8F_required_for_queue=True,
                incoming_base_proved_for_every_path=False)


def original_writes(flow, code, disk, entries, functions, patches):
    direct = []
    scanned = absolute = 0
    for group in flow:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            p = entries[row['slot']]['offset'] + row['offset']
            assert raw and disk[p:p+len(raw)] == raw
            scanned += 1
            if memory_store_kind(raw) != 'absolute_data':
                continue
            absolute += 1
            address = int.from_bytes(raw[-2:], 'little')
            width = 1 if raw[-3] == 0x32 else 2
            if WATCHED.intersection((address+i) & 65535 for i in range(width)):
                direct.append((group['name'], row['address'], address, width))
    assert (scanned, absolute) == (50959, 2514)
    assert direct == [('Controls', 0xDE1D, COUNT, 1)]
    registered = [(m['region'], m['writer'], m['target_bank'], m['target_offset'])
                  for m in patches if m['target_region'] == 'Action' and m['target'] <= COUNT < m['target']+m['size']]
    assert registered == [('Controls', 0xDE1D, 5, 0xAC8)]
    bodies = []
    for path in PATHS:
        f, = [f for f in functions if f['path'] == path]
        rows = [row for (module, _), row in code.items() if module == f['region'] and row['slot'] == f['slot']
                and f['offset'] <= row['offset'] < f['end_offset']]
        cursor = f['offset']
        for row in rows:
            assert row['offset'] == cursor
            cursor += len(bytes.fromhex(row['hex']))
        assert cursor == f['end_offset']
        bodies.append(rows)
    assert code['Controls', 0xDE1A]['operation'] == 'CALL #DE9A' and bodies[0][0]['address'] == 0xDE9A
    assert code['Controls', 0xDE1D]['operation'] == 'LD (#688B),A'
    values = validate(bodies[0], bodies[1:])
    assert values == list(range(7))
    return dict(instructions=scanned, original_absolute_stores=absolute, direct=direct, values=values)

def apply_count(banks):
    """Два отдельных входа Z80 с общей RAM. Счётчик во втором входе берётся только из первого."""
    counts = Counter()
    steps = ((0, 0, 0), (-32768, 32767, -1), (3, 4, -5), (0x7000, -0x7000, 1234))
    declared = bytes(banks[2][0x1BC1:0x1BC6])
    assert declared == bytes.fromhex('384BF44A00')
    writes = 0
    for low in range(256):
        key = bytes([low]) + declared[1:]
        count = max(((key[0] ^ key[1] ^ key[2] ^ key[3]) & 7) - 1, 0)
        for velocity in steps:
            ram = [bytearray(b) for b in banks]
            ram[2][0x1BC1:0x1BC6] = key
            cpu, mem, _ = machine(ram, {'PC': 0xDE10, 'SP': 0xBFFE}, page=0x11)
            for _ in range(250):
                if cpu.registers[PC] == 0xDE20:
                    break
                cpu.run()
            else:
                raise AssertionError(('построитель', low))
            assert cpu.registers[SP] == 0xBFFE
            assert [(i, v) for b, i, v in mem.writes if b == 5] == [(0x288B, count)]
            # Стенд сменяет банк, задаёт скорость и внешний возврат. Операнд #688B сохраняется.
            for addr, v in zip((0xE5B3, 0xE5D2, 0xE5ED), velocity):
                ram[0][addr-0xC000:addr-0xC000+2] = v.to_bytes(2, 'little', signed=True)
            ram[2][0x3FFE:0x4000] = bytes.fromhex('FF3F')
            cpu, mem, _ = machine(ram, {'PC': 0x688A, 'SP': 0xBFFE})
            assert mem[COUNT] == count
            expected = bytearray(ram[2])
            for p in range(0x1B27, 0x1B27 + count*12, 4):
                current = int.from_bytes(expected[p:p+4], 'little')
                step = velocity[((p-0x1B27)//4) % 3] // 4 or 1
                expected[p:p+4] = ((current-step) & 0xFFFFFFFF).to_bytes(4, 'little')
            stop = 0x6950 if count else 0x3FFF
            for _ in range(650):
                if cpu.registers[PC] == stop:
                    break
                cpu.run()
            else:
                raise AssertionError(('список', low, count))
            assert cpu.registers[SP] == (0xBFFE if count else 0xC000)
            assert mem[COUNT] == count and ram[2][:0x3FFC] == expected[:0x3FFC]
            targets = [i+0x8000 for b, i, v in mem.writes if b == 2 and i < 0x3FFC]
            assert targets == list(range(0x9B27, 0x9B27 + 12*count))
            assert not any(b == 5 and i == 0x288B for b, i, v in mem.writes)
            writes += len(targets)
            counts[count] += 1
    assert counts == {0: 256, **{i: 128 for i in range(1, 7)}} and writes == 32256
    threshold = {f'{a:04X}': (a-0x9B27)//12+1 for a in (0x9C41, 0x9C46, 0x9C47, 0xA127)}
    assert list(threshold.values()) == [24, 24, 25, 129]
    return dict(cases_by_count=dict(counts), total_vector_byte_writes=writes, maximum_address=0x9B6E,
                model_velocities=steps, varied_key_byte=0x9BC1, first_counts_including_address=threshold,
                model_switches_page_and_supplies_second_entry=True, intervening_gameplay_executed=False)


def inspect():
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {e['slot']: e for e in manifest['entries']}

    def payload(slot):
        entry = entries[slot]
        data = disk[entry['offset']:entry['offset']+entry['length']]
        assert sha256(data).hexdigest() == entry['payload_sha256']
        return data

    hashes = {}
    def load(name):
        raw = (REPORTS/(name+'.json')).read_bytes()
        hashes[name] = sha256(raw).hexdigest()
        return json.loads(raw)

    flow = load('ControlFlow')
    publication = inspect_delta()
    assert publication['control_flow_sha256'] == hashes['ControlFlow']
    domains, dependencies, code = classify_flight_writes(REPORTS, publication, flow, WATCHED)
    patches = load('ModifiedCode')
    direct = original_writes(flow, code, disk, entries, load('Functions'), patches)
    owners = defaultdict(list)
    for region in load('SourceMap'):
        owners[region['slot']].append(region)
    indexed = indexed_profile(code, owners, patches)
    kinds = Counter(memory_store_kind(bytes.fromhex(row['hex'])) for row in code.values())
    del kinds[None]
    assert kinds == dict(implicit_stack=1933, stack_exchange=3, absolute_data=1156,
                         indirect_data=1107, block_data=68)
    assert sum(indexed['sites_by_base'].values()) + domains['indirect_data']['total'] == kinds['indirect_data']
    action = payload(17)
    assert action[0x482C] == 0xFF and action[0x4740:0x4742] == bytes.fromhex('8080')
    banks, boot = relocate(action, code)
    control = payload(23)
    origin = entries[23]['parameter']
    assert origin == 0xE8FD - code['Controls', 0xE8FD]['offset']
    banks[1][origin-0xC000:origin-0xC000+len(control)] = control
    assert len(banks[1]) == 0x4000
    gauge = gauges(banks, code)
    motion = apply_count(banks)
    indirect, blocks = domains['indirect_data'], domains['block_data']
    assert {(x['phase'], x['PC']) for x in indirect['candidates']} == (
        {('Controls', pc) for pc in gauge['store_PCs']} | {('Action', 0x6369)})
    assert {(x['phase'], x['PC']) for x in indirect['no_domain']} == {('Action', 0xD1C0), ('ThreeD', 0xD1C0)}
    assert [(x['phase'], x['PC']) for x in blocks['candidates']] == [('ActionBoot', 0x420A)]
    assert len(blocks['no_domain']) == 6 and all(
        x['source'] == 'Source/Controls/RunTemporaryModule.asm' for x in blocks['no_domain'])
    assert [code['Action', pc]['operation'] for pc in (0x635B, 0x6361, 0x6364, 0x6365, 0x6367, 0x6369)] == [
        'LD HL,#0000', 'LD BC,#000C', 'ADD HL,BC', 'SET 0,(HL)', 'DEC HL', 'LD (HL),#1A']
    assert not WATCHED.intersection(0xA100 + i*64 + d for i in range(25) for d in (11, 12))
    result = dict(passed=True, original_disk_sha256=manifest['sha256'], input_sha256={**hashes, **dependencies},
                  source_sha256={n: sha256((Path(__file__).parent/n).read_bytes()).hexdigest()
                                 for n in (Path(__file__).name, 'InspectSavedUnknownLiteralAliases.py',
                                           'CheckWideVectorCountDomain.py', 'InspectActionIndexedStoreInventory.py',
                                           'InspectInterfaceFlagAccessors.py')},
                  physical_bank=5, counter=COUNT, numeric_upper_window_if_page_5=0xE88B,
                  sites_by_kind=dict(kinds), direct=direct, relocation=boot, indexed=indexed,
                  before_call_site_restrictions=domains, gauges=gauge, pending_record_required_slots=[0, 24],
                  count_to_motion=motion,
                  stack=dict(unbounded=True, dangerous_SP_before_PUSH_or_taken_CALL=[0x688C, 0x688D, 0xE88C, 0xE88D],
                             dangerous_SP_before_EX_SP=[0x688A, 0x688B, 0xE88A, 0xE88B]),
                  limitations=['Сохранность баз, префиксов, маркеров и стековых рамок требуется отдельно.',
                               'Два входа #D1C0 и шесть LDIR временного модуля оставлены вне обычных входов.',
                               'Подмена opcode, старый загрузчик, вычисляемые входы и IRQ не исключены.'],
                  global_domain_proved=False, CPU_execution=True, IRQ_execution=False,
                  native_execution=False, assembly_executed=False)
    (REPORTS/'WideCountFlightWritersInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print('Проверены два переноса, 1536 входов шкалы, 1024 пары входов построителя и движения, 404 индексные записи.')


if __name__ == '__main__':
    inspect()
