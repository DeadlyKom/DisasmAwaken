"""R и системные регистры полного DrawFighter на исходных изображениях BD.

Документация: ../../../Docs/ArchiveEngineAnimation.md#системные-регистры-полного-рисователя
"""
from collections import Counter
import argparse
from hashlib import sha256
import json
from pathlib import Path

import CheckFighterArchiveConsumer as model
from CheckArchiveEngineSource import compare_source, DISK_OFFSET, PHYSICAL_SIZE
from CheckArchiveMenuHandoff import HandoffMemory, HandoffPorts
from CheckControlsLegacySectorRead import run_with_rom
from skoolkit.simutils import PC, SP, R, I, IM, IFF, IXh, IXl, IYh, IYl

ROOT = Path(__file__).resolve().parents[3]


def check(mode=0):
    assert mode in (0,1,2)
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries = {e['slot']:e for e in manifest['entries']}
    engine = disk[DISK_OFFSET:DISK_OFFSET+PHYSICAL_SIZE]
    assert disk[46*16]==0
    assert compare_source(engine)==(1325,653)
    banks = [disk[entries[i]['offset']:entries[i]['offset']+entries[i]['length']] for i in range(40,44)]
    bar = disk[entries[39]['offset']:entries[39]['offset']+entries[39]['length']]
    _,_,sprites,_ = model.decode(bar,banks)
    assert len(sprites)==56
    memory = model.ExtendedMemory() if mode==0 else HandoffMemory(mode)
    model.put(memory,0x4000,engine)
    model.put(memory,0x4FB6,memory[0x5018+2*mode:0x501A+2*mode])
    for i in range(4):
        entry = entries[40+i]
        raw = disk[entry['offset']:entry['offset']+entry['allocated_length']]
        memory.banks[8+i][:len(raw)] = raw
    cpu = model.Simulator(memory,config={'fast_ldir':False,'fast_djnz':False})
    memory.cpu = cpu
    cpu.set_tracer(model.ArchivePorts(memory) if mode==0 else HandoffPorts(memory))
    original_start,original_run = model.start_call,cpu.run
    original_advance = model.run_to
    rom_metadata = None
    if mode==2:
        rom_path = ROOT/'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'
        basic,dos,_ = model.model_rom_context(rom_path)
        assert dos[0x3D2F:0x3D31]==bytes.fromhex('00C9')
        assert dos[0x2A53:0x2A56]==bytes.fromhex('ED79C9')
        rom_metadata = dict(path=rom_path.relative_to(ROOT).as_posix(),
            BASIC_sha256=sha256(basic).hexdigest(),TRDOS_sha256=sha256(dos).hexdigest())
        def advance(current,target,observer=None):
            assert observer is None
            memory.memory[0] = basic
            def select_rom(image):
                memory.memory[0] = image
            return run_with_rom(current,basic,dos,select_rom,target,step_limit=300000)
        model.run_to = advance
    active = False
    initial = None
    m1 = bottom = side = 0
    width = height = 0
    cases = []
    rom_steps = Counter()

    def start(current,address,**kwargs):
        nonlocal active,initial,m1,bottom,side,width,height
        original_start(current,address,**kwargs)
        if address!=0x4753:
            return
        r = current.registers
        n = len(cases)
        r[R],r[I],r[IM],r[IFF] = (73*n)&255,(17*n+37)&255,n%3,n&1
        r[IYh],r[IYl] = (31*n+19)&255,(47*n+23)&255
        for index in range(16,24):
            r[index] = (index*29+n*53)&255
        record = r[IXh]*256+r[IXl]
        side = memory[record]
        width,height = memory[record+0x11],memory[record+0x12]
        initial,m1,bottom,active = r.copy(),0,r[SP],True

    def run(*args,**kwargs):
        nonlocal active,m1,bottom
        if not active:
            return original_run(*args,**kwargs)
        assert not args and not kwargs
        r = cpu.registers
        pc,old = r[PC],r[R]
        if pc<0x4000:
            rom_steps[pc] += 1
        opcode = memory[pc]
        assert opcode!=0x76 and not (opcode==0xED and memory[(pc+1)&65535] in (0x4F,0x5F))
        increment = 2 if opcode in (0xCB,0xDD,0xED,0xFD) else 1
        result = original_run()
        m1 += increment
        bottom = min(bottom,r[SP])
        assert r[R]==(old&128)|((old+increment)&127)
        if r[PC]==model.RETURN_SENTINEL:
            assert r[SP]==initial[SP]+2
            assert all(r[i]==initial[i] for i in (IXh,IXl,IYh,IYl,I,IM,IFF))
            if side==0:
                assert r[18:24]==initial[18:24]
            assert r[R]==(initial[R]&128)|((initial[R]+m1)&127)
            difference = (0,-3,8)[mode]
            expected_m1 = 65+difference+height*(17+8*width) if side==0 else 68+difference+height*(13+16*width)
            assert m1==expected_m1,(side,width,height,m1,expected_m1)
            cases.append(dict(side=side,entry_R=initial[R],M1=m1,stack_bytes_below_entry=initial[SP]-bottom))
            active = False
        return result

    model.start_call,cpu.run = start,run
    try:
        count = model.check_masks(cpu,banks,sprites)
    finally:
        model.start_call,cpu.run = original_start,original_run
        model.run_to = original_advance
    assert not active and count==len(cases)==336
    assert {r['entry_R'] for r in cases}==set(range(256))
    assert Counter(r['side'] for r in cases)==Counter({0:112,1:112,0x80:112})
    assert rom_steps==(Counter({pc:336 for pc in (0x3D2F,0x3D30,0x2A53,0x2A55)}) if mode==2 else Counter())
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        parent_model_sha256=sha256(Path(model.__file__).read_bytes()).hexdigest(),
        source_sha256={f'Source/ArchiveEngine/{name}.asm':sha256((ROOT/f'Source/ArchiveEngine/{name}.asm').read_bytes()).hexdigest()
            for name in ('DrawFighter','SelectSpritePage','SelectPage',('SelectPentagonPage','SelectScorpionPage','SelectAtmPage')[mode])},
        memory_model_sha256=sha256((Path(__file__).parent/'CheckBankStripArchiveConsumer.py').read_bytes()).hexdigest(),
        simulator_sha256=sha256((Path(__file__).parent/'vendor/skoolkit-10.1/skoolkit/simulator.py').read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],original_engine_instructions_checked=1325,
        typed_engine_bytes_checked=653,original_sprites=56,cases=count,
        both_fighter_records=True,side_counts=dict(Counter(r['side'] for r in cases)),
        all_256_initial_R_values=True,every_instruction_R_checked=True,
        IX_IY_I_IM_IFF_preserved=True,normal_return_SP_plus_two=True,
        direct_alternate_HL_DE_BC_preserved=True,
        M1_formula_direct=f'{(65,62,73)[mode]} + height * (17 + 8 * width)',
        M1_formula_mirrored=f'{(68,65,76)[mode]} + height * (13 + 16 * width)',
        M1_range=[min(r['M1'] for r in cases),max(r['M1'] for r in cases)],
        stack_bytes_below_entry=sorted({r['stack_bytes_below_entry'] for r in cases}),
        independent_bitmap_and_fighter_record_oracle_reused=True,
        geometry_decoder_sha256=sha256((Path(__file__).parent/'FighterAssetData.py').read_bytes()).hexdigest(),
        paging_branch=('Pentagon','Scorpion','ATM-2')[mode],BD_sectors_injected_without_TRDOS=True,
        paging_model_sha256=sha256((Path(__file__).parent/'CheckArchiveMenuHandoff.py').read_bytes()).hexdigest(),
        ROM=rom_metadata,
        executed_ROM_instruction_counts=[dict(PC=pc,count=n) for pc,n in sorted(rom_steps.items())],
        input_geometry_records_registers_and_scene_prepared=True,
        IRQ_and_full_archive_boot_not_executed=True,physical_hardware_routing_verified=False,
        CPU_execution=True,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',choices=('pentagon','scorpion','atm'),default='pentagon')
    args = parser.parse_args()
    mode = ('pentagon','scorpion','atm').index(args.mode)
    result = check(mode)
    suffix = ('','Scorpion','Atm')[mode]
    (ROOT/f'Tools/Disasm/Reports/DrawFighterSystemContract{suffix}Verification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))
