"""Физические обращения к полям станции и карты при заполнении маршрута.

Документация: ../../../Docs/ConformancePlan.md#поля-в-достигнутом-полёте
"""
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
from pathlib import Path
import io
import json
from unittest.mock import patch

import CheckStationMapStackOrigin as route
from CheckOpenFieldFlight import Accesses, DISK, REPORTS, ROOT, controls, payload, physical


def select_fields(fields):
    selected, layout = {}, {}
    for row in fields:
        key = row['structure'] + '.' + row['field']
        for item in row['disk_instances']:
            slot = item['slot']
            if slot not in (4, 7):
                continue
            address, offset = item['address'], item['file_offset']
            assert address - offset == (0x6000 if slot == 4 else 0xC000)
            source, width = item['disk_offset'], item['width']
            raw = bytes.fromhex(item['original_hex'])
            assert DISK[source:source+width] == payload(slot)[offset:offset+width] == raw
            for i, value in enumerate(raw):
                target = physical(address+i, 0 if slot == 4 else 1)
                assert target not in selected
                selected[target] = key
                layout[target] = source+i, value
    return selected, layout


def inspect():
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    inventory = json.loads((REPORTS / 'OpenFieldReferencesInspection.json').read_bytes())
    assert inventory['original_storage']['original_sha256'] == sha256(DISK).hexdigest()
    targets, layout = select_fields(inventory['fields'])
    # Отдельный контроль заголовка маршрута по всем кадрам независимого наблюдателя.
    header = 'FStoredMapOrder.Layout'
    cell = physical(0x9970, 0)
    assert cell not in targets and payload(4)[0x3970] == 0x22
    watched = targets | {cell: header}
    tested = controls(basic, watched)
    intro = route.check_intro_transition
    capture = None
    frames = []
    started = False

    def observe(cpu):
        nonlocal capture
        m = cpu.memory
        capture = Accesses(m, watched)
        # Для наблюдателя маршрута сохраняем собственный список и фильтр банков.
        # Внутренний наблюдатель включён только на время Z80-инструкции.
        combined = None
        class Tee:
            def append(self, event):
                _, address, _ = event
                if address in self.original and (address < 0xC000 or self.banks[address] == m.o7ffd & 7):
                    self.events.append(event)
                if address in capture.addresses:
                    capture.append(event)
        tee = Tee()
        for opcode, command in enumerate(tuple(cpu.opcodes)):
            def step(command=command):
                nonlocal started, combined
                if not started:
                    return command()
                tee.original, tee.banks, tee.events = m.watched_addresses, m.watched_upper_bank, m.watched_accesses
                if combined is None:
                    assert len(tee.original) == 98
                    combined = frozenset(capture.addresses | tee.original)
                m.watched_addresses, m.watched_upper_bank, m.watched_accesses = combined, None, tee
                try:
                    return command()
                finally:
                    m.watched_addresses, m.watched_upper_bank, m.watched_accesses = tee.original, tee.banks, tee.events
            cpu.opcodes[opcode] = step

    def with_observer(*args, cpu_probe, flight_check, **kwargs):
        def attach(cpu):
            observe(cpu)
            cpu_probe(cpu)

        def track_scene(cpu, *rest, **options):
            nonlocal started
            m = cpu.memory
            capture.changed = Counter(targets[b, o] for (b, o), (_, x) in layout.items() if m.banks[b][o] != x)
            capture.changed[header] = int(m.banks[cell[0]][cell[1]] != payload(4)[0x3970])
            started = True
            try:
                return flight_check(cpu, *rest, **options)
            finally:
                started = False
        return intro(*args, cpu_probe=attach, flight_check=track_scene, **kwargs)

    def frame(stage, cpu):
        frames.append((stage, sum(capture.counts.values())))

    # Подключаем измеритель только к этой проверке. Загружаемый код и вызовы TR-DOS остаются прежними.
    with patch.object(route, 'check_intro_transition', with_observer), redirect_stdout(io.StringIO()):
        result = route.check(add_route_point=True, second_route_point=True, fill_route=True,
                             observe_frame=frame, publish=False)
    assert result['passed'] and not result['trdos_calls_substituted']
    assert [n for n, count in frames] == list(range(1, 133))
    assert frames[-1][1] == sum(capture.counts.values())
    expected = Counter()
    for entry in result['input_frames']:
        assert not entry['marker_tail_accesses']
        for a in entry['Layout_accesses']:
            expected[a['operation'], a['PC']] += a['count']
    observed = Counter()
    for (field, mode, bank, pc, via_alias), count in capture.counts.items():
        if field == header:
            observed[mode, pc] += count
    assert expected == observed and expected
    reference, = [row for row in capture.summary()['fields'] if row['name'] == header]
    assert (reference['read']['count'], reference['write']['count']) == (121, 10)
    capture.targets = targets
    summary = capture.summary()
    assert sum(row[kind]['count'] for row in summary['fields'] for kind in ('read', 'write')) == (
        frames[-1][1] - sum(expected.values()))
    selection = sorted((b, o, *layout[b, o], key) for (b, o), key in targets.items())
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                route_sha256=result['producer_sha256'], selection_sha256=sha256(json.dumps(selection).encode()).hexdigest(),
                bytes_by_bank=dict(Counter(b for b, _ in targets)), controls=tested,
                frames=len(frames), scene_calls=len(result['observed_scene_CALL_sites']),
                attempt_at_capacity=result['capacity_limit_attempt']['ten_records_terminator_and_layout_unchanged'],
                layout_matches_route_monitor=True, other_upper_pages=dict(capture.other_page),
                all_fields_in_inventory=len(inventory['fields']), interrupts=True,
                unobserved_proves_unused=False, field_role_implied_by_address=False,
                native_execution=False, assembly_executed=False, layout_control=reference, **summary)


if __name__ == '__main__':
    report = inspect()
    (REPORTS / 'OpenFieldStationVerification.json').write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('fields', len(report['fields']), 'read', report['read_fields'], 'written', report['written_fields'],
          'untouched', report['untouched_fields'])
