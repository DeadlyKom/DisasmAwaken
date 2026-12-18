"""Развилки 794B и 79A8 до поиска свободной объектной записи.

Документация: ../../../Docs/ActionObjectStreamStorage.md#источники-индексов-моделей
"""
from collections import Counter
from itertools import product
import json

from CheckActionParameterActivation import flat_action
from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers
from ReferenceActionFoldedRandom import step
from ReferenceControlsPointRespawn import refresh


def check_station_distance():
    """Проверка трёх координат станции до входа в любой из генераторов."""
    from hashlib import sha256
    from CheckMusicGateTicks import Memory
    from skoolkit.simutils import R

    reports = ROOT / 'Tools/Disasm/Reports'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    action = next(row for row in manifest['entries'] if row['slot'] == 17)
    flow = json.loads((reports / 'ControlFlow.json').read_bytes())
    instructions = next(row['instructions'] for row in flow if row['name'] == 'Action')
    entry, template_entry, random_entry = 0x794B, 0x7859, 0x7995
    addresses = (0x9B79, 0x9B7C, 0x9B7F)
    operand = 0x799C
    memory = Memory(flat_action())
    rows = [row for row in instructions if entry <= row['address'] < random_entry]
    for row in rows:
        raw = bytes.fromhex(row['hex'])
        offset = action['offset'] + row['offset']
        address = row['address']
        assert row['slot'] == 17 and bytes(memory[address:address + len(raw)]) == raw == disk[offset:offset + len(raw)]

    cpu = Simulator(memory)
    registers = get_registers({'PC': entry, 'SP': 0xBFFE, 'IX': 0xA140, 'IY': 0xA180}, None, False)
    outcomes = Counter()
    boundaries = (0, 111, 112, 256, 0x7FFF, 0x8000, 0xFF00, 0xFF90, 0xFF91)

    def check(words, case):
        memory.recording = False
        for address, word in zip(addresses, words):
            memory[address:address + 2] = [word & 255, word >> 8]
        saved = (case * 109 + 73) & 65535
        cpu.registers[:] = registers
        cpu.registers[6], cpu.registers[7] = saved >> 8, saved & 255
        cpu.registers[R] = case & 255
        memory.writes = []
        memory.recording = True
        for steps in range(52):
            if cpu.registers[PC] in (template_entry, random_entry):
                break
            cpu.run()
        else:
            raise AssertionError((words, cpu.registers[PC]))
        memory.recording = False
        signed = tuple(word - 65536 if word & 0x8000 else word for word in words)
        magnitudes = tuple(map(abs, signed))
        near = max(magnitudes) < 112
        assert cpu.registers[PC] == (template_entry if near else random_entry), words
        assert cpu.registers[SP] == registers[SP]
        assert memory.writes == [(operand, saved & 255), (operand + 1, saved >> 8)]
        expected = 20 + 7 * sum(value < 0 for value in signed)
        if max(magnitudes) < 256:
            for magnitude in reversed(magnitudes):
                expected += 3
                if magnitude >= 112:
                    break
        expected += near
        assert steps == expected and cpu.registers[R] == ((case & 128) | ((case + expected) & 127)), words
        outcomes['template' if near else 'random'] += 1

    case = 0
    for axis, word in product(range(3), range(65536)):
        words = [111, 0xFF91, 111]
        words[axis] = word
        check(words, case)
        case += 1
    for words in product(boundaries, repeat=3):
        check(words, case)
        case += 1
    assert outcomes['template'] == 3 * 223 + 27
    report = dict(passed=True, original_disk_sha256=manifest['sha256'], cases=case, outcomes=dict(outcomes),
        original_instruction_sites_checked=len(rows), phase_entry=entry, stops=[template_entry, random_entry],
        coordinate_addresses=addresses, each_signed_word_varied_over_65536_values=True,
        joint_boundary_word_values=boundaries, exact_gate_original_word_store_SP_R_and_M1=True,
        full_joint_domain_executed=False, generation_entered=False, assembly_executed=False, native_execution=False)
    (reports / 'ActionSpawnStationDistanceVerification.json').write_text(
        json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))
    return report


def inspect_model_index_parity():
    """Конечная область свёртки HL при двух штатных прибавках модели."""
    from hashlib import sha256
    from CheckMusicGateTicks import Memory
    reports=ROOT/'Tools/Disasm/Reports'
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    flat=flat_action()
    code=[row for region in json.loads((reports/'ControlFlow.json').read_bytes())
          if region['name']=='Action' for row in region['instructions']
          if 0x79D7<=row['address']<0x79E3]
    assert [row['operation'] for row in code]==['LD A,L','XOR H','AND #1C','OR #40',
                                               'ADD A,#00','LD (IX+#06),A','LD L,A']
    for row in code:
        raw=bytes.fromhex(row['hex']);start=entries[row['slot']]['offset']+row['offset']
        assert bytes(flat[row['address']:row['address']+len(raw)])==raw==disk[start:start+len(raw)]
    memory=Memory(flat.copy());sim=Simulator(memory);outcomes=Counter();cases=0
    for bias,fold in product((0,0x20),range(256)):
        # Любой HL даёт один байтовый XOR, для каждого результата подготовлен представитель.
        high=(fold*73+17)&255;low=fold^high
        memory.recording=False;memory[0x79DE]=bias
        sim.registers[:]=get_registers({'PC':0x79D7,'SP':0xBFFE,'IX':0xA100,
            'HL':high*256+low,'AF':fold*256+(fold^255),'DE':0x2468,'BC':0x369C},None,False)
        memory.writes=[];memory.recording=True
        for _ in range(7):sim.run()
        memory.recording=False
        expected=((fold&0x1C)|0x40)+bias
        assert sim.registers[PC]==0x79E3 and memory.writes==[(0xA106,expected)]
        assert sim.registers[7]==expected and sim.registers[6]==high
        outcomes[expected]+=1;cases+=1
    assert set(outcomes)==set(range(0x40,0x80,4)) and all(count==32 for count in outcomes.values())
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],cpu_profiles=cases,
        original_instruction_sites_checked=len(code),fold_domain=dict(minimum=0,maximum=255,count=256),bias_values=[0,0x20],
        ModelOffset_values=sorted(outcomes),each_value_profile_count=32,
        full_HL_word_domain_reduced_by_byte_XOR=True,all_65536_HL_values_CPU_executed=False,
        random_generator_or_bias_producer_executed=False,index_3D_produced=False,
        writes_outside_ModelOffset=False,assembly_executed=False,native_execution=False)
    (reports/'ActionSpawnAlternateModelParityVerification.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('512 профилей свёртки HL и прибавки, ModelOffset равен #40..#7C с шагом 4, индекс #3D не возникает.')
    return report


def inspect_model_bias_composition():
    """Писатель прибавки, поиск записи и генератор исполняются одним CPU до ModelOffset."""
    from hashlib import sha256
    from CheckMusicGateTicks import Memory
    reports = ROOT/'Tools/Disasm/Reports'
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {r['slot']:r for r in manifest['entries']}
    code = {r['address']:r for region in json.loads((reports/'ControlFlow.json').read_bytes())
            if region['name'] == 'Action' for r in region['instructions']}
    modified = json.loads((reports/'ModifiedCode.json').read_bytes())
    writers = [r for r in modified if r.get('target_region') == 'Action'
               and r['target'] <= 0x79DE < r['target']+r['size']]
    assert len(writers) == 1 and writers[0]['writer'] == 0x79C0
    flat = flat_action()
    memory = Memory(flat.copy())
    cpu = Simulator(memory)
    checked = set()
    outcomes = Counter()
    bias_counts = Counter()
    cases = 0
    for counter, refresh_seed, old_bias in product((0,127,128,255),range(256),(0,32,0xA5)):
        # Неотрицательный вход сохраняет старую прибавку, для него задаётся штатный исходный домен.
        if counter < 128 and old_bias == 0xA5:
            continue
        memory.recording = False
        memory[0x79DE],memory[0x7A6A],memory[0x7B61] = old_bias,0xCC,0xAA
        memory[0xA100:0xA140] = [0]*64
        memory[0xA101] = 0x80
        memory[0xA140:0xA142] = [0x80,0x80]
        seed = (refresh_seed*257+counter*73+old_bias*29)&65535
        fold = refresh_seed^counter^old_bias
        memory[0xEBFC:0xEBFF] = [seed&255,seed>>8,fold]
        cpu.registers[:] = get_registers({'PC':0x79A8,'SP':0xBFFE,'AF':counter*256+0xA5,
            'DE':0x1237,'HL':0x1357,'IX':0xA500,'IY':0x5C3A},None,False)
        cpu.registers[15] = refresh_seed
        memory.writes = []
        memory.recording = True
        sampled_bit = None
        random_input = None
        for count in range(300):
            r = cpu.registers
            pc = r[PC]
            if pc == 0x79E3:
                break
            row = code[pc]
            raw = bytes.fromhex(row['hex'])
            # Проверка происхождения каждой посещённой инструкции по физическим байтам TRD.
            if pc not in checked:
                start = entries[row['slot']]['offset']+row['offset']
                assert bytes(flat[pc:pc+len(raw)]) == raw == disk[start:start+len(raw)]
                checked.add(pc)
            if pc != 0x79DD:
                assert bytes(memory[pc:pc+len(raw)]) == raw
            if pc == 0x79B7:
                sampled_bit = refresh(r[15],2)&1
            if pc == 0xEB9C:
                random_input = (memory[0xEBFC]+256*memory[0xEBFD],memory[0xEBFE])
            cpu.run()
        else:
            raise AssertionError(('Не достигнута граница записи модели',counter,refresh_seed,old_bias,r[PC]))
        memory.recording = False
        assert random_input == (seed,fold)
        random_result = step(*random_input)
        assert memory[0xEBFC:0xEBFF] == [random_result['word']&255,random_result['word']>>8,random_result['fold']]
        bias = 32*sampled_bit if counter >= 128 else old_bias
        expected = (((random_result['word']&255)^(random_result['word']>>8))&0x1C | 0x40)+bias
        assert memory[0x79DE] == bias and memory[0xA106] == expected and r[7] == expected
        assert r[SP] == 0xBFFE and r[8]*256+r[9] == 0xA100
        bias_writes = [(a,v) for a,v in memory.writes if a == 0x79DE]
        assert bias_writes == ([(0x79DE,bias)] if counter >= 128 else [])
        assert [(a,v) for a,v in memory.writes if a == 0xA106] == [(0xA106,expected)]
        assert expected & 3 == 0
        outcomes[expected] += 1
        bias_counts[bias] += 1
        cases += 1
    assert set(outcomes) == set(range(0x40,0x80,4)) and set(bias_counts) == {0,32}
    report = dict(passed=True,cases=cases,original_disk_sha256=manifest['sha256'],
        source_instruction_sites_checked=len(checked),registered_direct_bias_writers=writers,
        entry=0x79A8,stop=0x79E3,all_256_initial_R_values=True,
        counter_samples=[0,127,128,255],positive_entry_requires_old_bias_in=[0,32],
        negative_entry_also_overwrites_invalid_old_bias=0xA5,
        CPU_not_reset_between_bias_writer_search_random_and_model_store=True,
        real_record_search_and_stream7_executed=True,stream7_result_compared_with_independent_formula=True,
        ModelOffset_values=sorted(outcomes),value_counts=dict(outcomes),bias_counts=dict(bias_counts),
        limitations=['Свободная запись, состояние Stream7, входной счётчик и R подготовлены',
                    'Не перебраны все состояния генератора и все расположения свободной записи',
                    'Единственный писатель прибавки установлен только для реестра явной самомодификации',
                    'Произвольные косвенные писатели, IRQ и штатная достижимость входа не исключены'],
        assembly_executed=False,native_execution=False)
    (reports/'ActionSpawnAlternateBiasCompositionVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return report


def main():
    memory = flat_action()
    # Проверка исходного порога сохранённого слова, произвольный порог проверяется отдельно.
    assert memory[0x79A4]==0xF2
    memory[0xBFFE:0xC000] = [0xFF, 0x3F]
    sim = Simulator(memory)
    outcomes = Counter()
    targets = (0x3FFF, 0x7859, 0x79CC)

    def run(entry, registers, refresh_seed):
        memory[0x7B61], memory[0x79DE], memory[0x7A6A] = 0xAA, 0xBB, 0xCC
        sim.registers[:] = get_registers({'PC': entry, 'SP': 0xBFFE, **registers}, None, False)
        sim.registers[15] = refresh_seed
        sample = None
        for _ in range(130):
            pc = sim.registers[PC]
            if pc in targets:
                break
            if memory[pc:pc + 2] == [0xED, 0x5F]:
                sample = refresh(sim.registers[15], 2) & 1
            sim.run()
        return sim.registers[PC], sample

    def verify(target, sample, counter, changed):
        assert sim.registers[PC] == target
        assert sim.registers[SP] == (0xC000 if target == 0x3FFF else 0xBFFE)
        assert memory[0x7B61] == counter
        assert (memory[0x79DE], memory[0x7A6A]) == ((32 * sample, 6 * sample) if changed else (0xBB, 0xCC))
        assert (sample is not None) == changed
        outcomes[f'{target:04X}'] += 1

    for counter, low, seed in product(range(256), range(4), (0, 1, 127, 128)):
        target, sample = run(0x79A8, {'A': counter, 'DE': low}, seed)
        changed = counter >= 128
        verify(0x79CC, sample, 5 + low if changed else counter, changed)

    def vector(words):
        for axis, word in enumerate(words):
            address = 0x9B79 + axis * 3
            memory[address:address + 2] = (word & 65535).to_bytes(2, 'little')

    rng = [next((word, 0) for word in range(65536)
                if ((result := step(word, 0)['word']) >> 8 == result & 255) == equal)
           for equal in (False, True)]
    vector((0, 112, 0))
    for word in range(65536):
        equal = bool(word & 1)
        seed, fold = rng[equal]
        memory[0xEC02:0xEC05] = [seed & 255, seed >> 8, fold]
        _, sample = run(0x794B, {'HL': word}, word & 255)
        accepted = equal and 0x23F2 <= word <= 0x23FF
        verify(0x79CC if accepted else 0x3FFF, sample, 5 + (word & 3) if accepted else 0xAA, accepted)
        assert memory[0x799C:0x799E] == list(word.to_bytes(2, 'little'))
        result = step(seed, fold)
        assert memory[0xEC02:0xEC05] == list(result['word'].to_bytes(2, 'little')) + [result['fold']]

    for words in product((-32768, -256, -112, -111, 0, 111, 112, 256, 32767), repeat=3):
        vector(words)
        seed, fold = rng[False]
        memory[0xEC02:0xEC05] = [seed & 255, seed >> 8, fold]
        _, sample = run(0x794B, {'HL': 0x23F7}, 0)
        nearby = max(map(abs, words)) < 112
        verify(0x7859 if nearby else 0x3FFF, sample, 0xAA, False)
        if nearby:
            assert memory[0xEC02:0xEC05] == [seed & 255, seed >> 8, fold]

    report = dict(passed=True, total_cases=outcomes.total(), outcomes=dict(outcomes),
                  ends_before_record_search=True,saved_low_limit_profile='original_default_f2',assembly_executed=False)
    payload = json.dumps(report, indent=2) + '\n'
    (ROOT / 'Tools/Disasm/Reports/ActionSpawnAlternateGateVerification.json').write_text(payload, encoding='utf-8')
    print(payload)


def check_template_end_low_byte():
    """Чтения ограничителей при входе NextTemplate с исходными указателями.

    Документация: ../../../Docs/ActionSpawnPhysicalRows.md#младший-байт-ограничителя-шаблона
    """
    from hashlib import sha256
    from pathlib import Path
    from CheckMusicGateTicks import Memory
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    action = (ROOT / 'Tools/Disasm/Extracted/Active/17_ACTION.C.bin').read_bytes()
    start = entries[17]['offset']
    assert action == disk[start:start + len(action)]
    flat = flat_action()
    pointers = [flat[0x7799 + 2 * seed] + 256 * flat[0x779A + 2 * seed] for seed in range(16)]
    assert len(set(pointers)) == 16
    lows = {pointer + 8 for pointer in pointers}
    for pointer in pointers:
        assert flat[pointer:pointer + 6] == [0] * 6
        assert flat[pointer + 8:pointer + 10] == [255, 128]
    flow = json.loads((reports / 'ControlFlow.json').read_bytes())
    code = {row['address']: row for group in flow if group['name'] == 'Action'
            for row in group['instructions']}

    class ObservedMemory(Memory):
        def __getitem__(self, address):
            if getattr(self, 'recording', False):
                assert isinstance(address, int), 'Неподдержанный срез во время исполнения CPU'
                if address in lows:
                    self.low_reads[address] += 1
                if 0x7799 <= address < 0x7859:
                    self.template_reads[address] += 1
            return super().__getitem__(address)

    # Проверка наблюдения каждого младшего байта и регистрации записи прежнего значения.
    controls = []
    memory = ObservedMemory(flat.copy())
    memory.low_reads, memory.template_reads, memory.writes = Counter(), Counter(), []
    cpu = Simulator(memory, config={'fast_ldir': False, 'fast_djnz': False})
    for operation, opcode in (('read', 0x7E), ('write', 0x77)):
        row = next(row for row in code.values() if row['hex'] == f'{opcode:02x}'
                   and flat[row['address']] == opcode)
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        for address in sorted(lows):
            cpu.registers[:] = get_registers(
                {'PC': row['address'], 'HL': address, 'AF': 255 << 8}, None, False)
            memory.recording = True
            cpu.run()
            memory.recording = False
            assert memory[address] == 255
            if operation == 'read':
                assert cpu.registers[0] == 255
        controls.append(dict(operation=operation, PC=row['address'], addresses=len(lows)))
    assert memory.low_reads == Counter({address: 1 for address in lows})
    assert memory.writes == [(address, 255) for address in sorted(lows)]

    cases, checked = 0, set()
    baseline_profiles = []
    for seed, pointer in enumerate(pointers):
        for pool in ('free_first', 'no_slot'):
            expected_registers, expected_writes = None, None
            for low_value in range(256):
                memory = ObservedMemory(flat.copy())
                memory.low_reads, memory.template_reads, memory.writes = Counter(), Counter(), []
                # Подготовка исходного списка с единственным свободным первым слотом либо без места.
                for slot in range(25):
                    memory[0xA101 + 64 * slot] = 1
                if pool == 'free_first':
                    memory[0xA101] = 128
                memory[pointer + 8] = low_value
                memory[0xBFFE:0xC000] = [255, 63]
                cpu = Simulator(memory, {'PC': 0x78A1, 'SP': 0xBFFE, 'IX': pointer,
                    'HL': 0x1357, 'DE': 0x2468, 'BC': 0x369C, 'AF': 0xA55A,
                    '^HL': 0x1234, '^DE': 0x7FFF, '^BC': 0x8000, '^AF': 0xDEF0},
                    config={'fast_ldir': False, 'fast_djnz': False})
                # Исполнение неизменённого итератора после выбора реального указателя шаблона.
                for steps in range(1000):
                    pc = cpu.registers[PC]
                    if pc == 0x3FFF:
                        break
                    if pc not in checked:
                        row = code[pc]
                        raw = bytes.fromhex(row['hex'])
                        offset = entries[row['slot']]['offset'] + row['offset']
                        assert disk[offset:offset + len(raw)] == raw
                        assert not row['operation'].startswith(('IN ', 'OUT '))
                        checked.add(pc)
                    memory.recording = True
                    cpu.run()
                    memory.recording = False
                else:
                    raise AssertionError(('нет возврата', seed, pool, low_value))
                assert cpu.registers[SP] == 0xC000
                assert not memory.low_reads
                assert memory[pointer + 8] == low_value
                expected_reads = (Counter({address: 1 for address in (*range(pointer, pointer + 8), pointer + 9)})
                                  if pool == 'free_first' else Counter())
                assert memory.template_reads == expected_reads
                if expected_registers is None:
                    expected_registers = cpu.registers.copy()
                    expected_writes = memory.writes.copy()
                    baseline_profiles.append(dict(seed=seed, row=pointer, end_low=pointer + 8,
                        pool=pool, CPU_steps=steps, template_read_addresses=sorted(memory.template_reads)))
                else:
                    assert cpu.registers == expected_registers
                    assert memory.writes == expected_writes
                cases += 1
    assert cases == 8192
    result = dict(passed=True, method='original_NextTemplate_with_all_end_low_byte_values',
        total_cases=cases, profiles=baseline_profiles, original_disk_sha256=manifest['sha256'],
        original_ACTION_bytes_checked=len(action), original_instruction_positions_checked=len(checked),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_marker_low_bytes=[dict(address=address, value=255) for address in sorted(lows)],
        observer_controls=controls, same_value_write_control=True,
        all_16_original_template_pointers=True, all_256_low_values=True,
        CPU_low_byte_reads=0, low_byte_preserved=True, full_registers_including_R_T_compared=True,
        exact_memory_write_sequence_independent_of_low_byte=True,
        free_path_reads_eight_row_bytes_then_only_end_high=True,
        no_slot_path_reads_no_template_bytes=True, full_external_returns=True,
        input_IX_selected_directly=True, seed_builder_executed=False,
        one_alternative_coordinate_profile=True, all_template_call_inputs_exhausted=False,
        all_other_readers_excluded=False, global_low_byte_unused_proved=False,
        game_source_modified=False, assembly_executed=False, IRQ_executed=False, native_execution=False)
    (reports / 'SpawnTemplateEndLowByteVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, cases=cases, low_reads=0, code_positions=len(checked))))
    return result


def inspect_template_end_literal_refs():
    """Прямые адресные операнды на 16 младших байтов ограничителей.

    Документация: ../../../Docs/ActionSpawnPhysicalRows.md#прямые-адресные-обращения-к-ограничителям
    """
    import re
    from hashlib import sha256
    from pathlib import Path
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flat = flat_action()
    targets = {flat[0x7799 + 2 * seed] + 256 * flat[0x779A + 2 * seed] + 8 for seed in range(16)}
    assert len(targets) == 16 and all(flat[address] == 255 for address in targets)
    pointer_starts = targets | {address - 1 for address in targets}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    regions = {'ActionBoot', 'Action', 'Controls', 'ThreeD', 'Voxel'}
    counts, accesses, pointers, branches, fetches = {}, [], [], [], []

    def absolute_access(operation):
        match = re.fullmatch(r'LD (A|HL|DE|BC|SP|IX|IY),\(#([0-9A-F]{4})\)', operation)
        if match:
            register, address = match.groups()
            direction = 'read'
        else:
            match = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|HL|DE|BC|SP|IX|IY)', operation)
            if not match:
                return None
            address, register = match.groups()
            direction = 'write'
        address = int(address, 16)
        width = 1 if register == 'A' else 2
        touched = targets.intersection((address + delta) & 65535 for delta in range(width))
        return dict(direction=direction, address=address, width=width, touched=sorted(touched))

    # Проверка словного перекрытия и исключения отдельного соседнего байта и порта.
    assert absolute_access('LD HL,(#77C0)')['touched'] == [0x77C1]
    assert absolute_access('LD (#77C0),HL')['touched'] == [0x77C1]
    assert not absolute_access('LD A,(#77C0)')['touched']
    assert absolute_access('OUT (#77),A') is None
    # Сверка дисковых байтов всех инструкций до проверки их адресных операндов.
    for group in json.loads(flow_bytes):
        if group['name'] not in regions:
            continue
        counts[group['name']] = len(group['instructions'])
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            operation = row['operation']
            decoded = absolute_access(operation)
            common = dict(region=group['name'], PC=row['address'], operation=operation)
            if decoded is not None and decoded['touched']:
                accesses.append(dict(**common, **decoded))
            match = re.fullmatch(r'LD (HL|DE|BC|SP|IX|IY),#([0-9A-F]{4})', operation)
            if match and int(match[2], 16) in pointer_starts:
                pointers.append(common)
            match = re.fullmatch(r'(?:CALL|JP|JR|DJNZ) (?:(?:NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', operation)
            if match and int(match[1], 16) in targets:
                branches.append(common)
            touched = targets.intersection((row['address'] + delta) & 65535 for delta in range(len(raw)))
            if touched:
                fetches.append(dict(**common, touched=sorted(touched)))
    assert set(counts) == regions and sum(counts.values()) == 25702
    result = dict(passed=True, method='original_flight_code_literal_operand_inventory',
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        instruction_counts=counts, original_instruction_positions_checked=sum(counts.values()),
        target_low_addresses=sorted(targets), pointer_start_addresses=sorted(pointer_starts),
        fixed_physical_bank=5, absolute_byte_and_overlapping_word_accesses=accesses,
        immediate_register_pair_pointers=pointers, direct_control_targets=branches,
        registered_instruction_fetch_spans=fetches,
        overlapping_word_start_before_low_included=True,
        indexed_computed_block_stack_ROM_and_modified_code_accesses_not_exhausted=True,
        station_overlays_not_interpreted_as_flight_owners=True,
        complete_consumer_graph_proved=False, global_low_byte_unused_proved=False,
        code_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'SpawnTemplateEndLiteralReferencesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(instructions=sum(counts.values()), accesses=len(accesses),
        pointers=len(pointers), branches=len(branches), fetch_spans=len(fetches))))
    return result


def check_template_end_relocation():
    """Поколения байтов ограничителей при перекрывающемся переносе ядра.

    Документация: ../../../Docs/ActionSpawnPhysicalRows.md#перенос-байтов-ограничителей-при-запуске
    """
    from hashlib import sha256
    from pathlib import Path
    from TraceFlight import Memory as BankMemory, main as trace_flight
    from CheckScreenUpdate import put
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    action = (ROOT / 'Tools/Disasm/Extracted/Active/17_ACTION.C.bin').read_bytes()
    start = entries[17]['offset']
    assert action == disk[start:start + len(action)]
    flat = flat_action()
    targets = sorted(flat[0x7799 + 2 * seed] + 256 * flat[0x779A + 2 * seed] + 8 for seed in range(16))
    displacement = 0x23D
    watched = set(targets) | {address + displacement for address in targets}
    assert len(watched) == 32
    for address in targets:
        assert action[address - 0x6000 + displacement] == 255
    flow = json.loads((reports / 'ControlFlow.json').read_bytes())

    class RelocationMemory(BankMemory):
        cpu_active = False
        cpu_registers = None
        event_kind = None

        def event(self, operation, address, value):
            r = self.cpu_registers
            return dict(operation=operation, PC=r[PC], address=address, value=value, kind=self.event_kind,
                        HL=r[6] * 256 + r[7], DE=r[4] * 256 + r[5], BC=r[2] * 256 + r[3])

        def __getitem__(self, address):
            if self.cpu_active:
                assert isinstance(address, int), 'Неподдержанный срез внутри CPU'
            value = super().__getitem__(address)
            if self.cpu_active and address in watched:
                self.events.append(self.event('read', address, value))
            return value

        def __setitem__(self, address, value):
            if self.cpu_active and address in watched:
                self.events.append(self.event('write', address, value))
            super().__setitem__(address, value)

    class RelocationCPU(Simulator):
        accepted_interrupts = 0
        kernel_entry = None
        kernel_exit = None
        kernel_iterations = 0

        def run(self, *args, **kwargs):
            r = self.registers
            if r[PC] == 0x420A:
                self.kernel_iterations += 1
                if self.kernel_entry is None:
                    self.kernel_entry = dict(HL=r[6] * 256 + r[7], DE=r[4] * 256 + r[5], BC=r[2] * 256 + r[3])
            if r[PC] == 0x420C and self.kernel_exit is None:
                self.kernel_exit = dict(HL=r[6] * 256 + r[7], DE=r[4] * 256 + r[5], BC=r[2] * 256 + r[3])
            self.memory.cpu_active = True
            self.memory.cpu_registers = self.registers
            self.memory.event_kind = 'instruction'
            try:
                return super().run(*args, **kwargs)
            finally:
                self.memory.cpu_active = False

        def accept_interrupt(self, *args, **kwargs):
            self.memory.cpu_active = True
            self.memory.cpu_registers = self.registers
            self.memory.event_kind = 'interrupt'
            try:
                result = super().accept_interrupt(*args, **kwargs)
                self.accepted_interrupts += int(bool(result))
                return result
            finally:
                self.memory.cpu_active = False

    memory = RelocationMemory(out7ffd=0x10)
    memory.events = []
    put(memory, 0x6000, action)
    # Проверка наблюдателя исходной одиночной инструкцией чтения на всех 32 адресах.
    row = next(row for group in flow for row in group['instructions']
               if row['slot'] == 17 and row['hex'] == '7e'
               and 0x6000 + row['offset'] not in watched)
    control_PC = 0x6000 + row['offset']
    assert disk[start + row['offset']] == memory[control_PC] == 0x7E
    control = RelocationCPU(memory)
    for address in sorted(watched):
        value = memory[address]
        control.registers[:] = get_registers({'PC': control_PC, 'HL': address}, None, False)
        control.run()
        assert control.registers[0] == value
    assert Counter(row['address'] for row in memory.events) == Counter({address: 1 for address in watched})
    assert all(row['operation'] == 'read' and row['PC'] == control_PC for row in memory.events)
    memory.events.clear()
    # Исполнение первоначального загрузчика до второго кадрового входа, служба TR-DOS подменена TraceFlight.
    cpu = RelocationCPU(memory, {'PC': 0x6000, 'SP': 0x5FFF, 'IY': 0x5C3A},
                        config={'fast_ldir': False, 'fast_djnz': False})
    flight = trace_flight(['--verify-flight-cycle', '--frames', '2'],
                         boot_simulator=cpu, save_reports=False)
    assert flight['complete_frame_returns'] == 1
    assert cpu.kernel_entry == dict(HL=0x623D, DE=0x6000, BC=0x1F8F)
    assert cpu.kernel_exit == dict(HL=0x81CC, DE=0x7F8F, BC=0)
    assert cpu.kernel_iterations == 0x1F8F
    copy_instruction = next(row for group in flow if group['name'] == 'ActionBoot'
                            for row in group['instructions'] if row['address'] == 0x420A)
    assert copy_instruction['hex'] == 'edb0'
    copy_offset = entries[copy_instruction['slot']]['offset'] + copy_instruction['offset']
    assert disk[copy_offset:copy_offset + 2] == bytes.fromhex('edb0')
    profiles = []
    for target in targets:
        source = target + displacement
        selected = [(ordinal, event) for ordinal, event in enumerate(memory.events)
                    if event['address'] in (target, source)]
        source_reads = [(ordinal, event) for ordinal, event in selected
                        if event['operation'] == 'read' and event['address'] == source]
        target_writes = [(ordinal, event) for ordinal, event in selected
                         if event['operation'] == 'write' and event['address'] == target]
        source_writes = [(ordinal, event) for ordinal, event in selected
                         if event['operation'] == 'write' and event['address'] == source]
        assert len(source_reads) == len(target_writes) == len(source_writes) == 1
        read_at, read_event = source_reads[0]
        write_at, write_event = target_writes[0]
        overwritten_at, _ = source_writes[0]
        assert read_at < write_at < overwritten_at
        assert read_event['value'] == write_event['value'] == 255
        assert read_event['HL'] == source and read_event['DE'] == target
        assert write_event['HL'] == source and write_event['DE'] == target
        assert all(event['PC'] == 0x420A and event['kind'] == 'instruction' for _, event in selected)
        target_reads = [(ordinal, event) for ordinal, event in selected
                        if event['operation'] == 'read' and event['address'] == target]
        assert len(target_reads) == 1 and target_reads[0][0] < write_at
        assert target_reads[0][1]['value'] == action[target - 0x6000]
        assert memory[target] == 255
        profiles.append(dict(target=target, original_source=source,
            original_file_offset=source - 0x6000, original_value=255,
            earlier_target_value=action[target - 0x6000],
            target_read_before_marker_write=target_reads[0][1],
            marker_source_read=read_event, marker_target_write=write_event,
            source_address_overwritten_later=source_writes[0][1],
            marker_target_reads_after_write=0))
    assert cpu.accepted_interrupts == 0
    result = dict(passed=True, method='original_boot_with_instruction_only_generation_observer',
        original_disk_sha256=manifest['sha256'], original_ACTION_bytes_checked=len(action),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        displacement=displacement, source_start=0x623D, target_start=0x6000,
        copied_bytes=0x1F8F, LDIR_PC=0x420A, profiles=profiles,
        kernel_entry=cpu.kernel_entry, kernel_exit=cpu.kernel_exit,
        kernel_LDIR_iterations=cpu.kernel_iterations,
        observed_addresses=len(watched), observer_positive_read_control_PC=control_PC,
        observer_positive_read_controls=len(watched), CPU_only_memory_observation=True,
        diagnostic_and_host_loader_accesses_excluded=True,
        marker_target_reads_after_own_write=0, accepted_interrupts=cpu.accepted_interrupts,
        complete_flight_frames=flight['complete_frame_returns'], stop_PC=cpu.registers[PC],
        earlier_target_bytes_not_interpreted_as_relocated_marker_values=True,
        old_source_addresses_not_interpreted_as_permanent_marker_storage=True,
        trdos_substituted=True, hardware_boot_verified=False, code_sources_unchanged=True,
        global_low_byte_unused_proved=False, assembly_executed=False, native_execution=False)
    (reports / 'SpawnTemplateEndRelocationVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, markers=len(profiles), addresses=len(watched),
        after_write_reads=0, frames=flight['complete_frame_returns'])))
    return result


if __name__ == '__main__':
    main()
