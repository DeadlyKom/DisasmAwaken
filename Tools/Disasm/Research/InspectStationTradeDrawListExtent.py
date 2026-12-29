"""Список рисования при штатных командах торговых панелей станции."""

from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
import json
from unittest.mock import patch

from CheckStationFlightCycle import DISK, ROOT, payload
from CheckStationMapStackOrigin import observer_controls
import CheckStationTradeSavedTailMouse as trading


LIST_HEAD = 0xF3DE
OPEN_TAIL = 0xFA8A


def inspect():
    original = payload(4)
    raw_tail = (ROOT / 'Source/Resources/04_STATIONF/Unclassified9A8A_A000.bin').read_bytes()
    assert original[OPEN_TAIL - 0x6000:] == raw_tail == bytes(0x10000 - OPEN_TAIL)
    watched = dict.fromkeys(range(LIST_HEAD, 0x10000), 0)
    controls = {}
    profiles = []
    original_follow = trading.follow_row
    original_watch = trading.watch_addresses

    def list_snapshot(bank):
        result = []
        for address in range(LIST_HEAD, OPEN_TAIL, 2):
            low, high = bank[address - 0xC000:address - 0xC000 + 2]
            if high == 1:
                return dict(entries=len(result), marker=address, handler_words=result)
            result.append(low + 256 * high)
        raise AssertionError('Ограничитель списка вышел за наблюдаемую границу')

    def follow(cpu, mouse, activation, basic, **kwargs):
        bank = cpu.memory.banks[0]
        assert bytes(bank[OPEN_TAIL - 0xC000:]) == raw_tail
        if not controls:
            controls.update(observer_controls(basic, watched))
        snapshots = [list_snapshot(bank)]
        operations = Counter()

        @contextmanager
        def watch(frame_cpu, addresses, banks):
            assert frame_cpu is cpu and addresses.keys() == banks.keys()
            assert not addresses.keys() & watched.keys()
            forwarded = []
            with original_watch(cpu, addresses.keys() | watched.keys(), banks | watched) as accesses:
                yield forwarded
            forwarded.extend(event for event in accesses if event[1] in addresses)
            for mode, address, pc in accesses:
                if address in watched:
                    operations[mode, pc, address] += 1
            snapshots.append(list_snapshot(bank))
            assert bytes(bank[OPEN_TAIL - 0xC000:]) == raw_tail

        with patch.object(trading, 'watch_addresses', watch):
            result = original_follow(cpu, mouse, activation, basic, **kwargs)
        assert len(snapshots) == len(result['frames']) + 1
        assert operations and all(address < OPEN_TAIL for _, _, address in operations)
        sites = []
        for mode, pc in sorted({(mode, pc) for mode, pc, _ in operations}):
            by_address = {address: count for (op, instruction, address), count in operations.items()
                          if op == mode and instruction == pc}
            sites.append(dict(operation=mode, PC=pc, first=min(by_address), last=max(by_address),
                              addresses=len(by_address), events=sum(by_address.values())))
        profiles.append(dict(panel=result['panel'], full_frames=len(result['frames']),
                             initial_and_frame_end_lists=snapshots, access_sites=sites,
                             purchase_writes=result['purchase_writes']))
        return result

    with patch.object(trading, 'follow_row', follow):
        ordinary = trading.inspect()
    assert ordinary['passed'] and len(profiles) == 2
    assert all(row['full_frames'] == 21 and row['purchase_writes'] for row in profiles)
    for profile, count, last_read in zip(profiles, (14, 12), (0xF479, 0xF475), strict=True):
        assert {row['entries'] for row in profile['initial_and_frame_end_lists']} == {count}
        shifts = {row['operation']: row for row in profile['access_sites'] if row['PC'] == 0xBE5E}
        assert (shifts['read']['last'], shifts['write']['last']) == (last_read, last_read - 2)
        assert shifts['read']['events'] == shifts['write']['events'] == 6 * 128
        assert max(row['last'] for row in profile['access_sites']) == last_read
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                physical_bank=0, watched_range=[LIST_HEAD, 0x10000], open_tail_start=OPEN_TAIL,
                original_open_tail_bytes=len(raw_tail), observer_controls=controls, profiles=profiles,
                previously_opened_panels=True, original_mouse_input_path=True,
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    path = ROOT / 'Tools/Disasm/Reports/StationTradeDrawListExtentInspection.json'
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Проверены физические границы списка рисователей в 42 торговых кадрах')
