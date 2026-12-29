"""Первое обращение к полю +#11 после двух путей создания записи ACTION.

Документация: ../../../Docs/ActionObjectRecords.md#первое-чтение-по-классам
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from ActionRandomStreamLayout import STREAMS
from CheckActionParameterActivation import flat_action
from CheckEffects import memory_image, signed
from CheckFinishSpawnUfoParameter import FIELD, PARAMETER, WitnessMemory
from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers
from CheckScreenUpdate import PortTrace, put
from ReferenceActionFoldedRandom import step
from skoolkit.simutils import A, H, L, IXh, IXl, R


REPORTS = ROOT / 'Tools/Disasm/Reports'
FINISH = 0x7DD4
ALTERNATE = 0x79A8
RETURN = 0x3FFF
STACK = 0xBFFE
BOOT_R = 0x9E

# вход, заданный либо ожидаемый класс, R на входе, класс соседа, число вызовов потока 0,
# ожидаемый индекс связи и байт A перед сравнением (None означает обход сравнения).
PROFILES = (
    (FINISH,    0, 0x80, 3, 106, 26,  22),
    (FINISH,    1, 0x80, 3,  89, 26, 128),
    (FINISH,    2, 0x80, 6, 106,  1,  22),
    (FINISH,    3, 0x80, 5, 106,  1,  22),
    (FINISH,    4, 0x80, 5, 106,  1,  22),
    (FINISH,    5, 0x80, 3,  89, 26, 128),
    (FINISH,    6, 0x80, 3, 106, 26,  54),
    (FINISH,    7, 0x80, 3, 106,  1,  22),
    (FINISH,    8, 0x80, 3,  89, 26, None),
    (ALTERNATE, 6, 0x80, 3, 106,  0,  54),
    (ALTERNATE, 0, 0x81, 3, 106,  1,  22),
)


def disk_image():
    directory = ROOT / 'Tools/Disasm/Disk'
    manifest = json.loads((directory / 'Manifest.json').read_bytes())
    disk = (directory / 'original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}

    def payload(slot):
        row = entries[slot]
        return disk[row['offset']:row['offset'] + row['length']]

    # сверка двух переносов ACTION с физическими смещениями исходного файла
    action = payload(17)
    flat = flat_action()
    flat[0x4200:0x43FA] = action[0x43:0x23D]
    assert bytes(flat[0x4306:0x4355]) == action[0x149:0x198]
    assert bytes(flat[0x6000:0x7F8F]) == action[0x23D:0x21CC]
    assert bytes(flat[0x7F8F:]) == action[0x1F8F:]
    # проверка обеих записей, смены класса, отсечения класса 8 и чтения порога
    for address, hex_bytes in (
        (0x7DE3, 'F6 20 DD 77 11'), (0x7A5D, '3A E4 7D B5 DD 77 11'),
        (0x65A8, 'DD 36 12 00'), (0x79C9, '32 6A 7A'),
        (0xF179, 'DD 7E 12 FE 08 CA BD F6'), (0xF211, '7D DD BE 11 30 0B'),
    ):
        raw = bytes.fromhex(hex_bytes)
        assert bytes(flat[address:address + len(raw)]) == raw
    banks = [bytearray(0x4000) for _ in range(8)]
    for bank, address in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        banks[bank][:] = bytes(flat[address:address + 0x4000])
    # восстановление отдельных страниц VOXAL и объектов без подмены кода обработчиков
    banks[3][:] = bytes(memory_image()[0xC000:])
    for slot, offset in ((20, 0), (21, 0x2C00)):
        assert banks[3][offset:offset + len(payload(slot))] == payload(slot)
    banks[4][:len(payload(24))] = payload(24)
    return manifest['sha256'], flat, banks


def stream_phases(flat, banks):
    # исполнение исходной инициализации, R задаётся до первой команды #4306
    flat[STACK:STACK + 2] = RETURN.to_bytes(2, 'little')
    cpu = Simulator(flat)
    reg = cpu.registers
    reg[:] = get_registers(dict(PC=0x4306, SP=STACK, R=BOOT_R), None, False)
    warm = 0
    for _ in range(1200):
        if reg[PC] == RETURN:
            break
        if reg[PC] == 0x430E:
            assert reg[A] == 0xA2
        if reg[PC] == 0x4317:
            warm += 1
        cpu.run()
    assert reg[PC] == RETURN and reg[SP] == STACK + 2 and warm == 3
    # сверка всех потоков с независимой проверкой полного диапазона R
    states = [int.from_bytes(flat[p:p + 3], 'little') for _, _, p in STREAMS]
    profiles = json.loads((REPORTS / 'ActionBootRandomCycleSeedsVerification.json').read_bytes())
    boot = next(row for row in profiles['profiles'] if row['initial_R'] == BOOT_R)
    assert boot['states'] == states and boot['sampled_R'] == 0xA2 and boot['warm_calls'] == warm
    banks[0][0x2BDB:0x2C08] = bytes(flat[0xEBDB:0xEC08])

    # независимое продвижение трёх потоков до выбранных фаз по исходному Z80
    phases = {}
    for index, draws in ((0, (89, 106)), (4, (897,)), (10, (0, 2))):
        _, entry, address = STREAMS[index]
        state = states[index]
        for count in range(max(draws) + 1):
            assert int.from_bytes(flat[address:address + 3], 'little') == state
            if count in draws:
                phases[index, count] = state
            if count == max(draws):
                break
            # числовая формула независимо предсказывает слово и третий байт состояния
            result = step(state & 0xFFFF, state >> 16)
            state = result['word'] | (result['fold'] << 16)
            reg[SP] = STACK
            cpu.run(start=entry, stop=RETURN)
            assert reg[SP] == STACK + 2 and reg[H] * 256 + reg[L] == result['word']
    return boot, phases


def prepare(banks, phases, profile, value):
    entry, cls, start_r, target, draws, _, _ = profile
    memory = WitnessMemory([bank.copy() for bank in banks])
    # подготовка двух слотов, остальные 23 свободных слота и маркер остаются дисковыми
    put(memory, 0xA100, bytes(128))
    assert all(memory[p + 1] == 0x80 for p in range(0xA180, 0xA740, 64))
    assert memory[0xA740] == memory[0xA741] == 0x80
    memory[FIELD], memory[0xA152] = 0xA5, target
    memory[PARAMETER] = value
    put(memory, STACK, RETURN.to_bytes(2, 'little'))
    put(memory, 0xEBDE, phases[0, draws].to_bytes(3, 'little'))
    if entry == FINISH:
        # первая пара модели и смещения берётся из таблицы соответствующего класса
        table = 0x7AC6 + 2 * cls
        pair = memory[table] + 256 * memory[table + 1]
        memory[0xA106], memory[0xA10F] = memory[pair], memory[pair + 1]
        memory[0xA112], memory[0xA10A] = cls, 1
    else:
        # свободный Record00, класс и модель выбирает сам SpawnAlternate
        memory[0xA101] = 0x80
        put(memory, 0xEBE7, phases[10, 2].to_bytes(3, 'little'))
        state = phases[4, 897]
        put(memory, 0xEBFF, state.to_bytes(3, 'little'))
        # сосед получает ожидаемые координаты нового объекта, деление знаковое
        for offset in (4, 2, 0):
            next_state = step(state & 0xFFFF, state >> 16)
            state = next_state['word'] | (next_state['fold'] << 16)
            component = signed(next_state['word']) // 2
            put(memory, 0xA140 + offset, component.to_bytes(2, 'little', signed=True))
    cpu = Simulator(memory)
    cpu.registers[:] = get_registers(dict(PC=entry, SP=STACK, IX=0xA100, AF=0xFF00, DE=3), None, False)
    cpu.registers[R] = start_r
    cpu.set_tracer(PortTrace(cpu))
    memory.cpu = cpu
    return cpu, memory


def observe(cpu, memory, profile, value):
    entry, cls, _, _, _, linked, compared = profile
    writer = 0x7DE5 if entry == FINISH else 0x7A61
    effective = 0 if cls == 1 else cls
    reg = cpu.registers
    # проверка фактического писателя и перехода класса 1 в 0 внутри создания
    visits = set()
    for _ in range(2000):
        if reg[PC] == RETURN:
            break
        visits.add(reg[PC])
        cpu.run()
    assert reg[PC] == RETURN and reg[SP] == STACK + 2 and memory.o7ffd == 16
    assert (0x65A8 in visits) == (cls == 1)
    assert (0x79C9 in visits) == (entry == ALTERNATE)
    assert (memory[0xA112], memory[0xA10A], memory[0xA10B]) == (effective, 2, linked)
    assert memory.events == [('write', writer, value)]

    # новый внешний вызов без правок RAM, до окончания первого хода Record00
    reg[SP], reg[PC] = STACK, 0xF729
    route = []
    for _ in range(16000):
        pc = reg[PC]
        if pc == 0xF735 and reg[IXh] * 256 + reg[IXl] == 0xA100:
            break
        if pc in (0xF138, 0xF17E, 0x62C7, 0xF212, 0xF217, 0xF222, 0xF6BD, 0xE55C):
            route.append(pc)
        if pc == 0xF17E:
            assert reg[A] == effective and memory[0xA10A] == 2
        if pc == 0xF212:
            assert reg[A] == reg[L] == compared and memory[0xA10A] == 0x11
        cpu.run()
    else:
        raise AssertionError((profile, value, hex(reg[PC])))
    memory.cpu = None
    assert reg[SP] == STACK and memory.o7ffd == 16 and memory[FIELD] == value
    # класс 8 завершает эту ветвь без чтения поля, для остальных проверяются обе стороны CP
    if cls == 8:
        assert route == [0xF138, 0xF17E, 0xF6BD, 0xE55C] and compared is None
        assert memory.events == [('write', writer, value)]
        return 0xF6BD
    branch = 0xF217 if compared < value else 0xF222
    assert route == [0xF138, 0xF17E, 0x62C7, 0xF212, branch, 0xE55C]
    assert memory.events == [('write', writer, value), ('read', 0xF212, value)]
    return branch


def main():
    if not __debug__:
        raise RuntimeError('Для проверки требуется Python без флага -O')
    disk_hash, flat, banks = disk_image()
    boot, phases = stream_phases(flat, banks)
    profiles = []
    totals = Counter()
    for profile in PROFILES:
        entry, cls, start_r, target, draws, linked, compared = profile
        branches = Counter()
        for value in range(256):
            cpu, memory = prepare(banks, phases, profile, value)
            branches[observe(cpu, memory, profile, value)] += 1
        totals.update(branches)
        profiles.append(dict(entry=entry, writer=0x7DE5 if entry == FINISH else 0x7A61,
            spawn_R=start_r, spawn_class=cls, class_at_F17E=0 if cls == 1 else cls,
            neighbor_class=target, Stream0_draws=draws, LinkedIndex=linked, A_at_F212=compared,
            F217=branches[0xF217], F222=branches[0xF222], F6BD=branches[0xF6BD]))
    assert sum(totals.values()) == 2816 and totals[0xF6BD] == 256
    result = dict(passed=True, original_disk_sha256=disk_hash,
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        boot=boot, phases=[dict(stream=i, draws=n, state=s) for (i, n), s in phases.items()],
        alternate_extra_draws={'4': 897, '10': 2}, profiles=profiles, cases=sum(totals.values()),
        reads_at_F212=totals[0xF217] + totals[0xF222], bypass_at_F6BD=totals[0xF6BD],
        prepared_entries_R_records_and_7DE4=True, simultaneous_stream_phases_proved=False,
        external_call_of_F729=True, first_record_turn_only=True, all_game_paths_proved=False,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    (REPORTS / 'SpawnClassParameterUseVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print({key: result[key] for key in ('passed', 'cases', 'reads_at_F212', 'bypass_at_F6BD')})


if __name__ == '__main__':
    main()
