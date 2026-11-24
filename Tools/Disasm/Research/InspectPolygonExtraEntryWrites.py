"""Точная запись внутреннего входа D1C0, без доказательства его достижимости.

Документация: ../../../Docs/ActionPolygonFillRows.md#дополнительная-пара-по-d1c0
"""
from hashlib import sha256
import json
from pathlib import Path
from CheckIntro import ROOT
from CheckMusic import Simulator,get_registers,PC,SP
from CheckMusicGateTicks import Memory


def inspect():
    folder=ROOT/'Tools/Disasm/Reports';flow_path=folder/'ControlFlow.json'
    flow=json.loads(flow_path.read_bytes())
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256'];entries={e['slot']:e for e in manifest['entries']}
    results=[];targets=[0xA118+64*i for i in range(27)]
    for region in ('Action','ThreeD'):
        rows=[r for g in flow if g['name']==region for r in g['instructions'] if 0xD1C0<=r['address']<0xD1FE]
        assert [(r['address'],r['operation'],r['hex']) for r in rows]==[
            (0xD1C0+i,op,raw) for i in range(62)
            for op,raw in [('LD (BC),A','02') if i%2==0 else ('INC C','0c')]]
        for r in rows:
            raw=bytes.fromhex(r['hex']);off=entries[r['slot']]['offset']+r['offset']
            assert disk[off:off+len(raw)]==raw
        base=[0xA5]*65536;base[0xD1C0:0xD1FE]=bytes.fromhex('020c')*31
        memory=Memory(base);cpu=Simulator(memory);touched=set();witnesses=[]
        initial=get_registers(dict(PC=0xD1C0,SP=0xBFFE,HL=0x1357,DE=0x2468,IX=0xABCD,IY=0x5C3A),None,False)
        def run(address,value,prefix=False):
            nonlocal touched
            memory.recording=False
            for target in touched:memory[target]=base[target]
            cpu.registers[:]=initial;cpu.registers[0:4]=[value,0x5A,address>>8,address&255]
            memory.writes=[];memory.recording=True
            if prefix:
                for _ in range(62):cpu.run()
                expected=[((address&0xFF00)|((address+i)&255),value) for i in range(31)]
                assert cpu.registers[PC]==0xD1FE
                assert cpu.registers[2:4]==[address>>8,(address+31)&255]
            else:
                cpu.run();expected=[(address,value)] if address>=0x4000 else []
                assert cpu.registers[PC]==0xD1C1 and cpu.registers[2:4]==[address>>8,address&255]
                assert cpu.registers[1]==0x5A
            memory.recording=False;touched={a for a,v in memory.writes}
            assert memory.writes==expected and cpu.registers[SP]==0xBFFE
            assert cpu.registers[0]==value
            assert cpu.registers[4:13]==initial[4:13]
            for a,v in expected:assert memory[a]==v
        # Проверка каждого BC, один LD (BC),A не ограничивает адрес и не переносит C в B.
        for address in range(65536):run(address,0xA5)
        # Проверка всех записываемых значений для каждого канонического поля и отдельного PLAYER.
        for address in targets:
            for value in range(256):
                run(address,value)
                if address==0xA118 and value in (0,32,128,255):
                    witnesses.append(dict(BC=address,A=value,PC_after=cpu.registers[PC],ReuseByte=memory[address]))
        # Проверка всего линейного префикса до маскированного правого края.
        for address in targets+[0x80FF]:run(address,0xA5,prefix=True)
        results.append(dict(region=region,source_slot=rows[0]['slot'],prefix_instructions_physically_checked=len(rows),
            prefix_original_sha256=sha256(bytes.fromhex(''.join(r['hex'] for r in rows))).hexdigest(),
            all_BC_single_instruction_CPU_profiles=65536,all_field_value_CPU_profiles=27*256,
            full_31_store_prefix_CPU_profiles=28,ReuseByte_witnesses=witnesses,
            first_store_exact_address='BC',first_store_exact_value='A',
            prefix_destination_formula='(initial_B<<8)|((initial_C+i)&255), i=0..30',
            ROM_writes_ignored_by_CPU_model=True,arbitrary_self_modified_continuation_executed=False,
            normal_D1C0_entry_provenance_proved=False))
    assert results[0]['prefix_original_sha256']==results[1]['prefix_original_sha256']
    return dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_path.read_bytes()).hexdigest(),regions=results,
        CPU_profiles_count=2*(65536+27*256+28),CPU_executed=True,
        canonical_fixed_field_addresses=targets,source_memory_is_synthetic_except_original_prefix=True,
        exact_numeric_address_relation_proved=True,conditional_exclusion_certificate_created=False,
        global_unused_or_normal_reachability_proved=False,
        IRQ_executed=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    r=inspect()
    (ROOT/'Tools/Disasm/Reports/PolygonExtraEntryWritesInspection.json').write_text(
        json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=r['passed'],CPU_profiles=r['CPU_profiles_count'],regions=len(r['regions']))))
