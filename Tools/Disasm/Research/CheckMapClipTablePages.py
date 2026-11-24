"""Фактические чтения обеих страниц диспетчера KARTA перед JP (HL).

Документация: ../../../Docs/MapClipTablePages.md
Документация: ../../../Docs/ClipCases.md#seenflags-как-младший-байт-неподдерживаемой-цели
"""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

from CheckClipSegment import record
from CheckInitialZeroTailAccesses import WatchedCPU
from CheckStationFlightCycle import payload
from TraceFlight import H, L, PC, ROOT, SP


class TableMemory(bytearray):
    active = False

    def __getitem__(self, address):
        value = super().__getitem__(address)
        if self.active and isinstance(address, int) and self.registers[PC] in (0xD4D2, 0xD4D4):
            self.reads.append((self.registers[PC], address, value))
        return value


def main():
    data = payload(7)
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 7)
    assert disk[entry['offset']:entry['offset'] + len(data)] == data
    memory = TableMemory(65536)
    memory[0xC000:0xC000 + len(data)] = data
    memory[0x7FFE:0x8000] = bytes.fromhex('FF 3F')
    cpu = WatchedCPU(memory, {'SP': 0x7FFE})
    memory.registers = cpu.registers
    initial = cpu.registers[:]
    expected_data = (ROOT / 'Tools/Disasm/Reports/MapClipDispatch.json').read_bytes()
    expected = json.loads(expected_data)
    targets = {row['index']: row['target'] for row in expected['pairs']}

    def dispatch(points, index, start):
        memory[0xDE2F:0xDE39] = points
        cpu.registers[:] = initial
        memory.reads = []
        cpu.run(start=start, stop=0xD4DC)
        reads = [(pc, address, value) for pc, address, value in memory.reads if address != pc]
        low, high = memory[0xDE00 + index], memory[0xDF00 + index]
        assert reads == [(0xD4D2, 0xDE00 + index, low), (0xD4D4, 0xDF00 + index, high)]
        assert cpu.registers[H] * 256 + cpu.registers[L] == low + 256 * high
        assert cpu.registers[SP] == 0x7FF8 and memory[0x7FF8:0x7FFE] == bytes.fromhex('DD D4') * 3
        return low + 256 * high

    def representative(code):
        return (-1 if code & 2 else 255 if code & 1 else 127,
                -1 if code & 8 else 255 if code & 4 else 127)

    normal_indices = set()
    for first, second in product(expected['valid_outcodes'], repeat=2):
        index = (first * 16 + second) if first else second * 16
        pair = record(representative(first)) + record(representative(second))
        assert dispatch(pair, index, 0xD48B) == targets[index]
        normal_indices.add(index)
    assert len(normal_indices) == 73
    assert 0x39 not in normal_indices

    # Неподдерживаемые коды используются только для проверки адреса чтения.
    # Начало PickCase позволяет задать все индексы без обмена первой точки.
    for index in range(256):
        pair = bytes((0x11, 0x22, 0x33, 0x44, (~index & 0xF0),
                      0x55, 0x66, 0x77, 0x88, index & 15))
        dispatch(pair, index, 0xD4BD)
    # Проверка всего SeenFlags как младшего адреса таблицы при неподдерживаемом коде первого конца.
    # Обе инструкции чтения выполняются, непрямой JP и неподдерживаемая цель не исполняются.
    alias_targets = []
    high = data[0x1F39]
    for flags in range(256):
        memory[0xDE39] = flags
        pair = bytes.fromhex('11 22 33 44 C3 55 66 77 88 69')
        target = dispatch(pair, 0x39, 0xD48B)
        assert target == (high << 8) | flags
        assert memory[0xDE39] == flags
        alias_targets.append(target)
    assert len(set(alias_targets)) == 256
    dependencies = ('Tools/Disasm/Research/CheckClipSegment.py',
                    'Tools/Disasm/Research/CheckInitialZeroTailAccesses.py',
                    'Tools/Disasm/Research/CheckStationFlightCycle.py',
                    'Source/Map/DispatchMapClipEdge.asm', 'Source/Map/Data/ClipCornerState.asm')
    report = dict(passed=True, original_pairs=len(targets), valid_dispatch_cases=81,
                  producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  original_disk_sha256=manifest['sha256'], source_payload_sha256=sha256(data).hexdigest(),
                  dependencies_sha256={path: sha256((ROOT / path).read_bytes()).hexdigest() for path in dependencies},
                  original_target_report_sha256=sha256(expected_data).hexdigest(),
                  effective_indices=sorted(normal_indices), all_index_reads=256,
                  SeenFlags_table_alias=dict(address=0xDE39, table_index=0x39,
                      low_reader_PC=0xD4D2, high_reader_PC=0xD4D4, high_address=0xDF39,
                      original_high_byte=high, cases=256, distinct_targets=256,
                      first_target=min(alias_targets), last_target=max(alias_targets),
                      original_byte_preserved_by_dispatch=True,
                      all_eight_bits_affect_computed_target=True,
                      target_index_absent_from_valid_73_indices=True,
                      first_raw_ClipCodes=0xC3, second_raw_ClipCodes=0x69,
                      handler_jump_executed=False, original_game_reachability_proved=False),
                  bank='KARTA', low_page=0xDE00, high_page=0xDF00,
                  handler_jumps_executed=False, invalid_pairs_playable_proved=False,
                  assembly_executed=False, native_execution=False)
    path = ROOT / 'Tools/Disasm/Reports/MapClipTablePagesVerification.json'
    path.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print('81 обычная пара, 73 индекса, 256 табличных чтений и 256 значений SeenFlags перед JP (HL)')
    print('SeenFlags, индекс #39, цели:', hex(min(alias_targets)), '..', hex(max(alias_targets)))


if __name__ == '__main__':
    main()
