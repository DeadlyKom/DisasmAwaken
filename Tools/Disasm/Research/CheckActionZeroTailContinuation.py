"""Условное исполнение нулевого хвоста ACTION после настоящего диспетчера.

Документация: ../../../Docs/ActionArchivedFileEnd.md#исполнение-нулевого-хвоста-после-косвенного-перехода
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckIntro import ROOT
from CheckActionParameterActivation import RecordedBanks, flat_action
from CheckMusic import Simulator
from CheckScreenUpdate import PortTrace
from skoolkit.simutils import PC, SP, R, T


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    assert manifest['sha256'] == '55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    entry = next(row for row in manifest['entries'] if row['slot'] == 17)
    original = disk[entry['offset']:entry['offset'] + entry['length']]
    assert original[0x9866:0xA000] == bytes(1946)
    flat = flat_action()
    assert bytes(flat[0xC000:]) == original[0x6000:]
    table = original[0x8F50:0x9050]
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    code = {row['address']: row for group in json.loads(flow_bytes) if group['name'] == 'Action'
            for row in group['instructions']}
    ranges_bytes = (reports / 'UnclassifiedRangeReferences.json').read_bytes()
    ranges = [row for row in json.loads(ranges_bytes)['entries'] if row['slot'] == 17
              and 0x9866 <= row['offset'] < 0xA000]
    cases = []
    covered = set()
    for state in range(256):
        index = (state * 2) & 255
        target = int.from_bytes(table[index:index + 2], 'little')
        if not 0xF866 <= target <= 0xFFFF:
            continue
        banks = [bytearray([0xA0 + page] * 0x4000) for page in range(8)]
        banks[5], banks[2], banks[0] = (bytearray(flat[0x4000:0x8000]),
                                      bytearray(flat[0x8000:0xC000]), bytearray(flat[0xC000:]))
        memory = RecordedBanks(banks=banks, out7ffd=0x10)
        memory[0xA10A], memory[0xA10C] = state, 0xA5
        cpu = Simulator(memory, {'PC': 0xF843, 'IX': 0xA100, 'SP': 0xBFFE, 'IY': 0x5C3A})
        ports = PortTrace(cpu)
        cpu.set_tracer(ports)
        # Проверяем каждую исходную инструкцию диспетчера до передачи управления.
        for _ in range(32):
            pc = cpu.registers[PC]
            row = code[pc]
            raw = bytes.fromhex(row['hex'])
            assert original[row['offset']:row['offset'] + len(raw)] == raw == bytes(memory[pc:pc + len(raw)])
            cpu.run()
            if pc == 0xF85D:
                break
        else:
            raise AssertionError('JP (HL) не достигнут')
        assert cpu.registers[PC] == target and cpu.registers[SP] == 0xBFFA
        before = list(cpu.registers)
        saved_banks = [bytes(bank) for bank in memory.banks]
        memory.writes, memory.recording = [], True
        # Исполняем только исходные нули до перехода PC через FFFF, ROM не запускаем.
        count = 0x10000 - target
        for pc in range(target, 0x10000):
            assert cpu.registers[PC] == pc and memory[pc] == 0
            cpu.run()
        memory.recording = False
        assert cpu.registers[PC] == 0
        assert all(cpu.registers[i] == value for i, value in enumerate(before) if i not in (PC, R, T))
        assert cpu.registers[R] == (before[R] & 0x80) | ((before[R] + count) & 0x7F)
        assert cpu.registers[T] - before[T] == 4 * count
        assert not memory.writes and not ports.writes and memory.o7ffd == 0x10
        assert [bytes(bank) for bank in memory.banks] == saved_banks
        touched = []
        for row in ranges:
            start = max(target, row['offset'] + 0x6000)
            end = min(0x10000, row['offset'] + 0x6000 + row['length'])
            if start < end:
                touched.append(dict(path=row['path'], first_pc=start, length=end - start))
                covered.update(range(start, end))
        cases.append(dict(StateCode=state, target=target, NOP_steps=count,
                          final_PC=0, final_SP=cpu.registers[SP], unresolved_ranges_executed=touched))
    assert len(cases) == 26
    assert len({(row['StateCode'] * 2) & 255 for row in cases}) == 13
    assert len({row['target'] for row in cases}) == 10
    assert any(row['first_pc'] <= 0xFA61 and row['first_pc'] + row['length'] >= 0xFD01
               for case in cases for row in case['unresolved_ranges_executed']
               if row['path'].endswith('Unclassified9A61_9D01.bin'))
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        unresolved_ranges_sha256=sha256(ranges_bytes).hexdigest(),
        cases=cases, CPU_cases=len(cases), NOP_steps=sum(row['NOP_steps'] for row in cases),
        distinct_wrapped_indices=13, distinct_target_addresses=10,
        distinct_unresolved_bytes_executed=len(covered),
        exact_all_banks_and_registers_except_PC_R_T_preserved=True,
        memory_writes_and_OUT_absent=True, R_increment_and_four_T_per_NOP_checked=True,
        final_PC_zero_not_executed=True, StateCode_prepared=True,
        IRQ_executed=False, native_run=False, assembly_executed=False,
        normal_game_origin_of_invalid_states_proved=False,
        intended_tail_purpose_or_global_unused_status_proved=False)
    (reports / 'ActionZeroTailContinuationVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: result[key] for key in ('CPU_cases', 'NOP_steps', 'distinct_unresolved_bytes_executed')}))
    return result


if __name__ == '__main__':
    inspect()
