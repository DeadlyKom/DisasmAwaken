"""Физический шаг маркера и судьба указателя после шести CALL из DrawMapScene.

Документация: ../../../Docs/MapMarkerSprites.md#адрес-после-седьмой-строки
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckMapPointMarker import H, L, SP, Simulator, bitmap_address, get_registers, make_context
from MarkerSpriteTables import RESOURCES

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'
FIRST, END = 0xCDC3, 0xD0C3
# После CALL проверяем первые команды вплоть до полной замены HL.
# У POP HL на стеке сохранён адрес следующей записи, у LD HL, (nn) читается курсор.
SITES = {
    0xC0AF: ('Primary',   'ED 5B 44 98 ED 4B 46 98 21 C3 CD', 0xCDC3),
    0xC0BD: ('Selected',  '2A 09 63', 0x6309),
    0xC0D1: ('Cursor',    '21 0A 99', 0x990A),
    0xC0EB: ('Stored',    'E1', 0x990F),
    0xC118: ('ActiveAux', 'E1', 0x99A4),
    0xC139: ('Secondary', 'E1', 0x9942),
}


class Bus(bytearray):
    enabled = False

    def __getitem__(self, key):
        if self.enabled and isinstance(key, int) and FIRST <= key < END:
            self.source.append(key)
        return super().__getitem__(key)

    def __setitem__(self, key, value):
        if self.enabled and isinstance(key, int):
            assert 0x4000 <= key < 0x5800 or 0x7FE8 <= key < 0x7FF0, hex(key)
            if key < 0x5800:
                self.screen.append(key)
        super().__setitem__(key, value)


def check():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    header = disk[7*16:8*16]
    assert header[:9] == b'KARTA   C'
    offset = (16*header[15]+header[14])*256
    _, image, banks = make_context()
    assert bytes(image) == disk[offset:offset+256*header[13]]
    memory = Bus(65536)
    memory[0x4000:0xC000] = bytes(banks[5])+bytes(banks[2])
    memory[0xC000:0xC000+len(image)] = bytes(image)
    # Таблицы адресации получаем от штатного построителя, начало экрана в (0,0).
    memory[0x7FFE:0x8000] = b'\xFF\x3F'
    cpu = Simulator(memory, dict(SP=0x7FFE, DE=0xF0F8))
    cpu.run(start=0xC49B, stop=0x3FFF)
    r = cpu.registers
    memory[0x6300:0x6306] = bytes((0, 0, 0, 0, 128, 96))
    memory[0x6309:0x630B] = bytes.fromhex('3D 99')
    bitmap = bytes((i*53 + 29) & 255 for i in range(6912))
    # Начало седьмой строки переходит через границу экранной трети.
    screen = [bitmap_address(y, 8)+side for y in range(58, 65) for side in (0, 1)]
    assert memory[0xC270:0xC27A] == bytes.fromhex('E6 07 07 07 07 07 6F 26 00 09')
    calls = [i for i in range(0xC000, 0xC000+len(image)-2) if memory[i:i+3] == b'\xCD\x31\xC2']
    assert calls == list(SITES)
    symbols = dict(RESOURCES)
    visible, skipped, scenes = set(), set(), []
    for call, (name, continuation, target) in SITES.items():
        base = symbols[name]
        after = call+3
        code = bytes.fromhex(continuation)
        assert memory[call-3:call] == b'\x21' + base.to_bytes(2, 'little')
        assert memory[after:after+len(code)] == code
        pop = code == b'\xE1'
        memory[0x7FF0:0x7FF2] = target.to_bytes(2, 'little')
        finish = 0x993D if target == 0x6309 else target
        for phase in range(8):
            point = base+16*phase
            initial = get_registers(dict(DE=0, BC=(61<<8)|(67+phase), SP=0x7FF0), None, False)
            expected = bytearray(bitmap)
            for pos, pixel in enumerate(screen):
                expected[pixel-0x4000] ^= memory[point+pos]

            def run():
                memory[0x4000:0x5B00] = bitmap
                r[:] = initial
                memory.source, memory.screen = [], []
                memory.enabled = True
                cpu.run(start=call-3, stop=after)
                assert r[H]*256+r[L] == point+13 and r[SP] == 0x7FF0
                cpu.run(start=after, stop=after+len(code))
                memory.enabled = False
                assert r[H]*256+r[L] == finish and r[SP] == 0x7FF0+2*pop
                assert memory.source == list(range(point, point+14))
                assert memory.screen == screen
                return memory[0x4000:0x5B00], tuple(r)

            # По одному биту копии в RAM. Контролируем оба соседних пиксельных байта
            # и пару между последним источником XOR и границей следующей фазы.
            baseline, registers = run()
            assert baseline == expected
            for pos in range(16):
                address = point+pos
                for bit in range(8):
                    mask = 1<<bit
                    memory[address] ^= mask
                    actual, changed = run()
                    memory[address] ^= mask
                    if pos < 14:
                        reference = expected.copy()
                        reference[screen[pos]-0x4000] ^= mask
                        assert actual == reference
                        visible.add(address)
                    else:
                        assert actual == baseline and changed == registers
                        skipped.add(address)
            scenes.append(dict(name=name, call=call, phase=phase, start=point,
                               last_HL=point+13, gap=[point+14, point+15], following_HL=finish,
                               replace_HL=code.hex(), file_offset=point-0xC000, disk=offset+point-0xC000))

    ordered = sorted(row['start'] for row in scenes)
    assert ordered == list(range(FIRST, END, 16))
    assert len(visible) == 672 and len(skipped) == 96 and visible.isdisjoint(skipped)
    assert visible | skipped == set(range(FIRST, END))
    assert memory[0xC000:0xC000+len(image)] == bytes(image)
    proof = json.loads((REPORTS / 'MapMarkerReadDomainVerification.json').read_bytes())
    assert proof['passed'] and proof['original_disk_sha256'] == manifest['sha256']
    assert proof['source_script_sha256'] == sha256(Path(__file__).with_name('CheckMapMarkerReadDomain.py').read_bytes()).hexdigest()
    assert proof['abstract_branch_paths'] == 729 and proof['resource_read_offsets'] == list(range(14))
    assert proof['phase_offsets'] == list(range(0, 128, 16)) and proof['return_pointer_offset'] == 13
    return dict(passed=True, original_disk_sha256=manifest['sha256'], bank=1, slot=7,
                producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                call_sites=len(calls), original_calls=len(scenes), raster_bits=8*len(visible),
                gap_bits=8*len(skipped), symbolic_draw_paths=proof['abstract_branch_paths'],
                paired_bit_trials=8*(END-FIRST), offsets=sorted(skipped), scenes=scenes,
                callers_and_coordinates_prepared=True, bitmap_and_registers_compared_for_gap=True,
                other_readers_excluded=False, interrupts=False, native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    report = check()
    (REPORTS / 'MapMarkerStrideVerification.json').write_text(
        json.dumps(report, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
    print(report['original_calls'], report['raster_bits'], report['gap_bits'])
