"""Фазовый допуск AdvanceC и фактические варианты входа TickDispatch.

Документация: ../../../Docs/ModifiedOpcodeDomains.md#фаза-c-и-вход-tickdispatch
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckMusic import ROOT,Simulator,get_registers
from skoolkit.simutils import A,B,C,F,PC,SP


def check():
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entry=next(r for r in manifest['entries'] if r['slot']==10)
    source=disk[entry['offset']:entry['offset']+entry['length']]
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    code={r['address']:r for g in json.loads(flow_bytes) if g['name']=='Music' for r in g['instructions']}
    expected={0xE37C:'LD A,#03',0xE37E:'DEC A',0xE37F:'LD (#E37D),A',
        0xE382:'JR Z,#E3BA',0xE384:'DEC A',0xE385:'RET NZ',
        0xE3BA:'INC A',0xE3BB:'LD (#DE1F),A',0xDE1F:'JP #DFE3'}
    # Проверка исходного фазового префикса, писателя и изменяемого входа по байтам TRD.
    for pc,operation in expected.items():
        row=code[pc]
        assert row['operation']==operation and row['offset']==pc-0xDB00 and row['slot']==10
        raw=bytes.fromhex(row['hex'])
        assert source[row['offset']:row['offset']+len(raw)]==raw
    modified_bytes=(reports/'ModifiedCode.json').read_bytes()
    touching=[r for r in json.loads(modified_bytes) if r.get('target_slot')==10
              and r['target_offset']<=0x31F<r['target_offset']+r['size']]
    assert {(r['region'],r['writer'],r['target'],r['size']) for r in touching}=={
        ('Music',0xDE25,0xDE1F,1),('Music',0xE3BB,0xDE1F,1)}
    assert code[0xDE23]['operation']=='LD A,#C3' and code[0xDE25]['operation']=='LD (#DE1F),A'

    class PhaseMemory(bytearray):
        recording=False
        def __setitem__(self,address,value):
            if self.recording:
                self.writes.append((address,value))
            super().__setitem__(address,value)

    paths={'channel_C':0,'channel_B':0,'ordinary_return':0}
    for phase in range(256):
        memory=PhaseMemory(bytes(65536))
        memory[0xDB00:0xDB00+len(source)]=source
        memory[0xE37D]=phase
        memory[0x7FFE:0x8000]=b'\xFF\x3F'
        before=bytearray(memory)
        cpu=Simulator(memory)
        flags=(73*phase+19)&255
        cpu.registers[:]=get_registers(dict(PC=0xE37C,SP=0x7FFE,AF=0xA500|flags,
            BC=0xA55A,DE=0x1357,HL=0x2468),None,False)
        memory.writes=[]
        memory.recording=True
        entered_C=False
        # Исполнение только фазового выбора до следующего канала либо обычного возврата.
        for _ in range(12):
            pc=cpu.registers[PC]
            if pc in (0xE386,0xE3BE,0x3FFF):
                break
            if pc==0xE3BA:
                assert cpu.registers[A]==0 and cpu.registers[F]&0x40
                entered_C=True
            cpu.run()
        else:
            raise AssertionError(('Фазовый префикс не завершился',phase))
        memory.recording=False
        expected_writes=[(0xE37D,(phase-1)&255)]
        before[0xE37D]=(phase-1)&255
        if phase==1:
            paths['channel_C']+=1
            assert entered_C and cpu.registers[PC]==0xE3BE and cpu.registers[A]==1
            assert cpu.registers[SP]==0x7FFE and cpu.registers[F]==flags&1
            expected_writes.append((0xDE1F,1))
            before[0xDE1F]=1
        elif phase==2:
            paths['channel_B']+=1
            assert not entered_C and cpu.registers[PC]==0xE386 and cpu.registers[A]==0
            assert cpu.registers[SP]==0x7FFE
        else:
            paths['ordinary_return']+=1
            assert not entered_C and cpu.registers[PC]==0x3FFF and cpu.registers[SP]==0x8000
            assert cpu.registers[A]==(phase-2)&255
        assert memory.writes==expected_writes and bytes(memory)==before
        # Реальное исполнение изменённого или исходного входа, без исполнения последующего EXX/синтеза.
        memory.writes=[]
        memory.recording=True
        cpu.registers[PC]=0xDE1F
        sp=cpu.registers[SP]
        cpu.run()
        memory.recording=False
        assert not memory.writes and bytes(memory)==before and cpu.registers[SP]==sp
        if phase==1:
            assert cpu.registers[PC]==0xDE22 and cpu.registers[B]*256+cpu.registers[C]==0xDFE3
        else:
            assert cpu.registers[PC]==0xDFE3 and cpu.registers[B]*256+cpu.registers[C]==0xA55A
    assert paths==dict(channel_C=1,channel_B=1,ordinary_return=254)
    report=dict(passed=True,source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        modified_code_sha256=sha256(modified_bytes).hexdigest(),original_instructions_checked=len(expected),
        phase_cases=256,paths=paths,AdvanceC_reached_only_for_initial_phase_1=True,
        A_before_AdvanceC_INC_always_0=True,writer_value=1,
        registered_entry_opcode_writer_sites=[0xDE25,0xE3BB],entry_opcode_domain_under_checked_paths=[1,0xC3],
        original_C3_entry_runs=255,modified_01_entry_runs=1,
        full_RAM_and_all_write_events_checked=True,phase_operand_prepared_for_each_case=True,
        actual_other_channel_bodies_full_frames_and_indirect_middle_entries_proved=False,
        CPU_execution=True,IRQ_executed=False,assembly_executed=False,native_execution=False)
    (reports/'MusicTickEntryOpcodeVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return report


if __name__=='__main__':
    result=check()
    print(json.dumps(dict(passed=True,phase_cases=result['phase_cases'],paths=result['paths'])))
