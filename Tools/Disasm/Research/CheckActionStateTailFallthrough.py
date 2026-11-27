"""Непрерывное продолжение диспетчера через исходный нулевой хвост до PC=0000.

Документация: ../../../Docs/ActionArchivedFileEnd.md#исполнение-нулевого-хвоста-до-окна-rom
"""
from hashlib import sha256
import inspect
import json
from pathlib import Path

from CheckActionParameterActivation import RecordedBanks, flat_action
from CheckMusic import Simulator
from CheckScreenUpdate import PortTrace
from StationLegacyReturnPublication import inspect_delta
from skoolkit.simutils import PC, SP, R, T, IFF

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'


def check():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 17)
    original = disk[entry['offset']:entry['offset'] + entry['length']]
    assert original[0x9866:0xA000] == bytes(1946)
    raw = (REPORTS / 'ActionObjectStateTailTargetsInspection.json').read_bytes()
    parent = json.loads(raw)
    assert parent['passed'] and parent['original_disk_sha256'] == manifest['sha256']
    assert parent['source_script_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/CheckActionObjectStateDispatch.py').read_bytes()).hexdigest()
    flow_raw = (REPORTS / 'ControlFlow.json').read_bytes()
    delta = None
    if parent['control_flow_sha256'] != sha256(flow_raw).hexdigest():
        delta = inspect_delta()
        assert delta['previous_full_registries_reconstructed_byte_identically']
        assert parent['control_flow_sha256'] == delta['previous_control_flow_sha256']
        assert sha256(flow_raw).hexdigest() == delta['control_flow_sha256']
    code = {row['address']: row for group in json.loads(flow_raw) if group['name'] == 'Action'
            for row in group['instructions']}
    flat = flat_action()
    cases = []
    for target_case in parent['tail_targets']:
        state, target = target_case['StateCode'], target_case['target']
        offset = (2 * state) & 255
        assert target == int.from_bytes(original[0x8F50 + offset:0x8F52 + offset], 'little')
        for initial_R in (0x7F, 0x80):
            for initial_IFF in (0, 1):
                banks = [bytearray([0xA0 + page] * 0x4000) for page in range(8)]
                banks[5], banks[2], banks[0] = (bytearray(flat[0x4000:0x8000]),
                                               bytearray(flat[0x8000:0xC000]), bytearray(flat[0xC000:]))
                memory = RecordedBanks(banks=banks, out7ffd=0x10)
                memory[0xA10A], memory[0xA10C] = state, 0xA5
                cpu = Simulator(memory, {'PC': 0xF843, 'IX': 0xA100, 'SP': 0xBFFE, 'IY': 0x5C3A})
                cpu.registers[R], cpu.registers[IFF] = initial_R, initial_IFF
                ports = PortTrace(cpu)
                cpu.set_tracer(ports)
                memory.writes, memory.recording = [], True
                # Исполнение исходного суффикса, между JP и первым NOP состояние не назначается заново.
                for prefix_steps in range(32):
                    pc = cpu.registers[PC]
                    row = code[pc]
                    opbytes = bytes.fromhex(row['hex'])
                    assert bytes(memory[pc:pc + len(opbytes)]) == opbytes
                    assert original[row['offset']:row['offset'] + len(opbytes)] == opbytes
                    cpu.run()
                    if pc == 0xF85D:
                        break
                else:
                    raise AssertionError(('missing_indirect_jump', state))
                assert cpu.registers[PC] == target and cpu.registers[SP] == 0xBFFA
                assert len(memory.writes) == 5 and memory.o7ffd == 0x10 and not ports.writes
                before = cpu.registers.copy()
                before_banks = [bank.copy() for bank in memory.banks]
                count = 0x10000 - target
                for pc in range(target, 0x10000):
                    assert cpu.registers[PC] == pc and memory[pc] == 0
                    cpu.run()
                expected = before.copy()
                expected[PC] = 0
                expected[R] = (before[R] & 128) | ((before[R] + count) & 127)
                expected[T] += 4 * count
                assert cpu.registers == expected
                assert memory.banks == before_banks and len(memory.writes) == 5
                assert memory.o7ffd == 0x10 and not ports.writes
                assert bytes(memory[0xBFFA:0xBFFE]) == bytes.fromhex('5E F8 00 A1')
                cases.append(dict(StateCode=state, target=target, initial_R=initial_R,
                    initial_IFF=initial_IFF, prefix_instructions=prefix_steps + 1,
                    NOP_instructions=count, final_PC=0, final_SP=0xBFFA))
    assert len(cases) == 104 and len({row['StateCode'] for row in cases}) == 26
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_raw).hexdigest(),
        parent_target_report_sha256=sha256(raw).hexdigest(),
        detached_Station_return_delta_validation=delta,
        simulator_sha256=sha256(Path(inspect.getfile(Simulator)).read_bytes()).hexdigest(),
        memory_model_sha256=sha256(Path(inspect.getfile(RecordedBanks)).read_bytes()).hexdigest(),
        flat_action_producer_sha256=sha256(Path(inspect.getfile(flat_action)).read_bytes()).hexdigest(),
        cases=cases, CPU_cases=len(cases), distinct_targets=len({row['target'] for row in cases}),
        sequential_opcode_fetch_interval=[min(row['target'] for row in cases), 65535],
        final_PC=0, original_saved_IX_and_resume_word_not_consumed=True,
        all_registers_except_PC_R_T_preserved_during_NOPS=True,
        exact_R_and_4T_per_NOP_checked=True, all_eight_RAM_banks_unchanged_during_NOPS=True,
        original_zero_tail_and_prepared_StateCode_required=True,
        IRQ_injected=False, ROM_at_0000_executed=False,
        natural_state_generation_and_modified_tail_execution_proved=False,
        global_tail_unused_or_whole_game_failure_proved=False,
        CPU_execution=True, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = check()
    (REPORTS / 'ActionStateTailFallthroughVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('104 continuous dispatch/tail profiles reach PC=0000 with saved frame unconsumed; no IRQ or ROM execution')
