"""Границы обращений ROM IM 1 при штатной рамке шумового HALT."""
from hashlib import sha256
from copy import deepcopy
import json
from pathlib import Path
import re

from Analyze import decoder
from CheckActionNoiseExit import ACTION_TAIL, NOISE_DI, NOISE_HALT, ROM48, ROM128, ROOT, flat_action


NOISE_ENTRY_SP = 0xBFFC
HALT_SP = NOISE_ENTRY_SP - 2
TAIL_START = 0xFFE0
INDEXED_IY = {0x0045: 0x40, 0x02FC: 7, 0x02FF: 1, 0x030B: 1, 0x035A: 0x30, 0x3870: 1}
IY_WRITERS = {0x0045, 0x030B}

# Диапазоны включают обе границы. Порты с (C) не обращаются к памяти.
OTHER_INDIRECT = (
    ('HL', (0x5C00, 0x5C07), (0x02C6, 0x02CB, 0x02CF, 0x02DF, 0x02E6, 0x02E9,
                              0x02EE, 0x02F2, 0x02F4, 0x02FA, 0x0307, 0x0311,
                              0x0314, 0x0319, 0x031B, 0x3A52, 0x3A56, 0x3A5C,
                              0x3A60, 0x3A71, 0x3A78, 0x3A7B, 0x3A80, 0x3A84,
                              0x3A86, 0x3A8E, 0x3A93, 0x3A9F, 0x3AA2, 0x3AA9, 0x3AAB)),
    ('HL', (0x0205, 0x022B), (0x0330,)),
    ('HL', (0x01EB, 0x0328), (0x034D,)),
    ('IX', (0x5B88, 0x5B8A), (0x39C3, 0x39D9, 0x39F0)),
    ('HL', (0x3A3F, 0x3A41), (0x39F3,)),
    ('HL', (0x5C3B, 0x5C3B), (0x3A9B,)),
    ('HL', (0x5B66, 0x5B66), (0x3AB2, 0x3AE1)),
    ('HL', (0x3B13, 0x3C24), (0x3B10,)),
)
INDIRECT_REGISTER = re.compile(r'\((HL|DE|BC|SP|IX|IY)(?:[+-]#[0-9A-F]+)?\)')
DIRECT_BRANCH = re.compile(r'(JP|JR|CALL|DJNZ) (?:(\w+),)?#([0-9A-F]+)')
BLOCK_MEMORY = {
    'LDI', 'LDIR', 'LDD', 'LDDR', 'CPI', 'CPIR', 'CPD', 'CPDR', 'INI', 'INIR',
    'IND', 'INDR', 'OUTI', 'OTIR', 'OUTD', 'OTDR', 'RLD', 'RRD',
}


def walk_irq(rom):
    dis = decoder(rom + bytes(0x10000 - len(rom)))
    pending = [(0x0038, (NOISE_DI,))]
    seen, instructions, exits = set(), {}, set()
    max_words = 0
    while pending:
        pc, stack = state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        max_words = max(max_words, len(stack))
        if pc == NOISE_DI:
            exits.add(stack)
            continue
        assert pc < len(rom)
        instruction = instructions.get(pc)
        if instruction is None:
            instruction = instructions[pc] = dis.disassemble(pc, pc + 1, 'h')[0]
        operation = instruction.operation
        next_pc = pc + len(instruction.bytes)
        if branch := DIRECT_BRANCH.fullmatch(operation):
            mnemonic, condition, address = branch.groups()
            pending.append((int(address, 16), stack + (next_pc,) if mnemonic == 'CALL' else stack))
            if condition or mnemonic == 'DJNZ':
                pending.append((next_pc, stack))
        elif operation == 'RET' or operation.startswith('RET '):
            assert stack and isinstance(stack[-1], int), (pc, stack)
            pending.append((stack[-1], stack[:-1]))
            if operation != 'RET':
                pending.append((next_pc, stack))
        elif operation.startswith('PUSH '):
            pending.append((next_pc, stack + (operation[5:],)))
        elif operation.startswith('POP '):
            assert stack and stack[-1] == operation[4:], (pc, stack)
            pending.append((next_pc, stack[:-1]))
        else:
            assert not operation.startswith(('RST', 'JP', 'JR', 'CALL', 'DJNZ', 'DB', 'HALT', 'RET'))
            assert 'SP' not in operation
            pending.append((next_pc, stack))
    assert exits == {()}
    return instructions, len(seen), max_words


def check_rom(path, action, *, extended):
    rom = Path(path).read_bytes()
    digest = sha256(rom).hexdigest()
    # Границы OTHER_INDIRECT сверены по этим версиям ROM.
    assert digest == ('8d93c3342321e9d1e51d60afcd7d15f6a7afd978c231b43435a7c0757c60b9a3' if extended else
                      'd55daa439b673b0e3f5897f99ac37ecb45f974d1862b4dadb85dec34af99cb42')
    instructions, states, max_words = walk_irq(rom)
    assert (len(instructions), states, max_words) == ((564, 975, 16) if extended else (193, 194, 8))
    operations = {pc: item.operation for pc, item in instructions.items()}
    assert {pc for pc, op in operations.items() if op == 'EI'} == {0x0051}
    assert operations[0x0052] == 'RET'
    assert not BLOCK_MEMORY.intersection(operations.values())
    assert {pc for pc, op in operations.items() if op.startswith('OUT ')} == (
        {0x3888, 0x388E, 0x3899, 0x389C, 0x38A2} if extended else set()
    )
    assert {pc for pc, op in operations.items() if 'IY' in op} == (
        INDEXED_IY.keys() if extended else INDEXED_IY.keys() - {0x3870}
    )

    words = [int.from_bytes(rom[0x10FE + seed:0x1100 + seed], 'little') for seed in range(256)]
    words.append(0x5C3A)
    stack_bottom = HALT_SP - max_words * 2
    iy_rows, other_rows, absolute_rows = [], [], []
    covered = set()
    for pc, offset in INDEXED_IY.items():
        if pc not in operations:
            continue
        assert f'(IY+#{offset:02X})' in operations[pc]
        effective = {(iy + offset) & 0xFFFF for iy in words}
        if pc in IY_WRITERS:
            assert effective.isdisjoint(range(stack_bottom, 0xC000))
        iy_rows.append(dict(pc=pc, offset=offset, distinct_addresses=len(effective),
                            effective_addresses=sorted(effective),
                            max_address=max(effective), writes=pc in IY_WRITERS))
        covered.add(pc)
    for register, bounds, sites in OTHER_INDIRECT:
        if not extended:
            sites = tuple(pc for pc in sites if pc < 0x3800)
        if not sites:
            continue
        for pc in sites:
            assert INDIRECT_REGISTER.search(operations[pc])[1] == register
        assert bounds[1] < stack_bottom
        other_rows.append(dict(register=register, addresses_inclusive=bounds, pcs=sites))
        covered.update(sites)
    indirect = {pc for pc, op in operations.items() if INDIRECT_REGISTER.search(op)}
    assert covered == indirect
    for pc, op in operations.items():
        if address := re.search(r'\(#([0-9A-F]{4})\)', op):
            absolute_rows.append(dict(pc=pc, address=int(address[1], 16)))
    assert max(row['address'] + 1 for row in absolute_rows) < stack_bottom
    assert max(row['max_address'] for row in iy_rows) == 0xFF7E < TAIL_START
    letter_rows = sorted({(iy + 1, iy + 0x30) for iy in words if ACTION_TAIL <= iy + 0x30 < 0x10000})
    assert len(letter_rows) == 14 and all(action[flag] == 0 for flag, _ in letter_rows)
    increment_addresses = {(iy + INDEXED_IY[0x0045]) & 0xFFFF for iy in words}
    enabled_by_rom_increment = [(flag, target) for flag, target in letter_rows if flag in increment_addresses]
    assert enabled_by_rom_increment == [(0xFD7C, 0xFDAB)]
    # Проверка трёх соседних байтов, байтовый INC не переносит запись на следующую ячейку.
    adjacent = []
    for address in (0xFE63, 0xFE64, 0xFE65):
        readers = [row['pc'] for row in iy_rows if address in row['effective_addresses']]
        writers = [row['pc'] for row in iy_rows if row['writes'] and address in row['effective_addresses']]
        sources = [dict(pc=pc, R=seed, IY=iy, reads_ROM_word_at=0x10FE + seed)
                   for pc in readers for seed, iy in enumerate(words[:256])
                   if ((iy + INDEXED_IY[pc]) & 65535) == address]
        assert all(((words[-1] + offset) & 65535) != address for offset in INDEXED_IY.values())
        assert all(not first <= address <= last for _, (first, last), _ in OTHER_INDIRECT)
        assert address < stack_bottom or address >= HALT_SP
        assert all(address not in (row['address'], row['address'] + 1) for row in absolute_rows)
        adjacent.append(dict(address=address, original_byte=action[address],
                             possible_indexed_readers=readers, possible_indexed_writers=writers,
                             ROM_word_sources=sources,
                             other_irq_addressing_excluded=True))
    assert [row['possible_indexed_readers'] for row in adjacent] == [[0x0045], [], [0x02FC]]
    assert [row['possible_indexed_writers'] for row in adjacent] == [[0x0045], [], []]
    assert [[(source['pc'], source['R'], source['IY']) for source in row['ROM_word_sources']]
            for row in adjacent] == [[(0x0045, 0xB3, 0xFE23)], [], [(0x02FC, 0x6C, 0xFE5E)]]
    return dict(rom=Path(path).name, sha256=digest, instructions=len(instructions),
                control_states=states, stack_bytes_including_irq_pc=2 * max_words, stack_bottom=stack_bottom,
                iy_accesses=iy_rows, other_indirect_accesses=other_rows, absolute_accesses=absolute_rows,
                letter_flag_and_target_candidates=letter_rows, letter_pair_enabled_by_rom_increment=enabled_by_rom_increment,
                adjacent_fe63_fe64_fe65=adjacent,
                returns_to_noise_di_with_restored_sp=True)


def target_accesses(profile, address):
    """Консервативные обращения к одному байту, включая чтения и второй байт слова."""
    indexed = [row['pc'] for row in profile['iy_accesses']
               if address in row['effective_addresses']]
    indirect = [pc for row in profile['other_indirect_accesses']
                if row['addresses_inclusive'][0] <= address <= row['addresses_inclusive'][1]
                for pc in row['pcs']]
    absolute = [row['pc'] for row in profile['absolute_accesses']
                if address in (row['address'], (row['address'] + 1) & 0xFFFF)]
    # Проверка включает всю консервативную рамку, а не только адреса отдельных PUSH.
    stack = profile['stack_bottom'] <= address < HALT_SP
    return dict(address=address, indexed_pcs=indexed, other_indirect_pcs=indirect,
                absolute_pcs=absolute, stack_access_possible=stack,
                access_possible=bool(indexed or indirect or absolute or stack))


def main():
    from InspectRenderHeaderAbsoluteAccesses import absolute_operand

    action = flat_action()
    assert bytes(action[0x606C:NOISE_DI + 1]) == bytes.fromhex(
        'C5 11 00 80 ED 5F 6F 26 05 01 00 0C ED B0 FB 76 F3'
    )
    assert action[NOISE_HALT] == 0x76
    profiles = [check_rom(ROM48, action, extended=False), check_rom(ROM128[1], action, extended=True)]
    # Проверка обоих байтов длины, отсутствие числового адреса исключает любой банк.
    for profile in profiles:
        profile['temporary_module_length_accesses'] = [target_accesses(profile, address)
                                                       for address in (0xDB01, 0xDB02)]
        assert not any(row['access_possible'] for row in profile['temporary_module_length_accesses'])
        # Контроль обнаружения индексной записи, абсолютного слова и рамки стека.
        assert target_accesses(profile, profile['iy_accesses'][0]['effective_addresses'][0])['access_possible']
        assert target_accesses(profile, profile['absolute_accesses'][0]['address'] + 1)['access_possible']
        assert target_accesses(profile, profile['stack_bottom'])['stack_access_possible']
        # Контроль ложного отрицания, каждая разновидность адреса отдельно достигает DB01.
        for addressing in ('indexed', 'indirect', 'absolute_word'):
            candidate = deepcopy(profile)
            if addressing == 'indexed':
                candidate['iy_accesses'][0]['effective_addresses'].append(0xDB01)
            elif addressing == 'indirect':
                candidate['other_indirect_accesses'][0]['addresses_inclusive'] = (0xDB01, 0xDB02)
            else:
                candidate['absolute_accesses'][0]['address'] = 0xDB00
            assert target_accesses(candidate, 0xDB01)['access_possible'], addressing
    reports = ROOT / 'Tools/Disasm/Reports'
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    absolute_adjacent = []
    checked_instructions = 0
    for region in json.loads(flow_bytes):
        for row in region['instructions']:
            checked_instructions += 1
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            decoded = absolute_operand(raw)
            if decoded is None:
                continue
            _, address, width = decoded
            if any(0xFE63 <= ((address + i) & 65535) <= 0xFE65 for i in range(width)):
                absolute_adjacent.append((region['name'], row['address'], row['operation']))
    assert checked_instructions == 50959 and not absolute_adjacent
    assert absolute_operand(bytes.fromhex('2A62FE')) == ('read', 0xFE62, 2)

    report = dict(passed=True, profiles=profiles, noise_entry_sp=NOISE_ENTRY_SP, noise_halt_sp=HALT_SP,
                  original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
                  checked_registered_instructions=checked_instructions,
                  registered_absolute_accesses_to_FE63_FE65=absolute_adjacent,
                  tail_start=TAIL_START,
                  all_conditional_control_outcomes_followed=True, all_noise_iy_words_enumerated=True,
                  rom_irq_tail_access_possible_with_verified_frame=False,
                  rom_irq_temporary_module_length_access_possible_with_verified_frame=False,
                  all_game_irq_handlers_and_stack_frames_proved=False,
                  whole_game_tail_role_proved=False, native_execution=False, assembly_executed=False)
    (ROOT / 'Tools/Disasm/Reports/ActionNoiseIrqAddressDomainVerification.json').write_text(
        json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print('Сверены графы, стеки и адреса доступа ROM 48K и ROM 128K при шумовом IRQ.')


def qualify_rom128_irq_output_ports():
    """Значения BC перед OUT, ../../../Docs/ActionNoiseExit.md#статические-адреса-пяти-out-обработчика."""
    rom=Path(ROM128[1]).read_bytes()
    assert sha256(rom).hexdigest()=='8d93c3342321e9d1e51d60afcd7d15f6a7afd978c231b43435a7c0757c60b9a3'
    instructions,_,_=walk_irq(rom)
    assert not BLOCK_MEMORY.intersection(row.operation for row in instructions.values())
    positions={name:index for index,name in enumerate('BCDE')}
    pending=[(0x0038,(None,)*4,(('return',NOISE_DI),))]
    visited=set();ports={};exits=0
    # Обход с константами BC/DE и сохранёнными значениями слов на CPU-стеке.
    while pending:
        pc,values,stack=state=pending.pop()
        if state in visited:continue
        visited.add(state);assert len(visited)<100000
        if pc==NOISE_DI:
            assert not stack;exits+=1;continue
        assert pc in instructions
        row=instructions[pc];op=row.operation;next_pc=pc+len(row.bytes)
        registers=list(values)
        if op.startswith('OUT '):
            assert op in ('OUT (C),A','OUT (C),L')
            assert registers[0] in (0xFF,0xBF) and registers[1]==0xFD,(hex(pc),op,registers)
            port=registers[0]*256+registers[1]
            ports.setdefault(pc,set()).add(port)
        if op.startswith('PUSH '):
            pair=op[5:]
            saved=tuple(registers[positions[reg]] for reg in pair) if pair in ('BC','DE') else ()
            pending.append((next_pc,tuple(registers),stack+((pair,saved),)))
            continue
        if op.startswith('POP '):
            pair=op[4:];assert stack and stack[-1][0]==pair
            if pair in ('BC','DE'):
                for reg,value in zip(pair,stack[-1][1]):registers[positions[reg]]=value
            pending.append((next_pc,tuple(registers),stack[:-1]))
            continue
        if op=='RET' or op.startswith('RET '):
            assert stack and stack[-1][0]=='return'
            pending.append((stack[-1][1],tuple(registers),stack[:-1]))
            if op!='RET':pending.append((next_pc,tuple(registers),stack))
            continue
        # Неизвестный результат операции консервативно снимает константу регистра.
        single=re.fullmatch(r'LD ([BCDE]),(.+)',op)
        pair=re.fullmatch(r'LD (BC|DE),(.+)',op)
        if single:
            destination,source=single.groups()
            if source in positions:value=registers[positions[source]]
            elif re.fullmatch(r'#[0-9A-F]{2}',source):value=int(source[1:],16)
            else:value=None
            registers[positions[destination]]=value
        elif pair:
            destination,source=pair.groups()
            value=int(source[1:],16) if re.fullmatch(r'#[0-9A-F]{4}',source) else None
            registers[positions[destination[0]]]=None if value is None else value>>8
            registers[positions[destination[1]]]=None if value is None else value&255
        elif op in ('EX DE,HL','EXX'):
            for reg in ('BCDE' if op=='EXX' else 'DE'):registers[positions[reg]]=None
        elif op.startswith('DJNZ '):registers[0]=None
        elif change:=re.fullmatch(r'(?:INC|DEC|RLC|RRC|RL|RR|SLA|SRA|SLL|SRL|IN) ([BCDE])(?:,.*)?',op):
            registers[positions[change[1]]]=None
        elif change:=re.fullmatch(r'(?:SET|RES) [0-7],([BCDE])',op):
            registers[positions[change[1]]]=None
        elif op in ('INC BC','DEC BC','INC DE','DEC DE'):
            for reg in op[-2:]:registers[positions[reg]]=None
        values=tuple(registers)
        branch=DIRECT_BRANCH.fullmatch(op)
        if branch:
            mnemonic,condition,address=branch.groups()
            pending.append((int(address,16),values,stack+(('return',next_pc),) if mnemonic=='CALL' else stack))
            if not condition and mnemonic!='DJNZ':continue
        pending.append((next_pc,values,stack))
    assert set(ports)=={0x3888,0x388E,0x3899,0x389C,0x38A2} and exits
    assert ports[0x389C]=={0xBFFD}
    assert all(addresses=={0xFFFD} for pc,addresses in ports.items() if pc!=0x389C)
    assert all(port&0x8002 for addresses in ports.values() for port in addresses)
    selectors={0x3888:7,0x388E:14,0x3899:14,0x38A2:14}
    # Непосредственная загрузка A предшествует каждому выбору регистра AY без обходящего входа.
    for pc,value in selectors.items():
        assert instructions[pc-2].operation==f'LD A,#{value:02X}'
        for row in instructions.values():
            branch=DIRECT_BRANCH.fullmatch(row.operation)
            assert not branch or int(branch[3],16)!=pc
            assert not row.operation.startswith('CALL ') or row.address+len(row.bytes)!=pc
    report=dict(passed=True,rom=Path(ROM128[1]).name,rom_sha256=sha256(rom).hexdigest(),
        original_irq_graph_instructions=len(instructions),abstract_states=len(visited),
        initial_BC_DE_unknown=True,all_conditions_both_followed=True,
        push_pop_BC_DE_values_preserved=True,
        ports=[dict(pc=pc,operation=instructions[pc].operation,possible_ports=sorted(addresses),
                    output_value=selectors.get(pc),value_register='L' if pc==0x389C else 'A')
               for pc,addresses in sorted(ports.items())],
        no_output_to_7FFD=True,no_output_matching_7FFD_decode_mask_8002=True,
        scope='Граф IRQ неизменной ROM 128-1 со штатной неперекрывающейся рамкой стека. Неизвестные результаты снимают константы BC/DE, флаги не ограничивают ветви. Адреса OUT доказаны, значения входа AY, достижимость ветвей и нативная периферия не проверены.',
        CPU_executed=False,assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ActionNoiseRom128IrqOutputPortsInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2));return report


def inspect_model_offset_aliases():
    """ModelOffset не адресуется шумовым IRQ, ../../../Docs/ActionObjectStreamStorage.md#modeloffset-и-шумовой-irq."""
    action=flat_action()
    profiles=[]
    qualification=qualify_rom128_irq_output_ports()
    for path,extended in ((ROM48,False),(ROM128[1],True)):
        profile=check_rom(path,action,extended=extended)
        if extended:assert qualification['rom_sha256']==profile['sha256']
        # Проверка всех обычных записей и физической записи-маркера.
        targets=[target_accesses(profile,0xA100+64*record+6) for record in range(26)]
        assert all(not row['access_possible'] for row in targets)
        # Положительные контроли фактического индексного адреса и нижней границы рамки.
        indexed_control=profile['iy_accesses'][0]['effective_addresses'][0]
        assert target_accesses(profile,indexed_control)['access_possible']
        assert target_accesses(profile,profile['stack_bottom'])['stack_access_possible']
        profiles.append(dict(rom=profile['rom'],rom_sha256=profile['sha256'],
            original_irq_graph_instructions=profile['instructions'],
            stack_bottom=profile['stack_bottom'],stack_top_exclusive=HALT_SP,
            model_offset_accesses=targets,all_256_noise_IY_values_and_initial_system_IY=True,
            indexed_and_stack_positive_controls_passed=True))
    report=dict(passed=True,profiles=profiles,physical_record_count=26,field_offset=6,
        same_field_in_EndMarker_included=True,ROM128_output_ports_qualified=True,
        output_port_report='Tools/Disasm/Reports/ActionNoiseRom128IrqOutputPortsInspection.json',
        scope='Исходные ROM 48K/128-1, графы и адресные границы CheckActionNoiseIrqAddressDomain, штатная рамка шумового HALT. Исключены обращения к ModelOffset из этих обработчиков, не другие игровые писатели, иные рамки, изменённые ROM или код игры.',
        natural_odd_ModelOffset_globally_excluded=False,
        CPU_executed=False,assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ActionNoiseIrqModelOffsetAliasesInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('В обеих ROM шумовой IRQ не адресует 26 физических ModelOffset при проверенной рамке.')
    return report


def inspect_queue_skipped_bytes():
    """Байты 01/02 очереди, ../../../Docs/ActionRenderQueueInsert.md#шумовой-rom-irq-и-байты-очереди."""
    action = flat_action()
    reports = ROOT / 'Tools/Disasm/Reports'
    port_path = reports / 'ActionNoiseRom128IrqOutputPortsInspection.json'
    old_path = reports / 'ActionNoiseIrqModelOffsetAliasesInspection.json'
    prior = {path: path.read_bytes() for path in (port_path, old_path)}
    ports = json.loads(prior[port_path])
    assert ports['passed'] and ports['no_output_matching_7FFD_decode_mask_8002']
    # Оба виртуальных окна проверяются независимо от текущего верхнего номера страницы.
    canonical = sorted(0x8F00 + 14 * node + field for node in range(18) for field in (1, 2))
    targets = sorted(canonical + [address + 0x4000 for address in canonical])
    profiles = []
    for path, extended in ((ROM48, False), (ROM128[1], True)):
        profile = check_rom(path, action, extended=extended)
        if extended:
            assert ports['rom_sha256'] == profile['sha256']
        possible = [row for address in targets if (row := target_accesses(profile, address))['access_possible']]
        assert not possible
        # Контроли индексного, другого косвенного, абсолютного словного и стекового адресов.
        indexed = profile['iy_accesses'][0]['effective_addresses'][0]
        indirect = profile['other_indirect_accesses'][0]['addresses_inclusive'][0]
        absolute = (profile['absolute_accesses'][0]['address'] + 1) & 65535
        for address in (indexed, indirect, absolute, profile['stack_bottom']):
            assert target_accesses(profile, address)['access_possible']
        profiles.append(dict(rom=profile['rom'], rom_sha256=profile['sha256'],
            original_irq_graph_instructions=profile['instructions'],
            control_states=profile['control_states'],
            stack_bottom=profile['stack_bottom'], stack_top_exclusive=HALT_SP,
            queue_byte_access_candidates=possible,
            all_256_noise_IY_values_and_initial_system_IY=True,
            positive_controls=[indexed, indirect, absolute, profile['stack_bottom']]))
    assert all(path.read_bytes() == content for path, content in prior.items())
    result = dict(passed=True, canonical_queue_bytes=canonical, both_window_addresses=targets,
        profiles=profiles, physical_node_count=18, skipped_offsets=[1, 2],
        indexed_other_indirect_absolute_word_and_stack_domains_checked=True,
        ROM128_port_report_reused='Tools/Disasm/Reports/ActionNoiseRom128IrqOutputPortsInspection.json',
        reused_port_report_sha256=sha256(prior[port_path]).hexdigest(),
        prior_reports_preserved=True, requires_original_ROM_and_valid_noise_HALT_stack=True,
        nested_or_other_IRQ_frames_exhausted=False, other_game_consumers_exhausted=False,
        global_unusedness_proved=False, CPU_executed=False, assembly_executed=False,
        native_execution=False)
    (reports / 'ActionNoiseIrqQueueSkippedBytesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return result


def inspect_bank2_access_domain():
    """Полный консервативный домен банка 2 в исходном шумовом ROM IRQ.

    Документация: ../../../Docs/ActionNoiseExit.md#полный-адресный-домен-irq-в-фиксированном-банке-2
    """
    action=flat_action()
    port_path=ROOT/'Tools/Disasm/Reports/ActionNoiseRom128IrqOutputPortsInspection.json'
    port_bytes=port_path.read_bytes()
    ports=json.loads(port_bytes)
    assert ports['passed'] and ports['no_output_matching_7FFD_decode_mask_8002']
    profiles=[]
    common_nonstack=None
    for path,extended in ((ROM48,False),(ROM128[1],True)):
        profile=check_rom(path,action,extended=extended)
        if extended:
            assert profile['sha256']==ports['rom_sha256']
        indexed=set()
        sites=[]
        for row in profile['iy_accesses']:
            addresses=sorted(address for address in row['effective_addresses']
                             if 0x8000<=address<0xC000)
            indexed.update(addresses)
            sites.append(dict(pc=row['pc'],offset=row['offset'],writes=row['writes'],
                              possible_fixed_bank2_addresses=addresses))
        # Построение объединения по формам адресации независимо от проверки отдельного адреса.
        others={address for row in profile['other_indirect_accesses']
                for address in range(row['addresses_inclusive'][0],row['addresses_inclusive'][1]+1)
                if 0x8000<=address<0xC000}
        absolute={address for row in profile['absolute_accesses']
                  for address in (row['address'],(row['address']+1)&65535)
                  if 0x8000<=address<0xC000}
        stack=set(range(profile['stack_bottom'],HALT_SP))
        union=indexed|others|absolute|stack
        # Проверка каждого из 16384 адресов фиксированного банка 2 вторым способом.
        per_byte={address for address in range(0x8000,0xC000)
                  if target_accesses(profile,address)['access_possible']}
        assert union==per_byte and not others and not absolute
        assert indexed.isdisjoint(stack) and len(indexed)==76
        if common_nonstack is None:
            common_nonstack=indexed
        else:
            assert indexed==common_nonstack
        assert {0xA72C,0xA732,0xA75B,0xA76B}<=indexed
        assert indexed.isdisjoint(range(0x9D25,0x9D30))
        profiles.append(dict(rom=profile['rom'],rom_sha256=profile['sha256'],
                             instructions=profile['instructions'],control_states=profile['control_states'],
                             conservative_CPU_address_count=len(union),nonstack_address_count=len(indexed),
                             conservative_stack_range=[profile['stack_bottom'],HALT_SP],
                             indexed_sites=sites))
    assert port_path.read_bytes()==port_bytes
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    digest=sha256(disk).hexdigest()
    assert digest=='55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    return dict(passed=True,original_disk_sha256=digest,fixed_bank=2,
                checked_CPU_range=[0x8000,0xC000],checked_addresses_per_ROM=16384,
                common_nonstack_addresses=sorted(common_nonstack),profiles=profiles,
                reused_port_report=port_path.relative_to(ROOT).as_posix(),
                reused_port_report_sha256=sha256(port_bytes).hexdigest(),
                all_256_noise_IY_values_and_initial_system_IY=True,
                requires_original_ROM_and_valid_noise_HALT_stack=True,
                candidates_are_not_proof_of_native_branch_execution=True,
                other_game_writers_or_IRQ_profiles_exhausted=False,
                CPU_executed=False,assembly_executed=False,native_execution=False)


def inspect_fixed_ram_targets(addresses,bank):
    """Исключение заданных байтов фиксированного банка 2 либо 5 из домена шумового ROM IRQ.

    Документация: ../../../Docs/AuxiliaryMapPoints.md#перенесённые-коды-карты-и-шумовой-rom-irq
    Документация: ../../../Docs/ActionInputContextData.md#шумовой-rom-irq-и-счётчик-широких-векторов
    """
    fixed=list(addresses)
    assert fixed and len(set(fixed))==len(fixed)
    assert bank in (2,5)
    first,last=(0x8000,0xC000) if bank==2 else (0x4000,0x8000)
    assert all(isinstance(address,int) and first<=address<last for address in fixed)
    action=flat_action()
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    disk_hash=sha256(disk).hexdigest()
    assert disk_hash=='55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    port_path=reports/'ActionNoiseRom128IrqOutputPortsInspection.json'
    port_bytes=port_path.read_bytes()
    ports=json.loads(port_bytes)
    assert ports['passed'] and ports['no_output_matching_7FFD_decode_mask_8002']
    profiles=[]
    for path,extended in ((ROM48,False),(ROM128[1],True)):
        profile=check_rom(path,action,extended=extended)
        if extended:
            assert profile['sha256']==ports['rom_sha256']
        # Проверка всех форм адресации и всей консервативной рамки стека.
        hits=[row for address in fixed
              if (row:=target_accesses(profile,address))['access_possible']]
        assert not hits, hits
        # Положительные контроли для индексного, регистрового, абсолютного и стекового обращения.
        controls=[profile['iy_accesses'][0]['effective_addresses'][0],
                  profile['other_indirect_accesses'][0]['addresses_inclusive'][0],
                  (profile['absolute_accesses'][0]['address']+1)&65535,
                  profile['stack_bottom']]
        assert all(target_accesses(profile,address)['access_possible'] for address in controls)
        profiles.append(dict(rom=profile['rom'],rom_sha256=profile['sha256'],
                             instructions=profile['instructions'],control_states=profile['control_states'],
                             access_candidates=hits,positive_controls=controls))
    assert port_path.read_bytes()==port_bytes
    return dict(passed=True,original_disk_sha256=disk_hash,fixed_bank=bank,
                fixed_addresses=fixed,profiles=profiles,
                indexed_register_absolute_word_and_stack_domains_checked=True,
                all_256_noise_IY_values_and_initial_system_IY=True,
                reused_port_report=port_path.relative_to(ROOT).as_posix(),
                reused_port_report_sha256=sha256(port_bytes).hexdigest(),
                requires_original_ROM_and_valid_noise_HALT_stack=True,
                other_game_consumers_exhausted=False,other_IRQ_frames_exhausted=False,
                global_unusedness_proved=False,CPU_executed=False,
                assembly_executed=False,native_execution=False)


def inspect_fixed_bank2_targets(addresses):
    """Сохранённый интерфейс проверки фиксированного банка 2."""
    return inspect_fixed_ram_targets(addresses,2)


def inspect_eye_state_bytes():
    """EYE/STP в фиксированном банке 2 и верхнем псевдониме, без глобальной классификации.

    Документация ../../../Docs/ActionInputContextData.md#eye-и-stp-в-шумовом-rom-irq
    """
    action = flat_action()
    reports = ROOT / 'Tools/Disasm/Reports'
    port_path = reports / 'ActionNoiseRom128IrqOutputPortsInspection.json'
    prior_ports = port_path.read_bytes()
    ports = json.loads(prior_ports)
    assert ports['passed'] and ports['no_output_matching_7FFD_decode_mask_8002']
    fixed = list(range(0x9B98, 0x9BA1))
    aliases = [address + 0x4000 for address in fixed]
    profiles = []
    for path, extended in ((ROM48, False), (ROM128[1], True)):
        profile = check_rom(path, action, extended=extended)
        if extended:
            assert ports['rom_sha256'] == profile['sha256']
        possible = [row for address in fixed + aliases
                    if (row := target_accesses(profile, address))['access_possible']]
        assert not possible
        controls = [profile['iy_accesses'][0]['effective_addresses'][0],
                    profile['other_indirect_accesses'][0]['addresses_inclusive'][0],
                    (profile['absolute_accesses'][0]['address'] + 1) & 65535,
                    profile['stack_bottom']]
        assert all(target_accesses(profile, address)['access_possible'] for address in controls)
        profiles.append(dict(rom=profile['rom'], rom_sha256=profile['sha256'],
            instructions=profile['instructions'], control_states=profile['control_states'],
            access_candidates=possible, positive_control_addresses=controls,
            all_256_noise_IY_values_and_initial_system_IY=True))
    assert port_path.read_bytes() == prior_ports
    result = dict(passed=True, fixed_bank=2, fixed_addresses=fixed,
        upper_window_alias_addresses=aliases, physical_bytes=9, CPU_addresses_checked_per_ROM=18,
        profiles=profiles, indexed_other_indirect_absolute_word_and_stack_domains_checked=True,
        reused_port_report=port_path.relative_to(ROOT).as_posix(),
        reused_port_report_sha256=sha256(prior_ports).hexdigest(),
        requires_original_ROM_and_valid_noise_HALT_stack=True,
        nested_and_other_IRQ_frames_exhausted=False, other_game_consumers_exhausted=False,
        global_unusedness_proved=False, CPU_executed=False,
        assembly_executed=False, native_execution=False)
    (reports / 'ActionNoiseIrqEyeAddressesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return result


def inspect_link_field_addresses():
    """LinkFlags, Unknown11 и ReuseByte в шумовом ROM IRQ и верхних окнах."""
    reports = ROOT / 'Tools/Disasm/Reports'
    symbols = json.loads((reports / 'Symbols.json').read_bytes())
    port_bytes = (reports / 'ActionNoiseRom128IrqOutputPortsInspection.json').read_bytes()
    ports = json.loads(port_bytes)
    assert ports['passed'] and ports['no_output_matching_7FFD_decode_mask_8002']
    start = symbols['ActionObjectRecords.Record00']
    marker = symbols['ActionObjectRecords.EndMarker']
    assert (start, marker) == (0xA100, 0xA740)
    offsets = {name: symbols[f'ActionObjectRecords.Record00.{name}'] - start
               for name in ('LinkFlags', 'Unknown11', 'ReuseByte')}
    assert offsets == {'LinkFlags': 0x0C, 'Unknown11': 0x11, 'ReuseByte': 0x18}
    fixed = {name: [base + offset for base in range(start, marker + 1, 0x40)]
             for name, offset in offsets.items()}
    assert all(len(addresses) == 26 for addresses in fixed.values())
    expected_aliases = {
        'LinkFlags': {0xE38C: [0x035A], 0xE58C: [0x035A]},
        'Unknown11': {0xE211: [0x0045, 0x035A], 0xE551: [0x0045]},
        'ReuseByte': {0xE1D8: [0x02FC], 0xE518: [0x02FC]},
    }
    profiles = []
    action = flat_action()
    for path, extended in ((ROM48, False), (ROM128[1], True)):
        profile = check_rom(path, action, extended=extended)
        if extended:
            assert profile['sha256'] == ports['rom_sha256']
        fields = {}
        for name, addresses in fixed.items():
            assert all(not target_accesses(profile, address)['access_possible'] for address in addresses)
            aliases = [row for address in addresses
                       if (row := target_accesses(profile, address + 0x4000))['access_possible']]
            assert {row['address']: row['indexed_pcs'] for row in aliases} == expected_aliases[name]
            assert all(not (row['other_indirect_pcs'] or row['absolute_pcs'] or row['stack_access_possible'])
                       for row in aliases)
            fields[name] = [row | {'indexed_writers': sorted(IY_WRITERS.intersection(row['indexed_pcs']))}
                            for row in aliases]
        assert all(not row['indexed_writers'] for row in fields['LinkFlags'])
        assert target_accesses(profile, 0xA72C)['access_possible']
        profiles.append(dict(rom=profile['rom'], rom_sha256=profile['sha256'], upper_addresses=fields,
                             adjacent_object_tail_positive_control=0xA72C, fixed_window_matches=[]))
    digest = sha256((ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest()
    result = dict(passed=True, original_disk_sha256=digest, addresses_by_field=fixed,
                  checked_upper_shadow_offset=0x4000, profiles=profiles,
                  upper_bank_for_noise_HALT=0, required_stack=HALT_SP,
                  original_ROM_and_noise_IY_domain_required=True, reused_port_report_sha256=sha256(port_bytes).hexdigest(),
                  other_IRQ_profiles_exhausted=False, CPU_executed=False, assembly_executed=False, native_execution=False)
    output = reports / 'ActionNoiseIrqLinkedFieldsInspection.json'
    output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return result


if __name__ == '__main__':
    main()
