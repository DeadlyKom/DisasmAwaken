"""Условные адреса 18 писателей окружностей и контрпримеры вне договора.

Документация: ../../../Docs/ControlsCircleKernels.md#адреса-косвенных-писателей
"""
from hashlib import sha256
import json
from pathlib import Path
import re
from CheckIntro import ROOT
from CheckControlsTextQueue import base_memory
from CheckMusic import Simulator,get_registers,PC,SP
from CheckMusicGateTicks import Memory


def inspect():
    folder=ROOT/'Tools/Disasm/Reports'
    flow_path=folder/'ControlFlow.json';flow=json.loads(flow_path.read_bytes())
    functions_path=folder/'Functions.json';functions=json.loads(functions_path.read_bytes())
    names=('CircleRasterCore','LeftClippedCircleCore','RightClippedCircleCore')
    owners=[f for f in functions if f['region']=='Controls' and f['name'] in names]
    assert len(owners)==3
    body=[r for g in flow if g['name']=='Controls' for r in g['instructions']
          if any(r['slot']==f['slot'] and f['offset']<=r['offset']<f['end_offset'] for f in owners)]
    code={r['address']:r for r in body}
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256'];entries={e['slot']:e for e in manifest['entries']}
    base=base_memory();e=entries[22];payload=(ROOT/(e['path']+'.bin')).read_bytes()
    assert bytes(base[0xC000:0xC000+len(payload)])==payload==disk[e['offset']:e['offset']+len(payload)]
    for r in body:
        raw=bytes.fromhex(r['hex']);off=entries[r['slot']]['offset']+r['offset']
        assert disk[off:off+len(raw)]==raw
    prefixes=((0xD64F,0xD673),(0xD6E2,0xD706),(0xD75A,0xD773),
              (0xD7E5,0xD7FE),(0xD852,0xD86D),(0xD8D5,0xD8F0))
    allowed={'LD A,C','AND (HL)','LD D,A','CPL','AND IXL','OR D','LD (HL),A',
             'LD D,L','LD L,E','LD A,B','OR (HL)','LD A,D','SUB E','DEC A','SRL A',
             'INC L','LD A,IXL','LD A,#00'}
    domains={};proofs=[]
    # Проверка всех инструкций обоих путей по чётности, H не изменяется.
    for start,end in prefixes:
        rows=[r for r in body if start<=r['address']<end];assert rows and rows[0]['address']==start
        destinations=[];branches=[]
        for r in rows:
            op=r['operation']
            if re.fullmatch(r'LD \(#[0-9A-F]{4}\),A',op):
                operand=int(op[5:9],16)
                assert r['address']<operand<end and code[operand-1]['operation']=='LD A,#00'
                continue
            if op.startswith('JR NC,#'):
                target=int(op[-4:],16);assert r['address']<target==end
                branches.append(r['address']);continue
            assert op in allowed,(r['address'],op)
            if op=='LD (HL),A':destinations.append(r['address'])
        assert len(branches)==1
        for pc in destinations:
            assert pc not in domains
            domains[pc]=dict(range_end_exclusive=[0x8000,0x8C00],
                proof_family='circle_row_prefix_preserves_H',prefix_start=start,prefix_end_exclusive=end,
                H_at_each_row_prefix_inclusive=[0x80,0x8B],L_and_E_unrestricted_bytes=True,
                original_bank1_code_no_IRQ_and_disjoint_stack_required=True,
                whole_loop_H_invariant_proved=False,arbitrary_entry_addresses_excluded=True,
                FillEvenSpan_PUSH_and_external_stack_writes_included=False)
        proofs.append(dict(start=start,end_exclusive=end,instructions=len(rows),store_PCs=destinations,
            only_L_changed_in_destination_pair=True,only_forward_parity_branch=True))
    assert len(domains)==18
    assert set(domains)=={r['address'] for r in body if r['operation']=='LD (HL),A'}
    watched={0xA118+64*i for i in range(27)};watched|={a+0x4000 for a in tuple(watched)}
    assert all(not watched.intersection(range(*d['range_end_exclusive'])) for d in domains.values())
    class TraceMemory(Memory):
        registers=None
        def __setitem__(self,address,value):
            if getattr(self,'recording',False):self.events.append((self.registers[PC],address,value))
            super().__setitem__(address,value)
    memory=TraceMemory(base);cpu=Simulator(memory);memory.registers=cpu.registers;examples=[]
    # Проверка исходных входных фильтров вверх с H=A1, вне объявленного договора растра.
    for entry,stop,left,right in ((0xD633,0xD673,0x10,0x18),
                                  (0xD73B,0xD773,0x10,0x18),(0xD833,0xD86D,0x18,0x20)):
        memory.recording=False;memory[:]=base;memory[0xD18B]=0
        memory[0xA118]=0xA5;memory[0xBFFA:0xBFFE]=[0x5A,0xA5,255,63]
        cpu.registers[:]=get_registers(dict(PC=entry,SP=0xBFFA,HL=0xA100|right,
            DE=left,BC=0x8001,IX=0x55AA),None,False)
        memory.events=[];memory.writes=[];memory.recording=True
        for _ in range(90):
            if cpu.registers[PC]==stop:break
            cpu.run()
        else:raise AssertionError(('Нет ожидаемого выхода',entry,cpu.registers[PC]))
        memory.recording=False
        assert cpu.registers[SP]==0xBFFA
        aliases=[dict(PC=pc,address=a,value=v) for pc,a,v in memory.events if a in watched]
        assert aliases and {a['address'] for a in aliases}=={0xA118}
        assert [a['value'] for a in aliases]==([0x80,0xAA] if entry==0xD833 else [0xAB])
        assert all(a['PC'] in domains for a in aliases)
        examples.append(dict(Entry=entry,Direction=0,HL=0xA100|right,E=left,
            ReuseByte_writes=aliases,final_ReuseByte=memory[0xA118],
            stopped_before_FillEvenSpan=True,normal_input_provenance_proved=False))
    return dict(passed=True,original_disk_sha256=manifest['sha256'],store_domains=domains,
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_path.read_bytes()).hexdigest(),
        function_registry_sha256=sha256(functions_path.read_bytes()).hexdigest(),
        row_prefix_proofs=proofs,ReuseByte_alias_CPU_examples=examples,CPU_profiles_count=3,CPU_executed=True,
        source_memory_is_original_slot22=True,entire_loop_or_generated_PUSH_executed=False,
        all_normal_callers_satisfy_row_page_condition_proved=False,
        IRQ_executed=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    r=inspect()
    (ROOT/'Tools/Disasm/Reports/ControlsCircleStoreDomainsInspection.json').write_text(
        json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=r['passed'],stores=len(r['store_domains']),CPU_profiles=r['CPU_profiles_count'])))
