"""Арифметика фрагментов EYE/STP при условном широком обходе, без вывода об авторском смысле.

Документация: ../../../Docs/ActionInputContextData.md#арифметика-физических-фрагментов-eye
"""
from hashlib import sha256
import json
from pathlib import Path
from CheckIntro import ROOT
from CheckActionParameterActivation import flat_action
from CheckMusic import Simulator,get_registers,PC,SP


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
    raw_values=(-32768,-32767,-4,-1,0,1,3,4,32766,32767)
    patterns=(0,0xFF,0x10000,0x7FFFFF,0x80000000,0xFFFFFFFF)
    profiles=0;paired=[]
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
        before=list(memory);expected=list(memory)
        # Сохранённый AF счётчика остаётся под SP после исходного PUSH/POP.
        expected[0xBFFC:0xBFFE]=[(count&0xA8)|(4 if count.bit_count()%2==0 else 0),count]
        deltas=[value//4 or 1 for value in components]
        for address,delta in zip((0x68D5,0x68FD,0x6925),deltas):
            expected[address:address+2]=(delta&65535).to_bytes(2,'little')
        for index in range(count):
            for axis,delta in enumerate(deltas):
                address=0x9B27+12*index+4*axis
                old=int.from_bytes(bytes(before[address:address+4]),'little')
                expected[address:address+4]=((old-delta)&0xFFFFFFFF).to_bytes(4,'little')
        cpu=Simulator(memory);cpu.registers[:]=get_registers(dict(PC=0x688A,SP=0xBFFE),None,False)
        for steps in range(2500):
            if cpu.registers[PC]==0x6950:break
            cpu.run()
        else:raise AssertionError(('Не достигнут конец префикса',count,components,pattern))
        assert memory==expected and cpu.registers[SP]==0xBFFE,(count,components,pattern,
            [(hex(i),a,b) for i,(a,b) in enumerate(zip(memory,expected)) if a!=b][:12])
        assert cpu.registers[10:12]==list((0x9B27+12*count).to_bytes(2,'big'))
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
            StpG_before=before[0x9BA0],StpG_after=memory[0x9BA0],instructions=steps)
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
    assert profiles==546
    return dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_path.read_bytes()).hexdigest(),
        original_prefix_instructions_checked=len(body),CPU_profiles_count=profiles,CPU_executed=True,
        count_profiles=[9,10,11],raw_component_values=list(raw_values),word_patterns=list(patterns),
        paired_equal_EyeY_examples=paired,all_flat_RAM_compared=True,
        paired_equal_StpA_examples=paired_STPA,paired_equal_StpG_examples=paired_STPG,
        SP_and_final_IY_checked=True,full_registers_flags_R_T_and_write_multiplicity_compared=False,
        counter_motion_words_and_vector_values_synthetic=True,
        normal_count_provenance_or_historical_eye_role_proved=False,
        historical_STP_role_proved=False,
        stopped_before_search_CALL_6950=True,IRQ_executed=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    r=inspect()
    (ROOT/'Tools/Disasm/Reports/ArchivedEyeArithmeticVerification.json').write_text(
        json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=r['passed'],CPU_profiles=r['CPU_profiles_count'],EyeY_after=[p['EyeY_after'] for p in r['paired_equal_EyeY_examples']])))
