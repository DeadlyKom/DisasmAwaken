"""Замкнутость ShipsRow после перерисовки исходного каталога скиммеров.

Документация: ../../../Docs/RowHover.md#замкнутость-строки-после-перерисовки-каталога
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckRowHighlight import make_context
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers, D, PC, SP


ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    station = next(row for row in json.loads(flow_bytes) if row['name'] == 'Station')
    code = {row['address']: row for row in station['instructions']}
    for row in code.values():
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
    # Проверка писателей самой строки, включая два байта соседней абсолютной записи.
    writers = []
    widths = {'A': 1, 'HL': 2, 'DE': 2, 'BC': 2, 'SP': 2, 'IX': 2, 'IY': 2}
    for row in code.values():
        match = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|HL|DE|BC|SP|IX|IY)', row['operation'])
        if match and any((int(match[1], 16) + i) & 65535 == 0x67D7
                         for i in range(widths[match[2]])):
            writers.append(row)
    assert len(writers) == 3, writers
    writer_operations = [(row['address'], row['operation']) for row in writers]
    # Проверка собственного сброса перед каталогом, а не предположение о старом ShipsRow.
    reset = next(row for row in writers if row['address'] == 0x7E29)
    assert code[reset['address'] - 2]['operation'] == 'LD A,#FF'
    draw_reset = next(row for row in writers if row['address'] not in (0x7E29, 0x67DC))
    assert code[draw_reset['address'] - 2]['operation'] == 'LD A,#FF'
    assert code[0x67DC]['operation'] == 'LD (#67D7),A'
    assert code[0x67DB]['operation'] == 'RET Z'
    assert code[0x682A]['operation'] == 'CALL #E0C5'
    assert code[0x6833]['operation'] == 'LD (#67D2),A'
    assert draw_reset['address'] < 0x682A < 0x6833

    count_bytes = (reports / 'SkimmerMarketRowCountsVerification.json').read_bytes()
    counts = json.loads(count_bytes)
    assert counts['passed'] and counts['original_disk_sha256'] == manifest['sha256']
    assert counts['bounded_by_remaining_original_records']
    domains = {int(key): values for key, values in counts['counts_by_base'].items()}
    assert domains == {base: list(range(1, 5 - base)) for base in range(4)}
    _, _, banks = make_context()
    memory = bytearray(65536)
    memory[0x4000:0x8000] = bytes(banks[5])
    memory[0x8000:0xC000] = bytes(banks[2])
    memory[0xC000:0x10000] = bytes(banks[0])
    cpu = Simulator(memory)
    initial = get_registers(dict(SP=0x7FFE, IX=0xF34D), None, False)
    extents, clamp_cases = {}, 0
    # Расчёт всех высот для каждого свежего счётчика, геометрия не ограничивается сохранённой высотой 10.
    for count in range(1, 5):
        values = set()
        for height in range(256):
            memory[0xF34D + 3] = height
            memory[0x7FFE:0x8000] = bytes([255, 63])
            cpu.registers[:] = initial
            cpu.registers[D], cpu.registers[D + 1], cpu.registers[PC] = count, 27, 0xA28F
            for _ in range(32):
                if cpu.registers[PC] == 0x3FFF:
                    break
                cpu.run()
            else:
                raise AssertionError('ClampRowHeight не вернулся')
            available = ((((height << 3) | (height >> 5)) & 255) - 32) & 0xF8
            expected = min(8 * count, available)
            assert cpu.registers[D] == expected and cpu.registers[SP] == 0x8000
            values.add(expected)
            clamp_cases += 1
        extents[count] = values
        assert values == set(range(0, count * 8 + 1, 8))

    closures = []
    alias_codes = {52, 103, 154, 205, 53, 104, 155, 206, 54, 105, 156, 207}
    # Отрицательный контроль, исходный счётчик 30 вне условия свежести допускает опасную высоту 104.
    memory[0xF350] = 17
    memory[0x7FFE:0x8000] = bytes([255, 63])
    cpu.registers[:] = initial
    cpu.registers[D], cpu.registers[D + 1], cpu.registers[PC] = 30, 27, 0xA28F
    for _ in range(32):
        if cpu.registers[PC] == 0x3FFF:
            break
        cpu.run()
    else:
        raise AssertionError('Контрольный ClampRowHeight не вернулся')
    assert cpu.registers[D] == 104 and 104 in alias_codes
    # Построение индуктивного множества строки, отказ без обновления сохраняет прежний элемент множества.
    for base, row_counts in sorted(domains.items()):
        allowed_extents = set.union(*(extents[count] for count in row_counts))
        updates = set()
        for extent in allowed_extents:
            if extent:
                updates.update(range(extent // 8))
                updates.add(extent)
        states = {255}
        rounds = 0
        while True:
            following = states | updates
            rounds += 1
            if following == states:
                break
            states = following
        selected = sorted(value for value in states if value != 255)
        sums = sorted({(base + value) & 255 for value in selected})
        assert not alias_codes.intersection(sums) and max(sums) == 32 - 7 * base
        closures.append(dict(base=base, fresh_counter_domain=row_counts,
            pixel_extents=sorted(allowed_extents), ShipsRow_closure=sorted(states),
            sums_if_row_is_copied_to_RowOperand=sums, fixed_point_rounds=rounds))
    return dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        reused_counts_report_sha256=sha256(count_bytes).hexdigest(),
        reused_counts_CPU_execution_repeated=False, clamp_CPU_cases=clamp_cases,
        freshness_negative_control=dict(counter=30, height=17, actual_clamped_extent=104,
            market_base=0, late_failure_sum=104, conditional_speed_address=0x9832,
            full_hover_or_reachability_executed=False),
        absolute_station_ShipsRow_writers=writer_operations,
        redraw_FF_store_PC=draw_reset['address'], closures=closures,
        induction_uses_documented_UpdateRowHover_and_GetPointerRow_contracts=True,
        successful_row_and_late_height_return_included=True,
        no_update_preserves_previous_member=True,
        all_256_height_bytes_checked=True,
        actual_selected_skimmer_or_trade_command_execution=False,
        prior_RowOperand_is_not_constrained_by_this_proof=True,
        contract_source_sha256={name: sha256((ROOT / 'Source/Station' / name).read_bytes()).hexdigest()
            for name in ('DrawModelListPanel.asm', 'UpdateShipListHover.asm',
                         'UpdateRowHover.asm', 'GetPointerRow.asm', 'ClampRowHeight.asm')},
        unchanged_category_market_base_and_fresh_counter_required=True,
        all_indirect_alias_writes_excluded=False,
        IRQ_delivery_or_reentrant_changes_exhausted=False,
        speed_field_global_unusedness_proved=False,
        assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/SkimmerHoverClosureInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, clamp_CPU_cases=result['clamp_CPU_cases'],
                         maximum_sum_by_base=[max(row['sums_if_row_is_copied_to_RowOperand'])
                                              for row in result['closures']])))
