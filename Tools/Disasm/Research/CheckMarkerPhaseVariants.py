"""Поиск фаз маркеров без требования полного совпадения конечных пар.

Документация: ../../../Docs/MapMarkerSprites.md#поиск-вариантов-конечных-пар
"""
from hashlib import sha256
import json
import re
from zipfile import ZipFile

from CheckMissionOfferArchivePresence import iter_packed_streams
from CheckStationFlightCycle import DISK, ROOT, payload
from MarkerSpriteTables import RESOURCES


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


def inspect(data, assets):
    result = dict(sha256=sha256(data).hexdigest(), bytes=len(data),
                  direct=marker_matches(data, assets), packed=[], stream_count=0)
    for offset, codec, expanded in iter_packed_streams(data):
        result['stream_count'] += 1
        hits = marker_matches(expanded, assets)
        if hits:
            result['packed'].append(dict(offset=offset, codec=codec,
                expanded_sha256=sha256(expanded).hexdigest(), matches=hits))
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

    original = inspect(DISK, assets)
    assert len(original['direct']) == 7 and not original['packed']
    archives = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    members = []
    for bundle in sorted(archives.glob('*.zip')):
        with ZipFile(bundle) as archive:
            for member in archive.namelist():
                if member.lower().endswith(('.scl', '.trd')):
                    members.append(dict(archive=bundle.name, member=member,
                                        **inspect(archive.read(member), assets)))
    assert len(members) == 11
    hits = []
    for image in (original, *members):
        hits.extend(image['direct'])
        for stream in image['packed']:
            hits.extend(stream['matches'])
    return dict(passed=True, original=original, members=members, phase_matches=len(hits),
        compact_matches=sum(hit['layout'] == '14' for hit in hits),
        nonzero_tail_matches=sum(any(pair != '0000' for pair in hit['tails']) for hit in hits),
        changed_tail_and_compact_controls=2 * len(assets), assembly_executed=False)


if __name__ == '__main__':
    result = check()
    (ROOT / 'Tools/Disasm/Reports/MarkerPhaseVariantsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: value for key, value in result.items() if key not in ('original', 'members')}))
