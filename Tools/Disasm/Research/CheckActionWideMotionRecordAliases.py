"""Область обхода широких векторов для полного байтового счётчика.

Документация: ../../../Docs/ActionWideMotionPrefix.md#полный-байтовый-счётчик-и-хвосты-объектов
Поля EYE/STP: ../../../Docs/ActionInputContextData.md#условные-записи-префиксом-движения
NEWS: ../../../Docs/StationNewsTransfer.md#условные-записи-широкого-обхода
"""
from hashlib import sha256
from pathlib import Path
import json

from CheckActionParameterActivation import flat_action
from CheckIntro import ROOT
from CheckMusic import Simulator, get_registers, PC, SP


def check_slot_borrow(baseline, disk, entries, flow, reports):
    """Заём из хвоста одного слота переходит в код доступности следующего."""
    from CheckActionParameterActivation import RecordedBanks
    from CheckControlsTextQueue import base_memory
    from skoolkit.simutils import F, IYh, IYl

    symbols = json.loads((reports / 'Symbols.json').read_bytes())
    root = 'ActionObjectRecords.'
    start, marker = symbols[root+'Record00'], symbols[root+'EndMarker']
    assert start == 0xA100 and marker == start+25*64 == 0xA740
    begin = entries[17]['offset'] + start - 0x6000
    assert disk[begin:begin+26*64] == bytes(baseline[start:marker+64])
    assert all(baseline[a:a+2] == [0, 0] for a in (0xE5B3, 0xE5D2, 0xE5ED))
    controls = base_memory()
    ranges = ((17, 'Action', 0x688A, 0x697D), (17, 'Action', 0x69BE, 0x6A6E),
              (17, 'Action', 0xE9A1, 0xE9C2), (23, 'Controls', 0xF094, 0xF0ED))
    for slot, region, first, end in ranges:
        instructions = next(g['instructions'] for g in flow if g['name'] == region)
        pc = first
        memory = baseline if slot == 17 else controls
        for row in instructions:
            if first <= row['address'] < end:
                assert row['address'] == pc and row['slot'] == slot
                offset = entries[slot]['offset'] + row['offset']
                raw = bytes.fromhex(row['hex'])
                assert disk[offset:offset+len(raw)] == raw == bytes(memory[pc:pc+len(raw)])
                pc += len(raw)
        assert pc == end
    masks = entries[23]['offset'] + 0xF0ED - 0xDADE
    assert disk[masks:masks+32] == bytes(controls[0xF0ED:0xF10D])

    def run(cpu, pc):
        cpu.registers[SP] = 0xBFFE
        cpu.run(start=pc, stop=0x3FFF)
        assert cpu.registers[SP] == 0xC000

    def move_and_find(cpu, p, x):
        # Оба входа выполняются до RET. Для второго восстанавливается только SP.
        m = cpu.memory
        run(cpu, 0x688A)
        assert bytes(m[p:p+4]) == (0x007FFFFF+x).to_bytes(4, 'little')
        assert bytes(m[marker:marker+64]) == bytes(baseline[marker:marker+64])
        assert m[0xBFFE] == 255 and m[0xBFFF] == 63
        run(cpu, 0xE9A1)
        ptr = cpu.registers[IYh]*256 + cpu.registers[IYl]
        assert ptr == p+1+64*(x == 0)
        assert bool(cpu.registers[F] & 64) == (ptr == marker)

    # Сплошная проверка всех 24 границ, достижимых байтовым счётчиком.
    assert 0x9B27 + 255*12 - 1 == 0xA71A
    assert (symbols[root+'Record18.Unknown3F']-0x9B27)//12 + 1 == 259
    counts = []
    for r in range(24):
        p = symbols[root+f'Record{r:02X}.Unknown3F']
        assert p+1 == symbols[root+f'Record{r+1:02X}.Components.Component0.Low']
        assert p == 0xA13F+64*r and baseline[p:p+4] == [0, 0, 0x80, 0]
        q, offset = divmod(p-0x9B27, 12)
        assert offset == 4*(r % 3) and q == 130 + (16*r)//3
        counts.append(q+1)
        for x in range(256):
            m = baseline.copy()
            m[0x688B], m[p] = q+1, x
            m[0xBFFE:0xC000] = [255, 63]
            move_and_find(Simulator(m), p, x)

    # Контроль через реальную отрисовку. Пара положений отменяет маску
    # в #A0FF и #A11F. В пуле изменяется только последний байт Record00.
    calls = 0
    for x in range(256):
        banks = [bytearray(16384) for _ in range(8)]
        for bank, a in ((0, 0xC000), (2, 0x8000), (5, 0x4000)):
            banks[bank][:] = bytes(baseline[a:a+16384])
        banks[1][:] = bytes(controls[0xC000:])
        m = RecordedBanks(banks=banks, out7ffd=0x11)
        m[0xBFFE], m[0xBFFF], m[0x688B] = 255, 63, counts[0]
        cpu = Simulator(m)
        for phase in range(8):
            if x & (0x80 >> phase):
                for high in (0xFE, 0xFF):
                    m[0x9B19], m[0x9B1A] = 0xF0+phase, high
                    run(cpu, 0xF094)
                    calls += 1
        expected = baseline[0xA0FF:marker+64]
        expected[64] = x
        assert list(m[0xA0FF:marker+64]) == expected
        m.out7ffd(0x10)
        move_and_find(cpu, start+63, x)
    assert calls == 2048
    return dict(cases=len(counts)*256, first_tail_last_byte_on_disk=begin+63,
                first_counts_by_boundary=counts, marker_boundary_count_required=259,
                first_slot_marker_profiles=256, marker_calls=calls, count_and_position_prepared=True,
                original_near_search_and_movement_return_executed=True, separate_free_slot_search=True,
                natural_call_order_or_large_count_proved=False)


def check(*, eye_aliases=False, news_aliases=False):
    assert not (eye_aliases and news_aliases)
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    entries = {r['slot']: r for r in manifest['entries']}
    flow = json.loads(flow_bytes)
    code = {r['address']: r for g in flow if g['name'] == 'Action'
            for r in g['instructions'] if 0x688A <= r['address'] < 0x6950}
    for row in code.values():
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
    assert code[0x68C9]['operation'] == 'LD IY,#9B27'
    assert code[0x6946]['operation'] == 'LD BC,#000C'
    assert code[0x6949]['operation'] == 'ADD IY,BC'
    assert code[0x694D]['operation'] == 'JP NZ,#68CD'

    baseline = flat_action()
    # Проверка фактической перенесённой копии каждой исследуемой инструкции.
    for pc, row in code.items():
        raw = bytes.fromhex(row['hex'])
        assert bytes(baseline[pc:pc + len(raw)]) == raw
    tails = {0xA100 + 64 * index + offset for index in range(26) for offset in range(0x27, 0x40)}
    covered_tails = set()
    profiles = []
    first_tail = None
    first_eye_writes={}
    eye_profiles=[]
    news_first_writes={}
    param11_addresses={0xA111+64*index for index in range(25)}
    param11_first_writes={}
    news_profiles=[]
    for count in range(256):
        memory = baseline.copy()
        memory[0x688B] = count
        # Нулевые исходные смещения дают шаг +1 по каждой из трёх осей.
        for address in (0xE5B3, 0xE5D2, 0xE5ED):
            memory[address:address + 2] = [0, 0]
        memory[0xBFFE:0xC000] = [255, 63]
        expected = memory.copy()
        for address in range(0x9B27, 0x9B27 + 12 * count, 4):
            value = int.from_bytes(bytes(expected[address:address + 4]), 'little')
            expected[address:address + 4] = list(((value - 1) & 0xFFFFFFFF).to_bytes(4, 'little'))
        cpu = Simulator(memory)
        cpu.registers[:] = get_registers({'PC': 0x688A, 'SP': 0xBFFE, 'IY': 0x1357}, None, False)
        data_writes = []
        eye_writes=[]
        news_writes=[]
        for steps in range(40000):
            pc = cpu.registers[PC]
            if pc in (0x6950, 0x3FFF):
                break
            assert pc in code
            operation = code[pc]['operation']
            eye_write=None
            news_write=None
            param11_write=None
            if operation.startswith('LD (IY+'):
                displacement = int(operation.split('#')[1].split(')')[0], 16)
                address = cpu.registers[10] * 256 + cpu.registers[11] + displacement
                data_writes.append(address)
                if address in param11_addresses:
                    param11_write=dict(count=count,pc=pc,address=address,before=memory[address],
                                       record=(address-0xA111)//64,
                                       wide_vector_index=(address-0x9B27)//12,
                                       component=((address-0x9B27)%12)//4,byte_in_component=2)
                if eye_aliases and 0x9B98<=address<0x9BA1:
                    eye_write=dict(pc=pc,address=address,before=memory[address],
                                   wide_vector_index=(address-0x9B27)//12)
                if news_aliases and 0x9C41<=address<0x9C48:
                    news_write=dict(pc=pc,address=address,before=memory[address],
                        wide_vector_index=(address-0x9B27)//12,
                        component=((address-0x9B27)%12)//4,byte_in_component=(address-0x9B27)%4)
                if address == 0xA127 and first_tail is None:
                    first_tail = dict(count=count, pc=pc, address=address,
                        prior_value=memory[address], source_register=operation.rsplit(',', 1)[1],
                        value=cpu.registers[7], wide_vector_index=(address - 0x9B27) // 12)
            cpu.run()
            if param11_write is not None:
                param11_write['after']=memory[param11_write['address']]
                param11_first_writes.setdefault(param11_write['address'],param11_write)
            if eye_write is not None:
                eye_write['after']=memory[eye_write['address']]
                eye_writes.append(eye_write)
                first_eye_writes.setdefault(eye_write['address'],dict(count=count,**eye_write))
            if news_write is not None:
                news_write['after']=memory[news_write['address']]
                news_writes.append(news_write)
                news_first_writes.setdefault(news_write['address'],dict(count=count,**news_write))
        else:
            raise AssertionError(('Предел обхода', count, cpu.registers[PC]))
        assert data_writes == list(range(0x9B27, 0x9B27 + 12 * count))
        assert memory[0x9B27:0xA71B] == expected[0x9B27:0xA71B]
        assert cpu.registers[PC] == (0x6950 if count else 0x3FFF)
        assert cpu.registers[SP] == (0xBFFE if count else 0xC000)
        if count:
            assert cpu.registers[10] * 256 + cpu.registers[11] == 0x9B27 + 12 * count
            assert all(memory[p:p + 2] == [1, 0] for p in (0x68D5, 0x68FD, 0x6925))
        touched = tails.intersection(data_writes)
        covered_tails.update(touched)
        profiles.append(dict(count=count, instructions=steps, data_writes=len(data_writes),
            tail_bytes_written=len(touched), last_data_address=data_writes[-1] if data_writes else None))
        if eye_aliases:
            expected_eye=list(range(0x9B98,min(0x9BA1,0x9B27+12*count)))
            assert [row['address'] for row in eye_writes]==expected_eye
            if count in (0,6,9,10,11,255):
                eye_profiles.append(dict(count=count,writes=eye_writes))
        if news_aliases:
            assert [row['address'] for row in news_writes]==list(range(0x9C41,min(0x9C48,0x9B27+12*count)))
            if count in (0,6,23,24,25,255):
                news_profiles.append(dict(count=count,writes=news_writes))
    assert first_tail['count'] == 129 and first_tail['pc'] == 0x68E2
    assert first_tail['wide_vector_index'] == 128
    assert first_tail['prior_value'] == 0 and first_tail['value'] == 255
    assert covered_tails == {0xA100 + 64 * i + o for i in range(24) for o in range(0x27, 0x40)}
    assert set(param11_first_writes)==param11_addresses
    assert all(row['count']==row['wide_vector_index']+1 for row in param11_first_writes.values())
    report = dict(passed=True, method='original_wide_motion_prefix_all_byte_counts',
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_instructions_checked=len(code), count_operand=0x688B,
        cases=256, axis_steps=[1, 1, 1], original_six_vector_count_not_enforced_by_loop=True,
        list_base=0x9B27, stride=12, maximum_count=255, maximum_data_address=0xA71A,
        exact_data_write_order_checked=True, entire_possible_data_region_compared=True,
        positive_counts_stop_before_call=0x6950, zero_count_ordinary_return_checked=True,
        first_Unknown27_write=first_tail, distinct_tail_bytes_written=len(covered_tails),
        parameter11_first_coordinate_writes=list(param11_first_writes.values()),
        complete_physical_record_tails_touched=list(range(24)), profiles=profiles,
        count_is_prepared_fixture=True, full_count_writer_graph_proved=False,
        later_near_search_executed=False, full_function_return_for_positive_counts=False,
        all_arithmetic_step_combinations_checked=False, intended_tail_field_role_proved=False,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    if eye_aliases:
        assert set(first_eye_writes)==set(range(0x9B98,0x9BA1))
        assert all(row['count']==(10 if address<0x9B9F else 11)
                   for address,row in first_eye_writes.items())
        report=dict(passed=True,method='original_wide_motion_prefix_EYE_STP_write_aliases',
                    original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
                    original_instructions_checked=len(code),cases=256,axis_steps=[1,1,1],
                    count_operand=0x688B,list_base=0x9B27,stride=12,
                    watched_range=[0x9B98,0x9BA1],first_writes=list(first_eye_writes.values()),
                    selected_profiles=eye_profiles,all_byte_count_write_addresses_checked=True,
                    all_32_bit_coordinate_results_compared=True,
                    exact_data_write_order_checked=True,count_is_prepared_fixture=True,
                    positive_counts_stop_before_call=0x6950,
                    full_function_return_for_positive_counts=False,
                    full_count_writer_graph_proved=False,intended_EYE_STP_roles_proved=False,
                    IRQ_executed=False,assembly_executed=False,native_execution=False)
    if news_aliases:
        assert set(news_first_writes)==set(range(0x9C41,0x9C48))
        assert all(row['count']==(24 if address<0x9C47 else 25)
                   for address,row in news_first_writes.items())
        report=dict(passed=True,method='original_wide_motion_prefix_NEWS_write_aliases',
            source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
            original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
            original_instructions_checked=len(code),cases=256,axis_steps=[1,1,1],
            count_operand=0x688B,list_base=0x9B27,stride=12,watched_range=[0x9C41,0x9C48],
            first_writes=list(news_first_writes.values()),selected_profiles=news_profiles,
            writes_derived_from_executed_original_indexed_instructions=True,
            all_32_bit_results_in_entire_possible_region_compared=True,exact_write_order_checked=True,
            count_is_prepared_fixture=True,positive_counts_stop_before_call=0x6950,
            full_count_writer_graph_proved=False,NEWS_gameplay_roles_proved=False,
            IRQ_executed=False,assembly_executed=False,native_execution=False)
    if not eye_aliases and not news_aliases:
        report['slot_boundary_borrow'] = check_slot_borrow(baseline, disk, entries, flow, reports)
    filename=('ActionNewsWideMotionWriteAliasesVerification.json' if news_aliases else
              'ActionEyeWideMotionWriteAliasesVerification.json' if eye_aliases else
              'ActionWideMotionRecordAliasesVerification.json')
    (reports / filename).write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    keys=('passed','cases','original_instructions_checked') if (eye_aliases or news_aliases) else (
        'passed','cases','original_instructions_checked','first_Unknown27_write','distinct_tail_bytes_written')
    print(json.dumps({key: report[key] for key in keys}, ensure_ascii=False))


if __name__ == '__main__':
    check()
