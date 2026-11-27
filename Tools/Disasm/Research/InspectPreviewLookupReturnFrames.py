"""Происхождение кадров четырёх RET, отдельно от исключения адресов C500.

Документация: ../../../Docs/PreviewRootSamples.md#происхождение-слов-возврата-помощников
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from InspectZ80 import decoder
from skoolkit.simulator import Simulator
from skoolkit.simutils import PC, SP, get_registers

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'


class FrameMemory(bytearray):
    recording = False

    def __getitem__(self, address):
        value = super().__getitem__(address)
        if self.recording and isinstance(address, int) and self.current_pc == self.return_pc and address in self.frame:
            self.reads.append((self.current_pc, address, value))
        return value

    def __setitem__(self, address, value):
        if self.recording:
            assert isinstance(address, int)
            self.writes.append((self.current_pc, address, value))
        super().__setitem__(address, value)


def inspect():
    product_bytes = (REPORTS / 'PreviewProductReadDomainsInspection.json').read_bytes()
    products = json.loads(product_bytes)
    flow_bytes = (REPORTS / 'ControlFlow.json').read_bytes()
    functions_bytes = (REPORTS / 'Functions.json').read_bytes()
    assert products['passed'] and products['instruction_operations_redecoded_from_original_bytes']
    assert products['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert products['functions_sha256'] == sha256(functions_bytes).hexdigest()
    assert products['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewProductReadDomains.py').read_bytes()).hexdigest()
    code = next(region['instructions'] for region in json.loads(flow_bytes) if region['name'] == 'D3D')
    by_PC = {row['address']: row for row in code}
    calls = sorted((row for group in products['caller_proofs'] for row in group['calls']), key=lambda row: row['PC'])
    assert len(calls) == 56
    for call in calls:
        row = by_PC[call['PC']]
        assert row['operation'] == f"CALL #{call['target']:04X}"
        assert bytes.fromhex(row['hex']) == bytes((0xCD, call['target'] & 255, call['target'] >> 8))
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256'] == products['original_disk_sha256']
    allocation = next(row for row in manifest['entries'] if row['slot'] == 6)
    data = disk[allocation['offset']:allocation['offset'] + allocation['length']]
    returns, cases = [], []
    watched = set(range(0xC500, 0xC600))
    for entry in (0xD518, 0xD525, 0xD532, 0xD53F):
        body = [row for row in code if entry <= row['address'] < entry + 13]
        assert len(body) == 11 and body[-1]['operation'] == 'RET'
        assert body[-1]['address'] == entry + 12
        # Отсутствие собственного изменения SP, вложенного кадра и записи памяти до RET.
        assert all('SP' not in row['operation'] for row in body)
        assert not any(row['operation'].startswith(('PUSH ', 'POP ', 'CALL ', 'RST ', 'LD (')) for row in body)
        returns.append(entry + 12)
        caller = next(row['PC'] for row in calls if row['target'] == entry)
        continuation = caller + 3
        expected_word = [continuation & 255, continuation >> 8]
        for initial_SP in (0x5FFF, 0xC501, 0xC502, 0xC601):
            frame = [(initial_SP - 2) & 65535, (initial_SP - 1) & 65535]
            memory = FrameMemory(65536)
            memory[0xC000:0xC000 + len(data)] = data
            original = [memory[address] for address in frame]
            disassembler = decoder(memory)
            cpu = Simulator(memory)
            cpu.registers[:] = get_registers(dict(PC=caller, SP=initial_SP, HL=0xC300,
                DE=0x1107, BC=0x2113, AF=0x2900), None, False)
            memory.frame, memory.return_pc = frame, entry + 12
            memory.reads, memory.writes = [], []
            memory.recording = True
            steps = 0
            while cpu.registers[PC] != continuation:
                assert steps < 12
                memory.current_pc = cpu.registers[PC]
                assert memory.current_pc == caller or entry <= memory.current_pc < entry + 13
                instruction_row = by_PC[memory.current_pc]
                instruction = disassembler.disassemble(memory.current_pc,
                    memory.current_pc + len(bytes.fromhex(instruction_row['hex'])), 'h')
                assert len(instruction) == 1 and instruction[0].operation == instruction_row['operation']
                cpu.run()
                steps += 1
            memory.recording = False
            assert steps == 12 and cpu.registers[SP] == initial_SP
            assert Counter(memory.writes) == Counter((caller, address, value) for address, value in zip(frame, expected_word))
            assert Counter(memory.reads) == Counter((entry + 12, address, value) for address, value in zip(frame, expected_word))
            overlap = sorted(watched.intersection(frame))
            if overlap:
                assert any(original[index] != expected_word[index] for index, address in enumerate(frame) if address in overlap)
            cases.append(dict(helper=entry, CALL_PC=caller, initial_SP=initial_SP,
                frame_addresses=frame, original_frame_bytes=original, written_return_bytes=expected_word,
                RET_reads=memory.reads, CALL_writes=memory.writes, C500_overlap=overlap,
                CPU_steps=steps))
    assert len(cases) == 16 and sum(bool(row['C500_overlap']) for row in cases) == 12
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(), product_domain_report_sha256=sha256(product_bytes).hexdigest(),
        simulator_sha256=sha256((ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/simulator.py').read_bytes()).hexdigest(),
        decoder_wrapper_sha256=sha256((ROOT / 'Tools/Disasm/InspectZ80.py').read_bytes()).hexdigest(),
        RET_PCs=returns, original_direct_D3D_CALL_sites=56,
        no_own_SP_change_nested_frame_or_memory_store_before_RET=True,
        direct_CALL_initializes_return_word_before_RET=True,
        CPU_cases=cases, prepared_CPU_cases=16, prepared_C500_alias_cases=12,
        source_bytes_overwritten_before_RET_read_in_prepared_alias_cases=True,
        C500_address_exclusion_proved=False, actual_game_caller_SP_values_proved=False,
        uninterrupted_direct_CALL_then_original_helper_required=True,
        arbitrary_entries_external_frame_mutation_or_IRQ_not_proved=True,
        CPU_execution=True, CPU_scope='prepared direct CALL and 11-instruction helper only',
        flat_64K_D3D_context=True, physical_bank_switching_executed=False,
        assembly_executed=False, native_execution=False)
    (REPORTS / 'PreviewLookupReturnFramesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Четыре RET, 56 исходных CALL, 16 CPU-контролей, кадр записан CALL до чтения RET.')
    return result


if __name__ == '__main__':
    inspect()
