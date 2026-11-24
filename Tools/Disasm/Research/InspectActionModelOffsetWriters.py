"""Области значений именованных индексных писателей ModelOffset.

Документация: ../../../Docs/ActionObjectRecords.md#области-значений-индексных-писателей-modeloffset
"""
from hashlib import sha256
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


def registered_producer_mutations(code, stores, modified):
    """Проверка известных записей в opcode, смещения и операнды исследуемых писателей."""
    spans = [(pc, pc + len(bytes.fromhex(code[pc]['hex'])), 'indexed_store') for pc in stores]
    spans += [(0x79B7, 0x79DF, 'alternate_model_preparation'),
              (0x7BE0, 0x7BF6, 'scheduled_model_preparation'),
              (0xE8C8, 0xE8D1, 'linked_model_preparation'),
              (0xF444, 0xF44B, 'periodic_model_preparation')]
    checked = []
    for start, end, purpose in spans:
        writers = [row for row in modified if row.get('target_region', row['region']) == 'Action'
                   and row['target'] < end and row['target'] + row['size'] > start]
        expected = [(0x79C0, 0x79DE, 1, 5)] if purpose == 'alternate_model_preparation' else []
        actual = [(row['writer'], row['target'], row['size'], row['target_bank']) for row in writers]
        assert actual == expected, ('Новый изменяемый участок писателя ModelOffset', start, actual)
        checked.append(dict(start=start, end_exclusive=end, purpose=purpose,
                            registered_writes=[dict(writer=w, target=t, size=n, target_bank=b)
                                               for w, t, n, b in actual]))
    return dict(checked_spans=checked, indexed_store_instructions_have_registered_mutations=False,
                only_preparation_mutation_is_known_even_bias=True,
                registry_is_not_complete_proof_against_indirect_or_block_writes=True)


def check_wide_vector_aliases(baseline, model_targets):
    from CheckMusic import PC, SP, Simulator, get_registers

    class ObservedMemory(list):
        def __init__(self, values):
            super().__init__(values)
            self.writes = []

        def __setitem__(self, address, value):
            if isinstance(address, int) and address in model_targets:
                self.writes.append(address)
            super().__setitem__(address, value)

    cases = []
    # Исполнение всех длин от штатного входа, с независимым вычитанием dword.
    for count in range(256):
        memory = ObservedMemory(baseline)
        for address in range(0x9B27, 0xA727):
            memory[address] = (address * 37 + 19) & 255
        memory[0x688B] = count
        memory[0xBFFE:0xC000] = [255, 63]
        components = (4, -12, 0)
        for address, value in zip((0xE5B3, 0xE5D2, 0xE5ED), components):
            memory[address:address + 2] = (value & 65535).to_bytes(2, 'little')
        expected = list(memory)
        memory.writes.clear()
        if count:
            for address, value in zip((0x68D5, 0x68FD, 0x6925), (1, -3, 1)):
                expected[address:address + 2] = (value & 65535).to_bytes(2, 'little')
            for index in range(count):
                for axis, delta in enumerate((1, -3, 1)):
                    address = 0x9B27 + index * 12 + axis * 4
                    value = int.from_bytes(bytes(expected[address:address + 4]), 'little')
                    expected[address:address + 4] = ((value - delta) & 0xFFFFFFFF).to_bytes(4, 'little')
            # PUSH AF сохраняет исходный счётчик и результат OR A на рабочем стеке.
            flags = (count & 0xA8) | (0x04 if count.bit_count() % 2 == 0 else 0)
            expected[0xBFFC:0xBFFE] = [flags, count]
        sim = Simulator(memory)
        sim.registers[:] = get_registers({'PC': 0x688A, 'SP': 0xBFFE}, None, False)
        for steps in range(25000):
            if sim.registers[PC] in (0x6950, 0x3FFF):
                break
            sim.run()
        else:
            raise AssertionError(('wide_vector_step_limit', count))
        assert sim.registers[PC] == (0x6950 if count else 0x3FFF), count
        assert sim.registers[SP] == (0xBFFE if count else 0xC000), count
        assert memory == expected, (count, [(i, a, b) for i, (a, b) in enumerate(zip(memory, expected)) if a != b][:8])
        wanted = sorted(address for address in model_targets if address < 0x9B27 + count * 12)
        assert sorted(memory.writes) == wanted, (count, memory.writes, wanted)
        cases.append(dict(count=count, steps=steps, ModelOffset_writes=sorted(memory.writes)))
    assert not cases[125]['ModelOffset_writes']
    assert cases[126]['ModelOffset_writes'] == [0xA106]
    return cases


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    entry = entries[17]
    source = disk[entry['offset']:entry['offset'] + entry['length']]
    memory = bytearray(65536)
    memory[0x6000:] = source
    memory[0x6000:0x7F8F] = source[0x23D:0x21CC]
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code = {r['address']: r for g in flow if g['name'] == 'Action' for r in g['instructions']}
    stores = []
    # Поиск всех записывающих индексных opcode со смещением 6, включая INC/DEC и CB.
    for row in code.values():
        raw = bytes.fromhex(row['hex'])
        start = entries[row['slot']]['offset'] + row['offset']
        assert disk[start:start + len(raw)] == raw
        # Сохранённый оверлей 4200 переносится отдельно и не входит в этот снимок ядра.
        if row['address'] >= 0x6000:
            assert bytes(memory[row['address']:row['address'] + len(raw)]) == raw
        if (len(raw) >= 3 and raw[0] in (0xDD, 0xFD) and raw[2] == 6
                and (raw[1] in (0x34, 0x35, 0x36, *range(0x70, 0x76), 0x77)
                     or raw[1] == 0xCB and (raw[3] < 0x40 or raw[3] >= 0x80))):
            stores.append(row['address'])
    assert sorted(stores) == [0x6106, 0x61DA, 0x6472, 0x6918, 0x78EC, 0x79DF, 0x7BF6, 0xE8D1, 0xF44B]

    def sequence(start, operations):
        for operation in operations:
            assert code[start]['operation'] == operation, (start, operation)
            start += len(bytes.fromhex(code[start]['hex']))

    for pc, value in ((0x6106, 0x90), (0x61DA, 0xC0), (0x6472, 0x98)):
        assert code[pc]['operation'] == f'LD (IY+#06),#{value:02X}'
    sequence(0x78E9, ['LD A,(IX+#06)', 'LD (IY+#06),A'])
    sequence(0x79D7, ['LD A,L', 'XOR H', 'AND #1C', 'OR #40', 'ADD A,#00', 'LD (IX+#06),A'])
    sequence(0x79B7, ['LD A,R', 'RRA', 'LD A,#20', 'JR C,#79C0', 'LD A,#00', 'LD (#79DE),A'])
    sequence(0x7BE0, ['LD B,#00', 'LD HL,#7AC6', 'ADD HL,BC', 'LD A,(HL)', 'INC HL',
        'LD H,(HL)', 'LD L,A', 'LD A,R', 'AND #07', 'RLA', 'ADD A,L', 'LD L,A',
        'LD A,H', 'ADC A,#00', 'LD H,A', 'LD A,(HL)', 'LD (IX+#06),A'])
    sequence(0xE8C8, ['LD C,#88', 'LD A,R', 'RLA', 'JR C,#E8D1', 'LD C,#8C', 'LD (IY+#06),C'])
    sequence(0xF444, ['CALL #6E2B', 'RLCA', 'RLCA', 'ADD A,#10', 'LD (IY+#06),A'])

    def word(address):
        return int.from_bytes(memory[address:address + 2], 'little')

    # Чтение всех исходных пар девяти классов и всех шестнадцати первых строк шаблонов.
    scheduled = [dict(class_code=cls, choice=choice, address=word(0x7AC6 + 2 * cls) + 2 * choice,
                     model=memory[word(0x7AC6 + 2 * cls) + 2 * choice])
                 for cls in range(9) for choice in range(8)]
    templates = [dict(selector=i, row=word(0x7799 + 2 * i),
                      model=memory[word(0x7799 + 2 * i) + 6]) for i in range(16)]
    assert all(memory[r['row'] + 8:r['row'] + 10] == b'\xff\x80' for r in templates)
    # Полная область XOR двух байтов генератора, без предположения о распределении.
    random_values = sorted({(((left ^ right) & 0x1C) | 0x40) + bias
                            for left in range(256) for right in range(256) for bias in (0, 0x20)})
    modified_bytes = (reports / 'ModifiedCode.json').read_bytes()
    modified = json.loads(modified_bytes)
    producer_mutations = registered_producer_mutations(code, stores, modified)
    bias_writers = [r for r in modified if r.get('target_region', r['region']) == 'Action'
                    and r['target'] <= 0x79DE < r['target'] + r['size']]
    assert len(bias_writers) == 1 and bias_writers[0]['writer'] == 0x79C0
    region_report = json.loads((reports / 'ActionRegionTypeVerification.json').read_bytes())
    assert region_report['passed'] and region_report['all_hl_coordinates'] and region_report['total_cases'] == 65536
    assert set(region_report['outputs']) == {'0', '1', '2', '3'}
    domains = {0x6106: [0x90], 0x61DA: [0xC0], 0x6472: [0x98],
        0x78EC: sorted({r['model'] for r in templates}), 0x79DF: random_values,
        0x7BF6: sorted({r['model'] for r in scheduled}), 0xE8D1: [0x88, 0x8C],
        0xF44B: [0x10 + 4 * value for value in range(4)]}
    assert all(value % 4 == 0 for values in domains.values() for value in values)

    # Разделение совпавшего смещения рабочего вектора и поля объекта.
    assert code[0x6918]['operation'] == 'LD (IY+#06),L'
    assert code[0x68C9]['operation'] == 'LD IY,#9B27'
    assert code[0x6946]['operation'] == 'LD BC,#000C'
    assert code[0x6949]['operation'] == 'ADD IY,BC'
    sequence(0x688A, ['LD A,#00', 'OR A', 'RET Z'])
    vector_targets = [0x9B27 + 12 * i + 6 for i in range(256)]
    model_targets = {0xA100 + 64 * i + 6 for i in range(26)}
    assert not model_targets.intersection(vector_targets)
    # Проверка всех соседних байтов, а не только буквального индексного смещения шесть.
    vector_writers={}
    for pc,row in code.items():
        if not 0x68CE<=pc<0x6946:continue
        match=re.fullmatch(r'LD \(IY\+#([0-9A-F]{2})\),(H|L)',row['operation'])
        if match:vector_writers[int(match[1],16)]=pc
    assert set(vector_writers)==set(range(12))
    assert code[0x694C]['operation']=='DEC A' and code[0x694D]['operation']=='JP NZ,#68CD'
    aliases=[]
    for index in range(26):
        address=0xA106+64*index
        iteration,offset=divmod(address-0x9B27,12)
        raw_counts=[value for value in range(256) if iteration<value]
        if not raw_counts:continue
        assert offset in (3,7,11)
        aliases.append(dict(record_index=index,address=address,iteration=iteration,
            vector_byte_offset=offset,writer_PC=vector_writers[offset],
            first_nonzero_count=iteration+1,raw_count_zero_writes=False,
            raw_count_values_that_write=len(raw_counts)))
    assert len(aliases)==25 and aliases[0]['first_nonzero_count']==126
    assert aliases[-1]['first_nonzero_count']==254
    execution_cases = check_wide_vector_aliases(memory, model_targets)
    # Сопоставление доказанной области прямого писателя с фактическими пересечениями.
    count_report_bytes = (reports / 'WideCountDirectWriterInspection.json').read_bytes()
    count_report = json.loads(count_report_bytes)
    assert count_report['passed'] and count_report['original_operand'] == 0
    assert count_report['original_disk_sha256'] == manifest['sha256']
    assert count_report['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert count_report['source_script_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectWideCountDirectWriter.py').read_bytes()).hexdigest()
    assert count_report['result_domain'] == list(range(7))
    assert count_report['repeated_direct_writer_cannot_produce_count_above_6']
    assert not count_report['indirect_block_stack_and_modified_address_writers_excluded']
    assert all(not execution_cases[n]['ModelOffset_writes'] for n in count_report['result_domain'])
    report = dict(passed=True, method='original_indexed_store_inventory_and_producer_value_domains',
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        modified_code_registry_sha256=sha256(modified_bytes).hexdigest(),
        registered_producer_mutations=producer_mutations,
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_Action_instructions_checked=len(code), indexed_offset_6_write_sites=sorted(stores),
        named_ModelOffset_writer_domains=[dict(pc=pc, operation=code[pc]['operation'], values=values)
            for pc, values in sorted(domains.items())],
        scheduled_original_pairs=scheduled, original_template_first_rows=templates,
        all_covered_writer_values_divisible_by_four=True, covered_writer_can_create_odd_ModelOffset=False,
        source_template_rows_and_model_tables_assumed_unchanged=True,
        scheduled_class_domain_assumed=list(range(9)), random_bias_domain=[0, 0x20],
        classifier_cached_report='Tools/Disasm/Reports/ActionRegionTypeVerification.json',
        classifier_cached_report_sha256=sha256((reports / 'ActionRegionTypeVerification.json').read_bytes()).hexdigest(),
        classifier_model_rerun=False, vector_store_6918_has_odd_addresses_and_cannot_hit_even_ModelOffset=True,
        all_vector_byte_writers=[dict(offset=k,PC=v) for k,v in sorted(vector_writers.items())],
        conditional_wide_vector_ModelOffset_aliases=aliases,
        raw_count_zero_returns_before_loop=True,
        wide_vector_entry_execution_cases=execution_cases,
        wide_vector_execution_scope='688A_to_before_6950_or_zero_count_return',
        wide_vector_full_memory_compared=True,
        direct_count_writer_report='Tools/Disasm/Reports/WideCountDirectWriterInspection.json',
        direct_count_writer_report_sha256=sha256(count_report_bytes).hexdigest(),
        direct_count_writer_domain=count_report['result_domain'],
        original_count_or_repeated_direct_writer_cannot_reach_ModelOffset=True,
        direct_count_writer_assumptions=count_report['assumptions'],
        natural_large_count_reachability_proved=False,
        indirect_block_stack_generated_or_modified_address_writers_exhausted=False,
        other_index_displacements_with_other_bases_exhausted=False,
        natural_game_reachability_of_all_producer_inputs_proved=False,
        all_current_game_ModelOffset_values_divisible_by_four_proved=False,
        complete_consumer_graph_of_record_tails_proved=False,
        CPU_execution=True, assembly_executed=False, native_execution=False)
    (reports / 'ActionModelOffsetWritersInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, indexed_write_sites=len(stores),
        named_model_writers=len(domains), all_covered_values_divisible_by_four=True), ensure_ascii=False))


if __name__ == '__main__':
    inspect()
