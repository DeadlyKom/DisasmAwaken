"""Поиск изменённых записей миссий по внутренним и внешним признакам.

Документация: ../../../Docs/MissionOffer.md#поиск-записей-с-другими-промежуточными-словами
"""

from hashlib import sha256
import json
import re
from zipfile import ZipFile

from CheckMissionOfferArchivePresence import iter_packed_streams
from CheckStationFlightCycle import DISK, ENTRIES, ROOT, payload


OFFER_START, OFFER_SIZE = 0x38B0, 16
SAVE_OFFER_START = 0x75
CONTEXT = 12


def build_patterns(station):
    start, end = OFFER_START, OFFER_START + OFFER_SIZE
    offer = station[start:end]
    return {
        'inner': (offer[:4], 8, offer[12:], 0),
        'outer': (station[start - CONTEXT:start], 16, station[end:end + CONTEXT], CONTEXT),
    }


def find_variants(data, patterns):
    found = {}
    for kind, (left, size, right, shift) in patterns.items():
        expression = re.compile(b'(?=' + re.escape(left) + b'.{%d}' % size + re.escape(right) + b')', re.S)
        matches = [match.start() + shift for match in expression.finditer(data)]
        for offset in matches:
            found.setdefault(offset, []).append(kind)
    return [dict(offset=offset, record=data[offset:offset + OFFER_SIZE].hex(), matched_anchors=anchors)
            for offset, anchors in sorted(found.items())]


def find_generator_stages(data):
    """Ищет независимые части генератора со свободными абсолютными адресами."""
    prepare = re.compile(
        rb'\x2A(?P<key1>..)\x22(?P<destination1>..)\xED\x5B(?P<key2>..)\xED\x53..\xCD..'
        rb'\x22(?P<destination2>..)\xAF\x32(?P<message>..)\xD9\x0A\xCB\x3F\xCB\x3F\xCB\x3F'
        rb'\xFE\x00\xCA..\x32(?P<tonnage>..)', re.S)
    reward = re.compile(
        rb'\xED\x5B(?P<key1>..)\xED\x4B(?P<key2>..)\xD9'
        rb'\xED\x5B(?P<destination1>..)\xED\x4B(?P<destination2>..)\xCD..'
        rb'\x26\x00\x6F\x11\x14\x00\xCD(?P<multiply>..)\x26\x00'
        rb'\x3A(?P<tonnage>..)\x6F\xCD(?P=multiply)\xED\x53(?P<reward>..)', re.S)
    found = []
    for name, pattern, fields in (('tonnage_and_key', prepare, {'message': 15, 'tonnage': 14}),
                                  ('reward', reward, {'reward': 12, 'tonnage': 14})):
        for match in pattern.finditer(data):
            operands = {field: int.from_bytes(value, 'little') for field, value in match.groupdict().items()}
            base = operands['destination1']
            if operands['key2'] - operands['key1'] != 2 or operands['destination2'] - base != 2:
                continue
            if any(operands[field] - base != shift for field, shift in fields.items()):
                continue
            found.append(dict(stage=name, offset=match.start(), record_address=base, operands=operands))
    return sorted(found, key=lambda row: row['offset'])


def inspect_image(image, patterns):
    packed = []
    packed_generator_stages = []
    stream_count = 0
    for offset, codec, data in iter_packed_streams(image):
        stream_count += 1
        matches = find_variants(data, patterns)
        if matches:
            packed.append(dict(stream_offset=offset, codec=codec, sha256=sha256(data).hexdigest(),
                               matches=matches))
        if stages := find_generator_stages(data):
            packed_generator_stages.append(dict(stream_offset=offset, codec=codec, stages=stages))
    return dict(sha256=sha256(image).hexdigest(), direct=find_variants(image, patterns),
                decoded_streams=stream_count, packed=packed, generator_stages=find_generator_stages(image),
                packed_generator_stages=packed_generator_stages)


def inspect():
    station = payload(4)
    patterns = build_patterns(station)
    offer = station[OFFER_START:OFFER_START + OFFER_SIZE]
    assert offer == bytes.fromhex('394b06000000000000000000e8030f01')
    left, _, right, _ = patterns['outer']
    first_change = offer[:4] + bytes.fromhex('5678123401020304') + offer[12:]
    other_offer = bytes.fromhex('31418876') + first_change[4:12] + bytes.fromhex('F4010800')
    assert find_variants(left + first_change + right, patterns) == [
        dict(offset=CONTEXT, record=first_change.hex(), matched_anchors=['inner', 'outer'])]
    assert find_variants(left + other_offer + right, patterns) == [
        dict(offset=CONTEXT, record=other_offer.hex(), matched_anchors=['outer'])]
    assert find_variants(first_change, patterns) == [
        dict(offset=0, record=first_change.hex(), matched_anchors=['inner'])]
    assert not find_variants(left + other_offer + right[:-1], patterns)
    generator = station[0x4C14:0x4C74]
    fixture = bytearray(generator)
    for shift in (0, 2, 12, 14, 15):
        fixture = fixture.replace((0x98B0 + shift).to_bytes(2, 'little'),
                                  (0xA500 + shift).to_bytes(2, 'little'))
    stages = find_generator_stages(fixture)
    assert [(row['stage'], row['offset'], row['record_address']) for row in stages] == [
        ('tonnage_and_key', 0, 0xA500), ('reward', 0x2D, 0xA500)]
    unrelated_operand = bytearray(fixture)
    message = unrelated_operand.index(bytes.fromhex('32 0F A5'))
    unrelated_operand[message + 1] = 0x0B
    assert [row['stage'] for row in find_generator_stages(unrelated_operand)] == ['reward']

    original = inspect_image(DISK, patterns)
    original_slots = []
    for slot in (4, *range(11, 17)):
        file_offset = OFFER_START if slot == 4 else SAVE_OFFER_START
        entry = ENTRIES[slot]
        image_offset = entry['offset'] + file_offset
        record = payload(slot)[file_offset:file_offset + OFFER_SIZE]
        assert DISK[image_offset:image_offset + OFFER_SIZE] == record
        assert record == (bytes(OFFER_SIZE) if slot == 15 else offer)
        original_slots.append(dict(slot=slot, name=entry['name'], file_offset=file_offset,
                                   disk_offset=image_offset, record=record.hex()))
    assert [row['offset'] for row in original['direct']] == [
        row['disk_offset'] for row in original_slots if row['slot'] != 15]
    assert not original['packed']

    archives = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    manifest = json.loads((archives / 'Manifest.json').read_bytes())
    members = []
    for row in manifest['archives']:
        path = ROOT / row['path']
        assert sha256(path.read_bytes()).hexdigest() == row['sha256']
        with ZipFile(path) as bundle:
            for member in row['members']:
                name = member['name']
                if name.lower().endswith(('.scl', '.trd')):
                    image = bundle.read(name)
                    result = inspect_image(image, patterns)
                    assert len(image) == member['bytes'] and result['sha256'] == member['sha256']
                    members.append(dict(archive=path.name, member=name, **result))
    assert len(members) == 11
    has_variant = [row for row in members if row['direct'] or row['packed']]
    assert [row['member'] for row in has_variant] == ['AWAK_SDC.SCL']
    assert len(has_variant[0]['direct']) == 6 and not has_variant[0]['packed']
    for row in [*original['direct'], *has_variant[0]['direct']]:
        assert row['record'] == offer.hex() and row['matched_anchors'] == ['inner', 'outer']
    assert all(not row['packed_generator_stages'] for row in (original, *members))
    assert [(row['stage'], row['offset'], row['record_address']) for row in original['generator_stages']] == [
        ('tonnage_and_key', ENTRIES[4]['offset'] + 0x4C14, 0x98B0),
        ('reward', ENTRIES[4]['offset'] + 0x4C41, 0x98B0),
    ]
    assert [row['member'] for row in members if row['generator_stages']] == ['AWAK_SDC.SCL']
    assert [(row['stage'], row['record_address'], row['operands'])
            for row in has_variant[0]['generator_stages']] == [
        (row['stage'], row['record_address'], row['operands']) for row in original['generator_stages']]
    return dict(passed=True, field_span=[4, 12], exact_record=offer.hex(),
                patterns={name: dict(left=left.hex(), gap=gap, right=right.hex(), record_shift=shift)
                          for name, (left, gap, right, shift) in patterns.items()},
                controls=dict(nonzero_middle=first_change.hex(), different_outer_record=other_offer.hex(),
                              record_without_context=True, truncated_context_rejected=True,
                              relocated_generator_detected=True, unrelated_destination_rejected=True),
                original_slots=original_slots, original=original, members=members,
                decoded_streams=sum(row['decoded_streams'] for row in (original, *members)),
                both_contexts_changed_not_covered=True, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/MissionOfferRecordVariantsInspection.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f"Проверены 12 образов и {result['decoded_streams']} распакованных потоков")
