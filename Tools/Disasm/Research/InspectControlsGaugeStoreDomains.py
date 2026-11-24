"""Адреса 18 писателей шкалы и прямой вход, изменяющий ReuseByte.

Документация: ../../../Docs/ControlsSixRowGauge.md#адреса-записи-и-reusebyte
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
    functions_path=folder/'Functions.json'
    owner=next(f for f in json.loads(functions_path.read_bytes())
               if f['region']=='Controls' and f['name']=='DrawSixRowGauge')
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
    def operations(start,end):
        return [r['operation'] for r in body if start<=r['address']<end]
    # Проверка сохранения верхнего адресного байта между столбцами всех трёх видов.
    for start,end,store,inc,tail in (
        (0xE917,0xE928,'LD (HL),E','INC H',['LD A,H','SUB D','LD H,A','INC L','DJNZ #E917']),
        (0xE938,0xE949,'LD (DE),A','INC D',['LD A,D','SUB #05','LD D,A','EX DE,HL','INC L']),
        (0xE961,0xE973,'LD (HL),D','INC H',['LD A,H','SUB E','LD H,A','INC L','DJNZ #E961','RET'])):
        assert operations(start,end)==[op for i in range(6) for op in ([store,inc] if i<5 else [store])]+tail
    assert operations(0xE913,0xE917)==['LD B,A','LD DE,#05AA']
    assert operations(0xE92F,0xE938)==['LD C,A','LD B,#00','EX DE,HL','LD HL,#E973','ADD HL,BC','LD A,(HL)']
    assert operations(0xE95D,0xE961)==['LD DE,#0005','XOR A']
    groups=[(start,[start+2*i for i in range(6)]) for start in (0xE917,0xE938,0xE961)]
    pcs={pc for _,group in groups for pc in group}
    assert len(pcs)==18
    domains={pc:dict(range_end_exclusive=[0x4000,0xA100],
        proof_family='six_row_gauge_preserved_high_byte',initial_H_inclusive=[0x40,0x9B],
        initial_L_and_A_unrestricted_bytes=True,row=index,
        address_formula='256*(initial_H+row)+((initial_L+column)&255)',
        original_Entry_code_masks_bank1_and_no_IRQ_required=True,
        destination_code_masks_and_external_return_disjoint_required=True,
        all_callers_satisfy_initial_H_condition_proved=False)
        for _,group in groups for index,pc in enumerate(group)}
    watched={0xA118+64*i for i in range(27)};watched|={a+0x4000 for a in tuple(watched)}
    assert all(not watched.intersection(range(*d['range_end_exclusive'])) for d in domains.values())
    class TraceMemory(Memory):
        registers=None
        def __setitem__(self,address,value):
            if getattr(self,'recording',False):self.events.append(dict(PC=self.registers[PC],address=address,value=value))
            super().__setitem__(address,value)
    memory=TraceMemory(base);cpu=Simulator(memory);memory.registers=cpu.registers
    profiles=[];exercised=set()
    # Проверка прямого входа с шестой строкой по адресу Record00.ReuseByte для каждого уровня.
    for value in range(256):
        memory.recording=False;memory[:]=base;memory[0xBFFE:0xC000]=[255,63]
        expected=list(memory)
        effective=((value+8)&248) if value and value&7==7 else value
        full=(effective>>3)&7;remainder=effective&7
        rounded=(((effective+8)&255)>>3)&7 if remainder else full
        patterns=[0xAA]*full+([0xAA & ((255 << (7-remainder))&255)] if remainder else [])+[0]*max(6-rounded,0)
        expected_events=[]
        for column,pattern in enumerate(patterns):
            group=groups[0][1] if column<full else groups[1][1] if remainder and column==full else groups[2][1]
            for row,pc in enumerate(group):
                address=((0x9C+row)<<8)|(0x18+column)
                expected[address]=pattern
                expected_events.append(dict(PC=pc,address=address,value=pattern))
        cpu.registers[:]=get_registers(dict(PC=owner['address'],SP=0xBFFE,HL=0x9C18,AF=value<<8,
            DE=0x2468,BC=0x369C),None,False)
        memory.events=[];memory.writes=[];memory.recording=True
        for _ in range(1000):
            if cpu.registers[PC]==0x3FFF:break
            cpu.run()
        else:raise AssertionError('Шкала не вернулась')
        memory.recording=False
        assert memory==expected and memory.events==expected_events
        exercised.update(e['PC'] for e in memory.events)
        assert cpu.registers[SP]==0xC000 and cpu.registers[6:8]==[0x9C,0x18+len(patterns)]
        aliases=[e for e in memory.events if e['address'] in watched]
        assert len(aliases)==1 and aliases[0]['address']==0xA118
        profiles.append(dict(A=value,ReuseByte_write=aliases[0],columns=len(patterns)))
    assert {r['ReuseByte_write']['PC'] for r in profiles}=={0xE921,0xE942,0xE96B}
    assert exercised==pcs
    old_path=folder/'ControlsSixRowGaugeVerification.json';old=json.loads(old_path.read_bytes())
    assert old['passed'] and old['total_cases']==262144
    return dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_path.read_bytes()).hexdigest(),
        function_registry_sha256=sha256(functions_path.read_bytes()).hexdigest(),store_domains=domains,
        alias_HL=0x9C18,alias_CPU_profiles=profiles,CPU_profiles_count=len(profiles),CPU_executed=True,
        all_own_memory_and_store_PC_checked=True,all_store_sites_exercised=exercised==pcs,
        previous_CPU_report_sha256=sha256(old_path.read_bytes()).hexdigest(),previous_CPU_report_rerun=False,
        normal_alias_input_provenance_proved=False,IRQ_executed=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    r=inspect()
    (ROOT/'Tools/Disasm/Reports/ControlsGaugeStoreDomainsInspection.json').write_text(
        json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=r['passed'],store_sites=len(r['store_domains']),CPU_profiles=r['CPU_profiles_count'])))
