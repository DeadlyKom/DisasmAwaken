"""Области записей трёх станционных печатателей, вызываемых D3D.

Документация: Docs/TextStream.md и Docs/PreviewModelPrimitiveStreams.md.
"""
from collections import deque
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckPreviewStateDirectWriters import absolute_store
from InspectZ80 import decoder

ROOT = Path(__file__).resolve().parents[3]
ROOTS = {'PrintAfterCR':0xA36E,'PrintFromRow':0xA843,'PrintText':0xBD08}


def inspect():
    reports = ROOT/'Tools/Disasm/Reports'
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    digest = sha256(disk).hexdigest()
    assert digest == '55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entry = next(row for row in manifest['entries'] if row['slot']==4)
    source = disk[entry['offset']:entry['offset']+entry['allocated_length']]
    memory = bytearray(65536)
    memory[0x6000:] = source
    memory[0x6322:0x7F8C] = source[0x5CE:0x2238]
    dis = decoder(memory)
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code = {row['address']:row for region in flow if region['name']=='Station'
            for row in region['instructions']}
    evidence = {}
    def proof(name):
        path = reports/(name+'.json')
        data = path.read_bytes()
        result = json.loads(data)
        assert result['passed'] and result['original_disk_sha256']==digest
        assert result['control_flow_sha256']==sha256(flow_bytes).hexdigest()
        evidence[path.relative_to(ROOT).as_posix()] = sha256(data).hexdigest()
        return result
    glyph = proof('GlyphSetupWriteDomainInspection')
    pixels = proof('GlyphPixelWriteDomainInspection')
    assert glyph['nonpixel_written_addresses']==[0x6320,0xAF0A,0xAF0B]
    assert glyph['own_stack_bytes_below_entry_SP']==14
    assert glyph['initial_flags_cannot_affect_setup_address_or_route']
    assert pixels['pixel_write_domain_inclusive']==[0x4000,0x57FF]
    assert glyph['reused_pixel_proof_sha256']==evidence['Tools/Disasm/Reports/GlyphPixelWriteDomainInspection.json']
    patch = {0xAD3B:'LD A,#C3',0xAD3D:'LD (#AED5),A',0xAD40:'LD DE,#B514',
             0xAD43:'LD (#AED6),DE',0xAD9A:'LD A,#68',0xAD9C:'LD (#AED5),A',
             0xAD9F:'LD DE,#2648',0xADA2:'LD (#AED6),DE'}
    assert all(code[pc]['operation']==op for pc,op in patch.items())
    assert code[0xBD4F]['operation']=='JP #BD08'
    decoded = set()
    cases = []
    for name,entry_pc in ROOTS.items():
        pending = deque([(entry_pc,(('return',None),),'original')])
        visited = set()
        addresses = set()
        stores = {}
        calls = set()
        summaries = set()
        terminal_states = set()
        maximum_bytes = 0
        pixel_writes_possible = False
        while pending:
            state = pending.popleft()
            if state in visited:
                continue
            visited.add(state)
            pc,stack,kernel = state
            assert len(stack)<=32,('Рост стека',name,hex(pc))
            maximum_bytes = max(maximum_bytes,2*(len(stack)-1))
            def add(next_pc,new_stack=stack,new_kernel=kernel):
                pending.append((next_pc,new_stack,new_kernel))
            def finish():
                assert stack and stack[-1][0]=='return',('RET снимает данные',hex(pc),stack)
                target = stack[-1][1]
                if target is None:
                    assert len(stack)==1 and kernel=='original'
                    terminal_states.add(state)
                else:
                    add(target,stack[:-1],kernel)
            if pc == 0xAE8D:
                # Подстановка доказанного полного эффекта глифа, без предположения о его выходных флагах.
                assert kernel in ('original','dry')
                summaries.add(kernel)
                maximum_bytes = max(maximum_bytes,2*(len(stack)-1)+14)
                pixel_writes_possible |= kernel=='original'
                finish()
                continue
            row = code[pc]
            addresses.add(pc)
            raw = bytes.fromhex(row['hex'])
            physical = entry['offset']+row['offset']
            assert row['slot']==4 and disk[physical:physical+len(raw)]==raw
            if pc not in decoded:
                instruction = dis.disassemble(pc,pc+1,'h')[0]
                assert instruction.operation==row['operation'] and instruction.bytes==raw
                decoded.add(pc)
            op = row['operation']
            following = pc+len(raw)
            # Все остальные собственные записи должны иметь непосредственный адрес.
            assert not (re.match(r'LD \((?:HL|DE|BC|I[XY])',op)
                        or re.match(r'(?:SET|RES) .*,\(',op)
                        or re.match(r'(?:INC|DEC|RL|RLC|RR|RRC|SLA|SRA|SLL|SRL) \(',op))
            assert op not in ('LDI','LDIR','LDD','LDDR','RLD','RRD','INI','INIR','IND','INDR')
            assert not re.match(r'(?:LD|INC|DEC) SP\b|EX \(SP\)',op)
            store = absolute_store(raw)
            if store:
                assert store[0]+store[1]<=0xC000
                stores[pc] = dict(pc=pc,operation=op,target=store[0],size=store[1])
            if pc==0xAD3D:
                assert kernel=='original'
                kernel='partial_dry'
            elif pc==0xAD43:
                assert kernel=='partial_dry'
                kernel='dry'
            elif pc==0xAD9C:
                assert kernel=='dry'
                kernel='partial_original'
            elif pc==0xADA2:
                assert kernel=='partial_original'
                kernel='original'
            # Разрешённый RET вместо LineEndCode учитывается наряду с исходным JP.
            if pc==0xBD4F:
                finish()
            if op.startswith('PUSH '):
                add(following,stack+(('data',None),),kernel)
            elif op.startswith('POP '):
                assert stack and stack[-1][0]=='data',('POP снимает возврат',name,row,stack)
                add(following,stack[:-1],kernel)
            elif match := re.fullmatch(r'CALL (?:(\w+),)?#([0-9A-F]{4})',op):
                target = int(match[2],16)
                calls.add(target)
                add(target,stack+(('return',following),),kernel)
                if match[1]:
                    add(following,stack,kernel)
            elif match := re.fullmatch(r'(?:JP|JR) (?:(\w+),)?#([0-9A-F]{4})',op):
                add(int(match[2],16),stack,kernel)
                if match[1]:
                    add(following,stack,kernel)
            elif match := re.fullmatch(r'DJNZ #([0-9A-F]{4})',op):
                add(int(match[1],16),stack,kernel)
                add(following,stack,kernel)
            elif op=='RET' or re.fullmatch(r'RET \w+',op):
                finish()
                if op!='RET':
                    add(following,stack,kernel)
            else:
                assert not op.startswith(('JP ','JR ','RET','HALT')),row
                add(following,stack,kernel)
        assert terminal_states and 'original' in summaries
        own = {address for row in stores.values() for address in range(row['target'],row['target']+row['size'])}
        combined = own|set(glyph['nonpixel_written_addresses'])
        cases.append(dict(name=name,entry=entry_pc,abstract_states=len(visited),
            original_instructions_checked=len(addresses),instruction_addresses=sorted(addresses),
            direct_nonstack_stores=[stores[pc] for pc in sorted(stores)],
            fixed_nonstack_written_addresses=sorted(combined),call_targets=sorted(calls),
            glyph_summary_modes=sorted(summaries),pixel_writes_possible=pixel_writes_possible,
            pixel_write_domain_inclusive=[0x4000,0x57FF],
            maximum_stack_bytes_below_entry_SP=maximum_bytes,
            external_return_states=len(terminal_states),kernel_original_on_every_external_return=True,
            own_indirect_or_block_writes_reached=False,nonstack_bank4_window_written=False))
    return dict(passed=True,method='all_print_chain_branches_with_typed_stack_and_verified_glyph_summary',
        original_disk_sha256=digest,control_flow_sha256=sha256(flow_bytes).hexdigest(),
        profiles=cases,reused_evidence_sha256=evidence,LineEndCode_variants=['JP BD08','RET'],
        summary_rechecks_output_flags=False,all_condition_outcomes_explored=True,
        termination_for_all_text_inputs_proved=False,
        assumptions=['Исходные опкоды сохранны кроме предусмотренных операндов ширины, разделителя и LineEndCode',
                     'KernelPrefix исходно 68 48 26, сухая подмена изменяется только исходным SkipJustifyRow',
                     'Выполнены условия доказательств DrawGlyph, его маршрутов и таблиц ULA',
                     'Память читаема, CPU-стек не перекрывает код, таблицы, управляющие поля, заголовки моделей и C23B',
                     'IRQ, NMI, повторный вход и посторонние писатели не вмешиваются'],
        CPU_executed=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result=inspect()
    (ROOT/'Tools/Disasm/Reports/D3DTextChainWritesInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps([{key:row[key] for key in ('name','abstract_states','original_instructions_checked',
          'fixed_nonstack_written_addresses','maximum_stack_bytes_below_entry_SP')} for row in result['profiles']],indent=2))
