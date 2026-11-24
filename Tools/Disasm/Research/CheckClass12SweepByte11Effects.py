"""State0A с родителем класса 12, настоящими эффектами и наблюдением байта 11.

Документация: ../../../Docs/ActionClass17Sweep.md#unknown11-при-настоящих-эффектах-кандидатов
"""
from hashlib import sha256
import json
from pathlib import Path

import CheckActionClass17Sweep as scenario


ROOT = Path(__file__).resolve().parents[3]


def check():
    original_memory = scenario.RecordedBanks
    observations = []
    reports = ROOT / 'Tools/Disasm/Reports'
    shared_report = reports / 'ActionClass17SweepVerification.json'
    retained_report = shared_report.read_bytes()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    payloads = {}
    for slot in (17, 20, 21, 24):
        entry = next(row for row in manifest['entries'] if row['slot'] == slot)
        path = entry['path'] + '.bin'
        raw = (ROOT / path).read_bytes()
        assert len(raw) == entry['length']
        assert raw == disk[entry['offset']:entry['offset'] + entry['length']]
        payloads[path] = sha256(raw).hexdigest()

    class ObservedBanks(original_memory):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.field_reads = []
            self.field_writes = []
            self.parent_seed_assignments = 0
            observations.append(self)

        def __getitem__(self, address):
            if isinstance(address, int) and getattr(self, 'recording', False):
                bank = 5 if address < 0x8000 else 2 if address < 0xC000 else self.o7ffd & 7
                offset = address & 0x3FFF
                if bank == 2 and offset in watched:
                    self.field_reads.append(dict(address=address, record=watched[offset]))
            return super().__getitem__(address)

        def __setitem__(self, address, value):
            if isinstance(address, int):
                recording = getattr(self, 'recording', False)
                if address == 0xA712 and not recording:
                    # Подготовка входного класса родителя, исполнение CPU не подменяется.
                    value = 0x12
                    if hasattr(self, 'parent_seed_assignments'):
                        self.parent_seed_assignments += 1
                if recording:
                    bank = 5 if address < 0x8000 else 2 if address < 0xC000 else self.o7ffd & 7
                    offset = address & 0x3FFF
                    if bank == 2 and offset in watched:
                        self.field_writes.append(dict(address=address, record=watched[offset], value=value))
            return super().__setitem__(address, value)

    watched = {0x2100 + 64 * index + 0x11: index for index in range(26)}
    scenario.RecordedBanks = ObservedBanks
    try:
        scenario.main()
        underlying_raw = shared_report.read_bytes()
    finally:
        scenario.RecordedBanks = original_memory
        shared_report.write_bytes(retained_report)
    assert len(observations) == 1
    memory = observations[0]
    assert memory.parent_seed_assignments == 2 * 38144
    assert not memory.field_reads and not memory.field_writes
    underlying = json.loads(underlying_raw)
    assert underlying['passed'] and underlying['total_cases'] == 38144
    assert underlying['maximum_effect_calls_per_sweep'] == 3
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        scenario_producer_sha256=sha256(Path(scenario.__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], original_payload_sha256=payloads,
        underlying_report_sha256=sha256(underlying_raw).hexdigest(),
        underlying_verification=underlying,
        retained_standard_report_sha256=sha256(retained_report).hexdigest(),
        standard_report_restored_byte_for_byte=True,
        dependency_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
            for name in ('CheckActionParameterActivation.py', 'CheckEffects.py', 'ReferenceActionClass17Sweep.py')},
        prepared_parent=dict(address=0xA700, ClassCode=0x12, StateCode=0x0A),
        cases=underlying['total_cases'], paths=underlying['paths'],
        maximum_effect_calls_per_sweep=3, record_byte11_reads=memory.field_reads,
        record_byte11_writes=memory.field_writes, watched_slots=26,
        physical_bank2_upper_aliases_included=True,
        original_effects_bank3_and_object_data_bank4_executed=True,
        full_registers_eight_banks_ports_and_write_multiplicity_compared=True,
        parent_class_seed_changed_before_CPU=True, CPU_writes_or_registers_not_substituted=True,
        field_values_exhaustively_varied=False, all_lists_or_states_proved=False,
        IRQ_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'Class12SweepByte11EffectsVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Класс 12, реальные эффекты State0A:', result['cases'],
          'сценариев, обращений к байту 11 объектных записей нет.')
    return result


if __name__ == '__main__':
    check()
