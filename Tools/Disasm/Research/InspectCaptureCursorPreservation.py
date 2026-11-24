"""Сохранение альтернативного курсора при построении очереди и захвате объекта.

Документация: ../../../Docs/ActionProjectedCapture.md#составной-инвариант-курсора-до-захвата
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectRenderHeaderAbsoluteAccesses import absolute_operand

ROOT = Path(__file__).resolve().parents[3]
READ_WINDOWS = ((0xE14F,0xE151),(0xE153,0xE155),(0xE365,0xE369),
                (0xE3FB,0xE3FF),(0xE50A,0xE50C))


def operations(code,first,last):
    rows = [code[pc] for pc in sorted(code) if first<=pc<=last]
    assert rows and rows[0]['address']==first and rows[-1]['address']==last
    for left,right in zip(rows,rows[1:]):
        assert left['address']+len(bytes.fromhex(left['hex']))==right['address']
    return [row['operation'] for row in rows]


def validate_cursor(code):
    assert operations(code,0xE0D1,0xE0DB)==[
        'LD BC,#0040','LD HL,#A100','LD (#E4A7),SP','JR #E0E4']
    assert operations(code,0xE0E2,0xE0EE)==[
        'EXX','ADD HL,BC','LD SP,HL','EX DE,HL','LD HL,#001B',
        'ADD HL,DE','LD A,#80','LD (HL),A','EX DE,HL','EXX']
    assert operations(code,0xE0EF,0xE0F1)==['POP HL','CP H','JR Z,#E0DD']
    assert operations(code,0xE0DD,0xE0DF)==['LD A,L','AND A','JP M,#E4A6']


def validate_read_windows(code):
    allowed = {'LD A,L','LD A,H',"EX AF,AF'",'PUSH HL','LD (#635C),HL'}
    for first,last in READ_WINDOWS:
        ops = operations(code,first,last)
        assert ops[0]==ops[-1]=='EXX' and all(op in allowed for op in ops[1:-1])


def inspect():
    folder = ROOT/'Tools/Disasm/Reports'
    flow_bytes = (folder/'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    functions = json.loads((folder/'Functions.json').read_bytes())
    code = {g['name']:{r['address']:r for r in g['instructions']} for g in flow}
    action = code['Action']
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries = {r['slot']:r for r in manifest['entries']}
    validate_cursor(action)
    validate_read_windows(action)
    root = [('Action',pc) for pc in action if 0xE0D1<=pc<0xE4A6]
    pending,seen = root[:],set()
    called,overrides = set(),[]
    while pending:
        region,pc = key = pending.pop()
        if key in seen:
            continue
        seen.add(key)
        row = code[region][pc]
        # Сверка фактически исследуемой команды с физическим дисковым источником.
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset']+row['offset']
        assert disk[offset:offset+len(raw)]==raw
        match = re.fullmatch(r'(?:CALL|JP|JR) (?:(?:[A-Z]+),)?#([0-9A-F]{4})',row['operation'])
        if not match:
            assert not row['operation'].startswith('RST ')
            continue
        target = int(match[1],16)
        if region=='Action' and (0xE0D1<=target<0xE4A6 or target==0xE4A6):
            if target==0xE4A6:
                assert row['operation'].startswith(('JP ','JR '))
            continue
        if key==('Action',0x6CEC):
            assert row['operation']=='JP #DCE3'
            continue
        target_region = 'Controls' if key==('Action',0x6048) else region
        if target_region!=region:
            overrides.append(dict(PC=pc,target=target,region=target_region))
        owners = [fn for fn in functions if fn['region']==target_region
            and fn['address']<=target<fn['address']+fn['end_offset']-fn['offset']]
        assert len(owners)==1,(region,hex(pc),hex(target))
        fn = owners[0]
        owner = target_region,fn['name']
        if owner in called:
            continue
        called.add(owner)
        pending.extend((target_region,a) for a in code[target_region]
            if fn['address']<=a<fn['address']+fn['end_offset']-fn['offset'])
    assert overrides==[dict(PC=0x6048,target=0xEC59,region='Controls')]
    assert operations(action,0x6043,0x604D)==[
        'LD A,#11','CALL #AB1B','CALL #EC59','LD A,#10','CALL #AB1B']
    assert operations(action,0x6CE4,0x6CEC)==[
        'LD DE,#0000','LD A,#11','CALL #AB1B','JP #DCE3']
    exx = {(region,pc) for region,pc in seen if code[region][pc]['operation']=='EXX'}
    expected_exx = {('Action',pc) for pair in READ_WINDOWS for pc in pair}|{
        ('Action',0xE0E2),('Action',0xE0EE)}
    assert exx==expected_exx
    # Исключение входов в середину парных EXX по прямым ветвям выбранной цепочки.
    interiors = {pc for first,last in READ_WINDOWS for pc in action if first<pc<=last}
    for region,pc in seen:
        row = code[region][pc]
        branch = re.fullmatch(r'(?:CALL|JP|JR|DJNZ) (?:(?:[A-Z]+),)?#([0-9A-F]{4})',row['operation'])
        if region=='Action' and branch:
            target = int(branch[1],16)
            assert target not in interiors
            if 0xE0E2<target<=0xE0EE:
                assert (pc,target)==(0xE0DB,0xE0E4)
    indirect = {(region,pc):code[region][pc]['operation'] for region,pc in seen
                if code[region][pc]['operation'].startswith(('JP (','CALL ('))}
    assert indirect=={('Action',0xAFF3):'JP (IY)',('Action',0xD192):'JP (IX)'}
    assert operations(action,0xE145,0xE149)==['LD IY,#E14C','JP #AF43']
    multiplier_returns = []
    for pc,row in action.items():
        if 0xAF43<=pc<0xAFF5:
            assert 'IY' not in row['operation'] or pc==0xAFF3
            if row['operation']=='JP #D12C':
                previous = action[pc-4]
                assert previous['operation']==f'LD IX,#{pc+3:04X}'
                assert pc+3 in action and pc+3<0xAFF5
                multiplier_returns.append(pc+3)
        if 0xD12C<=pc<0xD194:
            assert 'IY' not in row['operation']
            assert 'IX' not in row['operation'] or pc==0xD192
    assert len(multiplier_returns)==9
    # Проверка, что изменяемые JR делителя остаются на границах его инструкций.
    assert operations(action,0xAF09,0xAF13)==[
        'SUB #08','JR NC,#AF27','LD A,#07','SUB B','LD (#AF14),A','JR NZ,#AF13']
    assert operations(action,0xAF27,0xAF2E)==[
        'LD A,#0F','SUB B','RET C','LD (#AF2F),A','JR NZ,#AF2E']
    dynamic_targets = {}
    for pc in (0xAF13,0xAF2E):
        assert all(action[pc+2+k]['operation']=='ADD HL,HL' for k in range(7))
        targets = [pc+2+delta for delta in range(8)]
        assert all(('Action',target) in seen for target in targets)
        dynamic_targets[pc] = targets
    assert {7-b for b in range(8)}=={15-b for b in range(8,16)}==set(range(8))
    # Контроли запрещают замену чтения альтернативного H записью и изменение шага курсора.
    negative_controls = 0
    for pc,op,validator in ((0xE150,'LD H,A',validate_read_windows),
                            (0xE0D1,'LD BC,#0041',validate_cursor)):
        changed = dict(action)
        changed[pc] = dict(action[pc],operation=op)
        try:
            validator(changed)
        except AssertionError:
            negative_controls += 1
        else:
            raise AssertionError('Повреждённый контроль принят')
    assert action[0x635B]['hex'].lower()=='210000'
    marker_offset = entries[17]['offset']+0xA740-0x6000
    assert disk[marker_offset:marker_offset+2]==bytes.fromhex('8080')
    writers = []
    for row in action.values():
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset']+row['offset']
        assert disk[offset:offset+len(raw)]==raw
        operand = absolute_operand(raw)
        if operand and operand[0]=='write' and any(
                a in (0x635C,0x635D) for a in range(operand[1],operand[1]+operand[2])):
            writers.append(row['address'])
    assert writers==[0x6373,0xE366] and action[0x6370]['operation']=='LD HL,#0000'
    bases = [0xA100+64*k for k in range(25)]
    assert all(base+11!=0x688B and base+12!=0x688B for base in bases)
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        closure_instruction_positions=len(seen),qualified_helper_bodies=[list(row) for row in sorted(called)],
        read_only_EXX_windows=READ_WINDOWS,cursor_EXX_window=[0xE0E2,0xE0EE],
        initial_base=0xA100,stride=64,required_terminal_marker_address=0xA740,
        original_terminal_marker_hex='8080',
        captured_bases_under_conditions=bases,registered_absolute_PendingRecord_writers=writers,
        multiplier_literal_returns=multiplier_returns,divider_dynamic_JR_targets=dynamic_targets,
        rejected_negative_controls=negative_controls,
        assumes_original_control_flow_except_verified_numeric_and_JR_patches=True,
        assumes_callee_returns_valid_stack_and_preserved_terminal_marker=True,
        assumes_no_external_or_mid_instruction_reentry=True,IRQ_NMI_excluded=True,
        captured_HL_and_alternate_BC_preservation_proved_for_this_chain=True,
        producer_derived_PendingRecord_cannot_make_own_link_store_touch_688B=True,
        all_other_PendingRecord_memory_writers_or_lifetime_preservation_proved=False,
        global_count_bound_or_full_game_proved=False,
        CPU_execution=False,assembly_executed=False,native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/CaptureCursorPreservationInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,instructions=result['closure_instruction_positions'],
        helpers=len(result['qualified_helper_bodies']),captured_slots=len(result['captured_bases_under_conditions']))))
