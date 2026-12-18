"""Параметр #11 при полном завершении создания обоих классов НЛО.

Документация: ../../../Docs/ActionSpawnRecordFinish.md#параметр-11-после-диспетчера-нло
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

from CheckActionParameterActivation import RecordedBanks, flat_action
from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers
from CheckScreenUpdate import PortTrace, put
from ReferenceActionFoldedRandom import step
from skoolkit.simutils import A, IXh, IXl, R, T


FIELD = 0xA111
PARAMETER = 0x7DE4


class WitnessMemory(RecordedBanks):
    def __init__(self, banks):
        super().__init__(banks=banks, out7ffd=16)
        self.cpu = None
        self.events = []

    def __getitem__(self, address):
        value = super().__getitem__(address)
        if self.cpu is not None and address == FIELD:
            self.events.append(('read', self.cpu.registers[PC], value))
        return value

    def __setitem__(self, address, value):
        if self.cpu is not None and address == FIELD:
            self.events.append(('write', self.cpu.registers[PC], value))
        super().__setitem__(address, value)


def inspect(*, after_finish=None):
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flat = flat_action()
    action = entries[17]['offset']
    objects = entries[24]
    original_objects = disk[objects['offset']:objects['offset'] + objects['length']]
    assert bytes(flat[0x6000:0x7F8F]) == disk[action + 0x23D:action + 0x21CC]
    assert bytes(flat[0x7F8F:]) == disk[action + 0x1F8F:action + 0xA000]
    assert bytes(flat[0x7DE3:0x7DE8]) == bytes.fromhex('F6 20 DD 77 11')
    expected = [bytearray(0x4000) for _ in range(8)]
    for bank, address in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        expected[bank][:] = bytes(flat[address:address + 0x4000])
    expected[4][:len(original_objects)] = original_objects

    control = WitnessMemory([bank.copy() for bank in expected])
    put(control, 0x4100, bytes.fromhex('3A 11 A1 32 11 A1'))
    control[FIELD] = 0xD5
    control_cpu = Simulator(control, {'PC': 0x4100})
    control.cpu = control_cpu
    control_cpu.run(0x4100, 0x4106)
    assert [(kind, value) for kind, _, value in control.events] == [('read', 0xD5), ('write', 0xD5)]

    nonzero_seed = next(seed for seed in range(65536) if step(seed, 0)['word'] == 1)
    player_seed = next(seed for seed in range(65536) if step(seed, 0)['word'] & 255 == 0xA0)
    cases = (
        (6, 5254, nonzero_seed, 0, 0x655A, (1, 0)),
        (6, nonzero_seed, nonzero_seed, 0, 0x661A, (2, 0)),
        (6, nonzero_seed, player_seed, 0, 0x661A, (2, 26)),
        (7, 5254, nonzero_seed, 0, None, (2, 255)),
        (7, 5254, nonzero_seed, 128, 0xE70D, (2, 1)),
    )
    profiles = []
    for cls, seed, seed10, start_r, link_path, expected_link in cases:
        baseline = None
        instructions = 0
        for value in range(256):
            memory = WitnessMemory([bank.copy() for bank in expected])
            # Подготовка двух активных записей и ограничителя, поиск выполняет исходный обработчик.
            put(memory, 0xA100, bytes((0, 0)) + bytes(62))
            memory[0xA112], memory[FIELD] = cls, 0xA5
            put(memory, 0xA140, bytes((0, 0)) + bytes(62))
            memory[0xA152] = 3
            put(memory, 0xA180, bytes((0x80, 0x80)))
            put(memory, 0xEBDE, seed.to_bytes(2, 'little') + bytes(1))
            put(memory, 0xEBE7, seed10.to_bytes(2, 'little') + bytes(1))
            put(memory, 0xBFFE, bytes((0xFF, 0x3F)))
            memory[PARAMETER] = value
            cpu = Simulator(memory)
            cpu.registers[:] = get_registers(dict(PC=0x7DD4, SP=0xBFFE, IX=0xA100), None, False)
            cpu.registers[R] = start_r
            ports = PortTrace(cpu)
            cpu.set_tracer(ports)
            memory.cpu = cpu
            pcs = []
            for _ in range(512):
                pc = cpu.registers[PC]
                if pc == 0x3FFF:
                    break
                pcs.append(pc)
                cpu.run()
            else:
                raise AssertionError((cls, value, pcs[-20:]))
            memory.cpu = None
            assert cpu.registers[SP] == 0xC000 and memory.o7ffd == 16
            actual = (memory[FIELD], memory[0xA10A], memory[0xA10B])
            assert actual == (value, *expected_link), (cls, seed, start_r, actual, pcs[-40:])
            assert memory.events == [('write', 0x7DE5, value)], (cls, value, memory.events)
            assert 0x64DF in pcs and (0x657F if cls == 6 else 0x6566) in pcs
            assert not ({0x7E4D, 0x7E51, 0x7E55, 0x7E59} & set(pcs))
            if link_path is not None:
                assert link_path in pcs
            else:
                assert 0x6576 in pcs and 0x6577 not in pcs
            assert ports.writes == [(0x7FFD, 20), (0x7FFD, 16)]
            normalized = [bank.copy() for bank in memory.banks]
            normalized[2][FIELD - 0x8000] = 0
            normalized[5][PARAMETER - 0x4000] = 0
            sample = (tuple(cpu.registers), tuple(pcs), tuple(map(bytes, normalized)))
            if baseline is None:
                baseline = sample
            assert sample == baseline, (cls, value, link_path)
            if after_finish is not None:
                after_finish(cpu, memory, cls, seed, seed10, start_r, value)
            instructions += len(pcs)
        profiles.append(dict(ClassCode=cls, Stream0_seed=seed, Stream10_seed=seed10,
                             input_R=start_r, selected_path=link_path,
                             StateCode=expected_link[0], LinkedIndex=expected_link[1],
                             scenarios=256, instructions=instructions,
                             addresses=dict(CPU_path=list(baseline[1]), writer=0x7DE5)))
    return dict(passed=True, original_disk_sha256=manifest['sha256'],
                producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                profiles=profiles, total_cases=sum(profile['scenarios'] for profile in profiles),
                reads_of_parameter_in_record=0, one_original_write_per_case=True,
                entire_PC_path_final_registers_and_other_RAM_bytes_independent_of_value=True,
                prepared_object_list_and_spawn_operand=True, further_object_turns_executed=False,
                assembly_executed=False, native_execution=False)


def inspect_first_update():
    observations = {}
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    action_offset = next(entry['offset'] for entry in manifest['entries'] if entry['slot'] == 17)
    start = action_offset + 0xF211 - 0x6000
    assert disk[start:start + 6] == bytes.fromhex('7D DD BE 11 30 0B')

    def observe(cpu, memory, cls, seed, seed10, start_r, value):
        state, link = memory[0xA10A], memory[0xA10B]
        # Новый внешний вызов, никакие поля созданной записи и состояния потоков не меняются.
        put(memory, 0xBFFE, bytes((0xFF, 0x3F)))
        registers = cpu.registers
        registers[SP], registers[PC] = 0xBFFE, 0xF729
        memory.events.clear()
        memory.cpu = cpu
        entries = []
        threshold = branch = None
        try:
            for count in range(12000):
                pc = registers[PC]
                if pc == 0xF735 and registers[IXh] * 256 + registers[IXl] == 0xA100:
                    break
                if pc in (0xF138, 0x62C7, 0xF0F8, 0xE55C):
                    entries.append(pc)
                if pc == 0xF212:
                    assert threshold is None
                    assert memory[0xA10A] == 0x11
                    threshold = registers[A]
                if pc in (0xF217, 0xF222):
                    assert branch is None
                    branch = pc
                cpu.run()
            else:
                raise AssertionError((cls, value, hex(registers[PC])))
        finally:
            memory.cpu = None
        assert registers[SP] == 0xBFFE and memory.o7ffd == 16
        assert memory[FIELD] == value and entries[-1] == 0xE55C
        if state == 2 and link != 255:
            assert threshold == (21 if cls == 6 else 0)
            assert entries.index(0xF138) < entries.index(0x62C7)
            assert branch == (0xF217 if threshold < value else 0xF222)
            assert memory.events == [('read', 0xF212, value)]
        else:
            assert threshold is None and branch is None and not memory.events
        key = (cls, state, link, seed, seed10, start_r)
        observations.setdefault(key, []).append(dict(initial_11=value, stream0_low=threshold,
            next_PC=branch, instructions=count, final_StateCode=memory[0xA10A],
            effect_trace=entries, field_reads=len(memory.events), ending_T=registers[T]))

    constructor = inspect(after_finish=observe)
    assert len(observations) == 5
    results = []
    for (cls, state, link, seed, seed10, start_r), rows in observations.items():
        assert [row['initial_11'] for row in rows] == list(range(256))
        counts = Counter(row['next_PC'] for row in rows)
        expected = ({0xF217: 234, 0xF222: 22} if cls == 6 else {0xF217: 255, 0xF222: 1})
        assert counts == (expected if state == 2 and link != 255 else {None: 256})
        ranges = []
        for pc, total in counts.items():
            branch_rows = [row for row in rows if row['next_PC'] == pc]
            values = [row['initial_11'] for row in branch_rows]
            assert values == list(range(values[0], values[-1] + 1))
            summary = {k: v for k, v in branch_rows[0].items() if k != 'initial_11'}
            assert all({k: v for k, v in row.items() if k != 'initial_11'} == summary for row in branch_rows)
            ranges.append(dict(initial_11_min=values[0], initial_11_max=values[-1], count=total, **summary))
        results.append(dict(ClassCode=cls, StateCode=state, LinkedIndex=link, Stream0_seed=seed,
                            Stream10_seed=seed10, input_R=start_r, outcomes=ranges))
    origin = {key: constructor[key] for key in ('original_disk_sha256', 'producer_sha256', 'total_cases')}
    return dict(passed=True, constructor=origin, profiles=results, object_entry=0xF729,
                stop_at_next_record_before_examining_its_state=0xF735,
                original_field_writes_during_first_update=0,
                new_external_call_frame_prepared=True, object_fields_unchanged_before_update=True,
                whole_list_or_full_flight_executed=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    first_update = sys.argv[1:] == ['--first-update']
    assert first_update or len(sys.argv) == 1
    result = inspect_first_update() if first_update else inspect()
    name = 'FinishSpawnUfoFirstUpdateVerification' if first_update else 'FinishSpawnUfoParameterVerification'
    report = ROOT / 'Tools/Disasm/Reports' / (name + '.json')
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    total = result['constructor']['total_cases'] if first_update else result['total_cases']
    print(f"Проверены классы 6 и 7, {total} сценария")
