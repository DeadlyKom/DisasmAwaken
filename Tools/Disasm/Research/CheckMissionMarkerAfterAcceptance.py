"""Источник координат маркера после генерации и принятия миссии мышью.

Документация: ../../../Docs/AuxiliaryMapPoints.md#разные-ключи-контракта-и-маркера-после-принятия
"""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

import CheckMapCallbackMouseOrigin as opening
import CheckMissionMouseCycle as mission
from CheckActionStationTemplateFlight import observe_sites
from CheckAwakenBasicRun import BasicLoadMemory
from CheckMusic import Simulator
from CheckStationFlightCycle import DISK, ROOT, payload
from CheckStationTradeSavedTailMouse import owner_at
from skoolkit.simutils import B, C, D, E, H, L, IXh, IXl, PC, SP


def check_map(reached, ports):
    memory = BasicLoadMemory()
    for bank, original in zip(memory.banks, reached.memory.banks, strict=True):
        bank[:] = original
    memory.roms = tuple(bytearray(rom) for rom in reached.memory.roms)
    memory.out7ffd(reached.memory.o7ffd)
    cpu = Simulator(memory, config=dict(frame_duration=reached.frame_duration, int_active=reached.int_active))
    cpu.registers[:] = reached.registers
    mouse = type(ports)(memory)
    for key, value in vars(ports).items():
        if key != 'memory':
            setattr(mouse, key, deepcopy(value))
    cpu.set_tracer(mouse)
    assert owner_at(memory, 32, 160) == 3
    offer = bytes(memory[0x98B0:0x98B4])
    keys = bytes(memory[0x997B:0x99A3])
    assert offer != keys[:4] and keys == bytes.fromhex('394B0600') + bytes(36)
    assert (memory[mission.ACTIVE], memory[mission.COMPLETED]) == (1, 0)
    map_data = payload(7)
    assert map_data[0x100] == 0x7E and map_data[0x118:0x11B] == bytes.fromhex('CD31C2')
    assert bytes(memory.banks[1][:len(map_data)])[0x100:0x124] == map_data[0x100:0x124]

    codes, calls, centers = [], [], []

    def observe(pc):
        registers = cpu.registers
        if pc == 0x7D14 and memory.o7ffd & 7 == 0:
            centers.append((registers[D] << 8 | registers[E], registers[H] << 8 | registers[L]))
        if memory.o7ffd & 7 != 1:
            return
        if pc == 0xC100:
            address = registers[H] << 8 | registers[L]
            codes.append((address, memory.banks[2][address - 0x8000]))
        if pc == 0xC118:
            calls.append(dict(key_address=registers[IXh] << 8 | registers[IXl],
                              key_words=(registers[D] << 8 | registers[E], registers[B] << 8 | registers[C])))

    observe_sites(cpu, (0x7D14,), observe)
    memory.out7ffd(0x11)
    observe_sites(cpu, (0xC100, 0xC118), observe)
    memory.out7ffd(0x10)
    for buttons in (255, 253, 255, 255, 255, 255):
        mouse.x, mouse.y, mouse.buttons = 16, 176, buttons
        mouse.release_after_samples, mouse.button_samples = None, []
        cpu.run(0x9A81, 0x9A81, interrupts=True)
        assert (cpu.registers[PC], cpu.registers[SP], memory.o7ffd) == (0x9A81, 0x5FFF, 0x10)

    assert codes == list(zip(range(0x99A3, 0x99AF), (1, 0, *([1] * 8), 0, 0x81), strict=True))
    assert calls == [dict(key_address=0x997B, key_words=(0x4B39, 6)),
                     *(dict(key_address=0x997B + 4 * index, key_words=(0, 0)) for index in range(2, 10))]
    assert not centers
    first_pass = dict(codes=codes[:], calls=calls[:])
    calls.clear()
    codes.clear()

    def owner_in_cell(memory, column, row):
        if memory[0x8600 + 32 * row + column]:
            return owner_at(memory, 8 * column + 4, 8 * row + 4)
        return None

    centering = opening.follow_contract_button(cpu, mouse, owner_in_cell, release_key=11)
    offer_words = tuple(int.from_bytes(offer[index:index + 2], 'little') for index in (0, 2))
    assert centers == [offer_words], centers
    assert calls == first_pass['calls'] * 3 and codes == first_pass['codes'] * 3, (calls, codes)
    assert bytes(memory[0x98B0:0x98B4]) == offer and bytes(memory[0x997B:0x99A3]) == keys
    assert (memory[mission.ACTIVE], memory[mission.COMPLETED]) == (1, 0)
    assert mouse.attempts == ports.attempts
    return dict(offer=offer_words, first_pass=first_pass, centered_key=centers[0],
                calls_during_centering=calls, centering_input=centering)


def inspect():
    observations = []
    original = opening.follow_new_mission_button
    report = ROOT / 'Tools/Disasm/Reports/NewMissionButtonMouseVerification.json'
    previous = report.read_bytes()
    write = Path.write_text

    def observe_offer(cpu, mouse, owner_key, basic):
        generation = original(cpu, mouse, owner_key, basic)

        def accepted(reached, ports):
            observations.append(check_map(reached, ports))

        mission.follow(cpu, mouse, basic, accepted_observer=accepted)
        return generation

    def preserve_report(path, data, *args, **kwargs):
        return len(data) if path == report else write(path, data, *args, **kwargs)

    with patch.object(opening, 'follow_new_mission_button', observe_offer), patch.object(Path, 'write_text', preserve_report):
        reached = opening.check(first_press_chord=True, activation_key=4, then_generate_mission=True)
    assert reached['passed'] and len(observations) == 1 and report.read_bytes() == previous
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                original_game_selected_offer_and_accepted=True, mouse_only_after_ROM_load=True,
                original_IRQ_executed=True, assembly_executed=False, native_execution=False, **observations[0])


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/MissionMarkerAfterAcceptanceVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверены разные ключи центрирования и первого маркера принятой миссии')
