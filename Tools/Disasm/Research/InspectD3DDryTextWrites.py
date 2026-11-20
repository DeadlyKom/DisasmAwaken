"""Область записей CountTextRows с исходным сухим глифом, без исполнения CPU."""
from collections import deque
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckPreviewStateDirectWriters import absolute_store
from PreviewModelPrimitiveStreams import tables

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT/'Tools/Disasm/Reports'
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    digest = sha256(disk).hexdigest()
    assert digest == '55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entries = {row['slot']:row for row in manifest['entries']}
    d3d = entries[6]
    data = disk[d3d['offset']:d3d['offset']+d3d['length']]
    protected = {0xC23B}|{0xC000+row['offset'] for stream in tables(data)
                           for row in stream['records'] if not row['line']}
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code = {row['address']:row for region in flow if region['name']=='Station'
            for row in region['instructions']}
    # Проверка команд подмены ядра и точного исходного префикса.
    patch = {0xAD3B:'LD A,#C3',0xAD3D:'LD (#AED5),A',0xAD40:'LD DE,#B514',
             0xAD43:'LD (#AED6),DE',0xAD9A:'LD A,#68',0xAD9C:'LD (#AED5),A',
             0xAD9F:'LD DE,#2648',0xADA2:'LD (#AED6),DE'}
    assert all(code[pc]['operation']==op for pc,op in patch.items())
    prefix = b''.join(bytes.fromhex(code[pc]['hex']) for pc in (0xAED5,0xAED6,0xAED7))
    assert prefix[:3] == bytes.fromhex('684826')
    # Обход обеих сторон условий, стек различает сохранённые данные и адреса CALL.
    pending = deque([(0xA82D,(('return',None),),'original')])
    visited = set()
    instruction_addresses = set()
    writes = {}
    calls = set()
    terminal_states = set()
    maximum_words = 1
    dry_kernel_entries = 0
    while pending:
        state = pending.popleft()
        if state in visited:
            continue
        visited.add(state)
        pc,stack,kernel = state
        assert len(stack)<=32, ('Неограниченный рост стека',hex(pc))
        maximum_words = max(maximum_words,len(stack))
        row = code[pc]
        instruction_addresses.add(pc)
        raw = bytes.fromhex(row['hex'])
        physical = entries[row['slot']]['offset']+row['offset']
        assert row['slot']==4 and disk[physical:physical+len(raw)]==raw
        op = row['operation']
        following = pc+len(raw)
        def add(next_pc,new_stack=stack,new_kernel=kernel):
            pending.append((next_pc,new_stack,new_kernel))
        if pc == 0xAED5:
            assert kernel=='dry', ('Достигнуто пиксельное ядро без подмены',kernel)
            dry_kernel_entries += 1
            add(0xB514)
            continue
        # Исключение скрытой смены SP и неучтённых косвенных записей.
        assert not re.match(r'(?:LD|INC|DEC) SP\b|EX \(SP\)',op),row
        indirect_write = (re.match(r'LD \((?:HL|DE|BC|I[XY])',op)
                          or re.match(r'(?:SET|RES) .*,\(',op)
                          or re.match(r'(?:INC|DEC|RL|RLC|RR|RRC|SLA|SRA|SLL|SRL) \(',op)
                          or op in ('LDI','LDIR','LDD','LDDR','RLD','RRD','INI','INIR','IND','INDR'))
        assert not indirect_write, ('Косвенная запись на сухом пути',row)
        store = absolute_store(raw)
        if store:
            address,size = store
            assert not set(range(address,address+size))&protected,row
            writes[pc] = dict(pc=pc,operation=op,target=address,size=size)
        if pc == 0xAD3D:
            assert kernel=='original'
            kernel='partial_dry'
        elif pc == 0xAD43:
            assert kernel=='partial_dry'
            kernel='dry'
        elif pc == 0xAD9C:
            assert kernel=='dry'
            kernel='partial_original'
        elif pc == 0xADA2:
            assert kernel=='partial_original'
            kernel='original'
        if op.startswith('PUSH '):
            add(following,stack+(('data',None),),kernel)
        elif op.startswith('POP '):
            assert stack and stack[-1][0]=='data', ('Снятие адреса возврата как данных',row,stack)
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
            assert stack and stack[-1][0]=='return', ('RET снимает данные',row,stack)
            target = stack[-1][1]
            if target is None:
                assert len(stack)==1 and kernel=='original'
                terminal_states.add(state)
            else:
                add(target,stack[:-1],kernel)
            if op!='RET':
                add(following,stack,kernel)
        else:
            assert not op.startswith(('JP ','JR ','RET','HALT')),row
            add(following,stack,kernel)
    assert terminal_states and dry_kernel_entries
    assert 0xA397 not in {row['target'] for row in writes.values()}
    result = dict(passed=True,method='all_conditional_paths_with_typed_call_stack_and_dry_glyph_patch',
        entry=0xA82D,original_disk_sha256=digest,control_flow_sha256=sha256(flow_bytes).hexdigest(),
        abstract_states=len(visited),original_instruction_addresses=sorted(instruction_addresses),
        original_instructions_checked=len(instruction_addresses),call_targets=sorted(calls),
        direct_nonstack_writers=[writes[pc] for pc in sorted(writes)],
        nonstack_written_addresses=sorted({address for row in writes.values()
                                          for address in range(row['target'],row['target']+row['size'])}),
        indirect_or_block_stores_reached=False,pixel_kernel_reached=False,
        dry_kernel_abstract_entries=dry_kernel_entries,external_return_states=len(terminal_states),
        kernel_original_on_every_external_return=True,
        maximum_stack_words_including_external_return=maximum_words,
        maximum_stack_bytes_below_entry_SP=2*(maximum_words-1),
        protected_header_count=len(protected)-1,protected_fill_mode_address=0xC23B,
        protected_addresses_written=False,termination_for_all_text_inputs_proved=False,
        assumptions=['Исходные инструкции и таблица ширин доступны, вход начинается с CountTextRows',
                     'Префикс ядра исходно 68 48 26, изменяется только проверенными командами сухого прохода',
                     'CPU-стек не перекрывает код, управляющие поля, заголовки моделей и C23B',
                     'IRQ, NMI, внешние писатели и повторный вход не вмешиваются'],
        CPU_executed=False,assembly_executed=False,native_execution=False)
    return result


if __name__=='__main__':
    result=inspect()
    (ROOT/'Tools/Disasm/Reports/PreviewDryTextWritesInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('passed','abstract_states','original_instructions_checked',
          'nonstack_written_addresses','maximum_stack_bytes_below_entry_SP')},indent=2))
