"""Наблюдение девяти байтов EYE/STP в ограниченном исходном полётном цикле.

Документация: ../../../Docs/ActionInputContextData.md#наблюдение-физических-полей-eye-и-stp
"""
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import re

from CheckActionParameterActivation import flat_action
from CheckScreenUpdate import put
from CheckStationFlightCycle import payload
from TraceFlight import Memory, PC, ROOT, Simulator, main as trace_flight

START, END = 0x9B98, 0x9BA1


class EyeMemory(Memory):
    recording = False
    cpu = None

    def __init__(self):
        super().__init__(out7ffd=0x10)
        self.accesses = Counter()

    def observe(self, address, operation):
        # Чтения исследовательской обвязки исключены, наблюдаются только вызовы Simulator.run.
        if self.recording and isinstance(address, int) and START <= address < END:
            self.accesses[operation, self.cpu.registers[PC], self.o7ffd & 7, address] += 1

    def __getitem__(self, address):
        self.observe(address, 'read')
        return super().__getitem__(address)

    def __setitem__(self, address, value):
        self.observe(address, 'write')
        super().__setitem__(address, value)


class ObservedCPU(Simulator):
    def run(self, *args, **kwargs):
        self.memory.recording = True
        try:
            return super().run(*args, **kwargs)
        finally:
            self.memory.recording = False


def make_cpu(memory, entry=0x6000):
    cpu = ObservedCPU(memory, {'PC': entry, 'SP': 0x5FFF, 'IY': 0x5C3A},
        config={'fast_ldir': False, 'fast_djnz': False})
    memory.cpu = cpu
    return cpu


def inspect_literal_domains():
    """Прямые абсолютные обращения с учётом ширины операнда и соседнего байта."""
    reports = ROOT / 'Tools/Disasm/Reports'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    neighboring = []
    candidates = []
    literals = []
    checked = 0
    for region in flow:
        for row in region['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            checked += 1
            operation = row['operation']
            item = dict(region=region['name'], pc=row['address'], slot=row['slot'],
                        offset=row['offset'], operation=operation)
            values = {int(value, 16) for value in re.findall(r'#([0-9A-F]{4})\b', operation)}
            if values.intersection(range(START, END)):
                literals.append(item)
            # Определение ширины именно абсолютного LD, адреса переходов сюда не входят.
            match = re.fullmatch(r'LD (A|HL|DE|BC|SP|IX|IY),\(#([0-9A-F]{4})\)', operation)
            direction = 'read'
            if not match:
                match = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|HL|DE|BC|SP|IX|IY)', operation)
                direction = 'write'
            if not match:
                continue
            register, address_hex = match.groups() if direction == 'read' else tuple(reversed(match.groups()))
            address = int(address_hex, 16)
            width = 1 if register == 'A' else 2
            addresses = [(address + byte) & 65535 for byte in range(width)]
            if set(addresses).intersection(range(START, END)):
                candidates.append(dict(**item, direction=direction, width=width, addresses=addresses))
            elif address == START - 1:
                neighboring.append(dict(**item, direction=direction, width=width, addresses=addresses))
    assert not candidates
    assert {(row['region'], row['pc'], row['width']) for row in neighboring} == {
        ('Action', pc, 1) for pc in (0x6FFC, 0x7013, 0x76D9, 0x76E6, 0x76FC, 0x7709, 0xE054)
    } | {('Controls', 0xCC38, 1)}
    assert literals == [dict(region='Station', pc=0x9B95, slot=4,
                            offset=0x3B95, operation='JR C,#9B98')]
    station_code = next(region['instructions'] for region in flow if region['name'] == 'Station')
    target = next(row for row in station_code if row['address'] == START)
    assert target['operation'] == 'LD (#9A99),A' and target['slot'] == 4
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(), original_instructions_checked=checked,
        watched_start=START, watched_end_exclusive=END, absolute_LD_overlap_candidates=candidates,
        neighboring_byte_accesses=neighboring, numeric_references_inside_range=literals,
        station_branch_target_instruction=target,
        preceding_word_access_would_be_included=True, wrapped_second_byte_considered=True,
        same_CPU_address_does_not_imply_same_loaded_owner=True,
        computed_addresses_block_copies_and_stack_accesses_exhausted=False,
        all_undecoded_or_generated_code_exhausted=False, STP_field_purposes_proved=False,
        CPU_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'ActionEyeLiteralDomainsInspection.json').write_text(
        json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print('EYE/STP: прямых абсолютных LD нет, восемь обращений к соседнему 9B97 однобайтовые.')


def inspect_adjacent_header_pointers():
    """Все ветви двух процедур, создающих ближайший нижний указатель #9B8D.

    Для HL учитывается страница H, для IY полный адрес. Это ограниченная
    проверка указанных источников указателя, а не всех косвенных обращений.
    """
    from collections import deque
    flow_bytes=(ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    flow=json.loads(flow_bytes)
    functions=json.loads((ROOT/'Tools/Disasm/Reports/Functions.json').read_bytes())
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    profiles=[]
    for owner in ('Action','ThreeD'):
        region=next(row for row in flow if row['name']==owner)
        for name,tracked in (('BuildRenderCoefficients','H'),('ComposeRenderMatrix','IY')):
            function=next(row for row in functions if row['region']==owner and row['name']==name)
            body=[row for row in region['instructions']
                  if row['slot']==function['slot'] and function['offset']<=row['offset']<function['end_offset']]
            by_pc={row['address']:row for row in body}
            assert body and body[0]['address']==function['address']
            for row in body:
                original=entries[row['slot']]['offset']+row['offset']
                raw=bytes.fromhex(row['hex'])
                assert raw==disk[original:original+len(raw)]
            pending=deque([(function['address'],None)])
            seen=set()
            reads=set()
            while pending:
                pc,value=pending.popleft()
                if (pc,value) in seen:
                    continue
                seen.add((pc,value))
                row=by_pc[pc]
                op=row['operation']
                # Запрет внешних получателей и неучтённых изменений отслеживаемой пары.
                assert not re.match(r'(CALL|RST|EX|EXX|LDIR|LDDR|LDI|LDD)\b',op),(owner,name,op)
                if tracked=='H':
                    match=re.fullmatch(r'LD (H|HL),#([0-9A-F]{2}|[0-9A-F]{4})',op)
                    if match:
                        register,number=match.groups()
                        value=int(number,16) if register=='H' else int(number,16)>>8
                    else:
                        assert not re.match(r'(?:LD|POP|INC|DEC) (?:H|HL)(?:,|$)',op),op
                        assert not re.match(r'(?:ADD|ADC|SBC) HL,',op),op
                        assert not re.match(r'(?:RLC|RRC|RL|RR|SLA|SRA|SLL|SRL) H$',op),op
                        assert not re.match(r'(?:SET|RES) [0-7],H$',op),op
                    if '(HL)' in op:
                        assert re.fullmatch(r'(?:BIT [0-7],|LD [A-Z]+,)\(HL\)',op),op
                        assert value in (0x98,0x99) or (pc==0xC99E and value==0x9B),op
                        reads.add((pc,op,value))
                else:
                    if op=='LD IY,#9B8D':
                        value=0x9B8D
                    elif 'IY' in op:
                        assert op=='BIT 0,(IY+#00)' and value==0x9B8D,op
                        reads.add((pc,op,value))
                # Обход обеих ветвей условных переходов без предположений о флагах.
                next_pc=pc+len(bytes.fromhex(row['hex']))
                branch=re.fullmatch(r'(JR|JP) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})',op)
                if branch:
                    target=int(branch[3],16)
                    assert target in by_pc,(owner,name,op)
                    pending.append((target,value))
                    if branch[2] is None:
                        continue
                elif op=='RET':
                    continue
                else:
                    assert not op.startswith(('JP ','JR ','DJNZ ')),op
                assert next_pc in by_pc,(owner,name,op)
                pending.append((next_pc,value))
            assert len({pc for pc,_ in seen})==len(body),(owner,name,'unvisited_instruction')
            profiles.append(dict(region=owner,function=name,path=function['path'],
                                 tracked_register=tracked,instructions_checked=len(body),
                                 control_states_checked=len(seen),
                                 indirect_reads=[dict(pc=pc,operation=op,page=value) if tracked=='H'
                                                 else dict(pc=pc,operation=op,address=value)
                                                 for pc,op,value in sorted(reads)]))
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],
                control_flow_sha256=sha256(flow_bytes).hexdigest(),profiles=profiles,
                all_conditional_paths_in_selected_procedures_checked=True,
                selected_9B8D_pointer_reads_overlap_EYE_STP=False,
                other_computed_pointers_and_block_copies_exhausted=False,
                STP_field_purposes_proved=False,CPU_executed=False,
                assembly_executed=False,native_execution=False)
    destination=ROOT/'Tools/Disasm/Reports/ActionEyeAdjacentHeaderPointersInspection.json'
    destination.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,procedures=len(profiles),
                         instructions=sum(row['instructions_checked'] for row in profiles),
                         report=destination.relative_to(ROOT).as_posix())))
    return report


def inspect_fixed_neighbor_transfers():
    """Точные диапазоны выбранных пересылок рядом с EYE/STP и таблицы параметров."""
    flow_bytes=(ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    regions={row['name']:row for row in json.loads(flow_bytes)}
    functions=json.loads((ROOT/'Tools/Disasm/Reports/Functions.json').read_bytes())
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    checked=set()

    def instruction(owner,pc):
        row=next(row for row in regions[owner]['instructions'] if row['address']==pc)
        original=entries[row['slot']]['offset']+row['offset']
        raw=bytes.fromhex(row['hex'])
        assert raw==disk[original:original+len(raw)]
        checked.add((owner,pc))
        return row

    def overlaps(start,length):
        return bool({(start+n)&65535 for n in range(length)} & set(range(START,END)))

    transfers=[]
    # Проверка постоянных начал, числа повторений и направления каждой выбранной пересылки.
    for owner,pc,source,target,length,unrolled in (
            ('Action',0x6A6E,0x9B6F,0x9B1E,9,True),
            ('Action',0x4215,0x9BBD,0x4000,0x1E1,False),
            ('Action',0x4235,0x4000,0x9BBD,0x1E1,False),
            ('Controls',0xDD00,0x9BBD,0x4000,0x200,False),
            ('StationExit',0x4237,0x4000,0x9BBD,0x200,False)):
        assert instruction(owner,pc)['operation']==f'LD HL,#{source:04X}'
        assert instruction(owner,pc+3)['operation']==f'LD DE,#{target:04X}'
        if unrolled:
            for n in range(length):
                assert instruction(owner,pc+6+2*n)['operation']=='LDI'
        else:
            assert instruction(owner,pc+6)['operation']==f'LD BC,#{length:04X}'
            assert instruction(owner,pc+9)['operation']=='LDIR'
        assert not overlaps(source,length) and not overlaps(target,length)
        transfers.append(dict(region=owner,prefix_pc=pc,source=source,target=target,
                              bytes=length,source_end_exclusive=source+length,
                              target_end_exclusive=target+length,
                              operation='nine_unconditional_LDI' if unrolled else 'LDIR'))

    function=next(row for row in functions if row['region']=='Action' and row['name']=='ApplyParameterSet')
    body=[row for row in regions['Action']['instructions']
          if row['slot']==function['slot'] and function['offset']<=row['offset']<function['end_offset']]
    pointer=None
    reads=[]
    expected_pc=function['address']
    # Проверка линейного обхода набора без уменьшения указателя или передачи управления.
    for row in body:
        pc=row['address']
        assert pc==expected_pc
        instruction('Action',pc)
        op=row['operation']
        if op=='LD HL,#9BA4':
            assert pointer is None
            pointer=0x9BA4
        elif op=='INC HL':
            pointer+=1
        elif op=='LD A,(HL)':
            assert pointer is not None and not overlaps(pointer,1)
            reads.append(dict(pc=pc,address=pointer))
        elif op=='RET':
            assert row is body[-1]
        else:
            assert re.fullmatch(r'LD \(#[0-9A-F]{4}\),A',op),op
        expected_pc+=len(bytes.fromhex(row['hex']))
    assert [row['address'] for row in reads]==list(range(0x9BA4,0x9BB3))
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],
                control_flow_sha256=sha256(flow_bytes).hexdigest(),
                original_instructions_checked=len(checked),transfers=transfers,
                parameter_set_reads=reads,selected_domains_overlap_EYE_STP=False,
                block_instructions_follow_original_forward_direction=True,
                all_project_transfers_exhausted=False,
                computed_addresses_stack_and_generated_code_exhausted=False,
                STP_field_purposes_proved=False,CPU_executed=False,
                assembly_executed=False,native_execution=False)
    destination=ROOT/'Tools/Disasm/Reports/ActionEyeFixedNeighborTransfersInspection.json'
    destination.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,transfers=len(transfers),parameter_reads=len(reads),
                         instructions=len(checked),report=destination.relative_to(ROOT).as_posix())))
    return report


def inspect_wide_vector_copy_aliases(*, upper_guard=False):
    """Чтения копировщика и проверки верхних слов для строк байтового счётчика.

    Документация ../../../Docs/ActionInputContextData.md#условные-чтения-через-широкие-векторы
    """
    from CheckMusic import get_registers
    from skoolkit.simutils import H, L, D, E, SP

    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    action = next(row for row in json.loads((reports / 'ControlFlow.json').read_bytes()) if row['name'] == 'Action')
    entry, stop = (0x6A29, 0x3FFF) if upper_guard else (0x6BFF, 0x6C19)
    code_start, code_end = (0x6A29, 0x6A6E) if upper_guard else (0x6BFF, 0x6C19)
    prefix = [row for row in action['instructions'] if code_start <= row['address'] < code_end]
    for row in prefix:
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
    if not upper_guard:
        assert sum(row['operation'] == 'LDI' for row in prefix) == 9
    memory = EyeMemory()
    flat = flat_action()
    for address in range(0x4000, 0x10000):
        memory[address] = flat[address]
    baseline = [bytes(bank) for bank in memory.banks]
    cpu = make_cpu(memory, entry)
    offsets = (0, 1, 2, 4, 5, 6, 8, 9, 10)
    hits = []
    for index in range(255):
        for bank in (0, 2, 5):
            memory.banks[bank][:] = baseline[bank]
        memory.accesses.clear()
        source = 0x9B27 + 12 * index
        if upper_guard:
            memory[0xBFFE], memory[0xBFFF] = 255, 63
        cpu.registers[:] = get_registers({'PC': entry, 'SP': 0xBFFE,
            'IY': source, 'BC': 65535}, None, False)
        for _ in range(128 if upper_guard else 32):
            if cpu.registers[PC] == stop:
                break
            cpu.run()
        else:
            raise AssertionError(('Не достигнут конец копирования', index))
        if upper_guard:
            expected = Counter()
            accepted = True
            for low in (2, 6, 10):
                expected.update(address for address in (source + low + 1, source + low)
                    if START <= address < END)
                word = memory[source + low] | memory[source + low + 1] << 8
                signed = word - 65536 if word & 32768 else word
                if not -60 <= signed <= 59:
                    accepted = False
                    break
            assert bool(cpu.registers[1] & 1) == accepted
            assert cpu.registers[SP] == 0xC000
        else:
            assert cpu.registers[SP] == 0xBFFE
            assert cpu.registers[H] * 256 + cpu.registers[L] == source + 11
            assert cpu.registers[D] * 256 + cpu.registers[E] == 0x9B27
            expected = Counter(source + offset for offset in offsets if START <= source + offset < END)
        actual = Counter()
        for (operation, pc, bank, address), count in memory.accesses.items():
            assert operation == 'read' and code_start <= pc < code_end
            actual[address] += count
        assert actual == expected, (index, actual, expected)
        if actual:
            hits.append(dict(row_index=index, source=source, minimum_caller_count=index + 1,
                addresses=sorted(actual), access_count=sum(actual.values())))
            if upper_guard:
                hits[-1]['guard_accepts_row'] = accepted
    assert [row['row_index'] for row in hits] == ([9] if upper_guard else [9, 10])
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        actual_LDI_prefix_profiles=255, declared_wide_vector_rows=6,
        hypothetical_byte_counter_range=[0, 255], source_base=0x9B27, source_stride=12,
        copied_offsets=list(offsets), prefix_entry=0x6BFF, stop_before_transform=0x6C19,
        copied_destination_range=[0x9B1E, 0x9B26], conditional_reading_rows=hits,
        EYE_STP_writes_observed=0, CPU_execution=True, caller_loop_executed=False,
        counts_10_and_11_game_reachability_proved=False,
        field_roles_established=False, global_unusedness_proved=False,
        IRQ_execution=False, assembly_executed=False, native_execution=False)
    report_name = 'ActionEyeWideVectorCopyAliasesVerification.json'
    if upper_guard:
        result.pop('actual_LDI_prefix_profiles')
        result.pop('copied_offsets')
        result.pop('copied_destination_range')
        result.pop('stop_before_transform')
        result.update(actual_upper_word_guard_profiles=255, upper_word_offsets=[2, 6, 10],
            upper_word_signed_interval=[-60, 59], entry=entry, prefix_entry=entry,
            stop_at_external_return=stop, early_rejection_read_domains_checked=True)
        report_name = 'ActionEyeWideVectorGuardAliasesVerification.json'
    (reports / report_name).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return result


def inspect_wide_vector_count_writer():
    """Зарегистрированный прямой писатель счётчика и все свёртки/числа шагов.

    Документация ../../../Docs/ActionInputContextData.md#диапазон-зарегистрированного-писателя-счётчика
    """
    from CheckControlsTextQueue import base_memory
    from CheckMusicGateTicks import Memory as FlatMemory
    from CheckMusic import get_registers, SP

    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    writers = []
    instruction_count = 0
    for region in json.loads((reports / 'ControlFlow.json').read_bytes()):
        for row in region['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            instruction_count += 1
            match = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|HL|DE|BC|SP|IX|IY)', row['operation'])
            if not match:
                continue
            address = int(match[1], 16)
            width = 1 if match[2] == 'A' else 2
            if address <= 0x688B < address + width:
                writers.append(dict(region=region['name'], pc=row['address'], operation=row['operation']))
    assert writers == [dict(region='Controls', pc=0xDE1D, operation='LD (#688B),A')]
    flat = flat_action()
    flat[0xC000:] = base_memory()[0xC000:]
    memory = FlatMemory(flat)
    assert memory[0x688B] == 0
    cpu = Simulator(memory)
    outcomes = Counter()
    cases = 0
    for folded in range(8):
        for control in range(256):
            # Зерно даёт каждый T, второй индекс и число шагов не меняют сохранённую свёртку.
            memory[0x9BC1:0x9BC6] = [folded, 0, 0, 0, control]
            memory[0xBFFE:0xC000] = [255, 63]
            cpu.registers[:] = get_registers({'PC': 0xDE10, 'SP': 0xBFFE, 'IY': 0x5C3A}, None, False)
            for _ in range(20000):
                if cpu.registers[PC] == 0xDE20:
                    break
                cpu.run()
            else:
                raise AssertionError(('Не достигнута запись индекса', folded, control))
            expected = max(folded - 1, 0)
            assert memory[0x688B] == expected and cpu.registers[SP] == 0xBFFE
            outcomes[expected] += 1
            cases += 1
    assert set(outcomes) == set(range(7)) and cases == 2048
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        original_instructions_checked=instruction_count, absolute_writers=writers,
        absolute_word_overlap_included=True, original_operand_value=0,
        CPU_profiles=cases, all_eight_folded_seed_values=True, all_256_control_bytes=True,
        actual_seed_classifier_and_word_random_executed=True,
        seed_words_fixture='X=T in 0..7, Y=0', complete_seed_pair_product_exhausted=False,
        expected_index_formula='max(T-1,0), T=(XH XOR XL XOR YH XOR YL) AND 7',
        observed_indices=dict(sorted(outcomes.items())), writer_output_interval=[0, 6],
        counts_10_and_11_produced_by_this_writer=False,
        indirect_block_generated_and_ROM_writers_excluded=False,
        full_game_reachability_proved=False, stop_after_index_store=0xDE20,
        remaining_parameter_table_builder_executed=False,
        IRQ_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'ActionWideVectorCountWriterVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return result


def inspect_relocated_wide_vector_count():
    """Исходный загрузочный префикс до завершения переноса ядра, без дисковых заглушек.

    Документация ../../../Docs/ActionInputContextData.md#исходный-байт-счётчика-при-релокации
    """
    from TraceFlight import Ports
    from skoolkit.simutils import SP

    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 17)
    raw = payload(17)
    assert raw == disk[entry['offset']:entry['offset'] + len(raw)]
    memory = Memory(out7ffd=0x10)
    for address, value in enumerate(raw, 0x6000):
        memory[address] = value
    cpu = Simulator(memory, {'PC': 0x6000, 'SP': 0x5FFF, 'IY': 0x5C3A},
        config={'fast_ldir': False, 'fast_djnz': False})
    ports = Ports(memory)
    cpu.set_tracer(ports)
    for steps in range(100000):
        pc = cpu.registers[PC]
        if pc == 0x420C:
            break
        assert pc != 0x3D13
        cpu.run()
    else:
        raise AssertionError('Не достигнут конец переноса ядра')
    source_offset = 0x23D + (0x688B - 0x6000)
    assert source_offset == 0xAC8 and raw[source_offset] == memory[0x688B] == 0
    copied = bytes(memory[address] for address in range(0x6000, 0x7F8F))
    assert copied == raw[0x23D:0x21CC]
    assert cpu.registers[SP] == 0xBFFE and memory.o7ffd == 0x18
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        original_ACTION_sha256=sha256(raw).hexdigest(), start=0x6000, stop=0x420C,
        CPU_steps=steps, relocated_source_start=0x623D, relocated_destination_start=0x6000,
        relocated_bytes=0x1F8F, entire_relocated_kernel_equal=True,
        counter_original_file_offset=source_offset, counter_source_address=0x6AC8,
        counter_destination_address=0x688B, counter_value_after_relocation=0,
        paging=ports.events, final_paging=memory.o7ffd, final_SP=cpu.registers[SP],
        original_bootstrap_and_relocation_executed=True, CPU_execution=True,
        disk_calls_executed=False, remaining_loader_executed=False,
        IRQ_execution=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ActionRelocatedWideVectorCountVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return result


def main(*, normal_interrupts=False):
    from skoolkit.simutils import IFF

    # Положительный контроль выполняет настоящий двухбайтовый читатель через IX.
    functions = json.loads((ROOT / 'Tools/Disasm/Reports/Functions.json').read_bytes())
    entry = next(r['address'] for r in functions if r['region'] == 'Action' and r['name'] == 'ReadWordFromIX')
    control = EyeMemory()
    put(control, 0, flat_action())
    control[0x5FFD], control[0x5FFE] = 255, 63
    cpu = make_cpu(control, entry)
    expected = Counter()
    for address in range(START, END):
        cpu.registers[8:10] = [address >> 8, address & 255]
        cpu.registers[12], cpu.registers[24] = 0x5FFD, entry
        cpu.run(start=entry, stop=0x3FFF)
        expected[address] += 1
        if address + 1 < END:
            expected[address + 1] += 1
    actual = Counter()
    for (operation, pc, bank, address), count in control.accesses.items():
        assert operation == 'read'
        actual[address] += count
    assert actual == expected and len(actual) == 9
    if normal_interrupts:
        # Положительный контроль использует исходную EI перед шумовым HALT и отдельный CPU.
        assert control[0x607A] == 0xFB and cpu.registers[IFF] == 0
        cpu.registers[PC] = 0x607A
        cpu.run()
        assert cpu.registers[IFF] == 1
    profiles = []
    for sentinel in (False, True):
        memory = EyeMemory()
        original = payload(17)
        put(memory, 0x6000, original)
        cpu = make_cpu(memory)
        injected = False
        snapshot = None
        after_flight_di = False
        instructions_after_di = 0
        executed_ei_sites = []

        def observe(frame, current, registers):
            nonlocal injected, snapshot, after_flight_di, instructions_after_di
            if normal_interrupts:
                pc = registers[PC]
                if pc == 0xA82D:
                    after_flight_di = True
                elif after_flight_di:
                    assert registers[IFF] == 0, (frame, hex(pc), registers[IFF])
                    instructions_after_di += 1
                    if current[pc] == 0xFB:
                        executed_ei_sites.append(pc)
            if registers[PC] == 0xA85E and snapshot is None:
                snapshot = bytes(current[a] for a in range(START, END))
                if sentinel:
                    for i, address in enumerate(range(START, END)):
                        current[address] = (0x35 + i * 29) & 255
                    injected = True

        with redirect_stdout(StringIO()):
            flight = trace_flight(['--verify-flight-cycle', '--frames', '65'],
                boot_simulator=cpu, save_reports=False, instruction_observer=observe)
        assert flight['complete_frame_returns'] == 64
        assert snapshot is not None and injected == sentinel
        rows = [dict(operation=op, pc=pc, execution_bank=bank, physical_bank=2,
                     address=address, count=count)
                for (op, pc, bank, address), count in sorted(memory.accesses.items())]
        # Проверка сохранения исходных либо искусственно заданных байтов после всех кадров.
        final_values = bytes(memory[a] for a in range(START, END))
        expected_values = bytes((0x35 + i * 29) & 255 for i in range(9)) if sentinel else snapshot
        assert final_values == expected_values
        profiles.append(dict(artificial_values_injected=sentinel,
            values_before_first_frame_hex=snapshot.hex(), complete_frame_returns=64,
            accesses=rows, final_values_hex=final_values.hex()))
        if normal_interrupts:
            assert after_flight_di and instructions_after_di > 0 and not executed_ei_sites
            profiles[-1].update(IFF1_zero_at_every_observed_instruction_after_DI=True,
                observed_instructions_after_DI=instructions_after_di, executed_EI_sites=executed_ei_sites)
        print('Eye profile', sentinel, '64 frames, watched events', sum(r['count'] for r in rows), flush=True)
    result = dict(passed=True, original_action_sha256=sha256(payload(17)).hexdigest(),
        watched_addresses=list(range(START, END)), positive_control_real_IX_reader=entry,
        positive_control_reads_by_address=dict(actual), CPU_accesses_only=True,
        profiles=profiles, no_keys=True, trdos_substituted=True,
        irq_injected=False, all_game_paths_exhausted=False,
        original_STP_purpose_proved=False, assembly_executed=False, native_execution=False)
    report_name = 'ActionEyeAccessesVerification.json'
    if normal_interrupts:
        # Только зарегистрированные полётные области, исходные байты сайтов управления IFF сверены с TRD.
        disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
        manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
        assert sha256(disk).hexdigest() == manifest['sha256']
        entries = {row['slot']: row for row in manifest['entries']}
        sites = []
        for region in json.loads((ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()):
            if region['name'] not in {'ActionBoot', 'Action', 'Controls', 'ThreeD', 'Voxel'}:
                continue
            for row in region['instructions']:
                if row['operation'] not in {'DI', 'EI', 'RETN', 'RETI'}:
                    continue
                raw = bytes.fromhex(row['hex'])
                offset = entries[row['slot']]['offset'] + row['offset']
                assert disk[offset:offset + len(raw)] == raw
                sites.append(dict(region=region['name'], pc=row['address'], operation=row['operation']))
        assert [(row['region'], row['pc']) for row in sites if row['operation'] == 'EI'] == [('Action', 0x607A)]
        assert not any(row['operation'] in {'RETN', 'RETI'} for row in sites)
        result.update(normal_flight_interrupt_state_checked=True,
            normal_maskable_IRQ_blocked_by_IFF1_in_profiles=True,
            original_EI_positive_control_sets_IFF1=True, registered_interrupt_control_sites=sites,
            original_disk_sha256=sha256(disk).hexdigest(),
            unregistered_and_generated_instruction_paths_excluded=False,
            NMI_excluded=True, all_other_game_paths_exhausted=False)
        report_name = 'ActionEyeNormalFlightInterruptVerification.json'
    (ROOT / 'Tools/Disasm/Reports' / report_name).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Completed two original flight profiles; no semantic unusedness claim.')
    return result


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--literal-domains-only', action='store_true')
    if parser.parse_args().literal_domains_only:
        inspect_literal_domains()
    else:
        main()
