"""Оставшиеся интервалы ACTION в двух достигнутых шумовых переходах.

Документация: ../../../Docs/UnclassifiedRanges.md#оставшиеся-байты-action-после-достигнутого-поражения
"""
from collections import Counter
from contextlib import contextmanager, redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
from unittest.mock import patch

import CheckReachedMissileNoiseContinuation as reached
from CheckStationFlightCycle import DISK, ROOT, payload
from CheckStationMapStackOrigin import observer_controls
from InspectActionTailNoiseReachability import flag_invariant


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    map_bytes = (reports / 'SourceMap.json').read_bytes()
    rows = [row for row in json.loads(map_bytes) if row['slot'] == 17 and row['kind'] == 'unclassified']
    original = payload(17)
    watched = {}
    for row in rows:
        start, length = row['offset'], row['length']
        data = (ROOT / row['path']).read_bytes()
        assert data == original[start:start + length] == bytes(length)
        assert sha256(data).hexdigest() == row['sha256']
        watched.update(dict.fromkeys(range(0x6000 + start, 0x6000 + start + length), 0))
    assert len(rows) == 41 and len(watched) == 1871
    baserom = Path(reached.noise.ROM128[1]).read_bytes()
    _, invariant = flag_invariant(reached.noise.ROM128[1], reached.noise.flat_action(), True)
    guards = {row['flag_address']: 0 for row in invariant['flags']}
    assert len(guards) == 14 and not watched.keys() & guards.keys()
    observation = watched | guards
    controls = observer_controls(baserom, observation)
    original_watch = reached.watch_addresses
    original_write = Path.write_text

    def profile(high, report_name):
        target = reports / report_name
        previous = target.read_bytes()
        frames, generated = [], []

        @contextmanager
        def watch(cpu, addresses, banks):
            assert isinstance(banks, dict) and banks == addresses
            assert not banks.keys() & observation.keys()
            bank = cpu.memory.banks[0]
            assert all(bank[address - 0xC000] == 0 for address in watched)
            flag_values = tuple(bank[address - 0xC000] for address in sorted(guards))
            assert flag_values == (0,) * len(guards)
            forwarded = []
            with original_watch(cpu, banks.keys() | observation.keys(), banks | observation) as accesses:
                yield forwarded
            for operation, address, pc in accesses:
                if address in banks:
                    forwarded.append((operation, address, pc))
            assert all(bank[address - 0xC000] == 0 for address in observation)
            assert not any(address in watched for _, address, _ in accesses)
            frames.append(Counter((operation, address, pc) for operation, address, pc in accesses
                                  if address in guards))

        def capture(path, data, *args, **kwargs):
            if path == target:
                generated.append(json.loads(data))
                return len(data)
            return original_write(path, data, *args, **kwargs)

        with patch.object(reached, 'watch_addresses', watch), patch.object(Path, 'write_text', capture), \
                patch.object(sys, 'argv', [str(reached.__file__), '--initial-r-bit7', str(high)]), \
                redirect_stdout(io.StringIO()):
            reached.main()
        assert target.read_bytes() == previous and len(generated) == 1 and len(frames) == 100
        reference = json.loads(previous)
        result = generated[0]
        for key in ('reached_exit', 'noise_frames', 'IRQ_instruction_PC_union', 'station_reload'):
            assert json.loads(json.dumps(result[key])) == reference[key], key
        return dict(initial_R_bit7=high, source_report=report_name, frames=len(frames),
                    frame_of_flight_exit=result['reached_exit']['frame'],
                    all_unknown_bytes_unchanged=True, unknown_byte_reads=0, unknown_byte_writes=0,
                    flag_accesses=[dict(frame=number, operation=operation, address=address, PC=pc, count=count)
                                   for number, frame in enumerate(frames, 1)
                                   for (operation, address, pc), count in sorted(frame.items())])

    profiles = [profile(0, 'ReachedMissileNoiseContinuationVerification.json'),
                profile(1, 'ReachedHighRefreshNoiseContinuationVerification.json')]
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                source_map_sha256=sha256(map_bytes).hexdigest(), ROM_sha256=sha256(baserom).hexdigest(),
                unknown_ranges=len(rows), unknown_bytes=len(watched), flag_addresses=sorted(guards),
                observer_controls=controls, profiles=profiles, assembly_executed=False, native_execution=False,
                whole_game_tail_usage_proved=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ReachedNoiseActionRangesInspection.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверены 1871 байт и 14 флагов в обоих достигнутых шумовых переходах')
