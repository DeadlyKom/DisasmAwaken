"""Полная адресная область XOR-маркера, включая условную запись ReuseByte.

Документация: ../../../Docs/ControlsMarker.md#адреса-маркера-и-reusebyte
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from CheckIntro import ROOT
from ReferenceControlsMarker import marker
from CheckControlsTextQueue import base_memory
from CheckMusic import Simulator,get_registers,PC,SP
from CheckMusicGateTicks import Memory


def inspect():
    folder=ROOT/'Tools/Disasm/Reports'
    flow_path=folder/'ControlFlow.json';flow=json.loads(flow_path.read_bytes())
    funcs=json.loads((folder/'Functions.json').read_bytes())
    owner=next(f for f in funcs if f['region']=='Controls' and f['name']=='XorBufferMarker')
    body=[r for g in flow if g['name']=='Controls' for r in g['instructions'] if r['slot']==owner['slot']
          and owner['offset']<=r['offset']<owner['end_offset']]
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={r['slot']:r for r in manifest['entries']}
    base=base_memory()
    for r in body:
        raw=bytes.fromhex(r['hex']);off=entries[r['slot']]['offset']+r['offset']
        assert bytes(base[r['address']:r['address']+len(raw)])==disk[off:off+len(raw)]==raw
        assert not r['operation'].startswith(('CALL','JP','JR','RST','OUT'))
    pcs=[r['address'] for r in body if r['operation']=='LD (HL),A'];assert len(pcs)==11
    watched={0xA118+64*i for i in range(27)};watched|={a+0x4000 for a in tuple(watched)}
    full={pc:set() for pc in pcs};normal={pc:set() for pc in pcs};aliases=[]
    scratch=list(base);order=(0,1,2,3,8,9,10,4,5,6,7)
    for position in range(65536):
        planned=marker(scratch,position)
        for pc,index in zip(pcs,order):
            address,mask=planned[index];full[pc].add(address)
            if position<0x6000:normal[pc].add(address)
            if address in watched:aliases.append(dict(Position=position,PC=pc,address=address,xor_mask=mask))
    assert len(aliases)==16 and {a['address'] for a in aliases}=={0xA118}
    assert len({a['PC'] for a in aliases})==2
    domains={}
    for pc in pcs:
        hits=[a for a in aliases if a['PC']==pc]
        chosen=normal[pc] if hits else full[pc]
        assert not watched.intersection(chosen)
        domains[pc]=dict(range_end_exclusive=[min(chosen),max(chosen)+1],proof_family='marker_position_address_domain',
            original_Entry_opcodes_masks_bank1_and_no_IRQ_required=True,
            full_16bit_Position_covered=not bool(hits),
            Position_high_byte_0_to_5F_required=bool(hits),all_Position_writers_satisfy_condition_proved=False)
        assert not watched.intersection(range(*domains[pc]['range_end_exclusive']))
    class TraceMemory(Memory):
        registers=None
        def __setitem__(self,address,value):
            if getattr(self,'recording',False):self.events.append(dict(PC=self.registers[PC],address=address,value=value))
            super().__setitem__(address,value)
    memory=TraceMemory(base);cpu=Simulator(memory);memory.registers=cpu.registers
    inputs=sorted({a['Position'] for a in aliases})+[0,1,0x2B77,0x5FFF,0x7FFF,0xFFFF]
    controls=[]
    for position in inputs:
        memory.recording=False;memory[:]=base
        memory[0x9B19:0x9B1B]=[position&255,position>>8]
        memory[0xA118]=0;memory[0xBFFE:0xC000]=[255,63]
        expected=list(memory);planned=marker(expected,position)
        cpu.registers[:]=get_registers(dict(PC=owner['address'],SP=0xBFFE,HL=0x1357,DE=0x247A,BC=0x36C9,
            AF=0xA55A,IX=0xABCD,IY=0x5C3A),None,False)
        memory.writes=[];memory.events=[];memory.recording=True
        for _ in range(110):
            if cpu.registers[PC]==0x3FFF:break
            cpu.run()
        else:raise AssertionError('Маркер не вернулся')
        memory.recording=False
        assert memory==expected and cpu.registers[SP]==0xC000
        assert Counter(memory.writes)==Counter((a,expected[a]) for a,m in planned)
        for event,pc,index in zip(memory.events,pcs,order):
            assert event['PC']==pc and event['address']==planned[index][0]
        events=[e for e in memory.events if e['address']==0xA118]
        assert bool(events)==any(a['Position']==position for a in aliases)
        controls.append(dict(Position=position,ReuseByte_writes=events,final_ReuseByte=memory[0xA118]))
    old_path=folder/'ControlsMarkerVerification.json';old=json.loads(old_path.read_bytes())
    assert old['passed'] and old['original_position_cases']==65536 and old['exact_write_set']
    return dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        reference_source_sha256=sha256((Path(__file__).parent/'ReferenceControlsMarker.py').read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_path.read_bytes()).hexdigest(),
        function_registry_sha256=sha256((folder/"Functions.json").read_bytes()).hexdigest(),store_domains=domains,
        Position_address_profiles=65536,normal_Position_address_profiles=0x6000,
        full_address_minimum=min(min(v) for v in full.values()),full_address_maximum=max(max(v) for v in full.values()),
        normal_address_minimum=min(min(v) for v in normal.values()),normal_address_maximum=max(max(v) for v in normal.values()),
        alias_positions_and_store_events=aliases,alias_positions_count=16,
        store_sites_excluding_ReuseByte_for_all_positions=9,store_sites_requiring_Position_condition=2,
        CPU_profiles=controls,CPU_executed=True,CPU_profiles_count=len(controls),
        original_full_position_CPU_report_sha256=sha256(old_path.read_bytes()).hexdigest(),
        original_full_position_CPU_report_rerun=False,all_own_memory_and_store_PC_checked_in_new_CPU_profiles=True,
        normal_alias_Position_provenance_proved=False,IRQ_executed=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    r=inspect()
    (ROOT/'Tools/Disasm/Reports/ControlsMarkerStoreDomainsInspection.json').write_text(
        json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:r[k] for k in ('alias_positions_count','CPU_profiles_count','full_address_maximum','normal_address_maximum')}))
