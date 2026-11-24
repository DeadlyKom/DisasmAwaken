"""Шесть байтов тела NEWS через исходные фрагменты вылета, гиперперехода и возврата.

Документация: ../../../Docs/StationNewsTransfer.md#все-байты-тела-через-шесть-копий
"""
from hashlib import sha256
import json
from pathlib import Path
from CheckIntro import ROOT
from CheckMusic import Simulator,get_registers,PC,SP
from skoolkit.pagingtracer import SliceableMemory


def inspect():
    folder=ROOT/'Tools/Disasm/Reports';flow_path=folder/'ControlFlow.json'
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256'];entries={r['slot']:r for r in manifest['entries']}
    code={g['name']:{r['address']:r for r in g['instructions']} for g in json.loads(flow_path.read_bytes())}
    stages=[('Station',0x7EA7,0x7EB2,0,0x983B,0x4000,512),
            ('StationExit',0x4237,0x4242,0,0x4000,0x9BBD,512),
            ('Action',0x4215,0x4220,0,0x9BBD,0x4000,481),
            ('Action',0x4235,0x4240,0,0x4000,0x9BBD,481),
            ('Controls',0xDD00,0xDD0B,1,0x9BBD,0x4000,512),
            ('Controls',0x4220,0x422B,1,0x4000,0x983B,481)]
    descriptions=[]
    for region,start,end,bank,source,destination,length in stages:
        rows=[code[region][pc] for pc in (start,start+3,start+6,start+9)]
        assert [r['operation'] for r in rows]==[
            f'LD HL,#{source:04X}',f'LD DE,#{destination:04X}',f'LD BC,#{length:04X}','LDIR']
        raw=b''.join(bytes.fromhex(r['hex']) for r in rows);assert len(raw)==end-start==11
        for row in rows:
            opcode=bytes.fromhex(row['hex']);off=entries[row['slot']]['offset']+row['offset']
            assert disk[off:off+len(opcode)]==opcode
        descriptions.append(dict(region=region,start=start,end_exclusive=end,bank=bank,
            source=source,destination=destination,length=length,hex=raw.hex()))
    names=(('EndHour',0),('SystemWord0',0),('SystemWord0',1),('SystemWord1',0),('SystemWord1',1),('PlanetIndex',0))
    field_map=[dict(field=name,byte_in_field=byte_in_field,station_address=0x98C0+i,action_address=0x9C42+i,
        buffer_address=0x4085+i,context_offset=0x85+i) for i,(name,byte_in_field) in enumerate(names)]
    cases=executed=0
    # Проверка каждого байта поля во всех значениях, остальные байты контекста тоже сравниваются.
    for byte_index in range(6):
        for value in range(256):
            memory=SliceableMemory(banks=[bytearray(0x4000) for _ in range(8)],out7ffd=0x10)
            initial=bytes((i*37+value*11+byte_index*17)&255 for i in range(512))
            initial=initial[:0x85+byte_index]+bytes((value,))+initial[0x86+byte_index:]
            for i,byte in enumerate(initial):memory[0x983B+i]=byte
            cpu=Simulator(memory,config={'fast_ldir':False})
            for stage in descriptions:
                memory.out7ffd(0x10|stage['bank'])
                for i,byte in enumerate(bytes.fromhex(stage['hex'])):memory[stage['start']+i]=byte
                source=stage['source'];destination=stage['destination'];length=stage['length']
                before=bytes(memory[source:source+length])
                cpu.registers[:]=get_registers(dict(PC=stage['start'],SP=0x5FFF,AF=0xA55A),None,False)
                for _ in range(520):
                    if cpu.registers[PC]==stage['end_exclusive']:break
                    cpu.run()
                else:raise AssertionError(('Не завершено копирование',byte_index,value,stage['region']))
                assert bytes(memory[destination:destination+length])==before
                assert memory[destination+0x85+byte_index]==value
                assert cpu.registers[SP]==0x5FFF
                assert cpu.registers[2:4]==[0,0]
                assert cpu.registers[4:6]==list((destination+length).to_bytes(2,'big'))
                assert cpu.registers[6:8]==list((source+length).to_bytes(2,'big'))
                executed+=1
            assert bytes(memory[0x983B:0x983B+481])==initial[:481]
            assert bytes(memory[0x98C0:0x98C6])==initial[0x85:0x8B]
            cases+=1
    assert cases==1536 and executed==9216
    return dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_path.read_bytes()).hexdigest(),CPU_cases=cases,
        original_copy_fragments_executed=executed,values_per_byte=256,body_bytes=6,
        field_map=field_map,stages=descriptions,each_full_destination_compared=True,
        SP_BC_HL_DE_at_each_fragment_boundary_compared=True,final_481_bytes_match_initial=True,
        CPU_executed=True,synthetic_context_between_copy_fragments=True,
        actual_disk_loads_full_callers_or_flight_between_fragments_executed=False,
        complete_48_bit_product_exhausted=False,semantic_NEWS_consumers_proved=False,
        flags_R_T_and_write_multiplicity_independently_compared=False,
        IRQ_executed=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    r=inspect()
    (ROOT/'Tools/Disasm/Reports/NewsBodyTransportVerification.json').write_text(
        json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=r['passed'],cases=r['CPU_cases'],copy_fragments=r['original_copy_fragments_executed'])))
