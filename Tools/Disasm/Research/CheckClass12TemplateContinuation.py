"""Полные обходы объектов после настоящего выбора последнего шаблона класса 12.

Документация: ../../../Docs/ActionObjectRecords.md#продолжение-после-выбора-шаблона-класса-12
"""
from collections import Counter
from hashlib import sha256
import contextlib
import io
import json
from pathlib import Path

import CheckClass12TemplateOrigin as parent
from skoolkit.simutils import PC, SP, IXh, IXl, C
from VerifySources import structure_symbols

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    base = parent.Simulator
    captured = []
    class Captured(base):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs)
            captured.append(self)
    path = ROOT/'Tools/Disasm/Reports/Class12TemplateOriginVerification.json'
    previous = path.read_bytes()
    parent.Simulator = Captured
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            preceding = parent.check()
    finally:
        parent.Simulator = base
        path.write_bytes(previous)
    assert json.loads(previous) == preceding and len(captured) == 1
    cpu = captured[0]
    memory = cpu.memory
    assert cpu.registers[PC] == 0x3FFF and memory[0xA152] == 0x12
    assert [memory[0xA14A],memory[0xA14D],memory[0xA151]] == [11,0,0]
    memory.recording = memory.watching = False
    running = False
    events = Counter()
    targets = {0xA111+64*k for k in range(26)}
    state_targets = {address-7 for address in targets}
    availability_targets = {address-16 for address in targets}
    timeline = []
    effect_reserve_offset = structure_symbols()['FACTIONRECORD.EFFECTRESERVE']

    def context(address):
        base_offset = address-0x8000-17
        return memory.banks[2][base_offset+18],memory.banks[2][base_offset+10]

    class Observed(type(memory)):
        def __getitem__(self,address):
            value = super().__getitem__(address)
            if running and isinstance(address,int) and address in targets:
                events['read',address,cpu.registers[PC],value,*context(address)] += 1
                timeline.append(dict(update=frame+2,operation='read_byte11',address=address,
                    PC=cpu.registers[PC],value=value,record_state=context(address)[1]))
            return value
        def __setitem__(self,address,value):
            if running and isinstance(address,int) and address in targets:
                events['write',address,cpu.registers[PC],value,*context(address)] += 1
            if running and isinstance(address,int) and address in state_targets:
                timeline.append(dict(update=frame+2,operation='write_state',address=address,
                    PC=cpu.registers[PC],value=value,
                    previous_state=memory.banks[2][address-0x8000]))
            if (running and isinstance(address,int) and address in availability_targets
                    and value==0x80 and memory.banks[2][address-0x8000]!=0x80):
                assert 0x8000 <= cpu.registers[SP] <= 0xBFFE
                timeline.append(dict(update=frame+2,operation='mark_unavailable',address=address,
                    PC=cpu.registers[PC],previous_high=memory.banks[2][address-0x8000],
                    return_PC=memory.banks[2][cpu.registers[SP]-0x8000]
                        +256*memory.banks[2][cpu.registers[SP]-0x8000+1]))
            return super().__setitem__(address,value)
    memory.__class__ = Observed
    states = []
    for frame in range(256):
        # Создание только внешнего вызова следующего UpdateObjects, поля объектов не подменяются.
        memory[0xBFFE],memory[0xBFFF] = 255,63
        cpu.registers[PC],cpu.registers[SP] = 0xF729,0xBFFE
        for step in range(200000):
            if cpu.registers[PC] == 0x3FFF:
                break
            if cpu.registers[PC]==0xF7BC and cpu.registers[IXh]*256+cpu.registers[IXl]==0xA100:
                timeline.append(dict(update=frame+2,operation='effect_before_state_dispatch',
                    PC=0xF7BC,record_state=memory[0xA10A],
                    effect_reserve=memory[0xA100+effect_reserve_offset],threshold=cpu.registers[C]))
            running = True
            try:
                cpu.run()
            finally:
                running = False
        else:
            raise AssertionError(('Нет возврата UpdateObjects',frame))
        assert cpu.registers[SP] == 0xC000 and memory.o7ffd == 16
        states.append(dict(update=frame+2,instructions=step,state=memory[0xA14A],
            class_code=memory[0xA152],byte11=memory[0xA151],
            link_counter=memory[0xA14D],saved_state=memory[0xA156],
            anchor_high=memory[0xA101],anchor_state=memory[0xA10A],anchor_byte11=memory[0xA111]))
    assert all(row['class_code']==0x12 and row['byte11']==0 for row in states)
    assert not any(address==0xA151 for mode,address,pc,value,kind,state in events)
    first_child_path = [row for row in timeline if row['update']==7
                        and row['address'] in (0xA18A,0xA191)]
    assert [(row['operation'],row['PC'],row['value']) for row in first_child_path] == [
        ('write_state',0xF462,2),('write_state',0x62C7,0x11),('read_byte11',0xF212,0x46)]
    anchor_free = [row for row in timeline if row['operation']=='mark_unavailable' and row['address']==0xA101]
    assert len(anchor_free)==1 and anchor_free[0]['update']==17 and anchor_free[0]['return_PC']==0xF7BF
    assert not any(address==0xA111 and mode=='read' for mode,address,pc,value,kind,state in events)
    assert [(row['update'],row['record_state'],row['effect_reserve'],row['threshold'])
            for row in timeline if row['operation']=='effect_before_state_dispatch'] == [(17,7,7,10)]
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        parent_sha256=sha256(Path(parent.__file__).read_bytes()).hexdigest(),
        historical_parent_report_sha256=sha256(previous).hexdigest(),
        parent_result_unchanged=True,original_disk_sha256=preceding['original_disk_sha256'],
        selected_template_index=preceding['profiles'][-1]['template_index'],
        preceding_initial_R=preceding['profiles'][-1]['initial_R'],
        additional_full_updates=256,states=states,
        state_and_byte11_timeline=timeline,
        child_state02_to11_then_threshold_read_in_update7=True,
        byte11_accesses=[dict(mode=mode,address=address,PC=pc,value=value,
            record_class_before_operation=kind,record_state_before_operation=state,count=count)
            for (mode,address,pc,value,kind,state),count in sorted(events.items())],
        prepared_outer_call_frame=True,object_fields_not_assigned_after_parent=True,
        continuous_main_game_loop=False,IRQ_execution=False,
        other_templates_seeds_cameras_or_field_roles_proved=False,
        assembly_executed=False,native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/Class12TemplateContinuationVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,states=sorted({row['state'] for row in result['states']}),
        byte11_values=sorted({row['byte11'] for row in result['states']}),
        byte11_accesses=result['byte11_accesses'])))
