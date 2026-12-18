"""State0E до внешнего RET, полный большой эффект и общий вычислитель.

Документация: ../../../Docs/ActionLinkedProximity.md#полный-внешний-возврат
"""
from collections import Counter
import json
from CheckIntro import ROOT
from CheckActionParameterActivation import RecordedBanks,flat_action
from CheckControlsTextQueue import base_memory
from CheckMusic import Simulator,get_registers
from CheckScreenUpdate import PortTrace
from CheckActionNearestCandidate import NearestMachine
from ReferenceActionClassRefresh import RefreshMachine
from ReferenceControlsPointRespawn import cp_flags,refresh
from ReferenceActionLogRatio import LOG,EXP
from ReferenceActionHalfDeltaCodes import evaluate as geometry
from ReferenceActionRecordCodeStep import apply_codes
from CheckActionSelectedRecordStep import arguments


from CheckActionLinkedProximity import LinkedMachine
from ReferenceActionLargeClassEffect import LargeClassMachine
from CheckEffects import memory_image
from CheckActionObjectOffsetTransfer import reference as prepare_reference
from ReferenceActionObjectOffsetVector import evaluate as vector_reference

class FullLinkedMachine(LinkedMachine,LargeClassMachine):
    pass


class Byte11Banks(RecordedBanks):
    """Наблюдение байта двух записей только при исполнении CPU."""
    cpu=None
    watched=(0xA111,0xA151)

    def __getitem__(self,index):
        value=super().__getitem__(index)
        if self.recording and self.cpu is not None:
            if isinstance(index,int) and index in self.watched:
                self.byte11_events.append(('read',index,self.cpu.registers[24],value))
            elif isinstance(index,slice):
                addresses=range(*index.indices(65536))
                for address in self.watched:
                    if address in addresses:
                        self.byte11_events.append(('read',address,self.cpu.registers[24],super().__getitem__(address)))
        return value

    def __setitem__(self,index,value):
        if self.recording and self.cpu is not None and index in self.watched:
            self.byte11_events.append(('write',index,self.cpu.registers[24],value))
        super().__setitem__(index,value)


def main(byte11_only=False):
    flat=flat_action();flat[0x9100:0x9200]=[v&255 for v in LOG];flat[0x9200:0x9300]=[v>>8 for v in LOG];flat[0x9300:0x9400]=EXP
    banks=[bytearray([0xA0+i]*0x4000) for i in range(8)]
    banks[5],banks[2],banks[0]=bytearray(flat[0x4000:0x8000]),bytearray(flat[0x8000:0xC000]),bytearray(flat[0xC000:])
    banks[1]=bytearray(base_memory()[0xC000:]);ratio=bytes(flat[0x9A00:0x9B00]);root=bytes(banks[1][:768])
    memory=(Byte11Banks if byte11_only else RecordedBanks)(banks=banks,out7ffd=16);baseline=[bytearray(bank) for bank in banks]
    banks[3][:]=bytes(memory_image()[0xC000:])
    objects=(ROOT/'Tools/Disasm/Extracted/Active/24_OBJECT3D.C.bin').read_bytes();banks[4][:len(objects)]=objects
    rom=bytes((i*71+39+(i>>8)*13)&255 for i in range(0x4000));memory.roms=(memory.roms[0],rom)
    baseline=[bytearray(b) for b in memory.banks]
    simulator=Simulator(memory);cases=0;paths=Counter();depth=0;r_proved=0
    byte11_summary={}
    if byte11_only:
        from hashlib import sha256
        manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
        disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
        assert sha256(disk).hexdigest()==manifest['sha256']
        entry=next(row for row in manifest['entries'] if row['slot']==17)
        assert (ROOT/'Tools/Disasm/Extracted/Active/17_ACTION.C.bin').read_bytes()==disk[entry['offset']:entry['offset']+entry['length']]
        flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
        instructions=next(row['instructions'] for row in flow if row['name']=='Action')
        read_pc=next(row['address'] for row in instructions if 0xF009<=row['address']<0xF03D and row['operation']=='LD A,(HL)')
        write_pc=next(row['address'] for row in instructions if row['address']>=0xC000 and row['operation']=='LD (HL),A')
        memory.cpu=simulator;memory.byte11_events=[];memory.writes=[]
        # Положительный контроль чтения и записи исходными инструкциями, отдельно от сценариев.
        for address in memory.watched:
            simulator.registers[6],simulator.registers[7]=address>>8,address&255
            simulator.registers[0]=memory[address]
            memory.recording=True
            for pc in (read_pc,write_pc):
                simulator.registers[24]=pc
                simulator.run()
            memory.recording=False
        assert [(kind,address) for kind,address,_,_ in memory.byte11_events]==[
            (kind,address) for address in memory.watched for kind in ('read','write')]
    for sample in range(256):
        index=1 if byte11_only else sample
        for mode in range(4):
            for code in (*range(26),*range(128,154)):
                if byte11_only and code!=9:continue
                for bit4 in (0,16):
                    memory.recording=False
                    for page in range(8):memory.banks[page][:]=baseline[page]
                    memory.out7ffd(16)
                    for row,kind in enumerate((0,5,6,7,14,18)):
                        pointer=0xA100+64*row;memory[pointer],memory[pointer+1],memory[pointer+18]=row,1,kind
                    memory[0xA740],memory[0xA741]=128,128
                    ix=0xA100;selected=0xA100+64*index
                    for axis,value in enumerate((0x1234,0x2345,0x3456)):memory[ix+2*axis],memory[ix+2*axis+1]=value&255,value>>8
                    memory[ix+18],memory[ix+11],memory[ix+21],memory[ix+22]=code,index,0 if cases&1 else 255,13 if cases&2 else 12
                    if byte11_only:
                        memory[ix+10],memory[ix+17],memory[ix+22]=14,sample,0
                        linked_byte11=(73*sample+91)&255
                        memory[selected+17]=linked_byte11
                    memory[ix+8],memory[ix+9],memory[ix+37]=cases*73&255,cases*109&255,(0,1,2,3,127,128,255)[cases%7]
                    if index<25:
                        for axis,delta in enumerate((0,255,65535) if mode!=3 else (256,1024,0xF000)):
                            value=(memory[ix+2*axis]+256*memory[ix+2*axis+1]+delta)&65535
                            memory[selected+2*axis],memory[selected+2*axis+1]=value&255,value>>8
                        memory[selected+18]=18 if mode==1 else 19
                        memory[selected+24]=(cases*37&0xEF)|bit4
                        if mode==0:memory[selected+1]=128
                    stack=0xBFFE;memory[stack],memory[stack+1]=255,63
                    initial=get_registers({'PC':0xF009,'SP':stack,'AF':(cases*109)&65535,'HL':0x1357,'DE':0x2468,'BC':0x369C,
                        '^AF':0xDEF0,'^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC,'IX':ix,'IY':0x5C3A},None,False)
                    initial[14],initial[15],initial[26],initial[27]=cases&255,(cases*17)&255,cases&1,cases%3
                    for offset,byte in {7:index,10:14,15:(0,3,127,255)[mode],16:index,36:code*73&255}.items():
                        memory[ix+offset]=byte
                    model=FullLinkedMachine(memory.banks,initial);model.ports=[];model.linked(ratio,root)
                    if model.r[24]==0xEA29:
                        model.large_class_effect(rom);assert model.r[24]==0xF03A
                        model.m1(1);model.r[24]=0xF0F8
                    record={offset:model.read(ix+offset) for offset in (1,7,8,9,10,15,16,18,36)}
                    wanted,writes,common_path=prepare_reference(model.r,ix,record)
                    def apply(writes):
                        for address,byte in writes:
                            bank=5 if address<0x8000 else 2 if address<0xC000 else 0
                            model.banks[bank][address&0x3FFF]=byte
                            model.writes.append((bank,address&0x3FFF,byte))
                    apply(writes)
                    if wanted[24]==0x6D06:
                        result=vector_reference(RecordedBanks(banks=model.banks,out7ffd=16),wanted,
                            (record[7],(record[8]+128)&255,record[9]),0x3FFF)
                        wanted=result['registers'];apply(result['writes'])
                    model.r=wanted;paths['common/'+common_path]+=1
                    simulator.registers[:]=initial;trace=PortTrace(simulator);simulator.set_tracer(trace);memory.writes=[]
                    if byte11_only:memory.byte11_events=[]
                    memory.recording=True
                    for _ in range(5000):
                        if simulator.registers[24]==0x3FFF:break
                        simulator.run()
                    else:raise AssertionError(('нет границы',index,mode,code,bit4))
                    memory.recording=False
                    compared=[*range(25),26,27]
                    assert all(model.r[i]==simulator.registers[i] for i in compared),(cases,index,mode,model.path,[(i,model.r[i],simulator.registers[i]) for i in compared if model.r[i]!=simulator.registers[i]])
                    assert memory.banks==model.banks and Counter(memory.writes)==Counter(model.writes),(cases,'RAM',model.path)
                    assert trace.writes==model.ports and memory.o7ffd==16
                    if byte11_only:
                        assert not memory.byte11_events,(cases,mode,bit4,memory.byte11_events)
                        assert memory[ix+17]==sample
                        assert memory[selected+17]==linked_byte11
                        key=f'{mode}/{bit4}'
                        summary=byte11_summary.setdefault(key,dict(
                            cases=0,old_values=[],linked_values=[],accesses=Counter(),outcomes=Counter()))
                        summary['cases']+=1;summary['old_values'].append(sample)
                        summary['linked_values'].append(linked_byte11)
                        summary['accesses'].update(f'{kind}/{address:04X}/{pc:04X}/{value:02X}'
                                                   for kind,address,pc,value in memory.byte11_events)
                        summary['outcomes'].update([f'{memory[ix+10]:02X}/{memory[ix+17]:02X}'])
                    for bank,offset,_ in memory.writes:
                        if bank==2 and stack-20<=offset+0x8000<stack:depth=max(depth,stack-offset-0x8000)
                    r_proved+=1;paths.update(model.path);cases+=1
                    if cases%32768==0:print(str(cases)+' linked proximity cases passed',flush=True)
    assert cases==(2048 if byte11_only else 106496) and paths['large_effect_boundary'] and paths['far_geometry'] and paths['near_class_refresh']
    result=dict(passed=True,total_cases=cases,paths=dict(paths),all_256_indices_with_modes_and_class_aliases=True,
        exact_registers_flags_sp_and_all_ram=True,exact_R_cases=r_proved,far_geometry_R_proved=True,
        full_eight_bank_ram_and_write_multiplicity_compared=True,real_ports_compared=True,
        maximum_additional_stack_bytes=depth,large_effect_body_executed=True,common_tail_executed=True,full_external_return=True,
        synthetic_ROM_used=True,correlated_phase_scale_profiles=True,exact_T_claimed=False,
        boundaries=[0x3FFF],all_input_products_exhausted=False,
        assembly_executed=False,irq_executed=False,native_execution=False)
    filename='ActionLinkedProximityCompositionVerification.json'
    if byte11_only:
        for row in byte11_summary.values():
            linked_values=row.pop('linked_values')
            assert sorted(linked_values)==list(range(256))
            row['linked_values_checked']=len(linked_values)
        result.update(all_256_indices_with_modes_and_class_aliases=False,
                      fixed_class=9,fixed_link_index=1,fixed_saved_state=0,
                      all_256_current_byte11_values_in_each_mode=True,
                      all_256_linked_byte11_values_in_each_mode=True,
                      linked_byte11_profile='(73 * current_byte11 + 91) & 255',
                      watched_byte11_addresses=list(memory.watched),
                      current_record_byte11_unchanged=True,linked_record_byte11_unchanged=True,
                      observer_read_and_write_controls_passed=True,
                      original_disk_sha256=manifest['sha256'],byte11_summary=byte11_summary)
        filename='ActionState0EByte11PathsVerification.json'
    (ROOT/'Tools/Disasm/Reports'/filename).write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('paths','byte11_summary')},indent=2))
    return result


if __name__=='__main__':main()
