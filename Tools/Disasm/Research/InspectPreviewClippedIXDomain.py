"""Десять индексных чтений полилинии, перенос IX+d и сохранённый IX.

Документация: ../../../Docs/PreviewRootSamples.md#индексные-координаты-отсекаемой-полилинии
"""
from collections import deque
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectZ80 import decoder
from skoolkit.simulator import Simulator
from skoolkit.simutils import A, D, E, get_registers

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'


def prove(code, modified):
    body = {row['address']: row for row in code if 0xDC81 <= row['address'] < 0xDD4F}
    raster = [row for row in code if 0xDE1C <= row['address'] <= 0xDF45]
    assert raster and all('IX' not in row['operation'] for row in raster)
    assert not any(row['operation'].startswith(('CALL ', 'RST ')) for row in raster)
    for write in modified:
        if write.get('target_slot') == 6:
            changed = {0xC000 + write['target_offset'] + byte for byte in range(write['size'])}
            assert not changed.intersection(range(0xDC81, 0xDC84))
    pending, visited, reads = deque([(0xDC81, None, ())]), set(), set()
    while pending:
        pc, high, saved = pending.popleft()
        if (pc, high, saved) in visited:
            continue
        visited.add((pc, high, saved))
        assert len(visited) < 10000 and len(saved) <= 1
        if pc == 0xDBE9:
            assert not saved
            continue
        row = body[pc]
        operation = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        if operation == 'LD IXH,#C6':
            assert pc == 0xDC81
            high = 0xC6
        elif operation == 'LD IXL,A':
            pass
        elif re.fullmatch(r'LD [ADE],\(IX\+#0[0-4]\)', operation):
            assert high == 0xC6
            reads.add(pc)
        elif operation == 'PUSH IX':
            saved += (high,)
        elif operation == 'POP IX':
            assert saved
            high, saved = saved[-1], saved[:-1]
        else:
            assert 'IX' not in operation
        branch = re.fullmatch(r'(CALL|JP|JR) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', operation)
        if branch:
            kind, condition, target_hex = branch.groups()
            target = int(target_hex, 16)
            if kind == 'CALL':
                assert condition is None and target in (0xDE1C, 0xEAB6)
                if target == 0xEAB6:
                    assert pc == 0xDD2F and len(saved) == 1
                    high = None
                successors = [following]
            else:
                successors = [target] + ([following] if condition else [])
        elif operation.startswith('DJNZ '):
            successors = [following, int(operation[-4:], 16)]
        else:
            assert not operation.startswith(('RET', 'JP ', 'JR ', 'CALL ', 'RST '))
            successors = [following]
        for target in successors:
            assert target in body or target == 0xDBE9
            pending.append((target, high, saved))
    assert len(reads) == 10
    protected = {byte for row in body.values()
                 for byte in range(row['address'], row['address'] + len(bytes.fromhex(row['hex'])))}
    protected.discard(0xDC81)
    for row in code:
        if row['address'] not in body and re.match(r'(?:CALL|JP|JR|DJNZ) ', row['operation']):
            target = re.search(r'#([0-9A-F]{4})$', row['operation'])
            assert not target or int(target[1], 16) not in protected
    return dict(read_PCs=sorted(reads), visited_states=len(visited),
        address_domain=[0xC600, 0xC703], direct_D3D_entries_do_not_bypass_IXH_load=True,
        dispatcher_IX_change_followed_by_saved_IX_restore=True)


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
    proof = prove(code, json.loads(modified_bytes))
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256'] == decoded['original_disk_sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 6)
    data = disk[entry['offset']:entry['offset'] + entry['length']]

    class ReadMemory(bytearray):
        recording = False

        def __getitem__(self, address):
            value = super().__getitem__(address)
            if self.recording and isinstance(address, int) and 0xC600 <= address <= 0xC703:
                self.reads.append(address)
            return value

        def __setitem__(self, address, value):
            assert not self.recording
            super().__setitem__(address, value)

    memory = ReadMemory(65536)
    memory[0xC000:0xC000 + len(data)] = data
    for address in range(0xC600, 0xC704):
        memory[address] = (address * 37 ^ (address >> 8)) & 255
    original = bytes(memory)
    disassembler = decoder(memory)
    controls = 0
    for row in code:
        if row['address'] not in proof['read_PCs']:
            continue
        operation = row['operation']
        displacement = int(re.search(r'\+#([0-9A-F]{2})', operation)[1], 16)
        destination = {'A': A, 'D': D, 'E': E}[operation[3]]
        instruction = disassembler.disassemble(row['address'], row['address'] + len(bytes.fromhex(row['hex'])), 'h')
        assert len(instruction) == 1 and instruction[0].operation == operation
        for index in range(256):
            cpu = Simulator(memory)
            cpu.registers[:] = get_registers(dict(PC=row['address'], SP=0x7FFE, IX=0xC600 + index), None, False)
            expected = 0xC600 + index + displacement
            memory.reads = []
            memory.recording = True
            cpu.run()
            memory.recording = False
            assert memory.reads == [expected]
            assert cpu.registers[destination] == original[expected]
            controls += 1
    assert controls == 2560 and bytes(memory) == original
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(), modified_code_sha256=sha256(modified_bytes).hexdigest(),
        decoded_report_sha256=sha256(decoded_bytes).hexdigest(), proof=proof,
        simulator_sha256=sha256((ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/simulator.py').read_bytes()).hexdigest(),
        decoder_wrapper_sha256=sha256((ROOT / 'Tools/Disasm/InspectZ80.py').read_bytes()).hexdigest(),
        indexed_load_CPU_cases=controls, all_low_IX_bytes_checked=True,
        fixture_data_range=[0xC600, 0xC703], all_fixture_RAM_preserved=True,
        dispatcher_normal_SP_restore_and_unmodified_saved_IX_required=True,
        valid_raster_modes_original_code_and_no_external_register_mutation_required=True,
        arbitrary_entries_IRQ_NMI_and_all_callee_preconditions_proved=False,
        CPU_execution=True, CPU_scope='2560 isolated original indexed loads only',
        flat_64K_D3D_context=True, physical_bank_switching_executed=False,
        assembly_executed=False, native_execution=False)
    (REPORTS / 'PreviewClippedIXDomainInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Десять чтений IX, область C600..C703, все 256 младших индексов, 2560 CPU-контролей.')
    return result


if __name__ == '__main__':
    inspect()
