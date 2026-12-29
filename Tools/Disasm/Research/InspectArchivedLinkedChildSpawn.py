"""Дочерние записи F8C8 в AWAKEN_D и E86B в текущем ACTION."""

from collections import Counter
from hashlib import sha256
from itertools import product
import json
from zipfile import ZipFile

from CheckActionParameterActivation import flat_action
from CheckControlsAuthorDemoHyperJump import MAIN, unpack
from CheckStationFlightCycle import DISK, ROOT
from ReferenceActionFoldedRandom import step
from skoolkit.simulator import Simulator
from skoolkit.simutils import A, B, C, PC, R, SP, get_registers


VERSIONS = (
    ('AWAKEN_D', 0xF8C8, 0xF8E4, 0xF905, 0xFC1E, 0xA800, 0xAE40),
    ('ACTION', 0xE86B, 0xE883, 0xE8A1, 0xEBED, 0xA100, 0xA740),
)
PARENT_WORDS = (0x1234, 0xFEDC, 0x7690)
COMMON_FIELDS = {7: 0, 10: 2, 11: 0x21, 12: 0, 17: 0x28, 20: 0, 21: 0xFF, 22: 0x0D, 32: 24, 33: 8}


def inspect():
    reference = ROOT / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenAuthor.zip'
    with ZipFile(reference) as archive:
        demo = unpack(archive.read('AWAKEN_D.SCL'), MAIN)
    old = bytearray(bytes(0x6000) + demo.ljust(0xA000, b'\0'))
    assert old[0x602A:0x6035] == bytes.fromhex('21d362 110060 01631f edb0')
    old[0x6000:0x7F63] = old[0x62D3:0x8236]
    new = bytearray(flat_action())
    anchors = ((0xF8F3, 0xE88F, 57), (0xF934, 0xE8D8, 30), (0xF95A, 0xE8FE, 14))
    for previous, current, length in anchors:
        assert old[previous:previous + length] == new[current:current + length]
    assert old[0xF8C8:0xF8D3] == bytes.fromhex('dd7e12 fe08 c0 ddcb1856 c0')
    assert old[0xF8DE:0xF8E5] == bytes.fromhex('ed5f e601 c602 47')
    assert new[0xE87E:0xE884] == bytes.fromhex('ed5f e601 3c 47')

    source_map = (ROOT / 'Tools/Disasm/Reports/SourceMap.json').read_bytes()
    intersections = []
    for item in json.loads(source_map):
        if item['slot'] == 17 and item['kind'] == 'unclassified':
            start = max(0xF8C8, 0x6000 + item['offset'])
            end = min(0xF976, 0x6000 + item['offset'] + item['length'])
            if start < end:
                assert not any(new[start:end])
                intersections.append([start, end])

    # Выбираем начальное слово, которое допускает запрос через настоящий поток.
    accepted_seed = next(word for word in range(65536) if step(word, 0)['word'] & 255 == 0)
    rejected_seed = next(word for word in range(65536) if step(word, 0)['word'] & 255 == 10)
    outcomes = []
    for memory, (name, entry, request_pc, coordinates_pc, seed_address, base, marker) in zip((old, new), VERSIONS):
        cpu = Simulator(memory)
        parent = base + 24 * 64
        assert parent < marker and bytes(memory[marker:marker + 2]) == b'\x80\x80'
        memory[0xBFFE:0xC000] = b'\xFF\x3F'
        counts, models = Counter(), Counter()
        field_cases = 0

        def run(refresh, available, *, seed=accepted_seed, parent_class=8, reuse=0):
            for address in range(base, marker, 64):
                memory[address:address + 64] = bytes(64)
                memory[address + 1] = 1
                memory[address + 0x25] = 0x5C
            for index in range(available):
                memory[base + index * 64 + 1] = 0x80
            memory[parent:parent + 6] = b''.join(word.to_bytes(2, 'little') for word in PARENT_WORDS)
            memory[parent + 11], memory[parent + 18], memory[parent + 24] = 0x21, parent_class, reuse
            memory[seed_address:seed_address + 3] = seed.to_bytes(2, 'little') + b'\0'
            cpu.registers[:] = get_registers(dict(PC=entry, SP=0xBFFE, IX=parent, AF=0x0201), None, False)
            cpu.registers[R] = refresh
            requested, deltas = 0, []
            for _ in range(2500):
                pc = cpu.registers[PC]
                if pc == 0x3FFF:
                    break
                if pc == request_pc:
                    requested = cpu.registers[A]
                if pc == coordinates_pc:
                    deltas.append(cpu.registers[B] * 256 + cpu.registers[C])
                cpu.run()
            assert (cpu.registers[PC], cpu.registers[SP]) == (0x3FFF, 0xC000)
            return requested, deltas

        expected_numbers = {2, 3} if name == 'AWAKEN_D' else {1, 2}
        for refresh, available in product(range(256), range(4)):
            requested, deltas = run(refresh, available)
            assert requested in expected_numbers and len(deltas) == min(requested, available)
            assert memory[parent + 24] & 4
            counts[requested, len(deltas)] += 1
            for index, delta in enumerate(deltas):
                child = base + index * 64
                assert 0x100 <= delta <= 0x27F and delta & 0x80 == 0
                expected_coordinates = b''.join(((word + delta) & 65535).to_bytes(2, 'little') for word in PARENT_WORDS)
                assert memory[child:child + 6] == expected_coordinates
                assert all(memory[child + field] == value for field, value in COMMON_FIELDS.items())
                assert memory[child + 8] < 16 and memory[child + 9] < 8
                values = tuple(memory[child + field] for field in (0x0F, 0x10, 0x12, 0x13, 0x25))
                expected = (0x78, 0x1E, 1, 0x46, 0x5C) if name == 'AWAKEN_D' else (0x5A, 1, 9, 0x32, 2)
                assert values == expected
                models[memory[child + 6]] += 1
                field_cases += 1
        assert set(models) == ({0x18} if name == 'AWAKEN_D' else {0x88, 0x8C})
        assert run(0, 3, seed=rejected_seed) == (0, []) and memory[parent + 24] == 0
        assert run(0, 3, reuse=4) == (0, []) and memory[parent + 24] == 4
        wrong_parent_rejected = name == 'AWAKEN_D'
        if wrong_parent_rejected:
            assert run(0, 3, parent_class=7) == (0, [])
        outcomes.append(dict(version=name, entry=entry, cases=1024, records_checked=field_cases,
                             requested_and_created=[dict(requested=r, created=c, count=n)
                                                    for (r, c), n in sorted(counts.items())],
                             models=dict(sorted(models.items())), rejected_seed=rejected_seed,
                             initial_parent_class_mismatch_rejected=wrong_parent_rejected))
    return dict(passed=True, archive_sha256=sha256(reference.read_bytes()).hexdigest(),
                original_disk_sha256=sha256(DISK).hexdigest(), source_map_sha256=sha256(source_map).hexdigest(),
                exact_instruction_anchors=anchors, current_unclassified_intersections=intersections,
                current_unclassified_bytes=sum(end - start for start, end in intersections),
                profiles=outcomes, original_random_and_allocator_executed=True, prepared_parent_pool=True,
                IRQ_executed=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    report = ROOT / 'Tools/Disasm/Reports/ArchivedLinkedChildSpawnInspection.json'
    report.write_text(json.dumps(inspect(), indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Сверены дочерние записи AWAKEN_D и текущего ACTION')
