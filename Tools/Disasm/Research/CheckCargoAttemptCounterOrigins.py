"""R-зависимые инициализаторы ReuseByte, включая дополнительный бит 2 класса 8.

Документация: ../../../Docs/ActionClass19Spawn.md#источники-числа-попыток
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckActionParameterActivation import flat_action
from CheckIntro import ROOT
from CheckMusic import PC, Simulator, get_registers


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    code = {row['address']: row for group in json.loads(flow_bytes) if group['name'] == 'Action'
            for row in group['instructions']}
    functions_bytes = (reports / 'Functions.json').read_bytes()
    state0f = next(f for f in json.loads(functions_bytes)
                   if f['region'] == 'Action' and f['name'] == 'UpdatePhaseAndNearVector')
    state0f_rows = [row for row in code.values() if row['slot'] == state0f['slot']
                   and state0f['offset'] <= row['offset'] < state0f['end_offset']]
    assert state0f_rows
    baseline = flat_action()
    # Проверка обеих физических последовательностей по диску и перенесённому коду.
    selected = [row for pc, row in code.items() if 0x7AB8 <= pc < 0x7AC3 or 0x7E63 <= pc < 0x7E7D]
    for row in selected + state0f_rows:
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        assert bytes(baseline[row['address']:row['address'] + len(raw)]) == raw
    # Проверка собственных индексных писателей State0F, без распространения вывода на детей и косвенные адреса.
    own_writers = []
    for row in state0f_rows:
        raw = bytes.fromhex(row['hex'])
        if (len(raw) >= 3 and raw[0] in (0xDD, 0xFD) and raw[2] == 0x18
                and (raw[1] in (0x34, 0x35, 0x36, *range(0x70, 0x76), 0x77)
                     or raw[1] == 0xCB and (raw[3] < 0x40 or raw[3] >= 0x80))):
            own_writers.append(row['address'])
    assert not own_writers

    class Memory(list):
        def __init__(self, data):
            super().__init__(data)
            self.recording = False
            self.writes = []

        def __setitem__(self, address, value):
            if self.recording:
                assert isinstance(address, int)
                self.writes.append((address, value))
            super().__setitem__(address, value)

    # Проверка наблюдателя самостоятельной инструкцией записи CPU.
    probe = Memory([0] * 65536)
    probe[0x4000] = 0x77
    cpu = Simulator(probe)
    cpu.registers[:] = get_registers(dict(PC=0x4000, HL=0x7000, AF=0xA500), None, False)
    probe.recording = True
    cpu.run()
    assert probe.writes == [(0x7000, 0xA5)]
    memory = Memory(baseline)
    cpu = Simulator(memory)
    groups = []

    def r_after(seed, cost):
        return (seed & 128) | ((seed + cost) & 127)

    # Проверка каждого начального R, а у FinishSpawnRecord также всех полных кодов класса.
    for name, start, stop, classes in (
            ('SpawnAlternate', 0x7AB8, 0x7AC3, (None,)),
            ('FinishSpawnRecord', 0x7E63, 0x7E7D, range(256))):
        values = Counter()
        low_counts = Counter()
        class8 = Counter()
        cases = 0
        for cls in classes:
            for seed in range(256):
                memory.recording = False
                memory[0xA718] = 0xA5
                memory[0xA712] = cls if cls is not None else 1
                cpu.registers[:] = get_registers(dict(PC=start, IX=0xA700, SP=0xBFFE, R=seed), None, False)
                expected = ((r_after(seed, 2) & 15) + 1) & 15
                extra = name == 'FinishSpawnRecord' and cls == 8 and bool(r_after(seed, 12) & 0x40)
                if extra:
                    expected |= 4
                cost = 8 if name == 'SpawnAlternate' else 12 if cls != 8 else 18 if extra else 16
                memory.writes.clear()
                memory.recording = True
                for _ in range(20):
                    if cpu.registers[PC] == stop:
                        break
                    cpu.run()
                else:
                    raise AssertionError(('step_limit', name, cls, seed))
                memory.recording = False
                assert memory.writes == [(0xA718, expected)], (name, cls, seed, memory.writes)
                assert cpu.registers[15] == r_after(seed, cost)
                assert cpu.registers[12] == 0xBFFE
                values[expected] += 1
                low_counts[expected & 3] += 1
                if cls == 8:
                    class8[expected] += 1
                cases += 1
        assert set(values) == set(range(16)) and set(low_counts) == set(range(4))
        groups.append(dict(name=name, start=start, stop=stop, CPU_cases=cases,
            complete_byte_domain=sorted(values), low_two_bit_domain=sorted(low_counts),
            value_counts=dict(values), low_counter_counts=dict(low_counts), class8_value_counts=dict(class8)))
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_instructions_checked=len(selected), CPU_cases=sum(g['CPU_cases'] for g in groups), groups=groups,
        only_one_actual_RAM_byte_write_per_execution=True, exact_R_M1_checked=True,
        all_256_initial_R_and_all_256_FinishSpawnRecord_class_codes=True,
        low_counter_is_0_to_3_for_both_producers=True,
        class8_extra_bit2_does_not_change_low_counter=True,
        State0F_own_instructions_checked=len(state0f_rows),
        State0F_own_indexed_offset18_writers=own_writers,
        State0F_child_indirect_or_block_writes_exhausted=False,
        initial_spawn_suffixes_only=True, full_parent_or_full_frame_executed=False,
        all_ReuseByte_writers_and_natural_reinitializations_exhausted=False,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'CargoAttemptCounterOriginsVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, CPU_cases=report['CPU_cases'], counter_domain=[0, 1, 2, 3])))


if __name__ == '__main__':
    check()
