"""Граница последнего bitmap FINALF, последний пиксель и следующий загруженный байт.

Документация: ../../../Docs/FinalCycle.md#граница-последней-картинки
"""
from hashlib import sha256
import json

from CheckFinal import original_memory
from CheckFinalCycle import BITMAP_END, FinalMemory
from CheckIntro import ROOT
from CheckMusic import Simulator, get_registers
from CheckScreenUpdate import PortTrace


class BoundaryMemory(FinalMemory):
    last_pixel_reads = 0

    def __getitem__(self, address):
        if address == BITMAP_END - 1:
            self.last_pixel_reads += 1
        return super().__getitem__(address)


def initialize(banks, *, tail=None, pixel=None):
    memory = BoundaryMemory(banks=[bank.copy() for bank in banks], out7ffd=16)
    # Подстановка выполняется до начала исполнения и не учитывается как запись игры.
    if tail is not None:
        memory.banks[2][BITMAP_END & 0x3FFF] = tail
    if pixel is not None:
        memory.banks[2][(BITMAP_END - 1) & 0x3FFF] = pixel
    simulator = Simulator(memory)
    trace = PortTrace(simulator)
    simulator.set_tracer(trace)
    simulator.registers[:] = get_registers({'PC': 0x6000, 'SP': 0x5FFE}, None, False)
    simulator.run(0x6000, 0x607A)
    assert memory.last_pixel_reads == 1
    assert memory.tail_reads == memory.tail_writes == 0
    assert memory.o7ffd == 1
    assert trace.writes == [(0x7FFD, page) for page in (31, 7, 0, 1)]
    return memory, list(simulator.registers), trace.writes


def main():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 29)
    flat = original_memory()
    original = bytes(flat[0x6000:BITMAP_END + 1])
    assert disk[entry['offset']:entry['offset'] + len(original)] == original
    assert original[-1] == 0xA3
    banks = [bytearray([page] * 0x4000) for page in range(8)]
    banks[5][:] = bytes(flat[0x4000:0x8000])
    banks[2][:] = bytes(flat[0x8000:0xC000])
    baseline, registers, ports = initialize(banks)

    # Перебор полного байтового домена, все наблюдаемые отличия должны остаться в исходной ячейке.
    for value in range(256):
        actual, actual_registers, actual_ports = initialize(banks, tail=value)
        expected = [bank.copy() for bank in baseline.banks]
        expected[2][BITMAP_END & 0x3FFF] = value
        assert actual.banks == expected, value
        assert actual_registers == registers and actual_ports == ports, value

    # Положительный контроль соседнего пикселя, он обязан попасть в последний байт bitmap банка 1.
    changed_pixel = original[-2] ^ 255
    actual, actual_registers, actual_ports = initialize(banks, pixel=changed_pixel)
    expected = [bank.copy() for bank in baseline.banks]
    expected[2][(BITMAP_END - 1) & 0x3FFF] = changed_pixel
    expected[1][0x17FF] = changed_pixel
    assert actual.banks == expected
    assert actual_registers == registers and actual_ports == ports

    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
                  entry_pc=0x6000, stop_pc=0x607A, source_bank=2,
                  last_pixel_address=BITMAP_END - 1, next_loaded_byte_address=BITMAP_END,
                  next_loaded_byte_original_value=0xA3, next_byte_values_tested=256,
                  profiles_including_baseline_and_positive_control=258,
                  next_byte_reads=0, next_byte_writes=0, last_pixel_reads_per_profile=1,
                  all_eight_RAM_banks_compared=True, compared_RAM_bytes_per_profile=131072,
                  only_expected_original_cell_differs_for_tail_variants=True,
                  complete_CPU_register_arrays_including_time_equal=True, output_ports_equal=True,
                  positive_control_changes_last_byte_of_bank1_bitmap=True,
                  initial_stack=0x5FFE, interrupts_executed=False,
                  display_chain_built=True, display_chain_executed=False,
                  loader_executed=False, global_unusedness_proved=False,
                  assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/FinalBitmapBoundaryVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('FINALF: 256 значений AAA9 не влияют на инициализацию, соседний AAA8 меняет последний пиксель.')


if __name__ == '__main__':
    main()
