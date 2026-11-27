"""Композиция двух исходных бойцов и таймера, включая альтернативные пары.

Документация: ../../../Docs/ArchiveEngineTimerRaster.md#составной-договор-кадра
"""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

import CheckFighterArchiveConsumer as model
from CheckArchiveEngineSource import compare_source
from CheckTimerGlyphContract import subtract_flags
from CheckMusic import get_registers
from skoolkit.simutils import A, F, B, C, D, E, H, L, IXh, IXl, IYh, IYl, PC, SP, R, T, I, IFF, IM, xA, xF, xH, xL, xD, xE, xB, xC

ROOT = model.ROOT


def main():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    banks = [model.payload(slot) for slot in range(40, 44)]
    bar = model.payload(39)
    _, _, sprites, _ = model.decode(bar, banks)
    assert len(sprites) == 56
    engine = disk[0x8B100:0x8C15B]
    instructions = []
    assert compare_source(disk[0x8B100:0x8C200],instructions_out=instructions)==(1325,653)
    code = dict(instructions)

    class RecordedMemory(model.ExtendedMemory):
        events = None

        def __setitem__(self,address,value):
            super().__setitem__(address,value)
            if self.events is not None:
                self.events.append((address,value))

    memory = RecordedMemory()
    model.put(memory, 0x4000, engine)
    model.put(memory, 0x4FB6, memory[0x5018:0x501A])
    for bank, data in enumerate(banks):
        entry = entries[40 + bank]
        assert data == disk[entry['offset']:entry['offset'] + entry['length']]
        memory.banks[8 + bank][:len(data)] = data
    cpu = model.Simulator(memory, config={'fast_ldir': False, 'fast_djnz': False})
    memory.cpu = cpu
    ports = model.ArchivePorts(memory)
    cpu.set_tracer(ports)
    model.start_call(cpu, 0x46C4)
    model.run_to(cpu, model.RETURN_SENTINEL)
    reverse = bytes(int(f'{value:08b}'[::-1], 2) for value in range(256))
    assert bytes(memory[0x7600:0x7700]) == reverse
    baseline = [bytes(bank) for bank in memory.banks]
    scene = model.payload(30)
    base = 0x7700 + 189 * 92 + 15
    font = engine[0xB28:0xC68]
    cases, changed, max_depth = 0, Counter(), 0
    draw_returns,draw_max_depth = 0,0
    costs = set()
    for index, first in enumerate(sprites):
        second = sprites[(index + 17) % len(sprites)]
        for first_side, second_side, seconds in product((0, 1), (0, 1), (0, 0x99)):
            memory.events = None
            for bank, data in zip(memory.banks, baseline):
                bank[:] = data
            memory.out7ffd(0x10)
            ports.pages.clear()
            model.put(memory, 0x7700, scene)
            model.put(memory, 0x4A57, (0x7700).to_bytes(2, 'little'))
            memory[0x4A55], memory[0x4C8A] = 0, seconds
            model.put(memory, 0x5BFC, bytes.fromhex('ff5b'))
            initial = get_registers(dict(PC=0x405D, SP=0x5BFC, HL=0x1357, DE=0x2468,
                BC=0x579B, AF=0xA5FF, IX=0xABCD, IY=0x5C3A,
                **{'^HL':0x3579, '^DE':0x468A, '^BC':0x579B, '^AF':0xA55A}), None, False)
            initial[R], initial[T], initial[I] = index * 73 & 255, 0x34567, index
            initial[IFF], initial[IM] = index & 1, index % 3
            wanted = initial.copy()
            expected = bytearray(scene)
            draw_M1 = 0
            records = {}
            draw_checks = {}
            expected_writes = [(0x4C88,base&255),(0x4C89,base>>8)]
            for state, sprite, side in ((0x4895, second, second_side), (0x4842, first, first_side)):
                bank, offset, width, height = sprite
                assert width <= 90 and height <= 203
                destination = 0x7700 + (width - 1 if side else 0)
                memory[state] = side
                model.put(memory, state + 1, (0xC000 + offset).to_bytes(2, 'little'))
                model.put(memory, state + 3, destination.to_bytes(2, 'little'))
                memory[state + 0x17] = bank
                memory[state + 0x11], memory[state + 0x12], memory[state + 0x1C] = width, height, 0
                record = bytearray(memory[state:state + 0x53])
                record[0x0B:0x0D] = destination.to_bytes(2, 'little')
                record[7], record[9], record[0x13], record[0x16] = width, height, side, 0
                records[state] = record
                first_write = len(expected_writes)
                expected_writes += [(0x5012,8+bank),(state+19,side),(state+11,destination&255),
                    (state+12,destination>>8),(state+22,0),(state+7,width),(state+9,height)]
                data = banks[bank][offset:offset + 2 * width * height]
                for row in range(height):
                    for column in range(width):
                        mask, pattern = data[2 * (row * width + column):2 * (row * width + column) + 2]
                        target = row * 92 + (width - 1 - column if side else column)
                        and_value = expected[target] & (reverse[mask] if side else mask)
                        expected[target] = and_value | (reverse[pattern] if side else pattern)
                        expected_writes.append((0x7700+target,expected[target]))
                if side:
                    wanted[xH], wanted[xL] = divmod(0xC000 + offset + len(data), 256)
                    wanted[xD], wanted[xE] = 0x76, data[-1]
                    wanted[xB], wanted[xC] = 0, and_value
                draw_M1 += (68 + height * (13 + 16 * width)) if side else (65 + height * (17 + 8 * width))
                destination_next = destination+92*height
                last_result = expected[target]
                updates = {B:0,C:width,A:0,F:0x42,xA:last_result}
                if side:
                    before_add = destination_next-width
                    parity = 4 if last_result.bit_count()%2==0 else 0
                    flags = (last_result&128)|(64 if last_result==0 else 0)|parity
                    updates[xF] = flags|((destination_next>>8)&0x28)|(16 if (before_add^width^destination_next)&0x1000 else 0)|int(before_add+width>65535)
                    updates[H],updates[L] = divmod(destination_next,256)
                    updates[xH],updates[xL] = divmod(0xC000+offset+len(data),256)
                    updates[xD],updates[xE],updates[xC] = 0x76,data[-1],and_value
                else:
                    updates[H],updates[L] = divmod(0xC000+offset+len(data),256)
                    updates[D],updates[E] = divmod(destination_next,256)
                    updates[xF] = subtract_flags((destination_next+width)&65535,width)
                draw_checks[state] = dict(updates=updates,side=side,
                    writes=expected_writes[first_write:].copy(),page=8+bank,
                    m1=(68+height*(13+16*width)) if side else (65+height*(17+8*width)))
            saved = bytearray(32)
            for column, digit in enumerate((seconds >> 4, seconds & 15)):
                for row in range(16):
                    target = base - 0x7700 + column - row * 92
                    saved[2 * row + column] = expected[target]
                    mask, pattern = font[32 * digit + 2 * row:32 * digit + 2 * row + 2]
                    masked = expected[target] & mask
                    expected[target] = masked | pattern
                    expected_writes += [(0x4C68+2*row+column,saved[2*row+column]),
                                        (0x7700+target,masked),(0x7700+target,expected[target])]
            wanted[H], wanted[L] = divmod(base + 1 - 16 * 92, 256)
            wanted[D], wanted[E] = divmod(0x4B28 + 32 * (seconds & 15) + 32, 256)
            wanted[B], wanted[C], wanted[A], wanted[F] = 0, 92, 0, 0x42
            wanted[IXh], wanted[IXl] = 0x4C, 0x89
            wanted[xA] = expected[base - 0x7700 + 1 - 15 * 92]
            wanted[xF] = subtract_flags(base + 1 - 15 * 92, 92)
            wanted[PC], wanted[SP] = 0x5BFF, 0x5BFE
            wanted[R] = initial[R] & 128 | (initial[R] + 902 + draw_M1) & 127
            expected_banks = [bytearray(bank) for bank in memory.banks]
            for address,value in expected_writes:
                bank,offset = (5,address-0x4000) if address<0x8000 else (2,address-0x8000)
                expected_banks[bank][offset] = value
            cpu.registers[:] = initial
            memory.events = []
            measured_m1,bottom,draw = 0,initial[SP],None
            for _ in range(200000):
                pc = cpu.registers[PC]
                if pc==0x5BFF:
                    break
                # Снимок отдельного рисователя до выбора страницы и обмена регистров.
                if pc==0x4753:
                    assert draw is None
                    state = (cpu.registers[IXh]<<8)|cpu.registers[IXl]
                    draw = dict(registers=cpu.registers.copy(),m1=measured_m1,bottom=cpu.registers[SP],
                        state=state,events=len(memory.events),pages=len(ports.pages),
                        return_pc=0x4067 if state==0x4895 else 0x406E)
                    assert model.word(memory,cpu.registers[SP])==draw['return_pc']
                # Проверка каждого возврата до того, как следующий рисователь или таймер заменит регистры.
                if draw is not None and pc==draw['return_pc']:
                    before = draw['registers']
                    check = draw_checks[draw['state']]
                    expected_draw = before.copy()
                    for register,value in check['updates'].items():
                        expected_draw[register] = value
                    if check['side']:
                        expected_draw[D],expected_draw[E] = before[xD],before[xE]
                        expected_draw[xB] = before[B]
                    expected_draw[PC],expected_draw[SP] = draw['return_pc'],before[SP]+2
                    expected_draw[R] = (before[R]&128)|((before[R]+check['m1'])&127)
                    assert measured_m1-draw['m1']==check['m1']
                    assert all(value==expected_draw[i] for i,value in enumerate(cpu.registers) if i!=T), (index,draw['state'],check['side'])
                    assert model.word(memory,before[SP])==draw['return_pc'] and before[SP]-draw['bottom']==6
                    assert model.word(memory,before[SP]-2)==0x4759
                    assert memory[0x5012]==check['page'] and ports.pages[draw['pages']:] == [0x50+check['page']]
                    observed = memory.events[draw['events']:]
                    assert [(address,value) for address,value in observed if not before[SP]-6<=address<before[SP]]==check['writes']
                    draw_returns += 1
                    draw_max_depth = max(draw_max_depth,before[SP]-draw['bottom'])
                    draw = None
                assert pc in code
                measured_m1 += 2 if memory[pc] in (0xCB,0xDD,0xED,0xFD) else 1
                cpu.run()
                bottom = min(bottom,cpu.registers[SP])
                if draw is not None:
                    draw['bottom'] = min(draw['bottom'],cpu.registers[SP])
            else:
                raise AssertionError('Композиция не вернулась')
            events,memory.events = memory.events,None
            assert measured_m1==902+draw_M1
            assert bottom>=initial[SP]-8 and model.word(memory,initial[SP]-2)==0x4071
            assert [(address,value) for address,value in events if not 0x5BF4<=address<0x5BFC]==expected_writes
            allowed_writes = {target for target,_ in expected_writes}
            assert all(address in allowed_writes or 0x5BF4<=address<0x5BFC for address,_ in events)
            for bank,(actual,wanted_bank) in enumerate(zip(memory.banks,expected_banks)):
                if bank==5:
                    assert actual[:0x1BF4]==wanted_bank[:0x1BF4] and actual[0x1BFC:]==wanted_bank[0x1BFC:]
                else:
                    assert actual==wanted_bank
            max_depth = max(max_depth,initial[SP]-bottom)
            assert all(actual == value for cell, (actual, value) in enumerate(zip(cpu.registers, wanted)) if cell != T), (
                index, first_side, second_side, seconds,
                [(cell, actual, value) for cell, (actual, value) in enumerate(zip(cpu.registers, wanted)) if cell != T and actual != value])
            assert bytes(memory[0x7700:0x7700 + len(scene)]) == expected
            assert bytes(memory[0x4C68:0x4C88]) == saved
            assert model.word(memory, 0x4C88) == base
            assert all(bytes(memory[state:state + 0x53]) == record for state, record in records.items())
            assert ports.pages == [0x58 + second[0], 0x58 + first[0]]
            assert memory.o7ffd == 0x58 + first[0]
            for label, cells in (('HL', (xH, xL)), ('DE', (xD, xE)), ('BC', (xB, xC))):
                if any(cpu.registers[cell] != initial[cell] for cell in cells):
                    changed[label] += 1
            assert bool(first_side or second_side) == any(cpu.registers[cell] != initial[cell] for cell in (xH, xL, xD, xE, xB, xC))
            costs.add(cpu.registers[T] - initial[T])
            cases += 1
    assert cases == 448 and changed == Counter(HL=336, DE=336, BC=336) and max_depth==8
    assert draw_returns==896 and draw_max_depth==6
    result = dict(passed=True, cases=cases, original_disk_sha256=manifest['sha256'],
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        source_game_file_sha256=sha256((ROOT / 'Source/ArchiveEngine/ComposeCombatFrame.asm').read_bytes()).hexdigest(),
        draw_game_file_sha256=sha256((ROOT/'Source/ArchiveEngine/DrawFighter.asm').read_bytes()).hexdigest(),
        original_engine_sha256=sha256(engine).hexdigest(), sprite_profiles=56,
        helpers_sha256={name:sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
            for name in ('CheckFighterArchiveConsumer.py','CheckTimerGlyphContract.py',
                         'CheckBankStripArchiveConsumer.py','FighterAssetData.py')},
        second_sprite_index='(first_index+17)%56', orientation_pairs=4, Seconds_profiles=[0,0x99],
        alternate_pair_changed_cases=dict(changed), M1_formula='902+M1_DrawSecond+M1_DrawFirst',
        measured_T_range=[min(costs),max(costs)], T_not_independently_predicted=True,
        all_register_cells_except_T_compared=True,
        scene_pixels_saved_timer_background_both_fighter_records_page_sequence_compared=True,
        full_all_physical_memory_and_stack_byte_oracle_not_claimed=True,
        all_physical_RAM_except_eight_temporary_stack_bytes_checked=True,
        exact_nonstack_write_sequence_checked=True,maximum_temporary_stack_depth=max_depth,
        final_temporary_return_word=0x4071,
        individual_draw_returns_checked=draw_returns,individual_draw_maximum_depth=draw_max_depth,
        individual_all_registers_except_T_and_nonstack_write_sequences_checked=True,
        prepared_overlapping_origin_for_both_fighters=True, selector='Pentagon only',
        all_game_input_positions_and_IRQ_profiles_not_covered=True,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ComposeCombatContractVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, cases=cases, alternate_pair_changed_cases=dict(changed))))


if __name__ == '__main__':
    main()
