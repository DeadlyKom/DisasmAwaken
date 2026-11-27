"""Парное исполнение полного центрируемого элемента при изменении только Flags.bit3.

Документация: ../../../Docs/CenteredItem.md#парное-исполнение-при-изменении-бита-3
"""
from hashlib import sha256
import json
from pathlib import Path

import CheckCenteredItem as model
from skoolkit.simulator import Simulator
from skoolkit.simutils import PC, SP

ROOT = Path(__file__).resolve().parents[3]


def check(*, screen_edges=False):
    reports = ROOT/'Tools/Disasm/Reports'
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    entry = next(e for e in manifest['entries'] if e['slot']==4)
    source = disk[entry['offset']:entry['offset']+0xA000]
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    memory = [0]*65536
    memory[0x6000:] = source
    checked = 0
    for region in flow:
        if region['name'] not in ('Station','StationBoot'):
            continue
        for row in region['instructions']:
            raw = bytes.fromhex(row['hex'])
            assert source[row['offset']:row['offset']+len(raw)]==raw
            checked += 1
            if region['name']=='StationBoot' and 0x41B7<=row['address']<0x41E3:
                memory[row['address']:row['address']+len(raw)] = raw
    setup = Simulator(memory)
    setup.run(start=0x41B7,stop=0x41E3)
    initial = model.get_registers({'SP':0x7FFE,'HL':0,'DE':0x247A,'BC':0x36C9,
        'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
    cases,steps = 0,[]
    geometries = ((0,0,8,4),(16,12,16,12))
    if screen_edges:
        # Проверка допустимых крайних размеров и касания каждого края без выхода из договора регистрации.
        geometries = ((0,0,2,2),(30,0,2,2),(0,22,2,2),(30,22,2,2),
                      (0,0,32,24),(0,10,32,2),(15,0,2,24))
    texts = (b'A\rB\n',b'ONE TWO\rTHREE FOUR\n')
    for geometry in geometries:
        for text in texts:
            for flags in range(256):
                if flags&8:
                    continue
                prepared = memory.copy()
                prepared[0xF0FD:0xF103] = [*geometry,flags,0]
                prepared[0xE4AA:0xE4AA+len(text)+2] = [10,*text,10]
                prepared[0x8500:0x8600] = [0x80,0xFF]*128
                prepared[0x8600:0x8900] = [0x33]*768
                prepared[0x4000:0x6000] = [0x96]*0x2000
                prepared[0x7FFE:0x8000] = [0xFF,0x3F]
                left,right = Simulator(prepared.copy()),Simulator(prepared.copy())
                right.memory[0xF101] ^= 8
                for cpu in (left,right):
                    cpu.registers[:] = initial
                    cpu.registers[PC] = 0xC2DF
                count = 0
                while left.registers[PC]!=0x3FFF:
                    # Проверка одинакового пути до исполнения следующей пары команд.
                    assert left.registers[PC]==right.registers[PC],(geometry,flags,count)
                    assert count<150000,('instruction_limit',geometry,flags)
                    left.run()
                    right.run()
                    count += 1
                assert right.registers[PC]==0x3FFF
                assert left.registers==right.registers,(geometry,flags,'registers')
                assert left.registers[SP]==0x8000
                # Проверка всей памяти, допустимо только исходное различие поля Flags.
                differences = [a for a,(x,y) in enumerate(zip(left.memory,right.memory)) if x!=y]
                assert differences==[0xF101],(geometry,flags,differences)
                assert left.memory[0xF101]^right.memory[0xF101]==8
                cases += 1
                steps.append(count)
    assert cases==len(geometries)*len(texts)*128
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        helper_sha256=sha256(Path(model.__file__).read_bytes()).hexdigest(),
        simulator_sha256=sha256((Path(model.__file__).parent/'vendor/skoolkit-10.1/skoolkit/simulator.py').read_bytes()).hexdigest(),
        original_registered_instructions_checked=checked,pairs=cases,
        independent_Flags_pairs_per_geometry_and_text=128,
        geometries=geometries,texts=[text.hex() for text in texts],
        instruction_count_range=[min(steps),max(steps)],
        same_PC_path_at_every_step=True,all_final_registers_identical=True,
        final_RAM_differences_only_source_Flags_bit3=True,
        full_bitmap_attributes_owner_map_stack_and_modified_operands_compared=True,
        geometry_text_input_context_and_empty_owner_table_prepared=True,
        IRQ_executed=False,bank_switching_modelled=False,
        all_geometries_inputs_interrupt_schedules_or_global_nonuse_proved=False,
        CPU_execution=True,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result = check()
    (ROOT/'Tools/Disasm/Reports/CenteredItemBit3PairsVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))
