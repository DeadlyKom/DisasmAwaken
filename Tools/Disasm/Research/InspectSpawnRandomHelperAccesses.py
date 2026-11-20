"""Данные и IX обычных помощников случайного создателя, без банкового эффекта.

Документация: ../../../Docs/ActionSpawnPhysicalRows.md#обычные-помощники-случайного-создателя
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckIntro import ROOT


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    allocations = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    streams = (2, 3, 4, 7, 9, 10, 12, 13)
    names = {'NextRandomWord' + str(index) for index in streams} | {
        'StepFoldedRandom', 'FindReusableRecord', 'ReadObjectHeaderWord', 'SelectMemoryPage'}
    bodies, instructions = {}, {}
    flow = next(group['instructions'] for group in json.loads(flow_bytes) if group['name'] == 'Action')
    for name in sorted(names):
        function = next(row for row in functions if row['region'] == 'Action' and row['name'] == name)
        body = [row for row in flow if function['offset'] <= row['offset'] < function['end_offset']]
        cursor = function['address']
        for row in body:
            raw = bytes.fromhex(row['hex'])
            assert row['address'] == cursor
            start = allocations[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            cursor += len(raw)
            assert 'IX' not in row['operation'], (name, row['operation'])
            instructions[row['address']] = row
        bodies[name] = body
    def ops(name):
        return [row['operation'] for row in bodies[name]]
    # Проверка рамки указателя общего генератора, вычисляемые числа не становятся адресами данных.
    core = ops('StepFoldedRandom')
    assert core[:6] == ['LD C,(HL)', 'INC HL', 'LD B,(HL)', 'INC HL', 'LD A,(HL)', 'PUSH HL']
    assert core[-10:] == ['POP HL', 'LD (HL),A', 'DEC HL', 'LD (HL),D', 'DEC HL', 'LD (HL),E',
                          'PUSH DE', 'EXX', 'POP HL', 'RET']
    assert [op for op in core if '(' in op] == ['LD C,(HL)', 'LD B,(HL)', 'LD A,(HL)',
                                               'LD (HL),A', 'LD (HL),D', 'LD (HL),E']
    assert core.count('PUSH HL') == 1 and core.count('POP HL') == 2
    assert all(not op.startswith(('CALL', 'JP', 'JR', 'DJNZ')) for op in core)
    random_domains = []
    for stream in streams:
        wrapper = ops('NextRandomWord' + str(stream))
        assert len(wrapper) == 3 and wrapper[0] == 'EXX'
        match = re.fullmatch(r'LD HL,#([0-9A-F]{4})', wrapper[1])
        assert match and wrapper[2] == 'JP #' + format(bodies['StepFoldedRandom'][0]['address'], '04X')
        base = int(match[1], 16)
        random_domains.append(dict(stream=stream, entry=bodies['NextRandomWord' + str(stream)][0]['address'],
                                   state_addresses=list(range(base, base + 3))))
    # Проверка исходного сканера, маркер исключает чтение/запись ReuseByte за концом пула.
    assert ops('FindReusableRecord') == [
        'LD IY,#A0C0', 'LD DE,#0040', 'ADD IY,DE', 'LD A,(IY+#01)', 'CP #80', 'JR NZ,#E9A8',
        'LD A,(IY+#00)', 'CP #80', 'RET Z', 'LD A,(IY+#18)', 'LD (IY+#18),#00',
        'INC A', 'JR Z,#E9A8', 'RET']
    pool_reads = {0xA100 + 64 * index + offset for index in range(26) for offset in (0, 1)}
    reuse = {0xA100 + 64 * index + 0x18 for index in range(25)}
    pool_reads |= reuse
    # Проверка полного читателя указателя и настоящего селектора страниц.
    assert ops('ReadObjectHeaderWord') == [
        'LD L,A', 'LD H,#9E', 'LD A,(HL)', 'INC L', 'LD H,(HL)', 'LD L,A',
        'LD A,#14', 'CALL #AB1B', 'LD A,(HL)', 'INC HL', 'LD H,(HL)', 'LD L,A',
        'LD A,#10', 'CALL #AB1B', 'RET']
    assert ops('SelectMemoryPage') == ['PUSH BC', 'LD BC,#7FFD', 'OUT (C),A', 'POP BC', 'RET']
    map_bytes = (reports / 'SourceMap.json').read_bytes()
    pointer_map = next(row for row in json.loads(map_bytes) if row['path'] == 'Source/Action/Data/ObjectPointers.asm')
    assert (pointer_map['slot'], pointer_map['origin'], pointer_map['length']) == (17, 0x9E00, 256)
    start = allocations[17]['offset'] + pointer_map['offset']
    pointers = disk[start:start + 256]
    # Все байтовые свёртки и обе штатные прибавки дают ровно шестнадцать смещений моделей.
    indices = sorted({((fold & 0x1C) | 0x40) + bias for fold in range(256) for bias in (0, 0x20)})
    parity_bytes = (reports / 'ActionSpawnAlternateModelParityVerification.json').read_bytes()
    parity = json.loads(parity_bytes)
    assert parity['passed'] and parity['ModelOffset_values'] == indices
    header_reads = []
    for index in indices:
        pointer = int.from_bytes(pointers[index:index + 2], 'little')
        assert 0xC000 <= pointer < 0xFFFF
        header_reads.append(dict(model_offset=index, fixed_pointer_bytes=[0x9E00 + index, 0x9E01 + index],
                                 bank=4, header_bytes=[pointer, pointer + 1]))
    parent_bytes = (reports / 'SpawnRandomOwnAccessDomainsInspection.json').read_bytes()
    parent = json.loads(parent_bytes)
    assert parent['passed'] and parent['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    gate = json.loads((reports / 'SpawnAlternateGateAccessDomainsInspection.json').read_bytes())
    ends = set(gate['original_template_low_end_addresses'])
    fixed_reads = pool_reads | {a for row in random_domains for a in row['state_addresses']}
    fixed_reads |= {a for row in header_reads for a in row['fixed_pointer_bytes']}
    fixed_writes = reuse | {a for row in random_domains for a in row['state_addresses']}
    assert not ends & (fixed_reads | fixed_writes)
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(functions_bytes).hexdigest(),
        source_map_sha256=sha256(map_bytes).hexdigest(), original_instructions_checked=len(instructions),
        helper_names=sorted(names), IX_preserved_by_all_own_and_transitive_helper_commands=True,
        random_state_domains=random_domains, pool_read_addresses=sorted(pool_reads),
        pool_write_addresses=sorted(reuse), model_header_reads=header_reads,
        pointer_table_sha256=sha256(pointers).hexdigest(), parity_report_sha256=sha256(parity_bytes).hexdigest(),
        parent_own_report_sha256=sha256(parent_bytes).hexdigest(),
        template_low_bytes_excluded_from_helper_nonstack_data_accesses=True,
        assumptions=['Исходные команды и таблица указателей сохранны, ModelBias равен 00 либо 20',
            'Маркер пула A740 содержит 8080 и не повреждается, записи имеют шаг 64',
            'Стековые слова не перекрывают таблицу и активные данные, IRQ/NMI и внешние писатели не вмешиваются',
            'Порт 7FFD не заблокирован, банк 4 содержит исходный OBJECT3D'],
        bank3_effect_included=False, finish_spawn_tail_included=False,
        global_low_byte_unusedness_proved=False, CPU_execution=False,
        assembly_executed=False, native_execution=False)
    (reports / 'SpawnRandomHelperAccessDomainsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, instructions=len(instructions), helpers=len(names), streams=len(streams), IX_preserved=True)))


if __name__ == '__main__':
    inspect()
