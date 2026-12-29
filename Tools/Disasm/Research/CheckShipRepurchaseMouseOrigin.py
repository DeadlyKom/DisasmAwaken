"""Обращения к транспорту при попытке покупки после достигнутой продажи корабля.

Документация: ../../../Docs/StationTransportTradeTables.md#покупка-после-достигнутой-продажи
Маски: ../../../Docs/PreviewEdgeMaskPages.md#маски-при-попытке-покупки-после-продажи
"""
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import sys

import CheckShipSaleMouseOrigin as sale
from skoolkit.simutils import PC, SP

ROOT = Path(__file__).resolve().parents[3]


def check(*, purchase_budget=None, after_purchase=None, model_row=0):
    prices = (44000, 40000, 35000, 34000, 27000)
    capacities = (90, 60, 70, 72, 80)
    assert 0 <= model_row < len(prices)
    price, capacity = prices[model_row], capacities[model_row]
    assert purchase_budget in (None, price - 1, price)
    ship = model_row + 1
    reports = ROOT/'Tools/Disasm/Reports'
    parent_path = reports/'ShipSaleMouseOriginVerification.json'
    previous = parent_path.read_bytes()
    original_loader = sale.opening.check_intro_transition
    running = active = False
    events, frames = [], []
    capacity_indices = []
    mask_events = Counter()
    mask_snapshots = {}
    state = {}
    continuation = None
    frame_steps = [0]

    def word(memory,address):
        return memory[address]+256*memory[address+1]

    def loader(*args,**kwargs):
        original_probe, original_phase = kwargs['cpu_probe'],kwargs['flight_check']

        def probe(cpu):
            original_probe(cpu)
            memory = cpu.memory

            class Watched(type(memory)):
                def __getitem__(self,address):
                    value = super().__getitem__(address)
                    if running and active and isinstance(address,int) and 0x9802<=address<=0x9838:
                        events.append(('read',address,cpu.registers[PC],value))
                    if running and active and isinstance(address,int) and 0xC000<=address<=0xC1FF and self.o7ffd&7==4:
                        mask_events['read',address,cpu.registers[PC],value] += 1
                    return value

                def __setitem__(self,address,value):
                    if running and active and isinstance(address,int) and 0x9802<=address<=0x9838:
                        events.append(('write',address,cpu.registers[PC],value))
                    if running and active and isinstance(address,int) and 0xC000<=address<=0xC1FF and self.o7ffd&7==4:
                        mask_events['write',address,cpu.registers[PC],value] += 1
                    return super().__setitem__(address,value)

            memory.__class__ = Watched
            for opcode,operation in enumerate(tuple(cpu.opcodes)):
                def execute(operation=operation):
                    nonlocal running
                    if active:
                        frame_steps[0] += 1
                        assert frame_steps[0]<2000000,('frame_instruction_limit',hex(cpu.registers[PC]))
                        if cpu.registers[PC]==0xC5F9 and memory.o7ffd&7==6:
                            capacity_indices.append(word(memory,cpu.registers[SP]))
                    running = True
                    try:
                        operation()
                    finally:
                        running = False
                cpu.opcodes[opcode] = execute

        def phase(cpu,ports,basic,dos,set_rom,*,mark_context):
            nonlocal active, continuation
            parent = original_phase(cpu,ports,basic,dos,set_rom,mark_context=mark_context)
            memory,mouse = cpu.memory,cpu.tracer
            state.update(before_ship=memory[0x9849],before_money=word(memory,0x984E),
                         before_capacity=memory[0x9851],table_before=bytes(memory[0x9802:0x9839]).hex())
            assert state['before_ship']==255 and state['before_money']==14000
            if purchase_budget is not None:
                memory[0x984E],memory[0x984F]=purchase_budget&255,purchase_budget>>8
                state['prepared_purchase_budget']=purchase_budget
            mask_snapshots['before'] = bytes(memory.banks[4][:512])
            active = True

            def frame(key,buttons,label,model_row=None,nudge=0):
                assert (cpu.registers[PC],cpu.registers[SP],memory.o7ffd)==(0x9A81,0x5FFF,0x10)
                cells = []
                for row in range(24):
                    for column in range(32):
                        owner = memory[0x8600+32*row+column]
                        if owner and word(memory,0x8500+2*(owner-1))==key:
                            cells.append((column,row))
                assert cells,('item_not_visible',key,label)
                if model_row is not None:
                    y = 8*memory[0xF0FD+16*key+1]+28+8*model_row
                    cells = [(c,r) for c,r in cells if r==y//8]
                    assert cells,('row_not_visible',model_row,y,label)
                column,row = cells[min(len(cells)//2+nudge,len(cells)-1)]
                x = 8*column+4
                if model_row is None:
                    y = 8*row+4
                mouse.x,mouse.y,mouse.buttons = x//2,(-y//2)&255,buttons
                mouse.release_after_samples,mouse.button_samples = None,[]
                # Проверка возврата реального интерфейсного прохода ограничена числом инструкций.
                frame_steps[0] = 0
                cpu.run(0x9A81,0x9A81,interrupts=True)
                assert (cpu.registers[SP],memory.o7ffd)==(0x5FFF,0x10)
                frames.append(dict(label=label,key=key,buttons=buttons,row=memory[0x67D7],
                    ship=memory[0x9849],money=word(memory,0x984E),owned_mode=memory[0x79DD]))

            def click(key,label,model_row=None):
                for index,buttons in enumerate((255,255,253,255,255,255)):
                    if index and not any(memory[0x8600+i] and word(memory,0x8500+2*(memory[0x8600+i]-1))==key
                                         for i in range(768)):
                        break
                    frame(key,buttons,label+str(index),model_row)

            # После любой сделки исходный обработчик закрывает панели 25..30, открываем их снова мышью.
            for attempt in range(3):
                click(7,'reopen_ships_'+str(attempt))
                if any(memory[0x8600+i] and word(memory,0x8500+2*(memory[0x8600+i]-1))==29
                       for i in range(768)):
                    break
            click(29,'purchase_mode')
            assert memory[0x79DD]==0 and memory[0x6906]==0
            click(25,'raise_list',0)
            for attempt in range(4):
                frame(25,255,'hover_ship6_'+str(attempt),6,attempt&1)
                if memory[0x67D7]==6:
                    break
            state.update(row_after_attempted_six=memory[0x67D7],
                hover_rows=memory[0x67D2],panel_height=memory[0xF28D+3],
                preview_base=memory.banks[4][0x2148],
                final_attempted_pointer=list(memory[0x6307:0x6309]))
            assert (state['row_after_attempted_six'],state['hover_rows'],state['preview_base'])==(0,5,1),state
            if model_row:
                for attempt in range(4):
                    frame(25, 255, 'hover_purchase_row_' + str(attempt), model_row, attempt & 1)
                    if memory[0x67D7] == model_row:
                        break
                assert memory[0x67D7] == model_row, frames
            click(30,'confirm_purchase')
            state.update(after_ship=memory[0x9849],after_money=word(memory,0x984E),
                         after_capacity=memory[0x9851],table_after=bytes(memory[0x9802:0x9839]).hex())
            active = False
            mask_snapshots['after'] = bytes(memory.banks[4][:512])
            if after_purchase is not None:
                continuation = after_purchase(cpu, mouse, basic, dos, set_rom)
            return parent

        kwargs.update(cpu_probe=probe,flight_check=phase)
        return original_loader(*args,**kwargs)

    sale.opening.check_intro_transition = loader
    try:
        with redirect_stdout(io.StringIO()):
            parent = sale.check()
    finally:
        sale.opening.check_intro_transition = original_loader
        parent_path.write_bytes(previous)
    successful = purchase_budget == price
    expected_state=(ship,0,capacity) if successful else (255,14000 if purchase_budget is None else purchase_budget,50)
    assert (state['after_ship'],state['after_money'],state['after_capacity'])==expected_state,(state,events)
    assert state['table_before']==state['table_after']
    assert events and not any(row[0]=='write' for row in events)
    record = 0x9802 + 5 * ship
    price_reads=[('read',record + 1,0xC5F5,price & 255),('read',record + 2,0xC5F7,price >> 8)]
    capacity_read=('read',record,0xC605,capacity)
    expected_reads=price_reads+[capacity_read]+price_reads+[capacity_read] if successful else price_reads
    assert events==expected_reads, events
    assert capacity_indices==([ship,ship] if successful else [])
    unresolved = {0x9805+5*i for i in range(11)}|{0x9825+5*i for i in range(4)}
    assert not any(row[1] in unresolved for row in events)
    # Проверка физических таблиц и достигнутых читателей по исходному TRD.
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']==parent['original_disk_sha256']
    entries = {e['slot']:e for e in manifest['entries']}
    assert bytes.fromhex(state['table_before'])==disk[entries[4]['offset']+0x3802:entries[4]['offset']+0x3839]
    flow = json.loads((reports/'ControlFlow.json').read_bytes())
    code = {row['address']:row for group in flow if group['name']=='Text' for row in group['instructions']}
    for _,_,pc,_ in events:
        row = code[pc]
        offset = entries[row['slot']]['offset']+row['offset']
        raw = bytes.fromhex(row['hex'])
        assert disk[offset:offset+len(raw)]==raw
    assert parent_path.read_bytes()==previous
    # Проверка исходных масок и группировка фактических обращений по индексу заполнения.
    mask_file = entries[6]
    assert mask_snapshots['before']==disk[mask_file['offset']:mask_file['offset']+512]
    mask_reads = Counter()
    mask_readers = Counter()
    for (mode,address,pc,value),count in mask_events.items():
        if mode=='read':
            mask_reads[(address&15)//2] += count
            mask_readers[pc] += count
    mask_code = {row['address']:row for group in flow if group['name']=='D3D' for row in group['instructions']}
    for pc in mask_readers:
        row = mask_code[pc]
        offset = entries[row['slot']]['offset']+row['offset']
        raw = bytes.fromhex(row['hex'])
        assert disk[offset:offset+len(raw)]==raw
    mask_result = dict(reads_by_fill_index=dict(sorted(mask_reads.items())),
        original_reader_instructions_checked=len(mask_readers),
        reads_by_PC=[dict(PC=pc,operation=mask_code[pc]['operation'],count=n)
                     for pc,n in sorted(mask_readers.items())],
        reads=sum(mask_reads.values()),writes=sum(n for (m,a,p,v),n in mask_events.items() if m=='write'),
        additional_indices_reads=sum(n for index,n in mask_reads.items() if index>=5),
        full_512_bytes_preserved=mask_snapshots['before']==mask_snapshots['after'],
        original_mask_bytes_checked=True,scalar_CPU_accesses_only=True,
        current_bank_4_required=True,host_snapshot_reads_excluded=True,
        all_other_consumers_or_writers_excluded=False)
    if model_row == 0:
        assert mask_reads==Counter({1:789,2:1762,3:2103})
    assert mask_result['writes']==0 and mask_result['full_512_bytes_preserved']
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=parent['original_disk_sha256'],state=state,frames=frames,
        observed_accesses=[dict(mode=m,address=a,PC=p,value=v,count=n)
            for (m,a,p,v),n in sorted(Counter(events).items())],
        unknown_speed_and_skimmer_capacity_not_accessed=True,
        parent_report_byte_identical=True,physical_table_and_reader_bytes_checked=True,
        successful_purchase_proved=successful,selected_row_before_confirmation=model_row,capacity_indices_at_entry=capacity_indices,
        preview_mask_accesses=mask_result,
        only_mouse_inputs_changed=purchase_budget is None,CPU_registers_or_trade_fields_not_assigned=purchase_budget is None,
        observation_scope='after_sale_return_through_purchase_UI',
        full_game_or_all_other_consumers_proved=False,assembly_executed=False,native_execution=False,
        **({'continuation': continuation} if after_purchase is not None else {}))


if __name__=='__main__':
    purchase_profiles = sys.argv[1:]==['--price-boundary']
    assert purchase_profiles or not sys.argv[1:]
    if purchase_profiles:
        result = dict(passed=True,profiles=[check(purchase_budget=budget) for budget in (43999,44000)])
        filename = 'ShipRepurchasePriceBoundaryVerification.json'
    else:
        result = check()
        filename = 'ShipRepurchaseMouseOriginVerification.json'
    (ROOT/'Tools/Disasm/Reports'/filename).write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,profiles=2) if purchase_profiles else
                     dict(passed=True,state=result['state'],accesses=result['observed_accesses'])))
