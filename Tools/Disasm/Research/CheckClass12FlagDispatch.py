"""Все LinkFlags класса 12 от UpdateObjects до первой инструкции обработчика.

Документация: ../../../Docs/ActionObjectStateDispatch.md#флаги-класса-12-до-вызова-обработчика
"""
from collections import Counter
from hashlib import sha256
import json
from itertools import product
from pathlib import Path

from CheckActionParameterActivation import flat_action
from CheckClass12State09Byte11 import ReadBanks
from CheckMusic import Simulator, get_registers, PC
from skoolkit.simutils import A, R, SP, IXh, IXl


ROOT = Path(__file__).resolve().parents[3]


def profiles(link_domain):
    if not link_domain:
        for state, count, flags, refresh in product((9, 10, 11), range(3), range(256), (0, 128)):
            yield state, count, flags, refresh, 0, 0, 0, 'all_flag_bytes'
        return
    # Все байты связи при представителях нулевого, битового и ненулевого путей.
    for state, count, flags, refresh, linked in product(
            (9, 10, 11), range(3), (0, 1, 2, 128, 130, 255), (0, 128), range(256)):
        yield state, count, flags, refresh, linked, 0, 0, 'all_linked_bytes'
    # Полный байт кода состояния для специальной связи PLAYER и трёх режимов.
    for state, count, flags, mode, code in product(
            (9, 10, 11), range(3), (1, 128), (0, 1, 255), range(256)):
        yield state, count, flags, 0, 26, mode, code, 'all_PLAYER_code_bytes'


def check(*, link_domain=False):
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 17)
    flow_raw = (reports / 'ControlFlow.json').read_bytes()
    rows = next(row['instructions'] for row in json.loads(flow_raw) if row['name'] == 'Action')
    operations = {row['address']: row['operation'] for row in rows}
    assert operations[0x638C] == 'LD A,(#9B83)'
    assert operations[0x638C + 14] == 'LD A,(#9BCD)'
    assert operations[0xF788] == 'CP #1A'
    # Проверка физических байтов, включая все пути диспетчера и вызываемый счётчик связей.
    for row in rows:
        raw = bytes.fromhex(row['hex'])
        start = entry['offset'] + row['offset']
        assert disk[start:start + len(raw)] == raw
    refresh_reads = {row['address'] for row in rows
        if 0xF729 <= row['address'] < 0xF792 and row['operation'] == 'LD A,R'}
    assert len(refresh_reads) == 1
    flat = flat_action()
    source = (ROOT / (entry['path'] + '.bin')).read_bytes()
    assert source == disk[entry['offset']:entry['offset'] + len(source)]
    assert bytes(flat[0x6000:0x7F8F]) == source[0x23D:0x21CC]
    assert bytes(flat[0x7F8F:0x10000]) == source[0x1F8F:]
    base = [bytearray(0x4000) for _ in range(8)]
    for bank, origin in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        base[bank][:] = bytes(flat[origin:origin + 0x4000])
    memory = ReadBanks(banks=[bank.copy() for bank in base], out7ffd=16)
    memory.watched_offsets = {0x2100 + 64 * i + 17 for i in range(26)}
    cpu = Simulator(memory)
    targets = {9: 0xF51E, 10: 0xF49C, 11: 0xF3F0}
    assert all(flat[0xEF50 + state * 2:0xEF52 + state * 2] == list(target.to_bytes(2, 'little'))
        for state, target in targets.items())
    counts, counters, cases = Counter(), Counter(), 0
    kinds, adjustments = Counter(), Counter()
    for initial_state, matching_links, flags, refresh, linked, mode, old_code, kind in profiles(link_domain):
        memory.watching = memory.recording = False
        for bank in range(8):
            memory.banks[bank][:] = base[bank]
        # Подготовка текущего класса 12, нуля, одной либо двух совпадающих записей класса 3.
        for slot in range(matching_links + 2):
            pointer = 0xA100 + 64 * slot
            for offset in range(64):
                memory[pointer + offset] = 0
            memory[pointer], memory[pointer + 1] = slot + 1, 1
            memory[pointer + 18] = 3
            memory[pointer + 10] = 2
            memory[pointer + 11] = linked
        marker = 0xA140 + 64 * matching_links
        memory[marker] = memory[marker + 1] = 128
        memory[0xA112], memory[0xA10A], memory[0xA10C] = 18, initial_state, flags
        memory[0xA10D], memory[0xA111], memory[0xA116] = 0xAA, 0xA5, 0x55
        memory[0xA10B] = linked
        memory[0x9B83], memory[0x9BCD] = mode, old_code
        memory[0xBFFE], memory[0xBFFF] = 255, 63
        cpu.registers[:] = get_registers({'PC': 0xF729, 'SP': 0xBFFE}, None, False)
        cpu.registers[R] = refresh
        memory.field_reads, memory.writes = [], []
        memory.watching = memory.recording = True
        read_refresh = None
        visited = set()
        for steps in range(2000):
            pc = cpu.registers[PC]
            if pc in targets.values():
                break
            visited.add(pc)
            cpu.run()
            if pc in refresh_reads:
                read_refresh = cpu.registers[A]
        else:
            raise AssertionError(('Не достигнут обработчик', initial_state, matching_links, flags))
        memory.watching = memory.recording = False
        # Независимый выбор результата по байту флагов и насыщенному числу связей.
        expected = 10 if flags & 2 else 11 if flags and matching_links < 2 else initial_state
        assigns_link = bool(flags and not flags & 2)
        assigns_counter = assigns_link and matching_links < 2
        assert cpu.registers[PC] == targets[expected]
        assert memory[0xA10A] == expected and memory[0xA10C] == 0
        assert memory[0xA10D] == (linked if assigns_link else 0xAA)
        if assigns_counter:
            assert read_refresh is not None
            assert memory[0xA116] == 2 + (read_refresh & 1)
            counters[memory[0xA116]] += 1
        else:
            assert read_refresh is None and memory[0xA116] == 0x55
        # Независимый расчёт результата особой поправки PLAYER.
        adjusts_status = assigns_counter and linked == 26
        assert (0x638C in visited) == adjusts_status
        expected_code = old_code
        if adjusts_status:
            signed_old = old_code if old_code < 128 else old_code - 256
            expected_code = max(0, min(127, signed_old + 8 + (10 if mode else 0)))
            if old_code < 32:
                expected_code |= 32
            adjustments[f'mode_{mode:02X}'] += 1
        assert memory[0x9BCD] == expected_code, (initial_state, matching_links, flags,
            refresh, linked, mode, old_code, expected_code, memory[0x9BCD])
        assert memory[0xA111] == 0xA5 and not memory.field_reads
        assert not [(bank, offset, byte) for bank, offset, byte in memory.writes
            if bank == 2 and offset in memory.watched_offsets]
        assert cpu.registers[SP] == 0xBFFA and memory.o7ffd == 16
        assert cpu.registers[IXh] * 256 + cpu.registers[IXl] == 0xA100
        assert bytes(memory[0xBFFA:0xC000]) == bytes.fromhex('5ef800a1ff3f')
        assert 0xF792 not in visited  # CheckRecordEffectThreshold не вызывается для класса 12.
        counts[f'{initial_state:02X}->{expected:02X}'] += 1
        cases += 1
        kinds[kind] += 1
    result = dict(passed=True, cases=cases, transitions=dict(counts), assigned_counters=dict(counters),
        cases_by_kind=dict(kinds), PLAYER_adjustment_calls=dict(adjustments),
        LinkedIndex_domain=list(range(256)) if link_domain else [0],
        PLAYER_old_code_domain=list(range(256)) if link_domain else [],
        PLAYER_TemplateMode_profiles=[0, 1, 255] if link_domain else [],
        PLAYER_code_formula='clamp(signed8(old)+8+(10 if TemplateMode!=0 else 0),0,127) OR (32 if old<32 else 0)',
        full_cartesian_product_of_all_input_bytes_exhausted=False,
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_raw).hexdigest(),
        dependency_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
            for name in ('CheckActionParameterActivation.py', 'CheckClass12State09Byte11.py')},
        original_ACTION_instructions_checked=len(rows), initial_states=[9, 10, 11],
        LinkFlags_values=list((0, 1, 2, 128, 130, 255) if link_domain else range(256)),
        matching_Class3_State02_links=[0, 1, 2], initial_R=[0, 128],
        all_record_byte11_reads=0, all_record_byte11_writes=0,
        original_handler_stack_frame_verified=True, original_handler_body_executed=False,
        prepared_list_and_flags=True, incoming_flag_writers_not_executed=True,
        global_class12_state_closure_proved=False, IRQ_execution=False,
        assembly_executed=False, native_execution=False)
    report_name = 'Class12LinkedDispatchVerification.json' if link_domain else 'Class12FlagDispatchVerification.json'
    (reports / report_name).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(cases, 'передач класса 12,', 'все LinkedIndex и байты кода PLAYER' if link_domain else 'все LinkFlags')
    return result


if __name__ == '__main__':
    check()
