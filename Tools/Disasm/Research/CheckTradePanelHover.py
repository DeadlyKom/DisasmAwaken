"""Торговая строка наведения с изменяемым числом реально нарисованных строк."""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simutils import get_registers,A,F,D,SP,PC,I,IFF,IM
from CheckRowHighlight import make_context,band_parameters
from CheckScreenUpdate import put,PortTrace,pointer_image
from CheckSelectionBand import xor_band
from ReferenceControlsPointRespawn import refresh


def main():
    station,_,banks=make_context();initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5D,'IX':0xF31D,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
    baseline=[(i*73+(i>>8)*19+17)&255 for i in range(8192)];cases=changed=paired_cases=0
    def execute(rows,py,last,previous):
        nonlocal cases,changed,paired_cases
        m=SliceableMemory(banks=[b.copy() for b in banks],out7ffd=0x10);s=Simulator(m);trace=PortTrace(s);s.set_tracer(trace)
        put(m,0xF31D,[6,2,11,9,0x26]);put(m,0x9CA6,[0,0xE0]);put(m,0xE000,[0,0x5F,0x71,0x70,1,1] if last else [0x71,0x70,0,0x5F,1,1]);put(m,0x8500,bytes([0x80,255])*128);put(m,0x8600,bytes(768))
        put(m,0x6307,[50,py]);m[0x6306]=0x10;m[0x6548]=1;m[0x9B16]=0x5A;m[0x7063]=rows;m[0x7068]=previous
        scene=baseline.copy()
        def invert(image,row):
            params=band_parameters(6,2,11,35,row)
            if params is not None:xor_band(image,*params)
        if previous!=255:invert(scene,previous)
        expected=scene.copy();extent=min(32,(rows*8)&255);hit=51<=py<51+extent;row=(py-51)//8 if hit else None;update=last and hit and row!=previous
        if update:
            if previous!=255:invert(expected,previous)
            invert(expected,row);expected=pointer_image(expected,station,50,py)
        put(m,0x4000,scene);put(m,0x7FFE,[255,63]);s.registers[:]=initial;r=s.registers
        r[14]=rows^py;r[15]=(rows^py^previous)&255;r[27]=rows%3;context=r.copy()
        paired=rows in (0,1,5,30,32,255) and py in (0,50,51,58,59,191) and last and previous==255
        if paired:
            direct=SliceableMemory(banks=[bank.copy() for bank in m.banks],out7ffd=0x10);cpu=Simulator(direct);cpu.registers[:]=context
            direct_trace=PortTrace(cpu);cpu.set_tracer(direct_trace)
        s.run(start=0x6FEE,stop=0x3FFF)
        assert all(r[i]==context[i] for i in (14,26,27))
        if paired:
            cpu.run(start=0x7061,stop=0x3FFF);q=cpu.registers
            assert q[:12]==r[:12] and q[16:24]==r[16:24] and q[SP]==r[SP] and all(q[i]==context[i] for i in (14,26,27))
            assert r[15]==refresh(q[15],1) and direct_trace.writes==trace.writes
            assert [bytes(bank) for bank in direct.banks]==[bytes(bank) for bank in m.banks]
            paired_cases+=1
        assert m[0x4000:0x6000]==expected and m[0x7068]==(row if update else previous)
        assert bool(r[F]&0x40)==(not update) and r[SP]==0x8000 and r[8:12]==initial[8:12] and r[18:24]==initial[18:24]
        assert m[0x6306]==0x10 and m.o7ffd==0x10 and m[0x7063]==rows
        cases+=1;changed+=update
    # Проверка всей высоты указателя на основных значениях динамического счётчика.
    for rows in (0,1,5,30):
        for py in range(192):
            for last in (False,True):
                for previous in (255,0,64):execute(rows,py,last,previous)
    # Проверка каждого байта счётчика, в том числе 32, превращающегося в нулевой пиксельный запрос.
    for rows in range(256):
        for py in (0,50,51,58,59,191):
            for last in (False,True):execute(rows,py,last,255)
    report=dict(passed=True,cases=cases,changed_cases=changed,all_dynamic_row_count_bytes=True,entry_hover_jump_executed=True,wrapper_helper_pair_cases=paired_cases,wrapper_extra_refresh_m1=1,
                i_im_iff_preserved=True,iff_fixture=0,
                bitmap_and_attributes_compared=True,real_row_hover_and_pointer=True,
                irq_executed=False,native_execution=False,assembly_executed=False)
    (ROOT/'Tools/Disasm/Reports/TradePanelHoverVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


def prepare_late_hover_selection(memory,cpu,index,pointer_leaves=True,*,redraw_columns=False,
                                late_irq=None):
    """Получение индекса 49..52 через исходное наведение с поздним отказом.

    Геометрия и момент изменения PointerY подготовлены моделью.
    Штатная установка этой геометрии и исполнение IRQ здесь не проверяются.
    Режим redraw_columns предварительно исполняет настройку окна и колонки.
    Разбор: ../../../Docs/TradePanel.md#колонки-перед-поздним-отказом-наведения
    IRQ-профиль: ../../../Docs/TradePanel.md#исходный-isr-между-проверками-наведения
    """
    assert 49<=index<=52
    memory.out7ffd(0x10)
    memory[0x6306]=0x10
    # Настройка окна высотой 11 клеток, доступная область равна 88-35-5=48 пикселей.
    put(memory,0xF31D,[6,2,11,11,0x26])
    put(memory,0x9CA6,[0,0xE0])
    put(memory,0xE000,[0,0x5F,0x71,0x70,1,1])
    put(memory,0x8500,bytes([0x80,255])*128)
    put(memory,0x8600,bytes(768))
    put(memory,0x6307,[50,51])
    memory[0x6548]=1
    memory[0x7063]=30
    memory[0x7068]=255
    put(memory,0x7026,(index-48).to_bytes(2,'little'))
    # Получение счётчика из завершённого рисунка вместо сохранения исходного запроса 30.
    redraw_steps=0
    if redraw_columns:
        def call_original(address,registers):
            nonlocal redraw_steps
            put(memory,0x7FFE,[255,63])
            cpu.registers[:]=get_registers(dict(SP=0x7FFE,**registers),None,False)
            cpu.registers[PC]=address
            for _ in range(180000):
                if cpu.registers[PC]==0x3FFF:
                    assert cpu.registers[SP]==0x8000
                    return
                cpu.run()
                redraw_steps+=1
            raise AssertionError(('redraw_instruction_limit',hex(address),hex(cpu.registers[PC])))
        # Настройка внутреннего окна для той же записи, что будет читать наведение.
        call_original(0xC233,dict(BC=0x0206,DE=0x0B0B))
        assert memory[0xAEAB]==77 and memory[0xAEB3]==84
        # Выбор исходных колонок и исполнение DrawColumns вместе с FinishCounts.
        call_original(0x7154,{})
        call_original(0x708E,dict(HL=index-48))
        assert memory[0x7063]==6
    put(memory,0x7FFE,[255,63])
    cpu.registers[:]=get_registers({'SP':0x7FFE,'IX':0xF31D,'IY':0x5C3A,
                                  'I':0x80 if late_irq else 0},
                                 {'iff':1,'im':2} if late_irq else None,False)
    # Остановка перед вторым попаданием сохраняет реальный результат первой проверки.
    def run_until(stop):
        previous_pc=None
        for _ in range(50000):
            if cpu.registers[PC]==stop:
                return previous_pc
            previous_pc=cpu.registers[PC]
            cpu.run()
        raise AssertionError(('hover_instruction_limit',hex(stop),hex(cpu.registers[PC])))
    cpu.registers[PC]=0x6FEE
    previous_pc=run_until(0xA337)
    assert cpu.registers[D]==48
    # Изменение PointerY моделирует поздний выход указателя, без исполнения обработчика IRQ.
    if late_irq:
        late_irq(previous_pc)
        assert memory[0x6308]==(0 if pointer_leaves else 51)
    elif pointer_leaves:
        memory[0x6308]=0
    run_until(0x3FFF)
    expected_row=48 if pointer_leaves else 0
    assert memory[0x7068]==expected_row and cpu.registers[SP]==0x8000
    assert memory[0x7026]+memory[0x7068]==index-48+expected_row
    return dict(cargo_base=index-48,cargo_row=expected_row,height_cells=11,hover_rows=memory[0x7063],
                first_pointer_y=51,second_pointer_y=0 if pointer_leaves else 51,
                second_hit_call=0xA337,pointer_change_injected=pointer_leaves and late_irq is None,
                irq_executed=late_irq is not None,
                columns_redrawn=redraw_columns,redraw_instruction_steps=redraw_steps)


def make_late_mouse_interrupt(fixture,leaves,moving_counter=238):
    """Настоящий станционный ISR на границе A337 с подготовленными показаниями мыши."""
    memory,cpu,trace=fixture.memory,fixture.sim,fixture.trace
    # Настройка разрешённого опроса с прежними аппаратными счётчиками X=43, Y=212.
    memory[0x65A8]=0
    put(memory,0x658C,[43,212])
    trace.inputs.values.update({0xFADF:255,0xFBDF:43,0xFFDF:moving_counter if leaves else 212})
    observation=dict(steps=0)
    def interrupt(previous_pc):
        r=cpu.registers
        assert r[PC]==0xA337 and r[IFF]==1 and memory[0x9B16]==1
        before=tuple(r[:28])
        screens=(bytes(memory.banks[5][:6912]),bytes(memory.banks[7][:6912]))
        assert cpu.accept_interrupt(r,memory,previous_pc) and r[PC]==0x8181
        # Исполнение всего исходного ISR без подмены опроса или записи координат.
        for _ in range(4000):
            if r[PC]==0xA337:break
            assert r[PC]!=0xDB05
            cpu.run()
            observation['steps']+=1
        else:raise AssertionError(('late_irq_did_not_return',hex(r[PC])))
        assert tuple(r[:12])==before[:12] and tuple(r[16:24])==before[16:24]
        assert r[SP]==before[SP] and r[I]==0x80 and r[IM]==2 and r[IFF]==1
        assert memory.o7ffd==memory[0x6306]==0x10
        assert screens==(bytes(memory.banks[5][:6912]),bytes(memory.banks[7][:6912]))
        assert memory[0x658D]==(moving_counter if leaves else 212)
    interrupt.observation=observation
    return interrupt


def check_late_hover_irq():
    """Опрос настоящей мыши ISR в подготовленной границе перед вторым попаданием."""
    from ProbeShipPreviewCallbacks import Fixture
    import hashlib
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_text('utf-8'))
    original=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert hashlib.sha256(original).hexdigest()==manifest['sha256']
    # Проверка физических файлов, из которых получены станционный ISR, код наведения и таблицы.
    for slot in (4,7):
        entry=next(item for item in manifest['entries'] if item['slot']==slot)
        assert (ROOT/(entry['path']+'.sectors.bin')).read_bytes()==original[
            entry['offset']:entry['offset']+entry['allocated_length']]
    _,_,banks=make_context()
    cases=[]
    # Проверка движения аппаратного счётчика и контроля без движения для каждого базового индекса.
    for index in range(49,53):
        for leaves in (False,True):
            fixture=Fixture(banks)
            memory,cpu,trace=fixture.memory,fixture.sim,fixture.trace
            interrupt=make_late_mouse_interrupt(fixture,leaves)
            case=prepare_late_hover_selection(memory,cpu,index,leaves,
                                             redraw_columns=True,late_irq=interrupt)
            case.update(irq_steps=interrupt.observation['steps'],mouse_counter_before=212,
                        mouse_counter_after=238 if leaves else 212,final_pointer_y=memory[0x6308])
            cases.append(case)
    report=dict(passed=True,cases=cases,original_sha256=manifest['sha256'],
                input_slots_verified_against_original_disk=[4,7],IRQ_executed=True,IRQ_count=len(cases),
                IRQ_at_prepared_instruction_boundary=0xA337,IRQ_timing_exhaustive=False,
                pointer_coordinate_written_by_original_ISR=True,
                IRQ_registers_stack_banks_and_screens_preserved=True,
                input_port_values_prepared=True,music_disabled=True,
                geometry_and_draw_list_prepared=True,trade_script_executed=False,
                native_execution=False,assembly_executed=False)
    (ROOT/'Tools/Disasm/Reports/TradePanelLateHoverIrqVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps(dict(passed=True,cases=len(cases),real_IRQ=True)))


def check_redrawn_late_hover():
    """Завершённые колонки и обе развилки повторного попадания для индексов 49..52."""
    import hashlib
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_text('utf-8'))
    original=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert hashlib.sha256(original).hexdigest()==manifest['sha256']
    # Проверка физических STATIONF и KARTA до построения рабочего контекста.
    for slot in (4,7):
        entry=next(item for item in manifest['entries'] if item['slot']==slot)
        extracted=(ROOT/(entry['path']+'.sectors.bin')).read_bytes()
        assert extracted==original[entry['offset']:entry['offset']+entry['allocated_length']]
    _,_,banks=make_context()
    cases=[]
    # Проверка позднего отказа и неизменного PointerY после одинакового рисунка.
    for index in range(49,53):
        for leaves in (False,True):
            memory=SliceableMemory(banks=[bank.copy() for bank in banks],out7ffd=0x10)
            cpu=Simulator(memory)
            cpu.set_tracer(PortTrace(cpu))
            case=prepare_late_hover_selection(memory,cpu,index,leaves,redraw_columns=True)
            assert memory.o7ffd==0x10 and memory[0x6306]==0x10
            assert case['cargo_base']+case['cargo_row']==(index if leaves else index-48)
            cases.append(case)
    report=dict(passed=True,original_sha256=manifest['sha256'],cases=cases,
                setup_inset_text_window_executed=True,market_columns_setup_executed=True,
                draw_columns_and_finish_counts_executed=True,hover_executed=True,
                counter_preserved_between_redraw_and_hover=True,
                geometry_and_draw_list_prepared=True,pointer_change_injected=True,
                resize_handler_executed=False,trade_script_executed=False,
                full_native_UI_sequence_proven=False,irq_executed=False,
                native_execution=False,assembly_executed=False)
    (ROOT/'Tools/Disasm/Reports/TradePanelRedrawnLateHoverVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps(dict(passed=True,cases=len(cases),hover_rows=6,late_failure_row=48)))


if __name__=='__main__':main()
