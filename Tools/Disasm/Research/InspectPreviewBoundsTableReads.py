"""Адреса четырёх чтений таблицы размеров в CheckPreviewBounds.

Документация: ../../../Docs/PreviewRootSamples.md#табличные-размеры-границ
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectZ80 import decoder
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'
BLOCKS = ((0xEDB0, 0xEDBF), (0xEDE9, 0xEDF8))


def prove(code, modified):
    reads = []
    preserving = {'SRA A', 'SRA L', 'LD L,C', 'SUB L', 'LD L,A', 'ADD A,C'}
    for start, end in BLOCKS:
        body = [row for row in code if start <= row['address'] < end]
        cursor, high = start, None
        for row in body:
            assert row['address'] == cursor
            cursor += len(bytes.fromhex(row['hex']))
            operation = row['operation']
            if operation == 'LD H,#C3':
                high = 0xC3
            elif operation in ('LD E,(HL)', 'LD A,(HL)'):
                assert high == 0xC3
                reads.append(row['address'])
            else:
                assert operation in preserving or operation in ('LD A,#48', 'LD A,#42')
        assert cursor == end and high == 0xC3
        # Проверка, что зарегистрированный прямой вход не обходит загрузку H.
        for row in code:
            if not start <= row['address'] < end:
                target = re.fullmatch(r'(?:CALL|JP|JR|DJNZ) (?:(?:NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', row['operation'])
                assert not target or not start < int(target[1], 16) < end
        # Проверка зарегистрированных записей во все байты исследуемого блока.
        for row in modified:
            if row.get('target_slot') == 6:
                first = 0xC000 + row['target_offset']
                assert not set(range(first, first + row['size'])).intersection(range(start, end))
    assert reads == [0xEDBC, 0xEDBE, 0xEDF5, 0xEDF7]
    return reads


def inspect():
    flow_bytes = (REPORTS / 'ControlFlow.json').read_bytes()
    modified_bytes = (REPORTS / 'ModifiedCode.json').read_bytes()
    manifest_bytes = (ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes()
    manifest = json.loads(manifest_bytes)
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    allocation = next(row for row in manifest['entries'] if row['slot'] == 6)
    data = disk[allocation['offset']:allocation['offset'] + allocation['length']]
    code = next(region['instructions'] for region in json.loads(flow_bytes) if region['name'] == 'D3D')
    rows = [row for row in code if any(start <= row['address'] < end for start, end in BLOCKS)]
    memory = [0] * 65536
    memory[0xC000:0xC000 + len(data)] = data
    disassembler = decoder(memory)
    # Проверка каждого оператора по исходным дисковым байтам и независимому декодеру.
    for row in rows:
        raw = bytes.fromhex(row['hex'])
        assert data[row['address'] - 0xC000:row['address'] - 0xC000 + len(raw)] == raw
        decoded = disassembler.disassemble(row['address'], row['address'] + len(raw), 'h')
        assert len(decoded) == 1 and decoded[0].operation == row['operation']
    reads = prove(code, json.loads(modified_bytes))

    class ObservedMemory(list):
        recording = False

        def __getitem__(self, address):
            value = super().__getitem__(address)
            if self.recording and isinstance(address, int) and 0xC300 <= address <= 0xC3FF:
                self.reads.append(address)
            return value

        def __setitem__(self, address, value):
            assert not self.recording
            super().__setitem__(address, value)

    memory = ObservedMemory(memory)
    original = bytes(memory)
    cases = 0
    # Проверка точного адреса каждого исходного чтения при всех младших байтах HL.
    for pc in reads:
        for low in range(256):
            cpu = Simulator(memory)
            cpu.registers[:] = get_registers(dict(PC=pc, SP=0x7FFE, HL=0xC300 + low), None, False)
            memory.reads = []
            memory.recording = True
            cpu.run()
            memory.recording = False
            assert memory.reads == [0xC300 + low]
            cases += 1
    assert cases == 1024 and bytes(memory) == original
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), modified_code_sha256=sha256(modified_bytes).hexdigest(),
        original_disk_sha256=manifest['sha256'], manifest_sha256=sha256(manifest_bytes).hexdigest(),
        decoder_wrapper_sha256=sha256((ROOT / 'Tools/Disasm/InspectZ80.py').read_bytes()).hexdigest(),
        simulator_sha256=sha256((ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/simulator.py').read_bytes()).hexdigest(),
        read_PCs=reads, address_domain=[0xC300, 0xC3FF],
        original_block_instructions_redecoded=True, isolated_read_CPU_cases=cases,
        all_low_HL_bytes_checked=True, original_RAM_preserved=True,
        original_code_and_no_external_register_mutation_required=True,
        arbitrary_indirect_entries_IRQ_NMI_and_all_writers_excluded=False,
        prepared_scale_JR_not_executed_or_required_for_local_read_domain=True,
        CPU_execution=True, CPU_scope='1024 isolated original HL data-read instructions only',
        flat_64K_D3D_context=True, assembly_executed=False, native_execution=False)
    (REPORTS / 'PreviewBoundsTableReadsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Четыре чтения C300..C3FF, 1024 CPU-контроля.')
    return result


if __name__ == '__main__':
    inspect()
