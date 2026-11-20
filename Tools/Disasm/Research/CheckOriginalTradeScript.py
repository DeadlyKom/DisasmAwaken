"""Исходный, не подменённый сценарий LANG для событий 9, 10 и 11."""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,H,L,D,E,C,PC,SP,I,IFF,IM
from CheckRowHighlight import make_context
from CheckScreenUpdate import PortTrace,put
from CheckWeightedLoad import reference as weighted_load
from CheckExpressionControl import LangWorkspaceMemory, PREFIX_START, PREFIX_PROVEN_END


def store7(old,result):
    result&=65535
    low=127 if result>>8 else result&127
    return (old&128)|low


def reference(event,stock,cargo,price,credits,projected_load,capacity):
    messages=[];stop=False
    if event==9:
        # Исходный Q не входит в таблицу чтения, строка проверки наличия пропускается.
        if price>credits:messages=[0];stop=True
        elif projected_load>capacity:messages=[2];stop=True
        elif cargo>=120:messages=[5];stop=True
        else:
            cargo=store7(cargo,cargo+1);credits=max(0,credits-price);stock=store7(stock,max(0,(stock&127)-1))
    else:
        if cargo==0:messages=[8];stop=True
        elif stock&128:
            messages=[9];stop=True;credits=max(0,credits-1000);cargo=store7(cargo,0)
        else:
            amount=1 if event==10 else cargo
            total=min(65535,credits+price*amount)
            if total>65000:messages=[10]
            credits=total;stock=store7(stock,(stock&127)+amount);cargo=store7(cargo,cargo-amount)
    return stock,cargo,credits,messages,stop


def main():
    _,_,banks=make_context();manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_text('utf-8'));entry=next(e for e in manifest['entries'] if e['slot']==5);lang=(ROOT/(entry['path']+'.sectors.bin')).read_bytes();banks[6][:len(lang)]=list(lang)
    functions=json.loads((ROOT/'Tools/Disasm/Reports/Functions.json').read_text('utf-8'));skip_line=next(f['address'] for f in functions if f['region']=='Text' and f['name']=='SkipLine')
    raw_script=lang[0xA8F:];active=raw_script[:raw_script.index(0)+1];q_address=0xCA8F+active.index(b'Qn');assert 81 not in [banks[6][0x983+3*i] for i in range(36)]
    initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
    cases=invalid_q=overflow_continued=empty_stock_buys=illegal_fines=0;counts={9:0,10:0,11:0};messages_seen={};ports=0
    prefix_cases=0;prefix_example=None
    def execute(event,stock,cargo,price,credits,capacity=255):
        nonlocal cases,invalid_q,overflow_continued,empty_stock_buys,illegal_fines,ports,prefix_cases,prefix_example
        page=0x16 if cases&1 else 0x1E;m=LangWorkspaceMemory(banks=[b.copy() for b in banks],out7ffd=page);s=Simulator(m);trace=PortTrace(s);s.set_tracer(trace)
        index=cases%30;base=index//2;selected=index-base;m[0x6306]=page;m[0x983A]=event;m[0x7026]=base;m[0x7068]=selected;m[0x984A]=255;m[0x9851]=capacity
        # Остальные грузы и оснащение пусты, исходные таблицы физических весов не меняются.
        put(m,0x9852,bytes(60));put(m,0x988E,bytes(52));put(m,0x98F6,bytes(14));put(m,0x984E,credits.to_bytes(2,'little'))
        m[0x9555+2*index]=stock;m[0x9556+2*index]=price;m[0x9852+2*index]=cargo
        put(m,0x6E8B,[10,0]);put(m,0x9CA6,[0xDE,0xF3]);put(m,0xF3DE,[0x8A,0x6E,1,1]);m[0x9A82]=0xA7;m[0x6E91]=0xA7
        projected_load=weighted_load(bytearray(m[0:65536]),index)[0]
        put(m,0x7FFE,[255,63]);s.registers[:]=initial;s.registers[PC]=0xC000;observed=[];q_skips=0
        m.registers=s.registers
        for _ in range(220000):
            r=s.registers;pc=r[PC]
            if pc==0x3FFF:break
            if pc==0xA85F:observed.append(r[A])
            if pc==skip_line and r[8]*256+r[9]==q_address+1:q_skips+=1
            s.run()
        else:raise AssertionError(('instruction_limit',event,stock,cargo,price,credits,index,hex(s.registers[PC])))
        expected_stock,expected_cargo,expected_credits,expected_messages,stop=reference(event,stock,cargo,price,credits,projected_load,capacity)
        actual=(m[0x9555+2*index],m[0x9852+2*index],m[0x984E]+256*m[0x984F])
        assert actual==(expected_stock,expected_cargo,expected_credits),(event,stock,cargo,price,credits,index,actual,(expected_stock,expected_cargo,expected_credits),observed)
        assert observed==expected_messages and m[0x6E91]==(expected_messages[-1] if expected_messages else 0xA7)
        assert m.banks[6][0x28]==int(stop) and s.registers[SP]==0x8000 and m.o7ffd==page and m[0x6306]==page
        assert bytes(m.banks[6][0xA8F:len(lang)])==raw_script
        prefix_addresses=set(range(PREFIX_START,PREFIX_PROVEN_END)) if event==11 and cargo and not stock&128 else set()
        assert {address for address in m.reads if address>=PREFIX_START}==prefix_addresses
        assert {address for address in m.writes if address>=PREFIX_START}==prefix_addresses
        if prefix_addresses:
            m.check_nested_assignment(cargo)
            prefix_cases+=1
            if prefix_example is None:
                prefix_example=dict(event=event, price=price, cargo=cargo,
                                    reads=m.prefix_reads, writes=m.prefix_writes)
        assert q_skips==int(event==9),(event,stock,cargo,price,credits,q_skips,hex(q_address))
        memory=bytearray(m[0:65536]);assert m[0x9850]==weighted_load(memory,0xC0DB)[0]
        if expected_messages:assert m[0x9A82]==0
        invalid_q+=q_skips;overflow_continued+=expected_messages==[10];illegal_fines+=expected_messages==[9]
        empty_stock_buys+=event==9 and (stock&127)==0 and not expected_messages
        for message in expected_messages:messages_seen[message]=messages_seen.get(message,0)+1
        counts[event]+=1;cases+=1;ports+=len(trace.writes)
    # Проверка каждого байта количества и маркера в оригинальных трёх ветвях.
    for value in range(256):
        execute(9,value,value&127,17,2000)
        execute(10,value^128,value,17,65000)
        execute(11,value^128,value,17,65000)
    # Проверка денежных границ, нулевого остатка, лимита 120 и обоих старших разрядов.
    for event in (9,10,11):
        for price in (0,1,17,255):
            for credits in (0,1,999,1000,64999,65000,65535):
                for cargo in (0,1,119,120,127,128,255):
                    for stock in (0,1,127,128,129,255):execute(event,stock,cargo,price,credits)
    # Проверка всех вместимостей и границ шестнадцатой доли по всем тридцати индексам исходных весов.
    for capacity in range(256):execute(9,4,3,1,1000,capacity)
    for _ in range(30):
        for cargo in (0,15,16,119):
            for capacity in (0,1,127):execute(9,4,cargo,1,1000,capacity)
    report=dict(passed=True,cases=cases,per_event=counts,all_quantity_and_marker_bytes=True,original_script_bytes_unchanged=True,
                script_start=0xCA8F,active_script_bytes=len(active),invalid_q_address=q_address,invalid_q_skip_cases=invalid_q,
                overflow_message_then_trade_cases=overflow_continued,empty_stock_purchase_cases=empty_stock_buys,illegal_market_fine_cases=illegal_fines,
                queued_messages=messages_seen,ports_checked_as_real_banking=ports,all_ship_capacity_bytes=True,
                actual_interpreter_and_original_script_executed=True,actual_weight_tables_preserved=True,
                lang_nested_assignment_cases=prefix_cases,lang_nested_assignment_example=prefix_example,
                station_display_not_executed=True,irq_executed=False,native_execution=False,assembly_executed=False)
    (ROOT/'Tools/Disasm/Reports/OriginalTradeScriptVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


def check_mission_offer_cargo_aliases(selection_from_hover=False, *, map_codes=False,
                                    redraw_columns=False, wrapper_prefix=False,
                                    complete_wrapper=False, irq_hover=False,
                                    invoke_sale_callback=False, deferred_callback=False,
                                    release_frame=False, dispatch_activation=False,
                                    register_owner=False, press_frame=False):
    """Исходное событие 11 с подготовленным индексом вне грузового списка.

    Текст LANG не подменяется. Проверка не доказывает появление таких
    индексов через штатный интерфейс и не определяет смысл неизвестных слов.
    Профиль map_codes: ../../../Docs/AuxiliaryMapPoints.md#условный-писатель-исходной-продажи
    Профиль redraw_columns: ../../../Docs/TradePanel.md#от-рисунка-колонок-до-записи-исходной-продажи
    Профиль wrapper_prefix: ../../../Docs/TradePanel.md#банковая-обёртка-перед-экранным-обновлением
    Профиль complete_wrapper: ../../../Docs/TradePanel.md#полный-возврат-банковой-обёртки
    Профиль irq_hover: ../../../Docs/TradePanel.md#от-мышиного-irq-до-полного-возврата-продажи
    Профиль invoke_sale_callback: ../../../Docs/TradePanel.md#событие-из-исходного-sellcurrentcargo
    Профиль deferred_callback: ../../../Docs/TradePanel.md#установка-и-закрытие-отложенной-продажи
    Профиль release_frame: ../../../Docs/TradePanel.md#кадр-отпускания-с-продажей
    Профиль dispatch_activation: ../../../Docs/TradePanel.md#активация-продажи-через-диспетчер
    Профиль register_owner: ../../../Docs/TradePanel.md#владелец-кнопки-из-исходного-рисователя
    Профиль press_frame: ../../../Docs/TradePanel.md#кадры-нажатия-и-отпускания-из-опроса-мыши
    """
    import hashlib
    assert not (map_codes and selection_from_hover)
    assert not redraw_columns or selection_from_hover
    assert not wrapper_prefix or redraw_columns
    assert not complete_wrapper or wrapper_prefix
    assert not irq_hover or complete_wrapper
    assert not invoke_sale_callback or irq_hover
    assert not deferred_callback or invoke_sale_callback
    assert not release_frame or deferred_callback
    assert not dispatch_activation or release_frame
    assert not register_owner or dispatch_activation
    assert not press_frame or register_owner
    watch_start, watch_end = (0x99A3, 0x99AE) if map_codes else (0x98B0, 0x98BC)
    _,_,banks=make_context()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_text('utf-8'))
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
    # Сверка всех трёх входных файлов модели с физическими секторами оригинала.
    for slot in (4,5,7):
        physical=next(e for e in manifest['entries'] if e['slot']==slot)
        extracted=(ROOT/(physical['path']+'.sectors.bin')).read_bytes()
        assert extracted==disk[physical['offset']:physical['offset']+physical['allocated_length']]
    entry=next(e for e in manifest['entries'] if e['slot']==5)
    lang=(ROOT/(entry['path']+'.sectors.bin')).read_bytes()
    banks[6][:len(lang)]=list(lang)
    raw_script=lang[0xA8F:]
    active=raw_script[:raw_script.index(0)+1]
    assert b'=g-g' in active and len(active)==1161
    assert lang[0x6B4]==0x77  # Исходная LD (HL),A в общем семибитовом писателе.

    class OfferMemory(LangWorkspaceMemory):
        def __init__(self,**kwargs):
            super().__init__(**kwargs)
            self.offer_writes=[]

        def __setitem__(self,address,value):
            if isinstance(address,int) and watch_start<=address<watch_end and self.registers is not None:
                self.offer_writes.append(dict(pc=self.registers[PC],address=address,value=value))
            super().__setitem__(address,value)

    profiles=[]
    hover_controls=[]
    # Проверка каждого алиаса, семибитового чтения и сохранения старшего разряда.
    for index in (range(170,174) if map_codes else range(49,53)):
        for old in (0,1,127,128,129,255):
            page=0x16
            if complete_wrapper:
                from ProbeShipPreviewCallbacks import Fixture
                fixture=Fixture(banks,memory_type=OfferMemory)
                memory,cpu,trace=fixture.memory,fixture.sim,fixture.trace
                # Подготовка активных статусного и торгового элементов до начала проверяемой цепочки.
                put(memory,0x7F36,[0,0])
                put(memory,0xF0FD,[0,0,31,8,0,0])
                put(memory,0x7072,[34,0])
                memory[0x984B]=0
            else:
                memory=OfferMemory(banks=[b.copy() for b in banks],out7ffd=page)
                cpu=Simulator(memory)
                trace=PortTrace(cpu)
                cpu.set_tracer(trace)
            memory[0x6306]=page
            memory[0x983A]=11
            memory[0x7026]=index
            memory[0x7068]=0
            memory[0x984A]=255
            memory[0x9851]=255
            # Обнуление обычных количеств изолирует пересчёт загрузки от исходного оснащения.
            put(memory,0x9852,bytes(60))
            put(memory,0x988E,bytes(52))
            put(memory,0x98F6,bytes(14))
            put(memory,0x984E,(2000).to_bytes(2,'little'))
            memory[0x9555+2*index]=0
            memory[0x9556+2*index]=0
            target=0x9852+2*index
            memory[target]=old
            put(memory,0x6E8B,[10,0])
            put(memory,0x9CA6,[0xDE,0xF3])
            put(memory,0xF3DE,[0x8A,0x6E,1,1])
            memory[0x9A82]=0xA7
            memory[0x6E91]=0xA7
            selection=None
            if selection_from_hover:
                from CheckTradePanelHover import prepare_late_hover_selection
                before_selection=bytes(memory[watch_start:watch_end])
                # Контроль без изменения PointerY должен сохранить нормальный номер строки 0.
                if old==0:
                    if irq_hover:
                        from CheckTradePanelHover import make_late_mouse_interrupt
                        control_irq=make_late_mouse_interrupt(fixture,False)
                    else:
                        control_irq=None
                    hover_controls.append(prepare_late_hover_selection(
                        memory,cpu,index,pointer_leaves=False,redraw_columns=redraw_columns,
                        late_irq=control_irq))
                if irq_hover:
                    from CheckTradePanelHover import make_late_mouse_interrupt
                    hover_irq=make_late_mouse_interrupt(fixture,True)
                else:
                    hover_irq=None
                selection=prepare_late_hover_selection(memory,cpu,index,redraw_columns=redraw_columns,
                                                      late_irq=hover_irq)
                if irq_hover:
                    selection['irq_steps']=hover_irq.observation['steps']
                    assert selection['irq_executed'] and not selection['pointer_change_injected']
                assert bytes(memory[watch_start:watch_end])==before_selection
                # Прямой профиль выбирает LANG снаружи, профиль обёртки сохраняет станционный банк.
                if not wrapper_prefix:
                    memory.out7ffd(page)
                    memory[0x6306]=page
            before=bytes(memory[watch_start:watch_end])
            boundary_before=memory[watch_end] if map_codes else None
            installation_wakes=0
            if deferred_callback:
                # Подготовка видимого Item35 с исходными Flags и сохранённой геометрией.
                put(memory,0xF32D,[25,0,5,3,0x60])
                put(memory,0x7D78,[35,0])
                put(memory,0xE000,[0x77,0x7D,0x71,0x70,1,1])
                memory[0x9839]=0x80
                memory[0x9E78]=0
                put(memory,0x9E8B,[0x58,0x9A])
                put(memory,0x7FFE,[255,63])
                cpu.registers[:]=get_registers({'SP':0x7FFE,'I':0x80},{'iff':1,'im':2},False)
                # Снятие указателя исходным входом перед выбранным режимом проверки HALT и ISR.
                cpu.run(start=0x63C3,stop=0x3FFF)
                assert memory[0x9B16]==1
                if dispatch_activation:
                    # Перемещение к сохранённому прямоугольнику кнопки исходным опросом мыши.
                    trace.inputs.values[0xFBDF]=118
                    put(memory,0x7FFE,[255,63])
                    cpu.registers[SP]=0x7FFE
                    cpu.run(start=0x65A7,stop=0x3FFF)
                    assert memory[0x6307:0x6309]==[200,0] and memory[0x658C]==118
                    if register_owner:
                        # Построение владельцев исходной обёрткой Item35, без подстановки кода и пары.
                        put(memory,0x7FFE,[255,63])
                        cpu.registers[SP]=0x7FFE
                        owner_map_before=bytes(memory[0x8600:0x8900])
                        owner_pairs_before=bytes(memory[0x8500:0x8600])
                        fixture.run(0x7D77)
                        assert memory[0x8619]==1 and memory[0x8500:0x8502]==[35,0]
                        owner_map_expected=bytearray(owner_map_before)
                        for row in range(3):
                            owner_map_expected[32*row+25:32*row+30]=bytes([1])*5
                        assert bytes(memory[0x8600:0x8900])==owner_map_expected
                        assert bytes(memory[0x8500:0x8600])==bytes([35,0])+owner_pairs_before[2:]
                    else:
                        # Подготовка владельца в отдельном профиле диспетчера без рисования элемента.
                        memory[0x8619]=1
                        put(memory,0x8500,[35,0])
                    # Выбор исходного класса торговой панели до удаления других popup-групп.
                    assert banks[0][0x3321]==1
                    memory[0xF321]=1
                    memory[0x9A82]=1
                put(memory,0x7FFE,[255,63])
                cpu.registers[:]=get_registers({'SP':0x7FFE,'I':0x80,
                                              'DE':0xBEEF if dispatch_activation else 35,
                                              'AF':0x5AB6 if press_frame else 0x0142 if dispatch_activation else 0x8000},
                                             {'iff':1,'im':2},False)
                if dispatch_activation:
                    activation_hits=[]
                    def observe_activation(current,pc):
                        if pc in (0x9DBA,0x7D59,0x7D5C):activation_hits.append(pc)
                        if press_frame and pc==0x9DBA:
                            assert (cpu.registers[A],cpu.registers[F])==(2,2)
                        if pc==0x7D5C:
                            assert cpu.registers[A]==(1 if press_frame else 0x80)
                            assert (cpu.registers[D],cpu.registers[E])==(0,35)
                            assert memory[0x9839]==(1 if press_frame else 0x80)
                    if press_frame:
                        # Настоящий первый опрос нажатой кнопки с завершением настройки мыши.
                        memory[0x9AD0]=0
                        trace.inputs.values[0xFADF]=254
                        cpu.registers[PC]=0x9A81
                        for press_steps in range(220000):
                            pc=cpu.registers[PC]
                            if pc==0x9A81 and press_steps:break
                            observe_activation(fixture,pc)
                            if memory[pc]==0x76:fixture.wake(pc)
                            else:cpu.run()
                        else:raise AssertionError(('press_frame_instruction_limit',hex(pc)))
                        assert cpu.registers[SP]==0x7FFE and memory[0x9AD0]==2
                        assert memory[0x65C7:0x65C9]==[0,0]
                    else:
                        fixture.run(0x9DBA,observe_activation)
                    assert activation_hits==[0x9DBA,0x7D5C]
                else:
                    fixture.run(0x7D59)
                assert memory[0x9E78]==255 and memory[0x9E7E:0x9E80]==[35,0]
                assert memory[0x9E8B:0x9E8D]==[0x63,0x7D]
                assert memory[0xCCA4:0xCCA6]==[0x63,0x7D]
                assert memory[0x7068]==48 and bytes(memory[watch_start:watch_end])==before
                installation_wakes=fixture.wakes
                fixture.wakes=0
            put(memory,0x7FFE,[255,63])
            cpu.registers[:]=get_registers({'SP':0x7FFE,'IX':0x2468,'IY':0x5C3A,
                                          'HL':0x1357 if deferred_callback else 0,
                                          'DE':0x247A if deferred_callback else 0,
                                          'I':0x80 if complete_wrapper else 0},
                                         {'iff':1,'im':2} if complete_wrapper else None,False)
            cpu.registers[PC]=0x9E77 if deferred_callback else 0x7D63 if invoke_sale_callback else 0x7044 if wrapper_prefix else 0xC000
            if release_frame:
                # Подготовка прошлого нажатия и исходное снятие указателя перед IRQ кадра.
                if press_frame:
                    assert memory[0x9AD0]==2
                    trace.inputs.values[0xFADF]=255
                else:
                    memory[0x9AD0]=1
                memory[0x9A82]=1
                cpu.run(start=0x63C3,stop=0x3FFF)
                put(memory,0x7FFE,[255,63])
                cpu.registers[SP]=0x7FFE
                cpu.registers[PC]=0x9A81
            wrapper_ports_start=len(trace.writes)
            outer_ports_start=wrapper_ports_start
            interpreter_entries=0
            interpreter_returns=0
            wrapper_ports_end=None
            screen_calls=[]
            wrapper_return_to_callback=False
            close_entries=0
            close_context=None
            # Проверка записи события исходной обёрткой, прежнее значение намеренно отличается.
            if wrapper_prefix:
                assert memory.o7ffd==0x10 and memory[0x6306]==0x10
                memory[0x983A]=0xA7
                cpu.registers[A]=0x5A if invoke_sale_callback else 11
            memory.registers=cpu.registers
            for steps in range(220000):
                pc=cpu.registers[PC]
                if wrapper_prefix and pc==0x7054:
                    wrapper_ports_end=len(trace.writes)
                if release_frame and pc==0x9A81 and steps:
                    break
                if not release_frame and pc==(0x7054 if wrapper_prefix and not complete_wrapper else 0x3FFF):
                    break
                if release_frame and pc==0x9E77:
                    assert cpu.registers[C]==0 and cpu.registers[D]==(2 if press_frame else 1)
                    close_entries+=1
                    close_context=tuple(cpu.registers[index] for index in (H,L,D,E))
                if pc==0xC000 and memory.o7ffd&7==6:
                    interpreter_entries+=1
                    assert memory.o7ffd==page and memory[0x6306]==page
                    assert memory[0x983A]==11
                if wrapper_prefix and pc==0x704F:
                    interpreter_returns+=1
                    assert memory.o7ffd==page and memory[0x6306]==page
                    assert cpu.registers[SP]==(0x7FF4 if release_frame else 0x7FF6 if deferred_callback else 0x7FFC if invoke_sale_callback else 0x7FFE)
                if invoke_sale_callback and pc==0x7044:
                    assert cpu.registers[A]==11 and memory[0x7068]==48
                    if deferred_callback:
                        wrapper_ports_start=len(trace.writes)
                if deferred_callback and pc==0x7D63:
                    assert (cpu.registers[A],cpu.registers[F])==(0,0x44)
                    assert cpu.registers[SP]==(0x7FF6 if release_frame else 0x7FF8) and memory[0x9E78]==0
                if invoke_sale_callback and pc==0x7D71:
                    assert memory[0x7068]==255 and cpu.registers[SP]==(0x7FF6 if release_frame else 0x7FF8 if deferred_callback else 0x7FFE)
                    wrapper_return_to_callback=True
                if complete_wrapper and pc in (0x7F35,0x7071):
                    screen_calls.append(pc)
                if complete_wrapper and memory[pc]==0x76:
                    fixture.wake(pc)
                else:
                    cpu.run()
            else:
                raise AssertionError(('instruction_limit',index,old,hex(cpu.registers[PC])))
            # Сверка всего наблюдаемого диапазона исключает запись в соседние поля.
            expected=bytearray(before)
            expected[target-watch_start]=old&128
            assert bytes(memory[watch_start:watch_end])==expected,(index,old,memory.offer_writes)
            assert len(memory.offer_writes)==int(old!=0),(index,old,memory.offer_writes)
            if old:
                assert memory.offer_writes[0]['address']==target
                assert memory.offer_writes[0]['value']==old&128
                assert memory.offer_writes[0]['pc']==0xC6B4
            assert bytes(memory.banks[6][0xA8F:len(lang)])==raw_script
            final_page=0x10 if wrapper_prefix else page
            assert cpu.registers[SP]==(0x7FFE if release_frame or (wrapper_prefix and not complete_wrapper) else 0x8000)
            assert memory.o7ffd==final_page and memory[0x6306]==final_page
            assert interpreter_entries==1
            wrapper_ports=trace.writes[wrapper_ports_start:wrapper_ports_end]
            if wrapper_prefix:
                assert interpreter_returns==1
                assert wrapper_ports[0]==(0x7FFD,0x16) and wrapper_ports[-1]==(0x7FFD,0x10)
                assert all(port==0x7FFD and value in (0x10,0x16) for port,value in wrapper_ports)
                expected_ports=[(0x7FFD,value) for value in
                                ((0x16,0x10,0x16,0x10) if old==0 else (0x16,0x10))]
                assert wrapper_ports==expected_ports
            if map_codes:
                assert memory[watch_end]==boundary_before
            profiles.append(dict(index=index,target=target,before=old,after=memory[target],
                                 writes=memory.offer_writes,instructions=steps,selection=selection))
            if wrapper_prefix:
                profiles[-1].update(port_writes=wrapper_ports,interpreter_returns=interpreter_returns)
            if complete_wrapper:
                assert screen_calls==[0x7F35,0x7071]
                assert memory[0x7068]==(0 if invoke_sale_callback else 255) and memory[0x7063]==6
                assert fixture.wakes==(3 if release_frame else 2 if deferred_callback else 1) and memory[0x9B16]==0
                assert cpu.registers[I]==0x80 and cpu.registers[IM]==2 and cpu.registers[IFF]==1
                profiles[-1].update(IRQ_count=fixture.wakes,screen_calls=screen_calls,
                                   final_cargo_row=memory[0x7068],final_hover_rows=memory[0x7063],
                                   full_port_writes=trace.writes[outer_ports_start:])
            if invoke_sale_callback:
                assert wrapper_return_to_callback
                profiles[-1]['wrapper_returned_to_callback']=True
            if deferred_callback:
                assert memory[0x9E78]==0 and memory[0x9E8B:0x9E8D]==[0x58,0x9A]
                assert (cpu.registers[H],cpu.registers[L],cpu.registers[D],cpu.registers[E])==(close_context if release_frame else (0x13,0x57,0x24,0x7A))
                profiles[-1].update(installation_IRQ_count=installation_wakes,
                                   callback_cleared_after_close=True)
            if release_frame:
                assert close_entries==1 and memory[0x9AD0]==0
                profiles[-1].update(close_entries=close_entries,frame_returned_to_next_Frame=True)
    report=dict(passed=True,profiles=profiles,cases=len(profiles),event=11,
                original_disk_sha256=hashlib.sha256(disk).hexdigest(),
                input_slots_verified_against_original_disk=[4,5,7],
                original_script_sha256=hashlib.sha256(active).hexdigest(),
                original_script_bytes=len(active),original_script_unchanged=True,
                original_lang_sha256=hashlib.sha256(lang).hexdigest(),
                original_script_and_interpreter_executed=True,
                hover_controls_without_pointer_change=hover_controls,
                index_prepared_outside_ui=not selection_from_hover,
                real_hover_with_prepared_geometry_executed=selection_from_hover,
                columns_redrawn_before_hover=redraw_columns,
                observed_fields_preserved_by_redraw_and_hover=selection_from_hover,
                normal_ui_reachability_proven=False,
                historical_field_meaning_proven=False,irq_executed=False,
                native_execution=False,assembly_executed=False)
    if map_codes:
        from VerifySources import structure_symbols
        fields=structure_symbols()
        for row in profiles:
            offset=row['target']-watch_start
            name=f'FMapMarkerCodes.Unknown{offset:02d}'
            assert fields[name.upper()]==offset
            row['target_field']=name
        report.update(watched_range=[watch_start,watch_end],
            target_fields=sorted({row['target_field'] for row in profiles}),
            all_other_map_code_bytes_preserved=True,
            adjacent_settings_byte_99AE_preserved=True,
            target_writer_PC=0xC6B4, map_drawing_executed=False,
            codes_after_nonzero_sale_are_zero_or_0x80=True,
            ordinary_game_indices_170_to_173_proved=False)
    if wrapper_prefix:
        report.update(wrapper_prefix_executed=True,wrapper_entry=0x7044,
                      stopped_before_screen_update=0x7054,screen_update_executed=False,
                      bank_selection_by_original_instructions=True,
                      event_code_written_by_original_wrapper=True,
                      first_and_last_port_writes=[[0x7FFD,0x16],[0x7FFD,0x10]],
                      final_page_and_shadow=0x10,final_SP=0x7FFE,
                      wrapper_external_return_executed=False,
                      interpreter_return_executed=True)
    if complete_wrapper:
        report.update(screen_update_executed=True,stopped_before_screen_update=None,
                      wrapper_external_return_executed=True,final_SP=0x8000,
                      IRQ_executed=True,irq_executed=True,
                      IRQ_only_at_explicit_HALTs=True,music_disabled=True,
                      full_asynchronous_IRQ_timing_proven=False,
                      whole_bitmap_independent_oracle=False,
                      final_I=0x80,final_IM=2,final_IFF=1,
                      status_and_trade_drawers_executed=True)
    if irq_hover:
        report.update(real_mouse_IRQ_before_second_hover_hit=True,
                      pointer_coordinate_change_injected=False,
                      IRQ_only_at_explicit_HALTs=False,
                      hover_IRQ_boundary=0xA337,mouse_port_counters=[212,238],
                      pointer_Y_before_and_after_IRQ=[51,0],
                      IRQ_scope='один IRQ между проверками наведения и один в HALT обёртки, дополнительные IRQ в четырёх контролях без движения',
                      hover_IRQ_count=len(profiles)+len(hover_controls),
                      wrapper_IRQ_count=len(profiles))
    if invoke_sale_callback:
        report.update(sale_callback_executed=True,sale_callback_entry=0x7D63,
                      event_selected_by_original_callback=True,
                      entry_A_deliberately_not_event_code=0x5A,
                      wrapper_return_to_callback=0x7D71,final_cargo_row=0,
                      interface_event_dispatch_executed=False)
    if deferred_callback:
        report.update(installation_handler_executed=0x7D59,close_active_item_executed=0x9E77,
                      callback_installed_by_original_code=True,callback_cleared_by_original_code=True,
                      visible_Item35_geometry_prepared=[25,0,5,3],Item35_Flags=0x60,
                      pointer_suspended_before_activation_by_original_code=True,
                      callback_entry_AF=0x0044,callback_entry_SP=0x7FF8,
                      close_caller_HL_DE_preserved=True,
                      activation_IRQ_count=sum(row['installation_IRQ_count'] for row in profiles),
                      close_frame_IRQ_count=len(profiles),
                      IRQ_scope='IRQ между проверками наведения, IRQ в HALT активации, контура и торговой обёртки',
                      interface_event_dispatch_executed=False)
    if release_frame:
        report.update(station_release_frame_executed=True,prepared_previous_action=1,
                      prepared_EventEnabled=1,current_input_from_original_pollers_and_merge=True,
                      callback_entry_SP=0x7FF6,final_SP=0x7FFE,
                      station_Frame_stack_preserved=True,frame_halt_IRQ_count=len(profiles),
                      IRQ_scope='IRQ наведения, активации, кадра MainLoop, закрытия и торговой перерисовки',
                      stopped_at_next_Frame=0x9A81,MainLoop_external_return_executed=False)
    if dispatch_activation:
        report.update(interface_event_dispatch_executed=True,dispatcher_entry=0x9DBA,
                      installation_handler_executed=0x7D5C,
                      dispatcher_event_A=1,dispatcher_entry_F=0x42,
                      original_handler_Action_selected=0x7D5C,original_owner_index_selected=35,
                      prepared_owner_cell=0x8619,prepared_owner_code=1,
                      prepared_owner_pair=[35,0],Item34_Flags=1,
                      pointer_move_to_button_by_original_PollMouse=True,
                      pointer_x_before_and_after_move=[50,200],mouse_x_counters=[43,118],
                      pointer_move_PollMouse_called_directly=True,
                      prior_press_from_hardware_proven=False)
    if register_owner:
        report.update(owner_created_by_original_DrawSellControl=True,
                      owner_created_by_original_RegisterItemCells=True,
                      owner_cell_and_pair_injected=False,
                      prepared_owner_cell=None,prepared_owner_code=None,prepared_owner_pair=None,
                      verified_owner_cell=0x8619,verified_owner_code=1,verified_owner_pair=[35,0],
                      verified_owner_rectangle_cells=15,
                      whole_cell_owner_map_and_index_pairs_compared=True)
    if press_frame:
        report.update(station_press_frame_executed=True,press_input_from_original_pollers_and_merge=True,
                      dispatcher_event_A=2,dispatcher_entry_F=2,
                      dispatcher_input_AF_prepared=False,original_action_selector=1,
                      prepared_previous_action=0,release_previous_action_from_press_frame=2,
                      mouse_button_port_press_and_release=[254,255],
                      original_mouse_calibration_executed=True,
                      prior_press_from_hardware_proven=False,
                      press_and_release_input_from_modeled_ports=True,
                      press_frame_IRQ_count=len(profiles),
                      activation_IRQ_count=sum(row['installation_IRQ_count'] for row in profiles)-len(profiles),
                      IRQ_scope='IRQ наведения, кадров нажатия и отпускания, активации, закрытия и перерисовки')
    filename=('MissionOfferPressReleaseSaleVerification.json' if press_frame else
              'MissionOfferRegisteredOwnerSaleVerification.json' if register_owner else
              'MissionOfferDispatchReleaseSaleVerification.json' if dispatch_activation else
              'MissionOfferReleaseFrameSaleVerification.json' if release_frame else
              'MissionOfferDeferredSaleCallbackVerification.json' if deferred_callback else
              'MissionOfferMouseIrqSaleCallbackVerification.json' if invoke_sale_callback else
              'MissionOfferMouseIrqCompleteWrapperVerification.json' if irq_hover else
              'MissionOfferCompleteWrapperCargoAliasVerification.json' if complete_wrapper else
              'MissionOfferWrappedLateHoverCargoAliasVerification.json' if wrapper_prefix else
              'MissionOfferRedrawnLateHoverCargoAliasVerification.json' if redraw_columns else
              'MapAuxiliaryCodesOriginalCargoAliasVerification.json' if map_codes else
              'MissionOfferLateHoverCargoAliasVerification.json' if selection_from_hover
              else 'MissionOfferOriginalCargoAliasVerification.json')
    destination=ROOT/'Tools/Disasm/Reports'/filename
    destination.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps(dict(passed=True,cases=len(profiles),report=destination.relative_to(ROOT).as_posix())))
    return report


if __name__=='__main__':main()
