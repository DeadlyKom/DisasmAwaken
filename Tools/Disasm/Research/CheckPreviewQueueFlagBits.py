"""Влияние всех битов Flags на полный рисующий обход одного узла D3D.

Документация: ../../../Docs/PreviewQueueRender.md#полный-байт-flags-в-рисующем-обходе
"""
from hashlib import sha256
import json
from pathlib import Path
import struct

from ProbePreviewPolygon import context, ROOT
from skoolkit.simutils import PC


def check_two_nodes(memory, cpu, initial, prepared):
    """Проверяет перенос флагов двух узлов в обратном порядке размещения."""
    expected = None
    cases = 0
    bitmap = bytes((0x55, 0xAA)) * 3072
    for first_middle_bits in range(0, 0x80, 2):
        for second_middle_bits in range(0, 0x80, 2):
            memory[:] = prepared
            first_flags = 0x81 | first_middle_bits
            second_flags = second_middle_bits
            memory[0xC700:0xC70E] = struct.pack('<6B4H', 1, first_flags, 0, 0, 39, 0, 0, 0, 800, 0)
            memory[0xC70E:0xC71C] = struct.pack('<6B4H', 0, second_flags, 4, 19, 39, 57, 0, 0, 800, 0)
            pool = bytes(memory[0xC700:0xC71C])
            memory[0xCF02:0xCF04] = bytes((14, 28))
            memory[0x4000:0x5800] = bitmap
            memory[0x7FFE:0x8000] = bytes((255, 63))
            cpu.registers[:] = initial
            cpu.run(0xEEF1, 0xEF03)
            assert bytes(memory[0xCEFA:0xCEFC]) == bytes((second_flags, 4))
            cpu.run(0xEF03, 0xEF03)
            assert bytes(memory[0xCEFA:0xCEFC]) == bytes((first_flags, 0))
            cpu.run(0xEF03, 0x3FFF)
            assert bytes(memory[0xC700:0xC71C]) == pool
            assert bytes(memory[0xCF02:0xCF04]) == bytes((14, 28))
            assert memory[0xCEFA] == first_flags
            normalized = bytearray(memory)
            normalized[0xC701] &= 0x81
            normalized[0xC70F] &= 0x81
            normalized[0xCEFA] &= 0x81
            result = (bytes(normalized), tuple(cpu.registers))
            if expected is None:
                assert result[0][0x4000:0x5800] != bitmap
                expected = result
            assert result == expected, (first_flags, second_flags)
            cases += 1
    return dict(passed=True, cases=cases, visit_order=[0xC70E, 0xC700],
                transferred_pairs_checked_at_PC=0xEF03, distinct_flags0_and7_between_nodes=True,
                all_final_registers_and_RAM_except_three_literal_flag_copies_equal=True,
                literal_flag_copy_addresses=[0xC701, 0xC70F, 0xCEFA],
                prepared_two_node_queue=True, insertion_and_IRQ_executed=False)


def check():
    memory, cpu, initial = context()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 6)
    raw = disk[entry['offset']:entry['offset'] + entry['length']]
    # Сверка исходного D3D вне таблиц строк, уже подготовленных настоящим кодом.
    assert bytes(memory[0xC000:0xC900]) == raw[:0x900]
    assert bytes(memory[0xCC00:0xC000 + len(raw)]) == raw[0xC00:]
    # Подготовка настоящей таблицы строк для исходного окна 128 на 96.
    memory.recording = False
    memory[0x7FFE:0x8000] = [255, 63]
    cpu.registers[:] = initial
    cpu.registers[6], cpu.registers[7] = 95, 127
    cpu.registers[4] = cpu.registers[5] = 0
    cpu.run(start=0xE011, stop=0x3FFF)
    prepared = bytes(memory)
    cases = []
    for model in range(11):
        references = {}
        summaries = {}
        for flags in range(256):
            memory[:] = prepared
            # Единственный узел имеет исходный индекс модели и подготовленные координаты.
            angles = (0, 39, 0) if flags & 1 else (19, 39, 57)
            node = struct.pack('<6B4H', 1, flags, 4 * model, *angles, 0, 0, 800, 0)
            memory[0xC700:0xC70E] = node
            memory[0xCF02] = 0
            memory[0x4000:0x5800] = [0x55, 0xAA] * 3072
            memory[0x7FFE:0x8000] = [255, 63]
            cpu.registers[:] = initial
            cpu.registers[PC] = 0xEEF1
            path = bytearray()
            # Исполняются все исходные помощники, подмена вызовов и IRQ отсутствует.
            for _ in range(200000):
                pc = cpu.registers[PC]
                if pc == 0x3FFF:
                    break
                path.extend((pc & 255, pc >> 8))
                cpu.run()
            else:
                raise AssertionError(('instruction_limit', model, flags, hex(cpu.registers[PC])))
            result = dict(path=bytes(path), registers=tuple(cpu.registers), RAM=bytes(memory))
            bit = flags & 1
            if bit not in references:
                references[bit] = result
                summaries[bit] = dict(instructions=len(path) // 2,
                    path_sha256=sha256(path).hexdigest(),
                    bitmap_sha256=sha256(bytes(memory[0x4000:0x5800])).hexdigest())
            reference = references[bit]
            assert result['path'] == reference['path'], ('path', model, flags)
            assert result['registers'] == reference['registers'], ('registers', model, flags)
            # Сохраняемые копии Flags перечисляются точно, остальные байты сравниваются буквально.
            differences = [(address, a, b) for address, (a, b) in enumerate(zip(
                reference['RAM'], result['RAM'])) if a != b]
            assert all(address in (0xC701, 0xCEFA) and a ^ b == flags ^ bit
                       for address, a, b in differences), ('RAM', model, flags, differences[:20])
        cases.append(dict(model_byte_offset=4 * model, flags_tested=256,
                          references=summaries))
    report = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  original_disk_sha256=manifest['sha256'],
                  original_D3D_payload_sha256=sha256(raw).hexdigest(),
                  context_helper_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
                      for name in ('ProbePreviewPolygon.py', 'CheckPreviewCoordinateMultiply.py',
                                   'CheckRowHighlight.py')},
                  cases=2816, models=cases, original_model_indices=list(range(0, 44, 4)),
                  complete_flag_byte_domain=True,
                  one_axis_angles=[0, 39, 0], general_angles=[19, 39, 57],
                  prepared_position_words=[0, 0, 800, 0],
                  exact_instruction_path_and_final_registers_equal_for_same_bit0=True,
                  RAM_exceptions=[0xC701, 0xCEFA],
                  RAM_exception_values_checked_as_exact_flag_xor=True,
                  all_other_RAM_bytes_equal=True,
                  queue_sorting_not_executed=True,
                  all_positions_angles_or_other_entry_paths_proved=False,
                  global_bits_unused_proved=False,
                  two_node_flag_pairs=check_two_nodes(memory, cpu, initial, prepared),
                  IRQ_executed=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/PreviewQueueFlagBitsVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Flags рисующего обхода: 2816 случаев, все 11 моделей и 256 байтов Flags')
    return report


if __name__ == '__main__':
    check()
