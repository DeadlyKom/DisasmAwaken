"""Префикс смещений после исходного пересчёта при любом байтовом счётчике.

Документация: ../../../Docs/SecondaryPointOrder.md#префикс-смещений-при-переполнении-счётчика
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckSecondaryPointOrder import ROOT, Simulator, PC, B
from InspectZ80 import decoder


class Memory(bytearray):
    recording = False

    def __setitem__(self, address, value):
        if self.recording:
            assert isinstance(address, int)
            self.writes.append((address, value))
        super().__setitem__(address, value)


def check():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 7)
    source = disk[entry['offset']:entry['offset'] + entry['length']]
    flow_bytes = (ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    code = {row['address']: row for group in json.loads(flow_bytes) if group['name'] == 'Map'
            for row in group['instructions'] if 0xCA2E <= row['address'] <= 0xCA44}
    memory = Memory(65536)
    memory[0xC000:0xC000 + len(source)] = source
    disassembler = decoder(list(memory))
    expected_operations = ['LD A,(#9970)', 'AND #F0', 'OR B', 'LD (#9970),A',
                           'LD A,B', 'AND A', 'RET Z', 'LD HL,#9971', 'XOR A',
                           'LD (HL),A', 'INC HL', 'ADD A,#05', 'DJNZ #CA3E', 'RET']
    assert [code[pc]['operation'] for pc in sorted(code)] == expected_operations
    for pc, row in code.items():
        raw = bytes.fromhex(row['hex'])
        assert source[pc - 0xC000:pc - 0xC000 + len(raw)] == raw
        decoded = disassembler.disassemble(pc, pc + len(raw), 'h')
        assert len(decoded) == 1 and decoded[0].operation == row['operation'] and decoded[0].bytes == raw
    all_map = {row['address']: row for group in json.loads(flow_bytes) if group['name'] == 'Map'
               for row in group['instructions']}
    # Проверка маски фактического потребителя, младшая тетрада определяет число точек.
    assert all_map[0xD1AC]['hex'] == '1a' and all_map[0xD1AD]['hex'] == 'e60f'
    assert source[0x11AC:0x11AF] == bytes.fromhex('1a e6 0f')
    cases = 0
    # Проверка всех счётчиков и старших тетрад, младшие биты старого заголовка удаляет AND F0.
    for count in range(256):
        for upper in range(0, 256, 16):
            old_layout = upper | ((count * 7) & 15)
            memory[0x9970:0x9A71] = bytes((0xA7,)) * 257
            memory[0x9970] = old_layout
            memory[0x7FFE:0x8000] = bytes.fromhex('FF 3F')
            expected = bytearray(memory)
            expected[0x9970] = upper | count
            offsets = bytes((5 * index) & 255 for index in range(count))
            expected[0x9971:0x9971 + count] = offsets
            cpu = Simulator(memory, dict(PC=0xCA2E, SP=0x7FFE, BC=(count << 8) | 0xFB))
            memory.writes, memory.recording = [], True
            for _ in range(1100):
                if cpu.registers[PC] == 0x3FFF:
                    break
                assert cpu.registers[PC] in code
                cpu.run()
            else:
                raise AssertionError(('нет возврата', count, upper))
            memory.recording = False
            assert memory == expected
            assert memory.writes == [(0x9970, upper | count)] + list(enumerate(offsets, 0x9971))
            n = memory[0x9970] & 15
            assert n == count & 15
            assert bytes(memory[0x9971:0x9971 + n]) == bytes(5 * index for index in range(n))
            assert all(offset % 5 == 0 and offset // 5 < n
                       for offset in memory[0x9971:0x9971 + n])
            assert cpu.registers[B] == 0
            cases += 1
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
                  source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  control_flow_sha256=sha256(flow_bytes).hexdigest(), CPU_cases=cases,
                  entry=0xCA2E, exit=0x3FFF, instructions_redecoded=len(code),
                  count_domain=[0, 255], old_upper_nibbles=16,
                  old_lower_nibble_irrelevant_by_original_AND_F0=True,
                  effective_consumer_count='N = B & 15',
                  consumer_prefix='Order[k] = 5*k, 0 <= k < N',
                  exact_full_64K_and_all_write_events_checked=True,
                  count_collection_and_backward_cursor_search_executed=False,
                  excludes_malformed_prefix_immediately_after_this_suffix=True,
                  proves_physical_capacity_or_safe_overflow=False,
                  proves_no_other_writers_or_global_dispatch_safety=False,
                  IRQ_executed=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/SecondaryOrderPrefixVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, CPU_cases=cases)))
    return result


if __name__ == '__main__':
    check()
