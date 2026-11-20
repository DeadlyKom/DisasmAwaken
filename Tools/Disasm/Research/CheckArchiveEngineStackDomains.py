"""Условные области CPU-стека ENGINE без сборки и исполнения CPU.

Документация ../../../Docs/ArchiveEngineStartup.md#статические-области-стека
"""
from collections import deque
from hashlib import sha256
import json
import re

from CheckArchiveEngineSource import ARCHIVE, DISK_OFFSET, PHYSICAL_SIZE, ROOT, compare_source, decoder


def inspect():
    raw = (ARCHIVE / '46_ENGINE.C.sectors.bin').read_bytes()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert raw == disk[DISK_OFFSET:DISK_OFFSET + PHYSICAL_SIZE]
    instructions = []
    assert compare_source(raw, instructions_out=instructions) == (1325, 653)
    flat = [0] * 65536
    flat[0x4000:0x5100] = raw
    disassembler = decoder(flat)
    operations = dict(instructions)
    following = {}
    for pc, operation in instructions:
        decoded, *_ = disassembler.disassemble(pc, pc + 1, 'h')
        following[pc] = pc + len(decoded.bytes)
    rom = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    assert rom[0x3D2F:0x3D31] == bytes.fromhex('00C9')
    assert rom[0x2A53:0x2A56] == bytes.fromhex('ED79C9')
    operations.update({0x3D2F: 'NOP', 0x3D30: 'RET', 0x2A53: 'OUT(C),A', 0x2A55: 'RET'})
    following.update({0x3D2F: 0x3D30, 0x3D30: 0x3D31, 0x2A53: 0x2A55, 0x2A55: 0x2A56})
    watched = {0x4A51, 0x4A52, 0x4A56}
    profiles = []
    for root in (0x4000, 0x463F):
        # Слова хранятся от дна к вершине, None обозначает сохранённые данные.
        initial = (root, 0x6000, () if root == 0x4000 else (0x3FFF,))
        pending = deque([initial])
        seen = set()
        accesses = set()
        writers = set()
        external_calls = set()
        exits = set()
        local_bottom = 0x463F
        local_stack_seen = False

        def touch(top, words, write):
            address = top - 2 * len(words)
            assert 0 <= address <= 0xFFFE
            accesses.update((address, address + 1))
            if write:
                writers.add(pc)

        while pending:
            pc, top, words = pending.popleft()
            state = (pc, top, words)
            if state in seen:
                continue
            seen.add(state)
            assert len(seen) < 200000, 'Не ограничено множество стековых состояний'
            assert len(words) < 128, 'Не ограничена глубина стека'
            if pc in (0x3FFF, 0x5C26):
                exits.add(pc)
                continue
            assert pc in operations, (hex(pc), words)
            operation = operations[pc]
            next_pc = following[pc]

            def enqueue(target, stack=words, base=top):
                pending.append((target, base, stack))

            if top == 0x463F:
                local_stack_seen = True
                local_bottom = min(local_bottom, top - 2 * len(words))
            if pc == 0x4000:
                assert operation == 'LDSP,#6000'
                enqueue(next_pc, (), 0x6000)
            elif pc == 0x4644:
                assert operation == 'LDSP,#463F'
                enqueue(next_pc, (), 0x463F)
            elif pc == 0x4668:
                # Возвращается исходная рамка IRQ, только для отдельного корня IRQ.
                assert root == 0x463F and not words and operation == 'LDSP,#0'
                enqueue(next_pc, (0x3FFF,), 0x6000)
            elif operation.startswith('PUSH'):
                value = 0x2A53 if pc == 0x5002 else None
                stack = words + (value,)
                touch(top, stack, True)
                enqueue(next_pc, stack)
            elif operation.startswith('POP'):
                assert words
                touch(top, words, False)
                enqueue(next_pc, words[:-1])
            elif match := re.fullmatch(r'CALL([A-Z]+,)?#([0-9A-F]+)', operation):
                target = int(match[2], 16)
                stack = words + (next_pc,)
                touch(top, stack, True)
                if target == 0x3D13:
                    # Только собственный CALL и согласованный возврат, внутренности DOS не обходятся.
                    external_calls.add(pc)
                    enqueue(next_pc)
                else:
                    enqueue(target, stack)
                if match[1]:
                    enqueue(next_pc)
            elif operation.startswith('RET'):
                assert words and isinstance(words[-1], int), (hex(pc), words)
                touch(top, words, False)
                enqueue(words[-1], words[:-1])
                if operation != 'RET':
                    enqueue(next_pc)
            elif pc == 0x4FB5:
                assert operation == 'JP#0'
                for target in (0x4FB8, 0x4FCF, 0x4FE5):
                    enqueue(target)
            elif match := re.fullmatch(r'(JP|JR)([A-Z]+,)?#([0-9A-F]+)', operation):
                enqueue(int(match[3], 16))
                if match[2]:
                    enqueue(next_pc)
            elif match := re.fullmatch(r'DJNZ#([0-9A-F]+)', operation):
                enqueue(int(match[1], 16))
                enqueue(next_pc)
            elif operation == 'HALT':
                exits.add(pc)
            else:
                assert 'SP' not in operation or operation == 'LD(#4669),SP'
                enqueue(next_pc)
        assert accesses and not watched.intersection(accesses)
        # Положительный контроль обязан отвергать реальный адрес каждого стекового домена.
        control_address = 0x5FF0 if root == 0x4000 else 0x4621
        try:
            assert not {control_address}.intersection(accesses)
        except AssertionError:
            control_rejected = True
        else:
            raise AssertionError('Не обнаружено контрольное пересечение стека')
        profiles.append(dict(root=root, states=len(seen), stack_address_min=min(accesses),
            stack_address_max=max(accesses), distinct_stack_bytes=len(accesses),
            local_IRQ_stack_min=local_bottom if local_stack_seen else None,
            stack_writer_sites=sorted(writers), external_DOS_call_sites=sorted(external_calls),
            exits=sorted(exits), watched_intersections=sorted(watched.intersection(accesses)),
            positive_overlap_control=control_address, positive_overlap_control_rejected=control_rejected))
    result = dict(passed=True, original_engine_sha256=sha256(raw).hexdigest(),
        dos_bridge_ROM_sha256=sha256(rom).hexdigest(), profiles=profiles,
        watched_addresses=sorted(watched), both_conditional_edges_explored=True,
        stack_data_words_distinguished_from_return_addresses=True,
        requires_original_control_flow_and_valid_stack=True,
        requires_configured_dispatch_and_original_DOS_bridge=True,
        external_DOS_requires_return_with_balanced_stack=True,
        external_DOS_internal_stack_accesses_exhausted=False,
        asynchronous_or_nested_interrupts_exhausted=False,
        self_modified_or_generated_control_flow_exhausted=False,
        CPU_execution=False, assembly_executed=False, global_unusedness_proved=False)
    path = ROOT / 'Tools/Disasm/Reports/ArchiveEngineStackDomainsInspection.json'
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return result


if __name__ == '__main__':
    print(json.dumps(inspect(), ensure_ascii=False, indent=2))
