"""Условные чтения станционного ORDER пятибайтовыми торговыми читателями.

Документация: ../../../Docs/StationOrderCompatibleSlots.md#условные-чтения-торговыми-обработчиками
"""
from hashlib import sha256
import json
import re

from CheckIntro import ROOT
from CheckStrideFive import Simulator, get_registers, add16_flags, A, F, B, C, D, E, H, L, SP
from skoolkit.simutils import PC


class ObservedMemory(list):
    watching = False

    def __getitem__(self, address):
        if self.watching and isinstance(address, int) and 0x98C6 <= address < 0x98F6:
            self.order_reads.append(address)
        return super().__getitem__(address)

    def __setitem__(self, address, value):
        if self.watching:
            assert isinstance(address, int)
            self.writes.append((address, value))
        super().__setitem__(address, value)


def main():
    reports = ROOT / 'Tools/Disasm/Reports'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}

    def original(slot):
        row = entries[slot]
        return disk[row['offset']:row['offset'] + row['length']]

    flow = json.loads((reports / 'ControlFlow.json').read_bytes())
    checked = 0
    # Проверка оригинальных байтов и прямых литералов отдельно от вычисляемых адресов.
    for region in flow:
        for row in region['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            literals = (int(value, 16) for value in re.findall(r'#([0-9A-F]{4})(?![0-9A-F])', row['operation']))
            assert not any(0x98C6 <= value < 0x98F6 for value in literals)
            checked += 1
    flat = [0] * 65536
    station, text = original(4), original(5)
    flat[0x6000:0x6000 + len(station)] = station
    flat[0xC000:0xC000 + len(text)] = text
    profiles = [(4, 'STATIONF', station[0x383B:0x3A3B])]
    profiles += [(slot, entries[slot]['name'], original(slot)) for slot in range(11, 17)]
    readers = ((0xC5E9, 0x9803, 2), (0xC5F9, 0x9802, 1), (0xC609, 0x9806, 1),
               (0xC60F, 0x9826, 2), (0xC615, 0x9829, 1))
    summaries = []
    witnesses = []
    coverage = set()
    cases = 0
    for slot, name, context in profiles:
        assert len(context) == 512
        memory = ObservedMemory(flat)
        memory[0x983B:0x9A3B] = context
        cpu = Simulator(memory)
        profile_reads = 0
        for entry, base, width in readers:
            for index in range(256):
                address = base + 5 * index
                expected_reads = [address + byte for byte in range(width)
                                  if 0x98C6 <= address + byte < 0x98F6]
                expected = memory[address] + (256 * memory[address + 1] if width == 2 else 0)
                flags = (index * 73) & 255
                cpu.registers[:] = get_registers({'PC': entry, 'SP': 0x7FFA, 'AF': 0x5A00 | flags}, None, False)
                memory[0x7FFA:0x7FFE] = [index, index ^ 255, 255, 63]
                memory.order_reads = []
                memory.writes = []
                memory.watching = True
                for _ in range(20):
                    if cpu.registers[PC] == 0x3FFF:
                        break
                    cpu.run()
                else:
                    raise AssertionError(('Читатель не вернулся', entry, index))
                memory.watching = False
                r = cpu.registers
                assert memory.order_reads == expected_reads
                assert memory.writes == [(0x7FFA, index), (0x7FFB, 0)]
                assert r[D] * 256 + r[E] == expected and r[SP] == 0x7FFE
                assert r[H] * 256 + r[L] == address + width - 1 and r[B] * 256 + r[C] == index
                assert r[A] == 0x5A and r[F] == add16_flags(5 * index, base, flags)
                assert memory[0x983B:0x9A3B] == list(context)
                profile_reads += len(expected_reads)
                coverage.update(expected_reads)
                if expected_reads:
                    witnesses.append(dict(slot=slot, entry=entry, index=index, address=address,
                                          read_order_addresses=expected_reads, result=expected))
                cases += 1
        summaries.append(dict(slot=slot, name=name, order_byte_reads=profile_reads))
    excluded = set(range(0x98C8, 0x98F6, 5))
    assert coverage == set(range(0x98C6, 0x98F6)) - excluded and cases == 8960
    # Положительный контроль чтения и записи того же байта отдельно от CPU-сценариев.
    memory.order_reads = []
    memory.writes = []
    memory.watching = True
    value = memory[0x98C6]
    memory[0x98C6] = value
    memory.watching = False
    assert memory.order_reads == [0x98C6] and memory.writes == [(0x98C6, value)]
    report = dict(passed=True, original_disk_sha256=manifest['sha256'], cases=cases,
                  original_instructions_checked=checked, profiles=summaries, witnesses=witnesses,
                  order_start=0x98C6, order_end_exclusive=0x98F6, conditionally_read_bytes=len(coverage),
                  addresses_not_read_by_these_five_readers=sorted(excluded),
                  all_256_indices_of_five_fixed_base_readers=True, exact_order_read_sequence_checked=True,
                  exact_stack_write_sequence_checked=True, full_SAVE_context_unchanged=True,
                  result_registers_and_flags_checked=True, observer_positive_control_passed=True,
                  direct_ORDER_range_literals_in_registered_instructions=0,
                  original_Text_code_loaded_at_C000=True, ordinary_UI_indices_proved=False,
                  delivery_field_purposes_proved=False, arbitrary_other_consumers_exhausted=False,
                  all_initial_flags_exhausted=False, full_RAM_all_registers_compared=False,
                  DOS_executed=False, IRQ_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'OrderTradeReaderAliasesVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('ORDER: 8960 сценариев, условные чтения 38 из 48 байтов, назначения полей не присваивались.')


if __name__ == '__main__':
    main()
