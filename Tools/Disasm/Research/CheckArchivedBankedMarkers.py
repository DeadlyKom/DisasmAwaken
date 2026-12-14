"""Primary и Selected после входа в исходную банковую карту AWAKEN_D.

Документация: ../../../Docs/MapMarkerSprites.md#маркеры-после-открытия-банковой-карты
"""
import json
from hashlib import sha256
from zipfile import ZipFile

from CheckControlsAuthorDemoHyperJump import CONTROL, CONTROL0, MAIN, OBJECTS, initialize, unpack
from CheckScreenUpdate import PortTrace
from CheckStationFlightCycle import DISK, ROOT, payload
from skoolkit.simutils import HALT, IFF, PC, SP, T


def verify():
    folder = ROOT / 'Tools/Disasm/Research'
    archive_path = folder / 'References/AuthorArchives/ArchiveAwakenAuthor.zip'
    with ZipFile(archive_path) as archive:
        scl = archive.read('AWAKEN_D.SCL')
    basic = (folder / 'vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (folder / 'Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    station = unpack(scl, 0x1C836)
    map_image = unpack(scl, OBJECTS)
    context = station[0xBA4F - 0x6A00:0xBC4F - 0x6A00]
    flight, auxiliary, control = (unpack(scl, offset) for offset in (MAIN, CONTROL0, CONTROL))
    packed_map = scl[OBJECTS:OBJECTS + 0x3400]
    cpu, loader_ports = initialize(scl, flight, auxiliary, control, packed_map, basic, dos,
                                   station_context=context)
    assert len(loader_ports.attempts) == 101
    memory = cpu.memory
    entries = {0xCD9C: ('Primary', 0xC92A), 0xD7DC: ('Selected', 0xC8AA)}
    original_map = payload(7)
    marker_bytes = original_map[0xDC3:0xE43] + original_map[0xFC3:0x1043]
    assert map_image[0x8AA:0x9AA] == marker_bytes

    reads = []
    events = []
    pressed_rows = []
    active = False

    class ObservedMemory(type(memory)):
        def __getitem__(self, address):
            value = super().__getitem__(address)
            if active and isinstance(address, int) and 0xC8AA <= address < 0xC9AA and self.o7ffd & 7 == 1:
                reads.append((cpu.registers[PC], address, value))
            return value

    class MapPorts(PortTrace):
        def read_port(self, registers, port):
            if port == 0xFFFD:
                return self.ay[self.outfffd & 15]
            assert port & 255 == 0xFE, hex(port)
            if port == 0xFDFE:
                pressed_rows.append(registers[PC])
                return 0xFE
            return 0xFF

    memory.__class__ = ObservedMemory
    cpu.set_tracer(MapPorts(cpu))
    registers = cpu.registers
    registers[PC] = 0x9F81
    irq_count = 0
    profile = None
    for step in range(600000):
        pc = registers[PC]
        if profile and pc == profile['return_address'] and registers[SP] == profile['entry_sp'] + 2:
            profile['reads'] = reads[profile.pop('first_read'):]
            events.append(profile)
            profile = None
        if pc == 0xD0CB:
            break
        if pc in entries and memory.o7ffd & 7 == 1:
            assert profile is None
            name, base = entries[pc]
            sp = registers[SP]
            profile = dict(marker=name, entry=pc, base=base, entry_sp=sp,
                           return_address=int.from_bytes(bytes(memory[sp:sp + 2]), 'little'),
                           physical_bank=1, first_read=len(reads), memory_page=memory.o7ffd)
            assert bytes(memory[0xC8AA:0xC9AA]) == marker_bytes
        if registers[HALT]:
            assert registers[IFF] and pc == 0xF3E3
            registers[T] = (registers[T] // cpu.frame_duration + 1) * cpu.frame_duration
            cpu.run()
            assert not registers[HALT] and cpu.accept_interrupt(registers, memory, pc)
            irq_count += 1
        else:
            active = profile is not None
            cpu.run()
            active = False
    else:
        raise AssertionError('Банковая карта не дошла до возврата выбранного маркера')
    assert profile is None and [row['marker'] for row in events] == ['Primary', 'Selected']
    assert 0xCAF2 in pressed_rows and irq_count == 9
    for row, expected_page in zip(events, (0x19, 0x11), strict=True):
        base = row['base']
        assert row['memory_page'] == expected_page
        assert [address for _, address, _ in row['reads']] == list(range(base + 5 * 16, base + 5 * 16 + 14))
        for _, address, value in row['reads']:
            assert value == map_image[address - 0xC000]
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                scl_sha256=sha256(scl).hexdigest(), decoded_map_sha256=sha256(map_image).hexdigest(),
                packed_bank=6, executable_bank=1, archive_boot_sectors=len(loader_ports.attempts),
                station_context_from_original_archived_STAT_C=True, map_wrapper=0x9F81,
                original_map_opening_and_cursor_key_executed=True, scheduled_ROM_interrupts=irq_count,
                keyboard_reads_with_A_pressed=pressed_rows, calls=events,
                no_eighth_pair_reads_in_observed_calls=True, dispatcher_before_map_wrapper_not_executed=True,
                current_KARTA_tail_global_use_proved=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = verify()
    path = ROOT / 'Tools/Disasm/Reports/ArchivedBankedMarkerCallsVerification.json'
    path.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print('Проверены вызовы Primary и Selected после загрузки и открытия архивной карты.')
