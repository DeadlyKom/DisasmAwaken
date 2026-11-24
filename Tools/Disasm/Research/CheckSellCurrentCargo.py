"""Callback продажи всего текущего груза с исходным сценарием и полной перерисовкой."""
from pathlib import Path
from hashlib import sha256
import json,sys
from CheckPreviewFrame import FrameRefreshTrace
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simutils import get_registers,A,F,H,L,PC,SP
from CheckRowHighlight import make_context
from CheckScreenUpdate import put,PortTrace
from CheckOriginalTradeScript import reference


def main(*, mixed_cargo=False):
    station,_,banks=make_context();manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_text('utf-8'));entry=next(e for e in manifest['entries'] if e['slot']==5);lang=(ROOT/(entry['path']+'.sectors.bin')).read_bytes();banks[6][:len(lang)]=list(lang)
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    station_entry=next(e for e in manifest['entries'] if e['slot']==4)
    assert station==disk[station_entry['offset']:station_entry['offset']+len(station)]
    assert lang==disk[entry['offset']:entry['offset']+len(lang)]
    initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    rows=[row for region in flow if region['name']=='Station' for row in region['instructions'] if 0x7D63<=row['address']<0x7D77]
    assert len(rows)==9
    for row in rows:
        raw=bytes.fromhex(row['hex']);assert station[row['offset']:row['offset']+len(raw)]==raw
    active=0;paths={};inputs=((1,0,7,1000),(1,3,7,1000),(129,3,7,500),(1,127,255,65000),(127,1,1,65535),(1,128,7,1000),(1,255,255,65000))
    if mixed_cargo:inputs=tuple((stock,cargo,7,1000) for stock in (1,129) for cargo in (3,131))
    mixed_profiles=[]
    for page in ((0x10,) if mixed_cargo else (0x10,0x18)):
        for index in (range(30) if mixed_cargo else (0,29)):
            for stock,cargo,price,credits in inputs:
                m=SliceableMemory(banks=[b.copy() for b in banks],out7ffd=page);s=Simulator(m);trace=PortTrace(s);s.set_tracer(trace);s.registers[:]=initial;r=s.registers;r[PC]=0x7D63
                m[0x6306]=page;put(m,0x6307,[50,83]);m[0x6548]=1;m[0x9B16]=0;put(m,0x8500,bytes([0x80,255])*128);put(m,0x8600,bytes(768))
                put(m,0xF0FD,[0,0,31,8,0,0]);put(m,0x7F36,[0,0]);put(m,0x7072,[34,0]);put(m,0xF31D,[4,9,24,12,1,5]);put(m,0x6E8B,[10,0]);put(m,0x9CA6,[0xDE,0xF3]);put(m,0xF3DE,[0x8A,0x6E,1,1]);m[0x6E91]=0xA7
                put(m,0x7026,[0,0]);m[0x7068]=index;m[0x984A]=255;m[0x984B]=0;put(m,0x984C,[0,0]);put(m,0x984E,credits.to_bytes(2,'little'));m[0x9851]=255
                put(m,0x9852,bytes(60));put(m,0x988E,bytes(52));put(m,0x98F6,bytes(14))
                if mixed_cargo:
                    # Создание различимых количеств и цен, пометки чередуются между соседними строками.
                    for cargo_index in range(30):
                        put(m,0x9852+2*cargo_index,
                            [(cargo_index+1)|(128 if cargo_index&1 else 0),0x40+cargo_index])
                for row in range(30):put(m,0x9555+2*row,[1,3])
                m[0x9555+60]=255;m[0x9555+2*index]=stock;m[0x9556+2*index]=price;m[0x9852+2*index]=cargo;put(m,0x7FFE,[255,63]);wakes=0;events=0;render_flags=None;r[15]=(active*73+19)&255;proof=FrameRefreshTrace(rows,r[15])
                cargo_before=bytes(m[0x9852:0x988E])
                for _ in range(350000):
                    pc=r[PC]
                    if pc==0x3FFF:break
                    if pc==0x7044:assert r[A]==11;events+=1
                    if pc==0x705D:render_flags=r[F]
                    if pc==0xC089:assert m[pc]==0x76;r[PC]+=1;wakes+=1
                    else:
                        own=pc in proof.instructions
                        if own:proof.before(m,pc,r[15])
                        s.run()
                        if own:proof.after(r[15])
                else:raise AssertionError(('instruction_limit',page,index,stock,cargo,price,credits,hex(r[PC])))
                assert proof.m1==proof.steps==9
                es,eg,ec,messages,_=reference(11,stock,cargo,price,credits,0,255)
                assert (m[0x9555+2*index],m[0x9852+2*index],m[0x984E]+256*m[0x984F])==(es,eg,ec)
                if mixed_cargo:
                    expected_cargo=bytearray(cargo_before);expected_cargo[2*index]=eg
                    assert bytes(m[0x9852:0x988E])==bytes(expected_cargo)
                    mixed_profiles.append(dict(index=index,stock=stock,quantity=cargo,
                        credits_before=credits,credits_after=ec,quantity_after=eg,
                        before_hex=cargo_before.hex(),after_hex=bytes(expected_cargo).hex(),
                        all_30_Price_and_29_other_QuantityAndMark_preserved=True))
                assert m[0x7068]==0 and m[0x983A]==11 and (r[A],r[F])==(0,render_flags)
                assert m[0x6E91]==(messages[-1] if messages else 0xA7) and events==1 and wakes==1 and r[SP]==0x8000
                assert m[0x6306]==0x10 and m.o7ffd==0x10 and m[0x9B16]==0 and bytes(m.banks[6][0xA8F:len(lang)])==lang[0xA8F:]
                key='message_'+str(messages[-1]) if messages else 'success';paths[key]=paths.get(key,0)+1;active+=1
    # Проверка отсутствующей строки, включая сохранённые F и чтение соседнего байта CALL как старшего H.
    m=bytearray(65536);m[0x4000:0x8000]=bytes(banks[5]);m[0x8000:0xC000]=bytes(banks[2]);m[0xC000:]=bytes(banks[0]);s=Simulator(m)
    for flags in range(0 if mixed_cargo else 256):
        m[0x7068]=255;put(m,0x7FFE,[255,63]);before=bytes(m);s.registers[:]=initial;r=s.registers;r[F]=flags;r[15]=flags;r[14]=flags^0xA5;r[26]=flags&1;r[27]=flags%3;r[PC]=0x7D63;wanted=r.copy();proof=FrameRefreshTrace(rows,flags)
        while r[PC]!=0x3FFF:
            proof.before(m,r[PC],r[15]);s.run();proof.after(r[15])
        proof.finish(r[15]);assert proof.m1==proof.steps==5
        wanted[H:L+1]=[0xCD,0xFF];wanted[A:F+1]=[255,0x6A];wanted[SP]=0x8000;wanted[PC]=0x3FFF;wanted[15]=(flags&128)|((flags+5)&127)
        assert all(r[index]==value for index,value in enumerate(wanted) if index!=25)
        assert bytes(m)==before and (r[H]*256+r[L],r[A],r[F],r[SP])==(0xCDFF,255,0x6A,0x8000)
        assert r[2:6]==initial[2:6] and r[8:12]==initial[8:12] and r[16:24]==initial[16:24]
    report=dict(passed=True,own_original_full_bytes_each_R_checked=True,own_M1_active=9,own_M1_no_selection=5,no_selection_all_R_full_context_except_time=True,active_initial_R_values=28,halt_opcode_wait_and_IRQ_excluded=True,whole_script_and_renderer_R_not_checked=True,active_cases=active,no_selection_cases=256,paths=paths,forced_row_zero_after_repaint=True,
                original_trade_event_11_script_executed=True,real_status_and_trade_drawers=True,real_banking_and_pointer=True,
                adjacent_call_opcode_high_byte_checked=True,independent_money_quantity_and_message_oracle=True,
                independent_full_bitmap_oracle_in_this_model=False,explicit_halt_wakeups=active,
                irq_executed=False,native_execution=False,assembly_executed=False)
    if mixed_cargo:
        report.update(method='selected_row_sale_with_thirty_mixed_marked_and_unmarked_cargo_rows',
            original_disk_sha256=manifest['sha256'],
            source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
            helper_source_sha256={name:sha256((Path(__file__).parent/name).read_bytes()).hexdigest()
                for name in ('CheckRowHighlight.py','CheckOriginalTradeScript.py','CheckScreenUpdate.py')},
            no_selection_cases=0,selected_rows=list(range(30)),profiles=mixed_profiles,
            no_selection_all_R_full_context_except_time=False,own_M1_no_selection=None,
            active_initial_R_values=active,adjacent_call_opcode_high_byte_checked=False,
            alternating_neighbor_marks=True,all_thirty_record_prices_preserved=True,
            original_marker_design_proved=False,full_mouse_press_path_executed=False)
    filename='MixedOwnedCargoSaleVerification.json' if mixed_cargo else 'SellCurrentCargoVerification.json'
    (ROOT/'Tools/Disasm/Reports'/filename).write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps({key:value for key,value in report.items() if key!='profiles'},ensure_ascii=False,indent=2))


if __name__=='__main__':
    if sys.argv[1:]==['--mixed-cargo']:main(mixed_cargo=True)
    else:
        assert not sys.argv[1:]
        main()
