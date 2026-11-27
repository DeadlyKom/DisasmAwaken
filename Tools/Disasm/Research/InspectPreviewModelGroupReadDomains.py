"""Области чтения исходных групп десяти моделей предпросмотра.

Документация: ../../../Docs/PreviewRootSamples.md#потоки-групп-моделей
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectZ80 import decoder
from PreviewModelGroups import records
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'
STARTS = (0xD836, 0xD896)
SCALE = 0xDBD9


def prove(code, modified, data):
    by_pc = {row['address']: row for row in code}
    template = ['LD A,(#CEFB)', 'LD L,A', 'LD H,#D0', 'LD A,(HL)', 'INC L',
        'LD H,(HL)', 'LD L,A', 'LD A,#04', 'LD (#D90D),A', 'INC HL', 'CALL #DBD9',
        'INC HL', 'LD A,(HL)', 'INC HL', 'AND A', 'RET Z', 'LD IXL,A',
        'LD B,(HL)', 'INC HL', 'LD C,(HL)', 'INC HL', 'LD D,(HL)', 'INC HL',
        'PUSH HL', None, 'POP HL', None]
    protected = set()
    sites = {}
    roots = {}
    # Чтение всех 22 исходных слов, повторяющиеся модели объединяются по физическому адресу.
    models = {records(data, offset)['pointer']: records(data, offset) for offset in range(0, 44, 2)}
    assert len(models) == 10 and sum(len(model['groups']) for model in models.values()) == 62
    mask_addresses = {model['terminator'] for model in models.values()}
    mask_addresses.update(address for model in models.values() for address, values in model['groups'])
    for start in STARTS:
        pc = start
        rows = []
        for expected in template:
            row = by_pc[pc]
            if expected is not None:
                assert row['operation'] == expected
            rows.append(row)
            pc += len(bytes.fromhex(row['hex']))
        group_pc = rows[12]['address']
        assert rows[24]['operation'] == ('CALL #D85E' if start == 0xD836 else 'CALL #D8BE')
        assert rows[26]['operation'] == f'JP #{group_pc:04X}'
        protected.update(range(start, pc))
        # Начало блока получает указатель только из исходной страницы D0.
        roots[start] = set(range(start + 1, pc))
        sites[group_pc] = sorted(mask_addresses)
        for index, displacement in ((17, 1), (19, 2), (21, 3)):
            sites[rows[index]['address']] = sorted({address + displacement
                for model in models.values() for address, values in model['groups']})
    scale_rows = [by_pc[pc] for pc in (0xDBD9, 0xDBDA, 0xDBDC, 0xDBDE, 0xDBDF, 0xDBE2, 0xDBE5, 0xDBE8)]
    assert [row['operation'] for row in scale_rows] == ['LD B,(HL)', 'RES 7,B', 'LD A,#06',
        'SUB B', 'LD (#DA20),A', 'LD (#DA3B),A', 'LD (#DAF9),A', 'RET']
    protected.update(range(0xDBD9, 0xDBE9))
    roots[SCALE] = set(range(SCALE + 1, 0xDBE9))
    sites[SCALE] = sorted(model['pointer'] + 1 for model in models.values())
    # Проверка прямых входов, внутренние возвраты и циклы относятся к своему блоку.
    scale_callers = set()
    for row in code:
        match = re.fullmatch(r'(CALL|JP|JR|DJNZ) (?:(?:NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', row['operation'])
        if not match:
            continue
        target = int(match[2], 16)
        if target == SCALE:
            assert match[1] == 'CALL'
            scale_callers.add(row['address'])
        for start, interior in roots.items():
            assert target not in interior or row['address'] in interior or row['address'] == start
    assert scale_callers == {0xD846, 0xD8A6}
    # Проверка зарегистрированных записей во все байты блоков, а не только в загрузку страницы.
    for row in modified:
        if row.get('target_slot') == 6:
            first = 0xC000 + row['target_offset']
            assert not protected.intersection(range(first, first + row['size']))
    assert len(sites) == 9
    all_addresses = {address for addresses in sites.values() for address in addresses}
    assert not all_addresses.intersection(range(0xC500, 0xC600))
    return sites, models, sorted(protected)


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
    sites, models, protected = prove(code, json.loads(modified_bytes), data)
    memory = [0] * 65536
    memory[0xC000:0xC000 + len(data)] = data
    disassembler = decoder(memory)
    for row in code:
        if row['address'] not in protected:
            continue
        raw = bytes.fromhex(row['hex'])
        assert data[row['address'] - 0xC000:row['address'] - 0xC000 + len(raw)] == raw
        decoded = disassembler.disassemble(row['address'], row['address'] + len(raw), 'h')
        assert len(decoded) == 1 and decoded[0].operation == row['operation']

    class ObservedMemory(list):
        recording = False

        def __getitem__(self, address):
            value = super().__getitem__(address)
            if self.recording and isinstance(address, int):
                self.reads.append(address)
            return value

        def __setitem__(self, address, value):
            assert not self.recording
            super().__setitem__(address, value)

    memory = ObservedMemory(memory)
    original = bytes(memory)
    cases = 0
    # Проверка фактических адресов чтения для каждой позиции и всего её конечного множества.
    for pc, addresses in sites.items():
        for address in addresses:
            cpu = Simulator(memory)
            cpu.registers[:] = get_registers(dict(PC=pc, SP=0x7FFE, HL=address), None, False)
            memory.reads = []
            memory.recording = True
            cpu.run()
            memory.recording = False
            # Симулятор сначала выбирает однобайтовый опкод, затем читает данные через HL.
            assert memory.reads == [pc, address], (pc, address, memory.reads)
            cases += 1
    assert bytes(memory) == original
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), modified_code_sha256=sha256(modified_bytes).hexdigest(),
        original_disk_sha256=manifest['sha256'], manifest_sha256=sha256(manifest_bytes).hexdigest(),
        model_parser_sha256=sha256((ROOT / 'Tools/Disasm/Research/PreviewModelGroups.py').read_bytes()).hexdigest(),
        decoder_wrapper_sha256=sha256((ROOT / 'Tools/Disasm/InspectZ80.py').read_bytes()).hexdigest(),
        simulator_sha256=sha256((ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/simulator.py').read_bytes()).hexdigest(),
        read_PCs=sorted(sites), read_address_sets={f'{pc:04X}': addresses for pc, addresses in sorted(sites.items())},
        original_pointer_slots=22, unique_physical_models=len(models), physical_groups=62,
        address_domain=[min(address for addresses in sites.values() for address in addresses),
                        max(address for addresses in sites.values() for address in addresses)],
        isolated_read_CPU_cases=cases, original_RAM_preserved=True,
        both_group_loops_and_scale_helper_original_bytes_redecoded=True,
        ModelOffset_in_original_even_range_0_to_42_required=True,
        original_pointer_table_model_group_bytes_and_code_preserved_required=True,
        group_projector_normal_SP_restore_and_saved_HL_word_preserved_required=True,
        arbitrary_indirect_entries_IRQ_NMI_and_all_writers_excluded=False,
        CPU_execution=True, CPU_scope='isolated original model-group and header reads at finite proved addresses',
        flat_64K_D3D_context=True, assembly_executed=False, native_execution=False)
    (REPORTS / 'PreviewModelGroupReadDomainsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Девять чтений групп и заголовка, {cases} CPU-контролей.')
    return result


if __name__ == '__main__':
    inspect()
