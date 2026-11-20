"""Все адреса XOR-записей глифа при исходных маршрутах и адресных таблицах ULA.

Документация: Docs/GlyphRendering.md.
"""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

from InspectZ80 import decoder

ROOT = Path(__file__).resolve().parents[3]
DATA_ONLY = {'LD A,(DE)','LD A,C','LD C,#00','LD C,A','RRA','RR C','RL C',
             'RLA','RLCA','SRL A','XOR (HL)','XOR A','AND #01','AND #03',
             'AND #07','AND #0F','AND #1F','INC E'}


def trace_kernel(entry, screen, code, return_glyph, next_route):
    """Проекция исходных команд на адрес HL, значения строк глифа остаются произвольными."""
    pc = entry
    h,l = divmod(screen,256)
    a = carry = None
    swapped = False
    writes = []
    for _ in range(2048):
        row = code[pc]
        op = row['operation']
        following = pc+len(bytes.fromhex(row['hex']))
        if op in DATA_ONLY:
            a = carry = None
        elif op == 'LD (HL),A':
            assert not swapped
            writes.append(256*h+l)
        elif op == 'INC H':
            h = (h+1)&255
        elif op == 'INC L':
            l = (l+1)&255
        elif op == 'DEC L':
            l = (l-1)&255
        elif op == 'LD A,L':
            a = l
        elif op == 'LD A,H':
            a = h
        elif op == 'ADD A,#20':
            assert a is not None
            total = a+32
            a,carry = total&255,total>255
        elif op == 'SUB #08':
            assert a is not None
            a,carry = (a-8)&255,a<8
        elif op == 'LD L,A':
            assert a is not None
            l = a
        elif op == 'LD H,A':
            assert a is not None
            h = a
        elif op == 'EXX':
            # Табличная пара меняется местами с рабочей только перед конечной передачей.
            assert not swapped
            if following == return_glyph:
                return return_glyph,256*h+l,writes
            assert code[following]['operation'] in (f'JP #{return_glyph:04X}',f'JP #{next_route:04X}')
            swapped = True
        elif match := re.fullmatch(r'JR C,#([0-9A-F]{4})',op):
            assert carry is not None
            if carry:
                following = int(match[1],16)
        elif match := re.fullmatch(r'JP #([0-9A-F]{4})',op):
            target = int(match[1],16)
            assert swapped and target in (return_glyph,next_route)
            return target,256*h+l,writes
        else:
            raise AssertionError(('Неучтённая команда адресного ядра',hex(pc),op))
        pc = following
    raise AssertionError(('Ядро не достигло конечной передачи',hex(entry)))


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
    dis = decoder(memory)
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    station = next(region['instructions'] for region in flow if region['name']=='Station')
    functions = json.loads((reports/'Functions.json').read_bytes())
    kernels = [row for row in functions if row['region']=='Station'
               and re.fullmatch(r'(?:Draw|Split)Glyph(?:Shift|Edge)[0-7]',row['name'])]
    assert len(kernels)==30
    code = {}
    # Проверка каждого байта и независимого декодирования всех тридцати ядер.
    for function in kernels:
        for row in station:
            if function['offset'] <= row['offset'] < function['end_offset']:
                raw = bytes.fromhex(row['hex'])
                base = entry['offset']+row['offset']
                assert disk[base:base+len(raw)] == raw
                decoded = dis.disassemble(row['address'],row['address']+1,'h')[0]
                assert decoded.operation==row['operation'] and decoded.bytes==raw
                code[row['address']] = row
    symbols = json.loads((reports/'Symbols.json').read_bytes())
    return_glyph = symbols['Station.ReturnGlyph.Entry']
    next_route = symbols['Station.DrawGlyph.NextRoute']
    # Проверка всех 128 физических маршрутов по числу строк до границы и после неё.
    routes = {}
    for shift in range(8):
        for edge in range(2):
            suffix = ('Edge' if edge and shift else 'Shift')+str(shift)
            for phase in range(8):
                index = (2*shift+edge)*8+phase
                offset = 0x3200+4*index
                first = int.from_bytes(source[offset:offset+2],'little')
                second = int.from_bytes(source[offset+2:offset+4],'little')
                name = ('Entry' if phase==1 else 'Rows'+str(8-phase)) if phase else 'Entry'
                prefix = 'Split' if phase else 'Draw'
                assert first == symbols[f'Station.{prefix}Glyph{suffix}.{name}']
                assert second == (symbols[f'Station.DrawGlyph{suffix}.Rows{phase}'] if phase else 0)
                routes[shift,edge,phase] = first,second
    def address(y,column):
        return 0x4000+2048*(y//64)+256*(y&7)+32*((y//8)&7)+column
    all_writes = set()
    cases = stores = 0
    # Сопоставление адресного выполнения с независимым порядком пиксельных строк для всех допустимых начал.
    for y in range(185):
        for x in range(256):
            shift,column,phase = x&7,x//8,y&7
            first,second = routes[shift,int(column==31),phase]
            stop,screen,writes = trace_kernel(first,address(y,column),code,return_glyph,next_route)
            if phase:
                assert stop==next_route
                assert screen==address(y+8-phase,column)
                stop,screen,tail = trace_kernel(second,screen,code,return_glyph,next_route)
                writes += tail
            assert stop==return_glyph
            expected = []
            for row in range(8):
                expected.append(address(y+row,column))
                if shift and column!=31:
                    expected.append(address(y+row,column)+1)
            assert writes==expected,(x,y,writes,expected)
            assert all(0x4000<=target<0x5800 for target in writes)
            all_writes.update(writes)
            stores += len(writes)
            cases += 1
    assert cases==47360 and all_writes==set(range(0x4000,0x5800))
    return dict(passed=True,method='address_projection_of_original_kernels_all_physical_origins',
        original_disk_sha256=digest,control_flow_sha256=sha256(flow_bytes).hexdigest(),
        kernel_functions=len(kernels),kernel_instructions_checked=len(code),physical_routes=len(routes),
        origin_cases=cases,physical_x=[0,255],physical_y=[0,184],pixel_store_events=stores,
        pixel_write_domain_inclusive=[min(all_writes),max(all_writes)],distinct_pixel_addresses=len(all_writes),
        every_store_order_matches_independent_row_formula=True,
        arbitrary_pixel_values_cannot_change_address_projection=True,
        data_only_operations=sorted(DATA_ONLY),glyph_values_or_pixel_results_modelled=False,
        assumptions=['Ядро получает принятые DrawGlyph физические X и Y и правильный кадр FGlyphFrame',
                     'Маршруты по 9200 и таблицы ULA 8200/8300/8400 исходные и сохранны',
                     'Код и DispatchTarget не меняются посторонними писателями, IRQ, NMI или повторным входом',
                     'CPU-стек отделён от кода, таблиц и защищённых данных'],
        setup_dispatch_and_nonpixel_writes_proved=False,CPU_executed=False,
        assembly_executed=False,native_execution=False)


def inspect_setup():
    """Непиксельные записи и подготовка адреса/маршрута исходными командами."""
    from CheckPreviewStateDirectWriters import absolute_store
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import get_registers,PC,SP,H,L,xH,xL
    reports = ROOT/'Tools/Disasm/Reports'
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    digest = sha256(disk).hexdigest()
    assert digest == '55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entry = next(row for row in manifest['entries'] if row['slot']==4)
    source = disk[entry['offset']:entry['offset']+entry['allocated_length']]
    class Memory(list):
        def __init__(self):
            super().__init__([0]*65536)
            self.recording = False
            self.writes = []
        def __setitem__(self,index,value):
            if self.recording:
                assert isinstance(index,int)
                self.writes.append((index,value))
            super().__setitem__(index,value)
    memory = Memory()
    memory[0x6000:] = source
    def address(y,column=0):
        return 0x4000+2048*(y//64)+256*(y&7)+32*((y//8)&7)+column
    for i in range(256):
        memory[0x8200+i] = address(i)>>8
        memory[0x8300+i] = address(i)&255
        memory[0x8400+i] = i>>3
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    station = next(region['instructions'] for region in flow if region['name']=='Station')
    functions = json.loads((reports/'Functions.json').read_bytes())
    names = {'DrawGlyph','ReturnGlyph','GlyphHeightError','GlyphWidthError',
             'GlyphOriginXError','GlyphOriginYError','GlyphBottomError'}
    owners = [row for row in functions if row['region']=='Station' and row['name'] in names]
    assert len(owners)==7
    scoped = [row for row in station if any(owner['offset']<=row['offset']<owner['end_offset'] for owner in owners)]
    stores = []
    dis = decoder(memory)
    # Проверка полного непиксельного тела, всех выходов и собственных команд записи.
    for row in scoped:
        raw = bytes.fromhex(row['hex'])
        physical = entry['offset']+row['offset']
        assert disk[physical:physical+len(raw)]==raw
        decoded = dis.disassemble(row['address'],row['address']+1,'h')[0]
        assert decoded.operation==row['operation'] and decoded.bytes==raw
        op = row['operation']
        assert not (re.match(r'LD \((?:HL|DE|BC|I[XY])',op)
                    or re.match(r'(?:SET|RES) .*,\(',op)
                    or re.match(r'(?:INC|DEC|RL|RLC|RR|RRC|SLA|SRA|SLL|SRL) \(',op))
        assert op not in ('LDI','LDIR','LDD','LDDR','RLD','RRD','INI','INIR','IND','INDR')
        store = absolute_store(raw)
        if store:
            stores.append(dict(pc=row['address'],target=store[0],size=store[1],operation=op))
    assert [(row['target'],row['size']) for row in stores]==[(0x6320,1),(0xAF0A,2)]
    assert len([row for row in scoped if row['operation'].startswith('PUSH ')])==7
    assert len([row for row in scoped if row['operation'].startswith('POP ')])==7
    assert all(not row['operation'].startswith('CALL ') for row in scoped)
    # Исключение зависимости адреса и маршрута от входных F, единственный JP читает Z после AND.
    prefix = [row for row in station if 0xAED5<=row['address']<0xAF09]
    assert [(row['address'],row['operation']) for row in prefix if row['operation'].startswith(('JP ','JR ','CALL ','RET'))] == [
        (0xAEEC,'JP NZ,#AEF0')]
    assert next(row['operation'] for row in prefix if row['address']==0xAEEA)=='AND #1F'
    assert not any(row['operation'].startswith(('ADC ','SBC ','RLA','RRA','RL ','RR ','CCF','SCF')) for row in prefix)
    cpu = Simulator(memory)
    cases = 0
    memory.recording = True
    # Каждый принятый физический X/Y отдельно проходит исходную подготовку до изменяемого JP.
    for y in range(185):
        for x in range(256):
            memory.writes.clear()
            cpu.registers[:] = get_registers({'PC':0xAED5,'SP':0x7FFE,'BC':y*256,
                'AF':y*256,'^AF':x*256,'DE':0x8A00,'IX':0x2468,'IY':0x5C3A},None,False)
            for _ in range(64):
                if cpu.registers[PC]==0xAF09:
                    break
                cpu.run()
            else:
                raise AssertionError(('Подготовка не достигла Dispatch',x,y,cpu.registers[PC]))
            assert cpu.registers[H]*256+cpu.registers[L]==address(y,x//8)
            route_index = (2*(x&7)+int(x//8==31))*8+(y&7)
            route = 0x9200+4*route_index
            expected = memory[route]+256*memory[route+1]
            assert memory[0xAF0A]+256*memory[0xAF0B]==expected
            assert cpu.registers[xH]*256+cpu.registers[xL]==route+2
            assert memory.writes==[(0xAF0A,expected&255),(0xAF0B,expected>>8)]
            assert cpu.registers[SP]==0x7FFE
            cases += 1
    pixel_path = reports/'GlyphPixelWriteDomainInspection.json'
    pixel = json.loads(pixel_path.read_bytes())
    assert pixel['passed'] and pixel['original_disk_sha256']==digest
    assert pixel['control_flow_sha256']==sha256(flow_bytes).hexdigest()
    assert pixel['origin_cases']==cases==47360 and pixel['pixel_write_domain_inclusive']==[0x4000,0x57FF]
    return dict(passed=True,method='original_nonpixel_bodies_and_CPU_setup_bridge_to_pixel_domain',
        original_disk_sha256=digest,control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_nonpixel_instructions_checked=len(scoped),direct_nonpixel_stores=stores,
        nonpixel_written_addresses=[0x6320,0xAF0A,0xAF0B],
        own_push_words=7,own_stack_bytes_below_entry_SP=14,
        setup_cases=cases,setup_entry=0xAED5,setup_stop_before_dispatch=0xAF09,
        screen_address_and_route_formula_verified=True,setup_writes_only_dispatch_operand=True,
        reused_pixel_proof_sha256=sha256(pixel_path.read_bytes()).hexdigest(),
        pixel_write_domain_inclusive=pixel['pixel_write_domain_inclusive'],
        initial_flag_values_exhausted=False,initial_flags_cannot_affect_setup_address_or_route=True,
        full_DrawGlyph_CPU_execution=False,
        prefix_CPU_executed=True,kernel_CPU_executed=False,CPU_executed=True,
        assumptions=['Подготовка получает физические X=0..255 и Y=0..184 после проверок DrawGlyph',
                     'Префикс исходный, таблицы ULA и маршруты исходные и сохранны',
                     'Код, стек и DispatchTarget не меняются IRQ, NMI, повторным входом или внешними писателями',
                     'FGlyphFrame и обычный адрес возврата доступны и не перекрывают код, таблицы или защищённые данные'],
        assembly_executed=False,native_execution=False)


if __name__=='__main__' and '--setup-domain' in sys.argv:
    result=inspect_setup()
    (ROOT/'Tools/Disasm/Reports/GlyphSetupWriteDomainInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('passed','original_nonpixel_instructions_checked',
          'nonpixel_written_addresses','setup_cases','own_stack_bytes_below_entry_SP')},indent=2))
elif __name__=='__main__':
    result=inspect()
    (ROOT/'Tools/Disasm/Reports/GlyphPixelWriteDomainInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('passed','kernel_functions','kernel_instructions_checked',
          'physical_routes','origin_cases','pixel_write_domain_inclusive','pixel_store_events')},indent=2))
