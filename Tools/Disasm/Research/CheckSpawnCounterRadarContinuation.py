"""Продолжение условного чтения ограничителя до возврата планировщика.

Документация: ../../../Docs/ActionSpawnPhysicalRows.md#возврат-после-условного-чтения-ограничителя
"""
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path

import CheckSpawnCounterRadarRead as parent
from CheckMusic import PC, SP

ROOT = Path(__file__).resolve().parents[3]


def check():
    reports = ROOT/'Tools/Disasm/Reports'
    old_path = reports/'SpawnCounterRadarReadVerification.json'
    old_bytes = old_path.read_bytes()
    original_simulator = parent.Simulator
    captured = []

    class CapturedSimulator(original_simulator):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            captured.append(self)

    try:
        parent.Simulator = CapturedSimulator
        with redirect_stdout(io.StringIO()):
            parent_result = parent.check()
    finally:
        parent.Simulator = original_simulator
        old_path.write_bytes(old_bytes)
    assert old_path.read_bytes() == old_bytes
    assert parent_result['passed'] and len(captured) == parent_result['cases'] == 48
    cases = []
    for index, cpu in enumerate(captured):
        memory = cpu.memory
        assert cpu.registers[PC] == 0x7B66 and cpu.registers[SP] == 0xBFFC
        assert cpu.registers[0] == 0xFE and memory.footer_reads == [(0x7B61, 255)]
        assert not memory.footer_writes
        assert bytes(memory[0xBFFC:0xBFFE]) == bytes.fromhex('6aa8')
        before_reads = list(memory.footer_reads)
        before_writes = list(memory.footer_writes)
        memory.watching = True
        trace = sha256()
        positions = set()
        for steps in range(200000):
            pc = cpu.registers[PC]
            if pc == 0xA86A:
                break
            positions.add((memory.o7ffd & 7, pc))
            trace.update(bytes((memory.o7ffd & 7, pc & 255, pc >> 8)))
            memory.pc = pc
            cpu.run()
        else:
            raise AssertionError(('continuation did not return', index, hex(cpu.registers[PC])))
        memory.watching = False
        assert cpu.registers[SP] == 0xBFFE and memory.o7ffd == 0x10
        assert memory.footer_reads == before_reads and memory.footer_writes == before_writes
        assert bytes(memory[0x77C1:0x77C3]) == bytes.fromhex('ff80')
        cases.append(dict(profile=index, instructions=steps, return_PC=cpu.registers[PC],
            return_SP=cpu.registers[SP], trace_sha256=trace.hexdigest(),
            positions=[list(p) for p in sorted(positions)],
            extra_End05_low_reads=0, extra_End05_low_writes=0))
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        parent_producer_sha256=sha256(Path(parent.__file__).read_bytes()).hexdigest(),
        original_disk_sha256=parent_result['original_disk_sha256'],
        control_flow_sha256=parent_result['control_flow_sha256'],
        historical_parent_report_preserved=True,
        regenerated_parent_result_sha256=sha256(json.dumps(parent_result, sort_keys=True).encode()).hexdigest(),
        inherited_prepared_geometry_key_words_counter_arguments_and_stack=True,
        registers_memory_or_PC_assigned_at_continuation_boundary=False,
        final_random_call_and_external_return_executed=True,
        natural_game_origin_or_original_format_role_proved=False,
        cases=cases, IRQ_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = check()
    (ROOT/'Tools/Disasm/Reports/SpawnCounterRadarContinuationVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, cases=len(result['cases']),
        instruction_counts=sorted({row['instructions'] for row in result['cases']}))))
