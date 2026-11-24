"""Области строковых масок и шести растровых писателей малой фигуры.

Документация: ../../../Docs/ControlsSmallBodies.md#адресные-области-писателей
"""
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
    functions_path=folder/'Functions.json';functions=json.loads(functions_path.read_bytes())
    names=('BuildSmallBodyMasks','DrawSmallBody')
    owners=[f for f in functions if f['region']=='Controls' and f['name'] in names]
    assert len(owners)==2
    body=[r for g in flow if g['name']=='Controls' for r in g['instructions']
          if any(r['slot']==f['slot'] and f['offset']<=r['offset']<f['end_offset'] for f in owners)]
    code={r['address']:r for r in body}
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256'];entries={e['slot']:e for e in manifest['entries']}
    base=base_memory()
    for slot,origin in ((22,0xC000),(23,0xDADE)):
        e=entries[slot];payload=(ROOT/(e['path']+'.bin')).read_bytes()
        assert bytes(base[origin:origin+len(payload)])==payload==disk[e['offset']:e['offset']+len(payload)]
    for r in body:
        raw=bytes.fromhex(r['hex']);off=entries[r['slot']]['offset']+r['offset']
        assert disk[off:off+len(raw)]==raw
    assert [code[p]['operation'] for p in (0xDA51,0xDA52,0xDA54,0xDA56,0xDA58,0xDA5A,0xDA5C)]==[
        'LD A,H','CP #60','JR C,#DA5E','CP #8C','JR NC,#DAA2','CP #80','JR C,#DAA2']
    mask_pcs=[0xD9C8,0xD9CF];pixel_pcs=[0xDA81,0xDA87,0xDA8C,0xDA91,0xDA9A,0xDA9F]
    assert {r['address'] for r in body if r['operation']=='LD (HL),A'}==set(mask_pcs+pixel_pcs)
    class TraceMemory(Memory):
        registers=None
        def __setitem__(self,address,value):
            if getattr(self,'recording',False):self.events.append((self.registers[PC],address,value))
            super().__setitem__(address,value)
    memory=TraceMemory(base);cpu=Simulator(memory);memory.registers=cpu.registers;touched=set()
    observed={pc:set() for pc in mask_pcs+pixel_pcs}
    def run(start,stop,registers,mask_fixture=None):
        nonlocal touched
        memory.recording=False
        for address in touched:memory[address]=base[address]
        memory[0xBFFE:0xC000]=[255,63]
        if mask_fixture is not None:memory[0xD990]=mask_fixture
        cpu.registers[:]=get_registers(dict(PC=start,SP=0xBFFE,**registers),None,False)
        memory.events=[];memory.writes=[];memory.attempts=[];memory.recording=True
        for _ in range(150):
            if cpu.registers[PC]==stop:break
            if cpu.registers[PC] in pixel_pcs:
                memory.attempts.append((cpu.registers[PC],(cpu.registers[6]<<8)|cpu.registers[7],cpu.registers[0]))
            cpu.run()
        else:raise AssertionError(('Нет ожидаемого выхода',start,cpu.registers[PC]))
        memory.recording=False;touched={a for pc,a,v in memory.events}
        if mask_fixture is not None:touched.add(0xD990)
        for pc,address,value in memory.events:
            if pc in observed:observed[pc].add(address)
        for pc,address,value in memory.attempts:observed[pc].add(address)
        return list(memory.events)
    # Проверка двух источников затравки для каждого допустимого радиуса.
    for radius in range(2,9):
        for alternate in (0,1):
            events=run(0xD9B0,0x3FFF,dict(AF=radius<<8,**{'^AF':alternate<<8}))
            packed=base[(0xD987 if alternate else 0xD97E)+radius]
            count=packed&7;value=packed&248;expected=[]
            assert count==radius//2
            for i in range(count):
                expected.append((0xD9C8,0xD990+i,value));value=(value>>1)|(value&128)
            expected.extend((0xD9CF,0xD990+count+i,value) for i in range(radius))
            expected.append((0xD9DA,0xD990,base[0xD987+radius]&248))
            assert events==expected and cpu.registers[SP]==0xC000
    def row(address,phase,flags):
        mask=0xA5;pattern=0x5A
        events=run(0xDA51,0xDAA2,dict(HL=address,DE=(flags<<8)|2,BC=phase,
            IX=0xD990,IY=pattern),mask_fixture=mask)
        allowed=address>>8<0x60 or 0x80<=address>>8<0x8C
        assert cpu.registers[SP]==0xBFFE
        if not allowed:
            assert not events;return
        reversed_mask=int(f'{mask:08b}'[::-1],2)
        shifted=((reversed_mask<<8)|((mask*2)&255))<<(8-phase)
        parts=[(shifted>>16)&255,(shifted>>8)&255,shifted&255]
        expected=[]
        for column,bits in enumerate(parts):
            if column==0 and flags&1 or column==2 and flags&2:continue
            destination=(address+column-1)&65535;cleared=base[destination]&(255^bits)
            # Запись в ROM игнорируется CPU-моделью, повторное чтение видит прежний байт.
            after_clear=cleared if destination>=0x4000 else base[destination]
            expected.extend([(pixel_pcs[column*2],destination,cleared),
                             (pixel_pcs[column*2+1],destination,after_clear|(bits&pattern))])
        assert memory.attempts==expected,(address,phase,flags)
        assert [e for e in events if e[0] in pixel_pcs]==[e for e in expected if e[1]>=0x4000]
        other=[e for e in events if e[0] not in pixel_pcs]
        assert {pc for pc,a,v in other}<={0xDA5E,0xDA76,0xDA7C}
        assert len([e for e in other if e[0] in (0xDA5E,0xDA76)])==4
        assert [(a,v) for pc,a,v in other if pc==0xDA7C]==([] if flags&1 else [(0xDA83,parts[0])])
        assert ((cpu.registers[6]<<8)|cpu.registers[7])==address
        assert cpu.registers[4:6]==[flags,2]
    # Проверка всех словных адресов через неизменённые исходные проверки H.
    for address in range(65536):row(address,0,0)
    # Проверка всех фаз и флагов обеих половин профиля на адресных границах.
    boundaries=(0,255,0x5FFF,0x8000,0x80FF,0x8BFF)
    for address in boundaries:
        for phase in range(8):
            for flags in (0,1,2,3,128,129,130,131):row(address,phase,flags)
    ranges={mask_pcs[0]:[[0xD990,0xD994]],mask_pcs[1]:[[0xD991,0xD99C]]}
    for i,pc in enumerate(pixel_pcs):
        ranges[pc]=([[0,0x5FFF],[0x7FFF,0x8BFF],[0xFFFF,0x10000]] if i<2 else
                    [[0,0x6000],[0x8000,0x8C00]] if i<4 else [[1,0x6001],[0x8001,0x8C01]])
    watched={0xA118+64*i for i in range(27)};watched|={a+0x4000 for a in tuple(watched)}
    domains={}
    for pc,intervals in ranges.items():
        assert observed[pc] and all(not watched.intersection(range(a,b)) for a,b in intervals)
        assert all(any(a<=address<b for a,b in intervals) for address in observed[pc])
        domains[pc]=dict(ranges_end_exclusive=intervals,observed_address_count=len(observed[pc]),
            proof_family='small_mask_rows_or_clipped_three_byte_row',
            original_bank1_code_seeds_and_disjoint_stack_no_IRQ_required=True,
            radius_2_to_8_required=pc in mask_pcs,phase_0_to_7_required=pc in pixel_pcs,
            row_entry_through_DA51_required=pc in pixel_pcs,
            writes_below_6000_are_model_address_attempts_not_hardware_ROM_writes=True,
            all_runtime_entry_preconditions_proved=False,implicit_stack_writes_included=False)
    old_names=['ControlsSmallMasksVerification.json','ControlsSmallBodiesVerification.json']
    assert all(json.loads((folder/name).read_bytes())['passed'] for name in old_names)
    return dict(passed=True,original_disk_sha256=manifest['sha256'],store_domains=domains,
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_path.read_bytes()).hexdigest(),
        function_registry_sha256=sha256(functions_path.read_bytes()).hexdigest(),
        mask_CPU_profiles=14,row_address_CPU_profiles=65536,boundary_phase_CPU_profiles=384,
        CPU_profiles_count=65934,CPU_executed=True,all_own_scalar_store_sites_exercised=True,
        original_full_entry_models_rerun=False,full_entry_executed_in_new_row_profiles=False,
        old_CPU_report_sha256={name:sha256((folder/name).read_bytes()).hexdigest() for name in old_names},
        low_page_path_reachable_from_normal_entry_proved=False,
        IRQ_executed=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    r=inspect()
    (ROOT/'Tools/Disasm/Reports/ControlsSmallBodyStoreDomainsInspection.json').write_text(
        json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=r['passed'],stores=len(r['store_domains']),CPU_profiles=r['CPU_profiles_count'])))
