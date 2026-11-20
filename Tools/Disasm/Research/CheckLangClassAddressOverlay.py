"""Один адрес в станционном контексте LANG и в заново загруженном ACTION.

Документация: ../../../Docs/ControlsObjectProjection.md#lang-и-разные-владельцы-адреса-a112
"""
from hashlib import sha256
import json

from CheckIntro import ROOT
from CheckStationFlightCycle import DISK, ENTRIES, payload
from ProbeShipPreviewCallbacks import make_context
from CheckRowHighlight import SliceableMemory
from CheckScreenUpdate import PortTrace, put
from CheckMusic import PC, SP, Simulator, get_registers
from PackedResourceCodec import decode


class TargetMemory(SliceableMemory):
    watching=False

    def __getitem__(self,address):
        value=super().__getitem__(address)
        if self.watching and address==0xA112:self.reads.append((self.cpu.registers[PC],value))
        return value

    def __setitem__(self,address,value):
        if self.watching and address==0xA112:self.writes.append((self.cpu.registers[PC],value))
        super().__setitem__(address,value)


def main():
    reports=ROOT/'Tools/Disasm/Reports'
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(DISK).hexdigest()==manifest['sha256']
    for slot in (4,5,17,25):
        data=payload(slot);entry=ENTRIES[slot]
        assert data==DISK[entry['offset']:entry['offset']+len(data)]
    source_map=json.loads((reports/'SourceMap.json').read_bytes())
    station_owner=next(row for row in source_map if row['slot']==4
                       and row['offset']<=0x4112<row['offset']+row['length'])
    action_owner=next(row for row in source_map if row['slot']==17
                      and row['offset']<=0x4112<row['offset']+row['length'])
    assert station_owner['path']=='Source/Station/Data/WindowFillChain.asm'
    assert station_owner['origin']+16==0xA112
    assert action_owner['path']=='Source/Action/Data/ObjectRecords.asm'
    station=payload(4);action=payload(17);lang=payload(5);panel=payload(25)
    assert len(action)==0xA000 and int.from_bytes(DISK[17*16+9:17*16+11],'little')==0x6000
    original_script=lang[0xA8F:]
    original_script=original_script[:original_script.index(0)+1]
    assert b'g1121' not in original_script
    assert station[0x4112:0x4114]==bytes.fromhex('B4A0') and action[0x4112]==0
    _,_,banks=make_context()
    banks=[bytearray(bank) for bank in banks];banks[6][:len(lang)]=lang
    memory=TargetMemory(banks=banks,out7ffd=0x16)
    cpu=Simulator(memory);memory.cpu=cpu;cpu.set_tracer(PortTrace(cpu))
    number=(0xA112-0x9852)//2+1
    assert number==1121 and 0x9852+2*(number-1)==0xA112
    script=f'=g{number}:25\r'.encode('ascii')+b'\0'
    put(memory,0xCA8F,script);put(memory,0x7FFE,b'\xFF\x3F');memory[0x6306]=0x16
    assert memory[0xA112]==0xB4
    cpu.registers[:]=get_registers({'PC':0xC000,'SP':0x7FFE,'IY':0x5C3A},None,False)
    memory.reads=[];memory.writes=[];memory.watching=True
    for _ in range(25000):
        if cpu.registers[PC]==0x3FFF:break
        cpu.run()
    else:raise AssertionError('LANG не вернулся')
    memory.watching=False
    assert cpu.registers[SP]==0x8000 and memory.o7ffd==0x16
    assert len(memory.reads)==2 and all(value==0xB4 for _,value in memory.reads)
    assert len(memory.writes)==1 and memory.writes[0][1]==0x99
    assert bytes(memory[0xA112:0xA114])==bytes.fromhex('99A0')
    packed=int.from_bytes(panel[4:6],'little')
    raster=decode(panel[:packed],panel[packed:packed+2])['data']
    assert len(raster)==6912 and bytes(raster[:len(lang)])!=lang
    assert not 0x983B<=0xA112<0x983B+512
    assert not 0x9BBD<=0xA112<0x9BBD+512
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],
                model_script=script[:-1].decode('ascii'),substituted_script_in_RAM_only=True,
                script_target=0xA112,physical_bank=2,
                station_owner=dict(path=station_owner['path'],field='WindowFillChain.State.AfterGroup.Low',
                                   original_word=0xA0B4,after_assignment=0xA099),
                interpreter_target_reads=memory.reads,interpreter_target_writes=memory.writes,
                action_owner=dict(path=action_owner['path'],field='Record00.ClassCode',original_value=0),
                ACTION_full_load_replaces_target_with_zero=True,
                target_outside_saved_and_transferred_512_byte_context=True,
                PANEL_in_bank6_unpacked_bytes=6912,LANG_logical_bytes=len(lang),
                PANEL_overwrites_entire_LANG_address_interval=True,
                panel_unpacked_sha256=sha256(bytes(raster)).hexdigest(),
                overlay_load_checked_from_original_files=True,actual_departure_executed=False,
                radar_executed=False,original_script_contains_assignment_proved=False,
                original_market_script_contains_literal_g1121=False,
                natural_ClassCode_writer_proved=False,assembly_executed=False,native_execution=False)
    (reports/'LangClassAddressOverlayVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('LANG g1121 меняет AfterGroup станции, успешная загрузка ACTION заменяет этот адрес нулевым ClassCode.')


if __name__=='__main__':main()
