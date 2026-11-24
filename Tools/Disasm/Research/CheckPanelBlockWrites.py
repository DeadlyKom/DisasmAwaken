"""Три блочных писателя HR на PANEL, восемь физических отображений окна.

Документация: ../../../Docs/ActionUnpack.md#блочные-команды-для-panel
"""
from hashlib import sha256
import json
from pathlib import Path
from CheckIntro import ROOT
from CheckActionParameterActivation import RecordedBanks,flat_action
from CheckMusic import Simulator,PC,SP
from PackedResourceCodec import decode


def inspect():
    folder=ROOT/'Tools/Disasm/Reports';flow_path=folder/'ControlFlow.json'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256'];entries={e['slot']:e for e in manifest['entries']}
    def payload(slot):
        e=entries[slot];return disk[e['offset']:e['offset']+e['length']]
    flat=flat_action();assert bytes(flat[0x8000:])==payload(17)[0x2000:]
    body=[r for g in json.loads(flow_path.read_bytes()) if g['name']=='Action'
          for r in g['instructions'] if 0xAB23<=r['address']<0xAC44]
    assert len(body)==184
    for r in body:
        raw=bytes.fromhex(r['hex']);off=entries[r['slot']]['offset']+r['offset']
        assert bytes(flat[r['address']:r['address']+len(raw)])==disk[off:off+len(raw)]==raw
    packed=payload(25);assert packed[:2]==b'HR'
    size=int.from_bytes(packed[2:4],'little');length=int.from_bytes(packed[4:6],'little')
    assert (size,length)==(0x1B00,len(packed)) and length==1463
    decoded=decode(packed)['data'];assert len(decoded)==size
    relocated=0xC000+size-length;targets={0x2118+64*i for i in range(27)};profiles=[]
    for upper in range(8):
        banks=[bytearray([0xA0+i]*0x4000) for i in range(8)]
        banks[5][:]=bytes(flat[0x4000:0x8000]);banks[2][:]=bytes(flat[0x8000:0xC000])
        memory=RecordedBanks(banks=banks,out7ffd=0x10|upper)
        for offset,value in enumerate(packed):memory[0xC000+offset]=value
        memory[0xBFFE]=255;memory[0xBFFF]=63
        expected=[bytearray(b) for b in memory.banks]
        expected[upper][relocated+1-0xC000:relocated+length-0xC000]=packed[1:]
        expected[upper][:size]=decoded
        cpu=Simulator(memory,{'PC':0xAB23,'HL':0xC000,'DE':0xC000,'SP':0xBFFE},config={'fast_ldir':False})
        events={pc:[] for pc in (0xAB3C,0xABC0,0xABD9)};memory.writes=[];memory.recording=True
        for steps in range(600000):
            if cpu.registers[PC]==0x3FFF:break
            pc=cpu.registers[PC];before=len(memory.writes)
            cpu.opcodes[memory[pc]]()
            if pc in events:events[pc].extend(memory.writes[before:])
        else:raise AssertionError(('PANEL не завершён',upper))
        memory.recording=False
        assert cpu.registers[SP]==0xC000 and memory.o7ffd==0x10|upper
        assert not any(bank==2 and offset in targets for bank,offset,value in memory.writes)
        for bank in range(8):
            for offset,(actual,wanted) in enumerate(zip(memory.banks[bank],expected[bank])):
                assert actual==wanted or bank==2 and 0x3FF4<=offset<0x3FFE,(upper,bank,offset)
        summaries=[]
        for pc,writes in events.items():
            assert writes and all(bank==upper and 0<=offset<size for bank,offset,value in writes)
            if pc==0xAB3C:
                assert len(writes)==length-1
                assert [offset for bank,offset,value in writes]==list(range(size-1,relocated-0xC000,-1))
            summaries.append(dict(PC=pc,executed_writes=len(writes),physical_bank=upper,
                minimum_bank_offset=min(offset for bank,offset,value in writes),
                maximum_bank_offset=max(offset for bank,offset,value in writes)))
        profiles.append(dict(upper_bank=upper,instructions=steps,block_sites=summaries,
            all_eight_bank_RAM_compared_except_stack_residue=True,all_ReuseByte_writes=0))
    return dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_path.read_bytes()).hexdigest(),
        unpacker_original_instructions_checked=len(body),PANEL_sha256=sha256(packed).hexdigest(),
        decoded_sha256=sha256(decoded).hexdigest(),source=0xC000,destination=0xC000,
        unpacked_size=size,packed_size=length,relocated_source=relocated,
        CPU_profiles=profiles,CPU_profiles_count=8,CPU_executed=True,
        canonical_fixed_field_addresses=[0xA118+64*i for i in range(26)],separate_PLAYER_numeric_address=0xA798,
        source_is_directly_loaded_original_PANEL=True,DOS_executed=False,
        arbitrary_resources_and_legacy_temporary_callers_covered=False,
        all_game_caller_input_invariants_proved=False,IRQ_executed=False,
        assembly_executed=False,native_execution=False)


if __name__=='__main__':
    r=inspect()
    (ROOT/'Tools/Disasm/Reports/PanelBlockWritesVerification.json').write_text(
        json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=r['passed'],CPU_profiles=r['CPU_profiles_count'],block_sites=3)))
