"""Стек двух подготовителей слоёв START, включая настоящие дочерние вызовы.

Документация: ../../../Docs/BankArchiveTileLayers.md#стек-подготовителей-прежнего-выбора
"""
from collections import deque
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckArchiveEngineSource import ARCHIVE, ROOT, compare_source, decoder
from CheckArchiveStartSource import layer_macro


def walk(root, operations, following):
    # None обозначает сохранённые данные, числовое слово обозначает возврат CALL.
    pending = deque([(root, ())])
    seen, stores, offsets, returns, positions = set(), set(), set(), set(), set()
    while pending:
        pc, words = pending.popleft()
        if (pc, words) in seen:
            continue
        seen.add((pc, words))
        assert len(seen) < 20000 and len(words) < 32, 'Неограниченный стековый обход'
        assert pc in operations, (hex(pc), words)
        positions.add(pc)
        op, next_pc = operations[pc], following[pc]

        def enqueue(target, stack=words):
            pending.append((target, stack))

        def push(value):
            stack = words + (value,)
            offsets.update((-2 * len(stack), 1 - 2 * len(stack)))
            stores.add(pc)
            return stack

        if op.startswith('PUSH'):
            enqueue(next_pc, push(None))
        elif op.startswith('POP'):
            assert words and words[-1] is None, (hex(pc), 'POP снимает возврат', words)
            enqueue(next_pc, words[:-1])
        elif match := re.fullmatch(r'CALL([A-Z]+,)?#([0-9A-F]+)', op):
            enqueue(int(match[2], 16), push(next_pc))
            if match[1]:
                enqueue(next_pc)
        elif op.startswith('RET'):
            if words:
                assert isinstance(words[-1], int), (hex(pc), 'RET читает данные', words)
                enqueue(words[-1], words[:-1])
            else:
                returns.add(pc)
            if op != 'RET':
                enqueue(next_pc)
        elif match := re.fullmatch(r'(JP|JR)([A-Z]+,)?#([0-9A-F]+)', op):
            enqueue(int(match[3], 16))
            if match[2]:
                enqueue(next_pc)
        elif match := re.fullmatch(r'DJNZ#([0-9A-F]+)', op):
            enqueue(int(match[1], 16))
            enqueue(next_pc)
        else:
            # Исключение подмены SP, обмена слов стека, косвенного управления и изменения сохраняемых регистров.
            assert not any(token in op for token in ('SP', 'IY', 'EXX', 'HALT', 'RST', 'JP(', 'RETI', 'RETN'))
            assert not re.fullmatch(r'(DI|EI|IM#.*|LDI,.*|LD[A-Z]+,I|IN[A-Z]?,.*|IN\(.*|OUT.*)', op), op
            enqueue(next_pc)
    assert returns and offsets
    return dict(root=root, states=len(seen), instruction_positions=len(positions),
                positions=sorted(positions), stack_writer_positions=sorted(stores),
                written_offsets_from_entry_SP=sorted(offsets), return_positions=sorted(returns),
                all_external_RET_paths_balanced=True)


def inspect():
    raw = (ARCHIVE / '47_START.C.sectors.bin').read_bytes()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    assert raw == disk[0x8C200:0x94300]
    instructions = []
    counts = compare_source(raw, ROOT / 'Source/Files/47_START.inc', 0x6000,
                            macros=layer_macro(), instructions_out=instructions)
    assert counts == (12077, 1144)
    memory = [0] * 65536
    memory[0x6000:0x6000 + len(raw)] = raw
    disassembler = decoder(memory)
    operations = dict(instructions)
    following = {}
    for pc, _ in instructions:
        decoded, *_ = disassembler.disassemble(pc, pc + 1, 'h')
        following[pc] = pc + len(decoded.bytes)
    profiles = [walk(root, operations, following) for root in (0xC026, 0xC004)]
    for row in profiles:
        assert row['written_offsets_from_entry_SP'] == list(range(-16, 0))
    # Отрицательный контроль не должен принимать недостающие два байта рабочего стека.
    assert all(not set(row['written_offsets_from_entry_SP']).issubset(range(-14, 0)) for row in profiles)
    # Подмена первой команды реальным POP обязана обнаружить снятие чужой рамки.
    controls = 0
    for row in profiles:
        broken = dict(operations)
        broken[row['root']] = 'POPBC'
        try:
            walk(row['root'], broken, following)
        except AssertionError:
            controls += 1
        else:
            raise AssertionError('Пропущен несогласованный POP на входе')
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], start_physical_sha256=sha256(raw).hexdigest(),
        sources_sha256={path: sha256((ROOT / path).read_bytes()).hexdigest() for path in (
            'Source/ArchiveStart/PrepareLeftLayerUpdate.asm',
            'Source/ArchiveStart/PrepareRightLayerUpdate.asm',
            'Source/ArchiveStart/RedrawLayerSelection.asm')},
        helper_sha256={name: sha256((ROOT / 'Tools/Disasm' / name).read_bytes()).hexdigest()
                       for name in ('CheckArchiveEngineSource.py', 'CheckArchiveStartSource.py')},
        profiles=profiles, rejected_POP_mutations=controls, rejected_14_byte_boundaries=2,
        fixed_preserved_registers=["HL'", "DE'", "BC'", 'IY', 'I', 'IM', 'IFF'],
        requires_original_control_flow_and_nonstack_operands=True,
        requires_data_destinations_do_not_overlap_active_stack=True,
        requires_original_or_documented_NOP_CPL_AND_OR_tile_patches=True,
        asynchronous_interrupts_and_external_stack_origins_proved=False,
        all_conditional_edges_explored=True, CPU_execution=False, assembly_executed=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/ArchiveLayerPreparationStackInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: result[key] for key in ('passed', 'rejected_POP_mutations')}, ensure_ascii=False))
