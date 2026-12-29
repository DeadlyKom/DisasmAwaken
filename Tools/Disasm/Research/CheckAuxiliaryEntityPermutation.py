"""Восемь разных ключей в штатном цикле дополнительных маркеров карты.

Документация: ../../../Docs/AuxiliaryMapPoints.md#перестановка-восьми-разных-точек-сектора
"""
from hashlib import sha256
from itertools import permutations
import json
from pathlib import Path

from CheckMapScene import ROOT, marker
from CheckInsetFrame import bitmap_address
from CheckMapSectorTables import reference
from CheckRowHighlight import make_context
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers, B, C, D, E, H, L, IXh, IXl, PC, SP, T


def main():
    disasm = ROOT / 'Tools/Disasm'
    disk = (disasm / 'Disk/original.trd').read_bytes()
    manifest = json.loads((disasm / 'Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {entry['slot']: entry for entry in manifest['entries']}
    station, source, banks = make_context()
    for slot, data in ((4, station), (7, source)):
        start = entries[slot]['offset']
        assert data == disk[start:start + entries[slot]['length']]

    memory = bytearray(65536)
    memory[0x4000:0x8000] = bytes(banks[5])
    memory[0x8000:0xC000] = bytes(banks[2])
    memory[0xC000:0xC000 + len(source)] = source
    memory[0x7FFE:0x8000] = bytes.fromhex('ff3f')
    cpu = Simulator(memory)
    r = cpu.registers
    initial = get_registers(dict(SP=0x7FFE, HL=0x1357, DE=0, BC=0x369C, AF=0x5A5D,
                                 IX=0x2468, IY=0x5C3A, **{'^DE': 0}), None, False)

    # Генератор сектора даёт точки для опыта, их привязку к восьми позициям задаёт модель.
    r[:] = initial
    r[H], r[L] = 0xF2, 0
    cpu.run(0xC474, 0x3FFF)
    sector = bytes(memory[0xF200:0xF300])
    assert sector == reference(0, 0)[0]
    indices = (30, 33, 20, 97, 3, 8, 65, 9)
    keys = [bytes(2) + sector[2*i:2*i + 2] for i in indices]
    assert [key[2] & 7 for key in keys] == list(range(8))
    assert len({key[3] for key in keys}) == 8

    # Подготовка экранных таблиц и окна без изменения исходных кодов STATIONF.
    r[:] = initial
    cpu.run(0xC49B, 0x3FFF)
    r[:] = initial
    r[H], r[L] = 95, 127
    cpu.run(0xD0C3, 0x3FFF)
    memory[0x6300:0x6306] = bytes.fromhex('fdfdffff8060')
    bitmap = bytes((index * 73 + 19) & 255 for index in range(6912))
    memory[0x4000:0x5B00] = bitmap
    baseline = bytes(memory)
    assert baseline[0x993D] == 0xFF and baseline[0x9983:0x99A3] == bytes(32)
    assert baseline[0x99A3:0x99AF] == bytes([0, 0] + [1] * 8 + [0, 0x81])
    assert baseline[0xC143:0xC146] == bytes.fromhex('117099') and baseline[0xC14B] == 0x76

    # Расчёт девяти контрольных экранов, полный слой и слой без каждой отдельной точки.
    screens = {}
    for skip in (None, *range(8)):
        screen = bytearray(bitmap)
        for index, (_, _, x, y) in enumerate(keys):
            if index != skip:
                assert marker(screen, source, 0xCEC3, x, y, 0xFFFD, 0xFFFD, 128, 96)
        screens[skip] = bytes(screen)
    assert len(set(screens.values())) == 9 and bitmap not in screens.values()

    # Наблюдение входа в настоящий рисователь с сохранением исполнения первой инструкции.
    calls = []
    assert memory[0xC231] == 0x78
    load_a_b = cpu.opcodes[0x78]

    def observe_marker():
        if r[PC] == 0xC231:
            calls.append((r[IXh]*256 + r[IXl], r[H]*256 + r[L], r[E], r[D], r[C], r[B]))
        load_a_b()

    cpu.opcodes[0x78] = observe_marker
    exit_states, halt_states, final_addresses = set(), set(), set()
    expected_ram = bytearray(baseline)

    def run(order, disabled=None):
        memory[:] = baseline
        memory[0x9983:0x99A3] = b''.join(keys[point] for point in order)
        if disabled is not None:
            memory[0x99A5 + disabled] = 0
        expected_ram[0x9983:0x99AF] = memory[0x9983:0x99AF]
        expected_ram[0x4000:0x5B00] = screens[None if disabled is None else order[disabled]]
        active = [(pos, point) for pos, point in enumerate(order) if pos != disabled]
        pos, last = active[-1]
        _, _, x, y = keys[last]
        # Под SP остаются OriginY, Y, ресурс, адрес возврата и указатель следующего кода.
        expected_ram[0x7FF4:0x7FFE] = bytes([0xFD, 0xFF, y, 0, 0xC3, 0xCE,
                                              0x1B, 0xC1, 0xA6 + pos, 0x99])
        calls.clear()
        r[:] = initial
        cpu.run(0xC0F9, 0xC124)
        assert calls == [(0x9983 + 4*j, 0xCEC3, *keys[i]) for j, i in active]
        assert (r[H], r[L], r[IXh], r[IXl], r[SP]) == (0x99, 0xAF, 0x99, 0xA7, 0x7FFE)
        address = r[D]*256 + r[E]
        assert address == bitmap_address(22 + y, 2 + x//8)
        if disabled is None:
            final_addresses.add(address)
            exit_states.add(tuple(r[:D] + r[E+1:]))
        # Пустой второй список приводит к безусловной загрузке DE до первого HALT.
        cpu.run(0xC124, 0xC14B)
        assert (r[D], r[E]) == (0x99, 0x70) and memory == expected_ram
        if disabled is None:
            halt_states.add(tuple(r))

    for count, order in enumerate(permutations(range(8)), 1):
        run(order)
    assert count == 40320 and len(final_addresses) == 8
    assert len(exit_states) == len(halt_states) == 1
    # Контроль чувствительности к позиции, поочерёдно исключаем каждый ключ из каждого слота.
    for shift in range(8):
        order = [(pos + shift) % 8 for pos in range(8)]
        for disabled in range(8):
            run(order, disabled)

    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        helper_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
                       for name in ('CheckMapScene.py', 'CheckMapSectorTables.py',
                                    'CheckInsetFrame.py', 'CheckRowHighlight.py')},
        map_sha256=sha256(source).hexdigest(), station_sha256=sha256(station).hexdigest(),
        sector=[0, 0], sector_indices=indices, points=[list(key[2:]) for key in keys],
        synthetic_key_assignments=True, viewport=[128, 96], origin=[0xFFFD, 0xFFFD],
        codes_with_boundary_hex=baseline[0x99A3:0x99AF].hex(), slots=list(range(2, 10)),
        permutations=count, single_disabled_controls=64, marker_calls=count*8 + 64*7,
        full_bitmap_attributes_sha256=sha256(screens[None]).hexdigest(),
        without_point_sha256=[sha256(screens[i]).hexdigest() for i in range(8)],
        distinct_DE_at_C124=sorted(final_addresses), other_register_states_at_C124=len(exit_states),
        register_states_before_C14B=len(halt_states), model_cycles_to_C14B=next(iter(halt_states))[T],
        residual_last_Y_low_address=0x7FF6, full_RAM_checked=True,
        gameplay_assignments_proved=False, character_identity_proved=False,
        interrupts_executed=False, assembly_executed=False, native_execution=False)
    (disasm / 'Reports/AuxiliaryEntityPermutationVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, permutations=count, single_disabled_controls=64)))


if __name__ == '__main__':
    main()
