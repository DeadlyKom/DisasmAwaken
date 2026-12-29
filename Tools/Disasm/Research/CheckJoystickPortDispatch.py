"""Проба джойстика, запись запрета и выбор адреса по полному байту порта.

Документация: ../../../Docs/PointerInputs.md#полный-байт-джойстика
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckMusic import ROOT, Simulator, get_registers, PC, SP
from skoolkit.simutils import A, B, C, D, E, H, L


BASE = ROOT / 'Tools/Disasm'


class StationMemory(bytearray):
    watching = False

    def __getitem__(self, addr):
        value = super().__getitem__(addr)
        if self.watching and isinstance(addr, int) and (
                addr in (0x99B0, 0x6639, 0x6307, 0x6308) or 0x66E8 <= addr <= 0x678E):
            self.reads.append((self.r[PC], addr, value))
        return value

    def __setitem__(self, addr, value):
        if self.watching:
            self.writes.append((self.r[PC], addr, value))
        super().__setitem__(addr, value)

    def read_port(self, registers, port, offset=0):
        self.ports.append((registers[PC], port))
        assert port in (0x021F, 0x001F)
        return self.probe if port == 0x021F else self.sample


def inspect():
    disk = (BASE/'Disk/original.trd').read_bytes()
    manifest = json.loads((BASE/'Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256'] == '55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    entry, = [e for e in manifest['entries'] if e['slot'] == 4]
    source = disk[entry['offset']:entry['offset'] + entry['length']]
    assert (entry['name'], entry['offset'], entry['length']) == ('STATIONF', 0x14E00, 0xA000)
    assert len(source) == 0xA000 and sha256(source).hexdigest() == entry['payload_sha256']
    assert source == (ROOT/(entry['path'] + '.sectors.bin')).read_bytes()
    # Проверка обеих перенесённых областей и исходного байта настройки.
    ram = StationMemory(65536)
    ram[0x6000:] = source
    ram[0x4000:0x42B5] = source[0x319:0x5CE]
    ram[0x6322:0x7F8C] = source[0x5CE:0x2238]
    setting = source[0x39B0]
    assert ram[0x99B0] == setting == 0x80
    assert ram[0x4209:0x420D] == b'\xdb\x1f\xe6\x1f' and ram[0x421A:0x421D] == b'\x32\x39\x66'
    assert ram[0x6638:0x6641] == bytes.fromhex('3E 00 A7 C0 DB 1F C3 88 66')
    assert ram[0x66D2] == 0xE9 and ram[0x66EE:0x670E] == source[0x99A:0x9BA]
    # Значения до пробы задаёт сам StartStation. Последующие фрагменты запуска между пробами исключены.
    cpu = Simulator(ram)
    cpu.set_tracer(ram)
    r = ram.r = cpu.registers
    r[:] = get_registers({'SP': 0x7FFE, 'IY': 0x5C3A}, None, False)
    ram[0x7FFE:0x8000] = b'\xFF\x3F'
    cpu.run(start=0x41E3, stop=0x41F8)
    assert ram[0x6307:0x6309] == bytes(2) and (ram[0x66CF], ram[0x66D1]) == (191, 255)
    initial = r.copy()
    flag_base = 0x66E8
    assert ram[flag_base:flag_base+6] == bytes(6)
    observed = {}

    def trial(probe, option, sample, old):
        ram.probe, ram.sample = probe, sample
        ram[0x99B0] = option
        ram[flag_base:flag_base+6] = old
        ram.reads, ram.writes, ram.ports = [], [], []
        r[:] = initial
        ram.watching = True
        cpu.run(start=0x41F8, stop=0x421D)
        disabled = int(bool(probe & 31) and not (option & 1))
        assert ram.reads == [(0x4213, 0x99B0, option)] and ram.ports == [(0x4209, 0x021F)]
        assert ram.writes == [(0x41FA, 0x66CD, 2), (0x4200, 0x6550, 0), (0x4200, 0x6551, 0),
                              (0x4206, 0x64B3, 0), (0x4206, 0x64B4, 96), (0x421A, 0x6639, disabled)]
        ram.reads.clear()
        ram.writes.clear()
        # В PollJoystick оставляем операнд, который записала проба. Проверка RET NZ до возможного IN.
        r[PC] = 0x6638
        for _ in range(3):
            cpu.run()
        assert ram.reads == [(0x6638, 0x6639, disabled)] and not ram.writes
        assert (r[A], len(ram.ports)) == (disabled, 1)
        if disabled:
            ram.watching = False
            assert (r[PC], r[SP]) == (0x3FFF, 0x8000) and ram[flag_base:flag_base+6] == old
            return None
        assert r[PC] == 0x663C
        cpu.run()
        assert ram.ports[-1] == (0x663C, 0x001F) and len(ram.ports) == 2 and r[A] == sample
        ram.reads.clear()
        cpu.run(stop=0x66D2)
        # Независимый расчёт адреса и полного содержимого шести байтов.
        delta = ((sample & 0x4F) << 1) | (sample >> 7)
        assert delta == (((sample << 1) | (sample >> 7)) & 0x9F)
        addr = 0x66EE + delta
        lo, hi = source[0x99A + delta:0x99C + delta]
        target = lo + 256*hi
        flags = bytes(v | ((sample >> i) & 1) for i, v in enumerate(old))
        assert ram.reads == [(0x6691 + 7*i, flag_base+i, v) for i, v in enumerate(old)] + [
            (0x66C0, addr, lo), (0x66C2, addr+1, hi), (0x66C8, 0x6307, 0), (0x66C8, 0x6308, 0)]
        assert ram.writes == [(0x6692 + 7*i, flag_base+i, v) for i, v in enumerate(flags)] + [
            (0x66C7, 0x7FFC, 0xD3), (0x66C7, 0x7FFD, 0x66)]
        assert (r[H]*256 + r[L], r[B], r[C], r[D], r[E], r[A]) == (target, 0, 0, 191, 2, 255)
        assert (addr, target) == observed.setdefault(sample, (addr, target))
        # Один JP (HL) до границы выбранного адреса. Команда назначения не исполняется.
        cpu.run()
        ram.watching = False
        assert (r[PC], r[SP]) == (target, 0x7FFC) and ram[0x7FFC:0x8000] == b'\xD3\x66\xFF\x3F'
        assert ram[flag_base:flag_base+6] == flags
        return target

    # Равные показания на двух портах для всех пар «проба, настройка».
    equal = {}
    gates = Counter()
    for probe in range(256):
        for option in range(256):
            target = trial(probe, option, probe, bytes(6))
            gates[target is None] += 1
            if option == setting and target is not None:
                equal[probe] = target
    assert gates == {True: 31744, False: 33792}
    assert equal == dict(zip(range(0, 256, 32), [0x6762, 0x6762, 0x42D8, 0x42D8, 0x5767, 0x5767, 0xC942, 0xC942]))
    # Независимая вторая выборка после всех разрешающих проб при исходной настройке.
    independent = Counter()
    for probe in equal:
        for sample in range(256):
            independent[trial(probe, setting, sample, b'\x80\x01\x02\xff\x40\x00')] += 1
    assert len(observed) == 256 and sum(independent.values()) == 2048
    assert sorted(Counter(a for a, _ in observed.values()).values()) == [4]*64
    window = {j: pair for j, pair in observed.items() if 0x3D00 <= pair[1] <= 0x3DFF}
    assert window == {j: (0x66F7, 0x3D67) if j < 0xC0 else (0x6777, 0x3DD8)
                      for j in (0x84, 0x94, 0xA4, 0xB4, 0xC4, 0xD4, 0xE4, 0xF4)}
    assert independent[0x3D67] == independent[0x3DD8] == 32
    ordered = [observed[(i >> 1) | ((i & 1) << 7)][1] for i in (*range(32), *range(128, 160))]
    assert ordered == [int.from_bytes(source[a:a+2], 'little')
                       for a in (*range(0x99A, 0x9BA), *range(0xA1A, 0xA3A))]
    return dict(passed=True, disk_sha256=manifest['sha256'], station_sha256=entry['payload_sha256'],
                source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(), original_setting=setting,
                equal_probe_setting_cases=65536, early_returns=gates[True], polls=gates[False],
                original_setting_equal_targets=equal, original_setting_independent_polls=2048,
                distinct_words=64, distinct_targets=len(independent), entry_page_3D=window,
                targets_by_offset_00_1F_and_80_9F=ordered,
                port_values_supplied=True, destination_executed=False, irq_executed=False,
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (BASE/'Reports/JoystickPortDispatchVerification.json').write_text(
        json.dumps(result, indent=2) + '\n', encoding='utf8')
    print('65536 пар запуска, 31744 запрета, 33792 опроса и 2048 независимых выборок')
