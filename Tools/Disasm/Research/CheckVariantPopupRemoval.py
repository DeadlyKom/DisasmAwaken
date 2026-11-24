"""Отбор панели вариантов процедурой RemoveOtherPopups на исходном Z80-коде."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckStationExit import Simulator, PC, SP, put
from CheckRowHighlight import make_context
from skoolkit.pagingtracer import SliceableMemory

ROOT = Path(__file__).resolve().parents[3]
FLAG_ADDRESS = 0xF241


class FlagMemory(SliceableMemory):
    watching = False

    def __getitem__(self, address):
        if isinstance(address, slice):
            return [self[index] for index in range(*address.indices(65536))]
        if self.watching and address == FLAG_ADDRESS and self.o7ffd & 7 == 0:
            self.flag_reads += 1
        return super().__getitem__(address)


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    source = disk[entries[4]['offset']:entries[4]['offset'] + entries[4]['length']]
    assert source[FLAG_ADDRESS - 0x6000] == 2
    pointer_offset = 0x90FD + 20 * 16 + 12
    assert source[pointer_offset:pointer_offset + 2] == b'\x8C\x78'
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code = {row['address']: row for group in flow if group['name'] == 'Station'
            for row in group['instructions']}
    _, _, base = make_context()
    checked = set()
    totals = Counter()
    cases = []
    skipped_values = (0, 20, 0xFFF0, 0xFFFF)
    for flags in range(256):
        for skipped in skipped_values:
            memory = FlagMemory(banks=[bytearray(bank) for bank in base], out7ffd=0x10)
            memory.flag_reads = 0
            # Пара индекса и единственный элемент списка являются явной подготовкой стенда.
            put(memory, 0x788D, b'\x14\x00')
            put(memory, 0x9CA6, b'\xDE\xF3')
            put(memory, 0xF3DE, bytes([0xA5]) * 256)
            put(memory, 0xF3DE, b'\x8C\x78\x01\x01')
            put(memory, 0x9E31, skipped.to_bytes(2, 'little'))
            memory[FLAG_ADDRESS] = flags
            memory[0x9A82] = 0xA5
            put(memory, 0x7FFE, b'\xFF\x3F')
            cpu = Simulator(memory, {'PC': 0x9E1F, 'SP': 0x7FFE}, config={'fast_ldir': False})
            memory.watching = True
            drop_calls = 0
            for step in range(1000):
                pc = cpu.registers[PC]
                if pc == 0x3FFF:
                    break
                if pc == 0xC873:
                    drop_calls += 1
                row = code[pc]
                raw = bytes.fromhex(row['hex'])
                assert source[row['offset']:row['offset'] + len(raw)] == raw
                actual = bytes(memory[pc:pc + len(raw)])
                assert all(a == b for index, (a, b) in enumerate(zip(actual, raw))
                           if pc + index not in (0x9E31, 0x9E32))
                checked.add(pc)
                cpu.run()
            else:
                raise AssertionError(('Не завершено удаление всплывающих', flags, skipped))
            memory.watching = False
            should_remove = skipped != 20 and flags & 0xE0 == 0x20
            assert drop_calls == int(should_remove)
            assert memory.flag_reads == int(skipped != 20)
            expected = b'\x01\x01' if should_remove else b'\x8C\x78\x01\x01'
            assert bytes(memory[0xF3DE:0xF3DE + len(expected)]) == expected
            assert memory[FLAG_ADDRESS] == flags
            assert memory[0x9A82] == (0 if should_remove else 0xA5)
            assert cpu.registers[SP] == 0x8000 and memory.o7ffd == 0x10
            totals['removed' if should_remove else 'kept'] += 1
            cases.append(dict(flags=flags, skipped_index=skipped, removed=should_remove,
                              flag_reads=memory.flag_reads))
    assert totals['removed'] == 96 and totals['kept'] == 928
    assert all(not row['removed'] for row in cases if row['flags'] in (2, 3))
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        item_index=20, original_Flags=2, original_DrawHandler=0x788C,
        checked_original_instruction_positions=len(checked), cases=len(cases), totals=dict(totals),
        profiles=cases, all_256_flag_values=True, skipped_indices_checked=list(skipped_values),
        skipped_index_all_65536_values_checked=False,
        effective_group_for_skipped_match_is_zero=True,
        positive_removal_controls=96, original_and_bit0_toggled_values_kept=True,
        original_data_and_opcodes_checked_during_execution=True,
        RemoveOtherPopups_and_removal_children_executed=True, child_calls_substituted=False,
        exact_list_and_EventEnabled_checked=True,
        prepared_list_and_wrapper_index_are_fixtures=True,
        preservation_of_Flags_group_by_all_game_writers_proved=False,
        whole_callback_lifecycle_or_global_list_invariant_proved=False,
        fast_LDIR=False, interrupts_executed=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    report = inspect()
    (ROOT / 'Tools/Disasm/Reports/VariantPopupRemovalVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Панель 20: 1024 сценария, Flags 02/03 сохранены, 96 положительных контролей удаления.')
