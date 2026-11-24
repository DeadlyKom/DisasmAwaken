"""Сигнатуры старых загрузочных процедур в фиксированном банке 5 достигнутого запуска.

Документация: ../../../Docs/ControlsLegacyLoadChain.md#рабочая-копия-в-достигнутом-запуске
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import CheckMouseDepartureObjectGlyphs as parent
from CheckAwakenBasicRun import BasicLoadMemory
from skoolkit.simutils import PC,A,H,L

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot']==23)
    raw = disk[entry['offset']+0x7F:entry['offset']+0x13B]
    assert raw[:5]==bytes.fromhex('1100000600')
    assert raw[0x5E32-0x5E1F:0x5E35-0x5E1F]==bytes.fromhex('310000')
    mutable = {0x5E20,0x5E21,0x5E23,0x5E33,0x5E34}
    fixed = {0x5E1F+k:value for k,value in enumerate(raw) if 0x5E1F+k not in mutable}
    spans = dict(LoadLegacyPackedBlock=(0x5E1F,0x5E4D),ReadLegacySectors=(0x5E4D,0x5ED2),
                 WriteLegacyDiskPort=(0x5ED2,0x5ED6),CallLegacyDosRom=(0x5ED6,0x5EDB))
    assert len(fixed)==183

    def observe(cpu):
        memory = cpu.memory
        wrong = {a for a,v in fixed.items() if memory.banks[5][a-0x4000]!=v}
        minimum = {name:sum(first<=a<end for a in wrong) for name,(first,end) in spans.items()}
        state = dict(minimum_total_mismatches=len(wrong),minimum_fragment_mismatches=minimum,
                     fixed_byte_CPU_writes=0,mutable_byte_CPU_writes=0,
                     matched_fragment_CPU_steps=Counter(),candidate_fragment_CPU_steps=Counter())
        active = False

        def physical(address):
            if 0x4000<=address<0x8000:
                return address
            if 0xC000<=address<=0xFFFF and memory.o7ffd&7==5:
                return address-0x8000
            return None

        class Observed(type(memory)):
            def __setitem__(self,address,value):
                super().__setitem__(address,value)
                if not active or not isinstance(address,int):
                    return
                canonical = physical(address)
                if canonical in mutable:
                    state['mutable_byte_CPU_writes'] += 1
                if canonical not in fixed:
                    return
                state['fixed_byte_CPU_writes'] += 1
                if self.banks[5][canonical-0x4000]==fixed[canonical]:
                    wrong.discard(canonical)
                else:
                    wrong.add(canonical)
                state['minimum_total_mismatches'] = min(state['minimum_total_mismatches'],len(wrong))
                for name,(first,end) in spans.items():
                    if first<=canonical<end:
                        minimum[name] = min(minimum[name],sum(first<=a<end for a in wrong))
                        break
        memory.__class__ = Observed
        for opcode,operation in enumerate(tuple(cpu.opcodes)):
            def execute(operation=operation):
                nonlocal active
                canonical = physical(cpu.registers[PC])
                if canonical is not None:
                    for name,(first,end) in spans.items():
                        if first<=canonical<end:
                            state['candidate_fragment_CPU_steps'][name] += 1
                            if not any(first<=a<end for a in wrong):
                                state['matched_fragment_CPU_steps'][name] += 1
                            break
                active = True
                try:
                    operation()
                finally:
                    active = False
            cpu.opcodes[opcode] = execute
        accept = cpu.accept_interrupt
        def accept_interrupt(registers,mem,previous_pc):
            nonlocal active
            active = True
            try:
                return accept(registers,mem,previous_pc)
            finally:
                active = False
        cpu.accept_interrupt = accept_interrupt
        return state

    # Проверка обнаружения полной копии через оба физических отображения банка 5.
    controls = []
    for upper in (False,True):
        memory = BasicLoadMemory()
        memory.out7ffd(0x15 if upper else 0x10)
        memory[0x4000] = 0x77
        cpu = parent.Simulator(memory)
        state = observe(cpu)
        for address,value in fixed.items():
            target = address+0x8000 if upper else address
            cpu.registers[H],cpu.registers[L],cpu.registers[A] = target>>8,target&255,value
            cpu.run(start=0x4000)
        assert state['minimum_total_mismatches']==0
        assert all(value==0 for value in state['minimum_fragment_mismatches'].values())
        controls.append(dict(upper_alias=upper,CPU_writes=state['fixed_byte_CPU_writes'],full_copy_detected=True))
    original = parent.check_intro_transition
    states = []
    def loader(*args,**kwargs):
        prior = kwargs['cpu_probe']
        def probe(cpu):
            prior(cpu)
            states.append(observe(cpu))
        kwargs['cpu_probe'] = probe
        return original(*args,**kwargs)
    parent.check_intro_transition = loader
    try:
        underlying = parent.inspect(frames=256)
    finally:
        parent.check_intro_transition = original
    assert len(states)==1
    previous = (ROOT/'Tools/Disasm/Reports/MouseDepartureObjectGlyphsVerification.json').read_bytes()
    assert json.loads(previous)==underlying
    state = states[0]
    assert state['minimum_total_mismatches']>0 and not state['matched_fragment_CPU_steps']
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        parent_sha256=sha256(Path(parent.__file__).read_bytes()).hexdigest(),
        historical_parent_report_sha256=sha256(previous).hexdigest(),parent_result_unchanged=True,
        original_disk_sha256=manifest['sha256'],fixed_signature_bytes=183,
        ignored_mutable_addresses=sorted(mutable),worker_spans=spans,
        presence_observation=state,observer_controls=controls,completed_flight_frames=256,
        upper_alias_writes_and_hardware_PC_push_included=True,
        direct_host_bank_array_writes_not_observed=True,
        other_game_paths_or_global_legacy_unreachability_proved=False,
        CPU_execution=True,assembly_executed=False,native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/ReachedLegacyLoaderPresenceVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['presence_observation']))
