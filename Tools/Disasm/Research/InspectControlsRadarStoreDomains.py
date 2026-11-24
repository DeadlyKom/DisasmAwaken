"""Адресные области центральной метки, линий и значков радара.

Документация: ../../../Docs/ControlsRasterBackground.md#адреса-собственных-писателей
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from CheckIntro import ROOT
from CheckControlsTextQueue import base_memory
from CheckControlsRasterBackground import pixel_address
from CheckMusic import Simulator,get_registers,PC,SP
from CheckMusicGateTicks import Memory


def inspect():
    folder=ROOT/'Tools/Disasm/Reports'
    flow_path=folder/'ControlFlow.json';flow=json.loads(flow_path.read_bytes())
    functions_path=folder/'Functions.json'
    owner=next(f for f in json.loads(functions_path.read_bytes()) if f['region']=='Controls' and f['name']=='DrawRadar')
    body=[r for g in flow if g['name']=='Controls' for r in g['instructions']
          if r['slot']==owner['slot'] and owner['offset']<=r['offset']<owner['end_offset']]
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entry=next(e for e in manifest['entries'] if e['slot']==owner['slot']);base=base_memory()
    payload=(ROOT/(entry['path']+'.bin')).read_bytes()
    assert bytes(base[0xDADE:0xDADE+len(payload)])==payload==disk[entry['offset']:entry['offset']+len(payload)]
    for r in body:
        raw=bytes.fromhex(r['hex']);off=entry['offset']+r['offset']
        assert bytes(base[r['address']:r['address']+len(raw)])==disk[off:off+len(raw)]==raw
    center_pcs=[r['address'] for r in body if r['operation'].startswith('SET ') and '(HL)' in r['operation']]
    line_pcs=[0xE579,0xE5CD];icon_pcs=[0xE617,0xE61D,0xE635,0xE63B,0xE653,0xE659]
    assert len(center_pcs)==9
    assert {r['address'] for r in body if r['operation']=='LD (DE),A'}==set(line_pcs+icon_pcs)
    assert [r['operation'] for r in body if 0xE553<=r['address']<0xE55C]==[
        'LD A,B','EXX','SRA A','SRA A','JP Z,#E5E5']
    domains={pc:set() for pc in center_pcs+line_pcs+icon_pcs}
    class TraceMemory(Memory):
        registers=None
        def __setitem__(self,address,value):
            if getattr(self,'recording',False):self.events.append((self.registers[PC],address,value))
            super().__setitem__(address,value)
    memory=TraceMemory(base);cpu=Simulator(memory);memory.registers=cpu.registers;touched=set()
    def run(start,stops,registers):
        nonlocal touched
        memory.recording=False
        for address in touched:memory[address]=base[address]
        memory[0xA112]=1;memory[0x9C2B]=0
        cpu.registers[:]=get_registers(dict(PC=start,SP=0xBFFE,**registers),None,False)
        memory.events=[];memory.writes=[];memory.recording=True
        for _ in range(700):
            if cpu.registers[PC] in stops:break
            cpu.run()
        else:raise AssertionError(('Нет ожидаемого выхода',start,cpu.registers[PC]))
        memory.recording=False;touched={a for pc,a,v in memory.events}
        assert cpu.registers[SP]==0xBFFE
        for pc,address,value in memory.events:
            if pc in domains:domains[pc].add(address)
        return list(memory.events)
    # Проверка девяти отдельных SET центральной метки после восстановления стека.
    events=run(0xE491,{0xE4B7},{})
    locations=[0x572C,0x572D,0x572D,0x504C,0x504D,0x504D,0x514C,0x514D,0x514D]
    masks=[1,128,64]*3;expected=[];image={}
    for pc,address,mask in zip(center_pcs,locations,masks):
        image[address]=image.get(address,base[address])|mask
        expected.append((pc,address,image[address]))
    assert events==expected
    counts=Counter();glyph_rows=set()
    # Проверка каждой позиции окна и всех 64 знаковых высот после двух SRA.
    # Младшие два бита исходного байта не участвуют в адресе, их флаги отдельно
    # охвачены прежней моделью всех 256 исходных байтов.
    for x in range(64,141):
        for y in range(107,181):
            for height in range(-32,32):
                raw=(height*4)&255;destination=pixel_address(x,y);mask=128>>(x&7)
                events=run(0xE553,{0xE5E5,0xE4B7},dict(AF=0xA55A,HL=0x1357,
                    DE=0x4000|x,BC=(raw<<8)|y,IX=0xA100,
                    **{'^AF':0xDEF0,'^HL':0xE685+(x&7),'^DE':destination,'^BC':mask}))
                direction=1 if height>0 else -1
                length=min(height,181-y) if height>0 else min(-height,y-107)
                clipped=height>0 and y+height>=181 or height<0 and y+height<107
                expected=[(line_pcs[1 if height>0 else 0],pixel_address(x,y+direction*i),
                           base[pixel_address(x,y+direction*i)]|mask) for i in range(length)]
                assert events==expected
                glyph_allowed=not clipped or height<0 and length==0
                assert cpu.registers[PC]==(0xE5E5 if glyph_allowed else 0xE4B7)
                if glyph_allowed:
                    glyph_y=y+height if height>0 else y+height-2 if height<0 and length else y
                    actual=(cpu.registers[4]<<8)|cpu.registers[5]
                    assert actual==pixel_address(x,glyph_y)
                    glyph_rows.add(glyph_y)
                counts['line_profiles']+=1
    assert min(glyph_rows)==105 and max(glyph_rows)==180
    # Проверка всех возможных начальных строк значка, включая верхний отступ 105 и 106.
    for x in range(64,141):
        for y in range(105,181):
            events=run(0xE5E5,{0xE4B7},dict(DE=pixel_address(x,y),IX=0xA100,
                **{'^DE':0x4000|x,'^BC':y}))
            source=(base[0xE65F]|base[0xE660]<<8)+6*(x&7)
            mask=(~(0xE000>>(x&7)))&65535;expected=[]
            for i,pc in enumerate(icon_pcs):
                address=pixel_address(x,y+i//2)+(i%2)
                clear=(mask>>8)&255 if i%2==0 else mask&255
                expected.append((pc,address,(base[address]&clear)|base[source+i]))
            assert [e for e in events if e[0] in icon_pcs]==expected
            assert Counter(e for e in events if e[0] not in icon_pcs)==Counter(
                [(0xE60B,0xBFFC,source&255),(0xE60B,0xBFFD,source>>8)])
            counts['glyph_profiles']+=1
    assert counts==Counter(line_profiles=364672,glyph_profiles=5852)
    watched={0xA118+64*i for i in range(27)};watched|={a+0x4000 for a in tuple(watched)}
    result={}
    for pc,addresses in domains.items():
        assert addresses and not watched.intersection(range(min(addresses),max(addresses)+1))
        result[pc]=dict(range_end_exclusive=[min(addresses),max(addresses)+1],exact_address_count=len(addresses),
            proof_family='radar_center_or_bounded_stem_and_icon',
            original_bank1_code_no_IRQ_and_disjoint_stack_required=True,
            bounded_X_inclusive=[64,140],bounded_initial_Y_inclusive=[107,180],
            icon_top_Y_inclusive=[105,180],valid_icon_class_or_forced_class1_required=True,
            arbitrary_direct_entry_and_modified_operands_excluded=True,
            implicit_background_PUSH_and_external_stack_writes_included=False)
    old_names=['ControlsObjectStemsVerification.json','ControlsObjectGlyphsVerification.json','ControlsRasterBackgroundVerification.json']
    old={name:json.loads((folder/name).read_bytes()) for name in old_names}
    assert all(r['passed'] for r in old.values())
    assert old[old_names[0]]['all_height_bytes_and_allowed_y']
    return dict(passed=True,original_disk_sha256=manifest['sha256'],store_domains=result,
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_path.read_bytes()).hexdigest(),
        function_registry_sha256=sha256(functions_path.read_bytes()).hexdigest(),
        CPU_profiles=dict(counts),CPU_profiles_count=1+sum(counts.values()),CPU_executed=True,
        glyph_top_rows=sorted(glyph_rows),all_scalar_store_sites_exercised=True,
        every_observed_memory_store_address_PC_and_value_checked=True,
        old_CPU_report_sha256={name:sha256((folder/name).read_bytes()).hexdigest() for name in old_names},
        old_CPU_reports_rerun=False,complete_radar_entry_executed=False,
        types_outside_pointer_table_proved=False,background_PUSH_and_arbitrary_SP_excluded=True,
        IRQ_executed=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    r=inspect()
    (ROOT/'Tools/Disasm/Reports/ControlsRadarStoreDomainsInspection.json').write_text(
        json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=r['passed'],stores=len(r['store_domains']),CPU_profiles=r['CPU_profiles_count'])))
