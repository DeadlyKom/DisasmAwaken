"""Физическое тело RunTemporaryModule при штатном вылете и стыковке."""

from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json

from CheckActionStationTemplateFlight import check_route
from CheckAuxiliaryMarkerDockingRoundTrip import install
from CheckBootBankFileReads import check_intro_transition
from CheckStationFlightCycle import DISK, ENTRIES, ROOT, payload
from skoolkit.simutils import PC


def inspect():
    research = ROOT / 'Tools/Disasm/Research'
    reports = ROOT / 'Tools/Disasm/Reports'
    basic = (research / 'vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (research / 'Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    symbols = json.loads((reports / 'Symbols.json').read_bytes())
    functions = json.loads((reports / 'Functions.json').read_bytes())
    controls = {row['name']: row for row in functions if row['region'] == 'Controls'}
    block, radar = controls['RunTemporaryModule'], controls['DrawRadar']
    assert block['slot'] == radar['slot'] == 23 and block['offset'] == 0
    span = range(block['address'], block['address'] + block['end_offset'])
    raw = payload(23)[:len(span)]
    assert span == range(0xDADE, 0xDB5D) and raw[0x23:0x25] == bytes(2)
    radar_byte = payload(23)[radar['offset']]
    banked_events = Counter()
    executed, positive = Counter(), Counter()

    def observe(cpu, *args, **options):
        install(cpu, Counter(), set(span), banked_events=banked_events)
        for opcode, operation in enumerate(tuple(cpu.opcodes)):
            def execute(operation=operation):
                if cpu.memory.o7ffd & 7 == 1:
                    pc = cpu.registers[PC]
                    if pc in span:
                        executed[pc] += 1
                    if pc == radar['address']:
                        page = cpu.memory.banks[1]
                        assert page[pc - 0xC000] == radar_byte
                        assert bytes(page[span.start - 0xC000:span.stop - 0xC000]) == raw
                        positive[pc] += 1
                return operation()
            cpu.opcodes[opcode] = execute
        return check_route(cpu, *args, **options, symbols=symbols, dock=True)

    with redirect_stdout(io.StringIO()):
        flight = check_intro_transition(basic, dos, 0, mark_context=False, flight_check=observe)['flight_transition']
    assert flight['hyperjump']['accepted'] and flight['docking']['docking_frame'] == 246
    assert not executed and positive[radar['address']] > 0
    bank_accesses = []
    control0 = ENTRIES[22]
    tail = DISK[control0['offset'] + control0['length']:control0['offset'] + control0['allocated_length']]
    assert len(tail) == 34 and span.start == 0xC000 + control0['length']
    map_bytes = payload(7)[span.start - 0xC000:span.stop - 0xC000]
    assert len(map_bytes) == len(raw)
    expected = Counter()
    for data, transfers in ((tail, 2), (raw, 2), (map_bytes, 1)):
        for address, value in enumerate(data, span.start):
            expected[1, 'write', 0x3FEC, address, value] += transfers
    observed = Counter({key: count for key, count in banked_events.items() if key[0] == 1})
    assert observed == expected, (observed - expected, expected - observed)
    return dict(passed=True, disk_sha256=sha256(DISK).hexdigest(), source_slot=23, bank=1,
                block_range=[span.start, span.stop], block_sha256=sha256(raw).hexdigest(),
                original_bytes_checked_at_radar_calls=positive[radar['address']],
                radar_entry=radar['address'], docking_frame=flight['docking']['docking_frame'],
                block_opcode_entries=sum(executed.values()), block_data_reads=0,
                TRDOS_writes=sum(observed.values()),
                matching_original_data=[dict(slot=22, bytes_per_transfer=len(tail), transfers=2),
                                        dict(slot=23, bytes_per_transfer=len(raw), transfers=2),
                                        dict(slot=7, bytes_per_transfer=len(map_bytes), transfers=1)],
                other_routes_excluded=False,
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ReachedTemporaryModuleBankVerification.json'
    report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Проверена исходная копия RunTemporaryModule в банке 1')
