"""Фаза 7B58, проверка счётчика и выбор ветви по потоку 0."""
from collections import Counter
from itertools import product
import json

from CheckActionParameterActivation import flat_action
from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers
from CheckMusicGateTicks import Memory
from ReferenceActionFoldedRandom import step


def check_model_table_rows():
    flat = flat_action()
    table = 0x7AC6
    detached = 0x7B48
    first_record = 0xA100
    profiles = []
    for code, substituted in (*((code, False) for code in range(10)), (9, True)):
        memory = Memory(flat.copy())
        word_address = table + 2 * code
        if substituted:
            memory[word_address:word_address + 2] = [detached & 0xFF, detached >> 8]
        pointer = memory[word_address] | memory[word_address + 1] << 8
        sim = Simulator(memory)
        pairs = []
        for variant in range(8):
            initial = get_registers({'PC': 0x7BDB, 'SP': 0xBFFE, 'IX': first_record,
                                     'BC': code, 'R': (variant - 13) & 7}, None, False)
            sim.registers[:] = initial
            address = pointer + 2 * variant
            model, parameter = memory[address:address + 2]
            memory.writes = []
            memory.recording = True
            sim.run(0x7BDB, 0x7BF5)
            assert sim.registers[6] * 256 + sim.registers[7] == address
            sim.run(0x7BF5, 0x7BFE)
            memory.recording = False
            assert sim.registers[SP] == 0xBFFE
            assert memory.writes == [(first_record + 0x12, code),
                                     (first_record + 6, model), (first_record + 0x0F, parameter)]
            pairs.append((model, parameter))
        profiles.append(dict(class_code=code, pointer=pointer, pointer_substituted=substituted, pairs=pairs))
    assert profiles[-2]['pointer'] == 0x6440 and profiles[-1]['pointer'] == detached
    assert all(not model & 1 for model, _ in profiles[-1]['pairs'])
    return dict(total_cases=len(profiles) * 8, profiles=profiles,
                original_reader_executed=True, detached_game_selection_proved=False)


def inspect_copy_index_domain():
    """Область индексов копии из исходных классов 0..8 и условного класса 9."""
    from hashlib import sha256
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    flat=flat_action()
    # Проверка инструкций выборки и физического источника всех читаемых пар.
    checked=0;near_operations=[]
    flow=json.loads((reports/'ControlFlow.json').read_bytes())
    for region in flow:
        if region['name']!='Action':continue
        for row in region['instructions']:
            selector=0x7BDB<=row['address']<0x7BFE
            near_prefix=0xE1A0<=row['address']<0xE1B2
            if not (selector or near_prefix):continue
            raw=bytes.fromhex(row['hex']);start=entries[row['slot']]['offset']+row['offset']
            assert bytes(flat[row['address']:row['address']+len(raw)])==raw==disk[start:start+len(raw)]
            checked+=int(selector)
            if near_prefix:near_operations.append(row['operation'])
    assert checked==22
    assert near_operations==['LD A,D','AND A','JP M,#E0E2','CP #1F','LD A,(#9B8E)',
                             'JP P,#E1B2','ADD A,#02','LD (#9B8E),A']
    # Ядро перенесено из файлового смещения #023D в #6000, оба источника ниже внутри ядра.
    def verify_transferred(address,length):
        assert 0x6000<=address and address+length<=0x7F8F
        offset=address-0x6000+0x23D
        assert bytes(flat[address:address+length])==disk[entries[17]['offset']+offset:entries[17]['offset']+offset+length]
    verify_transferred(0x7AC6,20)
    result=check_model_table_rows()
    profiles=[row for row in result['profiles'] if not row['pointer_substituted']]
    for row in profiles:
        pointer=row['pointer']
        verify_transferred(pointer,16)
    ordinary={model for row in profiles if row['class_code']<9 for model,_ in row['pairs']}
    class9={model for model,_ in profiles[9]['pairs']}
    odd=sorted(value for value in class9 if value&1)
    near=sorted((value+2)&255 for value in odd)
    assert odd==[0x11,0xA1,0xDD] and near==[0x13,0xA3,0xDF]
    assert all(not value&1 for value in ordinary)
    assert 0x3D not in ordinary|class9|{(value+2)&255 for value in ordinary|class9}
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],instruction_sites_checked=checked,
        real_reader_profiles=len(profiles)*8,substituted_pointer_control_profiles=8,
        near_prefix_instruction_sites_checked=len(near_operations),ordinary_classes=list(range(9)),
        ordinary_ModelOffset_values=sorted(ordinary),forced_class9_pair_pointer=profiles[9]['pointer'],
        forced_class9_ModelOffset_values=sorted(class9),forced_class9_odd_values=odd,
        odd_values_after_near_model_addition=near,index_3D_in_this_source_domain=False,
        near_addition_rule_source='ObjectCopyIndexPreparationVerification.json',
        unchanged_original_pointer_words_and_pairs_checked=True,
        unrelated_writers_or_natural_class9_entry_excluded=False,
        assembly_executed=False,native_execution=False)
    (reports/'ActionSpawnCopyIndexDomainInspection.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))
    return report


def main():
    memory = Memory(flat_action())
    memory[0xBFFE:0xC000] = [255, 63]
    sim = Simulator(memory)
    outcomes = Counter()
    for phase, counter, limit in product(range(256), range(256), (0, 0xFD, 255)):
        seed = (phase * 109 + counter * 73 + limit * 281) & 65535
        fold = (phase ^ counter) & 255
        memory[0x7B59], memory[0x7B61], memory[0x7B6B] = phase, counter, limit
        memory[0xEBDE:0xEBE1] = [seed & 255, seed >> 8, fold]
        writes = [(0x7B59, (phase >> 1) | ((phase & 1) << 7))]
        target, stack, path = 0x3FFF, 0xC000, 'even_return'
        if phase & 1:
            stack = 0xBFFE
            if 1 <= counter <= 128:
                target, path = 0x79A8, 'countdown'
            else:
                value = step(seed, fold)
                target, path = (0x794B, 'fallback') if value['word'] & 255 < limit else (0x7B6F, 'allocate')
        sim.registers[:] = get_registers({'PC': 0x7B58, 'SP': 0xBFFE}, None, False)
        memory.writes = []
        memory.recording = True
        for _ in range(100):
            if sim.registers[PC] in (0x3FFF, 0x79A8, 0x794B, 0x7B6F):
                break
            sim.run()
        memory.recording = False
        context = (phase, counter, limit, path)
        assert sim.registers[PC] == target and sim.registers[SP] == stack, context
        if path in ('fallback', 'allocate'):
            assert memory[0xEBDE:0xEBE1] == [value['word'] & 255, value['word'] >> 8, value['fold']], context
            assert all(address in (0x7B59, 0xEBDE, 0xEBDF, 0xEBE0, 0xBFFA, 0xBFFB, 0xBFFC, 0xBFFD)
                       for address, _ in memory.writes), context
            assert memory.writes[:1] == writes
        else:
            assert memory.writes == writes, context
        outcomes[path] += 1
    report = dict(passed=True, total_cases=outcomes.total(), outcomes=dict(outcomes),
                  physical_model_rows=check_model_table_rows(),
                  all_phase_and_countdown_bytes=True, stops_before_record_selection=True, assembly_executed=False)
    payload = json.dumps(report, indent=2) + '\n'
    (ROOT / 'Tools/Disasm/Reports/ActionSpawnScheduleVerification.json').write_text(payload, encoding='utf-8')
    print(payload)


if __name__ == '__main__':
    main()
