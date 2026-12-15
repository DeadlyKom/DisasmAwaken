"""Чтения дополнительных краевых масок через оба потока граней D3D.

Документация: ../../../Docs/PreviewEdgeMaskPages.md#выбор-дополнительных-масок-из-подготовленного-заголовка-грани
"""
from collections import Counter
from hashlib import sha256
from itertools import product
import json

from ProbePreviewPolygon import ROOT, context
from PreviewPolygonOracle import literal_mask_writes
from skoolkit.simutils import PC, SP


def inspect_additional_mask_streams():
    raw = (ROOT / 'Tools/Disasm/Extracted/Active/06_D3D.C.bin').read_bytes()[:512]
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    offset = next(row['offset'] for row in manifest['entries'] if row['slot'] == 6)
    assert raw == disk[offset:offset + 512]
    all_extra_addresses = {0xC000 + page * 256 + phase * 32 + side + mode * 2 + part
                           for page, phase, side, mode, part in product(
                               range(2), range(8), (0, 16), range(5, 8), range(2))}
    assert len(all_extra_addresses) == 192
    handlers = {0xDD4F, 0xDBE9, 0xD41B}
    functions = json.loads((ROOT / 'Tools/Disasm/Reports/Functions.json').read_bytes())
    spans = [(row['offset'], row['end_offset']) for row in functions
             if row['region'] == 'D3D' and row['address'] in handlers]
    assert len(spans) == len(handlers)
    flow = json.loads((ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    code = [row for region in flow if region['name'] == 'D3D' for row in region['instructions']
            if any(start <= row['offset'] < stop for start, stop in spans)]
    for row in code:
        opcodes = bytes.fromhex(row['hex'])
        start = offset + row['offset']
        assert row['slot'] == 6 and disk[start:start + len(opcodes)] == opcodes
    profiles = []
    for entry, writer in ((0xDD4F, 0xDD6A), (0xDBE9, 0xDC0E)):
        memory, cpu, initial = context()
        reads = Counter()

        class Observed(type(memory)):
            track_masks = False

            def __getitem__(self, address):
                result = super().__getitem__(address)
                if self.track_masks and isinstance(address, int) and 0xC000 <= address < 0xC200:
                    reads[address] += 1
                return result

        memory.__class__ = Observed
        if entry == 0xDBE9:
            cpu.registers[4:8] = (0, 0, 95, 127)
            cpu.run(0xE011, 0x3FFF)
        assert bytes(memory[0xC000:0xC200]) == raw
        baseline = memory.copy()
        total, by_mode, read_addresses = Counter(), Counter(), set()
        for mode, left_phase, right_phase, shared, seed in product(range(5, 8), range(8), range(8),
                                                                   (False, True), (0, 255)):
            if shared and left_phase >= right_phase:
                continue
            geometry = (mode, left_phase, right_phase, shared, seed)
            left = 16 + left_phase
            right = (16 if shared else 40) + right_phase
            vertices = ((20, left), (20, right), (22, right), (22, left))
            stream = bytes((0x04 + 16 * mode, 0, 5, 10, 15, 0))
            before = bytes((seed,)) * 6144
            memory[:] = baseline
            memory[0x4000:0x5800] = before
            memory[0x6000:0x6006] = stream
            memory[0xC600:0xC614] = bytes(value for row, col in vertices for value in (col, 0, row, 0, 0xF0))
            memory[0xC23B] = 0xA7
            cpu.registers[:] = initial
            cpu.registers[6:8] = (0x60, 0)
            cpu.run(entry, writer)
            assert cpu.registers[PC] == writer and cpu.registers[0] == mode and memory[0xC23B] == 0xA7
            cpu.run(writer, 0xD41B)
            assert cpu.registers[PC] == 0xD41B and memory[0xC23B] == mode
            assert bytes(memory[0xC800:0xC808]) == bytes(value for row, col in vertices for value in (col, row))
            reads.clear()
            memory.track_masks = True
            cpu.run(0xD41B, 0x3FFF)
            memory.track_masks = False
            assert cpu.registers[SP] == 0x8000
            left_fields = (0,) if shared else (0, 1)
            expected_reads = Counter(0xC000 + parity * 256 + phase * 32 + side + mode * 2 + part
                                     for parity in range(2)
                                     for phase, side, fields in ((left_phase, 0, left_fields),
                                                                 (right_phase, 16, (0, 1)))
                                     for part in fields)
            assert reads == expected_reads, (entry, geometry, reads, expected_reads)
            expected, _ = literal_mask_writes(bytes(0x4000) + before, vertices, mode, raw)
            assert bytes(memory[0x4000:0x5800]) == expected[0x4000:], (entry, geometry)
            assert bytes(memory[0xC000:0xC200]) == raw
            read_addresses.update(reads)
            total['shared_byte' if shared else 'separate_bytes'] += 1
            by_mode[mode] += 1
        assert read_addresses == all_extra_addresses
        profiles.append(dict(entry=entry, fill_index_writer=writer, profiles=dict(total),
                             cases_by_mode=dict(by_mode), mask_byte_addresses=sorted(read_addresses)))
    return dict(passed=True, original_disk_sha256=manifest['sha256'], paths=profiles,
                original_instruction_rows_checked=len(code),
                synthetic_headers_used=True, original_face_streams_modified=False,
                every_mask_read_and_bitmap_compared=True, original_game_choice_proved=False,
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect_additional_mask_streams()
    path = ROOT / 'Tools/Disasm/Reports/PreviewAdditionalMaskStreamsVerification.json'
    path.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
