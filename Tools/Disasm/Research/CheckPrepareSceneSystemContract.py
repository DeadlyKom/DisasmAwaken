"""Полный контракт подготовки двух страниц сцены, три селектора и независимый образ копий.

Документация: ../../../Docs/Scene1PixelPairs.md#системный-контракт-подготовки-страниц
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckArchiveMenuHandoff import HandoffMemory,HandoffPorts
from CheckArchiveEngineSource import compare_source,DISK_OFFSET,PHYSICAL_SIZE
from CheckAwakenBasicRun import model_rom_context
from CheckControlsLegacySectorRead import run_with_rom
from CheckMusic import Simulator,get_registers
from CheckStationFlightCycle import put
from skoolkit.simutils import PC,SP,R,I,IM,IFF,H,L,D,E,B,C,A,F

ROOT = Path(__file__).resolve().parents[3]


class ObservedMemory(HandoffMemory):
    recording = False

    def __getitem__(self,address):
        value = super().__getitem__(address)
        if self.recording and isinstance(address,int):
            canonical = address-0x8000 if address>=0xC000 and self.memory[3] is self.banks[5] else address
            if canonical in (0x4A51,0x4A52):
                self.source_rows_reads.append((self.cpu.registers[PC],address,value))
        return value


def check():
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entry = next(e for e in manifest['entries'] if e['slot']==30)
    scene = disk[entry['offset']:entry['offset']+entry['length']]
    assert len(scene)==92*203
    engine = disk[DISK_OFFSET:DISK_OFFSET+PHYSICAL_SIZE]
    assert compare_source(engine)==(1325,653)
    rom_path = ROOT/'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'
    basic,dos,_ = model_rom_context(rom_path)
    assert dos[0x3D2F:0x3D31]==bytes.fromhex('00C9')
    assert dos[0x2A53:0x2A56]==bytes.fromhex('ED79C9')
    profiles = []
    flag_cases = 0
    final_LDIR_pcs = set()
    for mode in range(3):
        for source_rows,seed in ((203,0),(0,127),(0xFFFF,128),(0x1234,255)):
            memory = ObservedMemory(mode)
            cpu = Simulator(memory,config={'fast_ldir':False,'fast_djnz':False})
            memory.cpu = cpu
            cpu.set_tracer(HandoffPorts(memory))
            put(memory,0x4000,engine)
            put(memory,0x4FB6,memory[0x5018+2*mode:0x501A+2*mode])
            put(memory,0x7700,scene)
            marker = bytes(range(0x91,0x9D))
            put(memory,0xBFF4,marker)
            put(memory,0x4A51,source_rows.to_bytes(2,'little'))
            put(memory,0x5BFC,bytes.fromhex('FF3F'))
            before13 = bytes([0xA6])*16384
            before14 = bytes((i*17+53)&255 for i in range(16384))
            memory.banks[13][:] = before13
            memory.banks[14][:] = before14
            r = cpu.registers
            r[:] = get_registers(dict(PC=0x492D,SP=0x5BFC,HL=0x1357,DE=0x2468,BC=0x369C,
                AF=0x5A7D,IX=0x68AC,IY=0x79BD,**{'^HL':0x1234,'^DE':0x2345,'^BC':0x3456,'^AF':0x4567}),None,False)
            r[R],r[I],r[IM],r[IFF] = seed,(seed+37)&255,seed%3,seed&1
            initial = r.copy()
            memory.source_rows_reads = []
            original_run = cpu.run
            m1,bottom = 0,r[SP]
            last_state = None
            def step():
                nonlocal m1,bottom,last_state
                opcode = memory[r[PC]]
                if (opcode==0xED and memory[r[PC]+1]==0xB0 and r[B]*256+r[C]==1
                        and r[H]*256+r[L]==0xC04F):
                    last_state = r.copy()
                assert opcode!=0x76 and not (opcode==0xED and memory[r[PC]+1] in (0x4F,0x5F))
                increment = 2 if opcode in (0xCB,0xDD,0xED,0xFD) else 1
                old = r[R]
                memory.recording = True
                try:
                    result = original_run()
                finally:
                    memory.recording = False
                assert r[R]==(old&128)|((old+increment)&127)
                m1 += increment
                bottom = min(bottom,r[SP])
                return result
            cpu.run = step
            memory.memory[0] = basic
            def select_rom(image):
                memory.memory[0] = image
            run_with_rom(cpu,basic,dos,select_rom,0x3FFF,step_limit=30000)
            assert m1==37568+2*(21,18,29)[mode],(mode,m1)
            assert r[SP]==0x5BFE
            assert all(r[i]==initial[i] for i in (*range(8,12),I,IM,IFF,*range(16,24)))
            assert (r[H]*256+r[L],r[D]*256+r[E],r[B]*256+r[C])==(0xC050,0xC9AC,0)
            assert r[A]==(0x5E,0x1E,0xF1)[mode]
            last = before14[79]
            pair_sum = (r[A]+last)&255
            expected_f = (pair_sum&8)|((pair_sum&2)<<4)|(mode==2)
            assert r[F]==expected_f,(mode,r[F],expected_f)
            assert r[R]==(initial[R]&128)|((initial[R]+m1)&127)
            wanted13 = bytearray(before13)
            wanted13[:178*92] = scene[:178*92]
            wanted14 = bytearray(before14)
            wanted14[0x54:0x9AC] = scene[178*92:]+marker+before14[:80]
            assert bytes(memory.banks[13])==bytes(wanted13)
            assert bytes(memory.banks[14])==bytes(wanted14)
            assert not memory.source_rows_reads
            assert bytes(memory[0x4A51:0x4A53])==source_rows.to_bytes(2,'little')
            assert bytes(memory[0x4A44:0x4A46])==(60).to_bytes(2,'little')
            assert bytes(memory[0x4A57:0x4A59])==(0x771D).to_bytes(2,'little')
            profiles.append(dict(mode=('Pentagon','Scorpion','ATM-2')[mode],SourceRows=source_rows,
                entry_R=seed,M1=m1,AF=r[A]*256+r[F],stack_bytes_below_entry=initial[SP]-bottom))
            if source_rows==203:
                assert last_state is not None and last_state[D]*256+last_state[E]==0xC9AB
                final_LDIR_pcs.add(last_state[PC])
                final_registers = r.copy()
                old_source,old_destination = memory[0xC04F],memory[0xC9AB]
                for value in range(256):
                    memory[0xC04F] = value
                    r[:] = last_state
                    original_run()
                    q = (last_state[A]+value)&255
                    flags = (q&8)|((q&2)<<4)|(mode==2)
                    assert r[F]==flags and r[A]==last_state[A]
                    assert (r[H]*256+r[L],r[D]*256+r[E],r[B]*256+r[C])==(0xC050,0xC9AC,0)
                    assert r[PC]==last_state[PC]+2 and r[SP]==last_state[SP]
                    assert r[R]==(last_state[R]&128)|((last_state[R]+2)&127)
                    assert memory[0xC9AB]==value
                    flag_cases += 1
                memory[0xC04F],memory[0xC9AB] = old_source,old_destination
                r[:] = final_registers
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],original_engine_instructions_checked=1325,
        source_sha256=sha256((ROOT/'Source/ArchiveEngine/PrepareScenePages.asm').read_bytes()).hexdigest(),
        paging_model_sha256=sha256((Path(__file__).parent/'CheckArchiveMenuHandoff.py').read_bytes()).hexdigest(),
        simulator_sha256=sha256((Path(__file__).parent/'vendor/skoolkit-10.1/skoolkit/simulator.py').read_bytes()).hexdigest(),
        ROM_runner_sha256=sha256((Path(__file__).parent/'CheckControlsLegacySectorRead.py').read_bytes()).hexdigest(),
        ROM_sha256=sha256(dos).hexdigest(),profiles=profiles,
        full_two_physical_pages_independently_compared=True,each_instruction_R_checked=True,
        IX_IY_alternates_I_IM_IFF_preserved=True,normal_return_SP_plus_two=True,
        SourceRows_reads=0,SourceRows_preserved_in_all_profiles=True,
        final_LDIR_AF_byte_cases=flag_cases,final_LDIR_PCs=sorted(final_LDIR_pcs),
        isolated_replays_only_final_LDIR_without_RET=True,
        own_M1_including_LDIR_iterations=37568,
        source_file_and_banks_stack_registers_and_tail_are_fixture=True,
        full_disk_loading_IRQ_native_execution_and_global_SourceRows_role_not_proved=True,
        CPU_execution=True,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result = check()
    (ROOT/'Tools/Disasm/Reports/PrepareSceneSystemContractVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))
