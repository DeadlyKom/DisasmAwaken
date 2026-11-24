"""Физическая граница 128-байтового сдвига у двух преобразователей списка.

Документация: ../../../Docs/UnclassifiedRanges.md#граница-хвоста-при-сдвиге-списка-рисования
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckMusic import Simulator, get_registers, PC, SP


ROOT = Path(__file__).resolve().parents[3]
HEAD = 0xF3DE
FIRST = 0xF4DE


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 4)
    original = disk[entry['offset']:entry['offset'] + entry['allocated_length']]
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    functions = json.loads((reports / 'Functions.json').read_bytes())
    names = ('MoveItemToTail', 'RemoveItemDraw')
    owners = {name: next(row for row in functions if row['region'] == 'Station' and row['name'] == name)
              for name in names}
    code = {row['address']: row for group in json.loads(flow_bytes) if group['name'] == 'Station'
            for row in group['instructions'] if any(owner['offset'] <= row['offset'] < owner['end_offset']
                                                   for owner in owners.values())}
    # Проверка всех инструкций обоих тел и исходных байтов неизвестного хвоста.
    for row in code.values():
        raw = bytes.fromhex(row['hex'])
        assert raw == original[row['offset']:row['offset'] + len(raw)]
    resource = ROOT / 'Source/Resources/04_STATIONF/Unclassified94DE_A000.bin'
    assert resource.read_bytes() == original[FIRST - 0x6000:]

    class Memory(list):
        running = False

        def __getitem__(self, address):
            value = super().__getitem__(address)
            if self.running and isinstance(address, int) and FIRST <= address <= 65535:
                self.tail_reads.append((self.cpu.registers[PC], address, value))
            return value

        def __setitem__(self, address, value):
            if self.running and isinstance(address, int):
                self.writes.append((self.cpu.registers[PC], address, value))
            super().__setitem__(address, value)

    profiles = []
    for name in names:
        for length in (46, 64, 65, 66):
            memory = Memory([0] * 0x6000 + list(original))
            assert len(memory) == 65536
            memory.tail_reads = []
            memory.writes = []
            # Подготовка условного списка с уникальными ключами, значения свыше 46 не выдаются за штатный набор.
            pointers = [0x5000 + 6 * index for index in range(length)]
            keys = [0x100 + index for index in range(length)]
            for pointer, key in zip(pointers, keys):
                memory[pointer:pointer + 6] = [0x21, key & 255, key >> 8, 0xC3, 0x58, 0x9A]
            data = b''.join(pointer.to_bytes(2, 'little') for pointer in pointers) + b'\x01\x01'
            memory[HEAD:HEAD + len(data)] = data
            memory[0x9CA6:0x9CA8] = HEAD.to_bytes(2, 'little')
            memory[0x7FFE:0x8000] = b'\xff\x3f'
            before = list(memory)
            # Расчёт физического копирования для последней найденной позиции, ограничитель не сокращает 128 байтов.
            found = length - 1
            destination = HEAD + 2 * found
            source = destination + 2
            expected = list(before)
            expected[destination:destination + 128] = before[source:source + 128]
            if name == 'MoveItemToTail':
                expected[destination:destination + 4] = pointers[-1].to_bytes(2, 'little') + b'\x01\x01'
            registers = get_registers({'PC': owners[name]['address'], 'SP': 0x7FFE,
                                       'HL': 0x1357, 'DE': keys[-1], 'BC': 0x369C,
                                       'IX': 0x2468, 'IY': 0x5C3A, 'AF': 0xA55A}, None, False)
            cpu = Simulator(memory, config={'fast_ldir': False, 'fast_djnz': False})
            memory.cpu = cpu
            cpu.registers[:] = registers
            visited = set()
            for steps in range(20000):
                pc = cpu.registers[PC]
                if pc == 0x3FFF:
                    break
                row = code[pc]
                raw = bytes.fromhex(row['hex'])
                assert bytes(memory[pc:pc + len(raw)]) == raw
                memory.running = True
                cpu.run()
                memory.running = False
                visited.add(pc)
            else:
                raise AssertionError(('Нет возврата', name, length))
            # Проверка всей RAM вне явно выделенной временной рамки, а не только видимых указателей.
            assert memory[:0x7FF0] == expected[:0x7FF0] and memory[0x8000:] == expected[0x8000:]
            assert cpu.registers[SP] == 0x8000
            assert all(0x7FF0 <= address < 0x7FFE or destination <= address < destination + 128
                       for pc, address, value in memory.writes)
            read_addresses = list(range(max(FIRST, source), source + 128))
            write_addresses = list(range(max(FIRST, destination), destination + 128))
            assert [address for pc, address, value in memory.tail_reads] == read_addresses
            tail_writes = [(pc, address, value) for pc, address, value in memory.writes if address >= FIRST]
            assert [address for pc, address, value in tail_writes] == write_addresses
            assert all(code[pc]['operation'] == 'LDIR' for pc, address, value in memory.tail_reads + tail_writes)
            profiles.append(dict(function=name, length=length, found_position_one_based=length,
                                 instructions=steps, source=source, destination=destination,
                                 last_read=source + 127, last_write=destination + 127,
                                 unknown_tail_reads=memory.tail_reads, unknown_tail_writes=tail_writes,
                                 actual_original_tail_bytes_preserved_in_fixture=True,
                                 full_RAM_except_private_stack_compared=True,
                                 private_stack_exclusion=[0x7FF0, 0x8000],
                                 visited_positions=sorted(visited)))
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
                  function_registry_sha256=sha256((reports / 'Functions.json').read_bytes()).hexdigest(),
                  source_sha256={owners[name]['path']: sha256((ROOT / owners[name]['path']).read_bytes()).hexdigest()
                                 for name in names},
                  original_unknown_tail_sha256=sha256(resource.read_bytes()).hexdigest(), profiles=profiles,
                  original_list_base_used=True, synthetic_unique_wrappers_prepared=True,
                  lengths_above_original_wrapper_count_are_conditional_probes=True,
                  long_list_game_reachability_proved=False, unknown_tail_global_role_or_nonuse_proved=False,
                  IRQ_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'DrawShiftUnknownTailBoundaryVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, profiles=len(profiles),
                          unknown_tail_read_events=sum(len(row['unknown_tail_reads']) for row in profiles),
                          unknown_tail_write_events=sum(len(row['unknown_tail_writes']) for row in profiles))))
    return result


if __name__ == '__main__':
    check()
