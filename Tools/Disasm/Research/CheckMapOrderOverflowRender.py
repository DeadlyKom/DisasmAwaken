"""Layout как старший Y одиннадцатой точки, полный D1AC и действительный растр.

Документация ../../../Docs/MapPointChain.md#старшие-биты-layout-в-полном-проходе-за-ёмкостью
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckMapOrderHighBits import ROOT, Simulator, get_registers
from CheckRowHighlight import make_context
from CheckPreviewCoordinateMultiply import Memory
from CheckMapLine import points as raster_points
from CheckInsetFrame import bitmap_address


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {e['slot']: e for e in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    modified_bytes = (reports / 'ModifiedCode.json').read_bytes()
    code = {r['address']: r for g in json.loads(flow_bytes) if g['name'] == 'Map'
            for r in g['instructions']}
    mutable = {r['target'] + i for r in json.loads(modified_bytes)
               if r.get('target_region') == 'Map' for i in range(r['size'])}
    _, _, banks = make_context()
    baseline = bytearray(65536)
    for bank, at in ((5, 0x4000), (2, 0x8000), (1, 0xC000)):
        baseline[at:at + 0x4000] = bytes(banks[bank])
    for row in code.values():
        raw = bytes.fromhex(row['hex'])
        off = entries[row['slot']]['offset'] + row['offset']
        assert disk[off:off + len(raw)] == baseline[row['address']:row['address'] + len(raw)] == raw
    initial = get_registers(dict(PC=0xD1AC, SP=0x7FFE, HL=0x993D, DE=0x9970,
        BC=0x36C9, AF=0x5A5D, IX=0x2468, IY=0x5C3A,
        **{'^HL':0x369C, '^DE':0x47AD, '^BC':0x58BE, '^AF':0x69CF}), None, False)
    baseline[0x7FFE:0x8000] = bytes.fromhex('FF3F')
    profiles = []
    for layout in (0x0B, 0x4B, 0x8B, 0xCB):
        memory = Memory(baseline)
        cpu = Simulator(memory)
        patched = {}

        def run(entry, *, raster=False):
            cpu.registers[24], cpu.registers[12] = entry, 0x7FFE
            memory.writes, memory.recording = [], True
            clips, lines, m1 = 0, [], 0
            before_r = cpu.registers[15]
            wanted = bytearray([255] * 6144)
            for steps in range(200000):
                pc = cpu.registers[24]
                if pc == 0x3FFF:break
                row = code[pc]
                for i, original in enumerate(bytes.fromhex(row['hex'])):
                    at, actual = pc + i, memory[pc + i]
                    if actual != original:
                        assert at in mutable and patched.get(at) == actual, (pc, at)
                if raster and pc == 0xD48B:clips += 1
                if raster and pc == 0xD2EE:
                    first, second = tuple(memory[0xDE2B:0xDE2D]), tuple(memory[0xDE2D:0xDE2F])
                    assert all(0 <= x <= 127 and 0 <= y <= 95 for x, y in (first, second))
                    lines.append(dict(first=first, second=second))
                    # Независимый растр по фактически полученным концам, геометрия отсечения здесь не подменяется оракулом.
                    for x, y in raster_points(first, second):
                        wanted[bitmap_address(y) - 0x4000 + x//8] &= 255 ^ (128 >> (x & 7))
                begin = len(memory.writes)
                m1 += 2 if memory[pc] in (0xCB, 0xDD, 0xED, 0xFD) else 1
                cpu.run()
                for at, value in memory.writes[begin:]:patched[at] = value
            else:raise AssertionError(('Нет возврата', entry, layout))
            memory.recording = False
            assert cpu.registers[12] == 0x8000
            assert cpu.registers[15] == (before_r & 128) | ((before_r + m1) & 127)
            if raster:assert bytes(memory[0x4000:0x5800]) == bytes(wanted)
            return dict(instructions=steps, M1=m1, writes=len(memory.writes),
                        clip_calls=clips, raster_calls=lines)

        cpu.registers[:] = initial
        cpu.registers[4:6] = [240, 248]
        run(0xC49B)
        cpu.registers[6:8], cpu.registers[4:6] = [95, 127], [0, 0]
        run(0xD0C3)
        # Десять физических точек, ограничитель и десять настоящих индексов.
        for i in range(10):
            x, y = 0x4000 + 10 + i*9, 0x4000 + 10 + i*5
            memory[0x993D + 5*i:0x9942 + 5*i] = bytes((x >> 8, y >> 8, x & 255, y & 255, 0xA7))
        memory[0x996F], memory[0x9970] = 0x80, layout
        memory[0x9971:0x997B] = bytes(i*5 for i in range(10))
        # Одиннадцатый индекс физически принадлежит соседнему ключу карты, новая память не вводится.
        memory[0x997B] = 50
        memory[0x6300:0x6304] = bytes.fromhex('00004040')
        memory[0x4000:0x5B00] = [255] * 6912
        source_before = bytes(memory[0x993D:0x9987])
        cpu.registers[:] = initial
        result = run(0xD1AC, raster=True)
        assert bytes(memory[0x993D:0x9987]) == source_before
        assert bytes(memory[0x5800:0x5B00]) == b'\xFF' * 768
        expected_y = ((layout << 8) | 5) - 0x4000 & 65535
        assert bytes(memory[0xF832:0xF836]) == b'\x00\x40' + expected_y.to_bytes(2, 'little')
        expected_code = 0x69 if expected_y & 32768 else 0xA5
        assert memory[0xF836] == expected_code
        assert result['clip_calls'] == 1 and len(result['raster_calls']) == 10
        profiles.append(dict(Layout=layout, count=11, mode='Clear', record10_X=0x4000,
            record10_Y=expected_y, record10_code=expected_code, **result,
            changed_bitmap_bytes=sum(v != 255 for v in memory[0x4000:0x5800]),
            bitmap_sha256=sha256(bytes(memory[0x4000:0x5800])).hexdigest(),
            PC=cpu.registers[24], SP=cpu.registers[12],
            full_registers=list(cpu.registers), source_list_and_header_unchanged=True,
            bitmap_compared_to_independent_raster_of_actual_clipped_endpoints=True))
    assert len({p['bitmap_sha256'] for p in profiles}) == 4
    dependencies = [Path(__file__), Path(__file__).with_name('CheckMapLine.py')]
    report = dict(passed=True, profiles=profiles, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(), modified_code_sha256=sha256(modified_bytes).hexdigest(),
        dependency_sha256={p.relative_to(ROOT).as_posix():sha256(p.read_bytes()).hexdigest() for p in dependencies},
        original_Map_instructions_checked=len(code), origin_X=0x4000, origin_Y=0x4000,
        max_column=127, max_row=95, physical_extra_order_index_address=0x997B,
        extra_order_index_value=50, differing_input_between_profiles='Layout bits 7..6 only',
        scope='Подготовленный N=11 за ёмкостью обоих массивов, соседний байт ключа подставлен как индекс 50. Полный D1AC, классификация, отсечение и десять растровых вызовов до RET. Независимый растр использует фактические отсечённые концы, геометрия отсечения и все конечные регистры целиком не сверяются независимым оракулом. Штатное получение N=11 не доказано.',
        upper_bits_independent_mode_proved=False, natural_input_proved=False,
        assembly_executed=False, native_execution=False, IRQ_executed=False)
    (reports / 'MapOrderOverflowRenderVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, profiles=[{k:p[k] for k in ('Layout','record10_Y','record10_code','instructions','changed_bitmap_bytes')} for p in profiles])))
    return report


if __name__ == '__main__':check()
