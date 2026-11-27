"""Чтение младшего байта ограничителя командой, возникшей из операнда счётчика.

Документация: ../../../Docs/ActionSpawnPhysicalRows.md#счётчик-как-вторая-команда-допуска
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckActionParameterActivation import flat_action
from CheckMusic import Simulator, get_registers, PC
from ReferenceActionRecordFilters import STREAM_POINTERS
from StationLegacyReturnPublication import inspect_delta
from skoolkit.simutils import A, B, C, SP


ROOT = Path(__file__).resolve().parents[3]


class WatchedMemory(list):
    watching = False
    pc = None

    def __getitem__(self, address):
        value = super().__getitem__(address)
        if self.watching and isinstance(address, int) and address in self.ends:
            self.reads.append((self.pc, address, value))
        return value

    def __setitem__(self, address, value):
        if self.watching and isinstance(address, int):
            if address in self.ends:
                self.writes.append((self.pc, address, value))
            if address == 0x7B61:
                self.counter_writes.append((self.pc, value))
        super().__setitem__(address, value)


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    gate_raw = (reports / 'SpawnGateReadOperandsInspection.json').read_bytes()
    gate = json.loads(gate_raw)
    assert gate['passed'] and gate['original_disk_sha256'] == manifest['sha256']
    assert 3 in gate['generated_opcodes']
    gate_producer = Path(__file__).parent / 'InspectSpawnGateReadOperands.py'
    assert gate['producer_sha256'] == sha256(gate_producer.read_bytes()).hexdigest()
    flow_hash = sha256((reports / 'ControlFlow.json').read_bytes()).hexdigest()
    gate_delta = None
    if gate['control_flow_sha256'] != flow_hash:
        gate_delta = inspect_delta()
        assert gate_delta['previous_full_registries_reconstructed_byte_identically']
        assert gate['control_flow_sha256'] == gate_delta['previous_control_flow_sha256']
        assert flow_hash == gate_delta['control_flow_sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 17)
    source = (ROOT / (entry['path'] + '.bin')).read_bytes()
    assert source == disk[entry['offset']:entry['offset'] + len(source)]
    flat = flat_action()
    assert bytes(flat[0x6000:0x7F8F]) == source[0x23D:0x21CC]
    assert bytes(flat[0x7F8F:]) == source[0x1F8F:]
    ends = [int.from_bytes(bytes(flat[0x7799 + 2 * i:0x779B + 2 * i]), 'little') + 8
        for i in range(16)]
    assert len(set(ends)) == 16 and all(flat[p:p + 2] == [255, 128] for p in ends)
    assert bytes(flat[0x7B60:0x7B64]) == bytes.fromhex('3e003df2')
    profiles = []
    for index, target in enumerate(ends):
        for value in range(256):
            memory = WatchedMemory(flat)
            memory.ends = set(ends)
            memory.reads, memory.writes, memory.counter_writes = [], [], []
            # Изолированный допустимый opcode 03, однофазный вход и отсутствие свободных записей.
            memory[0x7B60], memory[0x7B59], memory[target] = 3, 1, value
            memory[0xA100], memory[0xA101] = 128, 128
            for offset in range(9):
                memory[0x9B78 + offset] = 0
            stream0 = STREAM_POINTERS[0]
            memory[stream0:stream0 + 3] = [1, 0, 0]
            cpu = Simulator(memory)
            cpu.registers[:] = get_registers({'AF': 0xFF44, 'DE': 3,
                '^AF': 0x0B00, 'SP': 0xBFFE}, None, False)

            def invoke(address, gate_transfer=False):
                memory.watching = False
                memory[0xBFFE], memory[0xBFFF] = 255, 63
                cpu.registers[SP], cpu.registers[PC] = 0xBFFE, address
                memory.watching = True
                for instructions in range(2000):
                    pc = cpu.registers[PC]
                    if pc == 0x3FFF or gate_transfer and pc in (0x79A8, 0x7B66):
                        break
                    memory.pc = pc
                    cpu.run()
                else:
                    raise AssertionError(('Нет возврата', index, value, address, cpu.registers[PC]))
                memory.watching = False
                assert cpu.registers[SP] == (0xBFFE if gate_transfer else 0xC000)

            # Настоящий SetCountdown задаёт 8 из A=FF и E=3, байт 0A извне не записывается.
            invoke(0x79A8)
            assert memory[0x7B61] == 8 and cpu.registers[16] == 11
            assert not memory.reads and not memory.writes
            counts = []
            for call in range(9):
                # BC является подготовленным аргументом каждого нового внешнего вызова.
                cpu.registers[B], cpu.registers[C] = (target - 1) >> 8, (target - 1) & 255
                invoke(0x7B58, gate_transfer=call == 8)
                counts.append(memory[0x7B61])
                if call == 0:
                    assert memory[0x7B61] == 10
                    assert (0x79A8, 10) in memory.counter_writes
                    assert not memory.reads
            # Второй допуск наступает через восемь вызовов, INC BC адресует исходный младший байт.
            assert memory.reads == [(0x7B61, target, value)]
            assert not memory.writes and memory[target] == value and memory[target + 1] == 128
            expected_target = 0x79A8 if 1 <= value <= 128 else 0x7B66
            assert cpu.registers[PC] == expected_target
            assert cpu.registers[A] == (value - 1) & 255
            assert counts == [10] * 9, (index, value, counts)
            profiles.append(dict(end_index=index, address=target, read_value=value,
                prefix_handoff_PC=expected_target, handoff_A=cpu.registers[A],
                counter_writes=memory.counter_writes))
    summaries = []
    for index, target in enumerate(ends):
        rows = profiles[256 * index:256 * (index + 1)]
        assert len(rows) == 256
        summaries.append(dict(end_index=index, address=target, cases=256,
            SetCountdown_handoffs=sum(row['prefix_handoff_PC'] == 0x79A8 for row in rows),
            NextRandomWord0_handoffs=sum(row['prefix_handoff_PC'] == 0x7B66 for row in rows),
            trace_sha256=sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest(),
            original_FF_witness=rows[-1]))
    result = dict(passed=True, cases=len(profiles), physical_ends=16, byte_values_per_end=256,
        original_FF_cases=16, counter8_and_counter0A_produced_by_original_code=True,
        actual_read_PC=0x7B61, footer_write_count=0, complete_external_returns_per_case=9,
        final_prefix_stops_before_SetCountdown_or_NextRandomWord0=True,
        final_prefix_external_return_executed=False,
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], ACTION_sha256=sha256(source).hexdigest(),
        admitted_opcode_domain_report_sha256=sha256(gate_raw).hexdigest(),
        current_control_flow_sha256=flow_hash, detached_Station_return_delta_validation=gate_delta,
        dependency_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
            for name in ('CheckActionParameterActivation.py', 'ReferenceActionRecordFilters.py')},
        profiles=summaries, prepared_opcode=3, prepared_initial_alternate_A=11,
        initial_phase=1, caller_BC_reset_to_target_minus_one_each_call=True,
        prepared_no_free_slots_camera_and_Stream0=True,
        full_frame_or_natural_opcode_register_and_position_origin_proved=False,
        global_field_role_or_unusedness_proved=False, IRQ_execution=False,
        assembly_executed=False, native_execution=False)
    (reports / 'SpawnCounterOpcodeReadVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(len(profiles), 'цепочек, 16 ограничителей, счётчик 0A сформирован исходным кодом')
    return result


if __name__ == '__main__':
    check()
