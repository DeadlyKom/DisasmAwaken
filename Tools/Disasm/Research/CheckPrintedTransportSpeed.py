"""Источник скорости, тоннажа и веса в исполняемом выводе описаний D3D.

Документация: ../../../Docs/StationTransportTradeTables.md#источник-скорости-при-печати-каталога
"""
from collections import Counter
from hashlib import sha256
import json
import re

from CheckPreviewDescriptions import selected
from CheckRowHighlight import make_context
from CheckStationFlightCycle import DISK, ROOT, payload
from skoolkit.simulator import Simulator
from skoolkit.simutils import PC, SP, get_registers


TABLE = range(0x9802, 0x9839)
SPEED_FIELDS = range(0x9805, 0x9839, 5)
SPEED_LINE = re.compile(b'\r' + 'Скорость '.encode('cp866') + rb'(\d+)(?:\s*\r|\s*\n)')
OTHER_NUMBERS = {kind: re.compile(b'\r' + title.encode('cp866') + rb' (\d+)(?:\s*\r|\s*\n)')
                 for kind, title in (('tonnage', 'Тоннаж'), ('weight', 'Вес'))}


class PrintMemory(bytearray):
    def __getitem__(self, address):
        value = super().__getitem__(address)
        if self.active and isinstance(address, int) and (address in TABLE or address in self.digits):
            self.events['read', self.registers[PC], address, value] += 1
        return value

    def __setitem__(self, address, value):
        if self.active and isinstance(address, int) and (address in TABLE or address in self.digits):
            self.events['write', self.registers[PC], address, value] += 1
        super().__setitem__(address, value)


def print_description(template, selector, index, digits, *, table_mask=0, masked_fields=SPEED_FIELDS,
                      change_digit=False):
    memory = PrintMemory(template)
    memory.active = False
    memory.events = Counter()
    memory.digits = digits
    memory[0xE146], memory[0xE148] = index, 0
    for address in masked_fields:
        memory[address] ^= table_mask
    if change_digit:
        memory[digits.start] = ord('9') if memory[digits.start] != ord('9') else ord('8')
    input_digits = bytes(memory[digits.start:digits.stop])
    output_before = bytes(memory[0x4000:0x5B00])
    cpu = Simulator(memory)
    cpu.registers[:] = get_registers(dict(PC=0xE154, SP=0x7FFE, HL=0, AF=selector << 8), None, False)
    memory.registers = cpu.registers
    memory.active = True
    cpu.run(stop=0x3FFF)
    memory.active = False
    assert cpu.registers[SP] == 0x8000
    assert memory.events and all(mode == 'read' and address in digits
                                 for mode, _, address, _ in memory.events)
    assert {address for _, _, address, _ in memory.events} == set(digits)
    screen = bytes(memory[0x4000:0x5B00])
    assert screen != output_before
    # В сравнении нормализуются только подставленные входные байты.
    for address in masked_fields:
        memory[address] ^= table_mask
    return dict(registers=list(cpu.registers), ram=bytes(memory), screen=screen,
                literal=input_digits, accesses=memory.events)


def inspect():
    _, _, banks = make_context()
    raw = payload(6)
    template = bytearray(65536)
    template[0x4000:0x8000] = bytes(banks[5])
    template[0x8000:0xC000] = bytes(banks[2])
    template[0xC000:0xC000 + len(raw)] = raw
    assert template[TABLE.start:TABLE.stop] == payload(4)[0x3802:0x3839]
    template[0x4000:0x5B00] = bytes(6912)
    for address, value in ((0xAEAB, 160), (0xAEB3, 224), (0xAEBB, 5), (0xAEBF, 0),
                           (0xAEC7, 3), (0xAECB, 0), (0xBD26, 0)):
        template[address] = value
    template[0x7FFE:0x8000] = bytes.fromhex('FF3F')
    rows = []
    additional_numbers = []
    for selector, count in ((0, 7), (1, 4)):
        for index in range(count):
            start = selected(template, selector, index)
            end = template.index(10, start) + 1
            match, = SPEED_LINE.finditer(template, start, end)
            digits = range(*match.span(1))
            original = print_description(template, selector, index, digits)
            assert print_description(template, selector, index, digits, table_mask=255) == original
            modified = print_description(template, selector, index, digits, change_digit=True)
            assert modified['screen'] != original['screen']
            table_address = 0x9805 + 5 * (index + (7 if selector else 0))
            rows.append(dict(selector=selector, index=index, table_address=table_address,
                             table_speed=template[table_address], literal=int(original['literal']),
                             digit_addresses=list(digits), modified_literal=int(modified['literal']),
                             screen_sha256=sha256(original['screen']).hexdigest(),
                             changed_screen_sha256=sha256(modified['screen']).hexdigest(),
                             reads=[dict(PC=pc, address=address, value=value, count=count)
                                    for (_, pc, address, value), count in sorted(original['accesses'].items())]))
            for kind, pattern in OTHER_NUMBERS.items():
                matches = list(pattern.finditer(template, start, end))
                if selector and kind == 'tonnage':
                    assert not matches
                    continue
                quantity, = matches
                number_digits = range(*quantity.span(1))
                reference = print_description(template, selector, index, number_digits)
                assert reference['screen'] == original['screen']
                assert print_description(template, selector, index, number_digits, table_mask=255,
                                         masked_fields=TABLE) == reference
                altered = print_description(template, selector, index, number_digits, change_digit=True)
                assert altered['screen'] != reference['screen']
                additional_numbers.append(dict(selector=selector, index=index, kind=kind,
                    literal=int(reference['literal']), digit_addresses=list(number_digits),
                    modified_literal=int(altered['literal']),
                    reads=[dict(PC=pc, address=address, value=value, count=count)
                           for (_, pc, address, value), count in sorted(reference['accesses'].items())],
                    changed_screen_sha256=sha256(altered['screen']).hexdigest()))
    assert len(additional_numbers) == 18
    return dict(passed=True, disk_sha256=sha256(DISK).hexdigest(),
                d3d_sha256=sha256(raw).hexdigest(), models=rows, print_calls=3 * len(rows),
                printed_tonnage_and_weight=additional_numbers,
                additional_print_calls=3 * len(additional_numbers),
                tonnage_and_weight_unchanged_with_all_55_table_bytes_inverted=True,
                station_table_byte_addresses_watched=list(TABLE),
                full_registers_and_RAM_equal_with_inverted_table_speeds=True,
                every_speed_digit_observed=True, viewport_and_selection_prepared=True,
                native_execution=False, assembly_executed=False, IRQ_executed=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/PrintedTransportSpeedVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f"{result['print_calls']} печати скорости и {result['additional_print_calls']} печати тоннажа и веса из D3D")
