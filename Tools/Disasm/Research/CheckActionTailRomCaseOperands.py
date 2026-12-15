"""Условные чтения битов регистра букв из нулевого хвоста ACTION.

Документация: ../../../Docs/ActionNoiseExit.md#фактическая-работа-двенадцати-операндов-rom
"""
import json
from hashlib import sha256
from pathlib import Path
import re

from CheckActionNoiseExit import ROM48, ROM128
from CheckStationFlightCycle import DISK, ENTRIES, ROOT, payload
from InspectRenderHeaderAbsoluteAccesses import absolute_operand
from skoolkit.simulator import Simulator
from skoolkit.simutils import A, B, PC, SP, get_registers


PAIRS = (
    (0xFA21, 0xFA50), (0xFD01, 0xFD30), (0xFD04, 0xFD33), (0xFD3D, 0xFD6C),
    (0xFD5D, 0xFD8C), (0xFD9F, 0xFDCE), (0xFE24, 0xFE53), (0xFE5F, 0xFE8E),
    (0xFE7F, 0xFEAE), (0xFED4, 0xFF03), (0xFF01, 0xFF30), (0xFF3F, 0xFF6E),
)


def verify_rom(rom, action):
    class Memory(bytearray):
        watched = None
        reads = None

        def __getitem__(self, address):
            if address == self.watched:
                self.reads.append((cpu.registers[PC], address))
            return super().__getitem__(address)

    memory = Memory(0x10000)
    memory[:0x4000] = rom
    memory[0x6000:] = action
    memory[0x5FFE:0x6000] = b'\xFF\x3F'
    cpu = Simulator(memory)
    assert rom[0x0356:0x0367] == bytes.fromhex('CB5A 280A FDCB305E C0 04 C0 C620 C9 C6A5 C9')
    iy_words = {int.from_bytes(rom[index:index + 2], 'little') for index in range(0x10FE, 0x11FE)}
    for flag, target in PAIRS:
        assert target - flag == 0x2F and flag - 1 in iy_words
        assert memory[flag] == memory[target] == 0

    cases = 0
    for flag, target in PAIRS:
        memory.watched = target
        for value in range(256):
            memory[target] = value
            for enabled in (False, True):
                for letter in (ord('A'), ord('Z')):
                    for mode in (1, 0xFF):
                        memory.reads = []
                        cpu.registers[:] = get_registers(dict(PC=0x0356, SP=0x5FFE, IY=flag - 1,
                                                             AF=letter << 8, BC=mode << 8,
                                                             DE=0x0800 if enabled else 0), None, False)
                        for _ in range(12):
                            if cpu.registers[PC] == 0x3FFF:
                                break
                            cpu.run()
                        else:
                            raise AssertionError((flag, target, value, enabled, letter, mode))
                        expected_letter = (letter + 0xA5) & 255 if not enabled else letter
                        expected_mode = mode
                        if enabled and not value & 8:
                            expected_mode = (mode + 1) & 255
                            if not expected_mode:
                                expected_letter = letter + 0x20
                        registers = cpu.registers
                        assert (registers[A], registers[B], registers[SP]) == (expected_letter, expected_mode, 0x6000)
                        assert memory.reads == ([(0x035A, target)] if enabled else [])
                        cases += 1
        memory[target] = 0
    return dict(rom_sha256=sha256(rom).hexdigest(), checked_cases=cases, original_rom_branch_executed=True)


def inspect_original_game_operands():
    """Поиск обращений к обоим байтам каждой условной пары во всех зарегистрированных фазах."""
    flow_bytes = (ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    targets = {address for pair in PAIRS for address in pair}
    literals = re.compile(r'#([0-9A-F]{4})\b')
    matches, checked, absolute_count = [], 0, 0
    for region in json.loads(flow_bytes):
        for row in region['instructions']:
            data = bytes.fromhex(row['hex'])
            offset = ENTRIES[row['slot']]['offset'] + row['offset']
            assert DISK[offset:offset + len(data)] == data
            checked += 1
            operand = absolute_operand(data)
            if operand is not None and operand[0] in ('read', 'write'):
                absolute_count += 1
                _, address, width = operand
                assert targets.isdisjoint((address + index) & 0xFFFF for index in range(width))
            if any(int(value, 16) in targets for value in literals.findall(row['operation'])):
                matches.append(dict(region=region['name'], instruction=row))
    assert (checked, absolute_count) == (50959, 4315)
    assert [(row['region'], row['instruction']['address'], row['instruction']['operation'])
            for row in matches] == [('IntroUnpack', 0x7494, 'LD DE,#FF01')]
    return dict(control_flow_sha256=sha256(flow_bytes).hexdigest(),
                original_instruction_count=checked, absolute_load_and_store_count=absolute_count,
                both_bytes_of_word_and_address_wrap_checked=True, absolute_overlaps=[],
                hit_as_immediate_only=matches, other_indirect_writers_exhaustively_checked=False)


def main():
    action = payload(17)
    reports = ROOT / 'Tools/Disasm/Reports'
    original_inventory = (reports / 'ActionTailNoiseReachabilityInspection.json').read_bytes()
    inventory = json.loads(original_inventory)
    disk_hash = sha256(DISK).hexdigest()
    assert inventory['passed'] and inventory['original_disk_sha256'] == disk_hash
    candidates = {(hit['zero_flag_address'], hit['address']) for row in inventory['ranges']
                  for hit in row['conservative_candidates']}
    assert candidates == set(PAIRS)
    results = [verify_rom(Path(path).read_bytes(), action) for path in (ROM48, ROM128[1])]
    result = dict(passed=True, original_disk_sha256=disk_hash,
        candidate_inventory_sha256=sha256(original_inventory).hexdigest(),
        pairs=[dict(keyboard_flag_address=flag, case_bit_address=target) for flag, target in PAIRS],
        original_game_operands=inspect_original_game_operands(),
        profiles=results, total_cases=sum(profile['checked_cases'] for profile in results),
        variable_RAM_value_and_prepared_keyboard_state=True, read_pc=0x035A, used_bit=3,
        continuous_game_and_interrupt_route_executed=False, game_writers_established=False,
        assembly_executed=False, native_execution=False)
    (reports / 'ActionTailRomCaseOperandsVerification.json').write_text(
        json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(f"Проверено {result['total_cases']} сценариев обработки регистра букв в двух ROM.")


if __name__ == '__main__':
    main()
