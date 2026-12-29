"""Символическая замкнутость цепочки вставки D3D, без исполнения CPU.

Документация: ../../../Docs/PreviewQueue.md#символическая-замкнутость-цепочки
Обращения к полям: ../../../Docs/PreviewQueue.md#кто-читает-и-записывает-флаги-узла
Список объектов: ../../../Docs/PreviewQueue.md#граница-очереди-в-исходной-сцене
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectZ80 import decoder
from VerifySources import structure_symbols

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT/'Tools/Disasm/Reports'
ENTRY, SUCCESS, FULL = 0xEE24, 0xECAE, 0xEEEE
SOURCE_WORDS = {
    0xDA16:('new.ThirdResult.Low','new.ThirdResult.High'),
    0xEB8D:('new.SecondInput.Low','new.SecondInput.High'),
    0xDAF6:('new.FirstResult.Low','new.FirstResult.High'),
    0xDA38:('new.SecondResult.Low','new.SecondResult.High'),
    0xC21E:('new.AngleFirst','new.AngleSecond'),
    0xCEFA:('new.Flags','new.ModelOffset')}
PAYLOAD = ('new.Flags','new.ModelOffset','new.AngleFirst','new.AngleSecond',
           'new.AngleThird','new.FirstResult.Low','new.FirstResult.High',
           'new.SecondResult.Low','new.SecondResult.High','new.ThirdResult.Low',
           'new.ThirdResult.High','new.SecondInput.Low','new.SecondInput.High')


def symbolic_run(code, count):
    # Имена N0.. обозначают порядок узлов в цепочке, а не их числовые адреса.
    # Их физические индексы могут быть любой перестановкой 0,14,..,14*(count-1).
    old = [f'N{i}' for i in range(count)]
    nodes = {name:tuple([old[i+1] if i+1<count else 1]+[
        f'{name}.byte{field}' for field in range(1,14)]) for i,name in enumerate(old)}
    initial = dict(pc=ENTRY,r={name:f'entry.{name}' for name in (
        'A','B','C','D','E','H','L','IXH','IXL','IYH','IYL')},
        head=old[0] if old else 1,free=14*count,nodes=nodes,sp=0x7FFE,z=None,writes=())
    pending, seen, visited, terminals, reads = [initial],set(),set(),[],set()

    def read_node(state, index, field):
        assert index in old and 0<=field<14, ('unallocated node read',index,field)
        reads.add(index)
        return state['nodes'][index][field]

    def pointer(value):
        if value==14*count:
            assert count<18
            return 'NEW'
        assert value==1 or value in old
        return value

    def write_node(state, index, field, value):
        assert count<18 and (index in old or index=='NEW') and 0<=field<14
        if index in old:
            assert field==0, ('old payload modified',index,field)
        if field==0:
            value = pointer(value)
        cells = list(state['nodes'].get(index,(None,)*14))
        cells[field] = value
        state['nodes'] = dict(state['nodes'],**{index:tuple(cells)})
        state['writes'] += ((index,field,value),)

    def push(state, low, high):
        # Аппаратный PUSH сначала пишет старший байт, затем младший.
        for byte in (high,low):
            state['sp'] -= 1
            field = state['sp']-(0xC700+14*count)
            write_node(state,'NEW',field,byte)

    while pending:
        source = pending.pop()
        key = (source['pc'],tuple(sorted(source['r'].items())),source['head'],source['free'],
               tuple(source['nodes'].items()),source['sp'],source['z'],source['writes'])
        if key in seen:
            continue
        seen.add(key)
        assert len(seen)<100000
        state = dict(source,r=dict(source['r']))
        pc = state['pc']
        if pc in (SUCCESS,FULL):
            if count==18:
                assert pc==FULL and state['nodes']==nodes and not state['writes']
                assert state['head']==old[0] and state['free']==252 and state['sp']==0x7FFE
                terminals.append(('full',None))
                continue
            assert pc==SUCCESS and state['free']==14*(count+1)
            order, cursor = [],state['head']
            while cursor!=1:
                assert cursor not in order and cursor in state['nodes']
                order.append(cursor)
                cursor = state['nodes'][cursor][0]
            assert len(order)==count+1 and [x for x in order if x!='NEW']==old
            assert state['nodes']['NEW'][1:]==PAYLOAD
            assert state['sp']==0xC700+14*count+1 and len(state['writes'])==17
            terminals.append(('insert',order.index('NEW')))
            continue
        row = code[pc]
        op, r = row['operation'],state['r']
        following = pc+len(bytes.fromhex(row['hex']))
        visited.add(pc)
        branch = re.fullmatch(r'(?:JP|JR) (?:(Z|M),)?#([0-9A-F]{4})',op)
        if branch:
            condition, target = branch.groups()
            target = int(target,16)
            if condition=='M':
                # Любой знак ключа и любой выбор ключа, включая несовместимые между собой исходы.
                # Это надмножество реального исполнения, числовые ключи не подставляются.
                pending.extend((dict(state,pc=target),dict(state,pc=following)))
            elif condition=='Z':
                assert isinstance(state['z'],bool)
                pending.append(dict(state,pc=target if state['z'] else following))
            else:
                pending.append(dict(state,pc=target))
            continue
        if match:=re.fullmatch(r'LD (BC|DE|HL),\(#([0-9A-F]{4})\)',op):
            pair,address = match[1],int(match[2],16)
            low,high = SOURCE_WORDS[address]
            r[pair[0]],r[pair[1]] = high,low
        elif match:=re.fullmatch(r'LD A,\(#([0-9A-F]{4})\)',op):
            address = int(match[1],16)
            r['A'] = {0xCF02:state['head'],0xCF03:state['free'],
                      0xCEFA:'new.Flags',0xC220:'new.AngleThird'}[address]
        elif match:=re.fullmatch(r'LD ([AHL]),\((IX|IY)\+#([0-9A-F]{2})\)',op):
            destination,index,field = match[1],match[2],int(match[3],16)
            assert r[index+'H']==0xC7
            r[destination] = read_node(state,r[index+'L'],field)
        elif match:=re.fullmatch(r'OR \((IX|IY)\+#01\)',op):
            index = match[1]
            assert r[index+'H']==0xC7
            read_node(state,r[index+'L'],1)
            r['A'],state['z'] = 'combined.Flags',None
        elif op in ('SBC HL,BC','SBC HL,DE'):
            r['H'],r['L'],state['z'] = 'difference.High','difference.Low',None
        elif match:=re.fullmatch(r'CP #(01|FC)',op):
            assert isinstance(r['A'],int) or r['A'] in old
            state['z'] = r['A']==int(match[1],16)
        elif match:=re.fullmatch(r'LD \(#(CF02|CF03)\),A',op):
            if match[1]=='CF02':
                state['head'] = pointer(r['A'])
            else:
                assert r['A']==14*(count+1) and count<18
                state['free'] = r['A']
            state['writes'] += ((match[1],r['A']),)
        elif match:=re.fullmatch(r'LD \(IX\+#00\),([AL])',op):
            assert r['IXH']==0xC7
            write_node(state,r['IXL'],0,r[match[1]])
        elif match:=re.fullmatch(r'LD \(HL\),(A|#01)',op):
            assert r['H']==0xC7 and r['L']==14*count
            write_node(state,'NEW',0,r['A'] if match[1]=='A' else 1)
        elif op=='ADD A,#0E':
            assert count<18 and r['A']==14*count
            r['A'] += 14
            state['z'] = False
        elif op=='LD SP,HL':
            assert r['H']==0xC7 and isinstance(r['L'],int)
            state['sp'] = 0xC700+r['L']
        elif op.startswith('PUSH '):
            pair = op[5:]
            assert pair in ('AF','BC','DE','HL')
            low,high = ('temporary.F',r['A']) if pair=='AF' else (r[pair[1]],r[pair[0]])
            push(state,low,high)
        elif op=='INC SP':
            state['sp'] += 1
        elif match:=re.fullmatch(r'LD (IXH|IXL|IYH|IYL|A|H|L),(#[0-9A-F]{2}|A|H|L|IYL)',op):
            destination,value = match.groups()
            r[destination] = int(value[1:],16) if value.startswith('#') else r[value]
        else:
            raise AssertionError(('unmodelled source instruction',hex(pc),op))
        state['pc'] = following
        pending.append(state)
    positions = {position for kind,position in terminals if kind=='insert'}
    if count<18:
        assert positions==set(range(count+1))
    else:
        assert terminals
    return dict(allocated_before=count,abstract_states=len(seen),terminal_states=len(terminals),
        insertion_positions=sorted(positions),full_stop=count==18,
        all_old_nodes_read_within_allocation=True,old_node_payload_preserved=True,
        all_new_payload_bytes_written=count<18,visited_positions=sorted(visited))


def renderer_control_graph(code, flow_bytes):
    """Надмножество путей рисователя при штатных таблицах и кадрах возврата."""
    from PreviewPolygonRowsFacts import INDIRECT_TARGETS as spans
    from PreviewClipPolygonFacts import INDIRECT_TARGETS as polygons
    from PreviewClipDispatchFacts import INDIRECT_TARGETS as segments
    from StationLegacyReturnPublication import inspect_delta
    delta = inspect_delta()
    dependencies = {}
    def report(name, producer):
        raw = (REPORTS/name).read_bytes()
        value = json.loads(raw)
        assert value['passed'] and value['control_flow_sha256'] in (
            sha256(flow_bytes).hexdigest(),delta['previous_control_flow_sha256'])
        assert value['source_script_sha256']==sha256((Path(__file__).parent/producer).read_bytes()).hexdigest()
        assert value['original_disk_sha256']==sha256((ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest()
        dependencies[name] = sha256(raw).hexdigest()
        return value
    secondary = report('SecondaryListReferencesInspection.json','InspectSecondaryListReferences.py')
    branch = report('ModifiedBranchOperandDomainsInspection.json','InspectModifiedOpcodeDomains.py')
    assert secondary['modified_branch_domain_report_sha256']==dependencies['ModifiedBranchOperandDomainsInspection.json']
    vertex = secondary['D3D_vertex_prepared_HL_continuations']
    assert vertex['preserved_original_HL_on_all_checked_paths']
    assert vertex['indirect_exits']==[0xDBC3,0xDBCE,0xDBD8]
    for row in vertex['prepared_callers']:
        assert code[row['HL_load']]['operation']==f"LD HL,#{row['destination']:04X}"
        assert code[row['JP_site']]['operation'] in ('JP #DA14','JP NZ,#DA14')
    indirect = dict(spans)|dict(polygons)|dict(segments)
    assert list(spans[0xD269])==secondary['D3D_span_prepared_dispatch_domain']['conditional_targets']
    # Оба диспетчера получают более широкое множество всех 81 допустимой пары кодов.
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    offset = next(row['offset'] for row in manifest['entries'] if row['slot']==6)
    for domain in secondary['Map_and_D3D_clip_register_conditional_domains']:
        if domain['region']!='D3D':
            continue
        pc = domain['instruction']
        assert set(indirect[pc])<=set(domain['conditional_targets'])
        pages = disk[offset+0xC00:offset+0xE00]
        assert sha256(pages).hexdigest()==domain['original_physical_page_bytes_sha256']
        indirect[pc] = domain['conditional_targets']
    indirect.update({pc:vertex['conditional_targets'] for pc in vertex['indirect_exits']})
    # Возврат умножителя хранится в изменяемом JP, его исходный ноль целью не является.
    multiplier = branch['D3D_multiplier_prepared_continuation_sites']
    indirect[0xEB7B] = sorted({row['destination'] for row in multiplier})
    for row in multiplier:
        assert code[row['DE_constant_load']]['operation']==f"LD DE,#{row['destination']:04X}"
    # Штатные JR C/JR NC имеют одни и те же две дуги, смещения не меняются.
    for writer,pc in ((0xDE62,0xDE69),(0xDEA1,0xDEBF),(0xDEDE,0xDEE5),(0xDF1D,0xDF3B)):
        assert code[writer]['operation']==f'LD (#{pc:04X}),A'
        assert code[pc]['operation'].startswith('JR C,')
    scales = (0xDA1F,0xDA3A,0xDAF8)
    pending, seen, synthetic, used_indirect = [0xEEF1],set(),set(),set()
    while pending:
        pc = pending.pop()
        if pc in seen:
            continue
        assert pc in code, ('outside original D3D instruction graph',hex(pc))
        assert not 0xEC28<=pc<0xEEF1, ('constructor reentry',hex(pc))
        seen.add(pc)
        row = code[pc]
        op = row['operation']
        following = pc+len(bytes.fromhex(row['hex']))
        # Все числовые операнды с адресом команды добавлены даже для обычных данных.
        # Это включает загружаемые подставные возвраты и намеренно расширяет граф.
        for literal in re.findall(r'#([0-9A-F]{4})',op):
            target = int(literal,16)
            if target in code and pc not in scales and pc!=0xEB7B:
                pending.append(target)
                synthetic.add((pc,target))
        if pc in scales:
            assert row['hex']=='18fe'
            pending.extend(following+6-b for b in range(1,7))
        elif pc in indirect:
            pending.extend(indirect[pc])
            used_indirect.add(pc)
        elif op in ('JP (HL)','JP (IX)','JP (IY)'):
            raise AssertionError(('unresolved indirect transfer',hex(pc)))
        elif op=='RET':
            continue
        elif re.fullmatch(r'JP #[0-9A-F]{4}|JR #[0-9A-F]{4}',op):
            continue
        else:
            assert not op.startswith(('RST ','HALT','RETI','RETN')), (pc,op)
            pending.append(following)
    assert {0xDBBE,0xD269,0xDBC3,0xDBCE,0xDBD8,0xE1E1,0xEB07}<=seen
    return dict(entry=0xEEF1,visited_original_positions=len(seen),
        visited_positions=sorted(seen),forbidden_constructor_interval_inclusive=[0xEC28,0xEEF0],
        constructor_reentry_found=False,both_conditional_edges_and_CALL_fallthrough_followed=True,
        code_address_literal_edges=len(synthetic),used_prepared_transfer_sites=sorted(used_indirect),
        configured_scale_values=[1,2,3,4,5,6],dependency_report_sha256=dependencies,
        legacy_registry_delta_checked=delta,
        helper_sha256={name:sha256((Path(__file__).parent/name).read_bytes()).hexdigest()
            for name in ('PreviewPolygonRowsFacts.py','PreviewClipPolygonFacts.py','PreviewClipDispatchFacts.py')},
        original_clip_tables_valid_codes_bounded_spans_prepared_vertex_HL_required=True,
        raster_opcodes_and_original_branch_displacements_required=True,
        ordinary_and_synthetic_RET_targets_require_preserved_call_frames=True,
        arbitrary_stack_table_code_writers_IRQ_NMI_excluded_by_precondition=True,
        unconditional_runtime_reachability_proved=False,CPU_execution=False)


def queue_writer_boundary(all_code, disk, entry, memory, flow_bytes):
    """Граница писателей очереди во всех исходных командах D3D, с локальными условиями."""
    from CheckPreviewStateDirectWriters import absolute_store, inspect_indirect_domains
    from InspectPreviewStackWriterCoverage import stack_write
    from InspectPreviewFlagStackDomains import inspect as inspect_stack_domains
    watched = set(range(0xC700,0xC7FC))|{0xCF02,0xCF03}
    direct, stack_sites, direct_instructions = [],set(),{}
    disassembler = decoder(memory)
    # Сверка всего D3D нужна для отрицательного результата вне тела вставки.
    for pc,row in all_code.items():
        raw = bytes.fromhex(row['hex'])
        position = entry['offset']+row['offset']
        assert disk[position:position+len(raw)]==raw
        decoded = disassembler.disassemble(pc,pc+len(raw),'h')[0]
        assert decoded.operation==row['operation'] and decoded.bytes==raw
        operand = absolute_store(raw)
        if operand:
            direct_instructions[pc] = row
            address,width = operand
            touched = watched.intersection((address+byte)&65535 for byte in range(width))
            if touched:
                direct.append(dict(PC=pc,operation=row['operation'],addresses=sorted(touched)))
        if stack_write(raw):
            stack_sites.add(pc)
    assert len(all_code)==4086 and len(stack_sites)==340
    assert {row['PC'] for row in direct}=={0xEC9A,0xEEA3,0xEECF}
    indirect = inspect_indirect_domains()
    assert indirect['explicit_indirect_store_sites']==97
    assert indirect['original_disk_sha256']==sha256(disk).hexdigest()
    indirect_hits = [row for row in indirect['sites'] if
        any(row['domain_inclusive'][0]<=address<=row['domain_inclusive'][1] for address in watched)]
    assert {row['pc'] for row in indirect_hits}=={0xEEA1,0xEEB0,0xEEB6,0xEEC8,0xEECB}
    assert all(ENTRY<=row['pc']<FULL for row in indirect_hits)
    stack = inspect_stack_domains()
    assert stack['control_flow_sha256']==sha256(flow_bytes).hexdigest()
    covered = {pc for context in stack['contexts'] for pc in context['writer_PCs']}
    assert covered==stack_sites
    contexts = [context for context in stack['contexts'] if any(
        low<=address<=high for low,high in context['domains'] for address in watched)]
    assert len(contexts)==1 and contexts[0]['name']=='InsertPreviewQueue'
    assert len(contexts[0]['writer_PCs'])==7
    assert all(ENTRY<=pc<FULL for pc in contexts[0]['writer_PCs'])
    # Отдельно проверяется адресный операнд записи, изменяемый штатным проектором.
    modified_bytes = (REPORTS/'ModifiedCode.json').read_bytes()
    modified = [row for row in json.loads(modified_bytes) if row['region']=='D3D'
                and row['target_instruction'] in direct_instructions]
    assert len(modified)==1
    change = modified[0]
    assert (change['writer'],change['target_instruction'],change['target'],change['size']) == (
        0xDBB2,0xDBBE,0xDBC0,2)
    assert all_code[0xDBBE]['operation']=='LD (#0000),BC'
    assert all_code[0xDBB2]['operation']=='LD (#DBC0),HL'
    angle_bytes = (REPORTS/'PreviewAngleStackDomainsInspection.json').read_bytes()
    angle = json.loads(angle_bytes)
    assert angle['source_script_sha256']==sha256((Path(__file__).parent/'InspectPreviewAngleStackDomains.py').read_bytes()).hexdigest()
    for name,digest in angle['input_report_sha256'].items():
        assert sha256((REPORTS/name).read_bytes()).hexdigest()==digest
    projection = next(row for row in angle['groups'] if row['name']=='ProjectPreviewVertex')
    assert projection['domain_inclusive']==[0xC5FA,0xC6FE]
    assert any(row.get('PC',row.get('pc',row.get('address')))==0xDBBE for row in projection['writer_sites'])
    assert not any(0xC5FA<=address<=0xC6FE for address in watched)
    for name,digest in stack['dependency_report_sha256'].items():
        assert sha256((REPORTS/name).read_bytes()).hexdigest()==digest
    return dict(original_D3D_instruction_positions_redecoded=4086,
        original_absolute_queue_writers=direct,
        conditional_indirect_positions=97,queue_indirect_writer_positions=indirect_hits,
        original_stack_write_positions=340,conditionally_excluded_stack_positions=333,
        queue_stack_writer_contexts=contexts,
        all_remaining_original_queue_data_writes_inside_initializer_or_insert=True,
        modified_code_registry_sha256=sha256(modified_bytes).hexdigest(),
        registered_mutable_absolute_store=change,
        mutable_absolute_store_domain=[0xC5FA,0xC6FE],
        projection_domain_report_sha256=sha256(angle_bytes).hexdigest(),
        reused_indirect_reports_sha256=indirect['reused_report_sha256'],
        reused_stack_reports_sha256=stack['dependency_report_sha256'],
        analysis_helper_sha256={name:sha256((Path(__file__).parent/name).read_bytes()).hexdigest()
            for name in ('CheckPreviewStateDirectWriters.py','InspectPreviewFlagStackDomains.py',
                         'InspectPreviewStackWriterCoverage.py')},
        every_local_domain_stack_interval_and_valid_raster_mode_condition_required=True,
        external_helpers_IRQ_NMI_generated_or_arbitrarily_modified_code_excluded_by_precondition=True,
        conditional_renderer_control_graph=renderer_control_graph(all_code,flow_bytes),
        global_or_native_queue_preservation_proved=False,CPU_execution=False)


def node_fields(code, data, writer_boundary):
    """Точные смещения чтений и записей при исходных потоках и очереди, построенной от Head=1."""
    from InspectPreviewClippedIXDomain import prove as clipped
    from InspectPreviewMaskIndexFlow import inputs, absolute_operand, check_slice
    from InspectPreviewQueueNodeReadDomains import prove_insert, prove_render
    from PreviewModelPrimitiveStreams import tables

    # Сверка прежних адресных областей с текущей разметкой слота и реестром самозаписей.
    verified, evidence = inputs()
    assert verified == code
    hashes = evidence['inputs_sha256']
    def load(name):
        raw = (REPORTS / (name+'.json')).read_bytes()
        assert sha256(raw).hexdigest() == hashes[name]
        return json.loads(raw)
    modified = load('ModifiedCode')
    functions = [f for f in load('Functions') if f['region'] == 'D3D']
    listing = list(code.values())
    lines = clipped(listing, modified)
    insert = prove_insert(listing, functions)
    render = prove_render(listing, functions)
    block = set(range(0xC700, 0xC7FC))
    flags = set(range(0xC701, 0xC7FC, 14))
    assert len(flags) == 18
    for row in listing:
        if operand := absolute_operand(bytes.fromhex(row['hex'])):
            _, address, width = operand
            assert block.isdisjoint((address+i) & 65535 for i in range(width))
    for patch in modified:
        if patch['target_slot'] == 6:
            first = 0xC000+patch['target_offset']
            for address in range(first, first+patch['size']):
                assert not 0xDC4D <= address < 0xDD4F
                assert not ENTRY <= address < 0xEF5E or address in (0xEEEF, 0xEEF0)
    domains = load('PreviewFlagReadDomainsInspection')
    records = domains['excluded'] + domains['remaining']
    possible = set()
    for row in records:
        limits = row.get('conditional_exclusions', row.get('known_domains'))
        assert limits
        if all(not block.isdisjoint(d.get('exact_addresses', range(d['low'], d['high']+1))) for d in limits):
            possible.add(row['PC'])
    assert len(records) == 383 and len(possible) == 36
    assert possible == set(lines['read_PCs'] + insert['read_PCs'] + render['read_PCs'])

    # В четырёх исходных полилиниях ровно по два индекса. После одного отрезка DJNZ завершает обход.
    assert check_slice(code, 0xDC4D, ['AND #0F', 'LD B,A', 'BIT 6,(HL)', 'JR Z,#DC5A']) == 0xDC54
    assert check_slice(code, 0xDC5A, ['DEC B', 'LD A,(HL)', 'INC HL', 'AND #30']) == 0xDC5F
    assert check_slice(code, 0xDC81, ['LD IXH,#C6', 'LD A,(HL)', 'LD IXL,A', 'INC HL']) == 0xDC88
    assert check_slice(code, 0xDCA2, ['LD A,(HL)', 'LD IXL,A', 'INC HL', 'PUSH BC', 'PUSH HL']) == 0xDCA8
    assert check_slice(code, 0xDD02, ['POP HL', 'POP BC', 'DJNZ #DCA2', 'JP #DBE9']) == 0xDD09
    addresses = {}
    streams = tables(data)
    segments = []
    for stream in streams:
        for row in stream['records']:
            if not row['line']:
                continue
            pos = row['offset']
            assert row['size'] == 2 and data[pos] in (0x82, 0xA2)
            a, b = data[pos+1:pos+3]
            segments.append(dict(model=stream['name'], header=0xC000+pos, first=a, second=b))
    assert len(streams) == 10 and len(segments) == 4
    for pc in lines['read_PCs']:
        op = code[pc]['operation']
        offset = int(re.fullmatch(r'LD [ADE],\(IX\+#(0[0-4])\)', op)[1], 16)
        key = 'first' if pc < 0xDCA2 else 'second'
        addresses[pc] = sorted({0xC600+s[key]+offset for s in segments})
    vertex = set().union(*addresses.values())
    assert len(vertex) == 40 and max(vertex) == 0xC66D and vertex.isdisjoint(block)

    # Для старых узлов IX и IY указывают на Next, смещение задаёт сама инструкция.
    offsets = {}
    for pc in insert['read_PCs']:
        field = re.search(r'\(I[XY]\+#([0-9A-F]{2})\)', code[pc]['operation'])
        offsets[pc] = int(field[1], 16)
    # При извлечении полезной части INC L проходит поля 1..13 без перехода на следующую страницу.
    assert check_slice(code, 0xEF55, ['POP HL', 'LD A,(HL)', 'CP #01', 'RET Z',
                                     'LD L,A', 'JP #EEF9']) == 0xEF5E
    offset = 0
    for pc, row in sorted(code.items()):
        if not 0xEEFA <= pc < 0xEF30:
            continue
        op = row['operation']
        if op == 'INC L':
            offset += 1
        elif pc in render['read_PCs']:
            assert op in ('LD E,(HL)', 'LD D,(HL)', 'LD A,(HL)')
            offsets[pc] = offset
        else:
            assert re.fullmatch(r'LD \(#[0-9A-F]{4}\),(DE|A)', op)
    offsets[0xEF56] = 0
    assert [offsets[pc] for pc in render['read_PCs']] == [*range(1, 14), 0]
    assert set(offsets) == possible.difference(addresses)
    for pc, offset in offsets.items():
        addresses[pc] = [base+offset for base in range(0xC700, 0xC7FC, 14)]
        assert set(addresses[pc]) <= block
    readers = sorted(pc for pc, cells in addresses.items() if not flags.isdisjoint(cells))
    assert readers == [0xEE3B, 0xEE69, 0xEEFB]

    # Пять одиночных записей меняют Next. В семи PUSH указывается порядок байтов, в том числе временный F.
    links = {r['pc'] for r in writer_boundary['queue_indirect_writer_positions']}
    assert links == {0xEEA1, 0xEEB0, 0xEEB6, 0xEEC8, 0xEECB}
    assert writer_boundary['all_remaining_original_queue_data_writes_inside_initializer_or_insert']
    stack, = writer_boundary['queue_stack_writer_contexts']
    sp = 14
    writes = {}
    for pc, row in sorted(code.items()):
        if not 0xEED4 <= pc <= 0xEEEA:
            continue
        op = row['operation']
        if op.startswith('PUSH '):
            writes[pc] = [sp-1, sp-2]
            sp -= 2
        elif op == 'INC SP':
            sp += 1
        else:
            assert op.startswith('LD ') and 'SP' not in op
    assert sp == 1 and set(writes) == set(stack['writer_PCs'])
    assert [pc for pc, pair in writes.items() if 1 in pair] == [0xEEEA]
    assert check_slice(code, 0xEEE7, ['LD HL,(#CEFA)', 'PUSH HL']) == 0xEEEB
    return dict(physical_nodes=18, bytes_checked=len(block), indirect_reads=len(records),
                conditional_exclusions_before_refinement=len(records)-len(possible),
                line_segments=segments, line_vertex_bytes=sorted(vertex), read_field_offsets=offsets,
                flag_readers=readers, link_writers=sorted(links), packing_offsets_in_write_order=writes,
                flag_writer=0xEEEA, flag_source=0xCEFA, inherited_reports_sha256=hashes,
                helpers_sha256={name: sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                    for name in ('InspectPreviewClippedIXDomain.py', 'InspectPreviewMaskIndexFlow.py',
                                 'InspectPreviewQueueNodeReadDomains.py', 'PreviewModelPrimitiveStreams.py')},
                unmodified_polyline_indices_and_valid_stream_alignment_required=True,
                paired_register_frames_and_queue_integrity_required=True, includes_IRQ=False)


def one_object(code, data, writer_boundary, profiles, proof_hashes):
    """Ограничение размера очереди исходным объектом и следующим за ним маркером."""
    from InspectPreviewMaskIndexFlow import absolute_operand, check_slice
    from InspectPreviewBuiltFlagDomain import inspect as check_flags
    from InspectPreviewFlagStackDomains import inspect as check_stack

    def previous(name, expected=None):
        path = REPORTS / ('Preview'+name+'Inspection.json')
        raw = path.read_bytes()
        value = json.loads(raw)
        assert value['passed'] and value['original_disk_sha256'] == proof_hashes['disk']
        assert value['control_flow_sha256'] == proof_hashes['ControlFlow']
        assert value['producer_sha256'] == sha256(Path(__file__).with_name('InspectPreview'+name+'.py').read_bytes()).hexdigest()
        if expected:
            assert sha256(raw).hexdigest() == expected
        proof_hashes[path.stem] = sha256(raw).hexdigest()
        return value

    # Пять POP исходной записи и сохранение указателя через EXX и девять вызовов умножителя.
    cursor = previous('ObjectPOPDomain')
    assert cursor['functions_sha256'] == proof_hashes['Functions']
    assert cursor['alternate_cursor_and_step_preserved_by_structural_checks']
    assert cursor['read_addresses']['ECB4'] == [0xCDC0, 0xCDC1, 0xCE00, 0xCE01]
    assert data[0xDC0:0xDC2] == b'\x00\x00' and data[0xE00:0xE02] == b'\x80\x80'
    assert check_slice(code, 0xEC97, ['LD HL,#0001', 'LD (#CF02),HL', 'LD BC,#0040',
                                     'LD HL,#CDC0', 'LD (#EEEF),SP', 'JR #ECB0']) == 0xECA9
    assert check_slice(code, 0xECA9, ['LD A,L', 'AND A', 'JP M,#EEEE', 'EXX', 'ADD HL,BC',
                                     'LD SP,HL', 'LD A,#80', 'EXX', 'POP HL', 'CP H', 'JR Z,#ECA9']) == 0xECB8

    # Условие сохранности двух слов проверяется ещё и для косвенных записей, включая заимствованный SP.
    protected = {0xCDC0, 0xCDC1, 0xCE00, 0xCE01}
    for row in code.values():
        op = absolute_operand(bytes.fromhex(row['hex']))
        if op and op[0] == 'write':
            assert protected.isdisjoint((op[1]+i) & 65535 for i in range(op[2]))
    writers = previous('FlagWriteDomains', proof_hashes['PreviewFlagWriteDomainsInspection'])
    for row in writers['conditional_indirect_domains']:
        lo, hi = row['domain_inclusive']
        assert protected.isdisjoint(range(lo, hi+1))
    stack = check_stack()
    assert stack['conditionally_excluded_positions'] == 340
    for context in stack['contexts']:
        for lo, hi in context['domains']:
            assert protected.isdisjoint(range(lo, hi+1))
    patches = (REPORTS / 'ModifiedCode.json').read_bytes()
    assert sha256(patches).hexdigest() == proof_hashes['ModifiedCode']
    for patch in json.loads(patches):
        if patch['target_slot'] == 6:
            start = 0xC000+patch['target_offset']
            assert protected.isdisjoint(range(start, start+patch['size']))
    lo, hi = writer_boundary['mutable_absolute_store_domain']
    assert protected.isdisjoint(range(lo, hi+1))

    # Оба исхода числовых проверок допустимы. Для первого объекта и маркера результаты CP H различаются.
    assert profiles[0]['insertion_positions'] == [0] and not profiles[0]['full_stop']
    insert = set(profiles[0]['visited_positions'])
    assert 0xEEEA in insert and not insert.intersection((0xEE3B, 0xEE69))
    pending = [(0xEC28, None, None)]
    seen, finish, jumps = set(), set(), set()
    while pending:
        pc, pointer, count = state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        assert 0xEC28 <= pc <= 0xEEEE
        if pc == 0xEEEE:
            assert pointer == 0xCE00 and count in (0, 1)
            finish.add(count)
            continue
        if pc == 0xEC9A:
            assert count is None
            count = 0
        if pc == 0xECA0:
            assert pointer is None and count == 0
            pointer = 0xCDC0
        if pc == 0xECAF:
            assert pointer == 0xCDC0
            pointer += 64
        row = code[pc]
        op = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        if pc == 0xECB6:
            assert pointer in (0xCDC0, 0xCE00)
            targets = [0xECA9 if pointer == 0xCE00 else 0xECB8]
        elif pc == 0xECAB:
            assert pointer == 0xCE00
            targets = [0xEEEE]
        elif pc == ENTRY:
            assert pointer == 0xCDC0 and count == 0
            count = 1
            targets = [SUCCESS]
        elif pc == 0xED0E:
            assert op == 'JP #EB7E' and code[0xED0A]['operation'] == 'LD IY,#ED11'
            targets = [0xED11]
        elif pc in (0xED5B, 0xEDC3, 0xEDFC):
            assert op == f'JR #{pc:04X}'
            targets = [pc+2+6-scale for scale in range(1, 7)]
        elif branch := re.fullmatch(r'(?:JP|JR) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', op):
            targets = [int(branch[2], 16)] + ([following] if branch[1] else [])
        else:
            assert not op.startswith(('JP ', 'JR ', 'RET', 'CALL ', 'RST ', 'DJNZ ', 'HALT'))
            targets = [following]
        for target in targets:
            assert target > pc or target in (0xECAE, 0xECA9)
            assert not ENTRY < target < FULL
            if target == SUCCESS:
                jumps.add(pc)
            pending.append((target, pointer, count))
    assert finish == {0, 1}
    assert check_slice(code, 0xEEEE, ['LD SP,#0000', 'LD A,(#CF02)', 'LD H,#C7', 'JP #EF57',
                                     'PUSH HL', 'INC L', 'LD E,(HL)']) == 0xEEFC
    assert check_slice(code, 0xEF55, ['POP HL', 'LD A,(HL)', 'CP #01', 'RET Z',
                                     'LD L,A', 'JP #EEF9']) == 0xEF5E
    assert len(jumps) == 12 and ENTRY in jumps
    built = previous('BuiltFlagDomain')
    assert json.loads(json.dumps(check_flags())) == built
    assert built['original_catalog']['flags'] == [0, 1]
    return dict(sources=proof_hashes, object=0xCDC0, terminator=0xCE00, possible_counts=sorted(finish),
                states=len(seen), next_record_sites_before_or_at_insert=sorted(jumps),
                first_insert_positions=sorted(insert), insertion_comparisons_executed=[],
                single_node_Flags=0xC701, single_node_Flags_reader=0xEEFB, catalog_Flags=[0, 1],
                domain_is_upper_bound_not_all_states_reached=True,
                caller_supplies_original_words_and_aligned_model_pointer=True,
                renderer_header_and_queue_unchanged_by_external_writers_required=True,
                preconditions_of_stack_pointer_scale_and_transform_proofs_required=True,
                hardware_interrupts_included=False)


def inspect():
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot']==6)
    payload = disk[entry['offset']:entry['offset']+entry['length']]
    memory = bytearray(65536)
    memory[0xC000:0xC000+len(payload)] = payload
    flow_bytes = (REPORTS/'ControlFlow.json').read_bytes()
    all_code = {row['address']:row for group in json.loads(flow_bytes) if group['name']=='D3D'
                for row in group['instructions']}
    code = {pc:row for pc,row in all_code.items() if ENTRY<=pc<FULL}
    decoded = decoder(memory).disassemble(ENTRY,FULL,'h')
    assert len(code)==len(decoded)==86
    for row in decoded:
        original = code[row.address]
        assert row.operation==original['operation'] and row.bytes==bytes.fromhex(original['hex'])
    assert all_code[0xEC97]['operation']=='LD HL,#0001'
    assert all_code[0xEC9A]['operation']=='LD (#CF02),HL'
    symbols = structure_symbols()
    assert symbols['FPREVIEWQUEUENODE']==14 and symbols['FPREVIEWQUEUENODE.FLAGS']==1
    assert symbols['FPREVIEWQUEUENODE.NEXT']==0
    for field,offset in dict(ModelOffset=2,AngleFirst=3,AngleSecond=4,AngleThird=5,
            FirstResult=6,SecondResult=8,ThirdResult=10,SecondInput=12).items():
        assert symbols['FPREVIEWQUEUENODE.'+field.upper()]==offset
    # Лемма адресов, любые старые узлы можно переименовать любой перестановкой выделенных индексов.
    # Код сравнивает указатели только с 1, не складывает старые индексы и не сравнивает их порядок.
    pointer_ops = [(pc,row['operation']) for pc,row in code.items()
        if re.search(r'\bI[XY][HL]?\b',row['operation'])]
    assert all(row['operation'] in ('CP #01','CP #FC') for row in code.values()
               if row['operation'].startswith('CP '))
    assert all(14*i!=1 and 14*i+13<256 for i in range(18))
    profiles = [symbolic_run(code,count) for count in range(19)]
    assert set().union(*(set(row['visited_positions']) for row in profiles))==set(code)
    # Проверки чувствительности используют только копии абстрактного графа.
    rejected = []
    for name,pc,original_operation,operation,count in (
            ('full_guard_bypassed',0xEE98,'JP Z,#EEEE','JP #EE9B',18),
            ('new_node_left_unlinked',0xEEC8,'LD (IX+#00),L','LD (IX+#00),A',2),
            ('last_payload_PUSH_omitted',0xEEEA,'PUSH HL','JP #ECAE',0)):
        assert code[pc]['operation']==original_operation
        modified = dict(code)
        modified[pc] = dict(code[pc],operation=operation)
        try:
            symbolic_run(modified,count)
        except AssertionError:
            rejected.append(name)
        else:
            raise AssertionError(('structural error missed',name))
    built_path = REPORTS/'PreviewBuiltFlagDomainInspection.json'
    built_bytes = built_path.read_bytes()
    built = json.loads(built_bytes)
    assert built['passed'] and built['original_disk_sha256']==manifest['sha256']
    assert built['control_flow_sha256']==sha256(flow_bytes).hexdigest()
    assert built['producer_sha256']==sha256((Path(__file__).parent/'InspectPreviewBuiltFlagDomain.py').read_bytes()).hexdigest()
    assert built['permitted_built_Flags']==[0,1,128,129]
    for name,digest in built['dependency_report_sha256'].items():
        assert sha256((REPORTS/name).read_bytes()).hexdigest()==digest
    writer_boundary = queue_writer_boundary(all_code,disk,entry,memory,flow_bytes)
    # Проверка чувствительности графа меняет только копию описания первой команды.
    graph_rejected = []
    for operation,reason in (('JP #EC28','constructor reentry'),
                             ('JP (IX)','unresolved indirect transfer')):
        altered = dict(all_code)
        altered[0xEEF1] = dict(all_code[0xEEF1],operation=operation)
        try:
            renderer_control_graph(altered,flow_bytes)
        except AssertionError as error:
            assert reason in str(error),str(error)
            graph_rejected.append(reason)
        else:
            raise AssertionError(('graph error missed',reason))
    writer_boundary['conditional_renderer_control_graph']['sensitivity_controls_rejected'] = graph_rejected
    fields = node_fields(all_code, payload, writer_boundary)
    original = one_object(all_code, payload, writer_boundary, profiles,
                          fields['inherited_reports_sha256'] | {'disk': manifest['sha256']})
    return dict(passed=True,method='symbolic_original_insert_code_with_nondeterministic_key_signs',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        source='Source/D3D/InsertPreviewQueue.asm',
        source_sha256=sha256((ROOT/'Source/D3D/InsertPreviewQueue.asm').read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        structure_source='Includes/Structs/Preview.inc',
        structure_source_sha256=sha256((ROOT/'Includes/Structs/Preview.inc').read_bytes()).hexdigest(),
        decoder_sha256=sha256((ROOT/'Tools/Disasm/InspectZ80.py').read_bytes()).hexdigest(),
        original_instructions_redecoded=86,profiles=profiles,sensitivity_controls_rejected=rejected,
        pointer_register_instructions=[dict(PC=pc,operation=op) for pc,op in pointer_ops],
        symbolic_node_names_are_chain_ranks_not_fixed_numeric_addresses=True,
        pointer_symmetry_lemma=dict(allocated_indices=[14*i for i in range(18)],
            old_node_indices_compared_only_with_sentinel_1=True,
            node_field_offsets_do_not_wrap_low_byte=True,
            independent_of_physical_permutation_of_allocated_nodes=True),
        every_M_edge_taken_both_ways_including_numerically_incompatible_signs=True,
        initialized_Head_1_NextFree_0_and_no_external_queue_mutations_required=True,
        old_chain_acyclicity_and_new_payload_completeness_preserved=True,
        conditional_queue_writer_boundary=writer_boundary, node_fields=fields, original_scene=original,
        live_Flags_domain_under_composition=[0,1,128,129],
        built_flag_proof_sha256=sha256(built_bytes).hexdigest(),
        inherited_build_flags_code_stack_and_no_IRQ_conditions_required=True,
        direct_entries_with_arbitrary_queues_or_other_writers_exhausted=False,
        global_semantic_role_of_other_flag_bits_proved=False,
        CPU_execution=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result = inspect()
    (REPORTS/'PreviewQueueClosureInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,allocation_profiles=len(result['profiles']),
        abstract_states=sum(row['abstract_states'] for row in result['profiles']),
        sensitivity_controls_rejected=result['sensitivity_controls_rejected'])))
