"""Исходные четыре записи ORDER на полном пути полёта и стыковки.

Документация: ../../../Docs/StationOrderCompatibleSlots.md#чтения-четырёх-записей-при-возврате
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
from skoolkit.traceutils import disassemble


STATION = range(0x98C6, 0x9906)
FLIGHT = range(0x9C48, 0x9C88)
BUFFER = range(0x408B, 0x40CB)
TRANSFERS = ((0x7EB0, STATION, BUFFER), (0x4240, BUFFER, FLIGHT), (0x421E, FLIGHT, BUFFER),
             (0x423E, BUFFER, FLIGHT), (0xDD09, FLIGHT, BUFFER), (0x4229, BUFFER, STATION))


def inspect():
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    symbols = json.loads((ROOT / 'Tools/Disasm/Reports/Symbols.json').read_bytes())
    station = payload(4)
    action = payload(17)
    expected_order = station[STATION.start - 0x6000:STATION.stop - 0x6000]
    disk_order = action[FLIGHT.start - 0x6000:FLIGHT.stop - 0x6000]
    assert disk_order == (b'\xFF' + bytes(15)) * 4
    assert expected_order[:48] == disk_order[:48]
    assert expected_order[48:] == b'\xFF' * 14 + b'\x50\xFF'
    watched = set(STATION) | set(FLIGHT) | set(BUFFER)
    events = Counter()
    banks_seen = defaultdict(set)

    def observe(cpu, *args, **kwargs):
        order_slice = slice(STATION.start - 0x8000, STATION.stop - 0x8000)
        station_bank = cpu.memory.banks[2]
        assert bytes(station_bank[order_slice]) == expected_order
        install(cpu, events, watched, banks_seen=banks_seen)
        route = check_route(cpu, *args, **kwargs, symbols=symbols, dock=True)
        assert bytes(station_bank[order_slice]) == expected_order
        return route

    with redirect_stdout(io.StringIO()):
        route = check_intro_transition(basic, dos, 0, mark_context=False, flight_check=observe)['flight_transition']
    assert route['docking']['docking_frame'] == 246 and route['hyperjump']['accepted']
    for pc, source, target in TRANSFERS:
        for value, read_at, write_at in zip(expected_order, source, target, strict=True):
            assert events['read', pc, read_at, value] == events['write', pc, write_at, value] == 1
    sites = defaultdict(Counter)
    for (mode, pc, address, _), count in events.items():
        window = 'station' if address in STATION else 'flight' if address in FLIGHT else 'buffer'
        sites[mode, pc, window][address] += count
    quantity_addresses = list(range(0x98F6, 0x9904))
    quantity_reads = sites['read', 0xC8D2, 'station']
    assert sorted(quantity_reads) == quantity_addresses
    assert all(banks_seen['read', 0xC8D2, address] == {6} for address in quantity_addresses)
    assert all(events['read', 0xC8D2, address, 0xFF] == quantity_reads[address]
               for address in quantity_addresses)
    station_memory = bytes(0x6000) + station
    instruction_reads = []
    for (mode, pc, window), addresses in sorted(sites.items()):
        if (mode, window) != ('read', 'flight') or pc in (0x421E, 0xDD09):
            continue
        instruction, size = disassemble(station_memory, pc, prefix='#')
        assert all(pc < address < pc + size for address in addresses)
        instruction_reads.append(dict(pc=pc, STATIONF_instruction=instruction,
                                      addresses=sorted(addresses), count=sum(addresses.values())))
    assert len(instruction_reads) == 11

    # Те же фиксированные адреса до возврата принадлежат двум таблицам ACTION.
    action_functions = [row for row in json.loads((ROOT / 'Tools/Disasm/Reports/Functions.json').read_bytes())
                        if row['region'] == 'Action']
    table_windows = {'ProjectionSquares': range(0x9800, 0x9900), 'SineTable': range(0x9900, 0x9A00)}
    table_reads = {name: Counter() for name in table_windows}
    table_reader_functions = Counter()
    for (mode, pc, window), addresses in sites.items():
        if (mode, window) != ('read', 'station') or pc in (0x7EB0, 0xC8D2):
            continue
        owner, = [row for row in action_functions
                  if row['address'] <= pc < row['address'] + row['end_offset'] - row['offset']]
        for address, count in addresses.items():
            expected_byte = action[address - 0x6000]
            assert events['read', pc, address, expected_byte] == count
            if pc >= 0xC000:
                assert banks_seen['read', pc, address] == {0}
            name, = [name for name, window in table_windows.items() if address in window]
            table_reads[name][address] += count
            table_reader_functions[owner['name']] += count
    assert dict(table_reader_functions) == dict(PrepareRenderVertexProducts=8941, ComposeRenderMatrix=3793,
        BuildObjectOffsetCoefficients=3535, BuildRenderCoefficients=3147)
    assert [(len(rows), sum(rows.values())) for rows in table_reads.values()] == [(58, 18297), (3, 1119)]
    return dict(passed=True, disk_sha256=sha256(DISK).hexdigest(), TRDOS_ROM_sha256=sha256(dos).hexdigest(),
                original_station_and_returned_bytes=expected_order.hex(), disk_ACTION_initial_bytes=disk_order.hex(),
                docking_frame=route['docking']['docking_frame'], hardware_interrupt_dispatch_observed=False,
                copy_instructions=[dict(pc=pc, source=source.start, destination=target.start, size=len(source))
                                   for pc, source, target in TRANSFERS],
                station_instruction_operand_reads_at_flight_addresses=instruction_reads,
                action_table_reads_at_station_addresses=[dict(table=name, addresses=sorted(rows), reads=sum(rows.values()))
                                                         for name, rows in table_reads.items()],
                action_table_reads_by_function=dict(table_reader_functions),
                quantity_reader=dict(pc=0xC8D2, upper_bank=6, addresses=quantity_addresses,
                                     reads=sum(quantity_reads.values())),
                sites=[dict(access=mode, pc=pc, window=window, addresses=sorted(addresses), count=sum(addresses.values()))
                       for (mode, pc, window), addresses in sorted(sites.items())],
                field_values_prepared=False, native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    report = ROOT / 'Tools/Disasm/Reports/OrderDockingAliasesVerification.json'
    report.write_text(json.dumps(inspect(), indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверены четыре записи ORDER в шести переносах при вылете и стыковке')
