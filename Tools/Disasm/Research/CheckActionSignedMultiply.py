"""Самостоятельная проверка ACTION C6F4, перенос доказательства карты ограничен сверкой всех инструкций."""
from collections import Counter
from hashlib import sha256
import json
import re
from ClassifyControlsTextDisplay import ROOT
from CheckActionParameterActivation import RecordedBanks,flat_action
from CheckMusic import Simulator,get_registers,PC,SP
from CheckSignedMultiply import signed,sbc16_flags,refresh_cost,refresh_layout,step_refresh_witnesses
from ReferenceControlsPointRespawn import refresh
from CheckStationFlightCycle import DISK,ENTRIES
from CheckActionVertexCodes import logic_flags
from Analyze import payload
from InspectZ80 import decoder
from skoolkit.simutils import R


def refresh_copies(flat, source):
    """Исходные полётные копии и релокация карты с той же последовательностью префиксов M1."""
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(DISK).hexdigest()==manifest['sha256']
    first,end=0xC6F4,0xC88C
    entry=ENTRIES[17]
    original=DISK[entry['offset']+first-0x6000:entry['offset']+end-0x6000]
    entry=ENTRIES[19]
    overlay=DISK[entry['offset']:entry['offset']+entry['length']]
    assert bytes(flat[first:end])==original==overlay[first-0xC000:end-0xC000]
    mapped=source[0x1B63:0x1CFB]
    assert len(mapped)==len(original)==408
    # В абсолютных переходах меняются адресные слова, опкоды и относительные смещения прежние.
    cursor=0
    for row in decoder(flat).disassemble(first,end,'h'):
        size=len(row.bytes)
        code=bytes(row.bytes)
        if row.operation.startswith('JP '):
            assert size==3 and int.from_bytes(code[1:],'little')+0xDB63-first==int.from_bytes(
                mapped[cursor+1:cursor+3],'little')
            assert code[:1]==mapped[cursor:cursor+1]
        else:
            assert code==mapped[cursor:cursor+size]
        cursor+=size
    assert cursor==len(original)
    map_digest=refresh_layout(source)
    assert map_digest==sha256(mapped).hexdigest()
    initial=get_registers({'SP':0x7FFE,'BC':0x36C9,'IX':0xABCD,'IY':0x5C3A},None,False)
    action=step_refresh_witnesses(flat[0xC000:],initial,entry=first)
    threed=step_refresh_witnesses(overlay,initial,entry=first)
    assert len(action)==17 and action==threed and any(row['observed_M1']==128 for row in action)
    return dict(original_disk_sha256=manifest['sha256'],body_sha256=sha256(original).hexdigest(),
                byte_count=len(original),map_body_sha256=map_digest,
                action_witnesses=action,threed_witnesses=threed,prefix_M1_layout_equivalent=True)


def main():
    flat=flat_action()
    action=decoder(flat).disassemble(0xC6F4,0xC88C,'h')
    reference=[0]*65536;raw=payload(7);reference[0xC000:0xC000+len(raw)]=raw
    mapped=decoder(reference).disassemble(0xDB63,0xDCFB,'h')
    delta=0xC6F4-0xDB63
    def relocate(operation):
        return re.sub(r'#([0-9A-F]{4})',lambda m:'#'+format(int(m[1],16)+delta,'04X') if 0xDB63<=int(m[1],16)<0xDCFB else m[0],operation)
    assert len(action)==len(mapped)==245
    assert all(a.address==b.address+delta and len(a.bytes)==len(b.bytes) and a.operation==relocate(b.operation) for a,b in zip(action,mapped))
    refresh_verification=refresh_copies(flat,raw)
    baseline=[bytearray([0xA0+i]*0x4000) for i in range(8)]
    baseline[5],baseline[2],baseline[0]=bytearray(flat[0x4000:0x8000]),bytearray(flat[0x8000:0xC000]),bytearray(flat[0xC000:])
    memory=RecordedBanks(banks=[bytearray(b) for b in baseline],out7ffd=16)
    simulator=Simulator(memory)
    counts=Counter();defects=0
    initial_refresh_values=set()
    for fixed in (0,1,255,256,32767,32768,65535):
        for variable in range(65536):
            for left,right in ((variable,fixed),(fixed,variable)):
                memory.recording=False
                memory[0xBFFE],memory[0xBFFF]=255,63
                serial=counts.total()
                initial=get_registers({'AF':serial&65535,'HL':left,'DE':right,'BC':0x36C9,
                    '^AF':0xDEF0,'^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC,'IX':0xABCD,'IY':0x5C3A,'SP':0xBFFE,'PC':0xC6F4},None,False)
                initial[14],initial[15],initial[26],initial[27]=serial&255,serial&255,serial&1,serial%3
                x,y=signed(left),signed(right);mx,my=abs(x),abs(y)
                large=mx>=256 and my>=256;small=mx<256 and my<256
                defect=large and right==32768
                magnitude=mx*256 if defect else mx*my
                negative=bool((left^right)&32768)
                result=(-magnitude if negative else magnitude)&0xFFFFFFFF
                a=(left>>8)^(right>>8)
                flags=sbc16_flags(0,magnitude>>16,int(bool(magnitude&65535))) if negative else logic_flags(a)
                bc=magnitude>>16 if negative else 0 if large else 0x3600 if not small else 0x36C9
                ix=magnitude&65535 if large else 0xABCD
                wanted=list(initial);wanted[0:2]=[a,flags]
                for position,value in ((2,bc),(4,result&65535),(6,result>>16),(8,ix)):wanted[position:position+2]=[value>>8,value&255]
                wanted[SP],wanted[PC]=0xC000,0x3FFF
                initial_refresh_values.add(initial[R])
                wanted[R]=refresh(initial[R],refresh_cost(left,right))
                expected=[bytearray(b) for b in memory.banks]
                expected[2][0x3FFC:0x3FFE]=bytes((logic_flags(a),a))
                writes=[(2,0x3FFC,logic_flags(a)),(2,0x3FFD,a)]
                simulator.registers[:]=initial;memory.writes=[];memory.recording=True
                for _ in range(260):
                    if simulator.registers[PC]==0x3FFF:break
                    simulator.run()
                else:raise AssertionError('возврат умножения')
                memory.recording=False
                compared=(*range(13),14,R,*range(16,24),PC,26,27)
                assert all(wanted[i]==simulator.registers[i] for i in compared),(left,right,[(i,wanted[i],simulator.registers[i]) for i in compared if wanted[i]!=simulator.registers[i]])
                assert all(a==b for a,b in zip(expected,memory.banks)) and Counter(writes)==Counter(memory.writes),'RAM'
                counts['16x16' if large else '8x8' if small else '8x16']+=1
                defects+=defect
    assert initial_refresh_values==set(range(256))
    report=dict(passed=True,total_cases=counts.total(),paths=dict(counts),second_operand_8000_full_kernel_cases=defects,
        original_action_instructions_executed=True,all_245_instructions_relocation_checked_against_map=True,
        exact_registers_and_flags_except_R=True,every_physical_ram_byte_and_write_multiplicity_checked=True,
        all_words_against_seven_boundaries_both_orders=True,extreme_operand_asymmetry_preserved=True,
        final_R_verified_for_entire_action_matrix=True,initial_R_codes_covered=len(initial_refresh_values),
        refresh_verification=refresh_verification,
        refresh_and_timing_independently_checked=False,all_joint_inputs_exhausted=False,
        assembly_executed=False,irq_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ActionSignedMultiplyVerification.json').write_bytes((json.dumps(report,indent=2)+'\n').encode('utf-8'))
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
