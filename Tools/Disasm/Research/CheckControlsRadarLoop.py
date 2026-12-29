"""Полный E291: фазовый фон, фильтр записей, линии и маски значков."""
from collections import Counter
from itertools import product
from hashlib import sha256
from pathlib import Path
import json

from CheckControlsRasterBackground import pixel_address
from CheckControlsTextQueue import base_memory
from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers


def signed(byte):
    return (byte ^ 128) - 128


def scale(value):
    quarter = value // 4
    return quarter + (quarter + 1) // 2


def check_assembly_inputs(baseline):
    """Сопоставление констант и физических инструкций DrawRadar с записью CONTROL."""
    import re
    from ControlsRadarLoopFacts import name_radar_instruction
    reports = ROOT/'Tools/Disasm/Reports'
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry, = (e for e in manifest['entries'] if e['slot'] == 23)
    region, = (r for r in json.loads((reports/'ControlFlow.json').read_bytes()) if r['name']=='Controls')
    code = [op for op in region['instructions'] if 0xE291 <= op['address'] < 0xE65D]
    source = (ROOT/'Source/Controls/DrawRadar.asm').read_text('utf8')
    commands = [op for line in source.splitlines()
                if (op := line.split(';')[0].split(':')[-1].strip())
                and not op.lower().startswith(('module ', 'endmodule'))]
    constants = (ROOT/'Includes/Const/Include.inc').read_text('utf8')
    numbers = {}
    for group in ('ControlsRadarConst', 'ControlsThreeRowGlyphConst', 'ScreenConst', 'ActionClass20SpawnConst'):
        part = constants.split('module '+group+'\n')[1].split('endmodule')[0]
        for name, value in re.findall(r'^(\w+) +equ +#([0-9A-Fa-f]+) ', part, re.M):
            numbers[group+'.'+name] = int(value,16)
    symbols = json.loads((reports/'Symbols.json').read_bytes())
    numbers['ControlsRasterReturns.Index00'] = symbols['ControlsRasterReturns.Index00']
    counts = Counter()
    for op, text in zip(code, commands, strict=True):
        raw = bytes.fromhex(op['hex'])
        pc = op['address']
        assert op['slot'] == entry['slot'] and pc-op['offset'] == 0xDADE
        start = entry['offset'] + op['offset']
        assert disk[start:start+len(raw)] == raw == bytes(baseline[pc:pc+len(raw)])
        literal = op['operation'].replace(',', ', ')
        mapped = name_radar_instruction(pc, literal)
        if mapped != literal:
            assert text == mapped, (pc, text, mapped)
        name = text.split()[-1]
        if name in numbers:
            value = numbers[name]
            assert len(raw) in (2, 3) and int.from_bytes(raw[1:], 'little') == value
            assert text[:-len(name)].replace(' ', '') == op['operation'].split('#')[0].replace(' ', '')
            counts[name] += 1
    assert len(code) == 650 and counts.total() == 117
    assert len([k for k in counts if k.startswith('ControlsRadarConst.')]) == 22
    assert counts['ControlsRasterReturns.Index00'] == 2
    assert counts['ScreenConst.PixelOffsetMask'] == 24
    assert numbers['ControlsRadarConst.RowEnd'] == pixel_address(64,104) + 10
    assert numbers['ControlsRadarConst.CenterTop'] == pixel_address(103,143)
    assert numbers['ControlsRadarConst.CenterMiddle'] == pixel_address(103,144)
    for p in range(8):
        mask = symbols[f'ControlsObjectClearMasks.Phase{p:02X}']
        assert mask == 0xE68D+6*p
        assert symbols[f'ControlsObjectGlyphs.Solid{p:02X}'] == symbols['ControlsObjectGlyphs.Solid00']+6*p
        assert mask+2 == symbols['ControlsObjectGlyphPointers.Kind00']+2*(25+3*p)
    return dict(instructions=len(code), checked_operands=counts.total(), references=counts,
                image_sha256=manifest['sha256'])


def check_class_selection(baseline):
    """От E291 до внешнего RET, включая исходные фильтры, фон и три строки значка."""
    from CheckActionNoiseExit import ROM48, ROM128
    # Экран и регистры создаются до входа, индекс после фильтра не подставляется.
    # Читаем две настоящие ROM и различимые экранные байты по адресу, полученному из масок.
    variants = []
    for path in (ROM48, ROM128[1]):
        memory = bytearray(baseline)
        rom = Path(path).read_bytes()
        assert len(rom) == 0x4000
        memory[:0x4000] = rom
        memory[0x4000:0x5B00] = bytes((37*i+51)&255 for i in range(6912))
        memory[0xA78F:0xA791] = bytes(2)
        memory[0xE2B0] = memory[0xE2BC] = 0
        memory[0xBFFE:0xC000] = b'\xff\x3f'
        memory[0xA101], memory[0xA140], memory[0xA141] = 1, 128, 128
        memory[0xA11D] = memory[0xA11F] = 0
        before = bytearray(memory)
        background = before[0x4000:0x5B00]
        for y in range(104,184):
            ptr = pixel_address(64,y)-0x4000
            background[ptr:ptr+10] = bytes([85]*10 if y%16==7 else [128 if not y%2 else 0, 0]*5)
        for y, x in product(range(143,146),range(103,106)):
            background[pixel_address(x,y)-0x4000] |= 128 >> (x&7)
        cpu = Simulator(memory)
        r = cpu.registers
        initial = get_registers({'PC':0xE291, 'SP':0xBFFE}, None, False)
        tests, addresses = Counter(), set()
        extra = []
        alias_classes = {kind+3*phase+top for kind in (25,26) for phase in range(8) for top in (0,128)}
        phases = set()
        for cx, force, cls in product((0,4,8,12,16,24,32,40), (0,255), range(256)):
            x = 104+scale(cx)
            phase = x & 7
            phases.add(phase)
            memory[:] = before
            memory[0xA11B], memory[0x9C2B], memory[0xA112] = cx, force, cls
            expected = background.copy()
            if cls in (20,21):
                tests['filtered'] += 1
            else:
                idx = 1 if force else cls & 127
                table = 0xE65D+2*idx
                base = memory[table] | memory[table+1]<<8
                start = (base + 6*phase)&65535
                mask = 65535 ^ (0xE000>>phase)
                pixels = bytes(memory[(start+i)&65535] for i in range(6))
                if force:
                    tests['forced'] += 1
                elif cls in alias_classes:
                    assert base==0 and pixels==rom[6*phase:6*phase+6]
                    addresses.update((table, table+1))
                    tests['mask_pair_as_pointer'] += 1
                elif cls in (0x94,0x95):
                    assert (table,base) == ((0xE685,0x4080) if cls==0x94 else (0xE687,0x1020))
                    tests['pixel_pair_as_pointer'] += 1
                    extra.append(dict(class_code=cls, phase=phase, pixel_source=start, pixels=pixels.hex()))
                else:
                    tests['other'] += 1
                for i,value in enumerate(pixels):
                    row,column = divmod(i,2)
                    a = pixel_address(x,144+row)+column-0x4000
                    expected[a] = (expected[a] & ((mask>>(8-8*column))&255)) | value
            r[:] = initial
            cpu.run(0xE291, 0x3FFF)
            assert r[SP] == 0xC000 and memory[0x4000:0x5B00] == expected, (cls,force,cx)
        assert phases == set(range(8)) and len(addresses)==32
        assert tests == dict(filtered=32,forced=2032,mask_pair_as_pointer=256,
                             pixel_pair_as_pointer=16,other=1760)
        variants.append(dict(rom_sha256=sha256(rom).hexdigest(), cases=tests.total(),
                             counts=tests, conditional_mask_offsets=sorted(a-0xE68D for a in addresses),
                             selected_examples=extra))
    return dict(variants=variants, cases=sum(p['cases'] for p in variants), entry=0xE291,
                inputs_prepared=True, real_class_generation_proved=False, attributes_compared=True)


def main():
    baseline = base_memory()
    counts = Counter()
    fixtures = ((0, 0, 0), (7, 8, 4), (0x80, 0, 1), (1, 0x80, 2),
                (1, 0, 0x80), (127, 0, 0), (0x81, 0, 0),
                (0, 100, 0x81), (0, 0x9C, 127), (28, 70, 25), (0, 0, 32),
                (0, 127, 176), (0, 129, 96))
    for phase, (cx, height, cy), cls, force in product(range(16), fixtures, (0, 1, 12, 20, 21), (0, 255)):
        memory = list(baseline)
        memory[0xBFFE:0xC000] = [255, 63]
        memory[0xA78F:0xA791] = [0, 0]
        memory[0xE2B0], memory[0xE2BC] = 0, phase
        memory[0xA101], memory[0xA112], memory[0xA140], memory[0xA141] = 1, cls, 128, 128
        memory[0xA11B], memory[0xA11D], memory[0xA11F], memory[0x9C2B] = cx, height, cy, force
        expected = memory[0x4000:0x5800]
        rows = list(range(phase, 16)) + list(range(16)) * 4 + (list(range(16 - phase, 16)) if phase else [])
        for y, row in enumerate(rows, 104):
            address = pixel_address(64, y) - 0x4000
            expected[address:address + 10] = [85] * 10 if row == 15 else [128 if row % 2 == 0 else 0, 0] * 5

        def pixel(x, y):
            expected[pixel_address(x, y) - 0x4000] |= 128 >> (x & 7)

        for y, x in product((143, 144, 145), (103, 104, 105)):
            pixel(x, y)
        x, y = 104 + scale(signed(cx)), 144 + scale(-signed(cy))
        if cls not in (20, 21) and 128 not in (cx, height, cy) and 64 <= x < 141 and 107 <= y < 181:
            h = signed(height) // 4
            if h >= 0:
                for row in range(y, min(y + h, 181)):
                    pixel(x, row)
                glyph_y = y + h if y + h < 181 else None
            else:
                for row in range(y, max(y + h, 107), -1):
                    pixel(x, row)
                glyph_y = y + h - 2 if y + h >= 107 else y if y == 107 else None
            if glyph_y is not None:
                code = 1 if force else cls
                source = baseline[0xE65D + 2 * code] | baseline[0xE65E + 2 * code] << 8
                source += 6 * (x & 7)
                mask = ~(0xE000 >> (x & 7))
                for row in range(3):
                    address = pixel_address(x, glyph_y + row) - 0x4000
                    for byte, shift in ((0, 8), (1, 0)):
                        expected[address + byte] = (expected[address + byte] & ((mask >> shift) & 255)) | baseline[source + 2 * row + byte]
                counts['glyph'] += 1
            else:
                counts['clipped_stem'] += 1
        else:
            counts['skipped'] += 1
        sim = Simulator(memory)
        sim.registers[:] = get_registers({'PC': 0xE291, 'SP': 0xBFFE}, None, False)
        sim.run(0xE291, 0x3FFF)
        context = (phase, cx, height, cy, cls, force)
        assert sim.registers[PC] == 0x3FFF and sim.registers[SP] == 0xC000, context
        actual = memory[0x4000:0x5800]
        assert actual == expected, (context, [(i, a, b) for i, (a, b) in enumerate(zip(actual, expected)) if a != b][:12])
        counts['cases'] += 1
    assert counts['glyph'] and counts['skipped'] and counts['clipped_stem']
    report = dict(passed=True, total_cases=counts['cases'], outcomes=dict(counts),
                  source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  operands=check_assembly_inputs(baseline), full_class_selection=check_class_selection(baseline),
                  whole_screen_bitmap_compared=True, assembly_executed=False, native_execution=False)
    payload = json.dumps(report, indent=2) + '\n'
    (ROOT / 'Tools/Disasm/Reports/ControlsRadarLoopVerification.json').write_text(payload, encoding='utf-8')
    print(counts, report['operands']['checked_operands'], report['full_class_selection']['cases'])


if __name__ == '__main__':
    main()
