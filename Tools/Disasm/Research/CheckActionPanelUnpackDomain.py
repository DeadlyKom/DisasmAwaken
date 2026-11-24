"""Физические назначения штатной распаковки PANEL, без исполнения загрузчика DOS.

Документация: ../../../Docs/ActionUnpack.md#назначения-распаковки-panel
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckIntro import ROOT
from CheckActionParameterActivation import RecordedBanks, flat_action
from CheckMusic import Simulator, PC, SP
from PackedResourceCodec import decode


def check_banked_boot_panel(expected,packed):
    """Исходный выбор страницы, настоящая ROM и возврат распаковки PANEL."""
    from CheckAwakenBasicRun import BasicLoadMemory
    from CheckBootBankFileReads import boot_memory,FileReadPorts
    from CheckControlsLegacySectorRead import run_with_rom
    from CheckScreenUpdate import put
    basic=(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos=(ROOT/'Tools/Disasm/Research/Runtime/Original/config/roms/trdos504t.rom').read_bytes()
    assert sha256(dos).hexdigest()=='e21d37271d087eab5ef8f88d8f3a58c8c19da1fa857b9790eaa974b231db9e13'
    boot=boot_memory(basic,17);action=flat_action()
    memory=BasicLoadMemory();memory.roms=(basic,basic);memory.out7ffd(0x10)
    put(memory,0x4000,boot[0x4000:0x8000])
    put(memory,0x8000,action[0x8000:0xC000])
    paging=[]
    class Ports(FileReadPorts):
        def write_port(self,registers,port,value,offset=0):
            if port&0x8002==0:
                paging.append((registers[PC],port,value));memory.out7ffd(value)
            else:super().write_port(registers,port,value,offset)
    cpu=Simulator(memory,{'PC':0x420C,'SP':0xBFFE,'IY':0x5C3A},config={'fast_ldir':False})
    ports=Ports(0);cpu.set_tracer(ports)
    def set_rom(image):memory.memory[0]=image
    original=memory[0x8D4F]
    run_with_rom(cpu,basic,dos,set_rom,0x422F)
    assert memory.o7ffd==0x1E and bytes(memory[0xC000:0xC000+len(packed)])==packed
    before_page=memory.o7ffd
    run_with_rom(cpu,basic,dos,set_rom,0x4232)
    assert memory.o7ffd==0x1E and cpu.registers[SP]==0xBFFE
    assert bytes(memory.banks[6][:len(expected)])==expected
    assert memory[0x8D4F]==original
    return dict(start=0x420C,stop=0x4232,page_before_unpack=before_page,page_after_unpack=memory.o7ffd,
        paging_outs=paging,disk_reads=len(ports.attempts),PANEL_bank6_matches_independent_decoder=True,
        direction_opcode_before=original,direction_opcode_after=memory[0x8D4F],
        DOS_ROM_sha256=sha256(dos).hexdigest(),BASIC_ROM_sha256=sha256(basic).hexdigest(),
        original_DOS_and_unpacker_executed=True,FDC_modelled=True,IRQ_delivered=False,
        whole_flight_initialization_executed=False,native_execution=False)


def main():
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    def payload(slot):
        row=entries[slot]
        return disk[row['offset']:row['offset']+row['length']]
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    flow=json.loads(flow_bytes)
    checked=0;calls=[];prefix=[];page_selection=[];page_selector=[]
    for region in flow:
        if region['name'] not in {'ActionBoot','Action','Controls','ThreeD','Voxel'}:continue
        for row in region['instructions']:
            raw=bytes.fromhex(row['hex'])
            assert payload(row['slot'])[row['offset']:row['offset']+len(raw)]==raw
            checked+=1
            if row['operation']=='CALL #AB23':calls.append((region['name'],row['address']))
            if region['name']=='ActionBoot' and 0x422C<=row['address']<=0x422F:
                prefix.append(row['operation'])
            if region['name']=='ActionBoot' and 0x420C<=row['address']<0x4211:
                page_selection.append(row['operation'])
            if region['name']=='Action' and 0xAB1B<=row['address']<0xAB23:
                page_selector.append(row['operation'])
    assert set(calls)=={('ActionBoot',0x422F),('Controls',0xDB20),('Controls',0x5E2E)}
    assert prefix==['POP HL','LD D,H','LD E,L','CALL #AB23']
    assert page_selection==['LD A,#1E','CALL #AB1B']
    assert page_selector==['PUSH BC','LD BC,#7FFD','OUT (C),A','POP BC','RET']
    raw=payload(25)
    assert raw[:2]==b'HR'
    size=int.from_bytes(raw[2:4],'little');packed=int.from_bytes(raw[4:6],'little')
    assert (size,packed)==(6912,len(raw))
    expected=decode(raw)['data']
    banked_boot_panel=check_banked_boot_panel(expected,raw)
    base=max(0xC000,0xC000+size-packed)
    flat=flat_action();assert bytes(flat[0x8000:])==payload(17)[0x2000:]
    profiles=[]
    for upper_bank in range(8):
        banks=[bytearray([0xA0+bank]*0x4000) for bank in range(8)]
        banks[5][:]=bytes(flat[0x4000:0x8000]);banks[2][:]=bytes(flat[0x8000:0xC000])
        memory=RecordedBanks(banks=banks,out7ffd=0x10|upper_bank)
        for offset,value in enumerate(raw):memory[0xC000+offset]=value
        memory[0xBFFE]=0xFF;memory[0xBFFF]=0x3F
        wanted=[bytearray(bank) for bank in memory.banks]
        wanted[upper_bank][base+1-0xC000:base+packed-0xC000]=raw[1:]
        wanted[upper_bank][:size]=expected
        simulator=Simulator(memory,{'PC':0xAB23,'HL':0xC000,'DE':0xC000,'SP':0xBFFE},
                            config={'fast_ldir':False})
        direction_before=memory[0x8D4F];direction_writes=[]
        pointer_sites={pc:[] for pc in (0xAB5F,0xABE0,0xAC0B,0xAC0D,0xAC32)}
        memory.writes=[];memory.recording=True
        for steps in range(600000):
            if simulator.registers[PC]==0x3FFF:break
            pc=simulator.registers[PC];before=len(memory.writes)
            simulator.opcodes[memory[pc]]()
            if pc in pointer_sites:
                own_writes=memory.writes[before:]
                assert len(own_writes)==1
                pointer_sites[pc].extend(own_writes)
            for bank,offset,value in memory.writes[before:]:
                if bank==2 and offset==0x0D4F:
                    direction_writes.append(dict(PC=pc,value=value,step=steps+1))
        else:raise AssertionError('Не завершилась распаковка PANEL')
        memory.recording=False
        assert simulator.registers[SP]==0xC000 and memory.o7ffd==0x10|upper_bank
        # Проверка всех записей, включая запись прежнего значения и верхний псевдоним банка 2.
        classes={0x2112+64*index for index in range(26)}
        assert not any(bank==2 and offset in classes for bank,offset,value in memory.writes)
        # Проверка ModelOffset всех 27 записей и глобального ModelByteOffset, включая верхние псевдонимы.
        models={0x2106+64*index for index in range(27)}|{0x1B8E}
        assert not any(bank==2 and offset in models for bank,offset,value in memory.writes)
        for events in pointer_sites.values():
            assert all(bank==upper_bank and 0<=offset<size for bank,offset,value in events)
        # Проверка фиксированного счётчика #688B и его верхнего псевдонима #E88B при банке 5.
        assert not any(bank==5 and offset==0x288B for bank,offset,value in memory.writes)
        for bank,offset,value in memory.writes:
            assert (bank==upper_bank and offset<size) or (bank==2 and 0x3FF4<=offset<0x3FFE)
        # Сверка всей физической RAM, кроме остаточных временных слов CPU-стека.
        for bank in range(8):
            for offset,(actual,value) in enumerate(zip(memory.banks[bank],wanted[bank])):
                assert actual==value or bank==2 and 0x3FF4<=offset<0x3FFE,(bank,offset)
        counts=Counter(bank for bank,offset,value in memory.writes)
        if upper_bank==2:
            assert direction_writes and memory[0x8D4F]==expected[0x0D4F]
        else:
            assert not direction_writes and memory[0x8D4F]==direction_before
        profiles.append(dict(upper_bank=upper_bank,paging=memory.o7ffd,instructions=steps,
            writes_by_physical_bank=dict(counts),ClassCode_writes=0,wide_vector_count_writes=0,
            ModelOffset_and_ModelByteOffset_writes=0,
            pointer_store_sites=[dict(PC=pc,executed_stores=len(events),
                physical_banks=sorted({bank for bank,offset,value in events}),
                minimum_bank_offset=min((offset for bank,offset,value in events),default=None),
                maximum_bank_offset=max((offset for bank,offset,value in events),default=None))
                for pc,events in sorted(pointer_sites.items())],
            direction_opcode_before=direction_before,direction_opcode_after=memory[0x8D4F],
            direction_opcode_writes=direction_writes,
            full_eight_bank_RAM_compared=True))
    # Проверка наблюдателя записью прежнего значения через верхний псевдоним ClassCode.
    memory.out7ffd(0x12);memory.writes=[];memory.recording=True
    original=memory[0xE112];memory[0xE112]=original
    memory.recording=False
    assert memory.writes==[(2,0x2112,original)]
    # Проверка того же физического байта 8D4F через верхний алиас CD4F, включая запись прежнего значения.
    memory.writes=[];memory.recording=True
    original=memory[0xCD4F];memory[0xCD4F]=original
    memory.recording=False
    assert memory.writes==[(2,0x0D4F,original)]
    # Проверка наблюдателя записью прежнего счётчика через верхнее окно банка 5.
    memory.out7ffd(0x15);memory.writes=[];memory.recording=True
    original=memory[0xE88B];memory[0xE88B]=original
    memory.recording=False
    assert memory.writes==[(5,0x288B,original)]
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],instructions_physically_checked=checked,
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        registered_direct_callers=[dict(region=name,pc=pc) for name,pc in calls],
        PANEL_sha256=sha256(raw).hexdigest(),decoded_sha256=sha256(expected).hexdigest(),
        unpacked_size=size,packed_size=packed,source=0xC000,destination=0xC000,
        relocated_source=base,output_end_exclusive=0xDB00,profiles=profiles,
        original_PANEL_and_successful_load_assumed=True,DOS_loader_executed=True,
        isolated_eight_mapping_profiles_execute_DOS=False,
        all_eight_upper_bank_mappings_checked=True,IRQ_executed=False,
        same_value_ClassCode_write_via_upper_bank2_alias_detected=True,
        direction_opcode_fixed_address=0x8D4F,direction_opcode_upper_alias=0xCD4F,
        direction_opcode_physical_bank=2,
        same_value_direction_opcode_write_via_upper_alias_detected=True,
        actual_game_upper_bank2_PANEL_load_proved=False,
        original_boot_page_selection=dict(start=0x420C,stop=0x4211,page=0x1E,bank=6,
            selector=0xAB1B,original_bytes_verified=True,paging_unlocked_required=True,
            source_sequence_static_check=True),
        banked_boot_PANEL=banked_boot_panel,
        wide_vector_count_fixed_address=0x688B,wide_vector_count_upper_alias=0xE88B,
        wide_vector_count_physical_bank=5,wide_vector_count_bank_offset=0x288B,
        same_value_count_write_via_upper_bank5_alias_detected=True,
        CPU_registers_not_independently_compared=True,write_multiplicity_not_independently_compared=True,
        legacy_and_temporary_module_callers_not_covered=True,global_ClassCode_invariant_proved=False,
        global_wide_vector_count_invariant_proved=False,
        assembly_executed=False,native_execution=False)
    (reports/'ActionPanelUnpackDomainVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('PANEL: 8 отображений банков, полная RAM сверена, записей ClassCode и счётчика широких векторов нет.')


if __name__=='__main__':main()
