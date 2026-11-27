"""Чтения страницы проекций через HL, BC и DE, включая пары EXX.

Документация: ../../../Docs/PreviewRootSamples.md#координатные-чтения-через-hl
"""
from collections import deque
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectPreviewHLPageFlow import transfer_h
from InspectPreviewReadSites import read_kind
from InspectZ80 import decoder
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'
GROUPS = (('orientation_coordinates', 0xDFBC, 0xDFE8, 0xDFE7, 12),
          ('vertex_classifier', 0xDF46, 0xDFA6, None, 5),
          ('face_code_collector', 0xDDFD, 0xDE1C, None, 1),
          ('polygon_closing_vertex', 0xE185, 0xE19B, 0xE198, 5),
          ('polygon_next_vertex', 0xE1B2, 0xE1C9, 0xE1C6, 5))


def prove(code, modified):
    results = []
    for name, start, end, stop, expected_reads in GROUPS:
        body = {row['address']: row for row in code if start <= row['address'] < end}
        pending, visited, reads = deque([(start, None, None)]), set(), set()
        for row in body.values():
            if re.fullmatch(r'LD H,#C6|LD HL,#C601', row['operation']):
                protected_load = set(range(row['address'], row['address'] + len(bytes.fromhex(row['hex']))))
                for write in modified:
                    if write.get('target_slot') == 6:
                        changed = {0xC000 + write['target_offset'] + byte for byte in range(write['size'])}
                        assert not changed.intersection(protected_load)
        while pending:
            pc, high, alternate = pending.popleft()
            if (pc, high, alternate) in visited:
                continue
            visited.add((pc, high, alternate))
            assert len(visited) < 10000
            row = body[pc]
            operation = row['operation']
            following = pc + len(bytes.fromhex(row['hex']))
            if read_kind(operation) == 'indirect_data' and '(HL)' in operation:
                assert high == 0xC6, (name, pc, high, alternate)
                reads.add(pc)
            if pc == stop or operation == 'RET':
                continue
            branch = re.fullmatch(r'(JP|JR) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', operation)
            if branch:
                _, condition, target_hex = branch.groups()
                successors = [int(target_hex, 16)] + ([following] if condition else [])
            elif operation.startswith('DJNZ '):
                successors = [following, int(operation[-4:], 16)]
            else:
                assert not operation.startswith(('CALL ', 'RST ', 'RET ', 'JP ', 'JR '))
                if operation == 'EXX':
                    high, alternate = alternate, high
                else:
                    high = transfer_h(operation, high)
                successors = [following]
            for target in successors:
                assert target in body
                pending.append((target, high, alternate))
        assert len(reads) == expected_reads
        protected = set(range(start + 1, end))
        for row in code:
            if row['address'] not in body and re.match(r'(?:CALL|JP|JR|DJNZ) ', row['operation']):
                target = re.search(r'#([0-9A-F]{4})$', row['operation'])
                assert not target or int(target[1], 16) not in protected
        results.append(dict(name=name, start=start, end_exclusive=end, stop_PC=stop,
            visited_states=len(visited), read_PCs=sorted(reads), address_domain=[0xC600, 0xC6FF]))
    assert len({pc for result in results for pc in result['read_PCs']}) == 28
    return results


def prove_coordinate_pairs(code, modified):
    blocks = (
        ('clipped_polygon_BC', 0xDC1E, 0xDC31, 'BC'),
        ('inside_polygon_BC', 0xDD75, 0xDD88, 'BC'),
        ('inside_line_first_DE', 0xDDCF, 0xDDDD, 'DE'),
        ('inside_line_next_DE', 0xDDDD, 0xDDF3, 'DE'))
    results = []
    for name, start, end, pair in blocks:
        body = {row['address']: row for row in code if start <= row['address'] < end}
        pending, visited, reads = deque([(start, None)]), set(), set()
        while pending:
            pc, high = pending.popleft()
            if pc == end or (pc, high) in visited:
                continue
            visited.add((pc, high))
            row = body[pc]
            operation = row['operation']
            following = pc + len(bytes.fromhex(row['hex']))
            if operation == f'LD {pair[0]},#C6':
                high = 0xC6
            elif operation == f'LD A,({pair})':
                assert high == 0xC6
                reads.add(pc)
            else:
                # Проверка полного набора остальных операций, ни одна не меняет B либо D указателя.
                common = {'RRCA', "EX AF,AF'", 'INC HL', 'DEC A'}
                allowed = ({'LD C,(HL)', 'LD (DE),A', 'INC E', 'INC C'} if pair == 'BC'
                    else {'LD E,(HL)', 'LD (#C24D),A', 'LD (#C24E),A', 'INC E',
                          'PUSH BC', 'PUSH HL', 'LD HL,(#C24D)', 'LD (#C24B),HL'})
                assert operation in common | allowed or re.fullmatch(r'JP NZ,#[0-9A-F]{4}', operation)
            branch = re.fullmatch(r'JP NZ,#([0-9A-F]{4})', operation)
            successors = [following] + ([int(branch[1], 16)] if branch else [])
            for target in successors:
                assert target in body or target == end
                pending.append((target, high))
        assert len(reads) == 2
        # Проверка обходных прямых входов и зарегистрированных писателей всех байтов участка.
        for row in code:
            if row['address'] not in body and re.match(r'(?:CALL|JP|JR|DJNZ) ', row['operation']):
                target = re.search(r'#([0-9A-F]{4})$', row['operation'])
                assert not target or not start < int(target[1], 16) < end
        for row in modified:
            if row.get('target_slot') == 6:
                first = 0xC000 + row['target_offset']
                assert not set(range(first, first + row['size'])).intersection(range(start, end))
        results.append(dict(name=name, start=start, end_exclusive=end, pointer_pair=pair,
            read_PCs=sorted(reads), address_domain=[0xC600, 0xC6FF], visited_states=len(visited)))
    return results


def inspect():
    flow_bytes = (REPORTS / 'ControlFlow.json').read_bytes()
    functions_bytes = (REPORTS / 'Functions.json').read_bytes()
    modified_bytes = (REPORTS / 'ModifiedCode.json').read_bytes()
    decoded_bytes = (REPORTS / 'PreviewProductReadDomainsInspection.json').read_bytes()
    decoded = json.loads(decoded_bytes)
    assert decoded['passed'] and decoded['instruction_operations_redecoded_from_original_bytes']
    assert decoded['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert decoded['functions_sha256'] == sha256(functions_bytes).hexdigest()
    assert decoded['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewProductReadDomains.py').read_bytes()).hexdigest()
    code = next(region['instructions'] for region in json.loads(flow_bytes) if region['name'] == 'D3D')
    proofs = prove(code, json.loads(modified_bytes))
    pair_proofs = prove_coordinate_pairs(code, json.loads(modified_bytes))
    read_pairs = {pc: 'HL' for proof in proofs for pc in proof['read_PCs']}
    read_pairs.update({pc: proof['pointer_pair'] for proof in pair_proofs for pc in proof['read_PCs']})
    read_PCs = set(read_pairs)
    assert len(read_PCs) == 36
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256'] == decoded['original_disk_sha256']
    allocation = next(row for row in manifest['entries'] if row['slot'] == 6)
    data = disk[allocation['offset']:allocation['offset'] + allocation['length']]

    class ReadMemory(bytearray):
        recording = False

        def __getitem__(self, address):
            value = super().__getitem__(address)
            if self.recording and isinstance(address, int) and 0xC600 <= address <= 0xC6FF:
                self.reads.append(address)
            return value

        def __setitem__(self, address, value):
            assert not self.recording
            super().__setitem__(address, value)

    memory = ReadMemory(65536)
    memory[0xC000:0xC000 + len(data)] = data
    for index in range(256):
        memory[0xC600 + index] = index ^ 0x5A
    original = bytes(memory)
    disassembler = decoder(memory)
    controls = 0
    for row in code:
        if row['address'] not in read_PCs:
            continue
        decoded_row = disassembler.disassemble(row['address'], row['address'] + len(bytes.fromhex(row['hex'])), 'h')
        assert len(decoded_row) == 1 and decoded_row[0].operation == row['operation']
        for index in range(256):
            cpu = Simulator(memory)
            cpu.registers[:] = get_registers(dict(PC=row['address'], SP=0x7FFE,
                **{read_pairs[row['address']]: 0xC600 + index}), None, False)
            memory.reads = []
            memory.recording = True
            cpu.run()
            memory.recording = False
            assert memory.reads == [0xC600 + index]
            controls += 1
    assert controls == 9216 and bytes(memory) == original
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        H_transfer_producer_sha256=sha256((ROOT / 'Tools/Disasm/Research/InspectPreviewHLPageFlow.py').read_bytes()).hexdigest(),
        read_classifier_sha256=sha256((ROOT / 'Tools/Disasm/Research/InspectPreviewReadSites.py').read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(), modified_code_sha256=sha256(modified_bytes).hexdigest(),
        decoded_report_sha256=sha256(decoded_bytes).hexdigest(), proofs=proofs, BC_DE_proofs=pair_proofs,
        simulator_sha256=sha256((ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/simulator.py').read_bytes()).hexdigest(),
        read_PCs=sorted(read_PCs), main_and_alternate_H_separate=True,
        isolated_read_CPU_cases=controls, all_low_HL_bytes_checked=True,
        all_low_BC_DE_bytes_checked=True, read_pointer_pairs={f'{pc:04X}': pair for pc, pair in sorted(read_pairs.items())},
        all_fixture_RAM_preserved=True,
        original_code_valid_separate_CPU_stack_and_no_external_register_change_required=True,
        arbitrary_indirect_entries_IRQ_NMI_and_all_writers_excluded=False,
        termination_or_input_geometry_proved=False,
        CPU_execution=True, CPU_scope='9216 isolated original HL, BC and DE data-read instructions only',
        flat_64K_D3D_context=True, physical_bank_switching_executed=False,
        assembly_executed=False, native_execution=False)
    (REPORTS / 'PreviewC6ReadDomainsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('36 чтений C600..C6FF, девять участков, 9216 CPU-контролей.')
    return result


if __name__ == '__main__':
    inspect()
