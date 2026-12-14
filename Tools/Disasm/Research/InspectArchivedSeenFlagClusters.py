"""Поиск машинных редакций семейств BIT/SET для отметок четырёх углов.

Документация: ../../../Docs/ClipCases.md#адреса-отметок-в-распакованных-редакциях
"""
from collections import Counter, defaultdict
from hashlib import sha256
import json
import re
from zipfile import ZipFile

from CheckMissionOfferArchivePresence import iter_packed_streams
from CheckStationFlightCycle import DISK, ROOT, payload
from skoolkit.simulator import Simulator
from skoolkit.simutils import A, F, PC, SP


BIT_LOAD = re.compile(rb'\x21(..)\xCB([\x46\x4e\x56\x5e\x66\x6e\x76\x7e])', re.S)


def sites(data):
    results = defaultdict(list)
    for match in BIT_LOAD.finditer(data):
        target = int.from_bytes(match[1], 'little')
        bit = (match[2][0] - 0x46) // 8
        edge = data[match.end():match.end() + 5]
        set_op = bytes((0xCB, 0xC6 + 8 * bit))
        following = 0 if edge.startswith(set_op) else 3 if edge[:1] == b'\xC2' and edge[3:5] == set_op else None
        if following is not None:
            results[target].append((match.start(), bit, following))
    return results


def identity(group):
    return tuple((offset - group[0][0], bit, following) for offset, bit, following in group)


def scan(data, signature):
    hits = []
    for target, group in sites(data).items():
        # Одинаковый адрес может принадлежать нескольким физическим копиям кода.
        for start in range(len(group) - len(signature) + 1):
            cluster = group[start:start + len(signature)]
            if identity(cluster) != signature:
                continue
            begin = cluster[0][0]
            finish = cluster[-1][0] + 7 + cluster[-1][2]
            hits.append(dict(target=target, file_offset=begin, last_site=cluster[-1][0],
                             matched_bits=dict(sorted(Counter(bit for _, bit, _ in cluster).items())),
                             matching_window_sha256=sha256(data[begin:finish]).hexdigest()))
    return sorted(hits, key=lambda row: row['file_offset'])


def inspect_image(data, signature):
    packed, count = [], 0
    for offset, codec, decoded in iter_packed_streams(data):
        count += 1
        hits = scan(decoded, signature)
        if hits:
            for hit in hits:
                hit['entry_initialization'] = check_packed_initialization(decoded, hit['target'])
            packed.append(dict(stream_offset=offset, codec=codec, matches=hits,
                               sha256=sha256(decoded).hexdigest()))
    return dict(sha256=sha256(data).hexdigest(), checked_streams=count,
                direct=scan(data, signature), packed=packed)


def check_packed_initialization(data, seen):
    block, size, first_code = seen + 1, seen - 0x24, seen - 0x1F
    little = lambda address: address.to_bytes(2, 'little')
    full = b'\xAF\x32' + little(block) + b'\x32' + little(size) + b'\x32' + little(seen)
    edge = b'\x3E\x01\x32' + little(block)
    entries = []
    for label, code, tail in (('polygon', full, b'\xE5\x78\x3D\x85'),
                               ('single_edge', edge, b'\x3A' + little(first_code) + b'\xFE\xF0')):
        raw = code + tail
        assert data.count(raw) == 1
        offset = data.index(raw)
        # Исполняется только непрерывное начало с абсолютными адресами полей, до ветвления.
        memory = bytearray(65536)
        memory[0x6000:0x6000 + len(code)] = code
        cpu = Simulator(memory)
        for value in range(256):
            memory[seen], memory[block], memory[size] = value, value ^ 0xA5, value ^ 0x5A
            cpu.registers[A], cpu.registers[F], cpu.registers[SP] = value ^ 0xFF, value, 0xBFFE
            cpu.run(start=0x6000, stop=0x6000 + len(code))
            expected = (0, 0, 0) if label == 'polygon' else (value, 1, value ^ 0x5A)
            assert (memory[seen], memory[block], memory[size]) == expected
            assert cpu.registers[SP] == 0xBFFE
            assert cpu.registers[PC] == 0x6000 + len(code)
        entries.append(dict(kind=label, offset=offset, bytes=code.hex(), following=tail.hex(),
                            profiles=256))
    return dict(block=block, size=size, first_code=first_code, entries=entries)


def inspect():
    current = [(slot, address, sites(payload(slot))[address])
               for slot, address in ((6, 0xC24F), (7, 0xDE39), (17, 0xCF07), (19, 0xCF07))]
    assert all(len(group) == 20 for _, _, group in current)
    signature = identity(current[0][2])
    assert all(identity(group) == signature for _, _, group in current)
    assert Counter(row[1] for row in signature) == {0: 5, 1: 5, 2: 5, 3: 5}
    action = payload(17)
    assert len(scan(action, signature)) == 1
    offset = current[2][2][0][0]
    changed = bytearray(action)
    changed[offset + 4] = 0x66
    assert not scan(changed, signature)

    original = inspect_image(DISK, signature)
    assert Counter(row['target'] for row in original['direct']) == {0xC24F: 1, 0xDE39: 1, 0xCF07: 2}
    archives = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    manifest = json.loads((archives / 'Manifest.json').read_bytes())
    members = []
    for archive in manifest['archives']:
        archive_path = ROOT / archive['path']
        assert sha256(archive_path.read_bytes()).hexdigest() == archive['sha256']
        with ZipFile(archive_path) as bundle:
            for entry in archive['members']:
                name = entry['name']
                if name.lower().endswith(('.scl', '.trd')):
                    result = inspect_image(bundle.read(name), signature)
                    assert result['sha256'] == entry['sha256']
                    members.append(dict(archive=archive_path.name, member=name, **result))
    assert len(members) == 11
    assert {row['member']: [(stream['stream_offset'], [m['target'] for m in stream['matches']])
                            for stream in row['packed']]
            for row in members if row['packed']} == {
                'AWAKEN_D.SCL': [(0x21236, [0x8E4F]), (0x24636, [0x992E])],
                'awk1.trd': [(0x74903, [0x912E])],
                'CITY53.SCL': [(0x324F1, [0x8E4F]), (0x358F1, [0x992E])]}
    return dict(passed=True, original=original, members=members, normalized_locations=signature,
                current_signatures=[dict(slot=slot, target=target, locations=group)
                                    for slot, target, group in current],
                altered_BIT4_control_rejected=True, unrelated_writers_and_consumers_excluded=False,
                native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ArchivedSeenFlagClustersInspection.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Найдены пять распакованных копий обработчиков с тремя прежними адресами отметок')
