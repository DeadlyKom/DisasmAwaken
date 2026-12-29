"""Независимый растр восстановления цифр и двух прямоугольников, регистры и стек.

Документация: [составное восстановление](../../../Docs/Scene1PixelPairs.md#составной-договор-восстановления-кадра)
"""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

import CheckFighterArchiveConsumer as model
from CheckArchiveEngineSource import DISK_OFFSET, PHYSICAL_SIZE, compare_source
from CheckFighterRepeatFlags import cp_flags
from CheckMusic import get_registers
from skoolkit.simutils import A, F, B, C, D, E, H, L, PC, SP, R, T, xA, xF

ROOT = model.ROOT
DIMENSIONS = {base + offset for base in (0x4842, 0x4895) for offset in (7, 9)}
NEIGHBOURS = {address + 1 for address in DIMENSIONS}
WATCHED = DIMENSIONS | NEIGHBOURS


def restored_values(rectangle):
    """Указатели и флаги после допустимого прямоугольника исходной сцены."""
    top,column,width,height = rectangle
    end,gap = top+height,92-width
    source = (0xC054+92*(end-178)+column) if end>178 else ((0xC000+92*end+column)&65535)
    destination = 0x7700+92*end+column
    before_add = (source-gap)&65535
    alternate_flags = ((source>>8)&0x28) | (16 if (before_add^gap^source)&0x1000 else 0) | int(before_add+gap>65535)
    return {H:source>>8,L:source&255,D:destination>>8,E:destination&255,
            B:0,C:gap,A:end,F:cp_flags(end,end),xA:gap,xF:alternate_flags},end,14 if end>178 else 13


def inspect():
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert len(disk) == 655360 and sha256(disk).hexdigest() == manifest['sha256']
    engine = disk[DISK_OFFSET:DISK_OFFSET+PHYSICAL_SIZE]
    instructions = []
    assert compare_source(engine,instructions_out=instructions) == (1325,653)
    code = dict(instructions)
    scene = model.payload(30)
    bar, banks = model.payload(39), [model.payload(slot) for slot in range(40,44)]
    _, _, sprites, _ = model.decode(bar,banks)
    assert len(sprites) == 56 and len(scene) == 203*92
    for slot,data in [(30,scene),(39,bar)] + [(40+i,data) for i,data in enumerate(banks)]:
        entry = next(row for row in manifest['entries'] if row['slot']==slot)
        assert data == disk[entry['offset']:entry['offset']+entry['length']]

    class RecordedMemory(model.FighterBootMemory):
        events = None
        dimension_reads = None

        def __getitem__(self, address):
            value = super().__getitem__(address)
            if self.dimension_reads is not None and isinstance(address, int):
                physical = address
                if address >= 0xC000 and (self.o7ffd & 0x47) == 5:
                    physical -= 0x8000
                if physical in WATCHED:
                    self.dimension_reads[self.cpu.registers[PC], physical] += 1
            return value

        def __setitem__(self,address,value):
            super().__setitem__(address,value)
            if self.events is not None:
                self.events.append((address,value))

    memory = RecordedMemory()
    model.put(memory,0x4000,engine)
    model.put(memory,0x4FB6,memory[0x5018:0x501A])
    model.put(memory,0x7700,scene)
    cpu = model.Simulator(memory,config={'fast_ldir':False,'fast_djnz':False})
    memory.cpu = cpu
    ports = model.ArchivePorts(memory)
    cpu.set_tracer(ports)
    # Контроль того же наблюдателя через фиксированное и верхнее окна банка 5.
    assert memory[0x4791] == 0x7E
    controls = 0
    for page in (5, 13):
        memory.out7ffd((page & 7) | (0x40 if page >= 8 else 0))
        for address in sorted(NEIGHBOURS):
            memory[address] = 0xA5
            for cpu_address in (address, address + 0x8000):
                cpu.registers[:] = get_registers(dict(PC=0x4791, HL=cpu_address), None, False)
                memory.dimension_reads = Counter()
                cpu.run()
                expected = Counter({(0x4791, address): 1}) if cpu_address == address or page == 5 else Counter()
                assert memory.dimension_reads == expected
                memory.dimension_reads = None
                controls += 1
            memory[address] = 0
    memory.out7ffd(0x10)
    # Подготовка двух фоновых страниц исходным PrepareScenePages.
    model.start_call(cpu,0x492D)
    model.run_to(cpu,model.RETURN_SENTINEL)
    assert model.word(memory,0x4A4B)==92 and memory[0x4A59]==11
    baseline = [bytes(bank) for bank in memory.banks]
    cases, max_depth, timer_overlaps, leaf_returns, leaf_max_depth = 0, 0, 0, 0, 0
    switch_returns,switch_max_depth = 0,0
    page_paths = Counter()
    dimension_totals = Counter()
    neighbour_values = {address: set() for address in NEIGHBOURS}
    for index,first in enumerate(sprites):
        second = sprites[(index+17)%len(sprites)]
        for high_first,high_second,mirror_first,mirror_second,column_side in product((0,1),repeat=5):
            memory.events = None
            for bank,data in zip(memory.banks,baseline):
                bank[:] = data
            memory.out7ffd(0x10)
            ports.pages.clear()
            model.put(memory,0x7700,bytes(value^255 for value in scene))
            saved = bytes((byte*73+index*19)&255 for byte in range(32))
            model.put(memory,0x4C68,saved)
            timer = 0x7700+189*92+15
            model.put(memory,0x4C88,timer.to_bytes(2,'little'))
            expected_pixels, expected_reads, rectangles = [], Counter(), []
            expected_dimensions = Counter()
            for row in range(16):
                expected_pixels += [(timer-92*row,saved[2*row]),(timer-92*row+1,saved[2*row+1])]
            timer_targets = {address for address,_ in expected_pixels}
            for state,sprite,high,mirror,at_right in (
                    (0x4842,first,high_first,mirror_first,column_side),
                    (0x4895,second,high_second,mirror_second,1-column_side)):
                _,_,width,height = sprite
                top = min(178,203-height) if high else 0
                column = 90-width if at_right else min(14,90-width)
                assert 1<=width<=90 and 1<=height and top+height<=203
                left = 0x7700+92*top+column
                for offset,value in ((7,width),(9,height),(19,mirror),(22,(top-11)&255)):
                    memory[state+offset] = value
                for offset in (8, 10):
                    value = (cases * 73 + state + offset * 19) & 255
                    memory[state+offset] = value
                    neighbour_values[state+offset].add(value)
                expected_dimensions[0x4719, state+9] += 1
                for pc in (0x4727, 0x4733):
                    expected_dimensions[pc, state+7] += height
                if mirror:
                    expected_dimensions[0x46FF, state+7] += 1
                model.put(memory,state+11,(left+mirror*(width-1)).to_bytes(2,'little'))
                rectangles.append((top,column,width,height))
                for row in range(top,top+height):
                    start = 0x7700+92*row+column
                    for byte in range(width):
                        expected_pixels.append((start+byte,scene[92*row+column+byte]))
                    page,source = (13,0xC000+92*row+column) if row<178 else (14,0xC054+92*(row-178)+column)
                    expected_reads.update((page,0x472C,source+byte) for byte in range(width))
            model.put(memory,0x5BFC,bytes.fromhex('ff5b'))
            expected_banks = [bytearray(bank) for bank in memory.banks]
            updates,end,page = restored_values(rectangles[1])
            initial = get_registers(dict(PC=0x404B,SP=0x5BFC,HL=0x1357,DE=0x247A,BC=0x36C9,
                AF=(cases*73)&65535,IX=0xABCD,IY=0x5C3A,**{'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF}),None,False)
            initial[R],initial[14],initial[26],initial[27] = cases&255,(31*cases)&255,cases&1,cases%3
            wanted = initial.copy()
            for register,value in updates.items():
                wanted[register] = value
            wanted[8],wanted[9] = 0x48,0x95
            wanted[PC],wanted[SP] = 0x5BFF,0x5BFE
            cpu.registers[:] = initial
            memory.scene_copy_reads.clear()
            memory.events = []
            memory.dimension_reads = Counter()
            m1,bottom,leaf,switch = 0,initial[SP],None,None
            for _ in range(100000):
                pc = cpu.registers[PC]
                if pc==0x5BFF:
                    break
                # Снимок непосредственно на входе каждого исходного обработчика.
                if pc==0x46EE:
                    assert leaf is None
                    state = (cpu.registers[8]<<8)|cpu.registers[9]
                    which = (0x4842,0x4895).index(state)
                    leaf = dict(registers=cpu.registers.copy(),m1=m1,bottom=cpu.registers[SP],
                        events=len(memory.events),pages=len(ports.pages),rectangle=rectangles[which],
                        return_pc=(0x4055,0x405C)[which],
                        return_word=bytes(memory[cpu.registers[SP]:cpu.registers[SP]+2]))
                # Снимок внутреннего перехода на хвост фона, до первого EX AF,AF'.
                if pc==0x4744:
                    assert switch is None and leaf is not None
                    assert model.word(memory,cpu.registers[SP])==0x4726
                    switch = dict(registers=cpu.registers.copy(),m1=m1,bottom=cpu.registers[SP],
                                  events=len(memory.events),pages=len(ports.pages))
                # Проверка полного договора SwitchSceneTail перед возвращением к копированию строки 178.
                if switch is not None and pc==0x4726:
                    before = switch['registers']
                    expected = before.copy()
                    source = 0xC000 | (((before[H]<<8 | before[L])+92)&255)
                    expected[H],expected[L],expected[B],expected[C] = source>>8,source&255,0,92
                    expected[xA],expected[xF] = 0x5E,0x08
                    expected[PC],expected[SP],expected[T] = 0x4726,before[SP]+2,before[T]+217
                    expected[R] = (before[R]&128)|((before[R]+30)&127)
                    assert m1-switch['m1']==30 and list(cpu.registers)==list(expected)
                    assert before[SP]-switch['bottom']==4 and model.word(memory,before[SP])==0x4726
                    assert model.word(memory,before[SP]-2)==0x4751
                    assert memory[0x5012]==14 and ports.pages[switch['pages']:] == [0x5E]
                    assert all(address==0x5012 or before[SP]-4<=address<before[SP]
                               for address,_ in memory.events[switch['events']:])
                    switch_returns += 1
                    switch_max_depth = max(switch_max_depth,before[SP]-switch['bottom'])
                    switch = None
                # Проверка возврата до изменения IX и до RET внешней обёртки.
                if leaf is not None and pc==leaf['return_pc']:
                    before = leaf['registers']
                    expected = before.copy()
                    leaf_updates,leaf_end,leaf_page = restored_values(leaf['rectangle'])
                    for register,value in leaf_updates.items():
                        expected[register] = value
                    expected[PC],expected[SP] = leaf['return_pc'],before[SP]+2
                    expected[R] = (before[R]&128)|((before[R]+m1-leaf['m1'])&127)
                    assert all(value==expected[i] for i,value in enumerate(cpu.registers) if i!=T)
                    assert memory[0x4740]==leaf_end and memory[0x5012]==leaf_page
                    assert bytes(memory[before[SP]:before[SP]+2])==leaf['return_word']
                    assert before[SP]-leaf['bottom']<=6
                    assert ports.pages[leaf['pages']:] == ([0x5D,0x5E] if leaf_end>178 else [0x5D])
                    top,column,width,height = leaf['rectangle']
                    targets = {0x7700+92*row+column+byte for row in range(top,top+height) for byte in range(width)}
                    allowed_leaf = targets|{0x4740,0x5012}|set(range(before[SP]-6,before[SP]))
                    assert all(address in allowed_leaf for address,_ in memory.events[leaf['events']:])
                    leaf_max_depth = max(leaf_max_depth,before[SP]-leaf['bottom'])
                    leaf_returns += 1
                    leaf = None
                assert pc in code
                m1 += 2 if memory[pc] in (0xCB,0xDD,0xED,0xFD) else 1
                cpu.run()
                bottom = min(bottom,cpu.registers[SP])
                if leaf is not None:
                    leaf['bottom'] = min(leaf['bottom'],cpu.registers[SP])
                if switch is not None:
                    switch['bottom'] = min(switch['bottom'],cpu.registers[SP])
            else:
                raise AssertionError('Восстановление кадра не вернулось')
            events,memory.events = memory.events,None
            assert memory.dimension_reads == expected_dimensions
            dimension_totals.update(memory.dimension_reads)
            memory.dimension_reads = None
            wanted[R] = (initial[R]&128)|((initial[R]+m1)&127)
            assert all(value==wanted[i] for i,value in enumerate(cpu.registers) if i!=T), (index,rectangles,column_side)
            pixel_events = [(address,value) for address,value in events if 0x7700<=address<0xBFF4]
            assert pixel_events == expected_pixels and memory.scene_copy_reads == expected_reads
            expected_pages = [page for rect in rectangles for page in ([0x5D,0x5E] if rect[0]+rect[3]>178 else [0x5D])]
            assert ports.pages == expected_pages and memory.o7ffd == expected_pages[-1]
            for address,value in expected_pixels + [(0x4740,end),(0x5012,page)]:
                physical,offset = (5,address-0x4000) if address<0x8000 else (2,address-0x8000)
                expected_banks[physical][offset] = value
            assert bottom>=initial[SP]-8 and memory[0x5BFA:0x5BFC]==[0x5C,0x40]
            allowed = {address for address,_ in expected_pixels}|{0x4740,0x5012}|set(range(0x5BF4,0x5BFC))
            assert all(address in allowed for address,_ in events)
            for bank,(actual,expected) in enumerate(zip(memory.banks,expected_banks)):
                if bank==5:
                    assert actual[:0x1BF4]==expected[:0x1BF4] and actual[0x1BFC:]==expected[0x1BFC:]
                else:
                    assert actual==expected
            timer_overlaps += bool(timer_targets.intersection(address for address,_ in expected_pixels[32:]))
            page_paths[tuple(expected_pages)] += 1
            max_depth = max(max_depth,initial[SP]-bottom)
            cases += 1
    assert cases==1792 and max_depth==8 and timer_overlaps>0, (cases,max_depth,timer_overlaps)
    assert leaf_returns==3584 and leaf_max_depth==6
    assert switch_returns==1792 and switch_max_depth==4
    assert all(values == set(range(256)) for values in neighbour_values.values())
    paths = ['Source/ArchiveEngine/RestoreCombatFrame.asm','Source/ArchiveEngine/RestoreFighterBackground.asm','Source/ArchiveEngine/RestoreTimerBackground.asm']
    return dict(passed=True,original_disk_sha256=sha256(disk).hexdigest(),ENGINE_sha256=sha256(engine).hexdigest(),
        scene_sha256=sha256(scene).hexdigest(),producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        source_sha256={path:sha256((ROOT/path).read_bytes()).hexdigest() for path in paths},
        helper_sha256={name:sha256(Path(__file__).with_name(name).read_bytes()).hexdigest() for name in (
            'CheckFighterArchiveConsumer.py','CheckFighterRepeatFlags.py','CheckBankStripArchiveConsumer.py','FighterAssetData.py')},
        cases=cases,physical_sprite_profiles=56,timer_rectangle_overlap_cases=timer_overlaps,
        page_paths=[dict(pages=list(path),cases=count) for path,count in sorted(page_paths.items())],
        maximum_temporary_stack_depth=max_depth,independent_pixels_and_full_AF_formula=True,
        individual_background_returns_checked=leaf_returns,individual_background_maximum_depth=leaf_max_depth,
        individual_preserved_registers_return_words_and_write_bounds_checked=True,
        switch_returns_checked=switch_returns,switch_maximum_depth=switch_max_depth,
        switch_exact_AF_AFprime_R_T_checked=True,switch_M1=30,switch_base_T=217,
        all_registers_except_independent_T_checked=True,exact_pixel_write_and_source_read_sequences=True,
        dimension_field_reads=[dict(PC=pc,address=address,reads=count)
                               for (pc,address),count in sorted(dimension_totals.items())],
        dimension_neighbours=dict(addresses=sorted(NEIGHBOURS), initial_values_per_address=256,
                                  fixed_and_paged_observer_controls=controls, reads=0, writes=0),
        all_physical_RAM_except_eight_temporary_stack_bytes_checked=True,selector='Pentagon',
        IRQ_enabled=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/RestoreCombatFrameContractVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('passed','cases','timer_rectangle_overlap_cases','page_paths','maximum_temporary_stack_depth')}))
