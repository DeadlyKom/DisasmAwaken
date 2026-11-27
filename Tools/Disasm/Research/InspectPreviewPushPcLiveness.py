"""Первое обращение к двум кодовым байтам после возможной записи IRQ.

Документация: ../../../Docs/PreviewFrame.md#первое-обращение-к-затронутым-кодовым-байтам
"""
from hashlib import sha256
import json
from pathlib import Path
from collections import Counter

from ProbePreviewPolygon import context, ROOT
from skoolkit.simulator import Simulator
from skoolkit.simutils import PC, SP, T, IFF


class FirstAccessMemory(list):
    def __init__(self, values):
        super().__init__(values)
        self.pending = {}
        self.ordinal = 0

    def observe(self, address, kind):
        # Поиск первого обращения, последующие обращения для той же гипотетической записи не учитываются.
        waiting = self.pending.pop(address, ())
        for record in waiting:
            record['first_access'] = dict(kind=kind, ordinal=self.ordinal,
                PC=self.cpu.registers[PC], base_T=self.cpu.registers[T])

    def __getitem__(self, address):
        if isinstance(address, slice):
            return [self[index] for index in range(*address.indices(len(self)))]
        self.observe(address, 'read')
        return super().__getitem__(address)

    def __setitem__(self, address, value):
        if isinstance(address, slice):
            addresses = list(range(*address.indices(len(self))))
            assert len(addresses) == len(value)
            for index, byte in zip(addresses, value):
                self[index] = byte
            return
        self.observe(address, 'write')
        super().__setitem__(address, value)


def inspect_periodic_data(timing, initialization, allowed, on_candidate=None, on_frame=None):
    """Первое обращение к рабочим байтам, наблюдатель сравнивается с обычным исполнением."""
    observations, cases, contexts = [], [], []
    for width, height, origin in ((128, 96, (0, 0)), (111, 71, (56, 64))):
        for selector, model_count in ((0, 7), (1, 4)):
            for model in range(model_count):
                base, reference, initial = context()
                base.recording = False
                memory = FirstAccessMemory(base)
                cpu = Simulator(memory)
                memory.cpu = cpu
                # Подготовка двух одинаковых контекстов, без изменения параметров между четырьмя кадрами.
                for values, machine in ((memory, cpu), (base, reference)):
                    values[0x40E0:0x4107] = initialization
                    machine.run(start=0x40E0, stop=0x4107)
                    values[0xE146] = model
                    values[0x7FFE:0x8000] = [255, 63]
                    machine.registers[:] = initial
                    r = machine.registers
                    r[0], r[6], r[7] = selector, height - 1, width - 1
                    r[4] = r[5] = 0
                    r[20], r[21] = (origin[0] - 16) & 255, (origin[1] - 8) & 255
                    machine.run(start=0xE13C, stop=0x3FFF)
                for ordinal, accumulator in enumerate((0, 1, 2, 255)):
                    target = next(case for case in timing['cases']
                        if case['window'] == [width, height] and case['selector'] == selector
                        and case['model'] == model and case['ordinal'] == ordinal)
                    groups = {group['frame_base_T']: group for group in target['first_IRQ_candidate_boundaries']
                              if group['overlaps']['allocated_D3D']}
                    assert len(groups) == sum(group['overlaps']['allocated_D3D']
                        for group in target['first_IRQ_candidate_boundaries'])
                    activated = set()
                    memory.ordinal = ordinal
                    for values, machine in ((memory, cpu), (base, reference)):
                        values[0x7FFE:0x8000] = [255, 63]
                        r = machine.registers
                        r[SP], r[PC], r[0], r[T], r[IFF] = 0x7FFE, 0xE07F, accumulator, 0, 1
                    if on_frame is not None:
                        on_frame(memory, cpu.registers.copy(), len(cases))
                    for steps in range(200000):
                        r = cpu.registers
                        if r[PC] == 0x3FFF:
                            break
                        assert r[PC] in allowed
                        if r[T] in groups:
                            group = groups[r[T]]
                            assert r[PC] == group['pc'] and r[SP] == group['SP']
                            activated.add(r[T])
                            context_index = len(contexts)
                            contexts.append(dict(case=len(cases), registers=r.copy(),
                                hardware_PC_addresses=group['hardware_PC_addresses'],
                                profile_count=len(group['profiles'])))
                            if on_candidate is not None:
                                on_candidate(memory, contexts[-1])
                            for byte_index, address in enumerate(group['hardware_PC_addresses']):
                                # Чтение значения наблюдателем не должно считаться обращением CPU.
                                old = list.__getitem__(memory, address)
                                record = dict(case=len(cases), context=context_index, ordinal=ordinal, address=address,
                                    candidate_T=r[T], candidate_PC=r[PC], original_byte=old,
                                    hypothetical_PC_byte=(r[PC] >> (8 * byte_index)) & 255,
                                    profile_count=len(group['profiles']), first_access=None)
                                observations.append(record)
                                memory.pending.setdefault(address, []).append(record)
                        cpu.run()
                    else:
                        raise AssertionError(('Не завершён кадр первого IRQ', width, selector, model, ordinal))
                    assert activated == set(groups)
                    assert steps == target['instructions'] and cpu.registers[T] == target['base_T']
                    # Проверка невмешательства наблюдателя по всему контексту CPU и всем 65536 байтам.
                    reference.run(start=0xE07F, stop=0x3FFF)
                    assert cpu.registers == reference.registers
                    memory.pending.clear()
                    assert list(memory) == list(base)
                    cases.append(dict(window=[width, height], selector=selector, model=model,
                        ordinal=ordinal, candidate_boundaries=len(groups), instructions=steps,
                        full_registers_and_64K_equal_to_unobserved_execution=True))
    counts = Counter()
    changed_counts = Counter()
    for row in observations:
        kind = row['first_access']['kind'] if row['first_access'] else 'no_access_before_frame_return'
        counts[kind] += row['profile_count']
        if row['original_byte'] != row['hypothetical_PC_byte']:
            changed_counts[kind] += row['profile_count']
    assert len(cases) == 88 and sum(counts.values()) == 8192
    return dict(passed=True, cases=cases, contexts=contexts, observations=observations,
        weighted_byte_observations=8192, profile_weighted_first_access_counts=dict(counts),
        changed_PC_byte_first_access_counts=dict(changed_counts),
        observer_read_controls_use_base_list_without_access_hook=True,
        full_registers_and_64K_equal_to_unobserved_execution=True,
        original_game_bytes_modified=False, hardware_PC_written=False,
        IRQ_delivered=False, ISR_executed=False,
        first_access_only_in_same_uninterrupted_frame=True,
        safety_after_actual_ISR_or_in_later_frames_proved=False,
        assembly_executed=False, native_execution=False)


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    timing_bytes = (reports / 'PreviewFrameStackTimingInspection.json').read_bytes()
    timing = json.loads(timing_bytes)
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert timing['passed'] and sha256(disk).hexdigest() == timing['original_disk_sha256']
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    assert sha256(flow_bytes).hexdigest() == timing['control_flow_sha256']
    assert timing['source_script_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewFrameStackTiming.py').read_bytes()).hexdigest()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entries = {row['slot']: row for row in manifest['entries']}
    flow = json.loads(flow_bytes)
    initialization = bytearray()
    allowed = set()
    for group in flow:
        for row in group['instructions']:
            selected = (group['name'] == 'D3D'
                        or group['name'] == 'Station' and 0x6364 <= row['address'] < 0x6396
                        or group['name'] == 'StationBoot' and 0x40E0 <= row['address'] < 0x4107)
            if not selected:
                continue
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            allowed.add(row['address'])
            if group['name'] == 'StationBoot':
                assert row['address'] == 0x40E0 + len(initialization)
                initialization.extend(raw)
    assert len(initialization) == 39
    targets = [case for case in timing['cases']
               if case['hypothetical_PUSH_PC_states'].get('D3D_code')]
    assert len(targets) == 8
    observations = []
    for width, height, origin in ((128, 96, (0, 0)), (111, 71, (56, 64))):
        base, _, initial = context()
        memory = FirstAccessMemory(base)
        cpu = Simulator(memory)
        memory.cpu = cpu
        memory[0x40E0:0x4107] = initialization
        cpu.run(start=0x40E0, stop=0x4107)
        memory[0xE146] = 4
        memory[0x7FFE:0x8000] = [255, 63]
        cpu.registers[:] = initial
        registers = cpu.registers
        registers[0], registers[6], registers[7] = 0, height - 1, width - 1
        registers[4] = registers[5] = 0
        registers[20], registers[21] = (origin[0] - 16) & 255, (origin[1] - 8) & 255
        cpu.run(start=0xE13C, stop=0x3FFF)
        for ordinal, accumulator in enumerate((0, 1, 2, 255)):
            target = next(case for case in targets if case['window'] == [width, height]
                          and case['ordinal'] == ordinal)
            event = target['first_hypothetical_overlap']['D3D_code']
            assert target['selector'] == 0 and target['model'] == 4
            memory.ordinal = ordinal
            memory[0x7FFE:0x8000] = [255, 63]
            registers[SP], registers[PC], registers[0] = 0x7FFE, 0xE07F, accumulator
            registers[T], registers[IFF] = 0, 1
            activated = False
            for steps in range(200000):
                pc = registers[PC]
                if pc == 0x3FFF:
                    break
                assert pc in allowed
                if not activated and registers[T] == event['base_T']:
                    assert pc == event['pc'] and registers[SP] == event['SP']
                    assert event['hardware_PC_addresses'] == [0xF054, 0xF055]
                    for address in event['hardware_PC_addresses']:
                        record = dict(window=[width, height], ordinal=ordinal, address=address,
                                      hypothetical_IRQ=event, first_access=None)
                        observations.append(record)
                        memory.pending.setdefault(address, []).append(record)
                    activated = True
                cpu.run()
            else:
                raise AssertionError(('Не завершён кадр', width, ordinal))
            assert activated and steps == target['instructions']
            assert registers[T] == target['base_T'] and registers[SP] == 0x8000
    assert len(observations) == 16
    for row in observations:
        access = row['first_access']
        assert access is not None and access['kind'] == 'read'
        assert access['ordinal'] == row['ordinal']
        assert access['PC'] == (0xF052 if row['address'] == 0xF054 else 0xF055)
        assert access['base_T'] - row['hypothetical_IRQ']['base_T'] == (
            3575 if row['address'] == 0xF054 else 3588)
    periodic = inspect_periodic_data(timing, initialization, allowed)
    report = dict(passed=True, source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  original_disk_sha256=sha256(disk).hexdigest(),
                  control_flow_sha256=sha256(flow_bytes).hexdigest(),
                  timing_report_sha256=sha256(timing_bytes).hexdigest(),
                  observations=observations, original_bytes_preserved=True,
                  first_periodic_IRQ_data_liveness=periodic,
                  IRQ_delivered=False, ISR_executed=False, physical_banking_modeled=False,
                  all_hypothetical_data_overlaps_checked=False,
                  assembly_executed=False, native_execution=False)
    (reports / 'PreviewPushPcLivenessInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return dict(passed=True, observations=len(observations),
                read_first=sum(bool(row['first_access']) and row['first_access']['kind'] == 'read'
                               for row in observations),
                first_periodic_IRQ_data_first_access=periodic['profile_weighted_first_access_counts'],
                no_following_access=sum(row['first_access'] is None for row in observations))


if __name__ == '__main__':
    print(json.dumps(inspect(), ensure_ascii=False))
