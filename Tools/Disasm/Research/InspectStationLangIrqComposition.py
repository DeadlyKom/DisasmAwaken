"""Составное доказательство сохранности физического LANG 6 при штатном станционном IRQ.

Документация: ../../../Docs/StationInterrupt.md#составная-сохранность-lang-при-irq
"""
from hashlib import sha256
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[3]


def load_proof(name, producer, key):
    path = f'Tools/Disasm/Reports/{name}.json'
    data = (ROOT / path).read_bytes()
    proof = json.loads(data)
    assert proof['passed']
    assert proof[key] == sha256((ROOT / producer).read_bytes()).hexdigest(), producer
    for field in ('dependencies_sha256', 'source_sha256'):
        values = proof.get(field, {})
        if isinstance(values, str):
            assert field == 'source_sha256' and name == 'MusicInputDependenciesVerification'
            values = {'Tools/Disasm/Extracted/Active/10_MUZ1.C.bin': values}
        for filename, digest in values.items():
            assert sha256((ROOT / filename).read_bytes()).hexdigest() == digest, filename
    assert proof['original_disk_sha256'] == sha256((ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest()
    return proof, dict(path=path, sha256=sha256(data).hexdigest())


def registers(code):
    assert all(not row['operation'].startswith(('IM ', 'LD I,')) for row in code.values())
    names = ('HL', 'DE', 'BC', 'AF', "HL'", "DE'", "BC'", "AF'", 'IX', 'IY')
    state = {name: name for name in names}
    stack = []
    saved = []

    def exchange(op):
        if op == 'EXX':
            for name in ('HL', 'DE', 'BC'):
                state[name], state[name + "'"] = state[name + "'"], state[name]
        elif op == "EX AF,AF'":
            state['AF'], state["AF'"] = state["AF'"], state['AF']
        else:
            return False
        return True

    pc = 0x9AF2
    while pc < 0x9B04:
        row = code[pc]
        op = row['operation']
        if op.startswith('PUSH '):
            stack.append(state[op[5:]])
            saved.append(dict(PC=pc, address=0x9C43 - 2 * len(stack), value=stack[-1]))
        elif op == 'LD A,(#6306)':
            state['AF'] = 'saved_page'
        else:
            assert exchange(op), op
        pc += len(bytes.fromhex(row['hex']))
    assert len(stack) == 11 and stack[-1] == 'saved_page'
    # Изменение всего рабочего контекста детей допускается, сохранённые слова при этом должны быть целыми.
    state = {name: 'child_' + name for name in names}
    pc = 0x9BB6
    while pc < 0x9C0C:
        row = code[pc]
        op = row['operation']
        if op.startswith('POP '):
            state[op[4:]] = stack.pop()
        elif exchange(op):
            pass
        elif op == 'CALL #639F':
            assert state['AF'] == 'saved_page'
        elif op.startswith('LD HL,') or op == 'INC HL':
            state['HL'] = 'scratch'
        elif op in ('LD E,(HL)', 'LD D,(HL)'):
            state['DE'] = 'scratch'
        else:
            assert op.startswith('LD (#'), op
        pc += len(bytes.fromhex(row['hex']))
    assert not stack and state == {name: name for name in names}
    assert [code[pc]['operation'] for pc in (0x9AEB, 0x9AEF, 0x9BBA, 0x9BBD, 0x9BBE, 0x9BBF,
                                             0x9BC0, 0x9BC1, 0x9BC4, 0x9C0C, 0x9C0F, 0x9C10)] == [
        'LD (#9C0D),SP', 'LD SP,#9C43', 'LD HL,(#9C0D)', 'LD E,(HL)', 'INC HL',
        'LD D,(HL)', 'INC HL', 'LD (#9C0D),HL', 'LD (#9C11),DE', 'LD SP,#0000', 'EI', 'JP #0000']
    return dict(saved_words=saved, restored_pairs=list(names), saved_register_bytes=20,
                saved_page_bytes=2, caller_hardware_PC_read_before_tail_repairs=True,
                restored_SP='hardware_entry_SP+2', final_transfer='EI followed by patched JP to hardware_PC',
                I_and_IM_not_modified_by_own_instructions=True, R_preservation_claimed=False)


def own_ports(code):
    pending = [(0x9AEA, None, None, None)]
    visited, outputs = set(), {}
    while pending:
        pc, a, b, c = item = pending.pop()
        if item in visited:
            continue
        visited.add(item)
        assert len(visited) < 3000
        row = code[pc]
        op = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        if op.startswith('OUT '):
            assert op == 'OUT (C),A' and b is not None and c is not None
            outputs.setdefault(pc, set()).add(b * 256 + c)
        elif op == 'LD BC,#FFFD':
            b, c = 0xFF, 0xFD
        elif op == 'LD B,#BF':
            b = 0xBF
        elif op == 'LD B,#FF':
            b = 0xFF
        elif op == 'LD B,A':
            b = a
        elif op == 'LD A,B':
            a = b
        elif op == 'LD C,A':
            c = a
        elif op == 'XOR A':
            a = 0
        elif op in ('OR A', 'AND A'):
            pass
        elif match := re.fullmatch(r'LD A,#([0-9A-F]{2})', op):
            a = int(match[1], 16)
        elif op.startswith('LD A,') or op.startswith('IN A,') or op.startswith(('ADD A,', 'ADC A,')) or op == 'DAA':
            a = None
        elif op in ('INC A', 'DEC A'):
            a = None if a is None else (a + (1 if op == 'INC A' else -1)) & 255
        elif op == 'POP AF' or op == "EX AF,AF'":
            a = None
        elif op == 'POP BC' or op == 'EXX':
            b = c = None
        elif op.startswith('CALL '):
            target = int(op[6:], 16)
            if target not in (0x6396, 0x639F):
                a = b = c = None
            else:
                a = None
        else:
            assert not re.match(r'(?:LD|INC|DEC|ADD|ADC|SUB|SBC|XOR|OR|AND|POP) (?:AF|BC|A|B|C)(?:,|$)', op), op
        if pc == 0x9C10:
            assert op == 'JP #0000'
            continue
        match = re.fullmatch(r'(?:JP|JR) (?:(\w+),)?#([0-9A-F]{4})', op)
        if match:
            pending.append((int(match[2], 16), a, b, c))
            if match[1] is None:
                continue
        pending.append((following, a, b, c))
    assert {pc for pc, a, b, c in visited} == set(code)
    expected = {pc for pc, row in code.items() if row['operation'].startswith('OUT ')}
    assert set(outputs) == expected
    assert set().union(*outputs.values()) == {0xFFFD, 0xBFFD}
    assert all(port & 0x8002 for values in outputs.values() for port in values)
    return dict(states=len(visited), sites=[dict(PC=pc, ports=sorted(values)) for pc, values in sorted(outputs.items())],
                no_7FFD_decode_outside_explicit_selectors=True)


def inspect():
    own, own_ref = load_proof('StationIrqOwnWritesInspection', 'Tools/Disasm/Research/InspectStationIrqOwnWrites.py', 'producer_sha256')
    inputs, input_ref = load_proof('StationInputPortDomainInspection', 'Tools/Disasm/Research/InspectStationInputPortDomain.py', 'source_script_sha256')
    music, music_ref = load_proof('MusicInputDependenciesVerification', 'Tools/Disasm/Research/CheckMusicStateRecurrence.py', 'producer_sha256')
    pointer, pointer_ref = load_proof('PointerIrqWriteDomainsVerification', 'Tools/Disasm/Research/CheckPointerIrqWriteDomains.py', 'producer_sha256')
    assert inputs['explicit_write_domains']['pointer_geometry_proof_sha256'] == pointer_ref['sha256']
    flow_data = (ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    flow_digest = sha256(flow_data).hexdigest()
    assert all(proof['control_flow_sha256'] == flow_digest for proof in (own, inputs, pointer))
    station = {row['address']: row for group in json.loads(flow_data) if group['name'] == 'Station'
               for row in group['instructions']}
    code = {pc: row for pc, row in station.items() if 0x9AEA <= pc < 0x9C13}
    assert len(code) == own['own_instructions_redecoded'] == 142
    assert own['own_kernel_and_selector_stores_cannot_touch_physical_LANG_bank6']
    assert inputs['OUT_instructions'] == 0 and inputs['writable_physical_banks_under_conditions'] == [0, 2, 5]
    assert inputs['explicit_write_domains']['all_explicit_stores_preserve_IRQ_context_under_stated_contracts']
    assert all(profile['SP_after_external_RET'] == 0x9C2D for profile in inputs['typed_stack_profiles'])
    assert music['upper_window_writes_control_flow_addresses_and_OUT_independent_of_them']
    assert music['no_7FFD_decode_in_prefix_and_repeating_cycle'] and music['period_ticks'] == 4608
    assert music['music_call_SP'] == 0x9C2B and music['music_return_PC'] == 0x9B7D
    assert music['dependency_common_RAM_write_addresses'] == list(range(0x9C27, 0x9C2B))
    assert [station[pc]['operation'] for pc in (0x9B04, 0x9B06, 0x9B75, 0x9B77, 0x9B7A, 0x9BB6, 0x9BB7)] == [
        'LD A,#10', 'CALL #6396', 'LD A,#13', 'CALL #6396', 'CALL #DB05', 'POP AF', 'CALL #639F']
    register_proof, port_proof = registers(code), own_ports(code)
    assert not set(own['own_fixed_byte_addresses']).intersection(range(0x9C2D, 0x9C43))
    page_profiles = []
    # Расчёт банков для обеих экранных страниц, установленные биты ROM не меняют отображение общей RAM.
    for original in range(0x10, 0x20):
        page0 = (original & 0xF8) | 0x10
        page3 = (page0 & 0xF8) | 0x13
        assert page0 & 7 == 0 and page3 & 7 == 3 and original & 0x20 == 0
        page_profiles.append(dict(entry=original, input_page=page0, music_page=page3, restored_page=original))
    # Проверка отказа при неверном восстановлении пары и появлении незарегистрированного порта страниц.
    for pc, operation, verifier in ((0x9C08, 'POP IX', registers), (0x9B2E, 'LD BC,#7FFD', own_ports)):
        changed = dict(code)
        changed[pc] = dict(code[pc], operation=operation)
        try:
            verifier(changed)
        except AssertionError:
            pass
        else:
            raise AssertionError(('negative_control_accepted', hex(pc)))
    report = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=own['original_disk_sha256'], control_flow_sha256=flow_digest,
        proof_reports=[own_ref, input_ref, music_ref, pointer_ref],
        registers=register_proof, own_ports=port_proof,
        negative_controls_rejected=2,
        matching_entry_actual_page_and_shadow_range=[0x10, 0x1F],
        page_profiles=page_profiles, music_page_optional=True,
        physical_LANG_bank6_preserved_by_whole_ISR_under_conditions=True,
        general_register_context_restored_under_conditions=True,
        hardware_PC_SP_restored_under_conditions=True,
        conditions=['Стандартное отображение Spectrum 128, #7FFD не заблокирован',
                    'Принятый IM2 IRQ, аппаратное слово PC целиком в общей RAM',
                    'Тень и фактическая страница на входе совпадают и принадлежат #10..#1F, переход страницы не прерван посередине',
                    'Аппаратное слово PC и CPU-рамки не пересекают записи ISR и детей до чтения PC',
                    'Исходные инструкции, исходные таблицы и только описанные штатные патчи',
                    'Допустимые координаты, владелец указателя и штатно сохранённый фон',
                    'Нулевые старшие биты разрешённого джойстика и штатный вход настройки мыши',
                    'Музыка исходной композиции после исходной инициализации, без внешних изменений',
                    'Нет вложенного IRQ, NMI, внешней записи или повторного входа'],
        excluded=['Переходный момент между записью тени и OUT #7FFD',
                  'Прочие начальные страницы, повреждённые фон, таблицы или стек',
                  'Иные композиции либо произвольные музыкальные состояния',
                  'Сохранение R, точного времени и отсутствие побочных записей в общей RAM',
                  'Полный игровой запуск и глобальная неиспользуемость данных LANG'],
        CPU_executed_by_this_inspector=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/StationLangIrqCompositionInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Составной IRQ LANG: 10 пар восстановлены, банк 6 сохранён при перечисленных условиях.')
    return report


if __name__ == '__main__':
    inspect()
