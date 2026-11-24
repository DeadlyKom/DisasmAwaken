"""Все значения Layout до классификации, включая наложение одиннадцатой точки.

Документация: ../../../Docs/MapPointChain.md#весь-байт-layout-в-преобразователе
"""
from hashlib import sha256
import json
from pathlib import Path
from CheckMapPointChain import ROOT, Simulator, PC, SP
from CheckRowHighlight import make_context


def check():
    reports = ROOT/'Tools/Disasm/Reports'
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {e['slot']: e for e in manifest['entries']}
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    group = next(g for g in json.loads(flow_bytes) if g['name'] == 'Map')
    code = {r['address']: r for r in group['instructions']}
    callers = [r for r in group['instructions'] if 0xC13F <= r['address'] <= 0xC148]
    assert [r['operation'] for r in callers] == [
        'LD HL,#993D', 'LD DE,#9970', 'BIT 7,(HL)', 'CALL Z,#D1AC']
    call_return = 0xC148 + len(bytes.fromhex(code[0xC148]['hex']))
    _, _, banks = make_context()
    baseline = bytearray(65536)
    for bank, address in ((5, 0x4000), (2, 0x8000), (1, 0xC000)):
        baseline[address:address+0x4000] = bytes(banks[bank])
    station_offset = entries[4]['offset'] + 0x993D-0x6000
    assert bytes(baseline[0x993D:0x9987]) == disk[station_offset:station_offset+0x4A]
    selected = {pc: r for pc, r in code.items() if 0xD1AC <= pc <= 0xD1ED}
    selected.update({r['address']: r for r in callers})
    # Проверка каждого исходного opcode до подготовки модельных входных данных.
    for pc, row in selected.items():
        raw = bytes.fromhex(row['hex'])
        off = entries[row['slot']]['offset'] + row['offset']
        assert disk[off:off+len(raw)] == raw == baseline[pc:pc+len(raw)]
    assert code[0xD1ED]['operation'] == 'CALL #D430'
    # Создание десяти модельных записей, за физической ёмкостью остаются исходные байты станции.
    for index in range(10):
        x = (0x7F00 + 0x1133*index) & 65535
        y = (0x80FF - 0x2101*index) & 65535
        start = 0x993D + 5*index
        baseline[start:start+5] = bytes((x >> 8, y >> 8, x & 255, y & 255, 0xA7))
    baseline[0x996F] = 0x80
    baseline[0x7000:0x7002] = bytes((0xFF, 0x3F))
    origins = ((0, 0), (65535, 65535), (0x4000, 0x4000), (0x8001, 0x7FFF), (0x00FF, 0xFF00))
    profiles = []
    observed_pcs = set()
    # Расчёт независимого результата, координаты вычитаются целыми 16-битными словами.
    for origin_x, origin_y in origins:
        for layout in range(256):
            count = layout & 15
            memory = bytearray(baseline)
            memory[0x9970] = layout
            memory[0x6300:0x6304] = bytes((origin_x & 255, origin_y & 255, origin_x >> 8, origin_y >> 8))
            before = bytes(memory)
            expected = bytearray(memory)
            expected[0x6FFE:0x7000] = call_return.to_bytes(2, 'little')
            if count >= 2:
                expected[0x6FFC:0x6FFE] = (0x9970).to_bytes(2, 'little')
                for index in range(count):
                    source = 0x993D + 5*index
                    target = 0xF800 + 5*index
                    x = ((before[source] << 8 | before[source+2])-origin_x) & 65535
                    y = ((before[source+1] << 8 | before[source+3])-origin_y) & 65535
                    expected[target:target+4] = x.to_bytes(2, 'little') + y.to_bytes(2, 'little')
            stop = 0xD1ED if count >= 2 else call_return
            cpu = Simulator(memory, {'PC': callers[0]['address'], 'SP': 0x7000})
            for steps in range(1000):
                pc = cpu.registers[PC]
                if pc == stop:
                    break
                assert pc in selected
                raw = bytes.fromhex(selected[pc]['hex'])
                assert memory[pc:pc+len(raw)] == raw
                observed_pcs.add(pc)
                cpu.run()
            else:
                raise AssertionError(('conversion_step_limit', layout, origin_x, origin_y))
            assert memory == expected, (layout, origin_x, origin_y)
            assert cpu.registers[SP] == (0x6FFE if count >= 2 else 0x7000)
            output_y = None
            if count >= 2:
                assert cpu.registers[22:24] == [0x99, 0x70]
            if count >= 11:
                output_y = int.from_bytes(memory[0xF834:0xF836], 'little')
                assert output_y == (((layout << 8) | before[0x9972])-origin_y) & 65535
            profiles.append(dict(Layout=layout, count=count, origin_X=origin_x, origin_Y=origin_y,
                CPU_steps=steps, stop_PC=stop, record10_Y=output_y, all_RAM_compared=True))
    assert len(profiles) == 1280
    # Сравнение пар с одинаковыми младшими шестью битами изолирует эффект старших битов Layout.
    compared_pairs = 0
    lookup = {(p['origin_X'], p['origin_Y'], p['Layout']): p for p in profiles}
    for x, y in origins:
        for low in range(64):
            if (low & 15) < 11:
                continue
            base = lookup[x, y, low]
            for high in range(1, 4):
                other = lookup[x, y, low | (high << 6)]
                assert (other['record10_Y']-base['record10_Y']) & 65535 == high << 14
                compared_pairs += 1
    assert compared_pairs == 300
    return dict(passed=True, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        context_helper_sha256=sha256((Path(__file__).parent/'CheckRowHighlight.py').read_bytes()).hexdigest(),
        original_STATIONF_context_checked_end_exclusive=[0x993D, 0x9987],
        original_instructions_checked=len(selected), executed_instruction_positions=len(observed_pcs),
        CPU_executions=len(profiles), profiles=profiles, upper_bit_pairs_compared=compared_pairs,
        input_point_base=0x993D, input_header=0x9970, record10_Y_low_source=0x9972,
        record10_Y_output=0xF834, count_domain=list(range(16)),
        full_RAM_compared_including_stack_residue=True, callers_stubbed=False,
        other_registers_and_T_not_independently_compared=True,
        classifier_raster_and_full_game_execution=False, all_coordinate_origins_exhausted=False,
        original_upper_bit_format_purpose_proved=False, IRQ_executed=False,
        assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = check()
    (ROOT/'Tools/Disasm/Reports/StoredMapOrderConversionVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(passed=result['passed'], CPU_executions=result['CPU_executions'],
        upper_bit_pairs=result['upper_bit_pairs_compared'], instructions=result['original_instructions_checked'])))
