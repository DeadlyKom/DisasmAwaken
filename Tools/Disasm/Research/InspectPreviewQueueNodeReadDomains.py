"""Чтения узлов очереди через HL и индексные поля IX/IY.

Документация: ../../../Docs/PreviewRootSamples.md#узлы-очереди-hl-ix-iy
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
BRANCH = r'(CALL|JP|JR) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})'


def body_for(code, functions, name):
    owner = next(row for row in functions if row['name'] == name)
    return {row['address']: row for row in code if owner['offset'] <= row['offset'] < owner['end_offset']}


def check_entries(code, body, entry):
    protected = {byte for row in body.values()
                 for byte in range(row['address'], row['address'] + len(bytes.fromhex(row['hex'])))}
    protected.discard(entry)
    for row in code:
        if row['address'] not in body and re.match(r'(?:CALL|JP|JR|DJNZ) ', row['operation']):
            target = re.search(r'#([0-9A-F]{4})$', row['operation'])
            assert not target or int(target[1], 16) not in protected


def prove_render(code, functions):
    body = body_for(code, functions, 'RenderPreviewQueue')
    assert min(body) == 0xEEF1 and body[0xEEF4]['operation'] == 'LD H,#C7'
    pending, visited, reads = deque([(0xEEF1, None, ())]), set(), set()
    helpers = {0xEF5E, 0xD54C, 0xD896, 0xDF46, 0xDD4F, 0xDBE9}
    calls = set()
    while pending:
        pc, high, saved = pending.popleft()
        if (pc, high, saved) in visited:
            continue
        visited.add((pc, high, saved))
        assert len(visited) < 10000 and len(saved) <= 1
        row = body[pc]
        operation = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        if read_kind(operation) == 'indirect_data' and '(HL)' in operation:
            assert high == 0xC7
            reads.add(pc)
        if operation.startswith('RET'):
            assert operation == 'RET Z' and not saved
            pending.append((following, high, saved))
            continue
        branch = re.fullmatch(BRANCH, operation)
        if branch:
            kind, condition, target_hex = branch.groups()
            target = int(target_hex, 16)
            if kind == 'CALL':
                assert condition is None and target in helpers and len(saved) == 1
                calls.add(pc)
                high = None
                successors = [following]
            else:
                successors = [target] + ([following] if condition else [])
        else:
            if operation == 'PUSH HL':
                assert pc == 0xEEF9
                saved += (high,)
            elif operation == 'POP HL':
                assert pc == 0xEF55 and saved
                high, saved = saved[-1], saved[:-1]
            else:
                assert not operation.startswith(('PUSH ', 'POP ', 'RST ', 'CALL ', 'JP ', 'JR ', 'DJNZ '))
                high = transfer_h(operation, high)
            successors = [following]
        for target in successors:
            assert target in body
            pending.append((target, high, saved))
    assert len(reads) == 14 and len(calls) == 6
    check_entries(code, body, 0xEEF1)
    return dict(entry=0xEEF1, pointer_load_PC=0xEEF4, read_PCs=sorted(reads),
        address_domain=[0xC700, 0xC7FF], visited_states=len(visited), CALL_PCs=sorted(calls),
        saved_HL_writer_PC=0xEEF9, saved_HL_reader_PC=0xEF55,
        callee_normal_SP_restore_and_saved_pointer_word_preservation_required=True)


def prove_insert(code, functions):
    body = body_for(code, functions, 'InsertPreviewQueue')
    pending, visited, reads = deque([(min(body), None, None)]), set(), set()
    assert min(body) == 0xEE24
    while pending:
        pc, IXH, IYH = pending.popleft()
        if (pc, IXH, IYH) in visited:
            continue
        visited.add((pc, IXH, IYH))
        assert len(visited) < 10000
        if pc in (0xECAE, 0xEEEE):
            continue
        row = body[pc]
        operation = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        indexed = re.search(r'\((IX|IY)\+#([0-9A-F]{2})\)', operation)
        if operation == 'LD IXH,#C7':
            IXH = 0xC7
        elif operation == 'LD IYH,#C7':
            IYH = 0xC7
        elif operation in ('LD IXL,A', 'LD IYL,A', 'LD A,IYL'):
            pass
        elif indexed:
            assert (IXH if indexed[1] == 'IX' else IYH) == 0xC7
            assert int(indexed[2], 16) <= 13
            assert re.fullmatch(r'LD [ALH],\(I[XY]\+#[0-9A-F]{2}\)|OR \(I[XY]\+#01\)|LD \(IX\+#00\),[AL]', operation)
            if read_kind(operation) == 'indirect_data':
                reads.add(pc)
        else:
            assert 'IX' not in operation and 'IY' not in operation
        branch = re.fullmatch(BRANCH, operation)
        if branch:
            kind, condition, target_hex = branch.groups()
            assert kind != 'CALL'
            successors = [int(target_hex, 16)] + ([following] if condition else [])
        else:
            assert not operation.startswith(('RET', 'RST ', 'JP ', 'JR ', 'CALL ', 'DJNZ '))
            successors = [following]
        for target in successors:
            assert target in body or target in (0xECAE, 0xEEEE)
            pending.append((target, IXH, IYH))
    assert len(reads) == 12
    check_entries(code, body, 0xEE24)
    return dict(entry=0xEE24, read_PCs=sorted(reads), address_domain=[0xC700, 0xC80C],
        visited_states=len(visited), normal_continuations=[0xECAE, 0xEEEE],
        byte_index_validity_or_queue_acyclicity_not_required_for_address_bound=True)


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
    functions = [row for row in json.loads(functions_bytes) if row['region'] == 'D3D']
    protected_loads = {byte for pc in (0xEEF4, 0xEE33, 0xEE5A)
                       for byte in range(pc, pc + len(bytes.fromhex(next(row['hex'] for row in code if row['address'] == pc))))}
    for row in json.loads(modified_bytes):
        if row.get('target_slot') == 6:
            changed = {0xC000 + row['target_offset'] + byte for byte in range(row['size'])}
            assert not changed.intersection(protected_loads)
    render, insert = prove_render(code, functions), prove_insert(code, functions)
    read_PCs = set(render['read_PCs'] + insert['read_PCs'])
    assert len(read_PCs) == 26
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256'] == decoded['original_disk_sha256']
    allocation = next(row for row in manifest['entries'] if row['slot'] == 6)
    data = disk[allocation['offset']:allocation['offset'] + allocation['length']]

    class ReadMemory(bytearray):
        recording = False

        def __getitem__(self, address):
            value = super().__getitem__(address)
            if self.recording and isinstance(address, int) and 0xC700 <= address <= 0xC80C:
                self.reads.append(address)
            return value

        def __setitem__(self, address, value):
            assert not self.recording
            super().__setitem__(address, value)

    memory = ReadMemory(65536)
    memory[0xC000:0xC000 + len(data)] = data
    for address in range(0xC700, 0xC80D):
        memory[address] = (address * 29 ^ (address >> 8)) & 255
    original = bytes(memory)
    disassembler = decoder(memory)
    controls = 0
    for row in code:
        if row['address'] not in read_PCs:
            continue
        instruction = disassembler.disassemble(row['address'], row['address'] + len(bytes.fromhex(row['hex'])), 'h')
        assert len(instruction) == 1 and instruction[0].operation == row['operation']
        indexed = re.search(r'\(I[XY]\+#([0-9A-F]{2})\)', row['operation'])
        displacement = int(indexed[1], 16) if indexed else 0
        for index in range(256):
            base = 0xC700 + index
            cpu = Simulator(memory)
            cpu.registers[:] = get_registers(dict(PC=row['address'], SP=0x7FFE, HL=base, IX=base, IY=base), None, False)
            memory.reads = []
            memory.recording = True
            cpu.run()
            memory.recording = False
            assert memory.reads == [base + displacement]
            controls += 1
    assert controls == 6656 and bytes(memory) == original
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        H_transfer_producer_sha256=sha256((ROOT / 'Tools/Disasm/Research/InspectPreviewHLPageFlow.py').read_bytes()).hexdigest(),
        read_classifier_sha256=sha256((ROOT / 'Tools/Disasm/Research/InspectPreviewReadSites.py').read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(), modified_code_sha256=sha256(modified_bytes).hexdigest(),
        decoded_report_sha256=sha256(decoded_bytes).hexdigest(), render=render, insert=insert, read_PCs=sorted(read_PCs),
        simulator_sha256=sha256((ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/simulator.py').read_bytes()).hexdigest(),
        isolated_read_CPU_cases=controls, all_low_pointer_bytes_checked=True, all_fixture_RAM_preserved=True,
        original_code_separate_CPU_stack_and_no_external_pointer_mutation_required=True,
        callee_contracts_sort_termination_or_all_writers_proved=False,
        CPU_execution=True, CPU_scope='6656 isolated original queue data-read instructions only',
        flat_64K_D3D_context=True, physical_bank_switching_executed=False,
        assembly_executed=False, native_execution=False)
    (REPORTS / 'PreviewQueueNodeReadDomainsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('26 чтений узлов, C700..C7FF и C700..C80C, 6656 CPU-контролей.')
    return result


if __name__ == '__main__':
    inspect()
