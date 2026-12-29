"""Сверяет исходный пакет TARGET и его четыре хвостовых байта с OBJECTS2.a."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from CheckActionObjectCopy import packet
from CheckActionParameterActivation import flat_action
from CheckControlsArchivedHyperEffect import read_entry
from CheckIntro import ROOT
from CheckScreenUpdate import PortTrace
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simulator import Simulator
from skoolkit.simutils import H, L, PC, SP, get_registers


RESOURCES = (
    (0x18B6, 0x18BA, 'Source/Action/Resources/TargetModelTail.bin', 'OBJECT3D_AUTHORED_TARGET_TAIL',
     'Четыре исходных байта TARGET после обоих ограничителей потока'),
)


def inspect_readers(objects, disk):
    flat = flat_action()
    _, action, _ = read_entry(disk, b'ACTION  C')
    for start, end in ((0xAACC, 0xAAE2), (0xAAE2, 0xAB1B), (0xAB1B, 0xAB23), (0x9E00, 0x9F00)):
        assert bytes(flat[start:end]) == action[start - 0x6000:end - 0x6000]

    class ObservedMemory(SliceableMemory):
        def __getitem__(self, address):
            value = super().__getitem__(address)
            if collecting and self.o7ffd & 7 == 4 and isinstance(address, int) and address >= 0xC000:
                reads.append((cpu.registers[PC], address, value))
            return value

    banks = [bytearray(0x4000) for _ in range(8)]
    for index, start in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        banks[index][:] = flat[start:start + 0x4000]
    banks[4][:len(objects)] = objects
    memory = ObservedMemory(banks=banks, out7ffd=0x10)
    memory.banks[2][0x3FFE:0x4000] = b'\xFF\x3F'
    cpu = Simulator(memory)
    tracer = PortTrace(cpu)
    cpu.set_tracer(tracer)
    rows, target_traces = [], []
    collecting = False
    tail = range(0xD8B6, 0xD8BA)
    for index in range(0, 256, 2):
        pointer = int.from_bytes(bytes(flat[0x9E00 + index:0x9E02 + index]), 'little')
        raw, _, _ = packet(objects, pointer - 0xC000)
        for name, entry, length in (('header', 0xAACC, 2), ('copy', 0xAAE2, len(raw))):
            cpu.registers[:] = get_registers(dict(AF=index << 8, HL=index, SP=0xBFFE), None, False)
            reads = []
            tracer.writes.clear()
            collecting = True
            cpu.run(entry, 0x3FFF)
            collecting = False
            assert cpu.registers[SP] == 0xC000 and memory.o7ffd == 0x10
            assert tracer.writes == [(0x7FFD, 0x14), (0x7FFD, 0x10)]
            assert {address for _, address, _ in reads} == set(range(pointer, pointer + length))
            assert all(value == objects[address - 0xC000] for _, address, value in reads)
            assert not any(address in tail for _, address, _ in reads)
            if name == 'header':
                assert bytes((cpu.registers[L], cpu.registers[H])) == raw[:2]
            else:
                assert bytes(memory[0x9F1C:0x9F1C + length]) == raw
            rows.append(dict(index=index, pointer=pointer, routine=name, read_bytes=length,
                             read_operations=len(reads)))
            if pointer == 0xD8B2:
                target_traces.append(dict(index=index, routine=name,
                                          reads=[dict(PC=pc, address=address, value=value)
                                                 for pc, address, value in reads]))
    assert len(rows) == 256 and [row['index'] for row in target_traces] == [0xBC, 0xBC, 0xBE, 0xBE]
    assert bytes(memory.banks[4][:len(objects)]) == objects
    return dict(physical_bank=4, original_even_pointer_count=128, CPU_calls=len(rows),
                read_ranges=rows, TARGET_reads=target_traces, tail_reads=0,
                pointer_modifications_and_other_readers_excluded=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--publish', action='store_true')
    args = parser.parse_args()
    digest = sha256(args.archive.read_bytes()).hexdigest()
    assert digest == 'd3a9efb3b7d4dbd9a2c44f5ed4d43801723a2a9f6393e7266c7ebb57c6c3647b'
    with ZipFile(args.archive) as archive:
        disk = archive.read('awk1.trd')
    _, old, _ = read_entry(disk, b'OBJECT3DC')
    original = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    origin, current, _ = read_entry(original, b'OBJECT3DC')
    assert origin == 0xC000 and current == old and len(current) == 10580
    _, src, _ = read_entry(disk, b'OBJECTS2a')
    _, labels, _ = read_entry(disk, b'LABELS  a')
    assert b'TARGET\x06\x89\x04f55474\r' in labels and b'TRASH\x06\x8a\x04f55482\r' in labels
    lines = src.split(b'\r')
    begin, end = lines.index(b'TARGET:'), lines.index(b'TRASH:')
    directives = [re.fullmatch(rb'\x06\x8a\x05g(#[A-F0-9]{2}(?:,#[A-F0-9]{2})*)', line)
                  for line in lines[begin + 1:end] if line]
    assert len(directives) == 3 and all(directives)
    packet = bytes(int(value[1:], 16) for row in directives for value in row[1].split(b','))
    assert packet == current[0x18B2:0x18BA] == b'\x01\x01' + bytes(6)
    result = dict(passed=True, archive_sha256=digest, original_object3d_sha256=sha256(current).hexdigest(),
                  archive_file_match_bytes=len(current), source='awk1.trd:OBJECTS2.a',
                  authored_label='TARGET', packet_start=0xD8B2, authored_bytes=8, parsed_bytes=4,
                  tail_start=0xD8B6, tail_bytes=4, following_label='TRASH', following_start=0xD8BA,
                  original_pointer_reader_trace=inspect_readers(current, original),
                  tail_game_reader_proved=False, assembly_executed=False, native_execution=False)
    path = ROOT / 'Tools/Disasm/Reports/Object3DArchivedTargetVerification.json'
    path.write_text(json.dumps(result, indent=2) + '\n', 'utf-8')
    print(json.dumps(result, indent=2))
    if args.publish:
        from ClassifyStationWorkspaceResources import publish

        publish(slot=24, origin=origin, ranges=((0x18B6, 0x18BA),), resources=RESOURCES,
                tag='Object3DArchivedTarget', resource_module='CheckObject3DArchivedTarget',
                resource_name='OBJECT3D_ARCHIVED_TARGET', proof=dict(archive_proof=path.name))


if __name__ == '__main__':
    main()
