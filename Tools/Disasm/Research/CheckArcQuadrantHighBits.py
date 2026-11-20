"""Перебор старших битов кода квадранта, трасса команд, адресов памяти и независимый растр.

Документация: ../../../Docs/ArcWorkspace.md#раздельное-влияние-старших-битов-на-af
"""
from collections import Counter
import json
import sys

from CheckArcDispatcher import ROOT, Simulator, get_registers, make_context, reference
from skoolkit.simutils import D, E, H, L, PC


FLAG_CHAIN = ((0xE05F, '3AADDF', 'LD A,(#DFAD)'),
              (0xE062, 'CB47', 'BIT 0,A'),
              (0xE064, 'CC8FE6', 'CALL Z,#E68F'),
              (0xE68F, 'F5', 'PUSH AF'),
              (0xE496, 'F1', 'POP AF'),
              (0xE497, 'C9', 'RET'),
              (0xE067, 'C481E6', 'CALL NZ,#E681'),
              (0xE06A, 'C9', 'RET'))


class TraceMemory(list):
    recording = False

    def __getitem__(self, index):
        if self.recording:
            if isinstance(index, int):
                self.reads.append(index)
            else:
                self.reads.extend(range(*index.indices(65536)))
        return super().__getitem__(index)

    def __setitem__(self, index, value):
        if self.recording:
            if isinstance(index, int):
                self.writes.append(index)
            else:
                self.writes.extend(range(*index.indices(65536)))
        super().__setitem__(index, value)


def inspect_caller_quadrant_definition():
    """Полное байтовое пространство двух знаков и прямые входы известного вызывающего участка."""
    from hashlib import sha256
    import re

    reports = ROOT/'Tools/Disasm/Reports'
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(r for r in manifest['entries'] if r['slot'] == 7)
    source = (ROOT/'Tools/Disasm/Extracted/Active/07_KARTA.C.bin').read_bytes()
    assert source == disk[entry['offset']:entry['offset']+len(source)]
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code = {r['address']:r for region in flow if region['name'] == 'Map' for r in region['instructions']}
    entries = {r['slot']:r for r in manifest['entries']}
    for row in code.values():
        raw = bytes.fromhex(row['hex'])
        start = entries[row['slot']]['offset']+row['offset']
        assert disk[start:start+len(raw)] == raw
    pcs = sorted(pc for pc in code if 0xC093 <= pc <= 0xC0A1)
    assert [code[pc]['operation'] for pc in pcs] == ["EX AF,AF'",'LD H,A','XOR A','RLC E','CCF',
        'RLA','RLC H','CCF','RLA','LD (#DFAD),A','CALL #DFC3']
    for pc in pcs:
        raw = bytes.fromhex(code[pc]['hex'])
        assert bytes.fromhex(code[pc]['hex']) == source[pc-0xC000:pc-0xC000+len(raw)]
    incoming = []
    for row in code.values():
        match = re.fullmatch(r'(?:CALL|JP|JR|DJNZ) (?:(?:[A-Z]+),)?#([0-9A-F]{4})',row['operation'])
        if match and 0xC093 < int(match[1],16) <= 0xC0A1:
            incoming.append(dict(pc=row['address'],target=int(match[1],16),operation=row['operation']))
    assert not incoming
    modified = json.loads((reports/'ModifiedCode.json').read_bytes())
    overlaps = [r for r in modified if r.get('target_region') == 'Map'
                and r['target'] < 0xC0A4 and r['target']+r['size'] > 0xC093]
    assert not overlaps
    memory = TraceMemory([0]*65536)
    memory[0xC000:0xC000+len(source)] = source
    cpu = Simulator(memory)
    outputs = Counter()
    old_values = set()
    for x in range(256):
        for y in range(256):
            # Подготовка двух полных знаковых байтов, прежний QuadrantCode не считается входом формулы.
            old = x^y
            memory.recording = False
            memory[0xDFAD] = old
            cpu.registers[:] = get_registers({'PC':0xC093,'SP':0x7FFE,'AF':0xA53B,
                '^AF':x*256+(x^y),'HL':0x1357,'DE':0x2400+y,'BC':0x369C,
                'IX':0x2468,'IY':0x5C3A},None,False)
            memory.reads = []
            memory.writes = []
            memory.recording = True
            for _ in range(10):
                cpu.run()
            memory.recording = False
            expected = int(x < 128)+2*int(y < 128)
            assert cpu.registers[PC] == 0xC0A1
            assert cpu.registers[0] == expected and memory[0xDFAD] == expected
            assert memory.writes == [0xDFAD]
            assert 0xDFAD not in memory.reads
            assert cpu.registers[12] == 0x7FFE
            outputs[expected] += 1
            old_values.add(old)
    assert dict(outputs) == {3:16384,1:16384,2:16384,0:16384}
    assert len(old_values) == 256
    report = dict(passed=True,original_disk_sha256=manifest['sha256'],cases=65536,
        control_flow_sha256=sha256(flow_bytes).hexdigest(),original_Map_instruction_sites_checked=len(code),
        producer_entry=0xC093,store=0xC09E,stop_before_call=0xC0A1,
        all_two_byte_sign_inputs_checked=True,old_quadrant_values_seen=sorted(old_values),
        full_cartesian_old_quadrant_and_sign_bytes_checked=False,
        old_quadrant_not_read=True,only_write_address=0xDFAD,output_counts=dict(outputs),
        registered_direct_interior_entries=incoming,registered_SMC_overlaps=overlaps,
        source_initial_0F_replaced_on_this_fallthrough=True,
        limitations=['Исполняется только участок сборки кода до CALL, предыдущая геометрия не исполняется',
                    'Прямые входы проверены в реестре Map, косвенные входы и произвольная порча кода не исключены',
                    'IRQ не исполняются, глобальное назначение исходных битов 2 и 3 не установлено'],
        assembly_executed=False,native_execution=False)
    (reports/'ArcQuadrantCallerDefinitionVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return report


def inspect_direct_caller_AF():
    """Прямое продолжение диспетчера заменяет A/F и наблюдавшуюся остаточную копию AF на стеке."""
    from hashlib import sha256

    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code, references, checked = {}, [], 0
    # Проверка исходных байтов всего реестра и всех буквальных упоминаний адреса диспетчера.
    for region in flow:
        for row in region['instructions']:
            data = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(data)] == data
            checked += 1
            if '#DFC3' in row['operation']:
                references.append((region['name'], row['address'], row['operation']))
            if region['name'] == 'Map':
                code[row['address']] = row
    assert references == [('Map', 0xC0A1, 'CALL #DFC3')]
    sequences = {
        0xC0A1: ['CALL #DFC3', 'LD DE,(#983F)', 'LD BC,(#9841)', 'LD HL,#CFC3', 'CALL #C231'],
        0xC231: ['LD A,B', 'LD B,E', 'LD E,A', 'PUSH HL', 'PUSH DE', 'LD HL,(#6302)',
                 'LD DE,(#6300)', 'LD A,D', 'LD D,L', 'LD L,A', 'PUSH HL', 'LD H,B', 'LD L,C', 'OR A'],
    }
    for start, operations in sequences.items():
        pc = start
        for operation in operations:
            row = code[pc]
            assert row['slot'] == 7 and row['operation'] == operation
            pc += len(bytes.fromhex(row['hex']))
    # Сверка реально наблюдавшейся области различий AF, без нового исполнения исторической модели.
    previous_path = ROOT / 'Tools/Disasm/Reports/ArcQuadrantBitInfluenceVerification.json'
    previous_bytes = previous_path.read_bytes()
    previous = json.loads(previous_bytes)
    assert previous['passed'] and previous['cases'] == 6144
    assert previous['changed_register_indices'] == [0, 1]
    assert previous['changed_written_memory_addresses'] == [0x7FFA, 0x7FFB]
    for bit in range(2, 8):
        effect = previous['single_high_bit_influence'][str(bit)]
        assert set(effect['written_memory_xor_masks']) <= {'7FFA', '7FFB'}
    # При SP=8000 после возврата старые слоты 7FFA/7FFB равны SP-6/SP-5.
    # Следующий CALL и три PUSH занимают SP-2..SP-1, SP-4..SP-3, SP-6..SP-5, SP-8..SP-7.
    overwritten = [dict(instruction=0xC0AF, offsets=[-2, -1]),
                   dict(instruction=0xC234, offsets=[-4, -3]),
                   dict(instruction=0xC235, offsets=[-6, -5]),
                   dict(instruction=0xC240, offsets=[-8, -7])]
    assert {-6, -5} <= {offset for row in overwritten for offset in row['offsets']}
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(), original_instructions_checked=checked,
        literal_dispatcher_mentions=references, checked_sequences=sequences,
        incoming_A_replaced_at=0xC231, incoming_F_replaced_at=0xC243,
        no_old_A_or_F_consumption_before_replacement=True,
        old_observed_AF_stack_slots_relative_to_post_return_SP=[-6, -5],
        stack_writes_before_first_POP_or_conditional=overwritten,
        previous_bit_report_sha256=sha256(previous_bytes).hexdigest(), historical_geometry_cases=6144,
        historical_bit_model_rerun=False,
        requires_valid_nonoverlapping_stack_inputs_and_no_IRQ=True,
        all_geometries_or_indirect_entries_exhausted=False,
        original_0F_initializer_purpose_proved=False,
        global_high_bit_unusedness_proved=False,
        code_executed=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ArcQuadrantCallerAFInspection.json').write_text(
        json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print('Прямой CALL C0A1, A заменён по C231, F по C243, старые слоты AF перезаписаны.')
    return result


def main(report_name='ArcQuadrantHighBitsVerification.json', record_bit_influence=False):
    _, source, banks = make_context()
    memory = TraceMemory([0] * 65536)
    memory[0x4000:0x8000], memory[0x8000:0xC000] = banks[5], banks[2]
    memory[0xC000:0xC000 + len(source)] = source
    memory[0x7FFE:0x8000] = [255, 63]
    cpu = Simulator(memory)
    initial = get_registers(dict(SP=0x7FFE, HL=0x1357, DE=0x247A, BC=0x36C9,
                                AF=0x5A5D, IX=0x2468, IY=0x5C3A,
                                **{'^AF': 0x69CF, '^HL': 0x369C,
                                   '^DE': 0x47AD, '^BC': 0x58BE}), None, False)
    cpu.registers[:] = initial
    cpu.registers[D] = cpu.registers[E] = 0
    cpu.run(start=0xC49B, stop=0x3FFF)
    counts = Counter()
    register_differences, memory_differences = set(), set()
    bit_influence = {bit: dict(cases=0, cases_with_returned_difference=0,
        returned_register_xor_masks={}, written_memory_xor_masks={}) for bit in range(2, 8)}
    for width, height in ((16, 24), (64, 64)):
        cpu.registers[:] = initial
        cpu.registers[H], cpu.registers[L] = height - 1, width - 1
        cpu.registers[D] = cpu.registers[E] = 0
        cpu.run(start=0xD0C3, stop=0x3FFF)
        prepared = memory.copy()
        for radius, x, y in ((8, 0, 0), (40, 0, 0), (80, 0, 48),
                             (80, 48, 0), (80, 48, 48), (255, 32, 32)):
            for mode in (0x30, 0x38):
                for quadrant in range(4):
                    baseline = None
                    baseline_registers, baseline_values = None, None
                    expected, fields, path = reference(bytes([0xA7]) * 0x1B00,
                                                       radius, x, y, quadrant, mode, width, height)
                    for high in range(64):
                        code = quadrant | (high << 2)
                        memory.recording = False
                        memory[:] = prepared
                        memory[0x4000:0x5B00] = [0xA7] * 0x1B00
                        memory[0xDFAB:0xDFAF] = [y, x, code, radius]
                        memory[0xDFAF:0xDFB4] = [0xA7] * 5
                        memory[0xDFB6:0xDFBA] = [0xA7] * 4
                        memory[0xDFC4] = 1 if mode == 0x38 else 0
                        cpu.registers[:] = initial
                        cpu.registers[PC] = 0xDFC3
                        memory.reads, memory.writes = [], []
                        memory.recording = True
                        commands = []
                        for _ in range(100000):
                            if cpu.registers[PC] == 0x3FFF:
                                break
                            commands.append(cpu.registers[PC])
                            cpu.run()
                        else:
                            raise AssertionError(('Не завершён диспетчер', width, height, radius, x, y, code))
                        memory.recording = False
                        assert bytes(memory[0x4000:0x5B00]) == expected
                        trace = (commands, memory.reads, memory.writes)
                        if baseline is None:
                            baseline = trace
                            baseline_registers = list(cpu.registers)
                            baseline_values = {address: memory[address] for address in set(memory.writes)}
                        assert trace == baseline, (width, height, radius, x, y, code, mode)
                        register_differences.update(i for i, value in enumerate(cpu.registers) if value != baseline_registers[i])
                        memory_differences.update(address for address, value in baseline_values.items() if memory[address] != value)
                        # Сравнение отдельных старших разрядов с тем же кодом без старших разрядов.
                        if record_bit_influence and high in (1, 2, 4, 8, 16, 32):
                            effect = bit_influence[high.bit_length() + 1]
                            effect['cases'] += 1
                            changed = False
                            for index, value in enumerate(cpu.registers):
                                delta = value ^ baseline_registers[index]
                                if delta:
                                    changed = True
                                    key = str(index)
                                    effect['returned_register_xor_masks'][key] = effect['returned_register_xor_masks'].get(key, 0) | delta
                            effect['cases_with_returned_difference'] += int(changed)
                            if changed and 'first_difference' not in effect:
                                effect['first_difference'] = dict(width=width,height=height,radius=radius,
                                    abs_x=x,abs_y=y,low_quadrant=quadrant,mode=mode,
                                    baseline_AF=baseline_registers[:2],actual_AF=list(cpu.registers[:2]),
                                    last_instruction_addresses=commands[-24:],
                                    flag_restore_chain=[pc for pc in commands if pc in {row[0] for row in FLAG_CHAIN}][-len(FLAG_CHAIN):])
                            for address, value in baseline_values.items():
                                delta = memory[address] ^ value
                                if delta:
                                    key = f'{address:04X}'
                                    effect['written_memory_xor_masks'][key] = effect['written_memory_xor_masks'].get(key, 0) | delta
                        assert memory[0xDFAD] == code
                        counts[path] += 1
    report = dict(passed=True, cases=counts.total(), paths=dict(counts),
                  window_profiles=[[16, 24], [64, 64]], all_256_quadrant_bytes=True,
                  command_read_address_write_address_traces_identical_with_same_low_bits=True,
                  independent_bitmap_and_attributes_checked=True, original_code_byte_preserved=True,
                  changed_register_indices=sorted(register_differences),
                  changed_written_memory_addresses=sorted(memory_differences),
                  full_register_and_stack_byte_equality_claimed=False,
                  all_geometries_proved=False, original_0f_initializer_purpose_proved=False,
                  irq_executed=False, native_execution=False, assembly_executed=False)
    if record_bit_influence:
        assert all(effect['cases'] == 96 for effect in bit_influence.values())
        # Проверка точного эффекта каждого разряда, включая недокументированные флаги BIT.
        for bit, effect in bit_influence.items():
            mask=1<<bit
            expected_registers={'0':mask}
            expected_memory={'7FFB':mask}
            if bit in (3,5):
                expected_registers['1']=mask
                expected_memory['7FFA']=mask
            assert effect['returned_register_xor_masks']==expected_registers
            assert effect['written_memory_xor_masks']==expected_memory
            assert effect['cases_with_returned_difference']==80
            witness=effect['first_difference']
            assert witness['flag_restore_chain']==[row[0] for row in FLAG_CHAIN], (bit,witness['flag_restore_chain'])
            assert witness['baseline_AF']==[0,0x54]
            assert witness['actual_AF']==[mask,0x54|(mask&0x28)]
        # Сверка причинной цепочки BIT и сохранения AF с оригинальным машинным KARTA.
        for address, raw, operation in FLAG_CHAIN:
            expected=bytes.fromhex(raw)
            assert bytes(source[address-0xC000:address-0xC000+len(expected)])==expected
        report['single_high_bit_influence'] = bit_influence
        report['first_witness_flag_chain']=[dict(address=pc,hex=raw,operation=op) for pc,raw,op in FLAG_CHAIN]
        report['register_index_names'] = {'0': 'A', '1': 'F'}
        report['compared_memory_values_scope'] = 'addresses_written_during_dispatcher_not_unchanged_input_QuadrantCode'
        report['global_high_bit_purpose_proved'] = False
    (ROOT / 'Tools/Disasm/Reports' / report_name).write_text(
        json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))


def check_caller_marker_continuation():
    """Непрерывный CALL диспетчера и два маркера, остановка перед HALT карты.

    Документация: ../../../Docs/ArcWorkspace.md#непрерывное-продолжение-до-ожидания-кадра
    """
    from hashlib import sha256
    _, source, banks = make_context()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    entry=next(row for row in manifest['entries'] if row['slot']==7)
    assert source==disk[entry['offset']:entry['offset']+entry['length']]
    assert source[0xA1:0xA4]==bytes.fromhex('CDC3DF') and source[0x14B]==0x76
    assert source[0xAF:0xB2]==source[0xBD:0xC0]==bytes.fromhex('CD31C2')
    memory=TraceMemory([0]*65536)
    memory[0x4000:0x8000],memory[0x8000:0xC000]=banks[5],banks[2]
    memory[0xC000:0xC000+len(source)]=source
    memory[0x7FFE:0x8000]=[255,63]
    cpu=Simulator(memory)
    initial=get_registers(dict(PC=0xC0A1,SP=0x7FFE,HL=0x1357,DE=0x247A,BC=0x36C9,
        AF=0x5A5C,IX=0x2468,IY=0x5C3A,**{'^AF':0x69CF,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE}),None,False)
    cpu.registers[:]=initial;cpu.registers[D]=cpu.registers[E]=0
    cpu.run(start=0xC49B,stop=0x3FFF)
    cpu.registers[:]=initial
    cpu.registers[H],cpu.registers[L]=23,15
    cpu.registers[D]=cpu.registers[E]=0
    cpu.run(start=0xD0C3,stop=0x3FFF)
    prepared=memory.copy()
    # Подготовка пустых дополнительных списков в их существующих записях, геометрия и маркеры исходные.
    prepared[0x990A]=255;prepared[0x990F]=128;prepared[0x993D]=128;prepared[0x99A3]=128
    prepared[0x6309:0x630B]=[0x0A,0x99]
    counts=Counter();comparisons=0;max_steps=0
    for radius,x,y in ((8,0,0),(40,0,0),(80,48,48)):
        for mode in (0x30,0x38):
            for low in range(4):
                baseline_memory=baseline_registers=baseline_commands=None
                for high in range(64):
                    memory.recording=False;memory[:]=prepared
                    memory[0x4000:0x5B00]=[0xA7]*0x1B00
                    memory[0xDFAB:0xDFAF]=[y,x,low|(high<<2),radius]
                    memory[0xDFAF:0xDFB4]=[0xA7]*5;memory[0xDFB6:0xDFBA]=[0xA7]*4
                    memory[0xDFC4]=1 if mode==0x38 else 0
                    cpu.registers[:]=initial
                    commands=[];memory.reads=[];memory.writes=[];memory.recording=True
                    for steps in range(100000):
                        pc=cpu.registers[PC]
                        if pc==0xC14B:break
                        commands.append(pc);cpu.run()
                    else:raise AssertionError('Продолжение карты не дошло до HALT')
                    memory.recording=False
                    assert 0xC0AF in commands and 0xC0BD in commands
                    assert cpu.registers[12]==0x7FFE
                    normalized=memory.copy();normalized[0xDFAD]=low
                    if high==0:
                        baseline_memory=normalized;baseline_registers=cpu.registers.copy();baseline_commands=commands
                    else:
                        assert normalized==baseline_memory,(radius,x,y,mode,low,high,'RAM')
                        assert cpu.registers==baseline_registers,(radius,x,y,mode,low,high,'registers')
                        assert commands==baseline_commands
                        comparisons+=1
                    counts[str(radius)+':'+hex(mode)]+=1;max_steps=max(max_steps,steps)
    report=dict(passed=True,method='original_caller_dispatcher_and_marker_suffix_high_bit_equivalence',
        original_disk_sha256=manifest['sha256'],cases=counts.total(),comparisons=comparisons,
        profiles=dict(counts),all_256_quadrant_bytes=True,window=[16,24],
        geometry_profiles=[[8,0,0],[40,0,0],[80,48,48]],modes=[0x30,0x38],
        entry=0xC0A1,stop_before_HALT=0xC14B,max_instruction_steps=max_steps,
        full_65536_byte_memory_compared_except_input_QuadrantCode=True,
        every_CPU_register_including_R_and_time_compared=True,exact_instruction_paths_equal=True,
        additional_marker_lists_empty=True,point_chain_executed=False,
        prior_DrawMapScene_geometry_prefix_executed=False,
        full_DrawMapScene_return_executed=False,sector_pixel_layer_executed=False,
        global_high_bit_purpose_proved=False,irq_executed=False,assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ArcQuadrantCallerMarkerContinuationVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:report[key] for key in ('passed','cases','comparisons','max_instruction_steps',
        'full_65536_byte_memory_compared_except_input_QuadrantCode')},indent=2))


if __name__ == '__main__':
    if sys.argv[1:]==['--caller-marker-continuation']:check_caller_marker_continuation()
    elif not sys.argv[1:]:main()
    else:raise SystemExit('Usage: CheckArcQuadrantHighBits.py [--caller-marker-continuation]')
