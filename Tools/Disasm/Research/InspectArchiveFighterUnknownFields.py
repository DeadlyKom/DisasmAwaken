"""Прямые и индексированные обращения к двум исходным байтам записей бойцов."""
# Документация [байты записей бойцов](../../../Docs/FighterAssets.md#два-неизвестных-байта-предыдущих-размеров)
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckArchiveEngineSource import ARCHIVE, DISK_OFFSET, DRIVER, ORIGIN, PHYSICAL_SIZE, ROOT, compare_source


MEMORY_OPERATION_BYTES = {
    'LDI': 'eda0', 'LDIR': 'edb0', 'LDD': 'eda8', 'LDDR': 'edb8',
    'CPI': 'eda1', 'CPIR': 'edb1', 'CPD': 'eda9', 'CPDR': 'edb9',
    'RLD': 'ed6f', 'RRD': 'ed67', 'INI': 'eda2', 'INIR': 'edb2',
    'IND': 'edaa', 'INDR': 'edba', 'OUTI': 'eda3', 'OTIR': 'edb3',
    'OUTD': 'edab', 'OTDR': 'edbb',
}


def inspect_index_bases(instructions):
    """Все явные изменения IX и договор шестнадцатистрочного индикатора."""
    record_loads, meter_loads, other = [], [], []
    for pc, operation in instructions:
        assert 'IY' not in operation
        if 'IX' not in operation or re.search(r'\(IX\+#', operation):
            continue
        if match := re.fullmatch(r'LDIX,#([0-9A-F]+)', operation):
            value = int(match[1], 16)
            assert value in (0x4842, 0x4895, 0x4C68, 0x4C69)
            (record_loads if value in (0x4842, 0x4895) else meter_loads).append(
                dict(pc=pc, operation=operation, value=value))
        else:
            other.append((pc, operation))
    assert len(record_loads) == 18
    assert [(row['pc'], row['value']) for row in meter_loads] == [(0x4AA9, 0x4C68), (0x4ACD, 0x4C69)]
    assert other == [(0x43C1, 'XORIXL'), (0x43C7, 'XORIXH'), (0x43E8, 'XORIXL'), (0x43EE, 'XORIXH'),
                     (0x4445, 'LDD,IXH'), (0x4447, 'LDE,IXL'), (0x4469, 'LDD,IXH'), (0x446B, 'LDE,IXL'),
                     (0x4647, 'PUSHIX'), (0x4666, 'POPIX'), (0x4ADA, 'INCIX'), (0x4ADC, 'INCIX')]
    positions = {pc: index for index, (pc, operation) in enumerate(instructions)}
    sequences = {
        0x4AA7: ['LDA,#10', 'LDIX,#4C68', 'CALL#4AD5'],
        0x4ACB: ['LDA,#10', 'LDIX,#4C69', 'CALL#4AD5'],
        0x4AD5: ["EXAF,AF'", 'LDA,(HL)', 'LD(IX+#0),A', 'INCIX', 'INCIX',
                 'LDA,(DE)', 'AND(HL)', 'LD(HL),A', 'INCDE', 'LDA,(DE)', 'OR(HL)',
                 'LD(HL),A', 'INCDE', 'LDBC,(#4A4B)', 'ORA', 'SBCHL,BC',
                 "EXAF,AF'", 'DECA', 'JRNZ,#4AD5', 'RET'],
        0x4647: ['PUSHIX', 'PUSHHL', 'PUSHDE', 'PUSHBC', 'PUSHAF', 'EXX', "EXAF,AF'",
                 'PUSHHL', 'PUSHDE', 'PUSHBC', 'PUSHAF', 'CALL#4CD7', 'CALL#4A5C',
                 'CALL#4425', 'POPAF', 'POPBC', 'POPDE', 'POPHL', "EXAF,AF'", 'EXX',
                 'POPAF', 'POPBC', 'POPDE', 'POPHL', 'POPIX'],
    }
    for pc, expected in sequences.items():
        start = positions[pc]
        assert [operation for address, operation in instructions[start:start + len(expected)]] == expected
    incoming = [(pc, operation) for pc, operation in instructions
                if re.fullmatch(r'(?:CALL|JP|JR)(?:[A-Z]+,)?#4AD5', operation)]
    assert incoming == [(0x4AAD, 'CALL#4AD5'), (0x4AD1, 'CALL#4AD5'), (0x4AEF, 'JRNZ,#4AD5')]
    return dict(record_base_loads=record_loads, meter_base_loads=meter_loads,
        other_index_register_operations=other, IY_used=False,
        direct_meter_callers_and_loop_checked=incoming, meter_rows_per_direct_call=16,
        first_meter_byte_addresses=list(range(0x4C68, 0x4C88, 2)),
        second_meter_byte_addresses=list(range(0x4C69, 0x4C89, 2)),
        IRQ_push_IX_and_pop_IX_sequence_checked=True,
        IRQ_preservation_requires_valid_unmodified_frame=True,
        arbitrary_indirect_entries_and_patched_operands_exhausted=False,
        all_HL_DE_BC_derived_addresses_exhausted=False,
        global_record_base_invariant_proved=False)


def inspect_fixed_block_transfers(instructions, *, watched_addresses=None):
    """Диапазоны восьми LDIR при входе через их исходную подготовку регистров."""
    positions = {pc: index for index, (pc, operation) in enumerate(instructions)}
    prefixes = {
        0x4077: ['LDHL,#C000', 'LDD,H', 'LDE,L', 'INCDE', 'LD(HL),#0',
                 'LDBC,#1800', 'LDIR', 'LD(HL),#7', 'LDBC,#2FF', 'LDIR'],
        0x40B2: ['LDHL,#5E00', 'LDD,H', 'LDE,L', 'INCDE', 'LD(HL),#5F', 'LDBC,#100', 'LDIR'],
        0x4671: ['LDHL,#5049', 'LDDE,#5CDD', 'LDBC,#9', 'LDIR'],
        0x4686: ['LDHL,#5052', 'LDDE,#5CDD', 'LDBC,#9', 'LDIR'],
        0x4916: ['LDHL,#5040', 'LDDE,#5CDD', 'LDBC,#9', 'LDIR'],
        0x4C99: ['LDHL,#D840', 'LDD,H', 'LDE,L', 'INCDE', 'LDBC,#E', 'LD(HL),#14', 'LDIR'],
        0x4CA6: ['LDHL,#D851', 'LDD,H', 'LDE,L', 'INCDE', 'LDBC,#E', 'LD(HL),#14', 'LDIR'],
    }
    # Проверка исходной настройки пар непосредственно перед переносами, без пропуска вызовов.
    for entry, operations in prefixes.items():
        start = positions[entry]
        assert [operation for pc, operation in instructions[start:start + len(operations)]] == operations
    # Расчёт полуоткрытых диапазонов по исходным HL, DE и ненулевому BC каждого LDIR.
    transfers = [
        (0x4082, 0x4077, 0xC000, 0xC001, 0x1800, 'shadow_bitmap_fill'),
        (0x4089, 0x4077, 0xD800, 0xD801, 0x02FF, 'shadow_attribute_fill'),
        (0x40BD, 0x40B2, 0x5E00, 0x5E01, 0x0100, 'IM2_vector_fill'),
        (0x467A, 0x4671, 0x5049, 0x5CDD, 9, 'first_BAR_key'),
        (0x468F, 0x4686, 0x5052, 0x5CDD, 9, 'second_BAR_key'),
        (0x491F, 0x4916, 0x5040, 0x5CDD, 9, 'scene_key'),
        (0x4CA4, 0x4C99, 0xD840, 0xD841, 14, 'first_timer_attributes'),
        (0x4CB1, 0x4CA6, 0xD851, 0xD852, 14, 'second_timer_attributes'),
    ]
    watched = ({base + offset for base in (0x4842, 0x4895) for offset in (8, 10)}
               if watched_addresses is None else set(watched_addresses))
    rows = []
    for pc, entry, source, destination, count, purpose in transfers:
        assert instructions[positions[pc]] == (pc, 'LDIR')
        assert 0 < count < 65536 and max(source, destination) + count <= 65536
        reads, writes = range(source, source + count), range(destination, destination + count)
        assert not watched.intersection(reads) and not watched.intersection(writes)
        rows.append(dict(pc=pc, required_prefix_entry=entry, purpose=purpose, byte_count=count,
                         source_start=source, source_end_exclusive=source + count,
                         destination_start=destination, destination_end_exclusive=destination + count,
                         final_HL=source + count, final_DE=destination + count, final_BC=0))
    return dict(transfers=rows, checked_LDIR_sites=len(rows), prefix_sequences=prefixes,
                overlapping_fills_keep_original_sequential_LDIR_semantics=True,
                exclusion_requires_execution_from_stated_prefix=True,
                arbitrary_entries_or_mutated_operands_exhausted=False,
                other_block_and_indirect_operations_exhausted=False,
                global_unusedness_proved=False, CPU_execution=False, assembly_executed=False)


def inspect_loop_block_transfers(raw, instructions, fixed, *, watched_addresses=None):
    """Остальные четыре LDIR при исходных счётчиках, шаге сцены и штатных вызовах."""
    positions = {pc: index for index, (pc, operation) in enumerate(instructions)}
    sequences = {
        0x469C: ['LDA,#0', 'LDHL,#47FA', 'LDB,#4', 'PUSHBC', "EXAF,AF'",
                 'LDDE,#5CDD', 'LDBC,#9', 'LDIR', 'PUSHHL', "EXAF,AF'", 'PUSHAF',
                 'CALL#5006', 'LDC,#E', 'LDHL,#C000', 'LDA,#FF', 'CALL#3D13',
                 'POPAF', 'INCA', 'POPHL', 'POPBC', 'DJNZ#46A3', 'RET'],
        0x4950: ['LDBC,#3FF8', 'LDA,#D', 'CALL#4FB1', 'LDHL,#7700', 'LDDE,#C000',
                 'LDIR', 'EXDE,HL', 'LDBC,(#4A4B)', 'ADDHL,BC', 'LDH,#C0',
                 'EXDE,HL', 'LDA,#E', 'CALL#4FB1', 'LDBC,#958', 'LDIR', 'RET'],
        0x4CB3: ['LDHL,#4D4F', 'LDDE,#C720', 'CALL#4CC6', 'LDHL,#4F11',
                 'LDDE,#C731', 'CALL#4CC6', 'RET'],
        0x4CC6: ['LDB,#A', 'PUSHBC', 'PUSHDE', 'LDBC,#F', 'LDIR', 'POPDE', 'POPBC',
                 'CALL#501E', 'DJNZ#4CC8', 'RET'],
        0x501E: ['INCD', 'LDA,D', 'AND#7', 'RETNZ', 'LDA,E', 'ADDA,#20',
                 'LDE,A', 'RETC', 'LDA,D', 'SUB#8', 'LDD,A', 'RET'],
    }
    # Проверка полных циклов и обеих непосредственных настроек рисователя индикаторов.
    for entry, expected in sequences.items():
        start = positions[entry]
        assert [operation for pc, operation in instructions[start:start + len(expected)]] == expected
    meter_callers = [(pc, operation) for pc, operation in instructions
                     if re.fullmatch(r'(?:CALL|JP|JR)(?:[A-Z]+,)?#4CC6', operation)]
    assert meter_callers == [(0x4CB9, 'CALL#4CC6'), (0x4CC2, 'CALL#4CC6')]
    assert raw[0x4A4B - ORIGIN:0x4A4D - ORIGIN] == bytes.fromhex('5C00')
    watched = ({base + offset for base in (0x4842, 0x4895) for offset in (8, 10)}
               if watched_addresses is None else set(watched_addresses))
    rows = []

    def transfer(pc, iteration, source, destination, count, purpose):
        # Расчёт адресов без переполнения и проверка пересечения с исследуемыми полями.
        assert 0 < count < 65536 and max(source, destination) + count <= 65536
        assert not watched.intersection(range(source, source + count))
        assert not watched.intersection(range(destination, destination + count))
        rows.append(dict(pc=pc, iteration=iteration, source_start=source,
                         source_end_exclusive=source + count, destination_start=destination,
                         destination_end_exclusive=destination + count, byte_count=count, purpose=purpose))

    # Ключи продвигаются на девять байтов, стек сохраняет HL и счётчик B через DOS.
    for index in range(4):
        transfer(0x46AB, index, 0x47FA + 9 * index, 0x5CDD, 9, 'BD_file_key')
    transfer(0x495E, 0, 0x7700, 0xC000, 0x3FF8, 'scene_head_page_13')
    # Конечный DE первого переноса равен FFF8, сложение шага 005C даёт 0054 по модулю 65536.
    next_destination = ((0xC000 + 0x3FF8 + 0x005C) & 0xFF) | 0xC000
    assert next_destination == 0xC054
    transfer(0x4971, 0, 0x7700 + 0x3FF8, next_destination, 0x0958, 'scene_tail_page_14')
    for bitmap, destination in ((0x4D4F, 0xC720), (0x4F11, 0xC731)):
        for index in range(10):
            transfer(0x4CCD, index, bitmap + 15 * index, destination, 15, 'meter_bitmap')
            # Переход к строке ULA сохраняет исходный столбец, а не конечный DE после LDIR.
            high, low = ((destination >> 8) + 1) & 255, destination & 255
            if high & 7 == 0:
                advanced = low + 32
                low = advanced & 255
                if advanced < 256:
                    high = (high - 8) & 255
            destination = (high << 8) | low
    sites = {row['pc'] for row in rows}
    fixed_sites = {row['pc'] for row in fixed['transfers']}
    all_sites = {pc for pc, operation in instructions if operation == 'LDIR'}
    assert len(rows) == 26 and len(sites) == 4 and len(all_sites) == 12
    assert not sites.intersection(fixed_sites) and sites | fixed_sites == all_sites
    return dict(transfers=rows, sequences=sequences, original_RowBytes=0x005C,
                all_original_LDIR_sites=sorted(all_sites), all_original_LDIR_sites_classified=True,
                direct_meter_callers=meter_callers,
                requires_original_counters_RowBytes_and_unmodified_stack=True,
                requires_selectors_preserve_HL_DE_BC_and_DOS_return_to_caller=True,
                DOS_memory_accesses_in_ROM_exhausted=False,
                variable_LDI_rectangles_and_other_indirect_operations_exhausted=False,
                global_unusedness_proved=False, CPU_execution=False, assembly_executed=False)


def inspect_row_block_domains(instructions, loop_transfers, *, watched_addresses=None):
    """Адресные области всех LDI при договоре окна и корректного прямоугольника сцены."""
    positions = {pc: index for index, (pc, operation) in enumerate(instructions)}
    sequences = {
        0x492D: ['LDHL,(#4A4B)', 'LDDE,#FFE0', 'ADDHL,DE', 'LD(#4A44),HL'],
        0x4974: ['LDA,#7', 'CALL#4FB1', 'LDA,(#4A55)', 'LDDE,(#4A4B)', 'CALL#502D',
                 'LDDE,(#4A57)', 'ADDHL,DE', 'LDDE,#D7E0', 'LDA,#14', "EXAF,AF'",
                 'LDA,#8', 'CALL#4A00', 'LDA,E', 'SUB#20', 'LDE,A', 'JRC,#499D',
                 'LDA,D', 'ADDA,#8', 'LDD,A', "EXAF,AF'", 'DECA', 'JRNZ,#498D',
                 'LDA,#7', 'CALL#4A00', 'LDBC,(#4A4B)', 'LD(#4A5A),HL', 'ADDHL,BC',
                 'ADDHL,BC', 'SLAC', 'RLB', 'SLAC', 'RLB', 'SLAC', 'RLB', 'ADDHL,BC',
                 'LDDE,#C620', 'LDA,#7', 'CALL#4A00', 'LDDE,#C700', 'LDA,#8', 'CALL#4A00',
                 'LDHL,(#4A5A)', 'LDBC,#F', 'ADDHL,BC', 'LDDE,#C06F', 'LDI',
                 'LDA,(HL)', 'LD(DE),A', 'DECHL', 'LDBC,(#4A4B)', 'ADDHL,BC',
                 'LDDE,#C74F', 'LDA,#8', 'LDC,#FF', 'LDI', 'LDI', 'DECDE', 'DECDE',
                 'DECD', 'DECHL', 'DECHL', 'LDBC,(#4A4B)', 'ADDHL,BC', 'DECA',
                 'JRNZ,#49E7', 'LDDE,#C72F', 'LDI', 'LDI', 'RET'],
        0x4A00: ['PUSHDE'] + ['LDI'] * 32 + ['POPDE', 'DECD', 'LDBC,#0',
                 'ADDHL,BC', 'DECA', 'JRNZ,#4A00', 'RET'],
        0x46EE: ['LDA,#D', 'CALL#4FB1', 'LDE,(IX+#B)', 'LDD,(IX+#C)', 'LDA,(IX+#13)',
                 'ORA', 'JRZ,#470B', 'LDC,(IX+#7)', 'LDB,#0', 'DECC', 'EXDE,HL',
                 'ORA', 'SBCHL,BC', 'LDD,H', 'LDE,L', 'LDL,E', 'LDA,#49', 'ADDA,D',
                 'LDH,A', 'LDA,(IX+#16)', 'LDC,A', 'LDA,(#4A59)', 'ADDA,C', 'LDC,A',
                 'LDA,(IX+#9)', 'ADDA,C', 'LD(#4740),A', 'LDA,C', 'CP#B2', 'CALLZ,#4744',
                 "EXAF,AF'", 'LDB,(IX+#7)', 'LDC,#FF', 'LDI', 'DJNZ#472C',
                 'LDA,(#4A4B)', 'SUB(IX+#7)', 'LDC,A', 'LDB,#0', 'EXDE,HL',
                 'ADDHL,BC', 'EXDE,HL', 'ADDHL,BC', "EXAF,AF'", 'INCA', 'CP#0',
                 'JRC,#4721', 'RET'],
        0x4744: ["EXAF,AF'", 'LDBC,(#4A4B)', 'ADDHL,BC', 'LDH,#C0', 'LDA,#E',
                 'CALL#4FB1', "EXAF,AF'", 'RET'],
    }
    # Проверка всех инструкций рисователей и писателя изменяемого межстрочного пропуска.
    for entry, expected in sequences.items():
        start = positions[entry]
        assert [operation for pc, operation in instructions[start:start + len(expected)]] == expected
    full_row_sites = list(range(0x4A01, 0x4A40, 2))
    gap_sites = [0x49D6, 0x49E7, 0x49E9, 0x49FB, 0x49FD]
    restore_sites = [0x472C]
    all_sites = {pc for pc, operation in instructions if operation == 'LDI'}
    assert all_sites == set(full_row_sites + gap_sites + restore_sites) and len(all_sites) == 38
    watched = ({base + offset for base in (0x4842, 0x4895) for offset in (8, 10)}
               if watched_addresses is None else set(watched_addresses))
    source_min, source_max, destination_min, destination_max = 65536, 0, 65536, 0
    windows = 0
    # Расчёт границ всех 708 окон по исходным строкам, включая два столбца между индикаторами.
    for view_y in range(12):
        for view_x in range(59):
            transferred = 0
            for y in range(192):
                first, count = (15, 2) if 15 <= y <= 24 else (0, 32)
                source = 0x7700 + 92 * (view_y + 191 - y) + view_x + first
                destination = 0xC000 + ((y & 0xC0) << 5) + ((y & 7) << 8) + ((y & 0x38) << 2) + first
                assert not watched.intersection(range(source, source + count))
                assert not watched.intersection(range(destination, destination + count))
                source_min, source_max = min(source_min, source), max(source_max, source + count - 1)
                destination_min, destination_max = min(destination_min, destination), max(destination_max, destination + count - 1)
                transferred += count
            assert transferred == 5844
            windows += 1
    assert (source_min, source_max, destination_min, destination_max) == (0x7700, 0xBFF1, 0xC000, 0xD7FF)
    restore_rows = []
    # Границы любой ненулевой строки шириной до 92 байтов, целиком помещённой в сцене.
    for y in range(203):
        page = 13 if y < 178 else 14
        source = 0xC000 + 92 * y if y < 178 else 0xC054 + 92 * (y - 178)
        destination = 0x7700 + 92 * y
        assert not watched.intersection(range(source, source + 92))
        assert not watched.intersection(range(destination, destination + 92))
        if y == 178:
            # Переключение сохраняет столбец для каждого допустимого X, даже после переноса через FFFF.
            for x in range(92):
                assert 0xC000 | ((0xC000 + 178 * 92 + x + 92) & 255) == source + x
        restore_rows.append(dict(row=y, source_page=page, source_start=source,
                                 source_end_exclusive=source + 92, destination_start=destination,
                                 destination_end_exclusive=destination + 92))
    assert len(all_sites | set(loop_transfers['all_original_LDIR_sites'])) == 50
    return dict(full_row_LDI_sites=full_row_sites, meter_gap_LDI_sites=gap_sites,
                restore_LDI_sites=restore_sites, all_original_LDI_sites=sorted(all_sites),
                all_original_block_sites_classified_under_stated_contracts=True,
                all_original_block_sites_count=50, viewport_cases=windows, viewport_bytes_per_case=5844,
                viewport_source_min=source_min, viewport_source_max_inclusive=source_max,
                viewport_destination_min=destination_min, viewport_destination_max_inclusive=destination_max,
                requires_original_RowBytes_92_and_AdvanceSource_60=True,
                requires_ViewColumn_7700_plus_0_to_58_and_VerticalOffset_0_to_11=True,
                restore_row_domains=restore_rows, restore_max_source_page_13=0xFFF7,
                restore_max_source_page_14=0xC94F, restore_destination_max=0xBFF3,
                requires_restore_width_1_to_92_and_X_plus_width_at_most_92=True,
                requires_restore_start_row_0_to_178_and_end_exclusive_at_most_203=True,
                requires_correct_PreviousAddress_PreviousY_and_SpriteYBias_relation=True,
                original_callers_establish_all_contracts_globally=False,
                other_indirect_operations_exhausted=False, global_unusedness_proved=False,
                CPU_execution=False, assembly_executed=False)


def inspect_other_indirect_contexts(instructions, other_sites, fixed_transfers, *, watched_addresses=None):
    """Полная привязка остальных косвенных операций к модулям и шестнадцать локальных адресных областей."""
    regions = []
    start = None
    for line in DRIVER.read_text(encoding='utf-8').splitlines():
        if match := re.search(r'\bdisp #([0-9A-F]+)', line):
            start = int(match[1], 16)
        if match := re.search(r'\binclude "([^"]+)"', line):
            assert start is not None
            path = (DRIVER.parent / match[1]).resolve().relative_to(ROOT).as_posix()
            assert (ROOT / path).is_file()
            regions.append((start, path))
    assert all(a[0] < b[0] for a, b in zip(regions, regions[1:]))
    groups = {}
    for row in other_sites:
        owners = [path for i, (start, path) in enumerate(regions)
                  if start <= row['pc'] < (regions[i + 1][0] if i + 1 < len(regions) else ORIGIN + PHYSICAL_SIZE)]
        assert len(owners) == 1, row
        groups.setdefault(owners[0], []).append(row)
    assert len(other_sites) == 80 and len(groups) == 22
    positions = {pc: index for index, (pc, operation) in enumerate(instructions)}
    sequences = {
        0x4012: ['LDA,(#5F5E)', 'LDE,A', 'LDD,#0', 'LDHL,#5018', 'ADDHL,DE',
                 'ADDHL,DE', 'LDE,(HL)', 'INCHL', 'LDD,(HL)'],
        0x41DB: ['LDHL,#4A53', 'CP(HL)', 'JRC,#41E2', 'LDA,(HL)'],
        0x46C4: ['LDHL,#7600', 'LDA,L', 'LDD,A'] + ['RLA', 'RRD'] * 8
                 + ['LD(HL),D', 'INCL', 'JRNZ,#46C7', 'RET'],
        0x48EB: ['LDHL,#4A4F', 'CP(HL)'],
        0x48F8: ['LDHL,#4A53', 'CP(HL)'],
        0x4A85: ['LDHL,#4C8A', 'DEC(HL)'],
        0x4CF2: ['LDHL,#4FA7', 'CP(HL)'],
        0x4D21: ['LDHL,#4FA8', 'CP(HL)'],
        0x5006: ['LDL,A', 'LDH,#0', 'LDDE,#5014', 'ADDHL,DE', 'LDA,(HL)'],
    }
    for entry, expected in sequences.items():
        start = positions[entry]
        assert [operation for pc, operation in instructions[start:start + len(expected)]] == expected
    # Расчёт адресов первоначальных заполнителей из уже проверенных подготовок LDIR.
    assert fixed_transfers['checked_LDIR_sites'] == 8
    single = {0x407D: 0xC000, 0x4084: 0xD800, 0x40B8: 0x5E00,
              0x41DE: 0x4A53, 0x41E1: 0x4A53, 0x48EE: 0x4A4F, 0x48FB: 0x4A53,
              0x4A88: 0x4C8A, 0x4CA2: 0xD840, 0x4CAF: 0xD851,
              0x4CF5: 0x4FA7, 0x4D24: 0x4FA8}
    domains = {pc: [address] for pc, address in single.items()}
    # Таблицы выбора имеют байтовые индексы, даже вне штатных 0..2 и 0..3 эти чтения выше записей бойцов.
    domains[0x401D] = [0x5018 + 2 * index for index in range(256)]
    domains[0x401F] = [0x5019 + 2 * index for index in range(256)]
    domains[0x500D] = list(range(0x5014, 0x5114))
    domains[0x46E9] = list(range(0x7600, 0x7700))
    watched = ({base + offset for base in (0x4842, 0x4895) for offset in (8, 10)}
               if watched_addresses is None else set(watched_addresses))
    site_pcs = {row['pc'] for row in other_sites}
    assert len(domains) == 16 and set(domains) <= site_pcs
    for addresses in domains.values():
        assert not watched.intersection(addresses)
    return dict(module_groups=[dict(source=path, sites=sites) for path, sites in groups.items()],
                other_indirect_sites_count=80, module_count=22,
                locally_derived_domains=[dict(pc=pc, addresses=addresses) for pc, addresses in sorted(domains.items())],
                locally_derived_sites_count=16, remaining_sites=sorted(site_pcs - set(domains)),
                remaining_sites_count=64, checked_sequences=sequences,
                table_address_bounds_cover_all_256_byte_indices=True,
                invalid_table_indices_not_declared_valid_hardware_modes_or_sprites=True,
                exclusion_requires_execution_through_stated_original_preparations=True,
                arbitrary_entries_patches_stack_and_DOS_effects_exhausted=False,
                global_unusedness_proved=False, CPU_execution=False, assembly_executed=False)


def inspect_input_address_domains(raw, instructions, other_contexts, *, watched_addresses=None):
    """Адресные надмножества чтений клавиш и правил без зависимости от значений входных битов."""
    positions = {pc: index for index, (pc, operation) in enumerate(instructions)}
    sequences = {
        0x4439: ['LDHL,#1E', 'LDA,(IX+#0)', 'ORA', 'JRZ,#4445', 'LDHL,#2D',
                 'LDD,IXH', 'LDE,IXL', 'ADDHL,DE', 'LDA,#5', 'LDE,#1', "EXAF,AF'",
                 'LDC,(HL)', 'INCHL', 'LDB,(HL)', 'INCHL', 'INA,(C)', 'AND(HL)',
                 'INCHL', 'JRNZ,#4460', 'LDA,E', 'OR(IX+#49)', 'LD(IX+#49),A',
                 'SLAE', "EXAF,AF'", 'DECA', 'JRNZ,#444E', 'LDHL,#3C',
                 'LDD,IXH', 'LDE,IXL', 'ADDHL,DE', 'LDA,#4', 'LDE,#1', "EXAF,AF'",
                 'LDC,(HL)', 'INCHL', 'LDB,(HL)', 'INCHL', 'INA,(C)', 'AND(HL)',
                 'INCHL', 'JRNZ,#4484', 'LDA,E', 'OR(IX+#4A)', 'LD(IX+#4A),A',
                 'SLAE', "EXAF,AF'", 'DECA', 'JRNZ,#4472', 'RET'],
        0x448B: ['LDE,(IX+#4B)', 'LDD,(IX+#4C)', 'LDC,(IX+#49)', 'LDB,(IX+#4A)',
                 'LDA,(IX+#4E)', 'CPB', 'JRNZ,#44A4', 'XORA', 'LD(IX+#4A),A',
                 'LDB,A', 'JR#44A7', 'LD(IX+#4E),B', 'XORA', 'LD(IX+#49),A',
                 'LD(IX+#4A),A', 'LDA,(IX+#5)', 'LDL,A', 'LDH,#0', 'ADDHL,HL',
                 'ADDHL,DE', 'LDE,(HL)', 'INCHL', 'LDD,(HL)', 'LDH,D', 'LDL,E',
                 'LDA,(HL)', 'ORA', 'RETZ', 'INCHL', "EXAF,AF'", 'LDA,C',
                 'AND(HL)', 'INCHL', 'XOR(HL)', 'JRNZ,#44CF', 'INCHL', 'LDA,B',
                 'AND(HL)', 'INCHL', 'XOR(HL)', 'JRZ,#44D8', 'DECHL', 'DECHL',
                 'INCHL', 'INCHL', 'INCHL', 'INCHL', "EXAF,AF'", 'DECA',
                 'JRNZ,#44BF', 'RET', 'INCHL', 'LDA,(HL)', 'LD(IX+#5),A', 'RET'],
    }
    for entry, expected in sequences.items():
        start = positions[entry]
        assert [operation for pc, operation in instructions[start:start + len(expected)]] == expected
    domains = {pc: set() for pc in (0x444F, 0x4451, 0x4455, 0x4473, 0x4475, 0x4479,
                                   0x44B6, 0x44B8, 0x44BB, 0x44C1, 0x44C3, 0x44C8, 0x44CA, 0x44D9)}
    # Расчёт трёх байтов каждой клавиши, ветвь нажатия не меняет продвижение HL.
    for base in (0x4842, 0x4895):
        assert int.from_bytes(raw[base + 0x4B - ORIGIN:base + 0x4D - ORIGIN], 'little') == 0x44DE
        for offset in (0x1E, 0x2D):
            for key in range(5):
                for field, pc in enumerate((0x444F, 0x4451, 0x4455)):
                    domains[pc].add(base + offset + 3 * key + field)
        for key in range(4):
            for field, pc in enumerate((0x4473, 0x4475, 0x4479)):
                domains[pc].add(base + 0x3C + 3 * key + field)
    blocks = {}
    actions = []
    for action in range(36):
        entry = 0x44DE + 2 * action
        target = int.from_bytes(raw[entry - ORIGIN:entry + 2 - ORIGIN], 'little')
        assert 0x4526 <= target < 0x4617
        count = raw[target - ORIGIN]
        assert target + 1 + count * 5 <= 0x4617
        actions.append(dict(action=action, pointer_address=entry, block=target))
        domains[0x44B6].add(entry)
        domains[0x44B8].add(entry + 1)
        domains[0x44BB].add(target)
        blocks[target] = count
        for index in range(count):
            first = target + 1 + 5 * index
            for field, pc in enumerate((0x44C1, 0x44C3, 0x44C8, 0x44CA, 0x44D9)):
                domains[pc].add(first + field)
            assert raw[first + 4 - ORIGIN] < 36
    # Проверка непрерывной физической раскладки блоков, без включения следующих нулей и IRQ-стека.
    cursor = 0x4526
    for target, count in sorted(blocks.items()):
        assert target == cursor
        cursor += 1 + 5 * count
    assert cursor == 0x4617 and len(blocks) == 11 and sum(blocks.values()) == 46
    watched = ({base + offset for base in (0x4842, 0x4895) for offset in (8, 10)}
               if watched_addresses is None else set(watched_addresses))
    for addresses in domains.values():
        assert addresses and not watched.intersection(addresses)
    previous = {row['pc'] for row in other_contexts['locally_derived_domains']}
    assert not previous.intersection(domains)
    remaining = set(other_contexts['remaining_sites']) - set(domains)
    assert len(remaining) == 50
    return dict(actions=actions, blocks=[dict(address=address, count=count) for address, count in sorted(blocks.items())],
                action_pointer_count=36, unique_block_count=11, physical_rule_count=46,
                rules_physical_end_exclusive=cursor, checked_sequences=sequences,
                site_address_supersets=[dict(pc=pc, addresses=sorted(addresses)) for pc, addresses in domains.items()],
                newly_classified_sites=14, combined_classified_nonblock_sites=len(previous | set(domains)),
                remaining_nonblock_sites=sorted(remaining), remaining_nonblock_sites_count=50,
                requires_IX_at_original_fighter_base=True, requires_Rules_44DE_and_Request_0_to_35=True,
                all_rule_output_actions_below_36=True, input_bits_do_not_change_address_bounds=True,
                every_listed_address_claimed_reachable=False, all_Request_writers_closed_globally=False,
                arbitrary_indirect_writers_to_rules_excluded=False,
                global_unusedness_proved=False, CPU_execution=False, assembly_executed=False)


def inspect_BAR_address_domains(raw, instructions, input_contexts, *, watched_addresses=None):
    """Заголовки исходного BAR и адреса его полей при любом байтовом индексе шага."""
    from FighterAssetData import parse

    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_text(encoding='utf-8'))
    entry = next(row for row in manifest['entries'] if row['slot'] == 39)
    catalogue = disk[39 * 16:40 * 16]
    assert catalogue[:9] == b'BAR     C'
    length = int.from_bytes(catalogue[11:13], 'little')
    disk_offset = (catalogue[15] * 16 + catalogue[14]) * 256
    assert (length, disk_offset) == (entry['length'], entry['offset'])
    bar = disk[disk_offset:disk_offset + length]
    assert bar == (ROOT / 'Tools/Disasm/Extracted/Active/39_BAR.C.bin').read_bytes()
    source_bar, labels = parse((ROOT / 'Source/Resources/39_BAR/PoseSequences.asm').read_text(encoding='utf-8'))
    assert source_bar == bar and length == 0xC04
    pointers = [int.from_bytes(bar[2 * action:2 * action + 2], 'little') for action in range(36)]
    groups = []
    cursor = 72
    while cursor < len(bar):
        count, flags, repeat, next_action = bar[cursor:cursor + 4]
        end = cursor + 4 + 14 * count
        assert count > 0 and flags in (0, 0x40) and end <= len(bar)
        assert next_action < 36 and (not flags & 0x40 or repeat < count)
        groups.append(dict(offset=cursor, count=count, end_exclusive=end, flags=flags,
                           repeat=repeat, next_action=next_action))
        cursor = end
    assert cursor == len(bar) and len(groups) == 37 and sum(group['count'] for group in groups) == 204
    assert len(set(pointers)) == 36 and set(pointers) <= {group['offset'] for group in groups}
    positions = {pc: index for index, (pc, operation) in enumerate(instructions)}
    sequences = {
        0x42C8: ["EXAF,AF'", 'LDE,(IX+#D)', 'LDD,(IX+#E)', 'EXDE,HL', 'PUSHHL',
                 'LDE,A', 'LDD,#0', 'ADDHL,DE', 'ADDHL,DE', 'LDE,(HL)', 'INCHL',
                 'LDD,(HL)', 'POPHL', 'ADDHL,DE', 'LDA,(HL)', 'INCHL', 'LD(IX+#18),A',
                 'LDA,(HL)', 'INCHL', 'LD(IX+#1D),A', 'LDA,(HL)', 'INCHL', 'LD(IX+#48),A',
                 'LDA,(HL)', 'INCHL', 'LD(IX+#4F),A', 'LDD,H', 'LDE,L', 'LD(IX+#19),E',
                 'LD(IX+#1A),D', 'LD(IX+#F),B', 'XORA', 'LD(IX+#4D),A', 'JR#4309'],
        0x4309: ['LDE,(IX+#F)', 'LDD,#0', 'SLAE', 'RLD', 'LDH,D', 'LDL,E',
                 'ADDHL,HL', 'ADDHL,HL', 'ADDHL,HL', 'ORA', 'SBCHL,DE',
                 'LDE,(IX+#19)', 'LDD,(IX+#1A)', 'ADDHL,DE', 'LDA,(HL)', 'INCHL',
                 'LD(IX+#10),A', 'LDC,(HL)', 'INCHL', 'LDB,(HL)', 'INCHL', 'PUSHHL',
                 'LD(IX+#50),C', 'LD(IX+#51),B', 'LDA,(IX+#14)', 'LDL,A', 'LDH,#0',
                 'CALL#440B', 'LDA,(#4A57)', 'ADDA,#3', 'CPL', 'JPNC,#43BD',
                 'ADDA,#18', 'CPL', 'JPC,#43E4', 'LDA,L', 'LD(IX+#14),A',
                 'POPHL', 'LDC,(HL)', 'INCHL', 'LDB,(HL)', 'INCHL', 'PUSHHL',
                 'LDA,(IX+#15)', 'LDL,A', 'LDH,#0', 'ADDHL,BC', 'LDA,L', 'LD(IX+#15),A',
                 'POPHL', 'LDC,(HL)', 'INCHL', 'LDB,(HL)', 'INCHL', 'PUSHHL',
                 'LDA,(IX+#14)', 'LDL,A', 'LDH,#0', 'CALL#440B', 'LDA,L', 'LD(IX+#1B),A',
                 'POPHL', 'LDC,(HL)', 'INCHL', 'LDB,(HL)', 'INCHL', 'PUSHHL',
                 'LDA,(IX+#15)', 'LDL,A', 'LDH,#0', 'ADDHL,BC', 'LDA,L', 'LD(IX+#1C),A',
                 'POPHL', 'LDA,(HL)', 'INCHL', 'LD(IX+#17),A', 'LDE,(HL)', 'INCHL',
                 'LDD,(HL)', 'INCHL', 'LD(IX+#1),E', 'LD(IX+#2),D', 'LDA,(HL)',
                 'INCHL', 'LD(IX+#11),A', 'LDA,(HL)', 'INCHL', 'LD(IX+#12),A',
                 'LDA,(IX+#1C)', 'LDHL,#4A59', 'ADDA,(HL)', 'LDDE,(#4A4B)', 'CALL#502D',
                 'LDE,(IX+#1B)', 'LDD,#0', 'ADDHL,DE', 'LDDE,#7700', 'ADDHL,DE',
                 'LDD,H', 'LDE,L', 'LD(IX+#3),E', 'LD(IX+#4),D', 'RET'],
    }
    for start_pc, expected in sequences.items():
        start = positions[start_pc]
        assert [operation for pc, operation in instructions[start:start + len(expected)]] == expected
    # Проверка регистра D отличает удвоение индекса от обмена полубайтами через память.
    assert raw[0x4310 - ORIGIN:0x4312 - ORIGIN] == bytes.fromhex('CB12')
    for record, base in ((0x4842, 0xC000), (0x4895, 0xD000)):
        assert int.from_bytes(raw[record + 13 - ORIGIN:record + 15 - ORIGIN], 'little') == base
    fields = [0x4321, 0x4326, 0x4328, 0x434E, 0x4350, 0x435F, 0x4361,
              0x4372, 0x4374, 0x4383, 0x4388, 0x438A, 0x4392, 0x4397]
    classified = {0x42D6, 0x42D8, 0x42DB, 0x42E0, 0x42E5, 0x42EA, 0x43A2} | set(fields)
    watched = ({base + offset for base in (0x4842, 0x4895) for offset in (8, 10)}
               if watched_addresses is None else set(watched_addresses))
    step_min, step_max, starts_checked = 65536, 0, 0
    for base in (0xC000, 0xD000):
        # Заголовки выбираются только исходными 36 указателями, относительное сложение не переполняется.
        assert not watched.intersection(range(base, base + 72))
        for pointer in pointers:
            assert base + pointer + 4 <= 65536
            assert not watched.intersection(range(base + pointer, base + pointer + 4))
        for group in groups:
            first = base + group['offset'] + 4
            for index in range(256):
                address = first + 14 * index
                assert address + 14 <= 65536
                assert not watched.intersection(range(address, address + 14))
                step_min, step_max = min(step_min, address), max(step_max, address + 13)
                starts_checked += 1
    assert (step_min, step_max, starts_checked) == (0xC04C, 0xE9F5, 18944)
    assert not watched.intersection({0x4A59})
    remaining = set(input_contexts['remaining_nonblock_sites']) - classified
    assert len(classified) == 21 and classified <= set(input_contexts['remaining_nonblock_sites'])
    assert len(remaining) == 29
    return dict(BAR_disk_offset=disk_offset, BAR_length=length, BAR_sha256=sha256(bar).hexdigest(),
                extracted_and_physical_structured_source_match_original_disk=True,
                action_pointers=pointers, groups=groups, physical_group_count=37, physical_step_count=204,
                unindexed_physical_groups=sorted({group['offset'] for group in groups} - set(pointers)),
                checked_sequences=sequences, per_step_field_sites=[dict(pc=pc, field_offset=i) for i, pc in enumerate(fields)],
                group_pointer_sites=[0x42D6, 0x42D8], group_field_sites=[0x42DB, 0x42E0, 0x42E5, 0x42EA],
                SpriteYBias_site=0x43A2, SpriteYBias_address=0x4A59,
                required_BAR_bases=[0xC000, 0xD000], required_header_Request_range=[0, 35],
                required_Steps_from_original_group_headers=True, all_byte_StepIndex_values=256,
                step_starts_checked=starts_checked, step_field_address_min=step_min, step_field_address_max=step_max,
                out_of_group_indices_not_claimed_valid_steps=True, requires_valid_saved_pointer_stack_and_returning_helpers=True,
                all_next_actions_below_36=True, all_enabled_repeat_indices_within_group=True,
                newly_classified_sites=21, combined_classified_nonblock_sites=51,
                remaining_nonblock_sites=sorted(remaining), remaining_nonblock_sites_count=29,
                unindexed_group_runtime_reachability_proved=False, all_callers_establish_preconditions_globally=False,
                global_unusedness_proved=False, CPU_execution=False, assembly_executed=False)


def inspect_fighter_draw_domains(raw, instructions, BAR_contexts, row_contexts, *, watched_addresses=None):
    """Области масок и рабочего растра при исходной геометрии кадров и байтовых координатах."""
    from FighterAssetData import original, decode

    bar, banks = original()
    assert sha256(bar).hexdigest() == BAR_contexts['BAR_sha256']
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    resources = []
    for index, bank in enumerate(banks):
        slot = 40 + index
        catalogue = disk[16 * slot:16 * (slot + 1)]
        assert catalogue[:9] == (f'BD{index}'.ljust(8) + 'C').encode('ascii')
        length = int.from_bytes(catalogue[11:13], 'little')
        offset = (catalogue[15] * 16 + catalogue[14]) * 256
        assert bank == disk[offset:offset + length]
        resources.append(dict(BD=index, disk_offset=offset, logical_length=length, sha256=sha256(bank).hexdigest()))
    pointers, groups, sprites, ends = decode(bar, banks)
    assert len(sprites) == 56
    positions = {pc: index for index, (pc, operation) in enumerate(instructions)}
    sequences = {
        0x4753: ['LDA,(IX+#17)', 'CALL#5006', 'LDA,(IX+#0)', 'LD(IX+#13),A', 'ORA',
                 'JRZ,#47B2', 'LDA,(IX+#1)', 'LDL,A', 'LDA,(IX+#2)', 'LDH,A', 'LDD,#76',
                 'EXX', 'LDA,(IX+#3)', 'LDL,A', 'LD(IX+#B),A', 'LDA,(IX+#4)', 'LDH,A',
                 'LD(IX+#C),A', 'LDA,(IX+#1C)', 'LD(IX+#16),A', 'LDA,(IX+#11)',
                 'LD(IX+#7),A', 'LDA,(IX+#12)', 'LD(IX+#9),A', "EXAF,AF'", 'LDB,(IX+#11)',
                 'LDA,(HL)', 'EXX', 'LDC,A', 'LDE,(HL)', 'INCHL', 'LDA,(DE)', 'ANDC',
                 'LDC,A', 'LDE,(HL)', 'INCHL', 'LDA,(DE)', 'ORC', 'EXX', 'LD(HL),A',
                 'DECHL', 'DJNZ#4791', 'LDBC,(#4A4B)', 'ADDHL,BC', 'LDC,(IX+#11)',
                 'LDB,#0', 'ADDHL,BC', "EXAF,AF'", 'DECA', 'JRNZ,#478D', 'RET',
                 'LDE,(IX+#1)', 'LDD,(IX+#2)', 'LDA,(IX+#3)', 'LD(IX+#B),A', 'LDL,A',
                 'LDA,(IX+#4)', 'LD(IX+#C),A', 'LDH,A', 'EXDE,HL', 'LDA,(IX+#1C)',
                 'LD(IX+#16),A', 'LDA,(IX+#11)', 'LD(IX+#7),A', 'LDA,(IX+#12)',
                 'LD(IX+#9),A', "EXAF,AF'", 'LDB,(IX+#11)', 'LDA,(DE)', 'AND(HL)',
                 'INCHL', 'OR(HL)', 'INCHL', 'LD(DE),A', 'INCDE', 'DJNZ#47DD',
                 'EXDE,HL', 'LDBC,(#4A4B)', 'ADDHL,BC', 'LDC,(IX+#11)', 'LDB,#0',
                 'ORA', 'SBCHL,BC', 'EXDE,HL', "EXAF,AF'", 'DECA', 'JRNZ,#47D9', 'RET'],
        0x43BD: ["EXAF,AF'", 'LDA,(#503E)', 'XORIXL', 'LDE,A', 'LDA,(#503F)', 'XORIXH',
                 'LDD,A', "EXAF,AF'", 'LDA,L', 'ADDA,#17', 'LDHL,#14', 'ADDHL,DE', 'CP(HL)'],
        0x43E4: ["EXAF,AF'", 'LDA,(#503E)', 'XORIXL', 'LDE,A', 'LDA,(#503F)', 'XORIXH',
                 'LDD,A', "EXAF,AF'", 'LDA,L', 'SUB#17', 'LDHL,#14', 'ADDHL,DE', 'CP(HL)'],
    }
    for pc, expected in sequences.items():
        start = positions[pc]
        assert [operation for address, operation in instructions[start:start + len(expected)]] == expected
    watched = ({base + offset for base in (0x4842, 0x4895) for offset in (8, 10)}
               if watched_addresses is None else set(watched_addresses))
    rows = []
    work_min, work_max = 65536, 0
    # Предельные координаты FrameDest равны 7700 и 7700+92*255+255, отдельного перебора их значений нет.
    for bank, offset, width, height in sprites:
        source_start, source_end = 0xC000 + offset, 0xC000 + offset + 2 * width * height
        assert 0xC000 <= source_start < source_end <= 65536
        assert not watched.intersection(range(source_start, source_end))
        lower = 0x7700 - (width - 1)
        upper = 0x7700 + 92 * 255 + 255 + 92 * (height - 1) + width - 1
        assert 0 <= lower <= upper < 65536
        assert not watched.intersection(range(lower, upper + 1))
        work_min, work_max = min(work_min, lower), max(work_max, upper)
        rows.append(dict(BD=bank, source_start=source_start, source_end_exclusive=source_end,
                         width=width, height=height, conservative_work_min=lower, conservative_work_max=upper))
    assert (work_min, work_max) == (0x76F4, 0xF908)
    assert not watched.intersection(range(0x7600, 0x7700))
    # Маска XOR 00D7 меняет местами исходные начала записей, поле PositionX имеет смещение 14.
    opponent_addresses = sorted((base ^ 0x00D7) + 0x14 for base in (0x4842, 0x4895))
    assert opponent_addresses == [0x4856, 0x48A9] and not watched.intersection(opponent_addresses)
    assert row_contexts['viewport_cases'] == 708
    gap_source_min = 0x7700 + 92 * 167 + 15
    gap_source_max = 0x7700 + 92 * (11 + 176) + 58 + 16
    assert row_contexts['viewport_source_min'] <= gap_source_min <= gap_source_max <= row_contexts['viewport_source_max_inclusive']
    assert not watched.intersection(range(gap_source_min, gap_source_max + 1))
    classified = {0x4791, 0x4794, 0x4796, 0x4799, 0x479B, 0x479E,
                  0x47DD, 0x47DE, 0x47E0, 0x47E2, 0x43D2, 0x43F9, 0x49D8, 0x49D9}
    remaining = set(BAR_contexts['remaining_nonblock_sites']) - classified
    assert classified <= set(BAR_contexts['remaining_nonblock_sites']) and len(remaining) == 15
    return dict(original_BD_resources=resources, original_sprite_count=len(sprites), sprite_domains=rows,
                checked_sequences=sequences, work_min=work_min, work_max_inclusive=work_max,
                all_byte_DrawX_and_wrapped_DrawY_plus_SpriteYBias_enveloped=True,
                literal_coordinate_combinations_exhausted=False,
                requires_FrameDest_7700_plus_92_times_wrapped_Y_plus_DrawX=True,
                requires_consistent_original_frame_source_width_height_and_BD=True,
                requires_RowBytes_92_and_correct_selected_sprite_page=True,
                out_of_group_BAR_indices_not_covered_by_original_geometry=True,
                mirror_table_addresses=[0x7600, 0x76FF], opponent_X_addresses=opponent_addresses,
                requires_original_IX_bases_and_initialized_opponent_XOR_00D7=True,
                viewport_gap_second_byte_source_min=gap_source_min + 1,
                viewport_gap_second_byte_source_max=gap_source_max,
                viewport_gap_second_byte_destination=0xC070,
                requires_viewport_contract_from_row_block_contexts=True,
                newly_classified_sites=14, combined_classified_nonblock_sites=65,
                remaining_nonblock_sites=sorted(remaining), remaining_nonblock_sites_count=15,
                all_work_rectangles_claimed_within_logical_scene=False,
                all_callers_establish_preconditions_globally=False,
                global_unusedness_proved=False, CPU_execution=False, assembly_executed=False)


def inspect_timer_and_meter_domains(raw, instructions, fighter_contexts=None, *, watched_addresses=None):
    """Области последних пятнадцати неблочных операций, при исходных подготовках указателей."""
    positions = {pc: index for index, (pc, operation) in enumerate(instructions)}
    sequences = {
        0x4A95: ['LDA,(#4C8A)', 'AND#F0', 'LDE,A', 'LDD,#0', 'LDHL,#4B28', 'ADDHL,DE',
                 'ADDHL,DE', 'LDDE,(#4C88)', 'EXDE,HL', 'LDA,#10', 'LDIX,#4C68',
                 'CALL#4AD5', 'LDA,(#4C8A)', 'AND#F', 'SLAA', 'SLAA', 'SLAA', 'SLAA',
                 'LDE,A', 'LDD,#0', 'LDHL,#4B28', 'ADDHL,DE', 'ADDHL,DE', 'LDDE,(#4C88)',
                 'INCDE', 'EXDE,HL', 'LDA,#10', 'LDIX,#4C69', 'CALL#4AD5', 'RET'],
        0x4AD5: ["EXAF,AF'", 'LDA,(HL)', 'LD(IX+#0),A', 'INCIX', 'INCIX', 'LDA,(DE)',
                 'AND(HL)', 'LD(HL),A', 'INCDE', 'LDA,(DE)', 'OR(HL)', 'LD(HL),A',
                 'INCDE', 'LDBC,(#4A4B)', 'ORA', 'SBCHL,BC', "EXAF,AF'", 'DECA', 'JRNZ,#4AD5', 'RET'],
        0x4AF2: ['LDDE,(#4A4B)', 'LDA,(#4A55)', 'ADDA,#BD', 'CALL#502D', 'LDDE,(#4A57)',
                 'ADDHL,DE', 'LDDE,#F', 'ADDHL,DE', 'LD(#4C88),HL', 'RET'],
        0x4B0B: ['LDHL,(#4C88)', 'LDDE,#4C68', 'LDA,#10', "EXAF,AF'", 'LDA,(DE)',
                 'LD(HL),A', 'INCHL', 'INCDE', 'LDA,(DE)', 'LD(HL),A', 'DECHL',
                 'INCDE', 'LDBC,(#4A4B)', 'ORA', 'SBCHL,BC', "EXAF,AF'", 'DECA', 'JRNZ,#4B13', 'RET'],
        0x4CEF: ['LDA,(#4FA9)', 'LDHL,#4FA7', 'CP(HL)', 'RETZ', 'JRC,#4CFA', 'RET',
                 'INCA', 'LD(#4FA9),A', 'LDHL,(#4FAB)', 'LDA,(#4FAF)', 'LDC,A', 'LDB,#8',
                 'LDA,C', 'XOR(HL)', 'LD(HL),A', 'INCH', 'DJNZ#4D07', 'LDA,(#4FAF)',
                 'RRCA', 'LD(#4FAF),A', 'RETNC', 'LDHL,(#4FAB)', 'INCHL', 'LD(#4FAB),HL', 'RET'],
        0x4D1E: ['LDA,(#4FAA)', 'LDHL,#4FA8', 'CP(HL)', 'RETZ', 'JRC,#4D29', 'RET',
                 'INCA', 'LD(#4FAA),A', 'LDHL,(#4FAD)', 'LDB,#8', 'LDA,(#4FB0)', 'LDC,A',
                 'LDA,C', 'XOR(HL)', 'LD(HL),A', 'INCH', 'DJNZ#4D36', 'LDA,(#4FB0)',
                 'RLCA', 'LD(#4FB0),A', 'RETNC', 'LDHL,(#4FAD)', 'DECHL', 'LD(#4FAD),HL', 'RET'],
    }
    for pc, expected in sequences.items():
        start = positions[pc]
        assert [operation for address, operation in instructions[start:start + len(expected)]] == expected
    assert raw[0x4C88 - ORIGIN:0x4C8A - ORIGIN] == bytes(2)
    assert raw[0x4FA9 - ORIGIN:0x4FB1 - ORIGIN] == bytes.fromhex('000040C05FC08001')
    watched = ({base + offset for base in (0x4842, 0x4895) for offset in (8, 10)}
               if watched_addresses is None else set(watched_addresses))
    # Расчёт рамки фона при старшем байте ViewColumn=77 и любых младшем байте и VerticalOffset.
    background_min = 0x7700 + 15
    background_max = 0x7700 + 92 * 255 + 255 + 15
    work_min, work_max = background_min - 92 * 15, background_max + 1
    assert (work_min, work_max) == (0x71AB, 0xD3B3)
    assert not watched.intersection(range(work_min, work_max + 1))
    # Отдельная область восстановления до первой установки Background, исходное слово равно нулю.
    zero_background_addresses = sorted({(column - 92 * row) & 65535 for row in range(16) for column in (0, 1)})
    assert not watched.intersection(zero_background_addresses)
    # Обе полутетрады дают индекс 0..15, исходный десятизначный шрифт занимает только индексы 0..9.
    font_domains = [dict(digit=digit, start=0x4B28 + 32 * digit,
                         end_exclusive=0x4B28 + 32 * (digit + 1)) for digit in range(16)]
    assert not watched.intersection(range(0x4B28, 0x4D28))
    assert not watched.intersection(range(0x4C68, 0x4C88))
    meter_addresses = set()
    cursor_states = []
    # Показанный размер начинается с нуля и растёт лишь при сравнении с большей байтовой целью.
    for side, initial, direction in (('left', 0xC040, 1), ('right', 0xC05F, -1)):
        for shown in range(256):
            cursor = initial + direction * (shown // 8)
            mask = (0x80 >> (shown % 8)) if side == 'left' else (1 << (shown % 8))
            cursor_states.append(dict(side=side, shown=shown, cursor=cursor, mask=mask))
            if shown < 255:
                meter_addresses.update(cursor + 256 * row for row in range(8))
    assert (min(meter_addresses), max(meter_addresses)) == (0xC040, 0xC75F)
    assert not watched.intersection(meter_addresses)
    classified = {0x4AD6, 0x4ADE, 0x4ADF, 0x4AE0, 0x4AE2, 0x4AE3, 0x4AE4,
                  0x4B14, 0x4B15, 0x4B18, 0x4B19, 0x4D08, 0x4D09, 0x4D37, 0x4D38}
    if fighter_contexts is not None:
        assert classified == set(fighter_contexts['remaining_nonblock_sites'])
    return dict(checked_sequences=sequences, classified_sites=sorted(classified),
                timer_background_min=background_min, timer_background_max=background_max,
                timer_work_min=work_min, timer_work_max=work_max,
                requires_timer_RowBytes_92_and_ViewColumn_high_77=True,
                any_byte_VerticalOffset_and_ViewColumn_low_enveloped=True,
                requires_Background_from_formula_or_original_zero=True,
                original_zero_Background_restore_addresses=zero_background_addresses,
                requires_timer_row_count_16_and_original_buffer_4C68=True,
                font_domains_for_all_nibbles=font_domains,
                invalid_BCD_not_claimed_valid_glyphs=True,
                saved_background_buffer=[0x4C68, 0x4C87],
                meter_pixel_min=min(meter_addresses), meter_pixel_max=max(meter_addresses),
                meter_cursor_state_count=len(cursor_states), meter_cursor_states=cursor_states,
                meter_all_byte_target_values_supported_by_monotonic_shown_bound=True,
                requires_original_meter_cursors_masks_and_shown_zero_then_original_updates=True,
                requires_selected_screen_page_7_for_meter_output=True,
                newly_classified_sites=15, combined_classified_nonblock_sites=80,
                remaining_nonblock_sites=[], remaining_nonblock_sites_count=0,
                all_original_nonblock_sites_covered_under_stated_preconditions=True,
                physical_aliases_of_arbitrary_page_mappings_excluded=False,
                all_callers_establish_preconditions_globally=False,
                global_unusedness_proved=False, CPU_execution=False, assembly_executed=False)


def inspect_scene_fields():
    """Проверка прямых обращений к SourceRows и Unknown0B записи сцены."""
    raw = (ARCHIVE / '46_ENGINE.C.sectors.bin').read_bytes()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert raw == disk[DISK_OFFSET:DISK_OFFSET + PHYSICAL_SIZE]
    instructions = []
    count, structured = compare_source(raw, instructions_out=instructions)
    watched = {0x4A51, 0x4A52, 0x4A56}
    matches = []
    for pc, operation in instructions:
        if re.match(r'(?:IN(?:[A-Z],)?|OUT)\(', operation):
            continue
        for match in re.finditer(r'\(#([0-9A-F]+)\)', operation):
            target = int(match[1], 16)
            pair = re.fullmatch(r'LD(?:(?:HL|DE|BC|SP|IX|IY),\(#[0-9A-F]+\)|\(#[0-9A-F]+\),(?:HL|DE|BC|SP|IX|IY))', operation)
            width = 2 if pair else 1
            if watched.intersection(range(target, target + width)):
                matches.append(dict(pc=pc, operation=operation, width=width, target=target))
    assert count == 1325 and not matches
    # Поиск явных указателей внутрь сцены отдельно от абсолютных операндов памяти.
    pointers = [(pc, operation) for pc, operation in instructions
                if (match := re.fullmatch(r'LD(?:HL|DE|BC|IX|IY),#([0-9A-F]+)', operation))
                and 0x4A4B <= int(match[1], 16) < 0x4A5C]
    expected = {
        0x41DB: ('MaxVertical', 0x4A53, ['LDHL,#4A53', 'CP(HL)', 'JRC,#41E2', 'LDA,(HL)']),
        0x439F: ('SpriteYBias', 0x4A59, ['LDHL,#4A59', 'ADDA,(HL)', 'LDDE,(#4A4B)', 'CALL#502D']),
        0x48EB: ('MaxHorizontal', 0x4A4F, ['LDHL,#4A4F', 'CP(HL)', 'RETNC', 'INCA', 'LD(#4A57),A']),
        0x48F8: ('MaxVertical', 0x4A53, ['LDHL,#4A53', 'CP(HL)', 'RETNC', 'INCA', 'LD(#4A55),A']),
    }
    assert {pc for pc, operation in pointers} == set(expected)
    pointer_consumers = []
    for pc, operation in pointers:
        field, address, operations = expected[pc]
        position = next(i for i, item in enumerate(instructions) if item[0] == pc)
        chain = instructions[position:position + len(operations)]
        assert [item[1] for item in chain] == operations
        assert address not in watched
        pointer_consumers.append(dict(load_pc=pc, target=address, field=field,
                                      original_sequence=chain, accesses_are_byte_reads=True))
    # Умножитель заменяет HL нулём, прежний адрес SpriteYBias не становится его входным указателем.
    position = next(i for i, item in enumerate(instructions) if item[0] == 0x502D)
    assert instructions[position:position + 2] == [(0x502D, 'LDB,#8'), (0x502F, 'LDHL,#0')]
    assert raw[0x5039 - ORIGIN:0x503B - ORIGIN] == bytes.fromhex('CB12')
    # Повторное применение проверенных областей таймера к трём байтам записи сцены.
    timer_domains = inspect_timer_and_meter_domains(raw, instructions, watched_addresses=watched)
    timer_sites = {0x4AD6, 0x4ADE, 0x4ADF, 0x4AE0, 0x4AE2, 0x4AE3, 0x4AE4,
                   0x4B14, 0x4B15, 0x4B18, 0x4B19}
    assert timer_sites <= set(timer_domains['classified_sites'])
    # Положительные контроли должны обнаруживать пересечение каждой области таймера.
    rejected_timer_controls = []
    for address in (0x770F, 0x0000, 0x4B28, 0x4C68):
        try:
            inspect_timer_and_meter_domains(raw, instructions, watched_addresses={address})
        except AssertionError:
            rejected_timer_controls.append(address)
        else:
            raise AssertionError(f'Не обнаружено контрольное пересечение таймера #{address:04X}')
    # Исключение обращения к полям сцены всеми исходными блочными операциями при их договорах.
    fixed_blocks = inspect_fixed_block_transfers(instructions, watched_addresses=watched)
    loop_blocks = inspect_loop_block_transfers(raw, instructions, fixed_blocks, watched_addresses=watched)
    row_blocks = inspect_row_block_domains(instructions, loop_blocks, watched_addresses=watched)
    block_sites = set(loop_blocks['all_original_LDIR_sites']) | set(row_blocks['all_original_LDI_sites'])
    assert len(block_sites) == 50
    # Контроль пересечения отдельно для фиксированного, циклического и построчного переноса.
    rejected_block_controls = []
    for kind, address, check in (
        ('fixed', 0xC000, lambda: inspect_fixed_block_transfers(instructions, watched_addresses={0xC000})),
        ('loop', 0x47FA, lambda: inspect_loop_block_transfers(raw, instructions, fixed_blocks,
                                                          watched_addresses={0x47FA})),
        ('rows', 0x7700, lambda: inspect_row_block_domains(instructions, loop_blocks,
                                                        watched_addresses={0x7700})),
    ):
        try:
            check()
        except AssertionError:
            rejected_block_controls.append(dict(kind=kind, address=address))
        else:
            raise AssertionError(f'Не обнаружено контрольное пересечение блочного переноса {kind}')
    # Полный набор неблочных косвенных операций, без смешения портов с памятью.
    other_sites = [dict(pc=pc, operation=operation) for pc, operation in instructions
                   if re.search(r'\((?:HL|DE|BC|SP)\)', operation)
                   and not re.match(r'(?:IN(?:[A-Z],)?|OUT)\(', operation)]
    local_domains = inspect_other_indirect_contexts(instructions, other_sites, fixed_blocks,
                                                   watched_addresses=watched)
    # Контрольные адреса выбирают фиксированное поле и три вида таблиц.
    rejected_local_controls = []
    for address in (0x4A53, 0x5018, 0x5113, 0x7600):
        try:
            inspect_other_indirect_contexts(instructions, other_sites, fixed_blocks,
                                           watched_addresses={address})
        except AssertionError:
            rejected_local_controls.append(address)
        else:
            raise AssertionError(f'Не обнаружено локальное контрольное пересечение #{address:04X}')
    # Исключение чтений таблиц клавиш и правил при исходных базах IX и допустимом Request.
    input_domains = inspect_input_address_domains(raw, instructions, local_domains, watched_addresses=watched)
    # Контроли проверяют адрес клавиши, указатель действия и первый блок правил.
    rejected_input_controls = []
    for address in (0x4860, 0x44DE, 0x4526):
        try:
            inspect_input_address_domains(raw, instructions, local_domains, watched_addresses={address})
        except AssertionError:
            rejected_input_controls.append(address)
        else:
            raise AssertionError(f'Не обнаружено пересечение таблицы ввода #{address:04X}')
    # Проверка областей BAR при исходных базах, заголовках и любом байтовом индексе шага.
    bar_domains = inspect_BAR_address_domains(raw, instructions, input_domains, watched_addresses=watched)
    bar_sites = (set(bar_domains['group_pointer_sites']) | set(bar_domains['group_field_sites'])
                 | {row['pc'] for row in bar_domains['per_step_field_sites']}
                 | {bar_domains['SpriteYBias_site']})
    assert len(bar_sites) == 21
    # Контроли проверяют таблицу указателей, поле шага и отдельное поле смещения строки.
    rejected_bar_controls = []
    for address in (0xC000, 0xC04C, 0x4A59):
        try:
            inspect_BAR_address_domains(raw, instructions, input_domains, watched_addresses={address})
        except AssertionError:
            rejected_bar_controls.append(address)
        else:
            raise AssertionError(f'Не обнаружено пересечение области BAR #{address:04X}')
    # Проверка оставшихся операций рисования и полноты объединения всех косвенных областей.
    draw_domains = inspect_fighter_draw_domains(raw, instructions, bar_domains, row_blocks,
                                               watched_addresses=watched)
    final_domains = inspect_timer_and_meter_domains(raw, instructions, draw_domains, watched_addresses=watched)
    draw_sites = set(bar_domains['remaining_nonblock_sites']) - set(draw_domains['remaining_nonblock_sites'])
    assert len(draw_sites) == 14 and not final_domains['remaining_nonblock_sites']
    groups = [block_sites, {row['pc'] for row in local_domains['locally_derived_domains']},
              {row['pc'] for row in input_domains['site_address_supersets']}, bar_sites,
              draw_sites, set(final_domains['classified_sites'])]
    classified_sites = set().union(*groups)
    original_sites = block_sites | {row['pc'] for row in other_sites}
    assert classified_sites == original_sites and len(classified_sites) == sum(map(len, groups)) == 130
    # Контроли проверяют рабочий растр, таблицу отражения, координату соперника и пиксели полосы.
    rejected_draw_controls = []
    for address, check in (
        (0x7700, lambda: inspect_fighter_draw_domains(raw, instructions, bar_domains, row_blocks,
                                                    watched_addresses={0x7700})),
        (0x7600, lambda: inspect_fighter_draw_domains(raw, instructions, bar_domains, row_blocks,
                                                    watched_addresses={0x7600})),
        (0x4856, lambda: inspect_fighter_draw_domains(raw, instructions, bar_domains, row_blocks,
                                                    watched_addresses={0x4856})),
        (0xC040, lambda: inspect_timer_and_meter_domains(raw, instructions, draw_domains,
                                                       watched_addresses={0xC040})),
    ):
        try:
            check()
        except AssertionError:
            rejected_draw_controls.append(address)
        else:
            raise AssertionError(f'Не обнаружено пересечение области рисования #{address:04X}')
    # Сверка физических смещений всех индексных обращений, отдельно от косвенных HL/DE.
    index_bases = inspect_index_bases(instructions)
    indexed_domains = []
    record_displacements = set()
    for pc, operation in instructions:
        if match := re.search(r'\((IX|IY)\+#([0-9A-F]+)\)', operation):
            displacement = int(match[2], 16)
            assert match[1] == 'IX' and raw[pc - ORIGIN] == 0xDD
            assert raw[pc - ORIGIN + 2] == displacement
            signed = displacement if displacement < 128 else displacement - 256
            if pc == 0x4AD7:
                assert operation == 'LD(IX+#0),A'
                addresses = (index_bases['first_meter_byte_addresses']
                             + index_bases['second_meter_byte_addresses'])
            else:
                assert 0 <= signed <= 0x52
                record_displacements.add(signed)
                addresses = [(base + signed) & 65535 for base in (0x4842, 0x4895)]
            indexed_domains.append(dict(pc=pc, addresses=addresses))
    assert len(indexed_domains) == 127

    def exclude_indexed_targets(targets):
        for domain in indexed_domains:
            assert not set(targets).intersection(domain['addresses'])

    exclude_indexed_targets(watched)
    # Контроли пересечения первой записи, второй записи и буфера цифр.
    rejected_indexed_controls = []
    for address in (0x4842, 0x4895, 0x4C68):
        try:
            exclude_indexed_targets({address})
        except AssertionError:
            rejected_indexed_controls.append(address)
        else:
            raise AssertionError(f'Не обнаружено индексное пересечение #{address:04X}')
    report = dict(passed=True, original_engine_sha256=sha256(raw).hexdigest(), original_disk_offset=DISK_OFFSET,
        original_physical_bytes_matched=True, registered_instructions=count, structured_source_bytes=structured,
        source_rows_address=0x4A51,
        source_rows_original=int.from_bytes(raw[0x4A51 - ORIGIN:0x4A53 - ORIGIN], 'little'),
        unknown_byte_address=0x4A56, unknown_byte_original=raw[0x4A56 - ORIGIN],
        explicit_scene_pointer_loads=len(pointers), explicit_scene_pointer_consumers=pointer_consumers,
        multiply_entry_replaces_HL_at=0x502F, multiply_normalized_RLD_is_register_RL_D_at=0x5039,
        conditional_timer_exclusion=dict(
            watched_addresses=sorted(watched), instruction_sites=sorted(timer_sites),
            working_raster_inclusive=[timer_domains['timer_work_min'], timer_domains['timer_work_max']],
            original_zero_Background_restore_addresses=timer_domains['original_zero_Background_restore_addresses'],
            font_inclusive=[0x4B28, 0x4D27], saved_buffer_inclusive=timer_domains['saved_background_buffer'],
            positive_overlap_controls_rejected=rejected_timer_controls,
            requires_RowBytes_92_ViewColumn_high_77_and_original_16_rows=True,
            requires_Background_from_formula_or_original_zero=True,
            arbitrary_Background_or_direct_entry_excluded=False,
            all_callers_establish_preconditions_globally=False,
            CPU_execution=False),
        conditional_block_exclusion=dict(
            watched_addresses=sorted(watched), instruction_sites=sorted(block_sites),
            fixed_LDIR_sites=fixed_blocks['checked_LDIR_sites'], loop_LDIR_sites=4,
            LDI_sites=len(row_blocks['all_original_LDI_sites']),
            viewport_cases=row_blocks['viewport_cases'],
            viewport_source_inclusive=[row_blocks['viewport_source_min'], row_blocks['viewport_source_max_inclusive']],
            viewport_destination_inclusive=[row_blocks['viewport_destination_min'], row_blocks['viewport_destination_max_inclusive']],
            restore_rows=len(row_blocks['restore_row_domains']),
            positive_overlap_controls_rejected=rejected_block_controls,
            requires_original_prefixes_counters_step_and_stack=True,
            requires_selectors_preserve_HL_DE_BC_and_DOS_return=True,
            requires_valid_viewport_and_restore_rectangle=True,
            all_callers_establish_preconditions_globally=False,
            DOS_internal_accesses_and_physical_bank_aliases_exhausted=False,
            CPU_execution=False),
        conditional_local_indirect_exclusion=dict(
            watched_addresses=sorted(watched),
            domains=[dict(pc=row['pc'], address_count=len(row['addresses']),
                          min=min(row['addresses']), max_inclusive=max(row['addresses']))
                     for row in local_domains['locally_derived_domains']],
            classified_sites=local_domains['locally_derived_sites_count'],
            table_address_bounds_cover_all_256_byte_indices=True,
            positive_overlap_controls_rejected=rejected_local_controls,
            requires_original_prefixes_and_fixed_transfer_preparations=True,
            invalid_indices_not_claimed_valid_modes_or_sprites=True,
            all_callers_establish_preconditions_globally=False,
            arbitrary_entries_and_mutated_operands_exhausted=False,
            CPU_execution=False),
        conditional_input_exclusion=dict(
            watched_addresses=sorted(watched),
            domains=[dict(pc=row['pc'], address_count=len(row['addresses']),
                          min=min(row['addresses']), max_inclusive=max(row['addresses']))
                     for row in input_domains['site_address_supersets']],
            classified_sites=input_domains['newly_classified_sites'],
            action_pointer_count=input_domains['action_pointer_count'],
            unique_rule_blocks=input_domains['unique_block_count'],
            physical_rule_count=input_domains['physical_rule_count'],
            positive_overlap_controls_rejected=rejected_input_controls,
            requires_IX_at_original_fighter_base=True,
            requires_original_Rules_44DE_Request_0_to_35_and_unmodified_rule_data=True,
            input_bits_do_not_change_address_bounds=True,
            all_Request_writers_closed_globally=False,
            arbitrary_indirect_writers_to_rules_excluded=False,
            CPU_execution=False),
        conditional_BAR_exclusion=dict(
            watched_addresses=sorted(watched), instruction_sites=sorted(bar_sites),
            BAR_sha256=bar_domains['BAR_sha256'], BAR_length=bar_domains['BAR_length'],
            physical_group_count=bar_domains['physical_group_count'],
            physical_step_count=bar_domains['physical_step_count'],
            checked_step_starts=bar_domains['step_starts_checked'],
            step_field_inclusive=[bar_domains['step_field_address_min'], bar_domains['step_field_address_max']],
            required_BAR_bases=bar_domains['required_BAR_bases'],
            required_header_Request_range=bar_domains['required_header_Request_range'],
            SpriteYBias_address=bar_domains['SpriteYBias_address'],
            positive_overlap_controls_rejected=rejected_bar_controls,
            requires_Steps_from_original_group_headers_and_unmodified_BAR=True,
            requires_valid_saved_pointer_stack_and_returning_helpers=True,
            all_byte_StepIndex_values=256,
            out_of_group_indices_not_claimed_valid_steps=True,
            all_callers_establish_preconditions_globally=False,
            CPU_execution=False),
        conditional_draw_and_meter_exclusion=dict(
            draw_instruction_sites=sorted(draw_sites),
            meter_instruction_sites=sorted(set(final_domains['classified_sites']) - timer_sites),
            original_sprite_count=draw_domains['original_sprite_count'],
            BD_resources=draw_domains['original_BD_resources'],
            work_raster_inclusive=[draw_domains['work_min'], draw_domains['work_max_inclusive']],
            meter_pixels_inclusive=[final_domains['meter_pixel_min'], final_domains['meter_pixel_max']],
            positive_overlap_controls_rejected=rejected_draw_controls,
            requires_consistent_original_sprite_source_width_height_BD_and_RowBytes_92=True,
            requires_FrameDest_from_original_coordinate_formula=True,
            requires_original_IX_and_opponent_XOR=True,
            requires_original_meter_cursors_masks_and_monotonic_shown=True,
            all_callers_establish_preconditions_globally=False,
            zero_width_and_mutated_geometry_excluded=False,
            CPU_execution=False),
        conditional_indirect_site_coverage=dict(
            original_sites=sorted(original_sites), classified_sites=sorted(classified_sites),
            missing_sites=sorted(original_sites - classified_sites),
            unexpected_sites=sorted(classified_sites - original_sites),
            disjoint_group_counts=list(map(len, groups)),
            all_130_sites_excluded_under_stated_contracts=True,
            indexed_stack_ROM_generated_and_mutated_accesses_exhausted=False,
            global_unusedness_proved=False),
        conditional_indexed_exclusion=dict(
            instruction_sites=[row['pc'] for row in indexed_domains],
            physical_DD_prefix_and_displacement_bytes_checked=True,
            indexed_site_count=len(indexed_domains), record_site_count=126, timer_site=0x4AD7,
            record_bases=[0x4842, 0x4895], record_displacements=sorted(record_displacements),
            timer_buffer_inclusive=[0x4C68, 0x4C87], IY_used=index_bases['IY_used'],
            explicit_record_base_load_count=len(index_bases['record_base_loads']),
            timer_16_row_callers_and_IRQ_IX_save_restore_checked=True,
            positive_overlap_controls_rejected=rejected_indexed_controls,
            requires_IX_at_original_record_bases_or_original_timer_call_context=True,
            requires_valid_unmodified_IRQ_frame=True,
            global_record_base_invariant_proved=False,
            arbitrary_entries_patched_operands_and_ROM_effects_exhausted=False,
            CPU_execution=False),
        remaining_computed_or_split_byte_pointer_domains_exhausted=False,
        direct_byte_and_word_accesses=matches, indirect_indexed_mutable_or_generated_accesses_excluded=False,
        global_unusedness_proved=False, assembly_executed=False)
    (ROOT / 'Tools/Disasm/Reports/ArchiveSceneUnknownFieldsInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return report


def check_derived_fighter_pointers():
    """Наблюдение адресов соперника и клавиш при двух исходных базах IX."""
    from CheckMusic import Simulator, get_registers
    from skoolkit.simutils import PC, SP, H, L, D, E, IXh, IXl

    class Memory(list):
        watching = False

        def __getitem__(self, address):
            if self.watching and isinstance(address, int) and 0x4842 <= address < 0x48E8:
                self.reads.append(address)
            return super().__getitem__(address)

        def __setitem__(self, address, value):
            if self.watching:
                assert isinstance(address, int)
                self.writes.append((address, value))
            super().__setitem__(address, value)

    class Ports:
        def __init__(self, value):
            self.value = value
            self.reads = []

        def read_port(self, registers, port):
            self.reads.append(port)
            return self.value

    raw = (ARCHIVE / '46_ENGINE.C.sectors.bin').read_bytes()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert raw == disk[DISK_OFFSET:DISK_OFFSET + PHYSICAL_SIZE]
    instructions = []
    count, structured = compare_source(raw, instructions_out=instructions)
    assert count == 1325
    inspect_index_bases(instructions)
    flat = [0] * 65536
    flat[ORIGIN:ORIGIN + len(raw)] = raw
    memory = Memory(flat)
    cpu = Simulator(memory, {'PC': 0x4000})
    # Исполнение исходной подготовки XOR двух адресов до чтения режима, без загрузки ресурсов.
    for _ in range(10):
        if cpu.registers[PC] == 0x4012:
            break
        cpu.run()
    else:
        raise AssertionError('Не завершена подготовка маски адресов')
    assert memory[0x503E:0x5040] == [0xD7, 0]
    flat = list(memory)
    unknown = {base + offset for base in (0x4842, 0x4895) for offset in (8, 10)}
    opponent_cases = keyboard_cases = 0
    for base in (0x4842, 0x4895):
        other = base ^ 0x00D7
        assert {base, other} == {0x4842, 0x4895}
        for entry, stop in ((0x43BD, 0x43D3), (0x43E4, 0x43FA)):
            memory = Memory(flat)
            cpu = Simulator(memory)
            for value in range(256):
                cpu.registers[:] = get_registers({'PC': entry, 'SP': 0xBFFE, 'IX': base, 'HL': value}, None, False)
                memory.reads = []
                memory.writes = []
                memory.watching = True
                cpu.run(start=entry, stop=stop)
                memory.watching = False
                r = cpu.registers
                assert memory.reads == [other + 0x14] and not memory.writes
                assert r[H] * 256 + r[L] == other + 0x14 and r[D] * 256 + r[E] == other
                assert r[IXh] * 256 + r[IXl] == base and r[SP] == 0xBFFE
                opponent_cases += 1
        for side in range(256):
            for port_value in (0, 255):
                memory = Memory(flat)
                memory[base] = side
                memory[base + 0x49], memory[base + 0x4A] = 0x80, 0x40
                memory[0xBFFE:0xC000] = [255, 63]
                primary = base + (0x1E if side == 0 else 0x2D)
                extra = base + 0x3C
                expected_reads = [base]
                expected_ports = []
                for start, length, accumulator in ((primary, 5, base + 0x49), (extra, 4, base + 0x4A)):
                    for key in range(length):
                        address = start + 3 * key
                        expected_reads.extend(range(address, address + 3))
                        expected_ports.append(memory[address] + 256 * memory[address + 1])
                        assert memory[address + 2] != 0
                        if port_value == 0:
                            expected_reads.append(accumulator)
                expected_writes = ([(base + 0x49, 0x80 | ((1 << (i + 1)) - 1)) for i in range(5)]
                                   + [(base + 0x4A, 0x40 | ((1 << (i + 1)) - 1)) for i in range(4)]) if port_value == 0 else []
                ports = Ports(port_value)
                cpu = Simulator(memory, {'PC': 0x4439, 'SP': 0xBFFE, 'IX': base})
                cpu.set_tracer(ports)
                memory.reads = []
                memory.writes = []
                memory.watching = True
                cpu.run(start=0x4439, stop=0x3FFF)
                memory.watching = False
                assert memory.reads == expected_reads and memory.writes == expected_writes
                assert ports.reads == expected_ports and cpu.registers[SP] == 0xC000
                assert cpu.registers[IXh] * 256 + cpu.registers[IXl] == base
                assert not unknown.intersection(memory.reads + [address for address, value in memory.writes])
                keyboard_cases += 1
    # Положительный контроль наблюдателя на каждом неизвестном адресе, вне CPU-прогонов.
    memory.reads = []
    memory.writes = []
    memory.watching = True
    for address in sorted(unknown):
        memory[address] = memory[address]
    memory.watching = False
    assert memory.reads == sorted(unknown) and [address for address, value in memory.writes] == sorted(unknown)
    assert opponent_cases == keyboard_cases == 1024
    report = dict(passed=True, original_engine_sha256=sha256(raw).hexdigest(),
        original_disk_offset=DISK_OFFSET, original_instructions_checked=count,
        opponent_prefix_cases=opponent_cases, keyboard_cases=keyboard_cases,
        initialization_prefix_executed_to=0x4012, initialized_other_record_XOR=0x00D7,
        opponent_reads_only_offset=0x14, opponent_comparisons_stop_before_following_branch=True,
        initial_L_values=256, Side_values=256, constant_keyboard_port_profiles=[0, 255],
        original_keyboard_tables_preserved=True, exact_record_read_order_and_all_CPU_writes_checked=True,
        IX_and_SP_checked=True, observer_read_and_same_value_write_positive_control=True,
        unknown_field_accesses_in_these_profiles=0, all_port_value_combinations_exhausted=False,
        remaining_indirect_record_accesses_exhausted=False, full_RAM_all_registers_compared=False,
        DOS_executed=False, IRQ_executed=False, global_unusedness_proved=False,
        assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ArchiveFighterDerivedPointersVerification.json').write_text(
        json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print('2048 сценариев адресов соперника и клавиш, Unknown08/Unknown0A не затронуты.')
    return report


def check_view_coordinate_writers():
    """Прямые писатели координат и полный перебор двух байтовых нижних границ кадров."""
    from CheckMusic import Simulator, get_registers
    from skoolkit.simutils import SP

    raw = (ARCHIVE / '46_ENGINE.C.sectors.bin').read_bytes()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert raw == disk[DISK_OFFSET:DISK_OFFSET + PHYSICAL_SIZE]
    instructions = []
    count, structured = compare_source(raw, instructions_out=instructions)
    assert count == 1325
    watched = {0x4A55, 0x4A57, 0x4A58}
    limits = {0x4A4D, 0x4A4E, 0x4A4F, 0x4A50, 0x4A53, 0x4A54}
    writers = []
    for pc, operation in instructions:
        if match := re.fullmatch(r'LD\(#([0-9A-F]+)\),(.+)', operation):
            target = int(match[1], 16)
            width = 2 if match[2] in ('HL', 'DE', 'BC', 'SP', 'IX', 'IY') else 1
            assert not limits.intersection(range(target, target + width)), (pc, operation)
            if watched.intersection(range(target, target + width)):
                writers.append((pc, operation))
    assert writers == [(0x4171, 'LD(#4A55),A'), (0x41E4, 'LD(#4A55),A'),
                       (0x48F1, 'LD(#4A57),A'), (0x48FE, 'LD(#4A55),A'),
                       (0x4908, 'LD(#4A55),A'), (0x4912, 'LD(#4A57),A'),
                       (0x494D, 'LD(#4A57),HL')]
    positions = {pc: index for index, (pc, operation) in enumerate(instructions)}
    sequences = {
        0x493E: ['LDHL,(#4A4D)', 'LDDE,#FFE0', 'ADDHL,DE', 'SRLH', 'RRL',
                 'LDDE,#7700', 'ADDHL,DE', 'LD(#4A57),HL'],
        0x415D: ['LDB,#0', 'LDIX,#4842', 'CALL#41CE', 'LDIX,#4895', 'CALL#41CE',
                 'LDA,B', 'ORA', 'RETNZ', 'XORA', 'LD(#4A55),A', 'CALL#4178', 'RET'],
        0x41CE: ['LDA,(IX+#1C)', 'LDC,A', 'LDA,(IX+#12)', 'ADDA,C', 'CP#A6', 'RETC',
                 'SUB#A6', 'LDHL,#4A53', 'CP(HL)', 'JRC,#41E2', 'LDA,(HL)', 'CPB',
                 'RETC', 'LD(#4A55),A', 'LDB,A', 'RET'],
    }
    for entry, expected in sequences.items():
        start = positions[entry]
        assert [operation for pc, operation in instructions[start:start + len(expected)]] == expected
    assert raw[0x4A4D - ORIGIN:0x4A55 - ORIGIN] == bytes.fromhex('5A003A00CB000B00')
    assert raw[0x4A55 - ORIGIN] == 0
    memory = [0] * 65536
    memory[ORIGIN:ORIGIN + len(raw)] = raw
    cpu = Simulator(memory)

    def call(entry):
        memory[0xBFFE:0xC000] = [255, 63]
        cpu.registers[:] = get_registers({'PC': entry, 'SP': 0xBFFE}, None, False)
        cpu.run(start=entry, stop=0x3FFF)
        assert cpu.registers[SP] == 0xC000

    # Проверка исходной установки полного адреса окна, до следующего выбора страницы.
    cpu.registers[:] = get_registers({'PC': 0x493E, 'SP': 0xBFFE}, None, False)
    cpu.run(start=0x493E, stop=0x4950)
    assert memory[0x4A57:0x4A59] == [29, 0x77]
    axis_cases = 0
    for entry, field, limit, increasing in ((0x48E8, 0x4A57, 58, True),
                                           (0x490C, 0x4A57, 58, False),
                                           (0x48F5, 0x4A55, 11, True),
                                           (0x4902, 0x4A55, 11, False)):
        for initial in range(256):
            memory[field] = initial
            neighbour = memory[field + 1]
            call(entry)
            expected = initial + int(initial < limit) if increasing else max(0, initial - 1)
            assert memory[field] == expected and memory[field + 1] == neighbour
            if initial <= limit:
                assert 0 <= memory[field] <= limit
            axis_cases += 1
    # Подготовка неподвижных бойцов на расстоянии 20, нижний общий хвост сравнения не меняет координаты окна.
    for base, x, height in ((0x4842, 20, 37), (0x4895, 40, 109)):
        memory[base + 0x14], memory[base + 0x15] = x, 8
        memory[base + 0x12], memory[base + 0x50] = height, 0
    vertical_cases = 0
    for first_extent in range(256):
        for second_extent in range(256):
            memory[0x4842 + 0x1C] = (first_extent - 37) & 255
            memory[0x4895 + 0x1C] = (second_extent - 109) & 255
            memory[0x4A55] = 0xA5
            call(0x415D)
            expected = min(11, max(0, max(first_extent, second_extent) - 166))
            assert memory[0x4A55] == expected
            assert memory[0x4A56] == 0 and memory[0x4A58] == 0x77
            vertical_cases += 1
    assert axis_cases == 1024 and vertical_cases == 65536
    report = dict(passed=True, original_engine_sha256=sha256(raw).hexdigest(),
        original_disk_offset=DISK_OFFSET, original_instructions_checked=count,
        absolute_byte_and_overlapping_word_writers=writers,
        original_SourceWidth=90, original_MaxHorizontal=58, original_MaxVertical=11,
        absolute_writers_to_SourceWidth_MaxHorizontal_MaxVertical=[],
        initialized_ViewColumn=0x771D, axis_cases=axis_cases,
        axis_preservation_proved_only_for_initial_values_within_limit=True,
        invalid_axis_values_not_generally_repaired=True,
        wrapped_extent_pair_cases=vertical_cases, representative_heights=[37, 109],
        old_VerticalOffset_fixture=0xA5, lower_CompareFighterPositions_profile='stationary_same_Y_distance_20',
        all_DrawY_FrameHeight_quadruples_exhausted=False,
        byte_sum_reduction_checked_in_original_instruction_sequence=True,
        vertical_result_min=0, vertical_result_max=11, SP_returns_checked=True,
        neighbour_Unknown0B_and_ViewColumn_high_preserved=True,
        indirect_writers_to_scene_excluded_globally=False,
        all_lower_comparison_branches_exhausted=False, full_RAM_all_registers_compared=False,
        DOS_executed=False, IRQ_executed=False, global_scene_invariants_proved=False,
        assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ArchiveEngineViewCoordinatesVerification.json').write_text(
        json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print('7 прямых писателей, 1024 шага осей и 65536 пар нижних границ кадров проверены.')
    return report


def check_preserved_index_boundaries(*, keyboard_ports=False, boundary_observer=None, initial_memory=None):
    """Смена прыжковой группы по реальным правилам ввода при каждом её исходном индексе."""
    from CheckMusic import Simulator, get_registers
    from FighterAssetData import original
    from skoolkit.simutils import SP, PC

    raw = (ARCHIVE / '46_ENGINE.C.sectors.bin').read_bytes()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert raw == disk[DISK_OFFSET:DISK_OFFSET + PHYSICAL_SIZE]
    instructions = []
    count, structured = compare_source(raw, instructions_out=instructions)
    assert count == 1325
    bar, banks = original()
    assert bar == disk[0x77600:0x77600 + 0xC04]
    pointers = [int.from_bytes(bar[2 * action:2 * action + 2], 'little') for action in range(36)]
    cases = bad_cases = 0
    keyboard_reads = []
    keyboard_scans = 0
    boundaries, progressions = [], []
    for base in (0x4842, 0x4895):
        for source_action, primary in ((3, 1), (7, 5), (8, 9)):
            if initial_memory is None:
                memory = [0] * 65536
                memory[ORIGIN:ORIGIN + len(raw)] = raw
                memory[0xC000:0xC000 + len(bar)] = bar
                memory[0xD000:0xD000 + len(bar)] = bar
                memory[0x503E:0x5040] = [0xD7, 0]
                memory[0x4A57:0x4A59] = [29, 0x77]
            else:
                assert len(initial_memory) == 65536 and keyboard_ports
                memory = list(initial_memory)
                assert bytes(memory[0xC000:0xC000 + len(bar)]) == bar
                assert bytes(memory[0xD000:0xD000 + len(bar)]) == bar
                assert memory[0x503E:0x5040] == [0xD7, 0]
            return_stack = 0xBFFE if initial_memory is None else 0x5FFE
            cpu = Simulator(memory)

            class KeyboardPorts:
                pressed = {}

                def read_port(self, registers, port):
                    value = 255 ^ self.pressed.get(port, 0)
                    keyboard_reads.append(dict(record=base, PC=registers[PC], port=port, value=value))
                    return value

            ports = KeyboardPorts()
            if keyboard_ports:
                cpu.set_tracer(ports)

            def call(pc, record=base):
                memory[return_stack:return_stack + 2] = [255, 63]
                cpu.registers[:] = get_registers({'PC': pc, 'SP': return_stack, 'IX': record}, None, False)
                cpu.run(start=pc, stop=0x3FFF)
                assert cpu.registers[SP] == return_stack + 2

            def scan(primary_bits, extra_bits):
                nonlocal keyboard_scans
                # Выбор нажатых клавиш по исходным физическим тройкам порт, маска текущей стороны бойца.
                pressed = {}
                for offset, bits, size in ((0x2D if memory[base] else 0x1E, primary_bits, 5),
                                           (0x3C, extra_bits, 4)):
                    for index in range(size):
                        if bits & (1 << index):
                            address = base + offset + 3 * index
                            port = memory[address] | (memory[address + 1] << 8)
                            pressed[port] = pressed.get(port, 0) | memory[address + 2]
                ports.pressed = pressed
                call(0x4439)
                assert memory[base + 0x49] == primary_bits
                assert memory[base + 0x4A] == extra_bits
                keyboard_scans += 1

            # Подготовка обеих исходных стоек и выбор прыжка через настоящее правило основной группы.
            for record in (0x4842, 0x4895):
                call(0x427B, record)
            if keyboard_ports:
                scan(primary, 0)
            else:
                memory[base + 0x49] = primary
            call(0x448B)
            assert memory[base + 5] == source_action
            call(0x41F8)
            call(0x427B)
            call(0x415D)
            frame_count = bar[pointers[source_action]]
            snapshots = {}
            # Достижение всех кадров настоящими счётчиком, применением шага и согласованием положения.
            for ticks in range(2000):
                assert memory[base + 5] == memory[base + 6] == source_action
                index = memory[base + 15]
                assert index < frame_count
                snapshots.setdefault(index, bytes(memory))
                if index == frame_count - 1:
                    break
                call(0x448B)
                call(0x41F8)
                call(0x427B)
                call(0x415D)
            else:
                raise AssertionError('Не достигнут последний кадр исходной группы')
            assert set(snapshots) == set(range(frame_count))
            progressions.append(dict(record=base, source_action=source_action, frames=frame_count,
                                     primary_bits=primary, calls_to_advance_until_last_frame=ticks))
            for index, snapshot in sorted(snapshots.items()):
                for extra in (1, 2, 4, 8):
                    memory[:] = snapshot
                    if keyboard_ports:
                        assert memory[base + 0x49] == memory[base + 0x4A] == memory[base + 0x4E] == 0
                        scan(0, extra)
                    else:
                        memory[base + 0x49], memory[base + 0x4A], memory[base + 0x4E] = 0, extra, 0
                    call(0x448B)
                    target = memory[base + 5]
                    assert 0x1C <= target <= 0x21
                    call(0x41F8)
                    assert memory[base + 15] == index and memory[base + 0x4D] == 1
                    call(0x427B)
                    group = pointers[target]
                    target_count = bar[group]
                    row_offset = group + 4 + 14 * index
                    row = bar[row_offset:row_offset + 14]
                    assert len(row) == 14
                    assert memory[base + 6] == target and memory[base + 15] == index
                    assert memory[base + 24] == target_count
                    assert memory[base + 0x17] == row[9]
                    assert memory[base + 1:base + 3] == list(row[10:12])
                    assert memory[base + 0x11:base + 0x13] == list(row[12:14])
                    if index >= target_count:
                        bad_cases += 1
                        boundaries.append(dict(record=base, source_action=source_action, target_action=target,
                            extra_bits=extra, preserved_index=index, source_count=frame_count,
                            target_count=target_count, BAR_read_offset=row_offset,
                            reads_following_group_header=row_offset in pointers,
                            bytes_interpreted_as_step=row.hex(), loaded_BD=row[9],
                            loaded_frame_address=int.from_bytes(row[10:12], 'little'),
                            loaded_width=row[12], loaded_height=row[13]))
                        if boundary_observer is not None:
                            boundary_observer(memory, boundaries[-1])
                    cases += 1
    assert cases == 344 and bad_cases == 24
    assert {row['target_action'] for row in boundaries} == set(range(0x1C, 0x22))
    assert all(row['preserved_index'] == row['target_count'] and row['reads_following_group_header'] for row in boundaries)
    report = dict(passed=True, original_engine_sha256=sha256(raw).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_BAR_sha256=sha256(bar).hexdigest(), original_instructions_checked=count,
        source_progressions=progressions, transition_cases=cases,
        out_of_group_cases=bad_cases, in_group_cases=cases - bad_cases, boundary_cases=boundaries,
        actual_select_advance_and_apply_chain_executed=True, source_frame_indices_reached_by_original_animation=True,
        original_base_positions_and_idle_other_fighter_used=True,
        other_fighter_animation_advanced=False, screen_rendering_executed=False,
        input_accumulators_supplied_by_model=not keyboard_ports, keyboard_port_scan_executed=keyboard_ports,
        keyboard_scan_count=keyboard_scans, keyboard_reads=keyboard_reads,
        PreviousExtra_not_reassigned_in_keyboard_profile=keyboard_ports,
        global_StepIndex_less_than_StepCount_invariant_refuted_in_this_profile=True,
        subsequent_invalid_geometry_render_or_selector_executed=False,
        DOS_executed=False, IRQ_executed=False, full_game_boot_to_boundary_proved=False,
        original_behavior_preserved=True, assembly_executed=False, native_execution=False)
    report.update(initial_memory_supplied=initial_memory is not None,
        initial_memory_sha256=sha256(bytes(initial_memory)).hexdigest() if initial_memory is not None else None,
        call_return_word_address=return_stack)
    report_name = 'ArchivePreservedFrameKeyboardBoundaryVerification' if keyboard_ports else 'ArchivePreservedFrameIndexBoundaryVerification'
    if initial_memory is not None:
        report_name = 'ArchivePreservedFrameBootMemoryKeyboardBoundaryVerification'
    (ROOT / ('Tools/Disasm/Reports/' + report_name + '.json')).write_text(
        json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print('344 перехода по исходным правилам, 24 случая сохранения индекса за пределами новой группы.')
    return report


def check_zero_width_draw_rows():
    """Первые строки исходного рисователя при нулевой ширине, без продолжения до возможной порчи кода."""
    from CheckMusic import Simulator
    from skoolkit.simutils import A, PC, SP

    class Memory(list):
        watching_CPU = False

        def __setitem__(self, address, value):
            if self.watching_CPU and self.cpu.registers[PC] in (0x479E, 0x47E2):
                self.pixels.append(address)
            super().__setitem__(address, value)

    raw = (ARCHIVE / '46_ENGINE.C.sectors.bin').read_bytes()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert raw == disk[DISK_OFFSET:DISK_OFFSET + PHYSICAL_SIZE]
    count, structured = compare_source(raw)
    assert count == 1325
    profiles = []
    for side in (0, 1):
        for height in (0, 1, 2):
            memory = Memory([0] * 65536)
            memory[ORIGIN:ORIGIN + len(raw)] = raw
            memory[0x4FB6:0x4FB8] = list((0x4FB8).to_bytes(2, 'little'))
            record = 0x4842
            memory[record] = side
            memory[record + 1:record + 5] = [0xFF, 0, 0, 0x77]
            memory[record + 0x11], memory[record + 0x12] = 0, height
            memory[0xBFFE:0xC000] = [255, 63]
            memory.pixels = []
            cpu = Simulator(memory, {'PC': 0x4753, 'SP': 0xBFFE, 'IX': record})
            memory.cpu = cpu
            row_entry = 0x478D if side else 0x47D9
            # Исполнение до штатного возврата либо до начала третьей строки нулевой высоты.
            for steps in range(20000):
                if cpu.registers[PC] == 0x3FFF:
                    break
                if height == 0 and len(memory.pixels) == 512 and cpu.registers[PC] == row_entry:
                    break
                memory.watching_CPU = True
                try:
                    cpu.run()
                finally:
                    memory.watching_CPU = False
            else:
                raise AssertionError('Не достигнута граница строк рисователя')
            rows = min(height or 2, 2)
            stride = -164 if side else 348
            direction = -1 if side else 1
            expected = [0x7700 + stride * row + direction * column
                        for row in range(rows) for column in range(256)]
            assert memory.pixels == expected
            returned = cpu.registers[PC] == 0x3FFF
            assert returned == bool(height)
            assert cpu.registers[SP] == (0xC000 if returned else 0xBFFE)
            if height == 0:
                assert cpu.registers[A] == 254
            profiles.append(dict(side=side, FrameWidth=0, FrameHeight=height,
                pixel_writes=len(memory.pixels), observed_rows=rows,
                row_starts=memory.pixels[::256], pixel_address_min=min(memory.pixels),
                pixel_address_max=max(memory.pixels), effective_row_stride=stride,
                returned=returned, stop_PC=cpu.registers[PC], stop_SP=cpu.registers[SP],
                height_counter_at_stop=cpu.registers[A]))
    report = dict(passed=True, original_engine_sha256=sha256(raw).hexdigest(),
        original_instructions_checked=count, profiles=profiles, profile_count=len(profiles),
        fixture_FrameDest=0x7700, fixture_FrameSource=0x00FF, fixture_BD_index=0,
        unassigned_flat_memory_initially_zero=True,
        initial_low_source_range_00FF_to_04FE_zero=True,
        flat_64K_memory=True, physical_bank_switching_emulated=False,
        real_selector_instructions_executed_with_model_preset_Pentagon_dispatch=True,
        pixel_observer_enabled_only_during_CPU_run=True,
        all_256_zero_height_rows_executed=False,
        later_self_modification_and_unknown_field_accesses_excluded=False,
        actual_boundary_snapshots_rendered=False, full_game_boot_proved=False,
        DOS_executed=False, IRQ_executed=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ArchiveZeroWidthDrawRowsVerification.json').write_text(
        json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print('6 профилей нулевой ширины, 256 записей на строку, шаги +348 и -164 подтверждены.')
    return report


def check_zero_width_code_boundary():
    """Продолжение ошибочного рисования до первой порчи зарегистрированной инструкции."""
    from CheckMusic import Simulator
    from InspectZ80 import decoder
    from skoolkit.simutils import PC, SP

    watched = {base + offset for base in (0x4842, 0x4895) for offset in (8, 10)}

    class Memory(list):
        watching_CPU = False

        def __getitem__(self, address):
            value = super().__getitem__(address)
            if self.watching_CPU and isinstance(address, int) and address in watched:
                self.field_accesses.append(dict(kind='read', pc=self.cpu.registers[PC], address=address, value=value))
            return value

        def __setitem__(self, address, value):
            if self.watching_CPU and isinstance(address, int):
                pc = self.cpu.registers[PC]
                if address in watched:
                    self.field_accesses.append(dict(kind='write', pc=pc, address=address, value=value))
                if pc in (0x479E, 0x47E2):
                    self.pixel_writes += 1
                    if address in self.code_owners and value != list.__getitem__(self, address):
                        assert self.first_code_change is None
                        self.first_code_change = dict(writer_pc=pc, address=address,
                            instruction_pc=self.code_owners[address], old_value=list.__getitem__(self, address),
                            new_value=value, pixel_write_number=self.pixel_writes)
            super().__setitem__(address, value)

    raw = (ARCHIVE / '46_ENGINE.C.sectors.bin').read_bytes()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert raw == disk[DISK_OFFSET:DISK_OFFSET + PHYSICAL_SIZE]
    instructions = []
    count, structured = compare_source(raw, instructions_out=instructions)
    flat = [0] * 65536
    flat[ORIGIN:ORIGIN + len(raw)] = raw
    disassembler = decoder(flat)
    code_owners = {}
    for pc, operation in instructions:
        decoded, *_ = disassembler.disassemble(pc, pc + 1, 'h')
        for address in range(pc, pc + len(decoded.bytes)):
            assert address not in code_owners
            code_owners[address] = pc
    profiles = []
    for side in (0, 1):
        memory = Memory(flat)
        memory.code_owners = code_owners
        memory.field_accesses = []
        memory.pixel_writes = 0
        memory.first_code_change = None
        memory[0x4FB6:0x4FB8] = list((0x4FB8).to_bytes(2, 'little'))
        record = 0x4842
        memory[record] = side
        memory[record + 1:record + 5] = [0xFF, 0, 0, 0x77]
        memory[record + 0x11], memory[record + 0x12] = 0, 0
        memory[0xBFFE:0xC000] = [255, 63]
        cpu = Simulator(memory, {'PC': 0x4753, 'SP': 0xBFFE, 'IX': record})
        memory.cpu = cpu
        # Остановка сразу после изменившей инструкцию записи, изменённый код не исполняется.
        for steps in range(1000000):
            assert cpu.registers[PC] != 0x3FFF
            memory.watching_CPU = True
            try:
                cpu.run()
            finally:
                memory.watching_CPU = False
            if memory.first_code_change is not None:
                break
        else:
            raise AssertionError('Не достигнута первая порча инструкции')
        reads = {row['address'] for row in memory.field_accesses if row['kind'] == 'read'}
        assert reads == watched
        assert all(row['pc'] in (0x4794, 0x4799, 0x47DE, 0x47E0) for row in memory.field_accesses)
        profiles.append(dict(side=side, executed_instructions=steps + 1,
            pixel_writes=memory.pixel_writes, field_accesses=memory.field_accesses,
            first_code_change=memory.first_code_change, stop_PC=cpu.registers[PC], stop_SP=cpu.registers[SP],
            changed_instruction_executed_after_write=False))
    report = dict(passed=True, original_engine_sha256=sha256(raw).hexdigest(),
        original_instructions_checked=count, registered_instruction_bytes=len(code_owners), profiles=profiles,
        fixture_FrameDest=0x7700, fixture_FrameSource=0x00FF, fixture_BD_index=0,
        fixture_FrameWidth=0, fixture_FrameHeight=0, fixture_stack_return_at=0xBFFE,
        unassigned_flat_memory_initially_zero=True, flat_64K_memory=True,
        physical_bank_switching_and_ROM_write_protection_emulated=False,
        real_selector_instructions_executed_with_model_preset_Pentagon_dispatch=True,
        observer_enabled_only_during_CPU_run=True,
        all_four_unknown_bytes_read_as_mask_or_pixels_before_first_instruction_change=True,
        normal_field_semantics_established=False, arbitrary_initial_memory_profiles_exhausted=False,
        actual_boundary_snapshots_rendered=False, full_game_boot_proved=False,
        DOS_executed=False, IRQ_executed=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ArchiveZeroWidthCodeBoundaryVerification.json').write_text(
        json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print('Оба ошибочных профиля прочитали четыре неизвестных байта до первой порчи инструкции.')
    return report


def main():
    raw = (ARCHIVE / '46_ENGINE.C.sectors.bin').read_bytes()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert raw == disk[DISK_OFFSET:DISK_OFFSET + PHYSICAL_SIZE]
    instructions = []
    count, structured = compare_source(raw, instructions_out=instructions)
    assert count == len(instructions) == 1325
    watched = {base + offset for base in (0x4842, 0x4895) for offset in (8, 10)}
    assert all(raw[address - ORIGIN] == 0 for address in watched)
    direct, indexed, unresolved_indirect, block = [], [], [], []
    register_aliases = []
    for address, operation in instructions:
        row = dict(pc=address, operation=operation)
        is_port_io = bool(re.match(r'(?:IN(?:[A-Z],)?|OUT)\(', operation))
        if operation in MEMORY_OPERATION_BYTES:
            # Проверка кодирования отличает нормализованные RL D и RR D от RLD/RRD через память.
            encoded = raw[address - ORIGIN:address - ORIGIN + 2].hex()
            if encoded == MEMORY_OPERATION_BYTES[operation]:
                block.append(row | dict(original_hex=encoded))
            else:
                assert (operation, encoded) in {('RLD', 'cb12'), ('RRD', 'cb1a')}
                register_aliases.append(row | dict(original_hex=encoded,
                    decoded_operation='RL D' if operation == 'RLD' else 'RR D'))
        if re.search(r'\((?:HL|DE|BC|SP)\)', operation) and not is_port_io:
            unresolved_indirect.append(row)
        for match in re.finditer(r'\((IX|IY)\+#([0-9A-F]+)\)', operation):
            if int(match[2], 16) in (8, 10):
                indexed.append(row | dict(index_register=match[1], displacement=int(match[2], 16)))
        if is_port_io:
            continue
        for match in re.finditer(r'\(#([0-9A-F]+)\)', operation):
            target = int(match[1], 16)
            pair_load = re.fullmatch(r'LD(HL|DE|BC|SP|IX|IY),\(#[0-9A-F]+\)', operation)
            pair_store = re.fullmatch(r'LD\(#[0-9A-F]+\),(HL|DE|BC|SP|IX|IY)', operation)
            width = 2 if pair_load or pair_store else 1
            touched = watched.intersection(range(target, target + width))
            if touched:
                direct.append(row | dict(target=target, width=width, watched_bytes=sorted(touched)))
    assert not direct and not indexed
    assert len(register_aliases) == 10
    assert {row['pc'] for row in block} == {pc for pc, operation in instructions if operation in ('LDI', 'LDIR')}
    indirect_sites = {row['pc'] for row in unresolved_indirect + block}
    assert len(indirect_sites) == 130
    fixed_transfers = inspect_fixed_block_transfers(instructions)
    loop_transfers = inspect_loop_block_transfers(raw, instructions, fixed_transfers)
    row_domains = inspect_row_block_domains(instructions, loop_transfers)
    other_contexts = inspect_other_indirect_contexts(instructions, unresolved_indirect, fixed_transfers)
    input_domains = inspect_input_address_domains(raw, instructions, other_contexts)
    BAR_domains = inspect_BAR_address_domains(raw, instructions, input_domains)
    fighter_draw_domains = inspect_fighter_draw_domains(raw, instructions, BAR_domains, row_domains)
    timer_meter_domains = inspect_timer_and_meter_domains(raw, instructions, fighter_draw_domains)
    report = dict(passed=True, original_engine_sha256=sha256(raw).hexdigest(),
                  inspected_registered_instructions=count, structured_source_bytes=structured,
                  fighter_bases=[0x4842, 0x4895], field_offsets=[8, 10],
                  original_zero_byte_addresses=sorted(watched),
                  direct_byte_and_word_accesses=direct, indexed_displacement_accesses=indexed,
                  indexed_exclusion_requires_index_at_record_base=True,
                  unresolved_other_indirect_operations=unresolved_indirect, block_operations=block,
                  normalized_register_rotation_aliases_excluded=register_aliases,
                  distinct_indirect_and_block_sites=len(indirect_sites),
                  original_opcode_bytes_disambiguate_RL_D_RR_D=True,
                  index_base_contexts=inspect_index_bases(instructions),
                  fixed_block_transfer_contexts=fixed_transfers,
                  loop_block_transfer_contexts=loop_transfers,
                  row_block_transfer_contexts=row_domains,
                  other_indirect_site_contexts=other_contexts,
                  input_address_contexts=input_domains,
                  BAR_address_contexts=BAR_domains,
                  fighter_draw_address_contexts=fighter_draw_domains,
                  timer_meter_address_contexts=timer_meter_domains,
                  mutable_displacements_and_other_index_bases_excluded=False,
                  global_unusedness_proved=False, padding_or_word_high_part_proved=False,
                  assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ArchiveFighterUnknownFieldsInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('1325 инструкций ENGINE, прямых или исходных индексных обращений к +08/+0A нет.')


if __name__ == '__main__':
    main()
