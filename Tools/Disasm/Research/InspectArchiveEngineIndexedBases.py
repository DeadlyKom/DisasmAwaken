"""Базы IX от входа ENGINE и IRQ, с типизированными сохранениями IX на стеке.

Документация: ../../../Docs/Scene1PixelPairs.md#базы-ix-от-входов-engine
"""
from collections import defaultdict, deque
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckArchiveEngineSource import ARCHIVE, DISK_OFFSET, PHYSICAL_SIZE, ROOT, compare_source, decoder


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
    for root in (0x4000, 0x463F):
        # Символьный входной IX не является разрешённой базой индексного обращения.
        incoming = 'entry_IX'
        initial_words = () if root == 0x4000 else (('return', 0x3FFF),)
        pending = deque([(root, 0x6000, initial_words, incoming)])
        seen, exits, dos_calls, irq_restores = set(), set(), set(), set()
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
                value = ('return', 0x2A53) if pc == 0x5002 else ('ix', ix) if op == 'PUSHIX' else ('data', None)
                enqueue(next_pc, words + (value,))
            elif op.startswith('POP'):
                assert words
                if op == 'POPIX':
                    assert words[-1][0] == 'ix'
                    ix = words[-1][1]
                enqueue(next_pc, words[:-1], index=ix)
            elif match := re.fullmatch(r'CALL([A-Z]+,)?#([0-9A-F]+)', op):
                target = int(match[2], 16)
                if target == 0x3D13:
                    # DOS может изменить IX, последующий игровой код обязан установить новую базу.
                    dos_calls.add(pc)
                    enqueue(next_pc, index='DOS_unknown_IX')
                elif target == 0x4AD5:
                    assert pc in (0x4AAD, 0x4AD1)
                    start = 0x4C68 if pc == 0x4AAD else 0x4C69
                    assert ix == start
                    domains[0x4AD7].update(range(start, start+32, 2))
                    enqueue(next_pc, index=start+32)
                else:
                    enqueue(target, words + (('return', next_pc),))
                if match[1]:
                    enqueue(next_pc)
            elif op.startswith('RET'):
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

    # Проверка полноты всех 127 мест и физических адресов, включая оба байта SourceRows.
    assert set(domains) == indexed
    assert profiles[1]['IRQ_original_IX_restored_on_return']
    targets = {0x4A51, 0x4A52, 0x4A56}
    accesses = []
    for pc in sorted(indexed):
        match = re.search(r'\(IX\+#([0-9A-F]+)\)', operations[pc])
        offset = int(match[1], 16)
        assert offset <= 0x52
        addresses = sorted(base + offset for base in domains[pc])
        assert not targets.intersection(addresses)
        accesses.append(dict(address=pc, operation=operations[pc], bases=sorted(domains[pc]), data_addresses=addresses))
    assert domains[0x4AD7] == set(range(0x4C68, 0x4C88))
    return dict(passed=True, method='interprocedural_IX_domains_with_typed_call_and_saved_IX_stack',
        original_engine_sha256=sha256(raw).hexdigest(), dos_bridge_ROM_sha256=sha256(rom).hexdigest(),
        original_instruction_count=1325, indexed_sites=127, profiles=profiles, accesses=accesses,
        timer_loop_original_instructions=len(timer), timer_loop_count=16,
        scene_unknown_addresses=sorted(targets), all_indexed_sites_excluded_from_scene_unknowns=True,
        external_DOS_IX_conservatively_unknown=True, external_DOS_balanced_return_required=True,
        original_dispatch_and_control_flow_required=True, asynchronous_IRQ_not_interleaved=True,
        IRQ_incoming_IX_restore_checked=True, nested_IRQ_excluded=True,
        arbitrary_direct_function_entries_excluded=True, ROM_internal_memory_accesses_exhausted=False,
        global_scene_unknown_fields_unusedness_proved=False, CPU_execution=False,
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
