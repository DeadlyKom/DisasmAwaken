"""Запись через цену за границей грузового массива, перенос в SAVE и вывод на карте.

Документация: ../../../Docs/SecondaryContextAliases.md#смещение-цены-и-коды-карты
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckSecondaryContextWrites import (STATE, SCRIPT, DISK, ROOT, ENTRIES, payload, Simulator, PC, SP,
    PortTrace, put, get_registers, make_context, model_rom_context, MODES, transfer)
from CheckMapAuxiliaryJointKeyAlias import make_context as map_context, marker
from skoolkit.pagingtracer import SliceableMemory


class CargoTargets(SliceableMemory):
    active = False

    def __getitem__(self, address):
        value = super().__getitem__(address)
        if self.active and isinstance(address, int) and STATE <= address < STATE+512:
            self.visits.append((self.r[PC], address, 'r', value))
        return value

    def __setitem__(self, address, value):
        if self.active and isinstance(address, int) and STATE <= address < STATE+512:
            self.visits.append((self.r[PC], address, 'w', value))
        super().__setitem__(address, value)


def assign(banks, block, items):
    m = CargoTargets(banks=[bytearray(b) for b in banks], out7ffd=0x16)
    cpu = Simulator(m)
    cpu.set_tracer(PortTrace(cpu))
    m.r, m.visits = cpu.registers, []
    put(m, STATE, block)
    commands = ''.join(f'=g{n}.c:{v}\r' for n, v in items).encode('ascii') + b'\0'
    put(m, SCRIPT, commands)
    put(m, 0x7FFE, b'\xff\x3f')
    m[0x6306] = 0x16
    m.r[:] = get_registers(dict(PC=0xC000, SP=0x7FFE, IY=0x5C3A), None, False)
    m.active = True
    for _ in range(25000):
        if m.r[PC] == 0x3FFF:
            break
        cpu.run()
    m.active = False
    assert (m.r[PC], m.r[SP], m.o7ffd) == (0x3FFF, 0x8000, 0x16)
    expected = bytearray(block)
    visits = []
    for number, value in items:
        address = 0x9853 + 2*((number-1) & 255)
        original = expected[address-STATE]
        stored = (original & 128) | (127 if value > 255 else value & 127)
        expected[address-STATE] = stored
        visits.extend(((0xC4EB, address, 'r', original), (0xC6B0, address, 'r', original),
                       (0xC6B4, address, 'w', stored)))
    assert m.visits == visits
    assert bytes(m[STATE:STATE+512]) == expected
    return bytes(expected), visits[2::3]


def map_image(block, source, banks):
    # Исходные таблицы окна строятся до установки полученных с диска 512 байтов.
    memory = bytearray(65536)
    memory[0x4000:0x8000], memory[0x8000:0xC000] = banks[5], banks[2]
    memory[0xC000:0xC000+len(source)] = source
    memory[0x7FFE:0x8000] = bytes.fromhex('ff3f')
    cpu = Simulator(memory)
    r = cpu.registers
    initial = get_registers(dict(SP=0x7FFE, HL=0x1357, DE=0, BC=0x369C,
                                 AF=0x5A5D, IX=0x2468, IY=0x5C3A), None, False)
    r[:] = initial
    cpu.run(0xC49B, 0x3FFF)
    r[:] = initial
    r[6:8] = [95, 127]
    cpu.run(0xD0C3, 0x3FFF)
    memory[STATE:STATE+512] = block
    memory[0x6300:0x6306] = bytes.fromhex('fdfdffff8060')
    bitmap = bytes((i*73+19) & 255 for i in range(6912))
    memory[0x4000:0x5B00] = bitmap
    expected = bytearray(bitmap)
    calls = []
    for i, code in enumerate(memory[0x99A3:0x9A4A]):
        if code >= 128:
            break
        if code:
            address = 0x997B+4*i
            a, b, c, d = memory[address:address+4]
            calls.append((address, a, b, c, d))
            marker(expected, source, 0xCEC3, 256*a+c, 256*b+d, 0xFFFD, 0xFFFD, 128, 96)
    else:
        raise AssertionError('Не найден конец кодов карты')
    r[:] = initial
    r[PC] = 0xC0F9
    actual = []
    for _ in range(30000):
        if r[PC] == 0xC124:
            break
        if r[PC] == 0xC231:
            actual.append((r[8]*256+r[9], r[5], r[4], r[3], r[2]))
        cpu.run()
    assert (r[PC], r[SP], 256*r[6]+r[7], 256*r[8]+r[9]) == (0xC124, 0x7FFE, 0x99A4+i, 0x997B+4*i)
    assert calls == actual and memory[0x4000:0x5B00] == expected and memory[STATE:STATE+512] == block
    return dict(calls=calls, stop_code=0x99A3+i, bitmap_sha256=sha256(expected).hexdigest())


def inspect():
    _, _, banks = make_context()
    _, source, map_banks = map_context()
    lang = payload(5)
    assert bytes(source) == payload(7) and lang in DISK and bytes(source) in DISK
    scripts = [bytearray(b) for b in banks]
    scripts[6][:len(lang)] = lang
    basic, dos, sysvars = model_rom_context(ROOT/'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom')
    cases = 0
    profiles = []
    for row in range(6):
        entry = next(e for e in ENTRIES.values() if e['name'] == f'SAVE{row}')
        slot, offset = entry['slot'], entry['offset']
        original = payload(slot)
        assert DISK[offset:offset+512] == original
        # Каждое поле проверяется в отдельной копии и с оборачиванием номера на 256.
        for n in (90, 91, 92, 170, 171, 172, 173, 174):
            for right in (0, 35, 127, 128, 255, 256, 65535):
                assert assign(scripts, original, [(n, right)]) == assign(scripts, original, [(n+256, right)])
                cases += 2
        changed, writes = assign(scripts, original, [(91, 35), (92, 19), (170, 44), (174, 1)])
        disk = bytearray(DISK)
        saved, out = transfer(banks, sysvars, basic, dos, MODES[0], row, disk, changed, slot)
        restored, inp = transfer(banks, sysvars, basic, dos, MODES[1], row, disk, bytes(512), slot)
        assert saved == restored == changed and disk == DISK[:offset]+changed+DISK[offset+512:]
        assert out.written_sectors == inp.attempts[-2:] == [
            (n//16, n%16+1) for n in (offset//256, offset//256+1)]
        baseline = map_image(original, source, map_banks)
        actual = map_image(restored, source, map_banks)
        assert actual['stop_code'] == baseline['stop_code'] == (0x9A49 if row == 5 else 0x99AE)
        assert actual['calls'][-1] == (0x99A3, 0, 0, 44, int(row != 5))
        assert actual['bitmap_sha256'] != baseline['bitmap_sha256']
        removed = bytearray(restored)
        for address in (0x9907, 0x9909):
            removed[address-STATE] = original[address-STATE]
        assert actual == map_image(removed, source, map_banks)
        profiles.append(dict(slot=slot, writes=writes, sectors=out.written_sectors, before=baseline, after=actual))
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                single_assignments=cases, profiles=profiles, substituted_lang_text=True, prepared_map_window=True,
                disk_buffers_only=True, normal_play_path_proved=False, native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/CargoPriceAliasesVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(result['single_assignments'], len(result['profiles']))
