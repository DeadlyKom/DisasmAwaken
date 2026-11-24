"""Адреса собственных писателей рамок и допущенных значков.

Документация: ../../../Docs/ControlsTargetOverlay.md#границы-собственных-записей
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from CheckIntro import ROOT
from CheckControlsTextQueue import base_memory
from CheckMusic import Simulator,get_registers,PC,SP
from CheckMusicGateTicks import Memory


def inspect():
    folder=ROOT/'Tools/Disasm/Reports'
    flow_path=folder/'ControlFlow.json';flow=json.loads(flow_path.read_bytes())
    functions_path=folder/'Functions.json'
    owner=next(f for f in json.loads(functions_path.read_bytes())
               if f['region']=='Controls' and f['name']=='ToggleTargetOverlay')
    body=[r for g in flow if g['name']=='Controls' for r in g['instructions']
          if r['slot']==owner['slot'] and owner['offset']<=r['offset']<owner['end_offset']]
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entry=next(e for e in manifest['entries'] if e['slot']==owner['slot'])
    base=base_memory()
    for r in body:
        raw=bytes.fromhex(r['hex']);off=entry['offset']+r['offset']
        assert bytes(base[r['address']:r['address']+len(raw)])==disk[off:off+len(raw)]==raw
    stores=[r['address'] for r in body if r['operation']=='LD (HL),A']
    assert len(stores)==23
    frame_pcs=stores[:7];icon_pcs=stores[7:]
    assert frame_pcs==[0xE9AB,0xE9B1,0xE9C7,0xE9CD,0xE9DF,0xE9F3,0xE9F9]
    assert icon_pcs==list(range(0xEABF,0xEB0B,5))
    class TraceMemory(Memory):
        registers=None
        def __setitem__(self,address,value):
            if getattr(self,'recording',False):self.events.append((self.registers[PC],address,value))
            super().__setitem__(address,value)
    memory=TraceMemory(base);cpu=Simulator(memory);memory.registers=cpu.registers
    touched=set();domains={pc:set() for pc in stores};counts=Counter();glyphs=set()
    def run(start,stop,registers):
        nonlocal touched
        memory.recording=False
        for address in touched:memory[address]=base[address]
        memory[0xBFFE:0xC000]=[255,63]
        memory[0x9B1B:0x9B1E]=[0 if registers.pop('highlight',False) else 255,255,255]
        cpu.registers[:]=get_registers(dict(PC=start,SP=0xBFFE,**registers),None,False)
        memory.events=[];memory.writes=[];memory.recording=True
        for _ in range(3000):
            if cpu.registers[PC]==stop:break
            cpu.run()
        else:raise AssertionError(('Нет ожидаемого выхода',start,stop))
        memory.recording=False;touched={a for pc,a,v in memory.events}
        return list(memory.events)
    # Проверка обоих путей рамки до начала списка, вызов проекции не исполняется.
    for mode in (0,1):
        events=run(owner['address'],0x3FFF if mode else 0xEA11,dict(AF=mode<<8))
        expected=[]
        for pc,address in ((0xE980,0x8431),(0xE988,0x87F1),(0xE990,0x842E),(0xE998,0x87EE)):
            expected.append((pc,address,base[address]^254))
        for start,left,right in ((0xE9AB,0x844E,0x8451),(0xE9C7,0x870E,0x8711)):
            for row in range(7):
                expected.extend(((start,left+32*row,base[left+32*row]^128),
                                 (start+6,right+32*row,base[right+32*row]^2)))
        if not mode:
            for i in range(14):expected.append((0xE9DF,0x8116-i,base[0x8116-i]^255))
            for row in range(87):
                expected.extend(((0xE9F3,0x8129+32*row,base[0x8129+32*row]^128),
                                 (0xE9F9,0x8136+32*row,base[0x8136+32*row]^1)))
        assert events==expected and cpu.registers[SP]==(0xC000 if mode else 0xBFFE)
        for pc,address,value in events:
            if pc in domains:domains[pc].add(address)
    # Проверка всех байтовых координат после успешного возврата проекции.
    # Для каждого допущенного положения дополнительно проверяется выделенный шаблон.
    for x in range(256):
        for y in range(256):
            accepted=80<=x<174 and 14<=y<90
            for highlight in ((False,True) if accepted else (False,)):
                events=run(0xEA4A,0xEA11,dict(HL=x,DE=y,IX=0xA100,highlight=highlight))
                assert cpu.registers[SP]==0xBFFE
                if not accepted:
                    assert not events;counts['rejected_byte_pairs']+=1;continue
                glyph=0xEB0E+16*((x-4)&7)+(128 if highlight else 0);glyphs.add(glyph)
                first=0x8000+32*(y-4)+(x-4)//8
                expected=[]
                for index,pc in enumerate(icon_pcs):
                    address=first+32*(index//2)+index%2
                    expected.append((pc,address,base[address]^base[glyph+index]))
                    domains[pc].add(address)
                assert [e for e in events if e[0] in icon_pcs]==expected
                saved_glyph=glyph-(128 if highlight else 0)
                assert Counter(e for e in events if e[0] not in icon_pcs)==Counter(
                    [(0xEA7D,0xBFFC,saved_glyph&255),(0xEA7D,0xBFFD,saved_glyph>>8)])
                counts['highlight' if highlight else 'ordinary']+=1
    # Проверка отказа по ненулевым старшим байтам координат отдельно от младших.
    for high in range(1,256):
        for registers in (dict(HL=(high<<8)|80,DE=14),dict(HL=80,DE=(high<<8)|14)):
            assert not run(0xEA4A,0xEA11,dict(IX=0xA100,**registers))
            counts['nonzero_high_byte_rejections']+=1
    assert counts==Counter(rejected_byte_pairs=58392,ordinary=7144,highlight=7144,nonzero_high_byte_rejections=510)
    watched={0xA118+64*i for i in range(27)};watched|={a+0x4000 for a in tuple(watched)}
    result={}
    for pc,addresses in domains.items():
        assert addresses and not watched.intersection(range(min(addresses),max(addresses)+1))
        result[pc]=dict(range_end_exclusive=[min(addresses),max(addresses)+1],
            exact_address_count=len(addresses),proof_family='overlay_frame_or_guarded_icon',
            original_Entry_or_successful_projection_return_at_EA4A_required=True,
            actual_coordinate_guards_executed=pc in icon_pcs,
            direct_DrawIcon_entry_and_modified_opcodes_excluded=True,
            bank1_code_and_disjoint_stack_no_IRQ_required=True,
            projection_and_implicit_stack_writes_included=False)
    old_path=folder/'ControlsTargetOverlayVerification.json';old=json.loads(old_path.read_bytes())
    assert old['passed'] and old['actual_perspective_executed'] and old['total_cases']==288
    return dict(passed=True,original_disk_sha256=manifest['sha256'],store_domains=result,
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_path.read_bytes()).hexdigest(),
        function_registry_sha256=sha256(functions_path.read_bytes()).hexdigest(),
        frame_CPU_profiles_count=2,icon_CPU_profiles=dict(counts),
        CPU_profiles_count=2+sum(counts.values()),CPU_executed=True,
        icon_glyph_addresses=sorted(glyphs),all_scalar_store_sites_exercised=True,
        every_memory_store_address_PC_and_value_checked=True,projection_executed=False,
        previous_projection_CPU_report_sha256=sha256(old_path.read_bytes()).hexdigest(),
        previous_projection_CPU_report_rerun=False,external_stack_aliases_excluded=True,
        IRQ_executed=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    r=inspect()
    (ROOT/'Tools/Disasm/Reports/ControlsOverlayStoreDomainsInspection.json').write_text(
        json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=r['passed'],store_sites=len(r['store_domains']),CPU_profiles=r['CPU_profiles_count'])))
