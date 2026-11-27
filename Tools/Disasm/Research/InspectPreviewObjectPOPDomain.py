"""Пять POP исходной объектной записи при сохранённом ограничителе CE00.

Документация: ../../../Docs/PreviewRootSamples.md#pop-исходного-списка-объектов
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectZ80 import decoder
from skoolkit.simulator import Simulator
from skoolkit.simutils import H, L, PC, SP, get_registers

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'


def inspect():
    flow_bytes = (REPORTS / 'ControlFlow.json').read_bytes()
    functions_bytes = (REPORTS / 'Functions.json').read_bytes()
    code = next(region['instructions'] for region in json.loads(flow_bytes) if region['name'] == 'D3D')
    by_PC = {row['address']: row for row in code}
    functions = [row for row in json.loads(functions_bytes) if row['region'] == 'D3D']
    decoded_bytes = (REPORTS / 'PreviewProductReadDomainsInspection.json').read_bytes()
    decoded = json.loads(decoded_bytes)
    assert decoded['passed'] and decoded['instruction_operations_redecoded_from_original_bytes']
    assert decoded['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert decoded['functions_sha256'] == sha256(functions_bytes).hexdigest()
    assert decoded['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewProductReadDomains.py').read_bytes()).hexdigest()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256'] == decoded['original_disk_sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 6)
    data = disk[entry['offset']:entry['offset'] + entry['length']]
    assert data[0xE00:0xE02] == bytes.fromhex('8080')

    def body(name):
        owner = next(row for row in functions if row['name'] == name)
        return [row for row in code if owner['offset'] <= row['offset'] < owner['end_offset']]

    build = body('BuildPreviewQueue')
    transform = body('TransformPreviewCoords')
    multiply = body('MultiplyPreviewCoordinate')
    bounds = body('CheckPreviewBounds')
    insert = body('InsertPreviewQueue')
    assert by_PC[0xEC9D]['operation'] == 'LD BC,#0040'
    assert by_PC[0xECA0]['operation'] == 'LD HL,#CDC0'
    expected = {0xECAE: 'EXX', 0xECAF: 'ADD HL,BC', 0xECB0: 'LD SP,HL',
                0xECB1: 'LD A,#80', 0xECB3: 'EXX', 0xECB4: 'POP HL',
                0xECB5: 'CP H', 0xECB6: 'JR Z,#ECA9', 0xECA9: 'LD A,L',
                0xECAA: 'AND A', 0xECAB: 'JP M,#EEEE'}
    assert all(by_PC[pc]['operation'] == operation for pc, operation in expected.items())
    assert [row['address'] for row in build if row['operation'] == 'EXX'] == [0xECAE, 0xECB3]
    assert not any(row['operation'] == 'EXX' for row in bounds + insert)
    assert not any(row['operation'].startswith(('CALL ', 'RST '))
                   for row in build + transform + multiply + bounds + insert)
    # Каждый переходной вызов возвращает сохранённые HL и BC курсора в альтернативный набор.
    assert multiply[0]['address'] == 0xEB10 and multiply[0]['operation'] == 'LD (#EB7C),DE'
    assert multiply[1]['operation'] == 'EXX'
    assert sum(row['operation'] == 'EXX' for row in multiply) == 1
    sequences, protected = [], set()
    for index, row in enumerate(transform):
        if row['operation'] != 'JP #EB10':
            continue
        sequence = transform[index - 2:index + 1]
        following = row['address'] + len(bytes.fromhex(row['hex']))
        assert [item['operation'] for item in sequence] == ['EXX', f'LD DE,#{following:04X}', 'JP #EB10']
        for before, after in zip(sequence, sequence[1:]):
            assert before['address'] + len(bytes.fromhex(before['hex'])) == after['address']
        protected.update(range(sequence[0]['address'] + 1, following))
        sequences.append(dict(EXX_PC=sequence[0]['address'], JP_PC=row['address'], continuation=following))
    assert len(sequences) == 9
    assert {row['address'] for row in transform if row['operation'] == 'EXX'} == {row['EXX_PC'] for row in sequences}
    for row in code:
        if re.match(r'(?:CALL|JP|JR|DJNZ) ', row['operation']):
            target = re.search(r'#([0-9A-F]{4})$', row['operation'])
            assert not target or int(target[1], 16) not in protected
    # Проверка порядка чтения пяти слов, между POP нет переназначения SP.
    POPs = [0xECB4, 0xECC9, 0xECDB, 0xECED, 0xECF6]
    interval = [row for row in build if 0xECB4 <= row['address'] <= 0xECF6]
    assert [row['address'] for row in interval if row['operation'].startswith('POP ')] == POPs
    assert all('SP' not in row['operation'] for row in interval)
    domains = {pc: [0xCDC0 + 2 * index, 0xCDC1 + 2 * index] for index, pc in enumerate(POPs)}
    domains[0xECB4] += [0xCE00, 0xCE01]
    watched = set(range(0xC500, 0xC600))
    assert not watched.intersection(address for addresses in domains.values() for address in addresses)
    # Исполнение только исходного выхода по маркеру, восстановление внешнего стека по EEEE не выполняется.
    memory = bytearray(65536)
    memory[0xC000:0xC000 + len(data)] = data
    disassembler = decoder(memory)
    cpu = Simulator(memory)
    cpu.registers[:] = get_registers(dict(PC=0xECB0, SP=0x7FFE, HL=0xCE00, BC=0x0040), None, False)
    steps, marker_read = 0, None
    while cpu.registers[PC] != 0xEEEE:
        assert steps < 10
        row = by_PC[cpu.registers[PC]]
        instruction = disassembler.disassemble(row['address'], row['address'] + len(bytes.fromhex(row['hex'])), 'h')
        assert len(instruction) == 1 and instruction[0].operation == row['operation']
        if cpu.registers[PC] == 0xECB4:
            assert cpu.registers[SP] == 0xCE00
            marker_read = [memory[0xCE00], memory[0xCE01]]
        cpu.run()
        steps += 1
    assert steps == 9 and marker_read == [0x80, 0x80]
    assert cpu.registers[SP] == 0xCE02 and cpu.registers[H] * 256 + cpu.registers[L] == 0x8080
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(), decoded_report_sha256=sha256(decoded_bytes).hexdigest(),
        decoder_wrapper_sha256=sha256((ROOT / 'Tools/Disasm/InspectZ80.py').read_bytes()).hexdigest(),
        simulator_sha256=sha256((ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/simulator.py').read_bytes()).hexdigest(),
        original_record_base=0xCDC0, record_step=64, original_terminator_address=0xCE00,
        original_terminator_word=0x8080, stack_read_PCs=POPs,
        read_addresses={f'{pc:04X}': addresses for pc, addresses in domains.items()},
        alternate_cursor_and_step_preserved_by_structural_checks=True,
        transition_multiply_sequences=sequences,
        marker_CPU_path_steps=steps, marker_CPU_stop_PC=0xEEEE,
        proper_build_entry_original_code_and_callee_contracts_required=True,
        terminator_preservation_and_separate_CPU_stack_required=True,
        arbitrary_entries_marker_mutation_IRQ_NMI_and_all_writers_not_excluded=True,
        CPU_execution=True, CPU_scope='nine-instruction original marker exit only',
        assembly_executed=False, native_execution=False)
    (REPORTS / 'PreviewObjectPOPDomainInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Пять POP объектов, первая запись и сохранённый маркер, путь выхода исполнен за девять инструкций.')
    return result


if __name__ == '__main__':
    inspect()
