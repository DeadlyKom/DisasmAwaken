"""Поиск фаз маркеров без требования полного совпадения конечных пар.

Документация: ../../../Docs/MapMarkerSprites.md#поиск-вариантов-конечных-пар
"""
from collections import defaultdict
from hashlib import sha256
import json
import re
from zipfile import ZipFile

from CheckMissionOfferArchivePresence import find_all, iter_packed_streams
from CheckStationFlightCycle import DISK, ROOT, payload
from MarkerSpriteTables import RESOURCES


def partial_marker_matches(data, assets):
    matches = []
    for name, asset in assets.items():
        candidates = defaultdict(set)
        for phase in range(8):
            visible = asset[phase * 16:phase * 16 + 14]
            for offset in find_all(data, visible):
                for stride in range(14, 33):
                    start = offset - phase * stride
                    if 0 <= start and start + 7 * stride + 14 <= len(data):
                        candidates[start, stride].add(phase)
        for (offset, stride), phases in sorted(candidates.items()):
            if len(phases) >= 5:
                matches.append(dict(name=name, offset=offset, stride=stride, phases=sorted(phases)))
    return matches


def marker_matches(data, assets):
    matches = []
    for name, asset in assets.items():
        rows = [asset[offset:offset + 14] for offset in range(0, 128, 16)]
        phase_pattern = re.compile(b''.join(re.escape(row) + b'..' for row in rows), re.S)
        for match in phase_pattern.finditer(data):
            tails = [match[0][offset:offset + 2].hex() for offset in range(14, 128, 16)]
            matches.append(dict(name=name, layout='16', offset=match.start(), tails=tails))
        packed_pattern = re.compile(re.escape(b''.join(rows)))
        for match in packed_pattern.finditer(data):
            matches.append(dict(name=name, layout='14', offset=match.start(), tails=[]))
    return matches


def one_byte_rows(assets):
    patterns = []
    for name, asset in assets.items():
        assert asset[1:14:2] == bytes(7)
        rows = asset[:14:2]
        for shift in range(-7, 8):
            if shift < 0 and any(row % (1 << -shift) for row in rows):
                continue
            shifted = [row << shift if shift >= 0 else row >> -shift for row in rows]
            if max(shifted) <= 255:
                patterns.append((name, shift, bytes(shifted)))
    return patterns


def inspect_compact_rows(data, patterns, assets):
    matches = []
    nested_phase_matches = []
    streams_by_depth = [0, 0, 0]

    def visit(current, path):
        if len(path) > 1:
            full = marker_matches(current, assets)
            partial = partial_marker_matches(current, assets)
            if full or partial:
                nested_phase_matches.append(dict(path=path, full=full, partial=partial))
        for name, shift, rows in patterns:
            for offset in find_all(current, rows):
                context_start = max(0, offset - 25)
                context = current[context_start:offset + 15]
                upper_start = offset - 1 - 8 * (32 + 3)
                upper = current[upper_start:upper_start + 32] if upper_start >= 0 else b''
                matches.append(dict(name=name, shift=shift, offset=offset, path=path,
                                    rows=rows.hex(), context_offset=context_start,
                                    context_hex=context.hex(), upper_case_candidate=upper.hex()))
        if len(path) < len(streams_by_depth):
            for offset, codec, expanded in iter_packed_streams(current):
                streams_by_depth[len(path)] += 1
                visit(expanded, [*path, dict(offset=offset, codec=codec)])

    visit(data, [])
    return dict(matches=matches, streams_by_depth=streams_by_depth,
                nested_phase_matches=nested_phase_matches)


def inspect(data, assets):
    result = dict(sha256=sha256(data).hexdigest(), bytes=len(data),
                  direct=marker_matches(data, assets), packed=[], stream_count=0,
                  partial_direct=partial_marker_matches(data, assets), partial_packed=[])
    for offset, codec, expanded in iter_packed_streams(data):
        result['stream_count'] += 1
        hits = marker_matches(expanded, assets)
        if hits:
            result['packed'].append(dict(offset=offset, codec=codec,
                expanded_sha256=sha256(expanded).hexdigest(), matches=hits))
        partial = partial_marker_matches(expanded, assets)
        if partial:
            result['partial_packed'].append(dict(offset=offset, codec=codec, matches=partial))
    return result


def check():
    karta = payload(7)
    assets = {name: karta[address - 0xC000:address - 0xC000 + 128]
              for name, address in RESOURCES}
    for name, asset in assets.items():
        assert len(asset) == 128
        assert all(asset[offset:offset + 2] == bytes(2) for offset in range(14, 128, 16))
        changed = bytearray(asset)
        changed[14:16] = b'\xA5\x5A'
        assert marker_matches(changed, {name: asset}) == [
            dict(name=name, layout='16', offset=0, tails=['a55a'] + ['0000'] * 7)]
        compact = b''.join(asset[offset:offset + 14] for offset in range(0, 128, 16))
        assert marker_matches(compact, {name: asset}) == [
            dict(name=name, layout='14', offset=0, tails=[])]
        # Шаг изменён, нулевая и ещё две фазы повреждены в проверочной копии.
        sample = bytearray(b''.join(asset[offset:offset + 16] + b'\xAA' * 4
                                    for offset in range(0, 128, 16)))
        for phase in (0, 3, 5):
            sample[phase * 20] ^= 1
        assert partial_marker_matches(sample, {name: asset}) == [
            dict(name=name, offset=0, stride=20, phases=[1, 2, 4, 6, 7])]
        sample[20] ^= 1
        assert not partial_marker_matches(sample, {name: asset})

    row_patterns = one_byte_rows(assets)
    assert len(row_patterns) == 18
    for name, shift, rows in row_patterns:
        control = b'\xA5' + rows + b'\x5A'
        hits = inspect_compact_rows(control, row_patterns, assets)['matches']
        assert [(hit['name'], hit['shift'], hit['offset']) for hit in hits] == [(name, shift, 1)]

    original = inspect(DISK, assets)
    compact_images = {'original.trd': inspect_compact_rows(DISK, row_patterns, assets)}
    assert len(original['direct']) == 7 and not original['packed']
    archives = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    members = []
    for bundle in sorted(archives.glob('*.zip')):
        with ZipFile(bundle) as archive:
            for member in archive.namelist():
                if member.lower().endswith(('.scl', '.trd')):
                    data = archive.read(member)
                    members.append(dict(archive=bundle.name, member=member,
                                        **inspect(data, assets)))
                    assert member not in compact_images
                    compact_images[member] = inspect_compact_rows(data, row_patterns, assets)
    assert len(members) == 11
    hits = []
    for image in (original, *members):
        hits.extend(image['direct'])
        for stream in image['packed']:
            hits.extend(stream['matches'])
        expected = [dict(name=hit['name'], offset=hit['offset'], stride=int(hit['layout']), phases=list(range(8)))
                    for hit in image['direct']]
        assert image['partial_direct'] == expected
        expected_streams = [dict(offset=stream['offset'], codec=stream['codec'], matches=[
            dict(name=hit['name'], offset=hit['offset'], stride=int(hit['layout']), phases=list(range(8)))
            for hit in stream['matches']]) for stream in image['packed']]
        assert image['partial_packed'] == expected_streams

    row_hits = [(name, hit) for name, image in compact_images.items() for hit in image['matches']]
    assert sum(image['streams_by_depth'][0] for image in compact_images.values()) == 144
    assert sum(sum(image['streams_by_depth'][1:]) for image in compact_images.values()) == 25
    assert not any(image['nested_phase_matches'] for image in compact_images.values())
    assert len(row_hits) == 7
    assert {(name, tuple(part['offset'] for part in hit['path']), hit['offset']) for name, hit in row_hits} == {
        ('awk1.trd', (), 0x4D9D), ('awk3.trd', (), 0x4D9D), ('awk4.trd', (), 0x4D9D),
        ('awk6.trd', (), 0x4D9D), ('AWAKEN_D.SCL', (0x1C836, 0), 0x271),
        ('AWAKEN_D.SCL', (0x2E59E, 0xF31), 0x271), ('CITY53.SCL', (0x3F859, 0xF31), 0x271),
    }
    # Три соседних восьмибайтовых глифа и сам знак совпадают у всех семи копий.
    glyphs = bytes.fromhex('00001C2424244400 0000446C54444400 000044447C444400 0000384444443800')
    upper_glyphs = bytes.fromhex('001C242424244400 00446C5444444400 0044447C44444400 0038444444443800')
    for name, hit in row_hits:
        assert (hit['name'], hit['shift']) == ('Cursor', 0)
        context = bytes.fromhex(hit['context_hex'])
        assert context[:32] == glyphs
        next_glyph = bytes.fromhex('0000586444444400' if name.endswith('.trd') else '00007C4444444400')
        assert context[32:40] == next_glyph
        assert bytes.fromhex(hit['upper_case_candidate']) == upper_glyphs
        upper_round = upper_glyphs[24:]
        assert upper_round[4] == upper_round[5] == 0x44
        assert upper_round[:1] + b'\0' + upper_round[1:4] + upper_round[5:] == glyphs[24:]
        hit['aligned_glyph_index'] = 78
        hit['font_alignment_offset'] = hit['offset'] - 78 * 8 - 1
        hit['upper_case_glyph_index'] = 46
        hit['upper_case_glyph_offset'] = hit['offset'] - 1 - 32 * 8

    return dict(passed=True, original=original, members=members, phase_matches=len(hits),
        compact_matches=sum(hit['layout'] == '14' for hit in hits),
        nonzero_tail_matches=sum(any(pair != '0000' for pair in hit['tails']) for hit in hits),
        partial_search_stride_range=[14, 32], partial_search_minimum_phases=5,
        partial_search_accepts_changed_phase_zero=True, partial_search_additional_matches=0,
        one_byte_rows_search=dict(patterns=len(row_patterns), hits=len(row_hits),
                                  all_hits_have_glyph_neighbors=True, images=compact_images),
        changed_tail_and_compact_controls=2 * len(assets), assembly_executed=False)


if __name__ == '__main__':
    result = check()
    (ROOT / 'Tools/Disasm/Reports/MarkerPhaseVariantsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=result['passed'], phase_matches=result['phase_matches'],
                          single_byte_row_matches=result['one_byte_rows_search']['hits'])))
