"""Статическое исключение верхних битов ModeBits из двух расчётов обеих фаз.

Документация: ../../../Docs/ActionRenderHeaderPhysicalData.md#зависимость-расчётов-только-от-бита-0
"""
from collections import deque
from hashlib import sha256
import json
from pathlib import Path
import re
from CheckIntro import ROOT
from InspectZ80 import decoder


def procedure(code, start, end):
    pending = deque([(start, None, None, None)])
    seen = set()
    reads, writes, bit_tests = {}, {}, set()
    # Остальные допустимые команды изменяют только A, F либо младший L.
    harmless = {'ADD A,#40', 'ADD A,B', 'ADD A,C', 'ADD A,D', 'ADD A,E', 'ADD A,IXH',
        'AND #3F', 'AND A', 'DEC A', 'NEG', 'SRA A', 'SUB E', 'SUB IXH', 'SUB L', 'XOR A'}
    while pending:
        pc, high, low, iy = pending.popleft()
        state = pc, high, low, iy
        if state in seen:
            continue
        seen.add(state)
        assert start <= pc < end
        row = code[pc]
        op = row['operation']
        next_pc = pc + len(bytes.fromhex(row['hex']))
        if op == 'LD HL,#9B8D':
            high, low = 0x9B, 0x8D
        elif re.fullmatch(r'LD H,#[0-9A-F]{2}', op):
            high = int(op[-2:], 16)
        elif op == 'LD IY,#9B8D':
            iy = 0x9B8D
        elif op in ('BIT 0,(HL)', 'BIT 0,(IY+#00)'):
            assert (high, low) == (0x9B, 0x8D) if '(HL)' in op else iy == 0x9B8D
            bit_tests.add(pc)
        elif re.fullmatch(r'LD [ABCE],\(HL\)', op):
            assert high in (0x98, 0x99), (hex(pc), op, high)
            reads.setdefault(pc, set()).add((high << 8, (high+1) << 8))
        elif re.fullmatch(r'LD A,\(#[0-9A-F]{4}\)', op):
            address = int(op[7:11], 16)
            assert address != 0x9B8D
            reads.setdefault(pc, set()).add((address, address+1))
        elif re.fullmatch(r'LD \(#[0-9A-F]{4}\),A', op):
            address = int(op[5:9], 16)
            assert address != 0x9B8D
            writes[pc] = address
        elif re.fullmatch(r'LD (?:[ABCDE]|L|IXH|IXL|IYH|IYL),(?:[ABCDEHL]|IXH|IXL|IYH|IYL|#[0-9A-F]{2})', op):
            destination = op[3:op.index(',')]
            if destination == 'L':
                low = None
            if destination in ('IYH', 'IYL'):
                iy = None
        elif op == 'SRA L':
            low = None
        elif op in harmless or op == 'RET' or op.startswith(('JP ', 'JR ')):
            pass
        else:
            raise AssertionError(('unclassified_instruction', hex(pc), op))
        # Обход рассматривает обе стороны условий, значения фаз и коэффициентов не ограничиваются.
        branch = re.fullmatch(r'(?:JP|JR) (?:(?:NZ|Z|P|PO),)?#([0-9A-F]{4})', op)
        if branch:
            target = int(branch[1], 16)
            assert start <= target < end
            pending.append((target, high, low, iy))
            if ',' in op:
                pending.append((next_pc, high, low, iy))
        elif op != 'RET':
            pending.append((next_pc, high, low, iy))
    assert {pc for pc, _, _, _ in seen} == {pc for pc in code if start <= pc < end}
    return dict(entry=start, end_exclusive=end, abstract_states=len(seen),
        byte_length=end-start, instruction_positions=len({pc for pc, _, _, _ in seen}),
        bit0_tests=sorted(bit_tests), other_read_domains={pc: sorted(domains) for pc, domains in reads.items()},
        absolute_write_targets=writes, calls_or_external_jumps=False,
        indirect_writes_or_stack_modification=False, all_control_flow_branches_included=True)


def inspect():
    folder = ROOT/'Tools/Disasm/Reports'
    flow_bytes = (folder/'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    results = []
    checked = 0
    rejected_controls = 0
    for phase in ('Action', 'ThreeD'):
        group = next(g for g in flow if g['name'] == phase)
        code = {r['address']: r for r in group['instructions'] if 0xC99B <= r['address'] < 0xCEE3}
        memory = bytearray(65536)
        # Сверка исходных байтов и повторное декодирование без использования текста реестра.
        for pc, row in code.items():
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)] == raw
            memory[pc:pc+len(raw)] = raw
        decoded = decoder(memory).disassemble(0xC99B, 0xCEE3, 'h')
        assert len(decoded) == len(code)
        for item in decoded:
            row = code[item.address]
            assert item.bytes == bytes.fromhex(row['hex'])
            assert re.sub(r'\s', '', item.operation) == re.sub(r'\s', '', row['operation'])
            checked += 1
        parts = [procedure(code, 0xC99B, 0xCB23), procedure(code, 0xCB23, 0xCEE3)]
        assert [len(p['bit0_tests']) for p in parts] == [1, 8]
        # Отрицательные контроли должны отвергать иной бит и возможность читать весь ModeBits через страницу 9B.
        for pc, operation in ((0xC99E, 'BIT 1,(HL)'), (0xC9A8, 'LD H,#9B')):
            altered = dict(code)
            altered[pc] = dict(code[pc], operation=operation)
            try:
                procedure(altered, 0xC99B, 0xCB23)
            except AssertionError:
                rejected_controls += 1
            else:
                raise AssertionError(('negative_control_accepted', phase, pc))
        # Внутренние записи производителя меняют только числовые immediates LD, не opcode или адреса.
        modified = []
        for part in parts:
            for address in part['absolute_write_targets'].values():
                if not 0xC99B <= address < 0xCEE3:
                    continue
                owner = next((r for pc, r in code.items() if pc+1 == address), None)
                assert owner is not None and re.fullmatch(r'LD [ABCD],#[0-9A-F]{2}', owner['operation'])
                modified.append(address)
        results.append(dict(region=phase, procedures=parts,
            internal_numeric_immediates=sorted(set(modified)),
            upper_mode_bits_not_used_for_branch_address_or_numeric_operands=True))
    return dict(passed=True, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        byte_decoder_wrapper_source_sha256=sha256((ROOT/'Tools/Disasm/InspectZ80.py').read_bytes()).hexdigest(),
        decoder_is_not_second_independent_implementation=True,
        original_instructions_checked=checked, profiles=results, bit0_tests=18,
        rejected_negative_controls=rejected_controls,
        numerical_inputs_not_restricted=True, other_ModeBits_consumers_exhausted=False,
        assumptions=['original opcodes and control flow, only verified numeric immediate patches',
            'paired entry states differ only in ModeBits upper bits, bit 0 and CPU state equal',
            'same paging and other memory, RET frame does not overlap ModeBits, no IRQ NMI or external writers',
            'BIT 0 flags use tested bit and effective address, undocumented CPU variants not investigated'],
        CPU_executed=False, assembly_executed=False, native_execution=False,
        upper_mode_bits_globally_unused_proved=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/RenderModeBitDependencyInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(passed=result['passed'], instructions=result['original_instructions_checked'], bit0_tests=18)))
