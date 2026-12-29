"""Дисковые состояния SAVE, смещения и различия относительно исходной станции."""
import json
import re
from hashlib import sha256

from SavedStateLayout import ROOT, START, SIZE, SLOTS, structures, parse


def quantity_ranges(source_map, slot, data):
    # Проверка расположения всех четырёх байтов и принадлежности к двум группам обращений.
    expected = {0xC9: (2, 'STATION_SAVED_QUANTITY_ALIAS_PAIR'),
                0xCC: (1, 'STATION_CONDITIONAL_EQUIPMENT_QUANTITY'),
                0xCE: (1, 'STATION_CONDITIONAL_EQUIPMENT_QUANTITY')}
    spans = [x for x in source_map if x['slot'] == slot and x.get('format') in {v[1] for v in expected.values()}]
    assert len(spans) == len(expected)
    assert {s['offset']: (s['length'], s['format']) for s in spans} == expected
    for span in spans:
        start = span['offset']
        assert span['kind'] == 'binary_resource' and span['origin'] == start
        payload = (ROOT / span['path']).read_bytes()
        assert payload == data[start:start+span['length']] and sha256(payload).hexdigest() == span['sha256']
    return spans


def main():
    reports = ROOT / 'Tools/Disasm/Reports'
    source_bytes = (reports / 'SourceMap.json').read_bytes()
    source_map = json.loads(source_bytes)
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {item['slot']:item for item in manifest['entries']}
    station = (ROOT / 'Tools/Disasm/Extracted/Active/04_STATIONF.C.bin').read_bytes()
    start = entries[4]['offset']
    assert station == disk[start:start+len(station)]
    initial = station[START - 0x6000:START - 0x6000 + SIZE]
    # Проверка констант фактического протокола, чтение и запись переносят два сектора с 983B.
    for path in ('HandleSaveSlotAction.asm', 'HandleLoadSlotAction.asm'):
        code = (ROOT / 'Source/Station' / path).read_text(encoding='utf-8').upper()
        commands = [line.partition(';')[0].strip() for line in code.splitlines()]
        assert 'LD HL, SAVESLOTSTATE.BUFFER' in commands
        assert 'LD B, SAVESLOTCONST.SECTORCOUNT' in commands
    variables = (ROOT / 'Includes/Variables/Include.inc').read_text(encoding='utf-8')
    constants = (ROOT / 'Includes/Const/Include.inc').read_text(encoding='utf-8')
    assert re.search(r'Buffer\s+equ #983B', variables)
    assert re.search(r'SectorCount\s+equ #02\b', constants)
    spans = [item for item in source_map if item['slot'] == 4 and item['kind'] == 'typed_data'
             and START - 0x6000 <= item['offset']
             and item['offset'] + item['length'] <= START - 0x6000 + SIZE]
    types = structures()
    slots = []
    for slot, name in SLOTS:
        data = (ROOT / f'Tools/Disasm/Extracted/Active/{slot}_{name}.s.bin').read_bytes()
        start = entries[slot]['offset']
        assert entries[slot]['name'] == name and entries[slot]['length'] == len(data) == SIZE
        assert disk[start:start+SIZE] == data
        differences = [index for index, (a, b) in enumerate(zip(data, initial)) if a != b]
        if name == 'SAVE5':
            assert data == bytes(SIZE)
        else:
            assert differences == [3]
        ranges = sorted((x for x in source_map if x['slot'] == slot), key=lambda x:x['offset'])
        aliases = quantity_ranges(source_map, slot, data)
        # Сверка реальных инициализаторов слота и точной последовательности директив включения.
        unit = ROOT / f'Source/Files/{slot}_{name}.inc'
        includes = [(unit.parent / path).resolve() for path in
                    re.findall(r'^\s*(?:include|incbin)\s+"([^"]+)"', unit.read_text('utf-8'), re.M | re.I)]
        assert includes == [(ROOT / item['path']).resolve() for item in ranges]
        typed = [item for item in ranges if item['kind'] == 'typed_data']
        assert [(item['offset'], item['length']) for item in typed] == [
            (item['offset']-(START-0x6000), item['length']) for item in spans]
        block = bytearray()
        for item in ranges:
            assert item['offset'] == len(block)
            source = ROOT / item['path']
            if item['kind'] == 'typed_data':
                raw, _ = parse(source.read_text('utf-8'), types)
            else:
                if item not in aliases:
                    assert item['format'] == 'INITIAL_STATION_SAVE_TRANSFER_TRAILER'
                    assert (item['offset'], item['length']) == (0x1E3, 29)
                raw = source.read_bytes()
            assert len(raw) == item['length'] and sha256(raw).hexdigest() == item['sha256']
            block.extend(raw)
        assert bytes(block) == data
        assert sum(row['length'] for row in typed) == 479
        slots.append(dict(slot=slot, name=name, typed_bytes=479, transfer_trailer_bytes=29,
                          quantity_alias_bytes=sum(x['length'] for x in aliases),
                          all_zero=data == bytes(SIZE), differences_from_station=differences,
                          timer_low=data[3], semantic_validity_proved=False))
    result = dict(passed=True, total_cases=len(slots), transfer_start=START, transfer_size=SIZE,
                  source_map_sha256=sha256(source_bytes).hexdigest(), original_disk_sha256=manifest['sha256'],
                  typed_spans_per_slot=len(spans), slots=slots, unclassified_bytes_per_slot=0,
                  compared_published_sources=True, assembly_executed=False)
    (reports / 'SavedStateLayoutVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in result.items() if k != 'slots'}, indent=2))


if __name__ == '__main__':
    main()
