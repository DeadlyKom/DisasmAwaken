"""Статический домен RowEntry при допустимом видимом интервале спрайта.

Документация: ../../../Docs/VoxelSpriteClipBounds.md#домен-изменяемого-перехода-rowentry
CPU, генераторы исходников и сборка не запускаются.
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    digest = sha256(disk).hexdigest()
    assert digest == '55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entry = next(row for row in manifest['entries'] if row['slot'] == 21)
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    code = {row['address']: row for region in json.loads(flow_bytes)
            if region['name'] == 'Voxel' for row in region['instructions']}
    # Проверка всех исходных инструкций подготовки цели и развёрнутых групп.
    checked = 0
    for pc, row in code.items():
        if not (0xED21 <= pc < 0xED33 or 0xEE16 <= pc < 0xF931):
            continue
        raw = bytes.fromhex(row['hex'])
        assert row['slot'] == 21
        physical = entry['offset'] + row['offset']
        assert disk[physical:physical + len(raw)] == raw
        checked += 1
    # Проверка цепочки расчёта 84*g и обоих мест записи её результата.
    expected = {
        0xEE16: 'LD A,#00', 0xEE18: 'ADD A,C', 0xEE19: 'RRA',
        0xEE1A: 'LD A,#0F', 0xEE1C: 'JR NC,#EE27',
        0xEE1E: 'LD A,(#EE4A)', 0xEE21: 'CP #38',
        0xEE23: 'JR Z,#EE26', 0xEE25: 'INC C', 0xEE26: 'XOR A',
        0xEE27: 'LD (#F8B5),A', 0xEE2A: 'LD (#F8DB),A',
        0xEE2D: 'SRL C', 0xEE2F: 'LD A,#20', 0xEE31: 'SUB C',
        0xEE32: 'JP NC,#EE36', 0xEE35: 'XOR A',
        0xEE36: 'LD L,A', 0xEE37: 'LD H,#00',
        0xEE39: 'LD C,L', 0xEE3A: 'LD B,H',
        0xEE3B: 'ADD HL,HL', 0xEE3C: 'ADD HL,HL',
        0xEE3D: 'ADD HL,BC', 0xEE3E: 'ADD HL,HL',
        0xEE3F: 'ADD HL,HL', 0xEE40: 'ADD HL,BC',
        0xEE41: 'ADD HL,HL', 0xEE42: 'ADD HL,HL',
        0xEE43: 'LD BC,#EE7A', 0xEE46: 'ADD HL,BC',
        0xEE47: 'LD (#F921),HL', 0xEE4A: 'JR NC,#EE53',
        0xEE4C: 'INC HL', 0xEE4D: 'INC HL',
        0xEE4E: 'INC HL', 0xEE4F: 'INC HL',
        0xEE50: 'LD (HL),#00', 0xEE52: 'DEC HL',
        0xEE53: 'LD (#EE78),HL', 0xEE77: 'JP #0000',
    }
    assert all(code[pc]['operation'] == op for pc, op in expected.items())
    # Проверка установленных подготовителем операндов левого края.
    parity_preparation = {
        0xED21: 'LD E,B', 0xED22: 'LD A,E',
        0xED23: 'LD (#EE17),A', 0xED26: 'SRL E',
        0xED28: 'LD A,#30', 0xED2A: 'JR NC,#ED30',
        0xED2C: 'INC C', 0xED2D: 'INC C',
        0xED2E: 'LD A,#38', 0xED30: 'LD (#EE4A),A',
    }
    assert all(code[pc]['operation'] == op for pc, op in parity_preparation.items())
    parity_writers = [row for row in code.values()
                      if row['operation'] == 'LD (#EE4A),A']
    assert len(parity_writers) == 1
    # Проверка границ инструкций каждого возможного входа и байта временной маски.
    targets = []
    for group in range(32):
        base = 0xEE7A + 84 * group
        assert [code[base + offset]['operation'] for offset in (0, 1, 2, 3)] == [
            'LD E,H', 'ADD HL,SP', 'LD A,(DE)', 'AND #F0']
        assert bytes.fromhex(code[base + 3]['hex']) == bytes.fromhex('E6F0')
        targets.append(dict(group=group, even_entry=base, odd_entry=base + 3,
                            mask_operand=base + 4))
    # Перебор всех непустых интервалов уже отсечённого горизонтального окна.
    frequencies = Counter()
    for left in range(64):
        for right in range(left + 1, 65):
            width = right - left
            odd = left & 1
            # Расчёт C с учётом двух INC C при нечётном левом крае.
            c = width + 2 * odd
            if ((left + c) & 1) and not odd:
                c += 1
            assert 1 <= c <= 65
            group = 32 - (c >> 1)
            independent_columns = (right + 1) // 2 - left // 2
            assert 1 <= independent_columns <= 32
            assert group == 32 - independent_columns
            # Расчёт адреса последовательностью удвоений исходного кода.
            value = group
            value = 2 * value
            value = 2 * value
            value += group
            value = 2 * value
            value = 2 * value
            value += group
            value = 2 * value
            value = 2 * value
            assert value == 84 * group
            base = 0xEE7A + value
            assert base <= 0xFFFF
            target = base + 3 * odd
            assert target in code
            frequencies[target] += 1
    assert sum(frequencies.values()) == 2080
    assert set(frequencies) == {row[key] for row in targets
                                for key in ('even_entry', 'odd_entry')}
    return dict(passed=True, original_disk_sha256=digest,
                control_flow_sha256=sha256(flow_bytes).hexdigest(),
                checked_physical_instructions=checked,
                visible_horizontal_intervals=2080, dynamic_targets=64,
                targets=targets,
                target_interval_counts={f'{pc:04X}': count for pc, count in sorted(frequencies.items())},
                requires_valid_visible_bounds_and_original_preparation=True,
                arbitrary_SMC_or_concurrent_writers_excluded=False,
                source_sampling_or_full_raster_verified=False,
                CPU_executed=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    output = ROOT / 'Tools/Disasm/Reports/VoxelSpriteRowEntriesInspection.json'
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(result['visible_horizontal_intervals'], result['dynamic_targets'])
