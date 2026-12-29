"""Маскированные значки E5E5, все позиции разрешённого окна и двенадцать исходных форм."""
from collections import Counter
from hashlib import sha256
import json
import sys
from ClassifyControlsTextDisplay import ROOT
from CheckControlsTextQueue import base_memory
from CheckMusic import Simulator, get_registers, PC, SP
from CheckMusicGateTicks import Memory, xor_flags
from ReferenceControlsPointRespawn import refresh
from ReferenceControlsPointMotion import block_cost
from CheckControlsRasterBackground import pixel_address

SHAPES = ((7,2,7),(2,2,7),(7,4,7),(7,7,7),(4,6,7),(7,0,7),
          (3,3,3),(7,5,7),(5,5,5),(1,2,4),(5,2,5),(2,7,2))


def inspect_clear_tail_absolute_operands():
    """Абсолютные RAM-операнды с учётом второго байта слова и физического банка.

    Документация: ../../../Docs/ControlsObjectProjection.md#абсолютные-операнды-и-разные-банки
    """
    import re
    from hashlib import sha256
    reports=ROOT/'Tools/Disasm/Reports'
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    targets={0xE68D+6*phase+offset for phase in range(8) for offset in range(2,6)}
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    source_banks={'Action':0,'D3D':4,'Controls':1}
    checked=absolute=0
    hits=[]
    def operand(operation):
        match=re.fullmatch(r'LD (A|HL|DE|BC|SP|IX|IY),\(#([0-9A-F]{4})\)',operation)
        if match:
            register,address=match.groups()
            direction='read'
        else:
            match=re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|HL|DE|BC|SP|IX|IY)',operation)
            if not match:return None
            address,register=match.groups()
            direction='write'
        width=1 if register=='A' else 2
        address=int(address,16)
        return direction,address,width,targets.intersection((address+i)&65535 for i in range(width))
    # Проверка словного перекрытия справа от известной маски и исключения соседнего байта.
    assert operand('LD HL,(#E68E)')[3]=={0xE68F}
    assert operand('LD (#E68E),HL')[3]=={0xE68F}
    assert not operand('LD A,(#E68E)')[3]
    # Сверка всех зарегистрированных инструкций до анализа абсолютных RAM-обращений.
    for group in json.loads(flow_bytes):
        for row in group['instructions']:
            raw=bytes.fromhex(row['hex'])
            offset=entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)]==raw
            checked+=1
            decoded=operand(row['operation'])
            if decoded is None:continue
            absolute+=1
            direction,address,width,overlap=decoded
            if not overlap:continue
            bank=source_banks[group['name']]
            # Записывающая инструкция и её операнд здесь находятся в одном верхнем окне.
            assert row['address']>=0xC000 and address>=0xC000
            hits.append(dict(region=group['name'],source_slot=row['slot'],source_bank=bank,
                             pc=row['address'],operation=row['operation'],direction=direction,
                             absolute_base=address,width=width,overlap=sorted(overlap),
                             aliases_controls_bank=bank==1))
    assert len(hits)==6 and all(not row['aliases_controls_bank'] for row in hits)
    report=dict(passed=True,method='all_registered_absolute_RAM_LD_operands_with_word_overlap',
                original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
                original_instructions_checked=checked,absolute_RAM_LD_instructions=absolute,
                target_bank=1,target_bytes=32,target_addresses=sorted(targets),
                same_address_other_bank_hits=hits,physical_target_hits=[],
                source_bank_for_same_window_instruction_used=True,
                decoded_numeric_original_operands_used=True,
                word_beginning_before_target_included=True,
                indirect_or_block_accesses_excluded=False,
                global_unused_status_proven=False,field_roles_proven=False,
                CPU_execution=False,assembly_executed=False,native_execution=False)
    (reports/'ObjectClearTailAbsoluteOperandsInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps(dict(passed=True,instructions=checked,other_bank_hits=len(hits),target_hits=0)))


def phase_index_evidence(original):
    flow = next(row for row in json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
                if row['name']=='Controls')['instructions']
    code = {row['address']: row for row in flow}
    groups = [(0xE5E5, ['EXX','LD A,E','AND #07','ADD A,A','LD E,A','ADD A,A',
                         'ADD A,E','EXX','LD C,A','LD B,#00']),
              (0xE60A, ['ADD HL,BC','PUSH HL','LD HL,#E68D','ADD HL,BC',
                         'LD B,(HL)','INC HL','LD C,(HL)','POP HL'])]
    checked = []
    for start, operations in groups:
        address = start
        for operation in operations:
            row = code[address]
            assert row['operation']==operation
            raw = bytes.fromhex(row['hex'])
            assert bytes(original[address:address+len(raw)])==raw
            checked.append(dict(address=address, operation=operation, hex=row['hex']))
            address += len(raw)
    return dict(phase_multiplier=6, index_shared_by_shape_and_clear_mask=True,
                instructions_checked_against_original=checked)


def check_ordered_glyph_pairs():
    """Два последовательных штатных выбора формы в одном участке bitmap."""
    original = base_memory()
    classes = {}
    for kind in range(20):
        offset = 0xE65D + 2 * kind
        pointer = original[offset] | original[offset + 1] << 8
        classes.setdefault((pointer - 0xE6BD) // 48, kind)
    assert set(classes) == set(range(len(SHAPES)))
    phase_index_evidence(original)
    memory = Memory(original)
    cpu = Simulator(memory)
    y = 111
    counts = Counter()
    disagreements = Counter()

    def render(sequence, background):
        memory.recording = False
        for address, value in background.items():
            memory[address] = value
        expected = background.copy()
        for x, shape in sequence:
            memory[0xA112], memory[0x9C2B] = classes[shape], 0
            cpu.registers[:] = get_registers({'PC': 0xE5E5, 'SP': 0xBFFE, 'IX': 0xA100,
                'DE': pixel_address(x, y), '^DE': x}, None, False)
            memory.writes = []
            memory.recording = True
            cpu.run(stop=0xE4B7)
            memory.recording = False
            assert cpu.registers[PC] == 0xE4B7 and cpu.registers[SP] == 0xBFFE
            raster_writes = [address for address, _ in memory.writes if address not in (0xBFFC, 0xBFFD)]
            assert raster_writes == [pixel_address(x, y + row) + half for row in range(3) for half in (0, 1)]
            for row, pattern in enumerate(SHAPES[shape]):
                for bit in range(3):
                    column = x + bit
                    address = pixel_address(column, y + row)
                    mask = 0x80 >> (column & 7)
                    if pattern & (4 >> bit):
                        expected[address] |= mask
                    else:
                        expected[address] &= 0xFF ^ mask
            assert all(memory[address] == value for address, value in expected.items())
        return expected

    for phase in range(8):
        x = 80 + phase
        for dx in (-3, -2, -1, 0, 1, 2, 3):
            addresses = {pixel_address(column, y + row) + half
                         for column in (x, x + dx) for row in range(3) for half in (0, 1)}
            background = {address: (address * 53 + phase * 17 + dx) & 255 for address in addresses}
            for first in classes:
                for second in classes:
                    pair = ((x, first), (x + dx, second))
                    forward = render(pair, background)
                    reverse = render(pair[::-1], background)
                    counts[dx] += 1
                    disagreements[dx] += forward != reverse
    assert not disagreements[-3] and not disagreements[3] and all(disagreements[dx] for dx in range(-2, 3))
    report = dict(passed=True, cases=sum(counts.values()), orders_per_case=2, glyph_calls_per_order=2,
        cases_by_horizontal_displacement=dict(sorted(counts.items())),
        raster_differs_when_reversed=dict(sorted(disagreements.items())),
        original_raster_code_sha256=sha256(bytes(original[0xE5E5:0xE65D])).hexdigest(),
        original_resource_sha256=sha256(bytes(original[0xE65D:0xE8FD])).hexdigest(),
        accepted_physical_form_count=len(classes), y=y, background_checked_after_each_glyph=True,
        independent_pixel_replacement_model=True, full_radar_loop_executed=False,
        assembly_executed=False, native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ObjectGlyphOverlapVerification.json').write_text(
        json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report))


def main(poison_clear_tails=False, boundary_only=False, report_name='ControlsObjectGlyphsVerification.json'):
    original = base_memory()
    index_evidence = phase_index_evidence(original)
    targets = [original[0xE65D+2*i] | original[0xE65E+2*i] << 8 for i in range(20)]
    # Проверка каждого физического байта фаз по независимому сдвигу исходных трёхбитовых строк.
    for shape, rows in enumerate(SHAPES):
        for phase in range(8):
            for row, bits in enumerate(rows):
                offset = 0xE6BD + shape*48 + phase*6 + row*2
                assert original[offset]*256+original[offset+1] == (bits << 13) >> phase
    for phase in range(8):
        offset = 0xE68D+phase*6
        assert original[offset:offset+6] == [((~(0xE000 >> phase)) >> 8) & 255,
            (~(0xE000 >> phase)) & 255, 0, 0, 0, 0]
        assert original[0xE685+phase] == 128 >> phase
    assert set(targets) == {0xE6BD+48*i for i in range(12)}
    if poison_clear_tails:
        # Подстановка затрагивает только четыре неизвестных байта каждой фазы в модельной RAM.
        for phase in range(8):
            for offset in range(2,6):
                original[0xE68D+phase*6+offset] = ((phase*37+offset*53)&255) or 255
    memory = Memory(original)
    simulator = Simulator(memory)
    touched = set()
    counts = Counter()

    def check(x, y, kind, mode, serial):
        nonlocal touched
        memory.recording = False
        for address in touched:
            memory[address] = original[address]
        memory[0xA112], memory[0x9C2B] = kind, mode
        destination = pixel_address(x, y)
        # Подготовка разных прежних пикселей проверяет сохранение битов за пределами маски 3 на 3.
        for row in range(3):
            address = pixel_address(x, y+row)
            memory[address], memory[address+1] = (serial+row*51)&255, (serial*73+row*13)&255
        initial = get_registers({'AF': 0xA55A, 'HL': 0xE685+(x&7), 'DE': destination,
            'BC': 0x3600 | (128 >> (x&7)), '^AF': 0xDEF0, '^HL': 0x1234,
            '^DE': 0x4000 | x, '^BC': 0x3600 | y, 'IX': 0xA100,
            'IY': 0x5C3A, 'SP': 0xBFFE, 'PC': 0xE5E5}, None, False)
        initial[14], initial[15], initial[26], initial[27] = serial&255, serial&255, serial&1, serial%3
        phase, forced = x&7, mode == 255
        target = targets[1 if forced else kind]
        shape = (target-0xE6BD)//48
        source = target+phase*6
        mask = (~(0xE000 >> phase)) & 65535
        left, right = mask >> 8, mask & 255
        writes = [(0xBFFD,source >> 8),(0xBFFC,source & 255)]
        for row,bits in enumerate(SHAPES[shape]):
            address = pixel_address(x,y+row)
            pattern = (bits << 13) >> phase
            writes += [(address,(memory[address] & left) | (pattern >> 8)),
                (address+1,(memory[address+1] & right) | (pattern & 255))]
        wanted = list(initial)
        last = writes[-1][1]
        final_destination = pixel_address(x,y+2)+1
        wanted[0:8] = [last,xor_flags(last),left,right,final_destination >> 8,
            final_destination & 255,(source+5) >> 8,(source+5) & 255]
        wanted[21] = 2*phase
        wanted[PC] = 0xE4B7
        m1 = block_cost(0xE5E5,0xE627)+block_cost(0xE632,0xE645)+block_cost(0xE650,0xE65D)-(not forced)
        for row_y in (y,y+1):
            if row_y & 7 == 7:
                m1 += 4 + (0 if row_y & 63 == 63 else 3)
        wanted[15] = refresh(initial[15],m1)
        expected = list(memory)
        for address,value in writes:
            expected[address] = value
        simulator.registers[:] = initial
        memory.writes = []
        memory.recording = True
        for _ in range(110):
            if simulator.registers[PC] == wanted[PC]:
                break
            simulator.run()
        else:
            raise AssertionError(('граница',x,y,kind,mode))
        memory.recording = False
        compared = (*range(13),14,15,*range(16,24),PC,26,27)
        assert all(wanted[i] == simulator.registers[i] for i in compared), (x,y,kind,mode,
            [(i,wanted[i],simulator.registers[i]) for i in compared if wanted[i] != simulator.registers[i]])
        assert memory == expected and Counter(memory.writes) == Counter(writes), (x,y,kind,mode)
        touched = {address for address,_ in writes}
        counts['forced' if forced else 'ordinary'] += 1

    # Проверка всех разрешённых координат для каждого из двадцати указателей исходной таблицы.
    for kind in range(20):
        for x in (range(64,72) if boundary_only else range(64,141)):
            for y in ((107,111,179,180) if boundary_only else range(107,181)):
                check(x,y,kind,0,counts.total())
    # Проверка всего управляющего байта и принудительного указателя 1 на границах сдвигов.
    for mode in range(256):
        for phase in range(8):
            check(64+phase,111+(mode&1)*16,mode%20,mode,counts.total())
    report = dict(passed=True,total_cases=counts.total(),cases_by_mode=dict(counts),
        all_accepted_positions_each_20_pointer_entries=not boundary_only,all_control_bytes=True,
        physical_shape_count=12,physical_phase_count=96,physical_mask_records=8,
        original_resource_bytes_checked=672,exact_registers_flags_refresh_sp=True,
        every_ram_byte_and_write_checked=True,maximum_additional_stack_bytes=2,
        type_domain=[0,19],types_outside_table_proved=False,full_e291_proved=False,
        boundary_positions_only=boundary_only,nonzero_clear_tail_fixture=poison_clear_tails,
        clear_tail_fixture_bytes=32 if poison_clear_tails else 0,
        clear_tail_fixture_values=[[original[0xE68D+phase*6+offset] for offset in range(2,6)]
                                   for phase in range(8)],
        phase_index_evidence=index_evidence,
        global_tail_purpose_proved=False,
        assembly_executed=False,irq_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports'/report_name).write_bytes(
        (json.dumps(report,indent=2)+'\n').encode('utf-8'))
    print(json.dumps(report,indent=2))


if __name__ == '__main__':
    if '--overlap' in sys.argv:
        check_ordered_glyph_pairs()
    else:
        main()
