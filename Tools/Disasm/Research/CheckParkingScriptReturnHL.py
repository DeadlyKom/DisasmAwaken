"""Возврат HL из периодического события LANG через настоящий префикс MainLoop."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from ProbeShipPreviewCallbacks import make_context, payload, put
from CheckExpressionControl import LangWorkspaceMemory
from CheckScreenUpdate import PortTrace
from CheckWorldSignature import signature
from MarketScriptTable import parse as parse_script, PATH as SCRIPT_PATH, ORIGIN as SCRIPT_ORIGIN
from skoolkit.simulator import Simulator
from skoolkit.simutils import PC, SP

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code = {region['name']: {row['address']: row for row in region['instructions']} for region in flow}
    checked = set()

    def original(region, low, high):
        result = [row for address, row in sorted(code[region].items()) if low <= address < high]
        position = low
        for row in result:
            raw = bytes.fromhex(row['hex'])
            assert row['address'] == position
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            position += len(raw)
            checked.add((region, row['address']))
        assert position == high
        return [row['operation'] for row in result]

    # Выходы не меняют HL, его целевой адрес задаётся проверяемой диспетчеризацией команды.
    assert original('Text', 0xC0E7, 0xC0EC) == ['LD SP,(#C01C)', 'RET']
    assert original('Text', 0xC103, 0xC10B) == ['LD A,#FF', 'LD (#9AB7),A', 'JP #7E5A']
    assert original('Station', 0x7E5A, 0x7E63) == ['LD A,(#9849)', 'CP #FF', 'JP NZ,#7E63', 'RET']
    assert original('Text', 0xC0EC, 0xC100) == ['LD A,#01', 'LD (#C028),A',
        'CALL #C6EA', 'DEC L', 'LD A,L', 'PUSH IX', 'CALL #A86B', 'POP IX',
        'JP #C00C']
    assert original('Text', 0xC08D, 0xC090) == ['JP #C00C']
    assert original('Text', 0xC00C, 0xC039) == ['LD SP,(#C01C)', 'LD A,(IX+#00)',
        'OR A', 'RET Z', 'INC IX', 'CP #20', 'JR NZ,#C02D', 'LD SP,#0000',
        'LD A,(IX+#00)', 'INC IX', 'CP #0D', 'JR NZ,#C01E', 'LD A,#00',
        'OR A', 'JR Z,#C010', 'RET', 'CP #0D', 'JR Z,#C027',
        'LD HL,#C932', 'LD B,#0F', 'JP #C7DA']
    original('Station', 0x9A92, 0x9AC2)
    _, _, base = make_context()
    lang = payload(5)
    assert lang == disk[entries[5]['offset']:entries[5]['offset'] + len(lang)]
    # Слова целей ^ и W берутся из исходной физической таблицы, а не из имён функций.
    command_records = [(lang[index], int.from_bytes(lang[index + 1:index + 3], 'little'))
                       for index in range(0x935, 0x962, 3)]
    assert [target for symbol, target in command_records if symbol == ord('^')] == [0xC0E7]
    assert [target for symbol, target in command_records if symbol == ord('W')] == [0xC103]
    assert [target for symbol, target in command_records if symbol == ord('M')] == [0xC0EC]
    assert [target for symbol, target in command_records if symbol == ord(',')] == [0xC08D]
    base[6][:len(lang)] = list(lang)
    script = bytes(base[6][0xA8F:0xF18])
    script_path = ROOT / SCRIPT_PATH
    parsed_script, script_symbols = parse_script(script_path.read_text('utf-8'))
    assert parsed_script == script
    first = script_symbols['MarketScript.ParkingFee'] - SCRIPT_ORIGIN
    last = script_symbols['MarketScript.ParkingCheck'] - SCRIPT_ORIGIN
    block = parsed_script[first:last]
    active_lines = [line.split(b' ', 1)[0] for line in block.split(b'\r')
                    if line and not line.startswith(b' ')]
    assert active_lines == [b'?X=16:{', b'?c-L.u=0:=c:0,M14,W', b'=c-(L.u*5),^', b'}']
    # Независимая функция подбирает по одному ключу каждого размера, игра сама читает эти ключи.
    keys = {}
    for second in range(65536):
        keys.setdefault(signature(0x4B38, second, 0)['size'], second)
        if len(keys) == 16:
            break
    assert set(keys) == set(range(1, 17))
    profiles = []
    totals = Counter()
    for size, second in sorted(keys.items()):
        credits_cases = sorted({0, size - 1, size, size + 1, 5 * size - 1,
                                5 * size, 5 * size + 1, 65535})
        for credits in credits_cases:
            for owned in (0, 255):
                memory = LangWorkspaceMemory(banks=[bank.copy() for bank in base], out7ffd=0x10)
                cpu = Simulator(memory, {'PC': 0x9A92, 'SP': 0x5FFF, 'HL': 0xA020,
                                        'IY': 0x5C3A}, config={'fast_ldir': False})
                memory.registers = cpu.registers
                ports = PortTrace(cpu)
                cpu.set_tracer(ports)
                # Подготовленные поля не являются доказательством полного жизненного цикла интерфейса.
                for address, value in ((0x6306, 0x10), (0x9A99, 1), (0x9AB7, 0),
                                       (0x9849, owned), (0x984A, 255), (0x984B, 0)):
                    memory[address] = value
                put(memory, 0x984E, credits.to_bytes(2, 'little'))
                put(memory, 0x9852, bytes(60))
                put(memory, 0x988E, bytes(32))
                put(memory, 0x98F6, bytes(14))
                put(memory, 0x983F, bytes((0x38, 0x4B)) + second.to_bytes(2, 'little') + b'\x00')
                put(memory, 0x6E8B, b'\x18\x00')
                put(memory, 0x9CA6, b'\xDE\xF3')
                put(memory, 0xF3DE, b'\x01\x01')
                visits = Counter()
                for step in range(100000):
                    pc = cpu.registers[PC]
                    if pc in (0x9AC2, 0x4200):
                        break
                    if pc in (0xC0E7, 0xC103, 0x7E62, 0x9AAE, 0x9AB1, 0xC7E2):
                        visits[pc] += 1
                    cpu.run()
                else:
                    raise AssertionError(('Нет конца периодической ветви', size, credits, owned))
                hl = cpu.registers[6] * 256 + cpu.registers[7]
                final_credit = memory[0x984E] + 256 * memory[0x984F]
                assert memory[0x983A] == 16 and memory[0x9A99] == 0
                assert bytes(memory.banks[6][0xA8F:0xF18]) == script
                if credits > size:
                    outcome = 'charge_return'
                    assert (cpu.registers[PC], hl, final_credit) == (0x9AC2, 0xC0E7, max(0, credits - 5 * size))
                    assert visits[0xC0E7] == visits[0x9AB1] == 1 and visits[0xC103] == 0
                elif owned == 255:
                    outcome = 'W_without_ship_return'
                    assert (cpu.registers[PC], hl, final_credit) == (0x9AC2, 0xC103, 0)
                    assert visits[0xC103] == visits[0x7E62] == visits[0x9AB1] == 1
                    assert visits[0xC0E7] == 0
                else:
                    outcome = 'W_phase_handoff'
                    assert cpu.registers[PC] == 0x4200 and final_credit == 0
                    assert visits[0xC103] == 1 and visits[0x9AB1] == 0
                if cpu.registers[PC] == 0x9AC2:
                    assert cpu.registers[SP] == 0x5FFF and memory.o7ffd == memory[0x6306] == 0x10
                    assert not 0xA020 <= hl < 0xA05B
                assert visits[0x9AAE] == 1
                totals[outcome] += 1
                profiles.append(dict(key_size=size, second_word=second, initial_credit=credits,
                    ship=owned, outcome=outcome, stop_PC=cpu.registers[PC], HL=hl,
                    stop_SP=cpu.registers[SP], instruction_steps=step))
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_exit_and_MainLoop_instruction_positions_checked=len(checked),
        profiles=profiles, cases=len(profiles), outcomes=dict(totals),
        original_LANG_and_MainLoop_executed=True, called_procedures_substituted=False,
        key_sizes_1_to_16=True, boundary_credit_values_checked=True,
        all_65536_credit_values_exhausted=False, all_initial_RAM_states_exhausted=False,
        returning_HL_values_in_checked_profiles=[0xC0E7, 0xC103],
        original_command_targets={'^': 0xC0E7, 'W': 0xC103},
        periodic_source_flow=dict(source_path=SCRIPT_PATH,
            source_sha256=sha256(script_path.read_bytes()).hexdigest(),
            full_DB_stream_equals_original_LANG=True,
            active_lines=[line.decode('ascii') for line in active_lines],
            command_targets={'M': 0xC0EC, ',': 0xC08D, '^': 0xC0E7, 'W': 0xC103},
            M_flag_is_checked_at_CR_not_before_following_W=True,
            normal_exit_cases_under_contracts=[
                dict(condition='c-L.u!=0', terminal='^', returning_HL=0xC0E7),
                dict(condition='c-L.u=0 and ShipType=FF', terminal='W', returning_HL=0xC103),
                dict(condition='c-L.u=0 and ShipType!=FF', terminal='W', handoff_PC=0x4200)],
            assumptions=['Событие X=16 и исходный поток сценария сохранны',
                         'Прочие корневые блоки пропущены по договору условного блока',
                         'Чтения полей, выражения и присваивания нормально возвращаются по своим договорам',
                         'QueueTextRowForLang сохраняет IX через штатную обёртку и нормально возвращается',
                         'Сохранённый SP, таблицы команд и код не повреждены',
                         'IRQ/NMI не вмешиваются'],
            does_not_prove_all_runtime_states_satisfy_contracts=True),
        original_FinishScript_and_no_ship_W_return_keep_dispatch_HL=True,
        only_these_exits_for_all_possible_runtime_states_proved=False,
        handoff_4200_is_not_a_station_return=True,
        source_script_unchanged=True, prepared_station_RAM_and_fields_are_fixtures=True,
        PollActions_and_CloseActiveItem_not_executed=True,
        DOS_or_ACTION_not_executed=True, lifecycle_or_global_unused_proved=False,
        fast_LDIR=False, interrupts_executed=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    report = inspect()
    (ROOT / 'Tools/Disasm/Reports/ParkingScriptReturnHLVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('LANG 16:', report['cases'], 'сценариев, возвращаются HL=C0E7 или C103, переход 4200 учтён отдельно.')
