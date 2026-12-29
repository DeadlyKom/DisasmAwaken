"""Обращения к PLANDICTAT и WERPO при исходной загрузке и полёте.

Документация: ../../../Docs/ActionQueueParameterPhysicalData.md#наблюдение-при-вылете-и-стыковке
"""

from collections import Counter, defaultdict
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json

from CheckActionStationTemplateFlight import check_route
from CheckAuxiliaryMarkerDockingRoundTrip import install
from CheckBootBankFileReads import check_intro_transition
from CheckStationFlightCycle import DISK, ROOT, payload


def inspect():
    research = ROOT / 'Tools/Disasm/Research'
    basic = (research / 'vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (research / 'Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    symbols = json.loads((ROOT / 'Tools/Disasm/Reports/Symbols.json').read_bytes())
    parameters = range(0x9BA4, 0x9BB3)
    tail = range(0x9BB3, 0x9BBD)
    fields = set(parameters) | set(tail)
    aliases = {address + 0x4000 for address in fields}
    assert payload(17)[0x3BA4:0x3BBD] == bytes(25)
    station_code = payload(4)[0x3BB3:0x3BBD]
    assert station_code == bytes.fromhex('32 3C 98 F1 CD 9F 63 2A 0D 9C')
    assert dos[0x3FEC:0x3FEE] == b'\xED\xA2'
    events = Counter()
    banks = defaultdict(set)

    def observe(cpu, *args, **kwargs):
        install(cpu, events, fields | aliases, banks_seen=banks)
        return check_route(cpu, *args, **kwargs, symbols=symbols, dock=True)

    with redirect_stdout(io.StringIO()):
        route = check_intro_transition(basic, dos, 0, mark_context=False, flight_check=observe)['flight_transition']
    assert route['hyperjump']['accepted'] and route['docking']['docking_frame'] == 246
    fixed = Counter()
    for (kind, pc, address, value), count in events.items():
        if address in aliases and 2 in banks[kind, pc, address]:
            assert banks[kind, pc, address] == {2}
        if address in fields or banks[kind, pc, address] == {2}:
            fixed[kind, pc, address, value] = count
    tail_events = Counter({key: count for key, count in fixed.items() if (key[2] & 0xBFFF) in tail})
    expected = Counter()
    for address, station_byte in zip(tail, station_code):
        expected['write', 0x3FEC, address, 0] = 2
        expected['write', 0x3FEC, address, station_byte] = 1
    for pc, executions in ((0x9BB3, 2), (0x9BB7, 112), (0x9BBA, 112)):
        for address in (pc + 1, pc + 2):
            expected['read', pc, address, station_code[address - tail.start]] = executions
    assert tail_events == expected
    tail_accesses = [dict(operation=kind, PC=pc, address=address, value=value, count=count)
                     for (kind, pc, address, value), count in sorted(tail_events.items())]
    runtime_parameters = Counter()
    for (kind, pc, address, _), count in fixed.items():
        if (address & 0xBFFF) in parameters and pc != 0x3FEC:
            runtime_parameters[kind, pc] += count
    assert runtime_parameters['write', 0xDE69] == 30
    assert sum(runtime_parameters['read', pc] for pc in range(0xAC60, 0xACA7)) == 30
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(), physical_bank=2,
                parameter_range=[parameters.start, parameters.stop], tail_range=[tail.start, tail.stop],
                docking_frame=route['docking']['docking_frame'],
                station_overlay_bytes=station_code.hex(' '),
                adjacent_parameter_runtime_accesses=[dict(operation=kind, PC=pc, count=count)
                    for (kind, pc), count in sorted(runtime_parameters.items())],
                tail_accesses=tail_accesses, whole_game_usage_proved=False,
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ArchivedSpawnChanceFlightInspection.json'
    report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
