"""AE73, фактическая нормализация и две таблицы, знаки, особые нули и изменяемые JR."""
from collections import Counter
from hashlib import sha256
import json
from ClassifyControlsTextDisplay import ROOT
from CheckActionParameterActivation import flat_action
from CheckMusic import Simulator,get_registers,PC,SP
from CheckMusicGateTicks import Memory
from ReferenceControlsPointRespawn import refresh
from ReferenceActionLogRatio import LOG,EXP,evaluate,normalize
from CheckStationFlightCycle import DISK,ENTRIES


def compare_archived_inline_projection(memory, entry):
    """Проверяет две оси архивного проектора с собственными таблицами деления."""
    baseline = bytes(memory)
    skip_offsets = (0x0C, 0x27, 0x118)
    assert all(baseline[entry + offset - 1:entry + offset + 1] == b'\x18\xFE' for offset in skip_offsets)
    assert baseline[entry:entry + 4] == b'\xD9\x11\x00\x00'
    assert baseline[entry + 0x23:entry + 0x26] == baseline[entry + 0x114:entry + 0x117] == b'\x01\x00\x00'
    stack = 0x5E00
    profiles = ((0, 16, 1), (0, 3000, 2), (10, 90, 2), (-1, 3000, 3),
                (127, 200, 4), (0, 1, 1), (0, 0, 1), (-128, 1, 6))
    axes = (-128, -1, 0, 1, 3, 20, 127)
    paths = Counter()
    for local_depth, base_depth, exponent in profiles:
        scale = 1 << (exponent - 1)
        depth = (base_depth + local_depth * scale) & 0xFFFF
        for first in axes:
            for second in axes:
                ram = bytearray(baseline)
                ram[entry + 2:entry + 4] = base_depth.to_bytes(2, 'little')
                for offset in skip_offsets:
                    ram[entry + offset] = 6 - exponent
                ram[stack - 6:stack + 1] = bytes.fromhex('A1 B2 C3 D4 E5 F6 87')
                simulator = Simulator(ram)
                simulator.registers[:] = get_registers(
                    {'HL': 0x3FFF, 'DE': (second & 255) << 8 | (first & 255),
                     'AF': (local_depth & 255) << 8, 'SP': stack, 'PC': entry}, None, False)
                simulator.run(entry, 0x3FFF)
                assert simulator.registers[SP] == stack + 5
                if depth & 0x8000:
                    first_word, second_word = base_depth, 0x8000 | (base_depth & 255)
                    path = 'negative_depth'
                else:
                    coord1 = evaluate((first * scale) & 0xFFFF, depth)
                    coord2 = evaluate((second * scale) & 0xFFFF, depth)
                    if coord1['path'] == 'overflow':
                        first_word, second_word = coord1['de'], 0x8000 | (coord1['de'] & 255)
                        path = 'first_overflow'
                    else:
                        first_word = (coord1['hl'] + 48) & 0xFFFF
                        if coord2['path'] == 'overflow':
                            second_word = 0x8000 | (coord2['de'] & 255)
                            path = 'second_overflow'
                        else:
                            second_word = (coord2['hl'] + 128) & 0xFFFF
                            path = 'both_axes'
                assert ram[stack - 4:stack] == second_word.to_bytes(2, 'little') + first_word.to_bytes(2, 'little')
                assert ram[stack - 6:stack - 4] == b'\xA1\xB2' and ram[stack] == 0x87
                paths[path] += 1
    assert set(paths) == {'negative_depth', 'first_overflow', 'second_overflow', 'both_axes'}
    return dict(entry=entry, prepared_depth_profiles=len(profiles), axes=axes, skip_offsets=skip_offsets,
                first_inline_entry=entry + 0x34, second_inline_entry=entry + 0x124,
                paths=dict(paths), cases=paths.total(), original_projector_caller_executed=False)


def exercise_generated_table_consumption(memory, log_pc, exp_pc, divider_pc, log_page, exp_page):
    memory[0x5FFE:0x6000] = b'\xFF\x3F'
    simulator = Simulator(memory, {'SP': 0x5FFE})
    for pc in (log_pc, exp_pc):
        simulator.registers[SP] = 0x5FFE
        simulator.run(pc, 0x3FFF)
    log = log_page * 256
    exponential = exp_page * 256
    assert memory[log:log + 256] == bytes(value & 255 for value in LOG)
    assert memory[log + 256:log + 512] == bytes(value >> 8 for value in LOG)
    assert memory[exponential:exponential + 256] == bytes(EXP)
    delta = divider_pc - 0xAE73
    cases = []
    for numerator, denominator in ((1, 1), (1, 511), (3, 2), (255, 128), (256, 7),
                                   (0xFFFF, 2), (0xFF01, 100), (0x7FFF, 1)):
        reference = evaluate(numerator, denominator)
        start = get_registers({'HL': numerator, 'DE': denominator, 'SP': 0x5FFE, 'PC': divider_pc}, None, False)
        simulator.registers[:] = start
        simulator.run(divider_pc, 0x3FFF)
        end = simulator.registers
        pairs = {key: (end[position] << 8) | end[position + 1] for key, position in (('hl', 6), ('de', 4), ('bc', 2))}
        assert all(value == reference[key] for key, value in pairs.items())
        assert tuple(end[:2]) == reference['af'] and tuple(end[16:18]) == reference['alternate_af']
        assert end[SP] == 0x6000 and end[15] == refresh(start[15], reference['refresh_m1'])
        assert all(memory[address + delta] == value for address, value in reference['writes'])
        cases.append(dict(numerator=numerator, denominator=denominator, result=pairs['hl'], path=reference['path']))
    return dict(log_pc=log_pc, exp_pc=exp_pc, divider_pc=divider_pc, log_low=log, log_high=log + 256,
                exponential=exponential, generated_bytes_compared=768, divider_cases=cases, native_execution=False)


def compare_archive_table_path(program, origin, log_pc, exp_pc, divider_pc, log_page, exp_page):
    """Проверяет перенос генераторов и полного делителя без перестановки страниц."""
    from CheckStationFlightCycle import payload

    action = payload(17)
    for pc, current, operand, original_page, archived_page in (
        (log_pc, action[0x1D2:0x212], 2, 0x91, log_page),
        (exp_pc, action[0x198:0x1D2], 3, 0x93, exp_page),
    ):
        assert current[operand] == original_page
        expected = bytearray(current)
        expected[operand] = archived_page
        assert program[pc - origin:pc - origin + len(expected)] == expected

    original = action[0x4E73:0x4F43]
    expected = bytearray(original)
    expected[56] = expected[131] = log_page
    expected[146] = exp_page
    delta = divider_pc - 0xAE73
    for offset in (141, 158, 173, 185):
        address = int.from_bytes(original[offset:offset + 2], 'little')
        expected[offset:offset + 2] = (address + delta).to_bytes(2, 'little')
    assert program[divider_pc - origin:divider_pc - origin + len(expected)] == expected

    memory = bytearray(65536)
    memory[origin:origin + len(program)] = program
    result = exercise_generated_table_consumption(memory, log_pc, exp_pc, divider_pc, log_page, exp_page)
    projection = compare_archived_inline_projection(memory, 0xE2B2 if origin == 0x6000 else 0xE0B2)
    return dict(**result, log_code_bytes=64, exponential_code_bytes=58, divider_code_bytes=208,
                inline_projection=projection)


def inspect_current_generated_table_path():
    from CheckStationFlightCycle import payload

    original = payload(17)
    memory = bytearray(flat_action())
    assert memory[0xAE73:0xAF43] == original[0x4E73:0x4F43]
    memory[0x4355:0x43CF] = original[0x198:0x212]
    memory[0x9100:0x9400] = bytes((index * 37 + 0x5A) & 255 for index in range(768))
    result = exercise_generated_table_consumption(memory, 0x438F, 0x4355, 0xAE73, 0x91, 0x93)
    assert {row['path'] for row in result['divider_cases']} == {'positive', 'negative', 'log_underflow', 'overflow'}
    return result


def original_layout(memory):
    reports=ROOT/'Tools/Disasm/Reports'
    flow=json.loads((reports/'ControlFlow.json').read_bytes())
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(DISK).hexdigest()==manifest['sha256']
    body={}
    callers=[]
    for region in flow:
        for row in region['instructions']:
            pc=row['address']
            if region['name']=='Action' and 0xAE73<=pc<0xAF43:
                body[pc]=row
            elif row['operation']=='CALL #AE73':
                callers.append((region['name'],pc,row))
    assert len(body)==138
    expected_callers={'Action':{0xADD2,0xADF8,0xAE33,0xE2C7,0xE2DB,0xE2F9},
                      'Voxel':{0xFA06,0xFA28}}
    assert {(region,pc) for region,pc,_ in callers}=={
        (region,pc) for region,pcs in expected_callers.items() for pc in pcs}
    for row in [*body.values(),*(row for _,_,row in callers)]:
        raw=bytes.fromhex(row['hex'])
        offset=ENTRIES[row['slot']]['offset']+row['offset']
        assert DISK[offset:offset+len(raw)]==raw
    assert all(memory[pc:pc+len(raw)]==list(raw)
               for pc,row in body.items() if (raw:=bytes.fromhex(row['hex'])))
    assert [body[pc]['hex'] for pc in (0xAF10,0xAF13,0xAF2B,0xAF2E)]==[
        '3214af','20fe','322faf','20fe']
    registry=json.loads((reports/'ModifiedCode.json').read_bytes())
    writers={(row['writer'],row['target'],row['size'],row['target_bank']) for row in registry
             if row['target_slot']==17 and 0xAE73<=row['target']<0xAF43}
    assert writers=={(0xAF10,0xAF14,1,2),(0xAF2B,0xAF2F,1,2)}
    return body,dict(instructions=len(body),disk_sha256=manifest['sha256'],
                     code_sha256=sha256(bytes(memory[0xAE73:0xAF43])).hexdigest(),
                     callers={region:sorted(pcs) for region,pcs in expected_callers.items()},
                     modified_operands=[dict(writer=writer,target=target,bank=bank)
                                        for writer,target,_,bank in sorted(writers)])


def main():
    baseline=flat_action()
    body,layout=original_layout(baseline)
    baseline[0x9100:0x9200]=[v&255 for v in LOG];baseline[0x9200:0x9300]=[v>>8 for v in LOG];baseline[0x9300:0x9400]=EXP
    memory=Memory(baseline);simulator=Simulator(memory);counts=Counter();touched=set()
    refresh_profiles={};initial_refresh=set()
    def check(numerator,denominator):
        nonlocal touched
        memory.recording=False
        for address in touched:memory[address]=baseline[address]
        memory[0xBFFE:0xC000]=[255,63];serial=counts.total()
        initial=get_registers({'AF':serial&65535,'HL':numerator,'DE':denominator,'BC':0x369C,
            '^AF':(serial*73)&65535,'^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC,'IX':0xABCD,'IY':0x5C3A,
            'SP':0xBFFE,'PC':0xAE73},None,False)
        initial[14],initial[15],initial[26],initial[27]=serial&255,serial&255,serial&1,serial%3
        wanted=list(initial);reference=evaluate(numerator,denominator);expected=list(memory)
        for address,value in reference['writes']:expected[address]=value
        for position,key in ((6,'hl'),(4,'de'),(2,'bc')):
            value=reference[key];wanted[position:position+2]=[value>>8,value&255]
        wanted[0:2]=reference['af'];wanted[16:18]=reference['alternate_af']
        wanted[SP],wanted[PC],wanted[15]=0xC000,0x3FFF,refresh(initial[15],reference['refresh_m1'])
        initial_refresh.add(initial[15])
        negative=bool(numerator&32768)
        ds=normalize(denominator)[1]
        ns=normalize((-numerator)&65535 if negative else numerator)[1]
        exponent=reference['bc']>>8 if reference['writes'] else None
        profile=(ds,ns,negative,reference['path'],exponent)
        simulator.registers[:]=initial;memory.writes=[];memory.recording=True
        if profile in refresh_profiles:
            simulator.run(0xAE73,0x3FFF)
        else:
            m1=0
            registers=simulator.registers
            for _ in range(160):
                pc=registers[PC]
                if pc==0x3FFF:
                    break
                raw=bytes.fromhex(body[pc]['hex'])
                assert memory[pc]==raw[0] and raw[:2] not in (b'\xED\x4F',b'\xED\x5F')
                if raw[0] in (0xCB,0xED,0xDD,0xFD):
                    assert memory[pc+1]==raw[1] and raw[1] not in (0xCB,0xED,0xDD,0xFD)
                    m1+=2
                else:
                    m1+=1
                simulator.run()
                assert registers[15]==refresh(initial[15],m1)
            else:
                raise AssertionError(('Возврат AE73 не достигнут',numerator,denominator))
            assert m1==reference['refresh_m1']
            refresh_profiles[profile]=dict(numerator=numerator,denominator=denominator,numerator_shifts=ns,
                                          denominator_shifts=ds,negative_numerator=negative,path=reference['path'],
                                          exponent=exponent,M1=m1)
        memory.recording=False
        compared=(*range(13),14,15,*range(16,24),PC,26,27)
        assert all(wanted[i]==simulator.registers[i] for i in compared),(numerator,denominator,reference,
            [(i,wanted[i],simulator.registers[i]) for i in compared if wanted[i]!=simulator.registers[i]])
        assert memory==expected and memory.writes==reference['writes'],(numerator,denominator,memory.writes,reference['writes'])
        touched={a for a,_ in memory.writes};counts[reference['path']]+=1
    # Проверка каждого слова числителя и знаменателя по независимым сечениям.
    for word in range(65536):check(word,256);check(511,word)
    # Проверка обоих знаков, крайних аргументов и нулей во всех парах выбранных границ.
    edges=(0,1,2,127,128,255,256,257,511,512,32767,32768,32769,65534,65535)
    for numerator in edges:
        for denominator in edges:check(numerator,denominator)
    # Проверка каждой мантиссы в каждом восьмибитовом диапазоне нормализации и при нескольких знаковых числителях.
    for index in range(256):
        for shift in range(8):
            for numerator in (0,1,127,128,511,32767,32768,65535):check(numerator,(index<<shift)&65535)
    assert initial_refresh==set(range(256))
    assert {row['exponent'] for row in refresh_profiles.values() if row['exponent'] is not None}==set(range(16))
    report=dict(passed=True,total_cases=counts.total(),paths=dict(counts),
        method='independent_normalized_table_formula_and_shift_oracle',
        exact_registers_flags_refresh_sp=True,every_ram_byte_and_write_checked=True,
        actual_tables_from_verified_integer_generator_formulas=True,all_numerator_words=True,all_denominator_words=True,
        original_zero_and_negative_denominator_behavior_preserved=True,self_modifying_shift_displacements_checked=True,
        original_layout=layout,initial_R_codes_covered=len(initial_refresh),
        current_generated_tables_composition=inspect_current_generated_table_path(),
        stepwise_refresh_profiles=list(refresh_profiles.values()),
        maximum_additional_stack_bytes=0,all_joint_inputs_exhausted=False,
        assembly_executed=False,irq_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ActionLogRatioVerification.json').write_bytes((json.dumps(report,indent=2)+'\n').encode('utf-8'))
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
