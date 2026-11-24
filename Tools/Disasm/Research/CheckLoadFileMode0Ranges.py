"""Секторные чтения пяти исходных запросов LoadFile с A=0.

Документация: ../../../Docs/ArchiveMenuHandoff.md#секторные-границы-loadfile-при-a0
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckBasicIntroDiskRead import FileReadPorts, prepare_memory
from CheckControlsLegacySectorRead import run_with_rom
from CheckMusic import PC, SP, Simulator
from skoolkit.simutils import H, L


ROOT = Path(__file__).resolve().parents[3]
ROM_PATHS = (
    'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom',
    'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom',
)
# Начало исходной копии ключа, ожидаемая точка возврата и наличие PUSH перед JP.
CONTEXTS = {
    ('Action', 0x4231): (0x4220, 0x4234, False),
    ('Controls', 0x402E): (0x4019, 0x6300, True),
    ('Controls', 0x421C): (0x420B, 0x421F, False),
    ('StationExit', 0x4233): (0x4222, 0x4236, False),
    ('StationFinalExit', 0x4059): (0x4044, 0x6000, True),
}


class ReadDestinations(FileReadPorts):
    """Фиксирует адрес первого байта каждого физического чтения."""

    def __init__(self, cylinder):
        super().__init__(cylinder)
        self.read_destinations = []

    def read_port(self, registers, port, offset=0):
        if port & 255 == 0x7F and self.commands[-1:] == [0x80] and not self.cursor:
            self.read_destinations.append((self.attempts[-1], registers[H] * 256 + registers[L]))
        return super().read_port(registers, port, offset)


class ScratchWrites(bytearray):
    """Отделяет запись сектора от последующего изменения буфера служебным кодом ROM."""

    ports = None

    def __setitem__(self, key, value):
        if (isinstance(key, int) and 0x5D25 <= key < 0x5E25 and self.ports is not None
                and self.ports.attempts[-1:] == [self.watched_sector]
                and self.ports.commands[-1:] == [0x80] and self.ports.cursor):
            self.writes.append((key, value))
        return super().__setitem__(key, value)


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    inventory_bytes = (reports / 'TrDosCallSitesInspection.json').read_bytes()
    inventory = json.loads(inventory_bytes)
    producer = ROOT / 'Tools/Disasm/Research/InspectTrDosCallSites.py'
    assert inventory['passed'] and inventory['original_disk_sha256'] == manifest['sha256']
    assert inventory['producer_sha256'] == sha256(producer.read_bytes()).hexdigest()
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    assert sha256(flow_bytes).hexdigest() == inventory['control_flow_sha256']
    flow = json.loads(flow_bytes)
    contexts = [row for row in inventory['LoadFile_key_and_mode_origins']['direct_local_key_sites']
                if row['A'] == 0]
    assert {(row['phase'], row['PC']) for row in contexts} == set(CONTEXTS)
    basic, dos = [(ROOT / path).read_bytes() for path in ROM_PATHS]
    assert sha256(basic).hexdigest() == '8d93c3342321e9d1e51d60afcd7d15f6a7afd978c231b43435a7c0757c60b9a3'
    assert sha256(dos).hexdigest() == 'e21d37271d087eab5ef8f88d8f3a58c8c19da1fa857b9790eaa974b231db9e13'
    archive_start = min(row['start'] for row in inventory['early_direct_sector_ranges']['archived_allocations'])
    profiles = []
    for context in contexts:
        start, stop, pushed = CONTEXTS[context['phase'], context['PC']]
        group = next(group for group in flow if group['name'] == context['phase'])
        code = [row for row in group['instructions'] if start <= row['address'] <= context['PC']]
        assert code[0]['address'] == start and code[-1]['address'] == context['PC']
        assert all(a['address'] + len(bytes.fromhex(a['hex'])) == b['address']
                   for a, b in zip(code, code[1:]))
        entry = entries[context['matched_catalog_slot']]
        destination = entry['parameter']
        assert destination == 0x6000
        # Расчёт чтений полных блоков и заключительного сектора служебного буфера.
        full, remainder = divmod(entry['length'], 256)
        first = entry['offset'] // 256
        sectors = [(index // 16, index % 16 + 1) for index in range(first, first + full + 1)]
        destinations = [destination + index * 256 for index in range(full)] + [0x5D25]
        for cylinder, fill in ((0, 0xA5), (entry['first_track'] // 2, 0x5A)):
            memory = ScratchWrites(prepare_memory(basic))
            memory.watched_sector = sectors[-1]
            memory.writes = []
            memory[0x5D06] = 9
            # Подготовка системного стека и окна загрузки, предшествующий игровой путь здесь не исполняется.
            stack = 0x5FFF
            end = destination + entry['length']
            memory[destination:0x10000] = bytes((fill,)) * (0x10000 - destination)
            for row in code:
                raw = bytes.fromhex(row['hex'])
                offset = entries[row['slot']]['offset'] + row['offset']
                assert disk[offset:offset + len(raw)] == raw
                memory[row['address']:row['address'] + len(raw)] = raw
            key = bytes.fromhex(context['key_hex'])
            offset = context['key_disk_offset']
            assert disk[offset:offset + 9] == key
            address = context['key_address']
            memory[address:address + 9] = key
            cpu = Simulator(memory, {'SP': stack, 'PC': start, 'IY': 0x5C3A})
            ports = ReadDestinations(cylinder)
            memory.ports = ports
            cpu.set_tracer(ports)

            def set_rom(image):
                memory[:16384] = image

            # Выполнение оригинальных инструкций и ROM до фактического возврата службы.
            run_with_rom(cpu, basic, dos, set_rom, stop, step_limit=2000000)
            data = [(sector, address) for sector, address in ports.read_destinations if sector[0] != 0]
            catalog = [(sector, address) for sector, address in ports.read_destinations if sector[0] == 0]
            assert data == list(zip(sectors, destinations)), (context['phase'], data[-3:])
            assert catalog and all(1 <= sector[1] <= 16 and address == 0x5D25 for sector, address in catalog)
            assert bytes(memory[destination:end]) == disk[entry['offset']:entry['offset'] + entry['length']]
            assert bytes(memory[end:0x10000]) == bytes((fill,)) * (0x10000 - end)
            scratch_offset = (first + full) * 256
            expected_writes = [(0x5D25 + n, value) for n, value in enumerate(
                disk[scratch_offset:scratch_offset + 256])]
            assert memory.writes[:256] == expected_writes, (context['phase'], memory.writes[:8])
            assert memory.writes[256:] == [(0x5D3B, 0x80)] + [(address, 0) for address in range(0x5D25, 0x5D3F)]
            final_scratch_changes = [(0x5D25 + n, before, after) for n, (before, after) in enumerate(zip(
                disk[scratch_offset:scratch_offset + 256], memory[0x5D25:0x5E25])) if before != after]
            assert cpu.registers[PC] == stop and cpu.registers[SP] == stack
            assert scratch_offset + 256 <= archive_start
            profiles.append(dict(phase=context['phase'], call_PC=context['PC'], slot=entry['slot'],
                name=entry['name'], initial_cylinder=cylinder, fill=fill,
                initial_PC=start, return_PC=stop, initial_SP=stack, final_SP=cpu.registers[SP],
                return_address_pushed_by_game=pushed, catalog_reads=catalog,
                data_reads=data, logical_length=entry['length'], full_sectors_to_destination=full,
                final_sector_bytes_copied_from_scratch=remainder,
                extra_sector_after_allocation=remainder == 0,
                scratch_sector_256_original_byte_writes_verified=True,
                scratch_post_read_writes=memory.writes[256:],
                scratch_changed_bytes_at_return=final_scratch_changes,
                scratch_disk_offset=scratch_offset, disk_start=entry['offset'],
                disk_end_exclusive=scratch_offset + 256, archive_allocation_intersection=False))
    assert len(profiles) == 10
    dependencies = ['CheckBasicIntroDiskRead.py', 'CheckControlsLegacySectorRead.py', 'CheckMusic.py']
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], inventory_sha256=sha256(inventory_bytes).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        imported_harness_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
                                 for name in dependencies},
        ROM_sha256=[sha256(image).hexdigest() for image in (basic, dos)],
        profiles=profiles, registered_A0_contexts=5, CPU_profiles_executed=10,
        original_key_setup_and_ROM_executed=True, disk_calls_substituted=False,
        modelled_FDC=True, fixed_RAM_window_and_system_stack_fixture=True,
        previous_game_path_and_page_selection_executed=False,
        original_catalog_required=True, interrupts_injected=False,
        all_game_paths_or_mutated_catalog_proved=False, global_archive_nonuse_proved=False,
        assembly_executed=False, native_execution=False)
    (reports / 'LoadFileMode0RangesVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('LoadFile A=0: пять контекстов, десять ROM-профилей, конечный сектор проверен отдельно.')
    return result


if __name__ == '__main__':
    check()
