"""База HL' родительского обхода до вычислителя, без сборки.

Документация ../../../Docs/ActionProjectedCapture.md#база-записи-в-родительском-обходе
"""
from hashlib import sha256
import json

from CheckActionParameterActivation import flat_action
from CheckArchiveEngineSource import ROOT
from CheckMusic import Simulator, get_registers
from CheckMusicGateTicks import Memory
from skoolkit.simutils import H, L, PC, SP, xB, xC, xH, xL


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    instructions = next(region for region in json.loads((reports / 'ControlFlow.json').read_bytes())
                        if region['name'] == 'Action')['instructions']
    code = {row['address']: row for row in instructions}
    for pc, row in code.items():
        if 0xE0D1 <= pc < 0xE14C:
            data = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(data)] == data
    assert code[0xE0D1]['operation'] == 'LD BC,#0040'
    assert code[0xE0D4]['operation'] == 'LD HL,#A100'
    assert code[0xE0E2]['operation'] == 'EXX'
    assert code[0xE0E3]['operation'] == 'ADD HL,BC'
    memory = Memory(flat_action())
    cpu = Simulator(memory)
    original_marker = bytes(memory[0xA740:0xA742])
    assert original_marker == bytes.fromhex('8080')
    active = bytes.fromhex('00000000001000000000')
    counts = {'active_slot': 0, 'marker_continue': 0, 'marker_stop': 0, 'empty': 0}

    def execute(kind, active_slot=None, marker_slot=None, marker_low=None):
        # Восстановление исходного типа пустого слота и настоящего конечного маркера.
        for index in range(25):
            pointer = 0xA100 + 64 * index
            memory[pointer:pointer + 10] = [0, 0x80] + [0] * 8
        memory[0xA740:0xA742] = original_marker
        if active_slot is not None:
            pointer = 0xA100 + 64 * active_slot
            memory[pointer:pointer + len(active)] = active
        if marker_slot is not None:
            memory[0xA100 + 64 * marker_slot] = marker_low
        cpu.registers[:] = get_registers({'PC': 0xE0D1, 'SP': 0xBFFE,
            '^HL': 0x1357, '^BC': 0x2468}, None, False)
        visited = []
        for _ in range(2000):
            pc = cpu.registers[PC]
            if pc in (0xAF43, 0xE4A6):
                break
            if pc == 0xE0E4:
                visited.append(cpu.registers[H] * 256 + cpu.registers[L])
            cpu.run()
        else:
            raise AssertionError('Не достигнута граница вычислителя или очередь')
        stopped = marker_slot is not None and marker_low >= 128
        if stopped:
            last = marker_slot
            target = 0xE4A6
        elif active_slot is not None:
            last = active_slot
            target = 0xAF43
        else:
            last = 25
            target = 0xE4A6
        assert visited == [0xA100 + 64 * index for index in range(last + 1)]
        pointer = 0xA100 + 64 * last
        assert cpu.registers[PC] == target
        assert cpu.registers[xH] * 256 + cpu.registers[xL] == pointer
        assert cpu.registers[xB] * 256 + cpu.registers[xC] == 64
        assert cpu.registers[SP] == pointer + (10 if target == 0xAF43 else 2)
        counts[kind] += 1

    execute('empty')
    for slot in range(25):
        execute('active_slot', active_slot=slot)
        for low in range(256):
            execute('marker_stop' if low >= 128 else 'marker_continue',
                active_slot=slot + 1 if slot < 24 else None, marker_slot=slot, marker_low=low)
    result = dict(passed=True, original_disk_sha256=manifest['sha256'], total_cases=sum(counts.values()),
        cases=counts, start=0xE0D1, stops=[0xAF43, 0xE4A6],
        first_record=0xA100, record_stride=64, working_records=25, original_end_marker_address=0xA740,
        original_end_marker_hex=original_marker.hex(), exact_record_visit_order_checked=True,
        alternate_HL_equals_current_record_at_boundary=True, alternate_BC_equals_stride=True,
        all_256_marker_low_bytes_at_each_working_slot=True,
        before_compute_vector_only=True, full_capture_pointer_invariant_proved=False,
        fixtures_control_record_fields=True, no_helper_calls_substituted=True,
        CPU_execution=True, IRQ_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'ActionProjectionRecordPointerVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return result


if __name__ == '__main__':
    result = check()
    print('Профилей:', result['total_cases'], result['cases'])
