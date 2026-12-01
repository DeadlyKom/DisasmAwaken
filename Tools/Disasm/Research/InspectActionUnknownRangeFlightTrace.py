"""Наблюдение оставшихся диапазонов ACTION в 117 полных кадрах.

Документация: ../../../Docs/UnclassifiedRanges.md#наблюдение-оставшихся-диапазонов-action-в-полных-кадрах
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckZeroGapCompleteFlight import inspect as inspect_flight

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    map_bytes = (reports / 'SourceMap.json').read_bytes()
    source_map = json.loads(map_bytes)
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    allocation = next(r for r in manifest['entries'] if r['slot'] == 17)
    ranges = [dict(r) for r in source_map if r['slot'] == 17 and r['kind'] == 'unclassified']
    watched = {}
    # Сверка всех физических ресурсов до наблюдения, модель загружает исходный ACTION начиная с 6000.
    for index, row in enumerate(ranges):
        raw = (ROOT / row['path']).read_bytes()
        first = allocation['offset'] + row['offset']
        assert len(raw) == row['length'] and sha256(raw).hexdigest() == row['sha256']
        assert disk[first:first + len(raw)] == raw
        start = 0x6000 + row['offset']
        assert 0xC000 <= start < start + len(raw) <= 0x10000
        row['model_bank'], row['model_start'], row['model_end_exclusive'] = 0, start, start + len(raw)
        for address in range(start, start + len(raw)):
            assert address not in watched
            watched[address] = index

    kinds, accesses = Counter(), Counter()
    controls = []
    bank0_frames = []

    def observe(kind, frame, pc, address, bank, value):
        kinds[kind] += 1
        # Проверка положительного контроля по настоящему писателю счётчика полёта.
        if bank == 5 and address == 0x688B and kind == 'write':
            controls.append((frame, pc, value))
        if bank == 0 and pc == 0xE04E and kind == 'dispatch':
            bank0_frames.append(frame)
        if bank == 0 and address in watched:
            accesses[watched[address], kind, frame, pc, address, value] += 1

    flight = inspect_flight(access_observer=observe)
    expected_controls = [(r['frame'], r['pc'], r['value'])
                         for r in flight['boot_wide_count_writes'] + flight['wide_count_writes']]
    assert controls == expected_controls and controls
    assert bank0_frames == [r['frame'] for r in flight['render_inputs']]
    assert kinds['dispatch'] >= sum(flight['instruction_steps_by_frame'].values())
    hits = [dict(range_index=k[0], kind=k[1], frame=k[2], pc=k[3], address=k[4], value=k[5], count=v)
            for k, v in sorted(accesses.items())]
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        flight_producer_sha256=sha256((ROOT / 'Tools/Disasm/Research/CheckZeroGapCompleteFlight.py').read_bytes()).hexdigest(),
        flight_report_sha256=sha256((reports / 'ZeroGapCompleteFlightVerification.json').read_bytes()).hexdigest(),
        source_map_sha256=sha256(map_bytes).hexdigest(), original_disk_sha256=manifest['sha256'],
        ranges=ranges, range_count=len(ranges), watched_bytes=len(watched), complete_frames=flight['complete_frames'],
        observed_operations=dict(kinds), access_events=hits, positive_counter_writes=controls,
        positive_bank0_renderer_entry_frames=bank0_frames,
        positive_counter_writes_match_existing_observer=True,
        instruction_dispatch_first_byte_observed=True,
        read_write_observation_scope='original opcode bodies only, host fixture reads and TRDOS stub writes excluded',
        IRQ_accepted=flight['accepted_interrupts'], boot_TRDOS_service_stub_used=True,
        hardware_interrupt_delivery=False, native_execution=False, assembly_executed=False,
        all_game_paths_or_global_nonuse_proved=False, source_classification_changed=False)
    (reports / 'ActionUnknownRangeFlightTraceInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f"{len(ranges)} диапазонов, {len(watched)} байт, {len(hits)} групп обращений, {len(controls)} контрольных записей")
    return result


if __name__ == '__main__':
    inspect()
