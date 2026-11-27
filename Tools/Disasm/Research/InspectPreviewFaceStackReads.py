"""Чтения ориентации грани, включая замену сохранённого аргумента EX (SP),HL.

Документация: ../../../Docs/PreviewRootSamples.md#обмен-аргумента-в-стеке-ориентации
"""
from hashlib import sha256
import json
from pathlib import Path

from InspectPreviewFaceStackDomain import walk
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'


def inspect():
    flow_bytes = (REPORTS / 'ControlFlow.json').read_bytes()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    allocation = next(row for row in manifest['entries'] if row['slot'] == 6)
    data = disk[allocation['offset']:allocation['offset'] + allocation['length']]

    class TracedCode(dict):
        def __getitem__(self, pc):
            self.visited.add(pc)
            return super().__getitem__(pc)

    code = TracedCode({row['address']: row for region in json.loads(flow_bytes) if region['name'] == 'D3D'
                      for row in region['instructions']})
    for row in code.values():
        raw = bytes.fromhex(row['hex'])
        assert data[row['offset']:row['offset'] + len(raw)] == raw
    code.visited = set()
    proof = walk(code)
    visited = set(code.visited)
    reads = {pc for pc in visited if code[pc]['operation'].startswith(('POP ', 'RET'))
             or code[pc]['operation'] == 'EX (SP),HL'}
    assert reads == {0xDFEC, 0xDFFA, 0xDFFC, 0xE007, 0xE00B, 0xE00E, 0xE00F, 0xE010,
                     0xE945, 0xE946, 0xE954}
    assert proof['EX_SP_HL_offsets'] == [-6, -5] and proof['exit_SP_offsets'] == [2]
    assert code[0xDFF3]['operation'] == 'PUSH HL'
    assert next(row['offsets'] for row in proof['write_sites'] if row['pc'] == 0xDFF3) == [-6, -5]

    class Memory(list):
        recording = False

        def __getitem__(self, address):
            value = super().__getitem__(address)
            if self.recording and isinstance(address, int):
                self.reads.append(address)
            return value

        def __setitem__(self, address, value):
            if self.recording:
                self.writes.append((address, value))
            super().__setitem__(address, value)

    memory = Memory([0] * 65536)
    memory[0xC000:0xC000 + len(data)] = data
    cpu = Simulator(memory)
    cursor = 0x5FEA
    # Проверка всех исходных слов стека, входное HL также проходит все значения через XOR.
    for word in range(65536):
        value = word ^ 0xA55A
        memory[cursor:cursor + 2] = [word & 255, word >> 8]
        cpu.registers[:] = get_registers(dict(PC=0xDFFA, SP=cursor, HL=value, BC=0x1234,
            DE=0x5678, AF=0x9ABC, IX=0x1357, IY=0x2468), None, False)
        before = cpu.registers.copy()
        memory.reads, memory.writes = [], []
        memory.recording = True
        cpu.run()
        memory.recording = False
        assert memory.reads == [0xDFFA, cursor, cursor + 1]
        assert dict(memory.writes) == {cursor: value & 255, cursor + 1: value >> 8}
        assert len(memory.writes) == 2 and memory[cursor:cursor + 2] == [value & 255, value >> 8]
        assert cpu.registers[6] * 256 + cpu.registers[7] == word
        assert cpu.registers[12] == cursor and cpu.registers[24] == 0xDFFB
        assert cpu.registers[:6] == before[:6] and cpu.registers[8:12] == before[8:12]
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        stack_walker_sha256=sha256((ROOT / 'Tools/Disasm/Research/InspectPreviewFaceStackDomain.py').read_bytes()).hexdigest(),
        simulator_sha256=sha256((ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/simulator.py').read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), original_disk_sha256=manifest['sha256'],
        stack_proof=proof, read_PCs=sorted(reads), read_bounds_relative_to_entry_SP=[-12, 1],
        sufficient_entry_SP_interval=[0x400C, 0xBFFE], conditional_absolute_read_bounds=[0x4000, 0xBFFF],
        exchange_PC=0xDFFA, exchange_prior_data_writer_PC=0xDFF3, exchange_relative_offsets=[-6, -5],
        exchange_CPU_cases=65536, all_input_stack_words_and_HL_values_individually_checked=True,
        complete_joint_pair_of_words_exhausted=False, external_entry_return_word_required=True,
        original_code_no_stack_alias_corruption_and_no_IRQ_required=True,
        actual_all_caller_SP_values_and_global_preconditions_proved=False,
        CPU_execution=True, CPU_scope='isolated original EX (SP),HL only',
        full_orientation_CPU_executed=False, assembly_executed=False, native_execution=False)
    (REPORTS / 'PreviewFaceStackReadsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('11 stack read positions, 583 abstract states, 65536 original EX (SP),HL cases.')
    return result


if __name__ == '__main__':
    inspect()
