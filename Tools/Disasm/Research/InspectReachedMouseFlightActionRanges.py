"""Оставшиеся диапазоны ACTION после вылета со станции мышью.

Документация: ../../../Docs/UnclassifiedRanges.md#наблюдение-action-после-вылета-мышью
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

import CheckMouseDepartureObjectGlyphs as departure
from CheckBootBankFileReads import watch_addresses
from CheckStationMapStackOrigin import observer_controls


ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    source_map_bytes = (reports / 'SourceMap.json').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    allocation = next(row for row in manifest['entries'] if row['slot'] == 17)
    ranges = []
    initial_bytes = {}
    for row in json.loads(source_map_bytes):
        if row['slot'] != 17 or row['kind'] != 'unclassified':
            continue
        raw = (ROOT / row['path']).read_bytes()
        disk_offset = allocation['offset'] + row['offset']
        assert len(raw) == row['length'] and sha256(raw).hexdigest() == row['sha256']
        assert disk[disk_offset:disk_offset + len(raw)] == raw
        start = 0x6000 + row['offset']
        end = start + len(raw)
        assert 0xC000 <= start < end <= 0x10000
        assert initial_bytes.keys().isdisjoint(range(start, end))
        initial_bytes.update(zip(range(start, end), raw))
        ranges.append(dict(path=row['path'], bank=0, start=start, end_exclusive=end))
    assert initial_bytes
    expected = bytes(initial_bytes[address] for address in sorted(initial_bytes))
    watched_banks = dict.fromkeys(initial_bytes, 0)
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    controls = observer_controls(basic, watched_banks)
    original_transition = departure.check_intro_transition
    hits = Counter()
    completed = 0

    def transition(*args, cpu_probe, **kwargs):
        def probe(cpu):
            cpu_probe(cpu)
            original_run = cpu.run

            def observed_run(*args, **kwargs):
                nonlocal completed
                if args != (0xA85E, 0xA85E) or not kwargs.get('interrupts'):
                    return original_run(*args, **kwargs)
                bank = cpu.memory.banks[0]
                assert bytes(bank[address & 0x3FFF] for address in sorted(initial_bytes)) == expected
                with watch_addresses(cpu, watched_banks, watched_banks) as accesses:
                    result = original_run(*args, **kwargs)
                completed += 1
                hits.update((completed, *access) for access in accesses)
                assert bytes(bank[address & 0x3FFF] for address in sorted(initial_bytes)) == expected
                return result

            cpu.run = observed_run

        return original_transition(*args, cpu_probe=probe, **kwargs)

    with patch.object(departure, 'check_intro_transition', transition):
        flight = departure.inspect()
    assert completed == flight['flight']['frames'] == flight['radar_entries'] == 256
    evidence = dict(original_disk_sha256=manifest['sha256'],
                    source_map_sha256=sha256(source_map_bytes).hexdigest(),
                    producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                    departure_producer_sha256=flight['producer_sha256'],
                    departure_evidence=flight, ranges=ranges, watched_bytes=len(initial_bytes),
                    complete_flight_frames=completed, observer_controls=controls,
                    access_events=[dict(frame=frame, mode=mode, address=address, pc=pc, count=count)
                                   for (frame, mode, address, pc), count in sorted(hits.items())],
                    bytes_matched_disk_at_every_frame_boundary=True,
                    native_execution=False, assembly_executed=False, global_nonuse_proved=False)
    (reports / 'ReachedMouseFlightActionRangeInspection.json').write_text(
        json.dumps(evidence, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{completed} кадров, {len(ranges)} диапазонов, {len(initial_bytes)} байт, {sum(hits.values())} обращений')
    return evidence


if __name__ == '__main__':
    inspect()
