"""Поиск машинных редакций семейств BIT/SET для отметок четырёх углов.

Документация: ../../../Docs/ClipCases.md#адреса-отметок-в-распакованных-редакциях
"""
from collections import Counter, defaultdict
from hashlib import sha256
import json
import re
from zipfile import ZipFile

from ArchivedSourceInventory import ARCHIVE
from CheckControlsArchivedHyperEffect import read_entry
from CheckMissionOfferArchivePresence import iter_packed_streams
from CheckStationFlightCycle import DISK, ROOT, payload
from skoolkit.simulator import Simulator
from skoolkit.simutils import A, D, E, F, PC, SP, get_registers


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
                hit['entry_initialization'] = check_entry_initialization(decoded, hit['target'])
                hit['corner_write_gates'] = check_corner_write_gates(decoded, hit['target'] + 1)
            packed.append(dict(stream_offset=offset, codec=codec, matches=hits,
                               sha256=sha256(decoded).hexdigest()))
    return dict(sha256=sha256(data).hexdigest(), checked_streams=count,
                direct=scan(data, signature), packed=packed)


def check_entry_initialization(data, seen):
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


def check_corner_write_gates(data, block):
    prefix = b'\x3A' + block.to_bytes(2, 'little') + b'\xA7\xC0\x11'
    offsets = [match.start() for match in re.finditer(re.escape(prefix), data)]
    assert len(offsets) == 4 and offsets == [offsets[0] + index * 11 for index in range(4)]
    entries = []
    shared_target = None
    # Каждая ветвь исполняется до собственного RET или входа общего писателя.
    memory = bytearray(65536)
    stack, return_address, cpu_entry = 0xBFFE, 0x3FFF, 0x6000
    memory[stack:stack + 2] = return_address.to_bytes(2, 'little')
    cpu = Simulator(memory)
    for offset, (x, y) in zip(offsets, ((0, 0), (255, 0), (0, 95), (255, 95)), strict=True):
        raw = data[offset:offset + 11]
        assert raw[:9] == prefix + bytes((x, y, 0xC3))
        target = int.from_bytes(raw[9:11], 'little')
        if shared_target is None:
            shared_target = target
        assert target == shared_target
        memory[cpu_entry:cpu_entry + len(raw)] = raw
        for value in range(256):
            memory[block] = value
            cpu.registers[:] = get_registers(dict(SP=stack, PC=cpu_entry, DE=0x1234, AF=0x55FF), None, False)
            registers = cpu.registers
            stop = return_address if value else target
            for _ in range(5):
                cpu.run()
                if registers[PC] == stop:
                    break
            assert registers[PC] == stop
            assert registers[SP] == stack + (2 if value else 0)
            assert tuple(registers[index] for index in (D, E)) == ((0x12, 0x34) if value else (y, x))
            flags = 0x10 | (value & 0xA8) | (0 if value else 0x40)
            flags |= 0 if value.bit_count() % 2 else 0x04
            assert (registers[A], registers[F]) == (value, flags)
            assert memory[block] == value
        entries.append(dict(offset=offset, x=x, y=y, code=raw.hex()))
    return dict(block=block, entries=entries, shared_writer=shared_target,
                profiles=256 * len(entries), shared_writer_executed=False)


def inspect_s3d_direct(disk, current, signature):
    origin, older, _ = read_entry(disk, b'S3D.C   C')
    assert origin == 0xC000
    seen = 0xC24F
    entries = []
    for name, data, expected_first, expected_clear in (
            ('awk2.trd:S3D.C', older, 0xDD57, 0xDCD4), ('Awakenv02:D3D', current, 0xE1FB, 0xE178)):
        group = sites(data)[seen]
        assert len(group) == 20 and identity(group) == signature
        addresses = [origin + offset for offset, _, _ in group]
        assert addresses[0] == expected_first
        assert addresses == [origin + m.start() for m in re.finditer(rb'\x21\x4F\xC2', data)]
        assert [origin + m.start() for m in re.finditer(rb'\x32\x4F\xC2', data)] == [expected_clear]
        assert b'\x3A\x4F\xC2' not in data
        assert data[seen - origin:seen - origin + 2] == bytes(2)
        init = check_entry_initialization(data, seen)
        entries.append(dict(file=name, original_sha256=sha256(data).hexdigest(), seen=seen,
                            BIT_SET_addresses=addresses, literal_byte_clear=expected_clear,
                            entry_initialization=init))
    assert {b - a for a, b in zip(entries[0]['BIT_SET_addresses'], entries[1]['BIT_SET_addresses'],
                                   strict=True)} == {0x04A4}
    return dict(entries=entries, matched_BIT_SET_pairs=20, relocation_delta=0x04A4,
                both_direct_prefixes_checked_for_all_initial_values=True, independent_high_nibble_use_proved=False)


def inspect_current_corner_requests(current):
    # Физические адреса помощников идут в порядке TL, TR, BL, BR.
    layouts = {6: (0xC000, 0xC250, 0xE7B4), 7: (0xC000, 0xDE3A, 0xDAB0),
               17: (0x6000, 0xCF03, 0xC641), 19: (0xC000, 0xCF03, 0xC641)}
    owners = []
    for slot, seen, group in current:
        origin, blocked, first_gate = layouts[slot]
        data = payload(slot)
        gate_prefix = b'\x3A' + blocked.to_bytes(2, 'little') + b'\xA7\xC0'
        requests = []
        for offset, bit, following in group:
            # JP NZ предшествует SET, CALL NZ идёт сразу за SET, который сохраняет F от BIT.
            branch = offset + (5 if following else 7)
            raw = data[branch:branch + 3]
            assert raw[0] == (0xC2 if following else 0xC4)
            destination = int.from_bytes(raw[1:], 'little')
            assert destination == first_gate + 11 * (3 - bit)
            gate_pos = destination - origin
            assert data[gate_pos:gate_pos + len(gate_prefix)] == gate_prefix
            requests.append(dict(bit=bit, bit_pc=origin + offset + 3, branch_pc=origin + branch,
                                 destination=destination, operation='JP NZ' if following else 'CALL NZ'))
        totals = Counter((request['bit'], request['operation']) for request in requests)
        assert all(totals[bit, 'JP NZ'] == 2 and totals[bit, 'CALL NZ'] == 3 for bit in range(4))
        owners.append(dict(slot=slot, seen=seen, block_code=blocked, requests=requests))
    return owners


def inspect():
    current = [(slot, address, sites(payload(slot))[address])
               for slot, address in ((6, 0xC24F), (7, 0xDE39), (17, 0xCF07), (19, 0xCF07))]
    assert all(len(group) == 20 for _, _, group in current)
    signature = identity(current[0][2])
    assert all(identity(group) == signature for _, _, group in current)
    assert Counter(row[1] for row in signature) == {0: 5, 1: 5, 2: 5, 3: 5}
    action = payload(17)
    with ZipFile(ARCHIVE) as bundle:
        origin, sp, _ = read_entry(bundle.read('awk5.trd'), b'SP      C')
        direct_s3d = inspect_s3d_direct(bundle.read('awk2.trd'), payload(6), signature)
    assert origin == 0x6000
    direct_write_gates = [
        dict(file=name, sha256=sha256(data).hexdigest(), **check_corner_write_gates(data, block))
        for name, data, block in (('awk5.trd:SP.C', sp, 0x8D2F), ('ACTION', action, 0xCF03),
                                  ('3DPART', payload(19), 0xCF03))
    ]
    assert [row['shared_writer'] for row in direct_write_gates] == [0xC6DB] * 3
    assert all([window['offset'] for window in row['entries']] ==
               [base + i * 11 for i in range(4)]
               for row, base in zip(direct_write_gates, (0x6641, 0x6641, 0x641), strict=True))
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
                direct_corner_write_gates=direct_write_gates,
                current_corner_requests=inspect_current_corner_requests(current),
                direct_s3d_comparison=direct_s3d,
                current_signatures=[dict(slot=slot, target=target, locations=group)
                                    for slot, target, group in current],
                altered_BIT4_control_rejected=True, unrelated_writers_and_consumers_excluded=False,
                native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ArchivedSeenFlagClustersInspection.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверены пять распакованных и три прямых копии, 8192 входа вывода углов')
