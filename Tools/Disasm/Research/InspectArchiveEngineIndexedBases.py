"""Базы IX и собственные адреса стека ENGINE и IRQ с типизированными сохранениями.

Документация: ../../../Docs/Scene1PixelPairs.md#базы-ix-от-входов-engine
"""
from collections import defaultdict, deque
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckArchiveEngineSource import ARCHIVE, DISK_OFFSET, PHYSICAL_SIZE, ROOT, compare_source, decoder


def request_nonindexed_domains(raw, instructions):
    """Повторное применение существующих адресных разборов к двум Request, без нового исполнения CPU."""
    import InspectArchiveFighterUnknownFields as proofs
    request_targets = {0x4847, 0x489A}
    dependency_targets = {base + offset for base in (0x4842, 0x4895) for offset in (0x4B, 0x4C, 0x4F)}
    targets = request_targets | dependency_targets
    for base in (0x4842, 0x4895):
        assert raw[base - 0x4000 + 0x4B:base - 0x4000 + 0x4D] == bytes.fromhex('de44')
        assert raw[base - 0x4000 + 0x4F] == 0
    other = [dict(pc=pc, operation=op) for pc, op in instructions
        if re.search(r'\((?:HL|DE|BC|SP)\)', op)
        and not re.match(r'(?:IN(?:[A-Z],)?|OUT)\(', op)]
    assert len(other) == 80
    # Проверка всех существующих групп с новыми целевыми байтами, договоры этих групп не ослабляются.
    fixed = proofs.inspect_fixed_block_transfers(instructions, watched_addresses=targets)
    loops = proofs.inspect_loop_block_transfers(raw, instructions, fixed, watched_addresses=targets)
    rows = proofs.inspect_row_block_domains(instructions, loops, watched_addresses=targets)
    local = proofs.inspect_other_indirect_contexts(instructions, other, fixed, watched_addresses=targets)
    inputs = proofs.inspect_input_address_domains(raw, instructions, local, watched_addresses=targets)
    bar = proofs.inspect_BAR_address_domains(raw, instructions, inputs, watched_addresses=targets)
    draw = proofs.inspect_fighter_draw_domains(raw, instructions, bar, rows, watched_addresses=targets)
    meters = proofs.inspect_timer_and_meter_domains(raw, instructions, draw, watched_addresses=targets)
    assert rows['all_original_block_sites_count'] == 50
    assert rows['all_original_block_sites_classified_under_stated_contracts']
    assert meters['combined_classified_nonblock_sites'] == 80
    assert meters['remaining_nonblock_sites_count'] == 0
    # Проверка исходных действий из каждой физической строки правил и каждого заголовка BAR.
    rule_actions = [raw[block['address'] - 0x4000 + 1 + 5 * index + 4]
        for block in inputs['blocks'] for index in range(block['count'])]
    next_actions = [group['next_action'] for group in bar['groups']]
    assert len(rule_actions) == 46 and len(next_actions) == 37
    assert all(0 <= value < 36 for value in rule_actions + next_actions)
    parts = dict(fixed=fixed, loops=loops, rows=rows, local=local,
        inputs=inputs, BAR=bar, draw=draw, meters=meters)
    certificate = json.dumps(parts, sort_keys=True, ensure_ascii=False).encode('utf-8')
    return dict(watched_Request_addresses=sorted(request_targets),
        watched_Request_dependency_addresses=sorted(dependency_targets),
        nonblock_sites=sorted(row['pc'] for row in other),
        block_sites=[pc for pc, op in instructions if op in ('LDI', 'LDIR')],
        nonblock_sites_checked=80, block_sites_checked=50,
        all_130_sites_excluded_under_existing_resource_and_geometry_contracts=True,
        domain_checker_source_sha256=sha256(Path(proofs.__file__).read_bytes()).hexdigest(),
        recomputed_domain_certificate_sha256=sha256(certificate).hexdigest(),
        retained_preconditions={name: {key: value for key, value in part.items()
            if key.startswith(('requires_', 'required_', 'exclusion_requires_', 'all_callers_'))}
            for name, part in parts.items()},
        physical_rule_Action_values=rule_actions, physical_BAR_NextAction_values=next_actions,
        all_original_rule_and_header_action_values_below_36=True,
        Request_range_one_step_preserved_by_three_known_writers_under_preconditions=True,
        resource_geometry_and_step_preconditions_established_globally=False,
        ROM_internal_or_external_writers_exhausted=False, global_Request_invariant_proved=False)


def inspect():
    raw = (ARCHIVE/'46_ENGINE.C.sectors.bin').read_bytes()
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert raw == disk[DISK_OFFSET:DISK_OFFSET + PHYSICAL_SIZE]
    instructions = []
    assert compare_source(raw, instructions_out=instructions) == (1325, 653)
    operations = dict(instructions)
    flat = [0]*65536
    flat[0x4000:0x5100] = raw
    disassembler = decoder(flat)
    following = {}
    for pc, _ in instructions:
        decoded, *_ = disassembler.disassemble(pc, pc+1, 'h')
        following[pc] = pc + len(decoded.bytes)
    rom = (ROOT/'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    assert rom[0x3D2F:0x3D31] == bytes.fromhex('00C9')
    assert rom[0x2A53:0x2A56] == bytes.fromhex('ED79C9')
    operations.update({0x3D2F:'NOP', 0x3D30:'RET', 0x2A53:'OUT(C),A', 0x2A55:'RET'})
    following.update({0x3D2F:0x3D30, 0x3D30:0x3D31, 0x2A53:0x2A55, 0x2A55:0x2A56})

    # Проверка замкнутого цикла сохранения фона, обе исходные базы и счётчик 16 заданы до CALL.
    timer = [(pc, op) for pc, op in instructions if 0x4AD5 <= pc < 0x4AF2]
    assert [op for _, op in timer] == ["EXAF,AF'", 'LDA,(HL)', 'LD(IX+#0),A',
        'INCIX', 'INCIX', 'LDA,(DE)', 'AND(HL)', 'LD(HL),A', 'INCDE',
        'LDA,(DE)', 'OR(HL)', 'LD(HL),A', 'INCDE', 'LDBC,(#4A4B)',
        'ORA', 'SBCHL,BC', "EXAF,AF'", 'DECA', 'JRNZ,#4AD5', 'RET']
    assert [(pc, op) for pc, op in instructions if op == 'CALL#4AD5'] == [
        (0x4AAD, 'CALL#4AD5'), (0x4AD1, 'CALL#4AD5')]
    assert [operations[pc] for pc in (0x4AA7, 0x4AA9, 0x4ACB, 0x4ACD)] == [
        'LDA,#10', 'LDIX,#4C68', 'LDA,#10', 'LDIX,#4C69']
    # Проверка отсутствия входов между загрузкой счётчика и вызовами цикла.
    for pc, op in instructions:
        branch = re.fullmatch(r'(?:CALL|JP|JR)(?:[A-Z]+,)?#([0-9A-F]+)', op)
        if branch:
            assert int(branch[1], 16) not in (0x4AA9, 0x4AAD, 0x4ACD, 0x4AD1), (hex(pc), op)
    indexed = {pc for pc, op in instructions if '(IX+' in op}
    assert len(indexed) == 127
    domains = defaultdict(set)
    profiles = []
    stack_profiles = []
    main_sp_values = set()
    for root in (0x4000, 0x463F):
        # Символьный входной IX не является разрешённой базой индексного обращения.
        incoming = 'entry_IX'
        initial_words = () if root == 0x4000 else (('return', 0x3FFF),)
        pending = deque([(root, 0x6000, initial_words, incoming)])
        seen, exits, dos_calls, irq_restores = set(), set(), set(), set()
        stack_reads, stack_writes, context_return_sites = defaultdict(set), defaultdict(set), set()
        while pending:
            pc, top, words, ix = state = pending.popleft()
            if state in seen:
                continue
            seen.add(state)
            assert len(seen) < 200000 and len(words) < 128
            if pc in (0x3FFF, 0x5C26):
                if root == 0x463F and pc == 0x3FFF:
                    assert ix == incoming
                    irq_restores.add(pc)
                exits.add(pc)
                continue
            assert pc in operations, (hex(pc), words)
            op = operations[pc]
            next_pc = following[pc]
            current_sp = (top - 2 * len(words)) & 65535
            if root == 0x4000:
                main_sp_values.add(current_sp)

            def stack_access(kind):
                # Расчёт двух байтов машинного слова, аппаратный возврат IRQ связывается с прерванным main отдельно.
                if root == 0x463F and top == 0x6000:
                    assert kind == 'read' and op == 'RET' and len(words) == 1
                    context_return_sites.add(pc)
                    return
                address = current_sp if kind == 'read' else (current_sp - 2) & 65535
                (stack_reads if kind == 'read' else stack_writes)[pc].update(
                    (address, (address + 1) & 65535))

            def enqueue(target, stack=words, base=top, index=ix):
                pending.append((target, base, stack, index))

            if pc in indexed:
                assert isinstance(ix, int), (hex(pc), 'Недоказанная база IX', ix)
                assert ix in (0x4842, 0x4895), (hex(pc), hex(ix))
                domains[pc].add(ix)
            if pc == 0x4000:
                assert op == 'LDSP,#6000'
                enqueue(next_pc, (), 0x6000)
            elif pc == 0x4644:
                assert op == 'LDSP,#463F'
                enqueue(next_pc, (), 0x463F)
            elif pc == 0x4668:
                assert root == 0x463F and not words and op == 'LDSP,#0'
                enqueue(next_pc, (('return', 0x3FFF),), 0x6000)
            elif match := re.fullmatch(r'LDIX,#([0-9A-F]+)', op):
                enqueue(next_pc, index=int(match[1], 16))
            elif op.startswith('PUSH'):
                stack_access('write')
                value = ('return', 0x2A53) if pc == 0x5002 else ('ix', ix) if op == 'PUSHIX' else ('data', None)
                enqueue(next_pc, words + (value,))
            elif op.startswith('POP'):
                stack_access('read')
                assert words
                if op == 'POPIX':
                    assert words[-1][0] == 'ix'
                    ix = words[-1][1]
                enqueue(next_pc, words[:-1], index=ix)
            elif match := re.fullmatch(r'CALL([A-Z]+,)?#([0-9A-F]+)', op):
                stack_access('write')
                target = int(match[2], 16)
                if target == 0x3D13:
                    # DOS может изменить IX, последующий игровой код обязан установить новую базу.
                    dos_calls.add(pc)
                    # Сводка успешного сбалансированного DOS учитывает собственное возвратное слово CALL.
                    stack_reads[pc].update(((current_sp - 2) & 65535, (current_sp - 1) & 65535))
                    enqueue(next_pc, index='DOS_unknown_IX')
                elif target == 0x4AD5:
                    assert pc in (0x4AAD, 0x4AD1)
                    assert operations[0x4AF1] == 'RET'
                    start = 0x4C68 if pc == 0x4AAD else 0x4C69
                    assert ix == start
                    # Проверенное тело таймера не создаёт дополнительных слов, его RET снимает слово этого CALL.
                    stack_reads[0x4AF1].update(((current_sp - 2) & 65535, (current_sp - 1) & 65535))
                    domains[0x4AD7].update(range(start, start+32, 2))
                    enqueue(next_pc, index=start+32)
                else:
                    enqueue(target, words + (('return', next_pc),))
                if match[1]:
                    enqueue(next_pc)
            elif op.startswith('RET'):
                stack_access('read')
                assert words and words[-1][0] == 'return', (hex(pc), words)
                enqueue(words[-1][1], words[:-1])
                if op != 'RET':
                    enqueue(next_pc)
            elif pc == 0x4FB5:
                assert op == 'JP#0'
                for target in (0x4FB8, 0x4FCF, 0x4FE5):
                    enqueue(target)
            elif match := re.fullmatch(r'(JP|JR)([A-Z]+,)?#([0-9A-F]+)', op):
                enqueue(int(match[3], 16))
                if match[2]:
                    enqueue(next_pc)
            elif match := re.fullmatch(r'DJNZ#([0-9A-F]+)', op):
                enqueue(int(match[1], 16))
                enqueue(next_pc)
            elif op == 'HALT':
                assert pc == 0x4A83 and operations[0x4A82] == 'DI'
                exits.add(pc)
            else:
                assert 'SP' not in op or op == 'LD(#4669),SP'
                assert not re.match(r'(?:LDIX[HL],|INCIX|DECIX|ADDIX,|EX\(SP\),IX)', op)
                enqueue(next_pc)
        profiles.append(dict(root=root, states=len(seen), exits=sorted(exits),
            external_DOS_call_sites=sorted(dos_calls), IRQ_original_IX_restored_on_return=bool(irq_restores)))
        stack_profiles.append(dict(root=root,
            reads=[dict(PC=pc, addresses=sorted(addresses)) for pc, addresses in sorted(stack_reads.items())],
            writes=[dict(PC=pc, addresses=sorted(addresses)) for pc, addresses in sorted(stack_writes.items())],
            interrupted_main_return_read_sites=sorted(context_return_sites)))

    # Проверка полноты всех 127 мест и физических адресов, включая оба байта SourceRows.
    assert set(domains) == indexed
    assert profiles[1]['IRQ_original_IX_restored_on_return']
    targets = {0x4A51, 0x4A52, 0x4A56}
    fighter_targets = {0x4842 + offset for offset in (8, 10)} | {
        0x4895 + offset for offset in (8, 10)}
    # Проверка аппаратного слова PC при IRQ в известных контекстах main и отдельного частного стека обработчика.
    assert main_sp_values and stack_profiles[1]['interrupted_main_return_read_sites']
    hardware_word = {(sp + delta) & 65535 for sp in main_sp_values for delta in (-2, -1)}
    stack_addresses = hardware_word | {address for profile in stack_profiles
        for kind in ('reads', 'writes') for site in profile[kind] for address in site['addresses']}
    assert not targets.intersection(stack_addresses)
    assert not fighter_targets.intersection(stack_addresses)
    stack_proof = dict(main_SP_values=sorted(main_sp_values), profiles=stack_profiles,
        hardware_IRQ_PC_word_addresses_for_main_contexts=sorted(hardware_word),
        stack_destination_envelope=[min(stack_addresses), max(stack_addresses)],
        scene_unknown_addresses=sorted(targets), own_stack_and_main_hardware_PC_word_excluded_from_targets=True,
        fighter_unknown_addresses=sorted(fighter_targets),
        own_stack_and_main_hardware_PC_word_excluded_from_fighter_targets=True,
        CALL_return_word_included_for_balanced_DOS_summary=True,
        DOS_ROM_internal_stack_and_IRQ_during_ROM_exhausted=False,
        initial_SP_reset_original_dispatch_and_valid_typed_frames_required=True,
        IRQ_in_known_main_contexts_and_private_IRQ_stack_only=True,
        nested_IRQ_and_arbitrary_entries_excluded=True,
        indirect_memory_writes_corrupting_stack_frames_excluded_by_contract=True)
    accesses = []
    for pc in sorted(indexed):
        match = re.search(r'\(IX\+#([0-9A-F]+)\)', operations[pc])
        offset = int(match[1], 16)
        assert offset <= 0x52
        addresses = sorted(base + offset for base in domains[pc])
        assert not targets.intersection(addresses)
        assert not fighter_targets.intersection(addresses)
        accesses.append(dict(address=pc, operation=operations[pc], bases=sorted(domains[pc]), data_addresses=addresses))
    assert domains[0x4AD7] == set(range(0x4C68, 0x4C88))
    # Поиск всех индексных писателей Request по фактическим базам, а не только по тексту смещения.
    request_addresses = {0x4847, 0x489A}
    request_dependencies = {base + offset for base in (0x4842, 0x4895) for offset in (0x4B, 0x4C, 0x4F)}
    assert not request_addresses.intersection(stack_addresses)
    assert not request_dependencies.intersection(stack_addresses)
    request_stores = []
    request_sources = {
        0x4159: (0x4157, 'LDA,#22', 'constant_action_34'),
        0x4228: (0x4225, 'LDA,(IX+#4F)', 'NextAction_from_loaded_BAR_header'),
        0x44DA: (0x44D9, 'LDA,(HL)', 'Action_from_selected_input_rule'),
    }
    for site in accesses:
        hits = request_addresses.intersection(site['data_addresses'])
        if not hits or not re.fullmatch(r'LD\(IX\+#[0-9A-F]+\),A', site['operation']):
            continue
        pc = site['address']
        producer_pc, producer_op, source_kind = request_sources[pc]
        assert operations[producer_pc] == producer_op and following[producer_pc] == pc
        assert site['operation'] == 'LD(IX+#5),A'
        request_stores.append(dict(PC=pc, operation=site['operation'], bases=site['bases'],
            Request_addresses=sorted(hits), producer_PC=producer_pc,
            producer_operation=producer_op, source_kind=source_kind))
    assert {row['PC'] for row in request_stores} == set(request_sources)
    absolute_request_stores = []
    for pc, op in instructions:
        for operand in re.finditer(r'\(#([0-9A-F]+)\)', op):
            address = int(operand[1], 16)
            pair = bool(re.fullmatch(r'LD(?:BC|DE|HL|SP|IX|IY),\(#[0-9A-F]+\)', op)
                        or re.fullmatch(r'LD\(#[0-9A-F]+\),(?:BC|DE|HL|SP|IX|IY)', op))
            if (request_addresses | request_dependencies).intersection(
                    (address + i) & 65535 for i in range(2 if pair else 1)):
                assert re.fullmatch(r'LD(?:A|BC|DE|HL|SP|IX|IY),\(#[0-9A-F]+\)', op)
        store = re.fullmatch(r'LD\(#([0-9A-F]+)\),(A|BC|DE|HL|SP|IX|IY)', op)
        if store:
            target, width = int(store[1], 16), 1 if store[2] == 'A' else 2
            if (request_addresses | request_dependencies).intersection((target + i) & 65535 for i in range(width)):
                absolute_request_stores.append(dict(PC=pc, operation=op))
        if '(IX+#5)' in op and not op.startswith('LDA,'):
            assert pc in request_sources
    assert not absolute_request_stores
    dependency_references = [site for site in accesses if request_dependencies.intersection(site['data_addresses'])]
    assert {site['address']: site['operation'] for site in dependency_references} == {
        0x4225: 'LDA,(IX+#4F)', 0x42EC: 'LD(IX+#4F),A',
        0x448B: 'LDE,(IX+#4B)', 0x448E: 'LDD,(IX+#4C)'}
    assert operations[0x42EA] == 'LDA,(HL)' and operations[0x42EB] == 'INCHL'
    assert following[0x42EA] == 0x42EB and following[0x42EB] == 0x42EC
    request_writer_inventory = dict(addresses=sorted(request_addresses), indexed_stores=request_stores,
        own_stack_and_main_hardware_PC_word_excluded_from_Request=True,
        dependency_addresses=sorted(request_dependencies),
        indexed_dependency_references=dependency_references,
        Rules_has_no_indexed_writer_and_original_pointer_44DE=True,
        NextAction_single_indexed_writer_from_BAR_at_42EC=True,
        absolute_LD_stores_to_Request_or_dependencies=absolute_request_stores,
        own_stack_excluded_from_Request_dependencies=True,
        absolute_byte_or_word_LD_stores=absolute_request_stores,
        original_Request_values={str(base): raw[base + 5 - 0x4000] for base in (0x4842, 0x4895)},
        fixed_action_value=0x22,
        NextAction_and_input_rule_values_require_original_resource_contracts=True,
        indirect_block_ROM_or_external_writers_to_Request_exhausted=False,
        all_Request_writers_closed_globally=False)
    request_writer_inventory['other_indirect_and_block_domains'] = request_nonindexed_domains(raw, instructions)
    request_writer_inventory['joint_Request_NextAction_Rules_preservation_under_resource_contracts'] = True
    return dict(passed=True, method='interprocedural_IX_domains_with_typed_call_and_saved_IX_stack',
        original_engine_sha256=sha256(raw).hexdigest(), dos_bridge_ROM_sha256=sha256(rom).hexdigest(),
        original_instruction_count=1325, indexed_sites=127, profiles=profiles, accesses=accesses,
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        own_stack_address_domains=stack_proof,
        Request_writer_inventory=request_writer_inventory,
        timer_loop_original_instructions=len(timer), timer_loop_count=16,
        scene_unknown_addresses=sorted(targets), all_indexed_sites_excluded_from_scene_unknowns=True,
        fighter_unknown_addresses=sorted(fighter_targets), all_indexed_sites_excluded_from_fighter_unknowns=True,
        external_DOS_IX_conservatively_unknown=True, external_DOS_balanced_return_required=True,
        original_dispatch_and_control_flow_required=True, asynchronous_IRQ_not_interleaved=True,
        IRQ_incoming_IX_restore_checked=True, nested_IRQ_excluded=True,
        arbitrary_direct_function_entries_excluded=True, ROM_internal_memory_accesses_exhausted=False,
        global_scene_unknown_fields_unusedness_proved=False,
        global_fighter_unknown_fields_unusedness_proved=False, CPU_execution=False,
        assembly_executed=False, native_execution=False)


def inspect_code_operand_writes():
    """Прямые писатели машинных инструкций ENGINE, с учётом обоих байтов слова.

    Документация: ../../../Docs/Scene1PixelPairs.md#прямые-записи-в-изменяемые-операнды-engine
    """
    raw = (ARCHIVE/'46_ENGINE.C.sectors.bin').read_bytes()
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert raw == disk[DISK_OFFSET:DISK_OFFSET + PHYSICAL_SIZE]
    instructions = []
    assert compare_source(raw, instructions_out=instructions) == (1325, 653)
    flat = [0]*65536
    flat[0x4000:0x5100] = raw
    disassembler = decoder(flat)
    owners = {}
    # Построение физических границ команд, данные между процедурами не считаются кодом.
    for pc, operation in instructions:
        decoded, *_ = disassembler.disassemble(pc, pc+1, 'h')
        for address in range(pc, pc+len(decoded.bytes)):
            assert address not in owners
            owners[address] = (pc, operation)
    sites = []
    # Поиск пересечения прямых записей с любым байтом зарегистрированной команды.
    for pc, operation in instructions:
        match = re.fullmatch(r'LD\(#([0-9A-F]+)\),(A|HL|DE|BC|SP|IX|IY)', operation)
        if not match:
            continue
        target = int(match[1], 16)
        width = 1 if match[2] == 'A' else 2
        touched = [(target+i) & 65535 for i in range(width)
                   if ((target+i) & 65535) in owners]
        if not touched:
            continue
        owner = {owners[address] for address in touched}
        assert len(owner) == 1
        target_pc, target_operation = owner.pop()
        assert all(address > target_pc for address in touched)
        sites.append(dict(writer=pc, operation=operation, target=target,
            width=width, instruction=target_pc, target_operation=target_operation,
            touches_opcode=False))
    expected = {
        0x4020: (0x4FB6, 2, 0x4FB5, 'JP#0'),
        0x4640: (0x4669, 2, 0x4668, 'LDSP,#0'),
        0x471D: (0x4740, 1, 0x473F, 'CP#0'),
        0x4934: (0x4A44, 2, 0x4A43, 'LDBC,#0')}
    assert {s['writer']: (s['target'], s['width'], s['instruction'], s['target_operation'])
            for s in sites} == expected
    # Проверка неизменности адресов прямых обращений, индексных смещений и кода операций.
    assert all(s['target_operation'] in ('JP#0', 'LDSP,#0', 'CP#0', 'LDBC,#0') for s in sites)
    report = dict(passed=True, source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_engine_sha256=sha256(raw).hexdigest(), original_disk_offset=DISK_OFFSET,
        original_instructions_checked=1325, direct_code_write_sites=sites,
        direct_memory_address_operands_modified_by_these_sites=False,
        indexed_displacements_modified_by_these_sites=False,
        opcode_bytes_modified_by_these_sites=False,
        SP_BC_and_dispatch_changes_can_affect_indirect_addresses=True,
        indirect_block_stack_ROM_or_external_code_writers_exhausted=False,
        arbitrary_patch_values_or_reentry_proved_safe=False,
        global_scene_unknown_fields_unusedness_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ArchiveEngineCodeOperandWritesInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    return report


if __name__ == '__main__':
    report = inspect()
    (ROOT/'Tools/Disasm/Reports/ArchiveEngineIndexedBasesInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({key:report[key] for key in ('passed', 'indexed_sites', 'profiles',
        'all_indexed_sites_excluded_from_scene_unknowns')}, indent=2))
