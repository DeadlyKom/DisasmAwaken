"""D7A0..DBBC, собственная формула ACTION и исходный поразрядный делитель без подмен."""
from collections import Counter
import json
import random
from ClassifyControlsTextDisplay import ROOT
from CheckActionParameterActivation import RecordedBanks, flat_action
from CheckMusic import Simulator, get_registers, PC, SP
from ReferenceActionPerspective import project


def check_scale_pairs():
    """Одинаковое отношение координат при удвоении базы, без всего объектного преобразования."""
    from hashlib import sha256
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    rows=[row for region in flow if region['name']=='Action' for row in region['instructions']
          if 0xD7A0<=row['address']<0xDBBD]
    for row in rows:
        raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
        assert disk[offset:offset+len(raw)]==raw
    flat=flat_action();baseline=[bytearray([0xA0+i]*0x4000) for i in range(8)]
    for bank,start in ((5,0x4000),(2,0x8000),(0,0xC000)):baseline[bank][:]=bytes(flat[start:start+0x4000])
    pairs=[]
    for depth in (1,127,128,129,255,256,257,511):
        for magnitude in range(32):
            outputs=[]
            for scale in (1,2):
                base=(depth*scale,magnitude*scale,magnitude*scale)
                memory=RecordedBanks(banks=[bytearray(bank) for bank in baseline],out7ffd=0x10)
                for address,value in zip((0xD7A2,0xD7C4,0xD9B6),base):
                    memory[address]=value&255;memory[address+1]=value>>8
                for address in (0xD7AC,0xD7C7,0xD9B9):memory[address]=5
                stack=0x8E04
                initial=get_registers({'PC':0xD7A0,'SP':stack,'HL':0x3FFF,'AF':0,'DE':0},None,False)
                expected=project((0,0,0),base,1,stack,tuple(initial[16:18]),0)
                assert expected['reason']=='accepted'
                wanted=[bytearray(bank) for bank in memory.banks];writes=[]
                for address,value in ((0xD9C3,expected['depth']),
                                      (stack-2,expected['first']),(stack-4,expected['second'])):
                    bank=2 if address<0xC000 else 0
                    for offset,byte in enumerate(value.to_bytes(2,'little')):
                        wanted[bank][(address+offset)&0x3FFF]=byte
                        writes.append((bank,(address+offset)&0x3FFF,byte))
                simulator=Simulator(memory);simulator.registers[:]=initial
                memory.writes=[];memory.recording=True
                for step in range(450):
                    if simulator.registers[PC]==0x3FFF:break
                    simulator.run()
                else:raise AssertionError('Не завершилась перспектива')
                memory.recording=False
                assert simulator.registers[SP]==stack+5
                assert all(actual==reference for actual,reference in zip(memory.banks,wanted))
                assert Counter(memory.writes)==Counter(writes)
                outputs.append(dict(scale=scale,base=base,first=expected['first'],second=expected['second']))
            pairs.append(dict(depth=depth,magnitude=magnitude,outputs=outputs,
                screen_words_equal=(outputs[0]['first'],outputs[0]['second'])==
                                   (outputs[1]['first'],outputs[1]['second'])))
    witness=next(row for row in pairs if row['depth']==129 and row['magnitude']==1)
    assert [row['first'] for row in witness['outputs']]==[50,51]
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],original_instructions_checked=len(rows),
        pairs=256,CPU_profiles=512,equal_screen_pairs=sum(row['screen_words_equal'] for row in pairs),
        unequal_screen_pairs=sum(not row['screen_words_equal'] for row in pairs),nonzero_axis_witness=witness,
        profiles=pairs,all_eight_bank_RAM_and_write_multiplicity_compared=True,
        local_vertex=[0,0,0],exponent=1,full_register_contract_not_compared=True,
        same_ratio_does_not_guarantee_same_screen_words=True,physical_length_unit_proved=False,
        complete_object_transform_and_raster_not_executed=True,IRQ_executed=False,
        assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ActionProjectionScalePairsVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Перспектива: 256 пар, 512 прогонов, при одинаковом отношении возможны разные экранные слова.')


def main():
    flat = flat_action()
    baseline = [bytearray([0xA0 + i] * 0x4000) for i in range(8)]
    baseline[5], baseline[2], baseline[0] = bytearray(flat[0x4000:0x8000]), bytearray(flat[0x8000:0xC000]), bytearray(flat[0xC000:])
    memory = RecordedBanks(banks=[bytearray(b) for b in baseline], out7ffd=16)
    simulator = Simulator(memory)
    counts, scales, touched = Counter(), Counter(), set()

    def check(vertex=(0, 0, 0), base=(1000, 0, 0), exponent=1):
        nonlocal touched
        memory.recording = False
        for bank, offset in touched:
            memory.banks[bank][offset] = baseline[bank][offset]
        for address, value in zip((0xD7A2, 0xD7C4, 0xD9B6), base):
            memory[address], memory[address + 1] = value & 255, value >> 8
        for address in (0xD7AC, 0xD7C7, 0xD9B9):
            memory[address] = 6 - exponent
        serial = counts.total()
        stack = 0x8E04 + 5 * (serial % 40)
        initial = get_registers({'AF': (vertex[0] << 8) | (serial & 255), 'HL': 0x3FFF,
            'DE': (vertex[2] << 8) | vertex[1], 'BC': 0x369C, '^AF': 0xDEF0, '^HL': 0x1234, '^DE': 0x5678, '^BC': 0x9ABC,
            'IX': 0xABCD, 'IY': 0x5C3A, 'SP': stack, 'PC': 0xD7A0}, None, False)
        initial[14], initial[15], initial[26], initial[27] = serial & 255, serial & 255, serial & 1, serial % 3
        result = project(vertex, base, exponent, stack, tuple(initial[16:18]), 0x9ABC)
        wanted = list(initial)
        wanted[0:2], wanted[16:18] = result['af'], result['alt_af']
        for position, key in ((18, 'alt_bc'), (20, 'alt_de'), (22, 'alt_hl')):
            value = result[key]
            wanted[position:position + 2] = [value >> 8, value & 255]
        wanted[SP], wanted[PC] = stack + 5, 0x3FFF
        expected = [bytearray(b) for b in memory.banks]
        writes = []
        def byte(address, value):
            bank = 2 if address < 0xC000 else 0
            expected[bank][address & 0x3FFF] = value
            writes.append((bank, address & 0x3FFF, value))
        def word(address, value):
            byte(address, value & 255)
            byte(address + 1, value >> 8)
        if result['save_depth']:
            word(0xD9C3, result['depth'])
        word(stack - 2, result['first'])
        word(stack - 4, result['second'])
        simulator.registers[:] = initial
        memory.writes = []
        memory.recording = True
        for _ in range(450):
            if simulator.registers[PC] == 0x3FFF:
                break
            simulator.run()
        else:
            raise AssertionError('косвенное продолжение перспективы')
        memory.recording = False
        # R и T не входят в числовой оракул делителя, входное значение R алгоритмом не читается.
        compared = (*range(13), 14, *range(16, 24), PC, 26, 27)
        assert all(wanted[i] == simulator.registers[i] for i in compared), (vertex, base, exponent, result,
            [(i, wanted[i], simulator.registers[i]) for i in compared if wanted[i] != simulator.registers[i]])
        assert all(a == b for a, b in zip(expected, memory.banks)) and Counter(memory.writes) == Counter(writes), ('RAM', result)
        touched = {(bank, offset) for bank, offset, value in memory.writes}
        counts[result['reason']] += 1
        scales[exponent] += 1
    # Проверка всех слов глубины и осей на разных знаменателях, включая нулевой и высокий байт глубины.
    for value in range(65536):
        check(base=(value, 1, 1))
        check(base=(256, value, 0))
        check(base=(1, value, 0))
        check(base=(3, 0, value))
    # Проверка каждого знакового локального байта при всех шести допустимых масштабах и оборачивающихся базах.
    for exponent in range(1, 7):
        for value in range(256):
            for vertex in ((value, 0, 0), (0, value, 0), (0, 0, value)):
                for base in ((1500, 0, 0), (0, 0, 0), (32767, 32767, 32768), (65535, 65535, 65535)):
                    check(vertex, base, exponent)
    rng = random.Random(0xD7A0)
    for _ in range(4096):
        check(tuple(rng.randrange(256) for _ in range(3)), tuple(rng.randrange(65536) for _ in range(3)), rng.randrange(1, 7))
    assert set(counts) == {'accepted', 'negative_depth', 'first_axis', 'second_axis'}
    report = dict(passed=True, total_cases=counts.total(), paths=dict(counts), exponents=dict(scales),
        method='action_specific_normalization_bias_complement_quotient_and_flag_oracle',
        exact_contract_registers_and_flags=True, refresh_and_timing_independently_checked=False,
        every_physical_ram_byte_and_write_multiplicity_checked=True, working_sp_and_indirect_continuation_executed=True,
        all_depth_words=True, all_first_axis_words_at_depths=[1, 256], all_second_axis_words_at_depth=3,
        all_local_bytes_at_six_scales=True, zero_numerator_high_depth_bypass_preserved=True,
        normalization_inserted_ones_bias_preserved=True, source_add_carry_in_screen_subtraction_preserved=True,
        no_preview_formula_substitution=True, all_joint_inputs_exhausted=False,
        whole_vertex_group_proved=False, assembly_executed=False, irq_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ActionPerspectiveVerification.json').write_bytes((json.dumps(report, indent=2) + '\n').encode('utf-8'))
    print(json.dumps(report, indent=2))


def check_quantization_error_bounds():
    """Числовая граница смещения проекции, ../../../Docs/ActionPerspective.md#отличие-от-обычного-усечённого-частного."""
    from hashlib import sha256
    from ReferenceActionPerspective import divide_context
    from PreviewPerspectiveOracle import absolute_context, signed
    reports=ROOT/'Tools/Disasm/Reports'
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    code=[row for region in json.loads((reports/'ControlFlow.json').read_bytes()) if region['name']=='Action'
          for row in region['instructions'] if 0xD7A0<=row['address']<0xDBBD]
    for row in code:
        raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
        assert disk[offset:offset+len(raw)]==raw
    biases=sorted({0}|{256-(1<<(16-t)) for t in range(9,17)})
    endpoint_checks=0
    # Проверка концов монотонного диапазона остатка, r+b<2*z для любого допустимого r.
    for depth in range(256,32768):
        for bias in biases:
            assert 0<=bias<depth
            assert 0//depth<=bias//depth<=(depth-1+bias)//depth<=1
            endpoint_checks+=2
    depths=(1,127,128,129,255,256,257,258,511,512,1024,32767)
    quotient_deltas=Counter();numeric_cases=0;high_zero=0
    # Расчёт частного для всех модулей слова на выбранных глубинах, включая разрыв нулевой оси.
    for depth in depths:
        for magnitude in range(32769):
            if magnitude>=128*depth:continue
            result=divide_context(magnitude,depth);plain=magnitude*256//depth
            assert result['bias'] in biases
            delta=result['quotient']-plain
            assert delta in ((0,) if depth<256 else (0,1))
            if magnitude==0 and depth>=256:
                assert result['raw']==0;high_zero+=1
            else:assert result['raw']==(~result['quotient'])&65535
            quotient_deltas[delta]+=1;numeric_cases+=1
    flat=flat_action();baseline=[bytearray([0xA0+i]*0x4000) for i in range(8)]
    for bank,start in ((5,0x4000),(2,0x8000),(0,0xC000)):baseline[bank][:]=bytes(flat[start:start+0x4000])
    profiles=(('zero_low',(0,0,0),(1,0,0)),('zero_high',(0,0,0),(256,0,0)),
        ('positive_two',(0,0,0),(258,2,2)),('negative_two',(0,0,0),(258,65534,65534)),
        ('positive_with_carry',(0,3,3),(258,65535,65535)),
        ('zero_high_with_carry',(0,1,1),(256,65535,65535)),
        ('zero_low_with_carry',(0,1,1),(1,65535,65535)),
        ('largest_negative_word',(0,0,0),(32767,32768,32768)))
    witnesses=[]
    for name,vertex,base in profiles:
        memory=RecordedBanks(banks=[bytearray(bank) for bank in baseline],out7ffd=0x10)
        for address,value in zip((0xD7A2,0xD7C4,0xD9B6),base):
            memory[address]=value&255;memory[address+1]=value>>8
        for address in (0xD7AC,0xD7C7,0xD9B9):memory[address]=5
        stack=0x8E04
        initial=get_registers({'PC':0xD7A0,'SP':stack,'HL':0x3FFF,'AF':vertex[0]<<8,
            'DE':vertex[2]*256+vertex[1]},None,False)
        expected=project(vertex,base,1,stack,tuple(initial[16:18]),initial[18]*256+initial[19])
        assert expected['reason']=='accepted'
        wanted=[bytearray(bank) for bank in memory.banks];writes=[]
        for address,value in ((0xD9C3,expected['depth']),(stack-2,expected['first']),(stack-4,expected['second'])):
            bank=2 if address<0xC000 else 0
            for offset,byte in enumerate(value.to_bytes(2,'little')):
                wanted[bank][(address+offset)&0x3FFF]=byte;writes.append((bank,(address+offset)&0x3FFF,byte))
        simulator=Simulator(memory);simulator.registers[:]=initial;memory.writes=[];memory.recording=True
        for steps in range(2000):
            if simulator.registers[PC]==0x3FFF:break
            simulator.run()
        else:raise AssertionError(('projection_limit',name))
        assert simulator.registers[SP]==stack+5
        assert all(actual==reference for actual,reference in zip(memory.banks,wanted))
        assert Counter(memory.writes)==Counter(writes)
        coordinate=signed((signed(vertex[1],8)+base[1])&65535,16)
        truncated=(abs(coordinate)*256//base[0])*(-1 if coordinate<0 else 1)
        error=((expected['first']-(48+truncated)+32768)&65535)-32768
        assert -2<=error<=2
        _,sign_af,_=absolute_context(vertex[1],base[1],1)
        witnesses.append(dict(name=name,vertex=list(vertex),base=list(base),first=expected['first'],
            second=expected['second'],translated_coordinate=coordinate,saved_Carry=sign_af[1]&1,
            ordinary_truncated_first=48+truncated,error=error))
    assert {row['error'] for row in witnesses}>={-2,-1,0,1,2}
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],original_instructions_checked=len(code),
        normalized_bias_values=biases,all_high_depth_bias_endpoint_checks=endpoint_checks,
        quotient_delta_from_ordinary_division_inclusive=[0,1],
        monotonicity_argument='256*n=q0*z+r, 0<=r<z, 0<=b<256<=z, floor((r+b)/z) is 0 or 1',
        numeric_magnitude_cases=numeric_cases,all_magnitudes_at_depths=list(depths),
        quotient_delta_counts=dict(sorted(quotient_deltas.items())),high_depth_zero_bypasses=high_zero,
        accepted_axis_modular_error_inclusive=[-2,2],CPU_witnesses=witnesses,
        all_eight_banks_and_write_multiplicity_checked_for_witnesses=True,
        complete_depth_magnitude_CPU_product_exhausted=False,physical_distance_unit_proved=False,
        full_register_or_raster_proof_added=False,IRQ_executed=False,assembly_executed=False,native_execution=False)
    (reports/'ActionPerspectiveQuantizationBoundsVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,numeric_cases=numeric_cases,CPU_witnesses=len(witnesses),error_bounds=[-2,2])))
    return report


if __name__ == '__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scale-pairs-only',action='store_true')
    args=parser.parse_args()
    if args.scale_pairs_only:check_scale_pairs()
    else:main()
