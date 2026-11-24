"""Граница индекса при исходной высоте торговой панели, включая поздний отказ.

Документация: ../../../Docs/TradePanel.md#граница-индекса-при-исходной-высоте
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckSecondaryPointOrder import ROOT, Simulator, PC, SP, A, F, D, E
from InspectZ80 import decoder


def check():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 4)
    station = disk[entry['offset']:entry['offset'] + entry['length']]
    memory = bytearray(65536)
    memory[0x6000:0x6000 + len(station)] = station
    # Проверка сохранённой исходной высоты Item34, активная геометрия задаётся отдельно.
    assert memory[0xF328] == 19
    memory[0xF320] = 19
    flow_bytes = (ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    rows = {row['address']: row for group in json.loads(flow_bytes) if group['name'] == 'Station'
            for row in group['instructions'] if 0xA280 <= row['address'] < 0xA2BB}
    disassembler = decoder(list(memory))
    for pc, row in rows.items():
        raw = bytes.fromhex(row['hex'])
        assert station[pc - 0x6000:pc - 0x6000 + len(raw)] == raw
        decoded = disassembler.disassemble(pc, pc + len(raw), 'h')
        assert len(decoded) == 1 and decoded[0].operation == row['operation'] and decoded[0].bytes == raw
    assert [rows[pc]['operation'] for pc in (0xA2B4, 0xA2B7, 0xA2B8, 0xA2B9)] == [
        'CALL #A2A4', 'RET C', 'LD D,A', 'JR #A2C0']
    cpu = Simulator(memory)
    heights = set()

    def run(entry_pc, de):
        memory[0x7FFE:0x8000] = bytes.fromhex('FF 3F')
        r = cpu.registers
        r[PC], r[SP] = entry_pc, 0x7FFE
        r[8], r[9] = 0xF3, 0x1D
        r[D], r[E] = de >> 8, de & 255
        for _ in range(50):
            if r[PC] == 0x3FFF:
                return
            assert r[PC] in rows
            cpu.run()
        raise AssertionError(('нет возврата', entry_pc, de))

    # Проверка всех байтов HoverRows, округление и ограничение выполняет исходный CPU-код.
    for requested in range(256):
        run(0xA28F, (requested << 8) | 35)
        assert cpu.registers[D] == min((requested * 8) & 255, 112)
        heights.add(cpu.registers[D])
    assert heights == set(range(0, 113, 8))
    hits, cases = set(), 0
    # Проверка всех различных начал области при E=35, всех PointerY и полученных высот.
    for item_y in range(32):
        memory[0xF31E] = item_y
        for py in range(256):
            memory[0x6308] = py
            for height in sorted(heights):
                run(0xA2A4, (height << 8) | 35)
                origin = (8 * item_y + 35) & 255
                hit = origin <= py < origin + height
                assert bool(cpu.registers[F] & 1) == (not hit)
                if hit:
                    row = (py - origin) // 8
                    assert cpu.registers[A] == row and 0 <= row <= 13
                    hits.add(row)
                assert cpu.registers[D] == height
                cases += 1
    # Проверка консервативной суммы, поздний отказ может вернуть высоту вместо номера строки.
    returned = hits | heights
    indices = {(base + row) & 255 for base in range(30) for row in returned}
    assert max(indices) == 141 and indices.isdisjoint(range(143, 149))
    # Проверка существенности исходной геометрии, высота 23 допускает поздний результат 144.
    memory[0xF320] = 23
    run(0xA28F, (30 << 8) | 35)
    assert cpu.registers[D] == 144
    memory[0xF320] = 19
    result = dict(passed=True, source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
                  redecoded_instructions=len(rows), clamp_CPU_cases=256, pointer_row_CPU_cases=cases,
                  Item34_SavedHeight=19, active_Height_prepared=19, fixed_top_inset=35,
                  resulting_heights=sorted(heights), successful_rows=sorted(hits),
                  late_failure_allowed_to_return_height=True, assumed_base_range=[0, 29],
                  maximum_conservative_default_index=max(indices),
                  excludes_default_g_order_alias_under_these_conditions=True,
                  changed_Height23_breaks_bound_with_pixel_height=144,
                  complete_hover_graphics_and_IRQ_executed=False,
                  global_preservation_of_geometry_and_base_proved=False,
                  assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/TradeHoverIndexBoundVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, pointer_cases=cases, maximum_index=max(indices))))
    return result


if __name__ == '__main__':
    check()
