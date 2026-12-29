"""Сверка единого списка открытых полей с наблюдениями в разных областях памяти.

Документация: ../../../Docs/ConformancePlan.md#поля-в-достигнутом-полёте
"""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import json

import CheckOpenFieldFlight as flight
import CheckOpenFieldStation as station
import CheckOpenFieldEngine as engine


REPORTS = flight.REPORTS
SAVE = set(range(11, 17))
SLOTS = dict(Flight={17, 23}, Station={4, 7}, Engine={39, 46}, Save=SAVE)


def classify(reads, writes):
    if reads:
        return 'read_write' if writes else 'read_only'
    return 'write_only' if writes else 'no_access_observed'


def inspect():
    hashes = {}

    def read(name):
        path = REPORTS / (name + '.json')
        raw = path.read_bytes()
        hashes[path.name] = sha256(raw).hexdigest()
        return json.loads(raw)

    inventory = read('OpenFieldReferencesInspection')
    original = sha256(flight.DISK).hexdigest()
    assert inventory['original_storage']['original_sha256'] == original
    fields = {f["structure"] + '.' + f["field"]: f for f in inventory["fields"]}
    assert len(fields) == len(inventory["fields"])
    rows = defaultdict(dict)
    totals = {}
    slots = {slot: name for name, group in SLOTS.items() for slot in group}
    assert len(slots) == sum(map(len, SLOTS.values()))
    disks = defaultdict(set)
    bindings = Counter()
    for name, f in fields.items():
        for item in f['disk_instances']:
            owner = slots[item['slot']]
            bindings[owner] += 1
            offset, width = item['disk_offset'], item['width']
            assert flight.DISK[offset:offset+width].hex() == item['original_hex']
            disks[owner].update(range(offset, offset+width))
    storage = inventory['original_storage']
    assert sum(bindings.values()) == storage['bound_disk_instances']
    assert len(set.union(*disks.values())) == sum(map(len, disks.values())) == storage['unique_bound_disk_bytes']

    for profile, module in [('Flight', flight), ('Station', station), ('Engine', engine)]:
        witness = read('OpenField' + profile + 'Verification')
        assert witness['passed'] and witness['original_disk_sha256'] == original
        assert witness['all_fields_in_inventory'] == len(fields)
        assert witness['source_sha256'] == sha256(Path(module.__file__).read_bytes()).hexdigest()
        expected = {name for name, f in fields.items()
                    if any(i['slot'] in SLOTS[profile] for i in f['disk_instances'])}
        targets, layout = module.select_fields(inventory['fields'])
        if profile == 'Engine':
            assert set(layout.values()) == disks[profile]
            assert len(targets) == witness['physical_RAM_bytes']
        else:
            assert {p for p, v in layout.values()} == disks[profile]
            selection = sorted((b, o, *layout[b, o], name) for (b, o), name in targets.items())
            assert sha256(json.dumps(selection).encode()).hexdigest() == witness['selection_sha256']
        observed = witness['frame_cycle'] if profile == 'Engine' else witness
        assert expected == set(targets.values()) == {r['name'] for r in observed['fields']}
        assert len(expected) == len(observed['fields'])
        count = Counter(targets.values())
        for row in observed['fields']:
            assert count[row['name']] == row['bytes']
            for kind in ('read', 'write'):
                assert row[kind]['count'] == sum(s['count'] for s in row[kind]['sites'])
                assert row[kind]['distinct_bytes'] <= row['bytes']
            rows[row['name']][profile] = [row['read']['count'], row['write']['count']]
        totals[profile] = dict(fields=len(expected), bindings=bindings[profile], original_bytes=len(disks[profile]),
            watched_bytes=len(targets), reads=sum(r['read']['count'] for r in observed['fields']),
            writes=sum(r['write']['count'] for r in observed['fields']),
            observed_references={key: observed[key] for key in ('read_fields', 'written_fields', 'untouched_fields')})
    assert set(rows) == set(fields)
    totals['Save'] = dict(bindings=bindings['Save'], original_bytes=len(disks['Save']), CPU_claimed=False)
    entries, categories, named, distinct = [], Counter(), Counter(), Counter()
    for name, f in sorted(fields.items()):
        events = rows[name]
        reads, writes = (sum(pair[i] for pair in events.values()) for i in (0, 1))
        category = classify(reads, writes)
        categories[category] += 1
        uses = len(f['instruction_references'])
        named['with_named_reference' if uses else 'without_named_reference', category] += 1
        distinct['+'.join(sorted(events))] += 1
        entries.append(dict(field=name, named_references=uses, observed=category, read_write_by_profile=events))
    assert sum(categories.values()) == len(fields)
    assert sum(e['named_references'] for e in entries) == inventory['named_instruction_references']
    return dict(passed=True, original_disk_sha256=original, inputs=hashes,
                source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                unique_fields=len(entries), structures=len(set(f['structure'] for f in fields.values())),
                profiles=totals, profile_overlap=dict(distinct), categories=dict(categories),
                by_named_reference={k: {c: named[k, c] for c in categories}
                                    for k in ('with_named_reference', 'without_named_reference')},
                counts_exclude_loaders=True, read_write_by_profile_order=['reads', 'writes'],
                tracks_addresses_not_entity_identity=True, unobserved_proves_unused=False,
                coverage_is_semantic_completion=False, native_execution=False, assembly_executed=False, fields=entries)


if __name__ == '__main__':
    report = inspect()
    (REPORTS / 'OpenFieldCoverageInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(report['categories'], report['by_named_reference'])
