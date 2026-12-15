"""Локальные источники сохраняемых состояний объектов ACTION.

Документация: ../../../Docs/ActionObjectStateDispatch.md#значения-прямых-писателей-сохраняемых-состояний
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckIntro import ROOT
from CheckActionParameterActivation import RecordedBanks, flat_action
from CheckMusic import Simulator
from CheckScreenUpdate import PortTrace
from skoolkit.simutils import A, PC, R, SP


# Начало проверяемого линейного фрагмента, адрес записи, конец, поле и источник.
SITES = (
    (0x62B8, 0x62BB, 0x62BE, 0x19, 'copy_StateCode', 'IX'),
    (0x78F5, 0x7925, 0x7928, 0x16, 'zero', 'IY'),
    (0x7AB2, 0x7AB5, 0x7AB8, 0x16, 'copy_StateCode', 'IX'),
    (0x7E5D, 0x7E60, 0x7E63, 0x16, 'copy_StateCode', 'IX'),
    (0xE8F2, 0xE8F2, 0xE8F6, 0x16, 'constant_0D', 'IY'),
    (0xE942, 0xE945, 0xE948, 0x16, 'copy_StateCode', 'IX'),
    (0xE96D, 0xE970, 0xE973, 0x16, 'copy_StateCode', 'IX'),
    (0xF466, 0xF466, 0xF46A, 0x16, 'constant_0C', 'IY'),
    (0xF48C, 0xF490, 0xF493, 0x16, 'decrement_saved_byte', 'IX'),
    (0xF508, 0xF50E, 0xF511, 0x16, 'R_mask_1_plus_2', 'IX'),
    (0xF56E, 0xF56E, 0xF572, 0x16, 'constant_02', 'IY'),
    (0xF77C, 0xF782, 0xF785, 0x16, 'R_mask_1_plus_2', 'IX'),
)


def inspect_state0b_counter_activation(code, flat):
    """Проверяет парные записи состояния и счётчика, затем хвост успешного создания."""
    activations = ((0xF504, 0xF511, 'IX'), (0xF566, 0xF572, 'IY'), (0xF778, 0xF785, 'IX'))
    immediate = {pc for pc, row in code.items()
                 if re.fullmatch(r'LD \((IX|IY)\+#0A\),#0B', row['operation'])}
    assert immediate == {start for start, _, _ in activations}
    base = 0xA100
    result = []
    for start, end, register in activations:
        prefix = [row for pc, row in sorted(code.items()) if start <= pc < end]
        assert all(not row['operation'].startswith(('JP ', 'JR ', 'CALL ', 'RET', 'RST ')) for row in prefix)
        for row in prefix:
            raw = bytes.fromhex(row['hex'])
            assert bytes(flat[row['address']:row['address'] + len(raw)]) == raw
        allowed_counts = {2} if register == 'IY' else {2, 3}
        traces = set()
        for value in range(256):
            banks = [bytearray(0x4000) for _ in range(8)]
            banks[5], banks[2], banks[0] = (bytearray(flat[0x4000:0x8000]),
                                           bytearray(flat[0x8000:0xC000]), bytearray(flat[0xC000:]))
            memory = RecordedBanks(banks=banks, out7ffd=0x10)
            memory[base + 0x0A] = memory[base + 0x16] = value
            cpu = Simulator(memory, {'IX': base, 'IY': base, 'SP': 0xBFFE, 'R': value})
            cpu.run(start, end)
            count = memory[base + 0x16]
            assert memory[base + 0x0A] == 0x0B and count in allowed_counts
            trace = [(0x0B, count)]
            for expected in reversed(range(count)):
                cpu.run(0xF48C, 0xF499)
                state, count = memory[base + 0x0A], memory[base + 0x16]
                assert count == expected and state == (0x0B if count else 0x09)
                trace.append((state, count))
            assert memory.o7ffd == 0x10 and cpu.registers[SP] == 0xBFFE
            traces.add(tuple(trace))
        assert {trace[0][1] for trace in traces} == allowed_counts
        result.append(dict(state_write=start, counter_write=prefix[-1]['address'], register=register,
                           CPU_cases=256, state_and_counter_paths=sorted(traces)))
    return dict(passed=True, activations=result, initial_0B_store_positions=sorted(immediate),
                CPU_cases=768, successful_spawn_tail_entry=0xF48C,
                F490_decrement_underflow_on_tested_paths=False,
                previously_saved_or_indirect_0B_entries_exhausted=False)


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    assert manifest['sha256'] == '55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    entry = next(row for row in manifest['entries'] if row['slot'] == 17)
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    code = {row['address']: row for group in json.loads(flow_bytes) if group['name'] == 'Action'
            for row in group['instructions']}
    for row in code.values():
        raw = bytes.fromhex(row['hex'])
        start = entry['offset'] + row['offset']
        assert disk[start:start + len(raw)] == raw
    writers = {pc for pc, row in code.items()
               if re.fullmatch(r'LD \((IX|IY)\+#(16|19)\),.+', row['operation'])}
    assert writers == {site[1] for site in SITES}
    flat = flat_action()
    results = []
    for start, writer, end, field, role, index_register in SITES:
        values = set()
        for value in range(256):
            banks = [bytearray(0x4000) for _ in range(8)]
            banks[5], banks[2], banks[0] = (bytearray(flat[0x4000:0x8000]),
                                          bytearray(flat[0x8000:0xC000]), bytearray(flat[0xC000:]))
            memory = RecordedBanks(banks=banks, out7ffd=0x10)
            base = 0xA100
            memory[base + 10] = value if role == 'copy_StateCode' else 0x0B
            memory[base + 22] = value
            cpu = Simulator(memory, {'PC': start, 'IX': base, 'IY': base,
                                      'SP': 0xBFFE, 'A': value, 'R': value})
            assert cpu.registers[A] == value and cpu.registers[R] == value
            ports = PortTrace(cpu)
            cpu.set_tracer(ports)
            memory.writes, memory.recording = [], True
            # Проверяем исходные инструкции локального источника и последующей записи.
            for _ in range(32):
                pc = cpu.registers[PC]
                row = code[pc]
                raw = bytes.fromhex(row['hex'])
                assert bytes(memory[pc:pc + len(raw)]) == raw
                assert not row['operation'].startswith(('JP ', 'JR ', 'CALL ', 'RET', 'RST '))
                cpu.run()
                if cpu.registers[PC] == end:
                    break
            else:
                raise AssertionError(('нет конца фрагмента', start))
            actual = memory[base + field]
            if role == 'copy_StateCode':
                assert actual == value
            elif role == 'zero':
                assert actual == 0
            elif role.startswith('constant_'):
                assert actual == int(role.split('_')[1], 16)
            elif role == 'decrement_saved_byte':
                assert actual == (value - 1) & 255 and memory[base + 10] == 0x0B
            else:
                assert actual in (2, 3)
            assert not ports.writes and memory.o7ffd == 0x10 and cpu.registers[SP] == 0xBFFE
            assert all(bank == 2 and base - 0x8000 <= offset < base - 0x8000 + 64
                       for bank, offset, _ in memory.writes)
            values.add(actual)
        if role == 'R_mask_1_plus_2':
            assert values == {2, 3}
        results.append(dict(start=start, writer=writer, end=end, field_offset=field,
            index_register=index_register, source_role=role, CPU_cases=256,
            output_domain=([0, 255] if len(values) == 256 else sorted(values)),
            domain_is_contiguous_interval=len(values) == 256))
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_Action_instructions_checked=len(code), CPU_cases=3072, writers=results,
        state0B_counter_activation=inspect_state0b_counter_activation(code, flat),
        IX_IY_valid_record_and_original_code_required=True, IRQ_executed=False,
        no_OUT_and_SP_unchanged=True, writes_confined_to_prepared_record=True,
        counter_decrement_profile_stops_before_conditional_state_change=True,
        prior_source_of_copied_StateCode_proved=False,
        all_runtime_writes_and_invalid_state_reachability_exhausted=False,
        assembly_executed=False, native_run=False)
    (reports / 'SavedStateWriterDomainsVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('SavedState: 12 писателей, 3072 локальных сценария, домены подтверждены')
    return result


if __name__ == '__main__':
    inspect()
