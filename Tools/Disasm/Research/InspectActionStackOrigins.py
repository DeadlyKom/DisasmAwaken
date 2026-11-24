"""Переключения SP в зарегистрированном ACTION, без вывода о глобальной неиспользуемости хвоста.

Документация: ../../../Docs/ActionArchivedFileEnd.md#переключения-sp-и-границы-доказательства
"""
from collections import Counter, deque
from hashlib import sha256
import json
import re

from CheckIntro import ROOT


def polygon_scratch_domain(code, modified):
    """Абстрактный SP по всем ветвям ядра при допустимых целях двух изменяемых переходов."""
    branch_writers = [r for r in modified if r.get('target_region') == 'Action' and r['target'] == 0xD22C]
    branch_values = set()
    for row in branch_writers:
        previous = code[row['writer']-2]['operation']
        match = re.fullmatch(r'LD A,#([0-9A-F]{2})',previous)
        assert match and row['size'] == 1
        branch_values.add(int(match[1],16))
    assert branch_values == {0x36,0x3B,0x45}
    branch_targets = sorted(0xD22D+v for v in branch_values)
    # Допустимая разность крайних байтов 1..31 задаёт чётный адрес развёрнутой записи.
    span_targets = sorted(0xD100+((-2*n)&255) for n in range(1,32))
    pending = deque([(0xD229,0xFFE0)])
    visited = set()
    writes,reads,pushes,pops,exits = set(),set(),set(),set(),set()
    while pending:
        pc,sp = pending.popleft()
        if (pc,sp) in visited:
            continue
        visited.add((pc,sp))
        assert 0xD1C0 <= pc <= 0xD500 and pc in code
        if pc == 0xD263:
            assert sp == 0xFFE0
            exits.add((pc,sp))
            continue
        row = code[pc]
        op = row['operation']
        fallthrough = pc+len(bytes.fromhex(row['hex']))
        if op == 'PUSH HL':
            assert sp == 0xFFE0
            writes.update((sp-2,sp-1))
            pushes.add(pc)
            sp -= 2
        elif op == 'POP HL':
            assert sp == 0xFFDE
            reads.update((sp,sp+1))
            pops.add(pc)
            sp += 2
        else:
            assert not op.startswith(('CALL','RET','RST','PUSH','POP','LD SP,','INC SP','DEC SP','EX (SP)'))
        if pc == 0xD243:
            targets = span_targets
        elif pc == 0xD22B:
            targets = branch_targets+[fallthrough]
        else:
            match = re.fullmatch(r'(JP|JR|DJNZ) (?:(?:([A-Z]+)),)?#([0-9A-F]{4})',op)
            if match:
                targets = [int(match[3],16)]
                if match[2] or match[1] == 'DJNZ':
                    targets.append(fallthrough)
            else:
                assert not op.startswith(('JP','JR','DJNZ'))
                targets = [fallthrough]
        pending.extend((target,sp) for target in targets)
    assert exits == {(0xD263,0xFFE0)}
    assert pushes == {0xD273,0xD3AE} and len(pops) == 10
    assert writes == reads == {0xFFDE,0xFFDF}
    return dict(entry=0xD229,initial_SP=0xFFE0,stop_before_restore=0xD263,
        visited_PC_SP_states=len(visited),SP_values=sorted({sp for _,sp in visited}),
        PUSH_sites=sorted(pushes),POP_sites=sorted(pops),implicit_stack_write_addresses=sorted(writes),
        implicit_stack_read_addresses=sorted(reads),all_restore_entries_have_SP=0xFFE0,
        RowBranch_values=sorted(branch_values),RowBranch_targets=branch_targets,span_targets=span_targets,
        scope='original_registered_instructions_with_valid_SMC_targets_and_no_IRQ',
        all_data_pointer_accesses_or_runtime_opcodes_proved=False)


def polygon_operand_patches(code, modified):
    """Зарегистрированные писатели области меняют только данные операндов, не opcode."""
    selected = [r for r in modified if r.get('target_region') == 'Action'
                and r['target'] < 0xD503 and r['target']+r['size'] > 0xD1C0]
    sites = {}
    control_sites = set()
    for row in selected:
        pc = row['target_instruction']
        instruction = code[pc]
        op = instruction['operation']
        raw = bytes.fromhex(instruction['hex'])
        # Проверка формы затрагиваемой инструкции, все разрешённые здесь операнды следуют за opcode.
        forms = {'XOR #':(0xEE,2),'SUB #':(0xD6,2),'ADD A,#':(0xC6,2),'CP #':(0xFE,2),
                 'JR NC,#':(0x30,2),'JP #':(0xC3,3),'LD SP,#':(0x31,3),
                 'LD HL,#':(0x21,3),'LD L,#':(0x2E,2),'LD E,#':(0x1E,2)}
        matches = [form for prefix,form in forms.items() if op.startswith(prefix)]
        assert matches == [(raw[0],len(raw))]
        written = set(range(row['target'],row['target']+row['size']))
        assert written <= set(range(pc+1,pc+len(raw)))
        if op.startswith(('JP #','JR NC,#')):
            control_sites.add(pc)
        site = sites.setdefault(pc,dict(pc=pc,operation=op,operand_addresses=set(),writers=set()))
        site['operand_addresses'].update(written)
        site['writers'].add(row['writer'])
    assert control_sites == {0xD22B,0xD243}
    assert len(sites) == 16
    return dict(registered_writer_records=len(selected),instruction_sites=len(sites),
        all_registered_writes_touch_operands_only=True,
        original_PUSH_POP_opcodes_unchanged_by_registered_writers=True,
        control_instruction_sites=sorted(control_sites),
        sites=[dict(pc=s['pc'],operation=s['operation'],operand_addresses=sorted(s['operand_addresses']),
                    writers=sorted(s['writers'])) for s in sorted(sites.values(),key=lambda s:s['pc'])],
        unregistered_indirect_stores_and_runtime_code_corruption_excluded=False)


def stack_operation_roles(rows):
    """Назначения исходных мест, отдельно от доказательства текущего значения SP."""
    groups = [
        ('numeric_vector_accumulator', {0xAF54,0xAF67,0xAF8B,0xAF9F,0xAFC4,0xAFD8},
         'Docs/UnclassifiedRanges.md#арифметический-sp-в-векторном-вычислителе'),
        ('face_point_read_pointer', {0xDFD3,0xDFD9,0xDFDF},
         'Docs/ActionFaceOrientation.md#границы-временных-стековых-чтений-точек'),
        ('projected_point_next_pointer', {0xDB9C,0xDBA5,0xDBB0,0xDBBA},
         'Docs/ActionPerspective.md#граница-рабочих-стековых-записей-одной-группы'),
        ('tractor_component_pointer', {0x7348,0x7367,0x7368,0x7385,0x7386},
         'Docs/ActionTractorCollect.md#адресная-граница-стека-компонент'),
        ('queue_payload_write_pointer', {0xE48C,0xE49A},
         'Docs/ActionRenderQueueControl.md#рабочий-sp-при-произвольном-младшем-смещении'),
        ('queue_payload_read_pointer', {0xE4B9,0xE4C2},
         'Docs/ActionRenderQueueControl.md#рабочий-sp-при-произвольном-младшем-смещении'),
        ('render_record_read_pointer', {0xE0E4},
         'Docs/ActionRenderFrameSetup.md#адреса-при-сохранном-исходном-маркере'),
        ('render_view_write_pointer', {0xE15B},
         'Docs/ActionRenderFrameSetup.md#адреса-при-сохранном-исходном-маркере'),
        ('record_component_pointer', {0xE5AE,0xE5D7,0xE5D8,0xE5F2,0xE5F3},
         'Docs/ActionRecordUpdate.md#адресная-граница-временного-sp-обычных-записей'),
        ('restore_CPU_stack', {0x6AAD,0x6C40,0x6CB1,0x6DD1,0x73A3,0xAD07,
                              0xD128,0xD263,0xD79C,0xDEEC,0xDFE3,0xE1B2,
                              0xE4A6,0xE4D5,0xE604,0xE658},
         'Docs/ActionArchivedFileEnd.md#переключения-sp-и-границы-доказательства'),
        ('hyperjump_CPU_stack_reset', {0x4212,0x4240},
         'Docs/ActionArchivedFileEnd.md#переключения-sp-и-границы-доказательства'),
        ('work_buffer_descending_write_start', {0xD10E}, 'Docs/ActionWorkBuffer.md'),
        ('polygon_scratch_stack_start', {0xD5C3},
         'Docs/ActionArchivedFileEnd.md#граница-временного-стека-заливки'),
        ('projected_group_work_page_start', {0xD698}, 'Docs/ActionVertexGroup.md#два-назначения-sp'),
        ('numeric_line_stride', {0xDE00},
         'Docs/ActionArchivedFileEnd.md#переключения-sp-и-границы-доказательства'),
    ]
    # Проверка однозначности распределения, включая десять INC/DEC SP.
    mapping = {}
    for role, sites, documentation in groups:
        for pc in sites:
            assert pc not in mapping
            mapping[pc] = (role, documentation)
    assert set(mapping) == {row['pc'] for row in rows} and len(mapping) == len(rows) == 51
    for row in rows:
        role, documentation = mapping[row['pc']]
        row['semantic_role'] = role
        row['documentation_from_project_root'] = documentation
        row['role_classification_proves_runtime_SP_value'] = False
    return dict(covered_operations=len(rows),roles=dict(Counter(row['semantic_role'] for row in rows)),
                conditional_address_bounds_require_the_documented_entry_and_code_assumptions=True,
                all_CPU_stack_values_or_game_paths_proved=False,
                unknown_tail_unused_proved=False)


def inspect():
    reports = ROOT/'Tools/Disasm/Reports'
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {r['slot']:r for r in manifest['entries']}
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    functions = json.loads((reports/'Functions.json').read_bytes())
    modified_bytes = (reports/'ModifiedCode.json').read_bytes()
    modified = json.loads(modified_bytes)
    rows = []
    action_code = {}
    checked = 0
    stride_rows = []
    for region in flow:
        if region['name'] != 'Action':
            continue
        for instruction in region['instructions']:
            action_code[instruction['address']] = instruction
            # Проверка происхождения всех инструкций области до отбора операций SP.
            raw = bytes.fromhex(instruction['hex'])
            start = entries[instruction['slot']]['offset']+instruction['offset']
            assert disk[start:start+len(raw)] == raw
            checked += 1
            op = instruction['operation']
            if 0xDE00 <= instruction['address'] <= 0xDEEC:
                stride_rows.append(instruction)
            if not op.startswith(('LD SP,','INC SP','DEC SP')):
                continue
            pc = instruction['address']
            owners = [f for f in functions if f['region'] == 'Action'
                      and f['slot'] == instruction['slot']
                      and f['offset'] <= instruction['offset'] < f['end_offset']]
            if op.startswith('LD SP,#'):
                kind = 'immediate_operand'
                operand_start,operand_end = pc+1,pc+3
            elif op.startswith('LD SP,('):
                kind = 'memory_word'
                operand_start,operand_end = pc+2,pc+4
            elif op.startswith('LD SP,'):
                kind = 'register_pair'
                operand_start = operand_end = pc
            else:
                kind = 'relative_adjustment'
                operand_start = operand_end = pc
            writers = [r for r in modified if operand_start < operand_end
                       and r.get('target_region') == 'Action'
                       and r['target'] < operand_end and r['target']+r['size'] > operand_start]
            patched = sorted({a-pc for w in writers for a in range(w['target'],w['target']+w['size'])
                              if operand_start <= a < operand_end})
            rows.append(dict(pc=pc,operation=op,hex=instruction['hex'],slot=instruction['slot'],
                file_offset=instruction['offset'],kind=kind,owners=[f['path'] for f in owners],
                operand_byte_offsets_written_by_registered_SMC=patched,operand_writers=writers,
                runtime_SP_value_proved=False))
    assert rows
    # Проверка исходного интервала, в котором SP используется как числовой шаг строки.
    assert stride_rows[0]['operation'] == 'LD SP,#0020'
    assert stride_rows[-1]['operation'] == 'LD SP,#0000'
    stride_adds = []
    branches = 0
    for row in stride_rows[:-1]:
        op = row['operation']
        assert not op.startswith(('CALL','RET','RST','PUSH','POP','EX (SP)'))
        if op == 'ADD HL,SP':
            stride_adds.append(row['address'])
        match = re.fullmatch(r'(?:JP|JR|DJNZ) (?:(?:[A-Z]+),)?#([0-9A-F]{4})',op)
        if match:
            assert 0xDE03 <= int(match[1],16) <= 0xDEEC
            branches += 1
        elif op.startswith(('JP','JR','DJNZ')):
            raise AssertionError(('Неразобранный переход участка шага строки',row))
    assert stride_adds == [0xDE58,0xDE74,0xDEBC,0xDED8]
    roles = stack_operation_roles(rows)
    result = dict(passed=True,original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(),modified_code_sha256=sha256(modified_bytes).hexdigest(),
        original_Action_instruction_sites_checked=checked,stack_operations=rows,
        counts=dict(Counter(r['kind'] for r in rows)),semantic_role_classification=roles,
        immediate_sites_with_registered_operand_writers=sum(r['kind'] == 'immediate_operand'
            and bool(r['operand_writers']) for r in rows),
        line_stride_interval=dict(start=0xDE00,restore_instruction=0xDEEC,SP_constant=32,
            original_instruction_sites=len(stride_rows),ADD_HL_SP_sites=stride_adds,
            direct_branch_sites_checked=branches,no_original_implicit_stack_operations_before_restore=True,
            requires_IRQ_absence_and_valid_SMC_opcodes_and_saved_SP=True,
            all_runtime_patches_or_entries_exhausted=False),
        polygon_scratch_stack_domain=polygon_scratch_domain(action_code,modified),
        polygon_registered_operand_patches=polygon_operand_patches(action_code,modified),
        limitations=['Реестр охватывает явные LD SP и INC/DEC SP зарегистрированного ACTION',
                    'CALL, RET, PUSH, POP, EX (SP), прерывания и создаваемый код здесь не анализируются',
                    'Содержимое операнда, адрес слова и фактический SP после чтения различаются',
                    'Отсутствие писателя в реестре не исключает косвенных записей',
                    'Значения SP, все входы и отсутствие обращений к неразобранным байтам не доказаны'],
        code_executed=False,assembly_executed=False,native_execution=False)
    (reports/'ActionStackOriginsInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return result


if __name__ == '__main__':
    result = inspect()
    print(json.dumps(dict(counts=result['counts'],
        patched_immediate_sites=result['immediate_sites_with_registered_operand_writers']),ensure_ascii=False))
