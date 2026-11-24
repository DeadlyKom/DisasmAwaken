"""Чтения ActionFlags как графических байтов из условной клавиатурной границы ENGINE.

Документация: ../../../Docs/ArchiveEngineAnimation.md#actionflags-в-рисователе
"""
from hashlib import sha256
import json
from pathlib import Path
from CheckArchiveEngineSource import ROOT,ARCHIVE,compare_source,decoder
from CheckBankStripArchiveConsumer import ArchivePorts,ExtendedMemory
from InspectArchiveFighterUnknownFields import check_preserved_index_boundaries
from CheckMusic import Simulator,get_registers,PC,SP


def inspect():
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    raw=(ARCHIVE/'46_ENGINE.C.sectors.bin').read_bytes()
    assert raw==disk[0x8B100:0x8C200]
    instructions=[];assert compare_source(raw,instructions_out=instructions)==(1325,653)
    flat=[0]*65536;flat[0x4000:0x5100]=raw;disassembler=decoder(flat);owners={}
    for pc,op in instructions:
        decoded,*_=disassembler.disassemble(pc,pc+1,'h')
        for address in range(pc,pc+len(decoded.bytes)):owners[address]=pc
    rom_path=ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom'
    rom=rom_path.read_bytes()
    assert sha256(rom).hexdigest()=='8d93c3342321e9d1e51d60afcd7d15f6a7afd978c231b43435a7c0757c60b9a3'
    fields={0x485F,0x48B2};result=None
    class Memory(ExtendedMemory):
        watching=False
        def physical(self,address):
            if 0x4000<=address<0x8000:return address
            if address>=0xC000 and self.memory[3] is self.banks[5]:return address-0x8000
            return None
        def __getitem__(self,address):
            value=super().__getitem__(address)
            if self.watching and isinstance(address,int) and self.physical(address) in fields:
                self.reads.append(dict(PC=self.cpu.registers[PC],address=address,
                    fixed_address=self.physical(address),value=value,A_before=self.cpu.registers[0]))
            return value
        def __setitem__(self,address,value):
            if address<0x4000:return
            if self.watching:
                fixed=self.physical(address)
                if fixed in owners and value!=super().__getitem__(address) and self.first_change is None:
                    self.first_change=dict(writer_PC=self.cpu.registers[PC],address=address,
                        fixed_address=fixed,instruction_PC=owners[fixed],old=super().__getitem__(address),new=value)
            super().__setitem__(address,value)
    class Captured(Exception):pass
    def observe(snapshot,transition):
        nonlocal result
        assert (transition['record'],transition['source_action'],transition['target_action'],transition['preserved_index'])==(0x4842,3,0x1C,16)
        memory=Memory();memory.roms=(bytearray(rom),bytearray(rom))
        for bank,origin in ((5,0x4000),(2,0x8000),(0,0xC000)):
            memory.banks[bank][:]=bytes(snapshot[origin:origin+0x4000])
        memory.banks[5][0x110E]=0
        for entry in manifest['entries']:
            if entry['slot'] in range(40,44):
                data=disk[entry['offset']:entry['offset']+entry['allocated_length']]
                memory.banks[8+entry['slot']-40][:len(data)]=data
        memory.banks[5][0x0FB6:0x0FB8]=(0x4FB8).to_bytes(2,'little')
        memory.banks[2][0x3FFE:0x4000]=bytes((255,63));memory.out7ffd(0x18)
        cpu=Simulator(memory);memory.cpu=cpu;ports=ArchivePorts(memory);cpu.set_tracer(ports)
        cpu.registers[:]=get_registers(dict(PC=0x46C4,SP=0xBFFE),None,False)
        for _ in range(10000):
            if cpu.registers[PC]==0x3FFF:break
            cpu.run()
        else:raise AssertionError('Не построена таблица зеркалирования')
        assert bytes(memory[0x7600:0x7700])==bytes(int(f'{v:08b}'[::-1],2) for v in range(256))
        memory.reads=[];memory.first_change=None
        # Положительный контроль физического чтения и отрицательный контроль другого банка.
        for address in sorted(fields):
            for page,source,wanted in ((0x18,address,1),(0x1D,address+0x8000,1),(0x18,address+0x8000,0)):
                memory.out7ffd(page);cpu.registers[:]=get_registers(dict(PC=0x4791,HL=source),None,False)
                before=len(memory.reads);memory.watching=True
                try:cpu.run()
                finally:memory.watching=False
                assert len(memory.reads)-before==wanted
        memory.reads=[];memory.out7ffd(0x18)
        cpu.registers[:]=get_registers(dict(PC=0x4753,SP=0xBFFE,IX=transition['record']),None,False)
        pixel_state=None
        for steps in range(1000000):
            if cpu.registers[PC]==0x3FFF:break
            pc=cpu.registers[PC]
            if pc==0x47E0 and ((cpu.registers[6]<<8)|cpu.registers[7])==0x48B2 and pixel_state is None:
                pixel_state=dict(registers=list(cpu.registers),banks=[bytes(b) for b in memory.banks],page=memory.o7ffd)
            if pc in (0x479E,0x47E2):
                high,low=(6,7) if pc==0x479E else (4,5)
                destination=(cpu.registers[high]<<8)|cpu.registers[low]
                for event in memory.reads:
                    if 'next_pixel_store_attempt' not in event:
                        event['next_pixel_store_attempt']=dict(PC=pc,address=destination,
                            value=cpu.registers[0],upper_bank=memory.o7ffd&7,ROM_write_ignored=destination<0x4000)
            before=len(memory.reads)
            memory.watching=True
            try:cpu.run()
            finally:memory.watching=False
            for event in memory.reads[before:]:event['A_after_instruction']=cpu.registers[0]
            if memory.first_change is not None:break
        else:raise AssertionError('Предел инструкций рисователя')
        assert memory.first_change is not None
        assert all(e['PC'] in (0x4794,0x4799,0x47DE,0x47E0) for e in memory.reads)
        assert {e['fixed_address'] for e in memory.reads}==fields
        for event in memory.reads:
            assert event['PC'] in (0x47DE,0x47E0)
            expected=(event['A_before']&event['value']) if event['PC']==0x47DE else (event['A_before']|event['value'])
            assert event['A_after_instruction']==expected and 'next_pixel_store_attempt' in event
        assert bytes(memory.roms[0])==bytes(memory.roms[1])==rom
        assert pixel_state is not None and pixel_state['registers'][0]==0
        assert [dict(instructions)[pc] for pc in (0x47E0,0x47E1,0x47E2)]==['OR(HL)','INCHL','LD(DE),A']
        bit_replays=[]
        # Проверка влияния каждого разряда в достигнутой точке OR, только три команды до пикселя.
        for bit in range(8):
            probe=Memory();probe.roms=(bytearray(rom),bytearray(rom))
            for bank,data in enumerate(pixel_state['banks']):probe.banks[bank][:]=data
            probe.out7ffd(pixel_state['page']);probe[0x48B2]=1<<bit
            replay=Simulator(probe);probe.cpu=replay;replay.registers[:]=pixel_state['registers']
            probe.reads=[];probe.first_change=None;probe.watching=True
            try:
                for _ in range(3):replay.run()
            finally:probe.watching=False
            destination=(replay.registers[4]<<8)|replay.registers[5]
            assert replay.registers[PC]==0x47E3 and probe[destination]==1<<bit
            assert len(probe.reads)==1 and probe.reads[0]['fixed_address']==0x48B2
            bit_replays.append(dict(bit=bit,source_value=1<<bit,destination=destination,
                pixel_value=probe[destination],instructions=3))
        result=dict(transition=transition,executed_steps=steps+1,ActionFlags_reads=memory.reads,
            first_instruction_change=memory.first_change,stop_PC=cpu.registers[PC],stop_SP=cpu.registers[SP],
            changed_instruction_executed=False,initial_510E_zero_is_fixture=True,
            mirror_table_prepared_by_original_code=True,physical_alias_observer_controls_passed=True,
            second_fighter_single_bit_pixel_replays=bit_replays,
            replay_only_three_instructions_from_reached_state=True,independent_flag_meanings_proved=False)
        raise Captured
    try:check_preserved_index_boundaries(keyboard_ports=True,boundary_observer=observe)
    except Captured:pass
    assert result is not None
    return dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        boundary_source_sha256=sha256((Path(__file__).parent/'InspectArchiveFighterUnknownFields.py').read_bytes()).hexdigest(),
        BASIC_ROM_sha256=sha256(rom).hexdigest(),result=result,CPU_executed=True,
        full_archive_boot_or_Awaken_execution=False,normal_geometry_or_unused_flag_bits_proved=False,
        IRQ_executed=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    r=inspect()
    (ROOT/'Tools/Disasm/Reports/ArchiveActionFlagsRasterVerification.json').write_text(
        json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=r['passed'],reads=len(r['result']['ActionFlags_reads']),steps=r['result']['executed_steps'])))
