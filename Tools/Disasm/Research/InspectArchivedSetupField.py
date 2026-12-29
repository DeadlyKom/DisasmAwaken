"""Инициализация SETUP в трёх редакциях и допуск дочерней записи."""

from collections import Counter
from hashlib import sha256
import json
from zipfile import ZipFile

from ArchivedSourceInventory import ARCHIVE, load_sources
from CheckActionParameterActivation import flat_action
from CheckControlsArchivedHyperEffect import read_entry
from CheckControlsAuthorDemoHyperJump import MAIN, unpack
from CheckStationFlightCycle import DISK, ROOT, payload, run_to
from InspectUnresolvedAuthorSymbols import inspect_all
from ReferenceActionFoldedRandom import step
from skoolkit.simulator import Simulator
from skoolkit.simutils import A, PC, R, SP, get_registers


ORDINARY = bytes.fromhex('ed5fe60f3ce60f47dd7018')
SPECIAL = bytes.fromhex('ed5fe60f3ce60f4fdd7e12fe082008ed5fe6402802cbd1dd7118')


def examine_constructor(memory, entry, sequence, *, compose=False):
    cpu = Simulator(memory)
    parent, child, seed_address = 0xA100, 0xA140, 0xEBED
    seed = next(word for word in range(65536) if step(word, 0)['word'] & 255 == 0)
    state = seed.to_bytes(2, 'little') + b'\0'
    results = Counter()
    original_pool = bytes(memory[parent:0xA740])
    for object_class in (0, 8):
        for refresh in range(256):
            if compose:
                memory[parent:0xA740] = original_pool
            memory[parent:child + 64] = bytes(128)
            memory[parent:parent + 6] = bytes.fromhex('341256237834')
            memory[parent + 0x12] = object_class
            memory[parent + 0x18] = 0xFF
            memory[child + 1] = 0x80
            cpu.registers[:] = get_registers(dict(PC=entry, IX=parent, SP=0xBFFE), None, False)
            cpu.registers[R] = refresh
            samples = {}

            def sample(pc):
                if pc - entry in (2, 17):
                    samples[pc - entry] = cpu.registers[A]

            run_to(cpu, entry + len(sequence), sample)
            assert set(samples) == ({2, 17} if sequence == SPECIAL and object_class == 8 else {2})
            nibble = (samples[2] + 1) & 15
            expected = nibble | (4 if samples.get(17, 0) & 64 else 0)
            actual = memory[parent + 0x18]
            assert actual == expected and actual < 16
            if not (compose and object_class == 8):
                continue
            memory[seed_address:seed_address + 3] = state
            memory[0xBFFE:0xC000] = bytes.fromhex('ff3f')
            cpu.run(0xE863, 0x3FFF)
            assert cpu.registers[SP] == 0xC000
            if actual & 4:
                assert memory[seed_address:seed_address + 3] == state
                assert memory[child + 1] == 0x80
                results['initial_bit_already_set'] += 1
            else:
                assert memory[seed_address:seed_address + 3] != state
                assert memory[parent + 0x18] == actual | 4
                assert (memory[child + 0x12], memory[child + 0x0A]) == (9, 2)
                results['creator_admitted'] += 1
    return dict(constructor_profiles=512, linked_creation_profiles=dict(results))


def inspect():
    inventory = inspect_all(['SETUP'])
    definitions = {(item['member'], item['name']): item['content'].split(b'\r') for item in load_sources()[0]}
    eq = definitions['awk1.trd', 'EQUS    a']
    generator = definitions['awk1.trd', 'OBJGENERa']
    assert eq[338].endswith('#08■ОТШЕЛЬНИК'.encode('cp866')) and eq[338].startswith(b'T_HERMIT')
    assert eq[379].startswith(b'SETUP') and eq[379].endswith(b'24')
    assert generator[947].endswith(b'T_HERMIT')
    assert generator[950].endswith(b'#40') and generator[952].endswith(b'2,\x05x')
    assert generator[954].endswith(b'+SETUP),\x05x')
    assert len(inventory['text_mentions']) == 33
    assert len(inventory['structured_storm_inspection']['mentions']) == 7

    with ZipFile(ARCHIVE) as archive:
        origin, sp, _ = read_entry(archive.read('awk5.trd'), b'SP      C')
    with ZipFile(ROOT / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenAuthor.zip') as archive:
        demo = unpack(archive.read('AWAKEN_D.SCL'), MAIN)
    assert origin == 0x6000
    profiles = []
    for name, image, delta, count in (
        ('AWAKEN_D', demo, 0x2D3, 0x1F63),
        ('SP.C', sp, 0x23D, 0x1D95),
        ('ACTION', payload(17), 0x23D, 0x1F8F),
    ):
        memory = bytearray(flat_action()) if name == 'ACTION' else bytearray(bytes(0x6000) + image.ljust(0xA000, b'\0'))
        memory[0x6000:0x6000 + count] = image[delta:delta + count]
        for label, sequence in (('ordinary', ORDINARY), ('hermit_bit2', SPECIAL)):
            assert image.count(sequence) == 1
            offset = image.index(sequence)
            entry = 0x6000 + offset - delta
            assert bytes(memory[entry:entry + len(sequence)]) == sequence
            result = examine_constructor(memory, entry, sequence, compose=name == 'ACTION' and label == 'hermit_bit2')
            profiles.append(dict(version=name, constructor=label, file_offset=offset, runtime_entry=entry,
                                 original_bytes=sequence.hex(), **result))
    assert sum(profiles[-1]['linked_creation_profiles'].values()) == 256
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(), archive_sha256=inventory['archive_sha256'],
                text_mentions=inventory['text_mentions'], storm_mentions=inventory['structured_storm_inspection']['mentions'],
                profiles=profiles, complete_spawn_before_SETUP_executed=False,
                parent_and_allocation_pool_prepared=True, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    report = ROOT / 'Tools/Disasm/Reports/ArchivedSetupFieldInspection.json'
    report.write_text(json.dumps(inspect(), indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверена инициализация SETUP в трёх редакциях и её связь с созданием детей')
