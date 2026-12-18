"""Арифметика фрагментов EYE/STP при условном широком обходе, без вывода об авторском смысле.

Документация: ../../../Docs/ActionInputContextData.md#арифметика-физических-фрагментов-eye
"""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from CheckIntro import ROOT
from CheckActionParameterActivation import flat_action
from CheckMusic import Simulator,get_registers,PC,SP
from skoolkit.simutils import R, T, MEMPTR, F, xF
from ActionBodyMotionFacts import WIDE_MOTION_OPERANDS
from CheckSignedMultiply import sbc16_flags


def inspect():
    folder=ROOT/'Tools/Disasm/Reports';flow_path=folder/'ControlFlow.json'
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256'];entries={r['slot']:r for r in manifest['entries']}
    body=[r for g in json.loads(flow_path.read_bytes()) if g['name']=='Action'
          for r in g['instructions'] if 0x688A<=r['address']<0x6950]
    baseline=flat_action()
    for r in body:
        raw=bytes.fromhex(r['hex']);off=entries[r['slot']]['offset']+r['offset']
        assert bytes(baseline[r['address']:r['address']+len(raw)])==disk[off:off+len(raw)]==raw
    original_m1 = {row['address']: 2 if bytes.fromhex(row['hex'])[0] in (0xCB, 0xDD, 0xED, 0xFD) else 1
                   for row in body}
    original_rows = {row['address']: row for row in body}
    bindings = []
    for reader, writer, component in ((0x68D4, 0x689F, 0xE5B3),
                                      (0x68FC, 0x68B2, 0xE5D2),
                                      (0x6924, 0x68C5, 0xE5ED)):
        operand = reader + 1
        assert bytes.fromhex(original_rows[reader]['hex']) == bytes.fromhex('110000')
        assert bytes.fromhex(original_rows[writer]['hex']) == b'\x22' + operand.to_bytes(2, 'little')
        bindings.append(dict(name=WIDE_MOTION_OPERANDS[reader], input_word=component,
                             reader=reader, writer=writer, operand=operand))
    zero_step_sites = {0x689E, 0x68B1, 0x68C4}
    negative_step_sites = {0x68DE, 0x6906, 0x692E}
    assert sum(cost for address, cost in original_m1.items()
               if address < 0x68CD and address not in zero_step_sites) == 46
    assert sum(cost for address, cost in original_m1.items()
               if address >= 0x68CD and address not in negative_step_sites) == 85
    raw_values=(-32768,-32767,-4,-1,0,1,3,4,32766,32767)
    patterns=(0,0xFF,0x10000,0x7FFFFF,0x80000000,0xFFFFFFFF)
    profiles=0;paired=[]
    refresh_inputs = set()
    totals_by_count = {count: set() for count in (*range(7), 9, 10, 11)}
    def check(count,components,pattern,override=None):
        nonlocal profiles
        memory=list(baseline);memory[0x688B]=count
        for address,value in zip((0xE5B3,0xE5D2,0xE5ED),components):
            memory[address:address+2]=(value&65535).to_bytes(2,'little')
        for index in range(11):
            for axis in range(3):
                address=0x9B27+12*index+4*axis
                memory[address:address+4]=pattern.to_bytes(4,'little')
        if override is not None:
            for address,value in override.items():memory[address:address+4]=value.to_bytes(4,'little')
        memory[0xBFFE:0xC000] = [0xFF, 0x3F]
        before=list(memory);expected=list(memory)
        # Сохранённый AF счётчика остаётся под SP после исходного PUSH/POP.
        if count:
            expected[0xBFFC:0xBFFE]=[(count&0xA8)|(4 if count.bit_count()%2==0 else 0),count]
        divided = [value // 4 for value in components]
        deltas = [value or 1 for value in divided]
        for address,delta in zip((0x68D5,0x68FD,0x6925),deltas):
            if count:
                expected[address:address+2]=(delta&65535).to_bytes(2,'little')
        for index in range(count):
            for axis,delta in enumerate(deltas):
                address=0x9B27+12*index+4*axis
                old=int.from_bytes(bytes(before[address:address+4]),'little')
                expected[address:address+4]=((old-delta)&0xFFFFFFFF).to_bytes(4,'little')
        cpu = Simulator(memory)
        initial_r = profiles & 255
        initial = get_registers({'PC':0x688A, 'SP':0xBFFE, 'HL':0x1357, 'DE':0x2468, 'BC':0x369C,
                                 'AF':0xA500 | initial_r, 'IX':0x5C3A, 'IY':0x2468,
                                 '^HL':0x1234, '^DE':0x5678, '^BC':0x9ABC, '^AF':(initial_r << 8) | 0xCF,
                                 'R':initial_r, 'I':initial_r}, {'im':profiles % 3, 'iff':profiles & 1}, False)
        cpu.registers[:] = initial
        refresh_inputs.add(initial_r)
        observed_m1 = 0
        stop = 0x6950 if count else 0x3FFF
        for steps in range(2500):
            if cpu.registers[PC] == stop:
                break
            pc = cpu.registers[PC]
            observed_m1 += original_m1[pc]
            cpu.run()
            assert cpu.registers[R] == (initial_r & 128) | ((initial_r + observed_m1) & 127), (pc, initial_r, observed_m1, cpu.registers[R])
        else:raise AssertionError(('Не достигнут конец префикса',count,components,pattern))
        assert observed_m1 == (46 + divided.count(0) + count * (85 + sum(value < 0 for value in deltas)) if count else 3)
        totals_by_count[count].add(observed_m1)
        assert memory == expected, (count, components, pattern)
        expected_registers = initial[:]
        expected_registers[PC] = stop
        expected_registers[R] = (initial_r & 128) | ((initial_r + observed_m1) & 127)
        if count:
            final_vector = 0x9B27 + 12 * (count - 1)
            old_depth = int.from_bytes(bytes(before[final_vector + 8:final_vector + 12]), 'little')
            new_depth = (old_depth - deltas[2]) & 0xFFFFFFFF
            low_delta = deltas[2] & 0xFFFF
            borrow = (old_depth & 0xFFFF) < low_delta
            high_flags = sbc16_flags(old_depth >> 16, 0xFFFF if deltas[2] < 0 else 0, borrow)
            final_iy = final_vector + 12
            iy_flags = ((final_iy >> 8) & 0x28) | (((final_vector ^ 12 ^ final_iy) >> 8) & 0x10)
            expected_registers[:8] = [0, 0x42, 0, 12, low_delta >> 8, low_delta & 255,
                                      new_depth >> 24, (new_depth >> 16) & 255]
            expected_registers[10:12] = list(final_iy.to_bytes(2, 'big'))
            expected_registers[xF] = (high_flags & 0xC4) | iy_flags
        else:
            expected_registers[:F+1] = [0, 0x44]
            expected_registers[SP] = 0xC000
        assert all(actual == wanted for index, (actual, wanted) in enumerate(zip(cpu.registers, expected_registers))
                   if index not in (T, MEMPTR)), (count, components, pattern, cpu.registers, expected_registers)
        def word(data,address):return int.from_bytes(bytes(data[address:address+2]),'little')
        # Проверка сборки физических 16-битных полей из результатов разных signed32.
        W1=int.from_bytes(bytes(before[0x9B97:0x9B9B]),'little')
        W2=int.from_bytes(bytes(before[0x9B9B:0x9B9F]),'little')
        W3=int.from_bytes(bytes(before[0x9B9F:0x9BA3]),'little')
        N1=(W1-deltas[1])&0xFFFFFFFF if count>=10 else W1
        N2=(W2-deltas[2])&0xFFFFFFFF if count>=10 else W2
        N3=(W3-deltas[0])&0xFFFFFFFF if count>=11 else W3
        assert word(memory,0x9B98)==(N1>>8)&65535
        assert word(memory,0x9B9A)==((N1>>24)&255)|((N2&255)<<8)
        assert word(memory,0x9B9C)==(N2>>8)&65535
        assert memory[0x9B9E]==(N2>>24)&255
        assert memory[0x9B9F]==N3&255
        assert memory[0x9BA0]==(N3>>8)&255
        profiles+=1
        return dict(count=count,axis_deltas=deltas,EyeY_before=word(before,0x9B9A),
            EyeY_after=word(memory,0x9B9A),W1_before=W1,W2_before=W2,
            W1_after=N1,W2_after=N2,W3_before=W3,W3_after=N3,
            StpA_before=before[0x9B9E],StpA_after=memory[0x9B9E],
            StpB_before=before[0x9B9F],StpB_after=memory[0x9B9F],
            StpG_before=before[0x9BA0],StpG_after=memory[0x9BA0],instructions=steps,
            initial_R=initial_r, final_R=cpu.registers[R], m1=observed_m1)
    # Проверка знаков, нулевого шага, заёмов и границы включения архивной области.
    for count in (9,10,11):
        for axis in range(3):
            for value in raw_values:
                components=[0,0,0];components[axis]=value
                for pattern in patterns:check(count,components,pattern)
    # Одинаковые EyeY и шаги не задают одинаковый результат, заём приходит из соседних байтов.
    for W1 in (0x01000000,0x01000001):
        paired.append(check(10,[0,0,0],0,{0x9B97:W1,0x9B9B:0}))
    assert paired[0]['EyeY_before']==paired[1]['EyeY_before']==1
    assert paired[0]['axis_deltas']==paired[1]['axis_deltas']==[1,1,1]
    assert [p['EyeY_after'] for p in paired]==[0xFF00,0xFF01]
    # Проверка заёма в StpA из трёх младших байтов той же компоненты.
    paired_STPA=[check(10,[0,0,0],0,{0x9B9B:value}) for value in (0,1)]
    assert [p['StpA_before'] for p in paired_STPA]==[0,0]
    assert [p['StpA_after'] for p in paired_STPA]==[255,0]
    # Проверка заёма из StpB в StpG при одинаковом исходном StpG.
    paired_STPG=[check(11,[0,0,0],0,{0x9B9F:value}) for value in (0x100,0x101)]
    assert [p['StpG_before'] for p in paired_STPG]==[1,1]
    assert [p['StpG_after'] for p in paired_STPG]==[0,1]
    assert profiles == 546
    for count, components in product((9, 10, 11), product((-4, 0, 4), repeat=3)):
        check(count, components, 0)
    assert profiles == 627
    for count, components in product(range(7), product((-4, 0, 4), repeat=3)):
        check(count, components, 0xFFFFFFFF)
    assert profiles == 816
    assert len(refresh_inputs) == 256
    return dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_path.read_bytes()).hexdigest(),
        original_prefix_instructions_checked=len(body),CPU_profiles_count=profiles,CPU_executed=True,
        original_step_operand_bindings=bindings,
        count_profiles=[*range(7),9,10,11],raw_component_values=list(raw_values),word_patterns=list(patterns),
        paired_equal_EyeY_examples=paired,all_flat_RAM_compared=True,
        paired_equal_StpA_examples=paired_STPA,paired_equal_StpG_examples=paired_STPG,
        refresh=dict(initial_R_values=len(refresh_inputs), every_step_checked=True,
                     combined_step_sign_and_zero_profiles=270, empty_list_M1=3,
                     base_setup_M1=46, base_vector_M1=85, per_zero_shift_M1=1,
                     per_negative_step_per_vector_M1=1,
                     totals_by_count={count: sorted(totals) for count, totals in totals_by_count.items()}),
        SP_and_final_IY_checked=True,full_registers_flags_R_T_and_write_multiplicity_compared=False,
        exact_registers_except_T_and_MEMPTR_compared=True, normal_count_profiles=189,
        counter_motion_words_and_vector_values_synthetic=True,
        normal_count_provenance_or_historical_eye_role_proved=False,
        historical_STP_role_proved=False,
        positive_counts_stopped_before_search_CALL_6950=True, empty_list_return_executed=True,
        IRQ_executed=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    r=inspect()
    (ROOT/'Tools/Disasm/Reports/ArchivedEyeArithmeticVerification.json').write_text(
        json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=r['passed'],CPU_profiles=r['CPU_profiles_count'],EyeY_after=[p['EyeY_after'] for p in r['paired_equal_EyeY_examples']])))
