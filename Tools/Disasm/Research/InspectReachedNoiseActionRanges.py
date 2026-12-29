"""Оставшиеся интервалы ACTION в двух достигнутых шумовых переходах.

Документация: ../../../Docs/UnclassifiedRanges.md#оставшиеся-байты-action-после-достигнутого-поражения
"""
from collections import Counter, defaultdict
from contextlib import contextmanager, redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
from unittest.mock import patch

import CheckReachedMissileNoiseContinuation as reached
from CheckAuxiliaryMarkerDockingRoundTrip import install
from CheckStationFlightCycle import DISK, ROOT, payload
from CheckStationMapStackOrigin import observer_controls
from InspectActionTailNoiseReachability import flag_invariant


PLAYER_FIELDS = (0xA78D, 0xA78E, 0xA791, 0xA793)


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
    assert len(rows) == 41 and len(watched) == 1777
    baserom = Path(reached.noise.ROM128[1]).read_bytes()
    _, invariant = flag_invariant(reached.noise.ROM128[1], reached.noise.flat_action(), True)
    guards = {row['flag_address']: 0 for row in invariant['flags']}
    assert len(guards) == 14 and not watched.keys() & guards.keys()
    player_banks = dict.fromkeys((*PLAYER_FIELDS, *(address + 0x4000 for address in PLAYER_FIELDS)), 2)
    assert not (watched.keys() | guards.keys()) & player_banks.keys()
    observation = watched | guards | player_banks
    controls = observer_controls(baserom, observation)
    original_watch = reached.watch_addresses
    original_write = Path.write_text
    original_reload = reached.continue_station
    station = payload(4)
    player_original = bytes(original[address - 0x6000] for address in PLAYER_FIELDS)
    player_reloaded = bytes(station[address - 0x6000] for address in PLAYER_FIELDS)
    assert player_original == bytes(4) and player_reloaded == bytes.fromhex('01 25 DD 00')

    def player_values(cpu):
        return bytes(cpu.memory.banks[2][address - 0x8000] for address in PLAYER_FIELDS)

    def profile(high, report_name):
        target = reports / report_name
        previous = target.read_bytes()
        frames, generated = [], []
        player_frames, player_reload = [], []

        @contextmanager
        def watch(cpu, addresses, banks):
            assert isinstance(banks, dict) and banks == addresses
            assert not banks.keys() & observation.keys()
            bank = cpu.memory.banks[0]
            assert all(bank[address - 0xC000] == 0 for address in watched)
            assert player_values(cpu) == player_original
            flag_values = tuple(bank[address - 0xC000] for address in sorted(guards))
            assert flag_values == (0,) * len(guards)
            forwarded = []
            with original_watch(cpu, banks.keys() | observation.keys(), banks | observation) as accesses:
                yield forwarded
            for operation, address, pc in accesses:
                if address in banks:
                    forwarded.append((operation, address, pc))
            assert all(bank[address - 0xC000] == 0 for address in watched.keys() | guards.keys())
            assert player_values(cpu) == player_original
            assert not any(address in watched for _, address, _ in accesses)
            frames.append(Counter((operation, address, pc) for operation, address, pc in accesses
                                  if address in guards))
            player_frames.append(Counter(row for row in accesses if row[1] in player_banks))

        def watch_reload(cpu, ports):
            assert player_values(cpu) == player_original
            accesses = Counter()
            banks_seen = defaultdict(set)
            install(cpu, accesses, set(player_banks), banks_seen=banks_seen)
            result = original_reload(cpu, ports)
            assert player_values(cpu) == player_reloaded
            qualified = Counter({(operation, pc, address, value): count
                                 for (operation, pc, address, value), count in accesses.items()
                                 if address < 0xC000 or banks_seen[operation, pc, address] == {2}})
            assert qualified == Counter({('write', 0x3FEC, address, value): 1
                                         for address, value in zip(PLAYER_FIELDS, player_reloaded, strict=True)})
            player_reload.extend(dict(operation=operation, address=address, PC=pc, value=value, count=count)
                                 for (operation, pc, address, value), count in sorted(qualified.items()))
            return result

        def capture(path, data, *args, **kwargs):
            if path == target:
                generated.append(json.loads(data))
                return len(data)
            return original_write(path, data, *args, **kwargs)

        with patch.object(reached, 'watch_addresses', watch), patch.object(Path, 'write_text', capture), \
                patch.object(reached, 'continue_station', watch_reload), \
                patch.object(sys, 'argv', [str(reached.__file__), '--initial-r-bit7', str(high)]), \
                redirect_stdout(io.StringIO()):
            reached.main()
        assert target.read_bytes() == previous and len(generated) == 1 and len(frames) == len(player_frames) == 100
        reference = json.loads(previous)
        result = generated[0]
        for key in ('reached_exit', 'noise_frames', 'IRQ_instruction_PC_union', 'station_reload'):
            assert json.loads(json.dumps(result[key])) == reference[key], key
        return dict(initial_R_bit7=high, source_report=report_name, frames=len(frames),
                    frame_of_flight_exit=result['reached_exit']['frame'],
                    all_unknown_bytes_unchanged=True, unknown_byte_reads=0, unknown_byte_writes=0,
                    flag_accesses=[dict(frame=number, operation=operation, address=address, PC=pc, count=count)
                                   for number, frame in enumerate(frames, 1)
                                   for (operation, address, pc), count in sorted(frame.items())],
                    player_noise_accesses=[dict(frame=number, operation=operation, address=address, PC=pc, count=count)
                                           for number, frame in enumerate(player_frames, 1)
                                           for (operation, address, pc), count in sorted(frame.items())],
                    player_station_reload_accesses=player_reload)

    profiles = [profile(0, 'ReachedMissileNoiseContinuationVerification.json'),
                profile(1, 'ReachedHighRefreshNoiseContinuationVerification.json')]
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                source_map_sha256=sha256(map_bytes).hexdigest(), ROM_sha256=sha256(baserom).hexdigest(),
                unknown_ranges=len(rows), unknown_bytes=len(watched), flag_addresses=sorted(guards),
                player_fields=list(PLAYER_FIELDS), player_aliases_in_upper_window=True,
                player_before_station_reload=player_original.hex(),
                same_addresses_after_station_reload=player_reloaded.hex(),
                observer_controls=controls, profiles=profiles, assembly_executed=False, native_execution=False,
                whole_game_tail_usage_proved=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ReachedNoiseActionRangesInspection.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверены 1777 байтов и 14 флагов в обоих достигнутых шумовых переходах')
