"""Именованные обращения к NEWS и TNEWS, без переноса архивной логики в текущую игру."""
from hashlib import sha256
import json
import re
from zipfile import ZipFile

from CheckControlsArchivedHyperEffect import read_entry
from CheckIntro import ROOT
from CheckMissionOfferArchivePresence import find_all, iter_packed_streams
from CheckStationFlightCycle import DISK, ENTRIES
from ArchivedSourceInventory import load_sources
from InspectUnresolvedAuthorSymbols import inspect as inspect_storm_symbols


def inspect_text_records(lines):
    """Подтверждает границы трёх записей и состав директив DB в TNEWS."""
    db = (b' \x05g', b'\x06\x81\x05g')
    chunks = []
    records = []
    for line in lines:
        prefix, = [candidate for candidate in db if line.startswith(candidate)]
        operand = line[len(prefix):]
        if operand == b'ET':
            records.append(chunks)
            chunks = []
            continue
        literal = re.fullmatch(rb'"([^"\x00-\x1f]+)"(,ET)?', operand)
        assert literal, line.hex()
        chunks.append(literal[1])
        if literal[2]:
            records.append(chunks)
            chunks = []
    assert not chunks and [len(record) for record in records] == [0, 1, 5]
    return [dict(index=index, literal_fragments=len(record),
                 literal_bytes=sum(map(len, record)), explicit_ET_terminator=True)
            for index, record in enumerate(records)]


def inspect_machine_consumer(text_lines):
    old_tail = re.compile(rb'\x3a(..)\x21(..)\xc3(..)', re.S)
    selectors = {0x98BF, 0x9C3D, 0x9C3F, 0x9C41}
    selector_word = b'(?:' + b'|'.join(re.escape(value.to_bytes(2, 'little'))
                                      for value in sorted(selectors)) + b')'
    read_direct = rb'\x3a' + selector_word
    read_hl = rb'\x21' + selector_word + rb'\x7e'
    text_pointer = rb'\x21..'
    separator = rb'.{0,6}?'
    transfer = separator + rb'[\xcd\xc3]..'
    alternative_tails = {
        'selector_then_text': read_direct + separator + text_pointer + transfer,
        'text_then_selector': text_pointer + separator + read_direct + transfer,
        'selector_via_HL': read_hl + separator + text_pointer + transfer,
    }
    alternative_tails = {name: re.compile(rb'(?=(' + signature + rb'))', re.S)
                         for name, signature in alternative_tails.items()}
    old_prefix = re.compile(rb'\x21\x00\x00\xcd..\x3e\x01\x32..\x3a..\x21..\xc3..', re.S)
    lower = bytes(range(256)).decode('cp866').lower().encode('cp866')
    fragments = [re.search(rb'"([^"]+)"', line)[1] for line in text_lines]
    assert len(fragments) == 6

    def scan(data):
        return dict(tails=[dict(offset=m.start(), words=operands)
                           for m in old_tail.finditer(data)
                           if (operands := [int.from_bytes(raw, 'little') for raw in m.groups()])[0] in selectors],
                    prefixes=[m.start() for m in old_prefix.finditer(data)],
                    alternatives=[dict(form=name, offset=m.start(), sequence=m[1].hex())
                                  for name, pattern in alternative_tails.items() for m in pattern.finditer(data)],
                    text_offsets=[list(find_all(data.translate(lower), text.translate(lower)))
                                  for text in fragments])

    control = bytes.fromhex('210000 CD0010 3E01 320038 3A419C 210084 C30085')
    assert scan(control)['tails'] == [dict(offset=11, words=[0x9C41, 0x8400, 0x8500])]
    assert scan(control)['prefixes'] == [0]
    assert not scan(control[:-1])['prefixes']
    assert scan(fragments[0].translate(lower))['text_offsets'][0] == [0]
    variants = (('selector_then_text', '3A419C 000000000000 210084 000000000000 CD0085'),
                ('text_then_selector', '210084 F5 3A419C F1 C30085'),
                ('selector_via_HL', '21419C 7E F5 210084 F1 CD0085'))
    for name, raw in variants:
        fixture = bytes.fromhex(raw)
        assert dict(form=name, offset=0, sequence=fixture.hex()) in scan(fixture)['alternatives']
        assert not scan(fixture[:-1])['alternatives']

    images = [('original.trd', DISK)]
    for archive_path in sorted((ROOT / 'Tools/Disasm/Research/References/AuthorArchives').glob('*.zip')):
        with ZipFile(archive_path) as archive:
            images.extend((name, archive.read(name)) for name in archive.namelist()
                          if name.lower().endswith(('.trd', '.scl')))
    results = []
    def inspect_packed(data, remaining_depth):
        if not remaining_depth:
            return 0, 0
        current_count = nested_count = 0
        for _, _, expanded in iter_packed_streams(data):
            current_count += 1
            hits = scan(expanded)
            assert not (hits['tails'] or hits['prefixes'] or hits['alternatives'] or any(hits['text_offsets']))
            children, descendants = inspect_packed(expanded, remaining_depth - 1)
            nested_count += children + descendants
        return current_count, nested_count

    for name, image in images:
        direct = scan(image)
        stream_count, nested = inspect_packed(image, 3)
        results.append(dict(member=name, sha256=sha256(image).hexdigest(), direct=direct,
                            decoded_streams=stream_count, nested_streams=nested))
    assert len(results) == 12 and sum(row['decoded_streams'] for row in results) == 144
    assert sum(row['nested_streams'] for row in results) == 25
    assert all(not row['direct']['prefixes'] for row in results)
    functions = json.loads((ROOT / 'Tools/Disasm/Reports/Functions.json').read_bytes())
    consumer = next(row for row in functions if row['path'] == 'Source/Station/PrintDecodedMessage.asm')
    assert (consumer['slot'], consumer['offset'], consumer['address']) == (4, 0x1122, 0x6E76)
    current_offset = ENTRIES[4]['offset'] + consumer['offset']
    assert [(row['member'], hit) for row in results for hit in row['direct']['tails']] == [
        ('original.trd', dict(offset=current_offset, words=[0x98BF, 0xE262, 0xA37A])),
        ('AWAK_SDC.SCL', dict(offset=0x3FB3, words=[0x98BF, 0xE262, 0xA37A])),
    ]
    assert [(row['member'], hit) for row in results for hit in row['direct']['alternatives']] == [
        (name, dict(form='selector_then_text', offset=offset, sequence='3abf982162e2c37aa3'))
        for name, offset in (('original.trd', current_offset), ('AWAK_SDC.SCL', 0x3FB3))
    ]
    text_matches = [(row['member'], [len(offsets) for offsets in row['direct']['text_offsets']])
                    for row in results if any(row['direct']['text_offsets'])]
    assert text_matches == [('awk6.trd', [1] * len(fragments))]
    return dict(images=results, selector_addresses=sorted(selectors), current_tail_pc=consumer['address'],
                current_tail_context='STATIONF PrintDecodedMessage', cp866_case_insensitive=True,
                alternative_tail_spacing_bytes=[0, 6], maximum_decoding_depth=3,
                alternative_tail_control_forms=[name for name, _ in variants],
                control_prefix_and_text_detected=True, other_tails_and_indirect_readers_excluded=False)


def main():
    archive_path = ROOT / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenSources.zip'
    digest = sha256(archive_path.read_bytes()).hexdigest()
    assert digest == 'd3a9efb3b7d4dbd9a2c44f5ed4d43801723a2a9f6393e7266c7ebb57c6c3647b'
    hits = {'NEWS': [], 'TNEWS': []}
    sources, _, _ = load_sources()
    checked = len(sources)
    for source in sources:
        for line_number, line in enumerate(source['content'].split(b'\r'), 1):
            for identifier in hits:
                pattern = rb'(?<![A-Z0-9_])' + identifier.encode('ascii') + rb'(?![A-Z0-9_])'
                if re.search(pattern, line, re.I):
                    hits[identifier].append(dict(member=source['member'], slot=source['slot'],
                        name=source['name'], line=line_number, raw_line_hex=line.hex()))
    with ZipFile(archive_path) as archive:
        image = archive.read('awk6.trd')
        _, panel, _ = read_entry(image, b'OBR     a')
        _, texts, _ = read_entry(image, b'DATAT   a')
        _, procedures, _ = read_entry(image, b'DOPPROC a')

    # Проверяем все именованные употребления, включая объявления и листинг символов.
    assert checked == 129
    assert [(x['member'], x['slot']) for x in hits['NEWS']] == [
        ('awk1.trd', 49), ('awk1.trd', 63), ('awk4.trd', 33), ('awk4.trd', 60),
        ('awk6.trd', 52), ('awk6.trd', 56)]
    assert [(x['member'], x['slot']) for x in hits['TNEWS']] == [
        ('awk6.trd', 52), ('awk6.trd', 57)]
    lines = panel.split(b'\r')
    entry = lines.index(b'WNEWS_')
    sequence = lines[entry:entry + 8]
    # Проверяем исходный хвост LD A,(NEWS), LD HL,TNEWS, JP LIST в токенизированном тексте.
    assert sequence[5:] == [b'\x06\x8c\x05 \x06\x83\x03~,(NEWS)',
                            b'\x06\x8c\x05 \x06\x83\x03\x8c,TNEWS',
                            b'\x06\x8c\x053\x06\x83LIST']
    text_lines = texts.split(b'\r')
    table = text_lines.index(b'TNEWS')
    assert text_lines[table + 1] == b' \x05gET'
    assert text_lines[table + 2] == b' \x05g"' + 'Новостей нет.'.encode('cp866') + b'",ET'
    assert 'Федерацию напала враждебная расса '.encode('cp866') in text_lines[table + 4]
    assert text_lines[table + 8:table + 10] == [b'', b'THIDE']
    text_records = inspect_text_records(text_lines[table + 1:table + 8])
    proc_lines = procedures.split(b'\r')
    list_index = proc_lines.index(b'LIST')
    flist_index = proc_lines.index(b'FLIST')
    assert proc_lines[list_index + 3] == b'\x06\x8c\x054 FLIST:\x053Outtxt'
    assert proc_lines[flist_index + 4] == b'RAZD\x06\x88\x05 \x06\x83\x03~,ET'
    # Проверка остальных структурированных исходников, отдельно от обычных текстов.
    storm = inspect_storm_symbols({"NEWS", "TNEWS"})
    assert len(storm["mentions"]) == 1
    occurrence = storm["mentions"][0]
    assert (occurrence["member"], occurrence["slot"], occurrence["kind"], occurrence["name"]) == (
        "awk2.trd", 48, "definition", "NEWS")
    report = dict(passed=True, method='recognized_tokenized_plain_and_structured_STORM_source_inspection',
                  archive_sha256=digest, active_source_entries_checked=checked,
                  total_text_and_storm_sources_checked=checked+storm["source_entries"],
                  structured_storm_inspection=storm,
                  identifier_occurrences=hits, historical_first_byte_consumer='awk6.trd:OBR.a:WNEWS_',
                  consumer_source_hex=[line.hex() for line in sequence],
                  consumer_first_line=entry + 1, text_table='awk6.trd:DATAT.a:TNEWS',
                  text_table_first_line=table + 1,
                  text_table_prefix_hex=[line.hex() for line in text_lines[table:table + 8]],
                  historical_literal_text_records=text_records,
                  list_dispatch_source_line=list_index + 4, flist_separator_source_line=flist_index + 5,
                  machine_tail_and_text_search=inspect_machine_consumer(text_lines[table + 2:table + 8]),
                  named_body_field_consumers_found=False,
                  numeric_or_aliased_references_excluded=False,
                  current_game_consumer_proved=False,
                  compiled_historical_consumer_proved=False,
                  assembly_executed=False, native_execution=False)
    output = ROOT / 'Tools/Disasm/Reports/ArchivedNewsReferences.json'
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Проверены 129 текстов и 31 STORM. Найдено пятое объявление NEWS, новых читателей тела нет, прежний архивный читатель первого байта сохранён.')


if __name__ == '__main__':
    main()
