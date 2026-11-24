"""Сохранение Unknown11 в непрерывной цепочке State09 -> State0B -> State09.

Документация: ../../../Docs/ActionObjectRecords.md#непрерывная-цепочка-state09-state0b-state09
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckClass12State09Byte11 import ReadBanks
from CheckActionParameterActivation import flat_action
from CheckMusic import Simulator, get_registers, PC
from CheckScreenUpdate import PortTrace
from skoolkit.simutils import SP, IXh, IXl, IYh, IYl, R, F


ROOT = Path(__file__).resolve().parents[3]


def check(*, full_list=False):
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 17)
    flow_raw = (reports / 'ControlFlow.json').read_bytes()
    flow = next(row['instructions'] for row in json.loads(flow_raw) if row['name'] == 'Action')
    # Сверка всех инструкций ACTION с физическим исходным образом.
    for row in flow:
        raw = bytes.fromhex(row['hex'])
        start = entry['offset'] + row['offset']
        assert disk[start:start + len(raw)] == raw
    flat = flat_action()
    table = bytes(flat[0xEF50:0xEF7C])
    mapping_raw = (reports / 'SourceMap.json').read_bytes()
    mapped = next(row for row in json.loads(mapping_raw)
        if row['path'] == 'Source/Action/Data/ObjectStateHandlers.asm')
    assert mapped['slot'] == 17 and mapped['origin'] == 0xEF50 and mapped['length'] == len(table)
    start = entry['offset'] + mapped['offset']
    assert table == disk[start:start + len(table)]
    assert sha256(table).hexdigest() == mapped['sha256']
    assert int.from_bytes(table[18:20], 'little') == 0xF51E
    assert int.from_bytes(table[22:24], 'little') == 0xF3F0
    base = [bytearray([0xA0 + i] * 0x4000) for i in range(8)]
    base[5] = bytearray(flat[0x4000:0x8000])
    base[2] = bytearray(flat[0x8000:0xC000])
    base[0] = bytearray(flat[0xC000:])
    object_resource = []
    if full_list:
        # Сверка банков геометрии, эффектов и CONTROL с физическими файлами исходного TRD.
        for slot, bank, origin in ((20, 3, 0xC000), (21, 3, 0xEC00),
                (22, 1, 0xC000), (23, 1, 0xDADE), (24, 4, 0xC000)):
            resource_entry = next(row for row in manifest['entries'] if row['slot'] == slot)
            raw = (ROOT / (resource_entry['path'] + '.bin')).read_bytes()
            start = resource_entry['offset']
            assert raw == disk[start:start + len(raw)]
            base[bank][origin - 0xC000:origin - 0xC000 + len(raw)] = raw
            object_resource.append(dict(slot=slot, bank=bank, origin=origin,
                bytes=len(raw), sha256=sha256(raw).hexdigest()))
    memory = ReadBanks(banks=[bank.copy() for bank in base], out7ffd=16)
    memory.watched_offsets = {0x2100 + 64 * i + 17 for i in range(26)}
    cpu = Simulator(memory)
    trace = PortTrace(cpu)
    cpu.set_tracer(trace)
    parent = 0xA140
    cases = calls = 0
    profiles = []
    for refresh in (0, 128):
        baseline = None
        for value in range(256):
            trace.writes.clear()
            memory.watching = memory.recording = False
            for bank in range(8):
                memory.banks[bank][:] = base[bank]
            # Подготовка опоры класса 0, родителя класса 12, двух свободных слотов и маркера.
            for index in range(5):
                pointer = 0xA100 + 64 * index
                for offset in range(64):
                    memory[pointer + offset] = 0
                memory[pointer] = index + 1 if index < 4 else 128
                memory[pointer + 1] = 1 if index < 2 else 128
                memory[pointer + 17] = 0x55
            memory[0xA112] = 0
            memory[parent + 18] = 0x12
            memory[parent + 10] = 9
            memory[parent + 17] = value
            memory[0x9BCD] = 0
            cpu.registers[:] = get_registers({'IX': parent, 'IY': 0x5C3A,
                'HL': 0x1357, 'DE': 0x2468, 'BC': 0x369C, 'SP': 0xBFFE}, None, False)
            cpu.registers[R] = refresh
            memory.field_reads, memory.writes = [], []
            memory.watching = memory.recording = True
            history = []
            free_searches = []
            # Выбор обработчика по текущему полю и исходной таблице, без присваивания состояния.
            for tick in range(24):
                state = memory[parent + 10]
                target = int.from_bytes(table[2 * state:2 * state + 2], 'little')
                assert state in (9, 11)
                memory.watching = memory.recording = False
                memory[0xBFFE], memory[0xBFFF] = 255, 63
                cpu.registers[SP] = 0xBFFE
                memory.watching = memory.recording = True
                if full_list:
                    # Полный исходный обход, обработчик и текущий IX выбирает код игры.
                    cpu.registers[PC] = 0xF729
                    for steps in range(200000):
                        if cpu.registers[PC] == 0x3FFF:
                            break
                        if cpu.registers[PC] == 0xE9A1 and (
                                cpu.registers[IXh] * 256 + cpu.registers[IXl] == parent):
                            free_searches.append(dict(tick=tick, records_before=[
                                dict(low=memory[0xA100 + 64 * i],
                                    high=memory[0xA101 + 64 * i],
                                    reuse=memory[0xA118 + 64 * i]) for i in range(5)]))
                        if cpu.registers[PC] == 0xF3FE:
                            assert free_searches[-1]['tick'] == tick
                            free_searches[-1].update(return_Z=bool(cpu.registers[F] & 64),
                                result_IY=cpu.registers[IYh] * 256 + cpu.registers[IYl])
                        cpu.run()
                    else:
                        raise AssertionError(('Нет возврата UpdateObjects', refresh, value, tick,
                            cpu.registers[PC], memory.o7ffd))
                else:
                    cpu.run(start=target, stop=0x3FFF)
                memory.watching = memory.recording = False
                assert cpu.registers[PC] == 0x3FFF and memory.o7ffd == 16
                assert cpu.registers[IXh] * 256 + cpu.registers[IXl] == (0xA200 if full_list else parent)
                history.append([state, memory[parent + 10], memory[parent + 22]])
                assert memory[parent + 17] == value
                calls += 1
            memory.watching = memory.recording = False
            # Проверка переходов и двух инициализаций порога детей настоящим State0B.
            assert history[0] == [9, 11, 2]
            assert history[6] == [11, 11, 1]
            if full_list and refresh == 128:
                assert history[22:] == [[11, 11, 1], [11, 11, 1]]
                assert memory[0xA101] == 128
                assert memory[0xA1D2] == 16
                assert [(row['tick'], row['return_Z'], row['result_IY']) for row in free_searches] == [
                    (6, False, 0xA180), (22, True, 0xA200)]
                assert free_searches[1]['records_before'][0]['reuse'] == 255
            else:
                assert history[22] == [11, 9, 0]
                assert history[23] == [9, 9, 0]
            if full_list:
                assert memory.field_reads and parent + 17 not in memory.field_reads
                assert set(memory.field_reads) <= {0xA111, 0xA191, 0xA1D1}
            else:
                assert not memory.field_reads
            field_writes = [(offset, stored) for bank, offset, stored in memory.writes
                if bank == 2 and offset in memory.watched_offsets]
            if full_list and refresh == 128:
                assert field_writes == [(0x2191, 0x46), (0x2111, 0x12)], field_writes
                assert memory[0xA192] == 3
            else:
                assert field_writes == [(0x2191, 0x46), (0x21D1, 0x46)]
                assert all(memory[address + 18] == 3 for address in (0xA180, 0xA1C0))
            if not full_list:
                assert all(memory[address + 10] == 2 for address in (0xA180, 0xA1C0))
            # Сравнение всех банков и регистров, нормализуется только входной байт родителя.
            output = [bytes(bank) for bank in memory.banks]
            normalized = bytearray(output[2])
            normalized[(parent + 17) & 0x3FFF] = 0
            output[2] = bytes(normalized)
            signature = sha256(b''.join(output) + json.dumps(list(cpu.registers)).encode()).hexdigest()
            if baseline is None:
                baseline = signature
            assert signature == baseline
            cases += 1
        profiles.append(dict(initial_R=refresh, history=history,
            all_record_byte11_writes=field_writes, normalized_result_sha256=baseline,
            all_record_byte11_read_count=len(memory.field_reads), paging_writes=trace.writes,
            final_child_states=[memory[address + 10] for address in (0xA180, 0xA1C0)],
            parent_free_searches=free_searches))
    result = dict(passed=True, cases=cases, handler_calls=calls,
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_raw).hexdigest(),
        source_map_sha256=sha256(mapping_raw).hexdigest(), original_state_handler_table=mapped,
        original_ACTION_instructions_checked=len(flow), profiles=profiles,
        dependency_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
            for name in ('CheckClass12State09Byte11.py', 'CheckActionParameterActivation.py')},
        parent_byte11_reads=0, all_record_byte11_reads=0 if not full_list else None,
        parent_byte11_writes=0, full_list_geometry_resource=object_resource,
        child_byte11_writes_per_case=([2, 1] if full_list else [2, 2]),
        other_record_State07_initializations_per_case=([0, 1] if full_list else [0, 0]),
        normalized_all_eight_banks_and_registers_equal=True,
        state_and_counter_not_reassigned_between_calls=True,
        prepared_list_and_initial_registers=True, complete_UpdateObjects_executed=full_list,
        real_time_or_frame_period_proved=False, IRQ_execution=False,
        other_lists_states_and_all_initial_registers_exhausted=False,
        assembly_executed=False, native_execution=False)
    report_name = ('Class12Byte11ListLifecycleVerification.json' if full_list else
        'Class12Byte11LifecycleVerification.json')
    (reports / report_name).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(cases, 'цепочек,', calls, 'вызовов', 'UpdateObjects' if full_list else 'обработчиков',
        ', чтений Unknown11 родителя нет')
    return result


if __name__ == '__main__':
    check()
