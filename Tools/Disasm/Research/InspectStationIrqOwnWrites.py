"""Собственные записи станционного IRQ и общая RAM, без подмены анализа детей.

Документация: ../../../Docs/StationInterrupt.md#собственные-записи-irq-при-прерванном-lang
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectZ80 import decoder
from InspectRenderHeaderAbsoluteAccesses import absolute_operand


ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    flow_data = (reports / 'ControlFlow.json').read_bytes()
    functions_data = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_data)
    station = next(group['instructions'] for group in json.loads(flow_data) if group['name'] == 'Station')
    fn = next(fn for fn in functions if fn['region'] == 'Station' and fn['name'] == 'Interrupt')
    code = {row['address']: row for row in station if fn['offset'] <= row['offset'] < fn['end_offset']}
    assert fn['address'] == 0x9AEA and len(code) == 142
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    memory = bytearray(65536)
    for row in station:
        raw = bytes.fromhex(row['hex'])
        first = entries[row['slot']]['offset'] + row['offset']
        assert disk[first:first + len(raw)] == raw
        memory[row['address']:row['address'] + len(raw)] = raw
    disassembler = decoder(memory)
    for pc, row in code.items():
        raw = bytes.fromhex(row['hex'])
        decoded = disassembler.disassemble(pc, pc + len(raw), 'h')
        assert len(decoded) == 1 and decoded[0].bytes == raw and decoded[0].operation == row['operation']
    selectors = []
    pc = 0x6396
    while True:
        row = next(row for row in station if row['address'] == pc)
        raw = bytes.fromhex(row['hex'])
        decoded = disassembler.disassemble(pc, pc + len(raw), 'h')
        assert len(decoded) == 1 and decoded[0].bytes == raw and decoded[0].operation == row['operation']
        selectors.append(row['operation'])
        pc += len(raw)
        if row['operation'] == 'RET':
            break
    assert selectors == ['PUSH BC', 'LD C,A', 'LD A,(#6306)', 'AND #F8', 'OR C', 'POP BC',
                          'PUSH BC', 'LD (#6306),A', 'LD BC,#7FFD', 'OUT (C),A', 'POP BC', 'RET']
    # Проверка непосредственного входного контекста музыкального вызова, не поведения его тела.
    assert [code[pc]['operation'] for pc in (0x9B75, 0x9B77, 0x9B7A)] == [
        'LD A,#13', 'CALL #6396', 'CALL #DB05']
    assert [code[pc]['operation'] for pc in (0x9B61, 0x9B63, 0x9B66)] == [
        'CP #00', 'LD (#9B62),A', 'JR Z,#9B75']
    assert [code[pc]['operation'] for pc in (0x9B68, 0x9B6B, 0x9B6D, 0x9B6F, 0x9B71, 0x9B73)] == [
        'LD BC,#FFFD', 'LD A,#07', 'OUT (C),A', 'LD B,#BF', 'LD A,#00', 'OUT (C),A']
    pending = [(0x9AEA, None)]
    visited, exits = set(), set()
    stores, stack_writes, calls = {}, {}, {}
    while pending:
        pc, sp = pending.pop()
        if (pc, sp) in visited:
            continue
        visited.add((pc, sp))
        row = code[pc]
        op = row['operation']
        assert op.split(' ', 1)[0] not in ('RST', 'RET', 'LDI', 'LDIR', 'LDD', 'LDDR', 'INI', 'INIR', 'IND', 'INDR', 'RLD', 'RRD')
        assert not re.match(r'(?:INC|DEC|RLC|RRC|RL|RR|SLA|SRA|SLL|SRL|SET|RES) .*\(', op)
        assert not op.startswith('EX (SP)')
        if op.startswith('LD ('):
            operand = absolute_operand(bytes.fromhex(row['hex']))
            assert operand is not None and operand[0] == 'write'
            _, address, width = operand
            assert address + width <= 0xC000
            stores[pc] = dict(PC=pc, address=address, width=width, operation=op)
        if op == 'LD SP,#9C43':
            assert pc == 0x9AEF and sp is None
            sp = 0x9C43
        elif op == 'LD SP,#0000':
            assert pc == 0x9C0C and sp == 0x9C43
            sp = None
        elif op.startswith('LD SP,'):
            raise AssertionError(('Неучтённый выбор SP', hex(pc), op))
        elif op.startswith('PUSH '):
            assert sp is not None
            assert 0x4000 <= sp - 2 < sp <= 0xC000
            stack_writes[pc] = dict(PC=pc, first=sp - 2, last=sp - 1, kind='own_PUSH')
            sp -= 2
        elif op.startswith('POP '):
            assert sp is not None and 0x9C2D <= sp < 0x9C43
            sp += 2
        elif op.startswith('CALL '):
            match = re.fullmatch(r'CALL #([0-9A-F]{4})', op)
            assert match and sp in (0x9C2D, 0x9C2F)
            target = int(match[1], 16)
            calls[pc] = dict(PC=pc, target=target, SP_before_CALL=sp,
                             return_word_first=sp - 2, return_word_last=sp - 1,
                             child_same_SP_after_return_required=True)
            stack_writes[pc] = dict(PC=pc, first=sp - 2, last=sp - 1, kind='own_CALL_return_word')
            if target in (0x6396, 0x639F):
                stack_writes[pc, 'selector'] = dict(PC=pc, first=sp - 4, last=sp - 3,
                                                   kind='selector_temporary_BC')
        if pc == 0x9C10:
            assert op == 'JP #0000' and sp is None
            exits.add((pc, sp))
            continue
        branch = re.fullmatch(r'(?:JP|JR) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', op)
        if branch:
            target = int(branch[2], 16)
            assert target in code
            pending.append((target, sp))
            if branch[1] is None:
                continue
        else:
            assert not op.startswith(('JP ', 'JR ', 'DJNZ '))
        following = pc + len(bytes.fromhex(row['hex']))
        assert following in code
        pending.append((following, sp))
    assert {pc for pc, sp in visited} == set(code) and exits == {(0x9C10, None)}
    assert len(calls) == 9 and len([row for row in stack_writes.values() if row['kind'] == 'own_PUSH']) == 11
    fixed_bytes = {address for row in stores.values() for address in range(row['address'], row['address'] + row['width'])}
    assert len(fixed_bytes) == 30 and max(fixed_bytes) == 0xA115
    stack_rows = sorted(stack_writes.values(), key=lambda row: (row['PC'], row['kind']))
    assert min(row['first'] for row in stack_rows) == 0x9C29 and max(row['last'] for row in stack_rows) == 0x9C42
    children = [row for row in calls.values() if row['target'] not in (0x6396, 0x639F)]
    assert calls[0x9B7A]['SP_before_CALL'] == 0x9C2D
    # Расчёт AF селектора при тени #10, OR #13 даёт A=#13 и все флаги нулевые.
    music_a = (0x10 & 0xF8) | 0x13
    assert music_a == 0x13 and music_a.bit_count() % 2 == 1
    report = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_data).hexdigest(),
                  functions_sha256=sha256(functions_data).hexdigest(),
                  instruction_decoder_sha256=sha256((ROOT / 'Tools/Disasm/InspectZ80.py').read_bytes()).hexdigest(),
                  memory_operand_decoder_sha256=sha256((ROOT / 'Tools/Disasm/Research/InspectRenderHeaderAbsoluteAccesses.py').read_bytes()).hexdigest(),
                  source_sha256={path: sha256((ROOT / path).read_bytes()).hexdigest() for path in
                      (fn['path'], 'Source/Station/SelectRamBank.asm', 'Source/Station/SelectMemoryPage.asm')},
                  own_instructions_redecoded=len(code), selector_instructions_redecoded=len(selectors),
                  abstract_states=len(visited), both_conditional_edges_followed=True,
                  own_fixed_store_sites=[stores[pc] for pc in sorted(stores)],
                  own_fixed_byte_addresses=sorted(fixed_bytes), stack_write_sites=stack_rows,
                  selector_fixed_store=dict(address=0x6306, width=1, physical_bank=5, bank_offset=0x2306),
                  calls=[calls[pc] for pc in sorted(calls)],
                  music_call_entry_context=dict(
                      call_PC=0x9B7A, entry_PC=0xDB05, return_PC=0x9B7D,
                      shadow_before_selector_required=0x10, selected_page=0x13,
                      AF=0x1300, SP=0x9C2B,
                      BC='unchanged_by_selector_or_BFFD_after_mixer_restore_branch',
                      other_general_registers='inherited_from_input_pointer_children',
                      IY='inherited_from_interrupted_context_if_children_preserve_it',
                      private_stack_and_saved_context_valid_required=True,
                      whole_music_frame_independent_of_input_registers_proved=False),
                  child_write_and_transient_page_domains_not_proved=children,
                  own_kernel_and_selector_stores_cannot_touch_physical_LANG_bank6=True,
                  common_physical_banks_2_and_5_may_be_written=True,
                  standard_128K_common_banks_5_and_2_mapping_required=True,
                  hardware_PUSH_PC_in_common_RAM_required=True,
                  interrupted_stack_and_CPU_frames_valid_and_disjoint_required=True,
                  all_children_return_same_SP_and_preserve_remaining_saved_context_required=True,
                  nested_IRQ_NMI_and_external_opcode_mutation_excluded=True,
                  matching_entry_shadow_not_needed_for_own_common_store_exclusion=True,
                  full_ISR_LANG_preservation_proved=False,
                  CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'StationIrqOwnWritesInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Собственный IRQ: инструкций', len(code), 'фиксированных байтов', len(fixed_bytes),
          'детей вне доказательства', len(children))
    return report


if __name__ == '__main__':
    inspect()
