"""Числовой выбор класса в 7B78 до записи класса либо возврата."""
from collections import Counter
from itertools import product
import json

from CheckActionParameterActivation import flat_action
from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers
from ReferenceActionFoldedRandom import step


def main():
    original = flat_action()
    memory = original.copy()
    sim = Simulator(memory)
    seeds = {}
    for seed in range(65536):
        value = step(seed, 0)['word'] >> 8
        seeds.setdefault(value, seed)
        if len(seeds) == 256:
            break
    assert len(seeds) == 256
    outcomes = Counter()
    for maximum, high, inhibit in product(range(128), range(256), (0, 255)):
        seed = seeds[high]
        memory[0xEBEA:0xEBED] = [seed & 255, seed >> 8, 0]
        memory[0x9B71], memory[0x9B74], memory[0x9B77], memory[0x9B82] = maximum, 0, 255, inhibit
        memory[0xBFFC:0xC000] = [0x34, 0x12, 255, 63]
        adjustment = (original[0x9900 + maximum // 4] >> 4) & 7
        chosen = 0 if max(0, high - adjustment) < 10 else next(
            (code for threshold, code in ((67, 1), (80, 2), (90, 4), (94, 5), (99, 6), (107, 7), (112, 8))
             if high < threshold), None)
        accepted = chosen is not None and not (chosen == 8 and inhibit)
        sim.registers[:] = get_registers({'PC': 0x7B78, 'SP': 0xBFFC}, None, False)
        for _ in range(180):
            if sim.registers[PC] in (0x7BDB, 0x3FFF):
                break
            sim.run()
        r = sim.registers
        context = (maximum, high, inhibit, chosen)
        assert r[PC] == (0x7BDB if accepted else 0x3FFF) and r[SP] == (0xBFFC if accepted else 0xC000), context
        if accepted:
            assert r[3] == chosen, context
        else:
            assert r[4:6] == [0x12, 0x34], context
        outcomes[str(chosen) if accepted else 'rejected'] += 1
    assert set(outcomes) == {'0', '1', '2', '4', '5', '6', '7', '8', 'rejected'}
    report = dict(passed=True, total_cases=outcomes.total(), outcomes=dict(outcomes),
                  all_random_high_and_folded_maximum_values=True, unreachable_class_three=True,
                  threshold_scope='original_operands_before_BuildParameterTables',
                  generated_thresholds_tested=False,
                  stopped_before_model_selection=True, assembly_executed=False)
    payload = json.dumps(report, indent=2) + '\n'
    (ROOT / 'Tools/Disasm/Reports/ActionSpawnClassSelectionVerification.json').write_text(payload, encoding='utf-8')
    print(payload)


def inspect_class_domain_cfg():
    """Граница C на входе записи класса, все условные ветви разрешены независимо.

    Документация: ../../../Docs/ActionSpawnSchedule.md#диапазон-класса-независимо-от-порогов
    """
    import re
    from hashlib import sha256
    from pathlib import Path
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code = {row['address']: row for group in flow if group['name'] == 'Action'
            for row in group['instructions']}
    start, sink, limit = 0x7B8E, 0x7BDB, 0x7BDE
    rows = [row for pc, row in sorted(code.items()) if start <= pc < limit]
    for row in rows:
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
    assert len(rows) == 44 and code[start]['operation'] == 'LD C,#00'
    assert code[sink]['operation'] == 'LD (IX+#12),C'
    assignments = []
    # Разрешение обеих ветвей является переоценкой исполнения при любых байтах порогов.
    work, seen, stored, returned = [(start, None)], set(), set(), set()
    neutral = {'SUB H', 'XOR A', 'NEG', 'LD A,H', 'NOP', 'POP DE',
               'LD A,C', 'LD A,(#9B82)', 'OR A'}
    while work:
        pc, value = work.pop()
        if (pc, value) in seen:
            continue
        seen.add((pc, value))
        assert start <= pc < limit
        if pc == sink:
            assert value is not None
            stored.add(value)
            continue
        row = code[pc]
        operation = row['operation']
        next_pc = pc + len(bytes.fromhex(row['hex']))
        assignment = re.fullmatch(r'LD C,#([0-9A-F]{2})', operation)
        branch = re.fullmatch(r'JR (NZ|Z|NC|C),#([0-9A-F]{4})', operation)
        if assignment:
            value = int(assignment[1], 16)
            assignments.append((pc, value))
        elif operation == 'RET':
            returned.add((pc, value))
            continue
        elif branch:
            work.append((int(branch[2], 16), value))
        else:
            assert operation in neutral or re.fullmatch(r'CP #[0-9A-F]{2}', operation), operation
        work.append((next_pc, value))
    assert stored == set(range(9)) and len(seen) == 116
    assignments = sorted(set(assignments))
    assert [value for _, value in assignments] == list(range(9))
    # Уточнение зарегистрированных изменений по физическому владельцу ACTION, не по банку писателя Controls.
    mutations_bytes = (reports / 'ModifiedCode.json').read_bytes()
    mutations = json.loads(mutations_bytes)
    writers = [row for row in mutations if row.get('target_region') == 'Action'
               and set(range(row['target'], row['target'] + row['size'])).intersection(range(start, limit))]
    assert len(writers) == 9
    assert {row['target'] for row in writers} == {0x7B97 + 6 * index for index in range(9)}
    assert all(row['size'] == 1 and row['target_bank'] == 5
               and code[row['target'] - 1]['operation'].startswith('CP #') for row in writers)
    # Поиск прямых входов в середину блока в модулях действующего полётного окружения.
    flight_regions = {'ActionBoot', 'Action', 'Controls', 'ThreeD', 'Voxel'}
    external, other_contexts = [], []
    for group in flow:
        for row in group['instructions']:
            match = re.fullmatch(r'(?:CALL|JP|JR|DJNZ) (?:(?:NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', row['operation'])
            if not match or not start <= int(match[1], 16) < limit:
                continue
            if group['name'] == 'Action' and start <= row['address'] < limit:
                continue
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            record = dict(region=group['name'], PC=row['address'], operation=row['operation'])
            (external if group['name'] in flight_regions else other_contexts).append(record)
    assert not external
    previous = (reports / 'ActionSpawnClassSelectionVerification.json').read_bytes()
    result = dict(passed=True, method='finite_C_domain_with_nondeterministic_flag_branches',
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        modified_code_sha256=sha256(mutations_bytes).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        entry=start, class_store=sink, original_instruction_positions_checked=len(rows),
        abstract_states=len(seen), C_assignments=[dict(PC=pc, value=value) for pc, value in assignments],
        class_store_C_overapproximation=sorted(stored), maximum_class=8,
        return_exit_overapproximation=[dict(PC=pc, C=value) for pc, value in sorted(returned)],
        branch_flags_independent=True, flag_feasibility_not_enforced=True,
        all_nine_CP_operand_values_permitted=True,
        registered_CP_operand_writers=[dict(region=row['region'], PC=row['writer'],
            target=row['target'], target_bank=row['target_bank']) for row in writers],
        direct_external_entries_in_flight_regions=external,
        same_numeric_targets_in_other_loaded_contexts=other_contexts,
        original_external_edge_instruction_positions_checked=len(external) + len(other_contexts),
        fixed_physical_bank=5, requires_entry_through_C_initialization=True,
        requires_other_instruction_bytes_intact=True,
        unregistered_writes_indirect_entries_and_interrupts_not_excluded=True,
        forced_class9_selection_entry_bypasses_this_prefix=True,
        native_reachability_of_each_abstract_path_proved=False,
        global_ModelOffset_evenness_proved=False, code_executed=False,
        previous_numeric_report_sha256=sha256(previous).hexdigest(),
        previous_numeric_report_preserved=True, assembly_executed=False, native_execution=False)
    (reports / 'ActionSpawnClassDomainInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    assert (reports / 'ActionSpawnClassSelectionVerification.json').read_bytes() == previous
    print(json.dumps(dict(passed=True, instructions=len(rows), states=len(seen), classes=sorted(stored))))
    return result


def check_model_choice_domain():
    """Выбор физической пары для границы классов 0..8 и всех начальных R.

    Документация: ../../../Docs/ActionObjectStreamStorage.md#диапазон-выбора-модели-после-ограничения-класса
    """
    from hashlib import sha256
    from pathlib import Path
    from CheckMusicGateTicks import Memory
    from ReferenceControlsPointRespawn import refresh
    domain = inspect_class_domain_cfg()
    assert domain['class_store_C_overapproximation'] == list(range(9))
    reports = ROOT / 'Tools/Disasm/Reports'
    domain_bytes = (reports / 'ActionSpawnClassDomainInspection.json').read_bytes()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    action = (ROOT / 'Tools/Disasm/Extracted/Active/17_ACTION.C.bin').read_bytes()
    start = entries[17]['offset']
    assert action == disk[start:start + len(action)]
    flat = flat_action()
    # Сверка физического блока указателей и семи общих блоков пар после исходного переноса.
    assert bytes(flat[0x7AC6:0x7B48]) == action[0x7AC6 - 0x6000 + 0x23D:0x7B48 - 0x6000 + 0x23D]
    pointers = [flat[0x7AC6 + 2 * code] + 256 * flat[0x7AC7 + 2 * code] for code in range(9)]
    assert len(set(pointers)) == 7
    assert all(0x7AD8 <= pointer <= 0x7B38 for pointer in pointers)
    flow = json.loads((reports / 'ControlFlow.json').read_bytes())
    rows = [row for group in flow if group['name'] == 'Action' for row in group['instructions']
            if 0x7BDB <= row['address'] < 0x7BFE]
    for row in rows:
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        assert bytes(flat[row['address']:row['address'] + len(raw)]) == raw
        assert not row['operation'].startswith(('IN ', 'OUT '))
    assert next(row for row in rows if row['address'] == 0x7BEA)['operation'] == 'LD A,R'
    # Подсчёт M1 до самой выборки R и всего ограниченного участка по исходным префиксам.
    m1_to_sample = sum(1 + (bytes.fromhex(row['hex'])[0] in (0xCB, 0xDD, 0xED, 0xFD))
                       for row in rows if row['address'] <= 0x7BEA)
    total_m1 = sum(1 + (bytes.fromhex(row['hex'])[0] in (0xCB, 0xDD, 0xED, 0xFD)) for row in rows)
    assert m1_to_sample == 13
    memory = Memory(flat.copy())
    cpu = Simulator(memory)
    counts, pairs, models = Counter(), {}, set()
    record = 0xA100
    for code in range(9):
        for initial_r in range(256):
            memory.recording = False
            memory[record + 6], memory[record + 15], memory[record + 18] = 0xEE, 0xEE, 0xEE
            initial = get_registers({'PC': 0x7BDB, 'SP': 0xBFFE, 'IX': record,
                'HL': 0x1357, 'DE': 0x2468, 'BC': 0xA500 | code, 'AF': 0x5A93,
                '^HL': 0xABCD, '^DE': 0xBCDE, '^BC': 0xCDEF, '^AF': 0xDEF0}, None, False)
            initial[15] = initial_r
            cpu.registers[:] = initial
            sample = refresh(initial_r, m1_to_sample)
            variant = sample & 7
            address = pointers[code] + 2 * variant
            model, parameter = flat[address:address + 2]
            assert model % 4 == 0
            memory.writes = []
            memory.recording = True
            observed_pair = None
            for steps in range(32):
                pc = cpu.registers[PC]
                if pc == 0x7BFE:
                    break
                if pc == 0x7BE6:
                    assert cpu.registers[6] * 256 + cpu.registers[7] == 0x7AC6 + 2 * code
                if pc == 0x7BEA:
                    assert cpu.registers[6] * 256 + cpu.registers[7] == pointers[code]
                if pc == 0x7BF5:
                    observed_pair = cpu.registers[6] * 256 + cpu.registers[7]
                    assert observed_pair == address
                cpu.run()
                if pc == 0x7BEA:
                    assert cpu.registers[0] == sample
            else:
                raise AssertionError(('не достигнута граница выбора', code, initial_r))
            memory.recording = False
            assert memory[record + 18] == code
            assert memory[record + 6] == model and memory[record + 15] == parameter
            assert memory.writes == [(record + 18, code), (record + 6, model), (record + 15, parameter)]
            assert cpu.registers[SP] == initial[SP]
            assert cpu.registers[15] == refresh(initial_r, total_m1)
            assert steps == len(rows)
            assert observed_pair is not None
            counts[code, variant] += 1
            pairs[code, variant] = dict(ClassCode=code, variant=variant, pair_address=address,
                                       ModelOffset=model, Phase2OrTarget=parameter)
            models.add(model)
    assert len(pairs) == 72 and set(counts.values()) == {32} and counts.total() == 2304
    # Объединение общих физических пар классов 0/5 и 6/7 без дублирования данных.
    physical_pairs = {}
    for key, row in sorted(pairs.items()):
        address = row['pair_address']
        physical = physical_pairs.setdefault(address, dict(pair_address=address,
            ModelOffset=row['ModelOffset'], Phase2OrTarget=row['Phase2OrTarget'],
            class_variants=[], occurrences=0))
        assert physical['ModelOffset'] == row['ModelOffset']
        assert physical['Phase2OrTarget'] == row['Phase2OrTarget']
        physical['class_variants'].append(dict(ClassCode=key[0], variant=key[1]))
        physical['occurrences'] += counts[key]
    assert len(physical_pairs) == 56
    assert Counter(row['occurrences'] for row in physical_pairs.values()) == {32: 40, 64: 16}
    result = dict(passed=True, method='original_model_selector_after_proved_class_prefix',
        original_disk_sha256=manifest['sha256'], original_ACTION_bytes_checked=len(action),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        class_domain_report_sha256=sha256(domain_bytes).hexdigest(),
        original_instruction_positions_checked=len(rows), model_table_bytes_checked=130,
        M1_through_R_sample=m1_to_sample, total_M1=total_m1,
        total_cases=counts.total(), classes=list(range(9)), initial_R_values=256,
        physical_blocks=sorted(set(pointers)), class_to_block=pointers,
        logical_class_variant_choices=[dict(**pairs[key], occurrences=counts[key]) for key in sorted(pairs)],
        physical_pairs=[physical_pairs[address] for address in sorted(physical_pairs)],
        ModelOffset_values=sorted(models), all_ModelOffset_values_divisible_by_four=True,
        exact_three_record_write_sequence=True, complete_model_selector_executed=True,
        actual_pointer_table_pair_and_variant_addresses_checked=True, actual_R_sample_checked=True,
        stopped_at_PC=0x7BFE, complete_spawn_or_external_return_executed=False,
        all_input_classes_conditioned_on_intact_prefix=True,
        original_pointer_and_pair_data_required=True,
        later_ModelOffset_writers_not_exhausted=True, global_ModelOffset_evenness_proved=False,
        assembly_executed=False, IRQ_executed=False, native_execution=False)
    (reports / 'ActionSpawnModelChoiceDomainVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, cases=counts.total(), logical_choices=len(pairs),
                         physical_pairs=len(physical_pairs),
                         model_values=len(models), all_divisible_by_four=True)))
    return result


def check_model_domain_copy_bounds():
    """Ближний выбор и копировщик для домена исходного выбора модели.

    Документация: ../../../Docs/ActionObjectStreamStorage.md#копирование-моделей-из-ограниченного-домена
    """
    from hashlib import sha256
    from pathlib import Path
    from CheckActionParameterActivation import RecordedBanks
    from CheckActionObjectCopy import packet
    from CheckScreenUpdate import PortTrace
    model_domain = check_model_choice_domain()
    reports = ROOT / 'Tools/Disasm/Reports'
    model_report = (reports / 'ActionSpawnModelChoiceDomainVerification.json').read_bytes()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    objects = (ROOT / 'Tools/Disasm/Extracted/Active/24_OBJECT3D.C.bin').read_bytes()
    start = entries[24]['offset']
    assert objects == disk[start:start + len(objects)]
    flat = flat_action()
    initial_indices = model_domain['ModelOffset_values']
    code = {row['address']: row for group in json.loads((reports / 'ControlFlow.json').read_bytes())
            if group['name'] == 'Action' for row in group['instructions']}
    checked = set()

    def verify_code(pc):
        if pc in checked:
            return
        row = code[pc]
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        assert bytes(flat[pc:pc + len(raw)]) == raw
        checked.add(pc)

    # Проверка всех байтов глубины исходным выборщиком, без подстановки его результата.
    near_memory = flat.copy()
    near_cpu = Simulator(near_memory)
    accepted = rejected = 0
    indices = set()
    for index in initial_indices:
        for depth in range(256):
            near_memory[0x9B8E] = index
            near_cpu.registers[:] = get_registers({'PC': 0xE1A0, 'DE': depth << 8}, None, False)
            for steps in range(12):
                pc = near_cpu.registers[PC]
                if pc in (0xE0E2, 0xE1B2):
                    break
                verify_code(pc)
                near_cpu.run()
            else:
                raise AssertionError(('не завершён ближний выбор', index, depth))
            if depth >= 128:
                assert pc == 0xE0E2 and near_memory[0x9B8E] == index
                rejected += 1
            else:
                expected = index + 2 if depth < 31 else index
                assert pc == 0xE1B2 and near_memory[0x9B8E] == expected
                assert expected % 2 == 0
                indices.add(near_memory[0x9B8E])
                accepted += 1
    assert len(indices) == 56 and accepted == rejected == 3584
    marker_lows = {flat[0x7799 + 2 * seed] + 256 * flat[0x779A + 2 * seed] + 8 for seed in range(16)}

    class CopyMemory(RecordedBanks):
        def __getitem__(self, address):
            if self.recording:
                assert isinstance(address, int), 'Неподдержанный срез внутри CPU'
                if address in marker_lows:
                    self.marker_reads[address] += 1
                if address >= 0xC000 and self.o7ffd & 7 == 4:
                    self.object_reads.add(address)
            return super().__getitem__(address)

    banks = [bytearray([0xA0 + page] * 0x4000) for page in range(8)]
    banks[5], banks[2], banks[0] = (bytearray(flat[0x4000:0x8000]),
                                  bytearray(flat[0x8000:0xC000]), bytearray(flat[0xC000:]))
    banks[4][:len(objects)] = objects
    baseline = [bytearray(bank) for bank in banks]
    memory = CopyMemory(banks=banks, out7ffd=0x10)
    memory.marker_reads, memory.object_reads, memory.writes = Counter(), set(), []
    # Проверка наблюдателя реальной инструкцией чтения в фиксированной памяти и банке OBJECT3D.
    control_row = next(row for row in code.values() if row['address'] < 0xC000
                       and row['hex'] == '7e' and flat[row['address']] == 0x7E)
    verify_code(control_row['address'])
    control_cpu = Simulator(memory)
    for address in sorted(marker_lows):
        control_cpu.registers[:] = get_registers({'PC': control_row['address'], 'HL': address}, None, False)
        memory.recording = True
        control_cpu.run()
        memory.recording = False
        assert control_cpu.registers[0] == flat[address]
    assert memory.marker_reads == Counter({address: 1 for address in marker_lows})
    memory.out7ffd(0x14)
    source_controls = (0xC000, 0xC000 + len(objects) - 1)
    for address in source_controls:
        control_cpu.registers[:] = get_registers({'PC': control_row['address'], 'HL': address}, None, False)
        memory.recording = True
        control_cpu.run()
        memory.recording = False
        assert control_cpu.registers[0] == objects[address - 0xC000]
    assert memory.object_reads == set(source_controls)
    memory.out7ffd(0x10)
    selector_calls = [row for pc, row in code.items() if 0xAAE2 <= pc < 0xAB1B
                      and row['operation'] == 'CALL #AB1B']
    final_selector_return = max(row['address'] + len(bytes.fromhex(row['hex'])) for row in selector_calls)
    buffer, stack = 0x9F1C, 0xBFFE
    profiles = []
    for index in sorted(indices):
        memory.recording = False
        for page in range(8):
            memory.banks[page][:] = baseline[page]
        memory.out7ffd(0x10)
        memory[0x9B8E] = index
        before = [bytearray(bank) for bank in memory.banks]
        pointer = flat[0x9E00 + index] + 256 * flat[0x9E01 + index]
        assert 0xC000 <= pointer < 0xC000 + len(objects)
        raw, fixed, variable_lengths = packet(objects, pointer - 0xC000)
        assert pointer + len(raw) <= 0xC000 + len(objects)
        cpu = Simulator(memory, {'PC': 0xD5C9, 'SP': stack, 'IX': 0x1357, 'IY': 0x5C3A,
                                 'BC': 0x369C}, config={'fast_ldir': False, 'fast_djnz': False})
        ports = PortTrace(cpu)
        cpu.set_tracer(ports)
        memory.marker_reads, memory.object_reads, memory.writes = Counter(), set(), []
        # Настоящий префикс загружает L из ModelByteOffset и вызывает CopyObjectData.
        for steps in range(20000):
            pc = cpu.registers[PC]
            if pc == 0xD5D0:
                break
            verify_code(pc)
            memory.recording = True
            cpu.run()
            memory.recording = False
        else:
            raise AssertionError(('нет возврата копировщика', index))
        assert cpu.registers[SP] == stack and memory.o7ffd == 0x10
        assert ports.writes == [(0x7FFD, 0x14), (0x7FFD, 0x10)]
        assert memory.object_reads == set(range(pointer, pointer + len(raw)))
        assert not memory.marker_reads
        # Проверка всех записей RAM, включая временные записи до восстановления стековой рамки.
        allowed_writes = set(range(buffer, buffer + len(raw))) | set(range(stack - 6, stack))
        assert all(bank == 2 and offset + 0x8000 in allowed_writes
                   for bank, offset, _ in memory.writes)
        buffer_writes = [(offset + 0x8000, value) for bank, offset, value in memory.writes
                         if bank == 2 and buffer <= offset + 0x8000 < buffer + len(raw)]
        assert buffer_writes == list(enumerate(raw, buffer))
        expected_bc = 0xFFFF if variable_lengths else (0x369C - 4 - 4 * fixed) & 65535
        assert cpu.registers[2] * 256 + cpu.registers[3] == expected_bc
        expected = [bytearray(bank) for bank in before]
        expected[2][buffer - 0x8000:buffer - 0x8000 + len(raw)] = raw
        # Сверка оставшихся в RAM трёх слов реальных рамок CALL и PUSH BC.
        expected[2][stack - 6 - 0x8000:stack - 0x8000] = bytes((
            expected_bc & 255, expected_bc >> 8, final_selector_return & 255,
            final_selector_return >> 8, 0xD0, 0xD5))
        assert memory.banks == expected
        profiles.append(dict(ModelByteOffset=index, source_pointer=pointer, bytes=len(raw),
            destination_start=buffer, destination_end=buffer + len(raw) - 1,
            fixed_records=fixed, variable_records=len(variable_lengths), CPU_steps=steps,
            final_BC=expected_bc, object_source_read_addresses=len(memory.object_reads), marker_low_reads=0))
    maximum = max(row['bytes'] for row in profiles)
    assert maximum <= 238 and all(row['destination_end'] < 0xA100 for row in profiles)
    result = dict(passed=True, method='bounded_model_domain_near_selection_and_original_banked_copy',
        original_disk_sha256=manifest['sha256'], original_OBJECT3D_bytes_checked=len(objects),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        model_domain_report_sha256=sha256(model_report).hexdigest(),
        original_instruction_positions_checked=len(checked), initial_model_indices=initial_indices,
        depth_profiles=accepted + rejected, accepted_depth_profiles=accepted, rejected_depth_profiles=rejected,
        copy_indices=sorted(indices), copy_cases=len(profiles), profiles=profiles,
        maximum_copy_bytes=maximum, copies_stay_before_first_record=True,
        marker_low_addresses=sorted(marker_lows), marker_low_reads=0,
        observer_control_PC=control_row['address'], marker_read_controls=len(marker_lows),
        bank4_source_read_controls=list(source_controls), final_BC_compared_to_format_count=True,
        all_object_source_reads_inside_original_logical_file=True,
        exact_eight_banks_including_stack_words_compared=True,
        all_RAM_writes_confined_to_buffer_and_six_stack_bytes=True,
        exact_buffer_write_sequence_compared=True,
        temporary_stack_bytes=6, outer_copy_return_word=0xD5D0,
        inner_selector_return_word=final_selector_return,
        original_CALL_copy_and_both_bank_switches_executed=True,
        return_PC=0xD5D0, restored_SP=stack, final_page=0x10,
        ModelByteOffset_prepared_from_proved_domain=True,
        render_queue_and_continuous_spawn_to_copy_not_executed=True,
        pointer_table_and_shape_data_required_original=True,
        other_ModelOffset_sources_and_data_corruption_not_excluded=True,
        global_ModelOffset_evenness_or_marker_unused_proved=False,
        assembly_executed=False, IRQ_executed=False, native_execution=False)
    (reports / 'ActionSpawnModelDomainCopyVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, depth_cases=accepted + rejected, copies=len(profiles),
                         maximum_bytes=maximum, marker_low_reads=0)))
    return result


if __name__ == '__main__':
    main()
