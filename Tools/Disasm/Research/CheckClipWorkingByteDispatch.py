"""Рабочие CF03/CF07 как младшие адресные байты при недопустимых кодах.

Документация: ../../../Docs/ClipDispatchPrefixData.md
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

from ArchivedSourceInventory import ARCHIVE, ARCHIVE_SHA256
from CheckActionParameterActivation import flat_action
from CheckActionClipTableAlias import ClipMemory
from CheckControlsArchivedHyperEffect import read_entry
from CheckMusic import PC, SP, Simulator
from skoolkit.simutils import H, L

ROOT = Path(__file__).resolve().parents[3]


class ObservedMemory(ClipMemory):
    def __init__(self, data):
        super().__init__(data)
        self.writes = []

    def __setitem__(self, address, value):
        if self.registers is not None:
            assert isinstance(address, int)
            self.writes.append((address, value))
        super().__setitem__(address, value)


def compare_archived_layout(flow, current, overlay):
    """Архив держит рабочие байты отдельно от тех же страниц переходов."""
    assert sha256(ARCHIVE.read_bytes()).hexdigest() == ARCHIVE_SHA256
    with ZipFile(ARCHIVE) as archive:
        origin, archived, _ = read_entry(archive.read('awk5.trd'), b'SP      C')
    assert origin == 0x6000
    old = bytes(origin) + archived
    assert old[0xCF00:0xD100] == current[0xCF00:0xD100] == overlay[0x0F00:0x1100]
    assert old[0x8D2E:0x8D30] == bytes(2)
    relocations = {'#CF07': 0x8D2E, '#CF03': 0x8D2F}
    sites = []
    for row in flow:
        operation = row['operation']
        address = row['address']
        for symbol, previous in relocations.items():
            if symbol not in operation:
                continue
            opcode, low, high = bytes.fromhex(row['hex'])
            assert current[address:address + 3] == bytes((opcode, low, high))
            assert old[address:address + 3] == bytes((opcode,)) + previous.to_bytes(2, 'little')
            sites.append(dict(address=address, instruction=operation, archive_operand=previous))
            if operation == 'LD HL,#CF07':
                assert old[address + 3:address + 5] == current[address + 3:address + 5]
    assert Counter(row['archive_operand'] for row in sites) == {0x8D2E: 21, 0x8D2F: 6}
    assert old[0xC987:0xC993] == current[0xC987:0xC993]
    return dict(member='awk5.trd', file='SP.C', table_bytes_equal=512,
                seen_flags_operand=0x8D2E, corner_block_operand=0x8D2F,
                operand_sites=sites, table_lookup_tail_equal=True)


def inspect():
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    groups = []
    for region, slot, origin, filename in (
            ('Action', 17, 0x6000, '17_ACTION.C.bin'),
            ('ThreeD', 19, 0xC000, '19_3DPART.C.bin')):
        entry = entries[slot]
        payload = disk[entry['offset']:entry['offset']+entry['length']]
        assert payload == (ROOT/'Tools/Disasm/Extracted/Active'/filename).read_bytes()
        original = bytearray(flat_action())
        original[origin:origin+len(payload)] = payload
        # Нижняя перенесённая часть ACTION здесь не исполняется. Важен
        # исходный выбранный оверлей, а не выдуманное состояние восьми банков.
        code = {row['address']: row for part in flow if part['name'] == region
                for row in part['instructions'] if 0xC941 <= row['address'] <= 0xC992}
        for pc, row in code.items():
            raw = bytes.fromhex(row['hex'])
            assert row['slot'] == slot
            assert payload[row['offset']:row['offset']+len(raw)] == raw
            assert original[pc:pc+len(raw)] == raw
        output = int(code[0xC975]['operation'].split('#')[1][:4], 16)
        assert code[0xC975]['operation'] == f'LD (#{output:04X}),A'
        assert code[0xC992]['operation'] == 'JP (HL)'
        for index in (3, 7):
            baseline = None
            targets = set()
            traces = set()
            for value in range(256):
                memory = ObservedMemory(original)
                # F1 не равен внутреннему F0, обмен концов пропускается.
                # Низ второго кода выбирает заведомо недопустимый индекс.
                memory[0xCF0F], memory[0xCF1F] = 0xF1, index
                memory[0xCF03], memory[0xCF07] = 0x5A, 0xA5
                memory[0xCF00+index] = value
                memory[output] = 0x7E
                memory[0xBFFE:0xC000] = bytes.fromhex('FF 3F')
                expected = bytearray(memory)
                expected[0xCF03], expected[output] = 1, 0
                expected[0xBFF8:0xBFFE] = bytes.fromhex('93 C9 93 C9 93 C9')
                low = 1 if index == 3 else value
                high = original[0xD000+index]
                target = high*256+low
                cpu = Simulator(memory, {'PC': 0xC941, 'SP': 0xBFFE,
                                        'AF': 0xA55A, 'BC': 0x1357, 'DE': 0x2468})
                memory.registers = cpu.registers
                executed = []
                for _ in range(60):
                    pc = cpu.registers[PC]
                    row = code[pc]
                    raw = bytes.fromhex(row['hex'])
                    assert memory[pc:pc+len(raw)] == raw
                    executed.append(pc)
                    cpu.run()
                    # Остановка по исполненной инструкции, цель может
                    # совпасть с уже исполненным адресом самого префикса.
                    if pc == 0xC992:
                        break
                else:
                    raise AssertionError('Не достигнут исходный JP (HL)')
                memory.registers = None
                assert cpu.registers[PC] == target and cpu.registers[SP] == 0xBFF8
                assert memory == expected
                assert memory.table_reads == [(0xC988, 0xCF00+index, low),
                                               (0xC98A, 0xD000+index, high)]
                wanted_writes = [(0xCF03, 1), (output, 0)]
                wanted_writes += list(enumerate(bytes.fromhex('93 C9 93 C9 93 C9'), 0xBFF8))
                assert Counter(memory.writes) == Counter(wanted_writes)
                # Проверка прочих регистров включает R и счётчик T,
                # различаться вправе только выбранные HL и PC.
                registers = tuple(v for i, v in enumerate(cpu.registers)
                                  if i not in (H, L, PC))
                if baseline is None:
                    baseline = registers
                assert registers == baseline
                assert cpu.registers[H]*256+cpu.registers[L] == target
                targets.add(target)
                traces.add(tuple(executed))
            assert len(traces) == 1
            assert len(targets) == (1 if index == 3 else 256)
            groups.append(dict(overlay=region, slot=slot, index=index, cases=256,
                               target_high=high, target_low='01' if index == 3 else '00..FF',
                               target_count=len(targets), executed=list(next(iter(traces))),
                               output_size_address=output, all_ram_and_write_counts_checked=True))
    # Девять согласованных кодов никогда не выбирают рабочие байты.
    codes = [((side ^ 15) << 4) | side for side in (0, 1, 2, 4, 5, 6, 8, 9, 10)]
    valid_indices = sorted({((~a)&0xF0)|(b&15) for a in codes for b in codes})
    assert len(valid_indices) == 81 and not {3, 7} & set(valid_indices)
    action_flow = next(part['instructions'] for part in flow if part['name'] == 'Action')
    overlay = entries[19]
    archived_layout = compare_archived_layout(
        action_flow, bytes(flat_action()), disk[overlay['offset']:overlay['offset'] + overlay['length']])
    report = dict(passed=True, cases=1024, groups=groups, valid_indices=valid_indices,
                  archived_layout=archived_layout,
                  original_sha256=sha256(disk).hexdigest(),
                  control_flow_sha256=sha256(flow_bytes).hexdigest(),
                  script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  scope=dict(prepared_invalid_clip_codes=True, selected_flat_overlays=True,
                             execution_stops_after_dispatch=True, target_executed=False,
                             native_reachability_proved=False, all_banks_checked=False,
                             assembly_executed=False, native_execution=False))
    (ROOT/'Tools/Disasm/Reports/ClipWorkingByteDispatchVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, cases=1024, groups=len(groups)), ensure_ascii=False))


if __name__ == '__main__':
    inspect()
