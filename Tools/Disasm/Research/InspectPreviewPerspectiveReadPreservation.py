"""Чтение и неизменная повторная запись слова под рабочим буфером проекции.

Документация: ../../../Docs/PreviewRootSamples.md#повторная-запись-слова-под-буфером-проекции
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckPreviewPerspective import inspect_work_stack_write_domains
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'


def inspect():
    existing_path = REPORTS / 'PreviewPerspectiveWorkStackDomainsInspection.json'
    existing = existing_path.read_bytes()
    affine = inspect_work_stack_write_domains(read_domains=True, write=False)
    assert existing_path.read_bytes() == existing
    assert affine['reads'] == [dict(address=0xDBAF, operation='LD B,(HL)', relative_to_entry_SP=[-5]),
        dict(address=0xDBB1, operation='LD C,(HL)', relative_to_entry_SP=[-6])]
    flow_bytes = (REPORTS / 'ControlFlow.json').read_bytes()
    modified_bytes = (REPORTS / 'ModifiedCode.json').read_bytes()
    manifest_bytes = (ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes()
    manifest = json.loads(manifest_bytes)
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 6)
    data = disk[entry['offset']:entry['offset'] + entry['length']]

    class Memory(list):
        recording = False
        watch_read = False

        def __getitem__(self, address):
            value = super().__getitem__(address)
            if self.watch_read and isinstance(address, int):
                self.reads.append(address)
            return value

        def __setitem__(self, address, value):
            if self.recording:
                assert isinstance(address, int)
                self.writes.append((address, value))
            super().__setitem__(address, value)

    memory = Memory([0] * 65536)
    memory[0xC000:0xC000 + len(data)] = data
    # Подготовка единственного входного изменяемого операнда второго результата, как после вычисления перспективы.
    memory[0xDBB6:0xDBB8] = [0x5A, 0xA5]
    cpu = Simulator(memory)
    cursors = sorted({0xC604 + 5 * index for model in affine['original_22_model_cursor_profiles']
                      for index in range(model['vertices'])})
    assert cursors == list(range(0xC604, 0xC6A0, 5))
    cases, seen_read_addresses = 0, set()
    for cursor in cursors:
        # Проверка всех слов при пересечении C5, остальные курсоры проверяются контрольным словом.
        words = range(65536) if cursor == 0xC604 else (0xBEEF,)
        for word in words:
            memory.recording = False
            memory[cursor - 6] = word & 255
            memory[cursor - 5] = word >> 8
            cpu.registers[:] = get_registers(dict(PC=0xDBAB, SP=cursor - 2), None, False)
            memory.writes = []
            memory.recording = True
            for _ in range(12):
                pc = cpu.registers[24]
                memory.watch_read = pc in (0xDBAF, 0xDBB1)
                memory.reads = []
                cpu.run()
                if memory.watch_read:
                    address = cursor - (5 if pc == 0xDBAF else 6)
                    assert memory.reads == [pc, address]
                    seen_read_addresses.add(address)
                memory.watch_read = False
            memory.recording = False
            assert cpu.registers[24] == 0xDBC2 and cpu.registers[12] == cursor + 5
            assert cpu.registers[2] * 256 + cpu.registers[3] == word
            assert memory[cursor - 6:cursor - 4] == [word & 255, word >> 8]
            assert memory[cursor - 4:cursor - 2] == [0x5A, 0xA5]
            assert dict(memory.writes) == {0xDBC0: (cursor - 6) & 255, 0xDBC1: (cursor - 6) >> 8,
                cursor - 4: 0x5A, cursor - 3: 0xA5, cursor - 6: word & 255, cursor - 5: word >> 8}
            assert len(memory.writes) == 6
            cases += 1
    assert cases == 65567
    assert seen_read_addresses.intersection(range(0xC500, 0xC600)) == {0xC5FE, 0xC5FF}
    assert data[0x5FE:0x600] == b'\xff\xff'
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        affine_producer_sha256=sha256((ROOT / 'Tools/Disasm/Research/CheckPreviewPerspective.py').read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), modified_code_sha256=sha256(modified_bytes).hexdigest(),
        original_disk_sha256=manifest['sha256'], manifest_sha256=sha256(manifest_bytes).hexdigest(),
        simulator_sha256=sha256((ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/simulator.py').read_bytes()).hexdigest(),
        existing_write_domain_report_preserved=True, relative_read_offsets={ 'DBAF': -5, 'DBB1': -6 },
        original_model_cursors=cursors, read_addresses=sorted(seen_read_addresses), C5_addresses=[0xC5FE, 0xC5FF],
        original_C5_tail_word=65535, suffix_CPU_cases=cases, all_65536_input_words_at_first_cursor=True,
        loaded_BC_word_rewritten_unchanged=True, numerical_sqrt_table_lookup_in_this_suffix=False,
        original_table_byte_read_or_arbitrary_external_mutation_globally_excluded=False,
        configured_scale_and_original_model_cursor_and_no_IRQ_conditions_required=True,
        CPU_execution=True, CPU_scope='12-instruction successful suffix DBAB..DBC1 with prepared second-result operand',
        full_projection_geometry_or_native_frame_executed=False, assembly_executed=False, native_execution=False)
    (REPORTS / 'PreviewPerspectiveReadPreservationInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{cases} suffix CPU cases; C5 reads: C5FE,C5FF; original word preserved.')
    return result


if __name__ == '__main__':
    inspect()
