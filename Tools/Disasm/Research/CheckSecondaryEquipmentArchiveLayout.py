"""Архивные границы второго списка оснащения и их отличие от Awakenv02.

Документация: ../../../Docs/SecondaryEquipmentRows.md#машинные-формы-печати-и-прокрутки
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from CheckControlsArchivedHyperEffect import read_entry
from CheckMissionOfferArchivePresence import iter_packed_streams
from CheckStationFlightCycle import ENTRIES
from ProbeShipPreviewCallbacks import Fixture, ROOT, make_context, payload, put
from skoolkit.simutils import H, L


QUANTITIES = 0x98F6
NAMES = 0xF066
QUANTITY_READ = 0x729D


def section(source, first, last):
    lines = source.split(b'\r')
    start = lines.index(first)
    return lines[start + 1:lines.index(last, start + 1)]


def read_declarations(disk):
    _, data, _ = read_entry(disk, b'DATA_M  a')
    _, text, _ = read_entry(disk, b'DATAT   a')
    _, lang, _ = read_entry(disk, b'LANG    a')
    _, scenario, _ = read_entry(disk, b'C_SCENARt')
    quantity_lines = section(data, b'WSKMI', b'ORDER')
    values = [int(match[1].replace(b'#', b'0x'), 0) for line in quantity_lines
              if (match := re.fullmatch(rb'\x06\x8c\x05g\x06\x83(#?[A-F0-9]+)(?:;.*)?', line))]
    assert values[:15] == [0, 0, 0] + [255] * 11 + [128]
    names = [match[1] for line in section(text, b'TWSKM1', b'TMISS1')
             if (match := re.fullmatch(rb' \x05gCR,"([^"]+)"(?:,ET)?', line))]
    assert len(names) == 14 and names[0] == 'Топливо СМРП'.encode('cp866')
    assert b'WSKMI' in b'\r'.join(section(lang, b'U_WSKM', b'U_SHIP'))
    assert b'\r?X=7:{\r' in scenario and b'\r?X=8:{\r' in scenario
    assert b'\r=i+1,=c-I.c,T,^\r' in scenario and b'\r=i-1,=c+I.c,T,^\r' in scenario
    return bytes(values[:15]), names


def check_lang_reader(disk):
    origin, archived, _ = read_entry(disk, b'LANG    C')
    current = payload(5)
    assert origin == 0xC000
    assert archived[0x1EC:0x1FD] == current[0x1EC:0x1FD] and current[0x1FC] == 0x11
    assert archived[0x1FF:0x201] == current[0x1FF:0x201] == b'\x18\xDA'
    assert int.from_bytes(archived[0x1FD:0x1FF], 'little') == 0x98AE
    assert int.from_bytes(current[0x1FD:0x1FF], 'little') == QUANTITIES
    return dict(entry=0xC1EC, load_base=0xC1FC, archived_base=0x98AE,
                current_base=QUANTITIES, instructions_match_except_base=True)


def check_archived_interface(disk, station):
    def lines(name):
        return read_entry(disk, name)[1].split(b'\r')

    objects = lines(b'OBJECT  a')
    word = b'\x06\x8c\x05h\x06\x83'
    byte = b'\x06\x8c\x05g\x06\x83'
    assert objects[96:102] == [
        word + b'0,0', byte + b'%01000000', byte + b'6', word + b'BWSKM',
        word + b'#141A,#0306', word + b'BWSKM_,0']
    assert objects[462:467] == [
        byte + b'%00000001', byte + b'7', word + b'WWSKM',
        word + b'#0000,#1019', word + b'WWSKM_,0']
    assert objects[550] == word + b'BWSKM_'

    open_panel = lines(b'OBR2    a')
    assert open_panel[768] == b'BWSKM'
    assert open_panel[779:781] == [
        b'\x06\x8c\x05 \x06\x83\x03\x8c,WWSKM_', b'\x06\x8c\x053\x06\x83NEWOBJ']
    print_rows = lines(b'OBR     a')
    assert print_rows[1733] == b'WWSKM_'
    assert print_rows[1746:1748] == [b'DWSKM3', b'\x06\x8c\x054 DWSKM1']
    assert print_rows[1752] == b'DWSKM1'
    load_hl = b'\x06\x8c\x05 \x06\x83\x03\x8c,'
    archived_inputs = (b'CENS1', b'SKIMMER', b'SKMARM', b'TONSS', b'WSKMI', b'TWSKM1')
    assert [print_rows[index] for index in (1755, 1759, 1761, 1763, 1765)] == [
        load_hl + name for name in archived_inputs if name != b'SKIMMER']
    assert print_rows[1757] == b'\x06\x8c\x05 \x06\x83\x03~,(SKIMMER)'
    assert print_rows[1766] == b'\x06\x8c\x053\x06\x83W_K9'

    records = [station[offset:offset + 16] for offset in range(0x90FD, 0x93DD, 16)]
    assert len(records) == 46
    assert not any(row[8:12] == bytes.fromhex('1A140603') for row in records)
    assert records[6] == bytes.fromhex('000000004005BB7D0F140603E17D0000')
    assert records[38] == bytes.fromhex('00000000010672710000191027720000')
    assert station[0x16AF:0x16CA] == bytes.fromhex(
        'EB21D495E53A4A98F5218494E5213296E521F698E52166F0C36472')
    return dict(archived_button='BWSKM', archived_button_draw='BWSKM_', archived_button_caption=6,
                archived_button_bounds=[26, 20, 6, 3], archived_panel_event='WWSKM',
                archived_panel_draw='WWSKM_', archived_panel_caption=7,
                archived_renderer_chain=['WWSKM_', 'DWSKM3', 'DWSKM1', 'W_K9'],
                archived_renderer_inputs=[name.decode('ascii') for name in archived_inputs],
                current_renderer=0x7403, current_renderer_name_stream=NAMES,
                current_original_interface_records=len(records), archived_button_geometry_present=False,
                current_ship_equipment_button=6, current_ship_equipment_panel=38)


def check_marker(archived):
    _, _, base = make_context()
    station = payload(4)
    assert station[0x38F6:0x3905] == bytes([255]) * 14 + b'\x50'
    profiles = []
    for top in range(14):
        for restored_marker in (False, True):
            fixture = Fixture(base)
            memory, registers = fixture.memory, fixture.sim.registers
            assert bytes(memory[NAMES:0xF0B1]) == station[0x9066:0x90B1]
            if restored_marker:
                put(memory, QUANTITIES, archived)
            put(memory, 0x737D, (top, 0))
            reads = []

            def observe(_, pc):
                if pc == QUANTITY_READ:
                    address = registers[H] * 256 + registers[L]
                    reads.append((address, memory[address]))

            fixture.run(0x73DE, observe)
            assert fixture.wakes == 1 and (memory[0xAEB3], memory[0xAEAB]) == (252, 245)
            count = 15 - top if restored_marker else 21
            assert len(reads) == memory[0x73D9] == count
            assert [address for address, _ in reads] == list(range(QUANTITIES + top, QUANTITIES + top + count))
            if restored_marker:
                assert reads[-1] == (0x9904, 0x80)
            else:
                assert (0x9904, 0x50) in reads and (0x9905, 0xFF) in reads
            profiles.append(dict(top_row=top, archived_quantity_bytes_restored=restored_marker,
                                 read_count=count, last_read=reads[-1]))
    return profiles


def inspect_machine_copies(archive_directory, station):
    patterns = {
        'quantity_printer': re.compile(
            rb'\xEB\x21..\xE5\x3A..\xF5\x21..\xE5\x21..\xE5\x21..\xE5\x21..\xC3..', re.S),
        'scroll_callback_setup': re.compile(
            rb'\xED\x5B(..)\x3A\1\xCD..\x3E\xFF\x32\1\x21..\x22..'
            rb'\x21\x0D\x00\x22..\x3E\x18\x21..\xCD..\x22..\xC9', re.S),
    }
    assert station[0x160A] == 0xC9
    expected_offsets = {'quantity_printer': 0x16AF, 'scroll_callback_setup': 0x160B}
    for kind, offset in expected_offsets.items():
        assert [match.start() for match in patterns[kind].finditer(station)] == [offset]

    original = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    images = [('original.trd', original)]
    for path in sorted(archive_directory.glob('*.zip')):
        with ZipFile(path) as archive:
            images.extend((name, archive.read(name)) for name in archive.namelist()
                          if name.lower().endswith(('.scl', '.trd')))
    scans = []
    for name, image in images:
        streams = list(iter_packed_streams(image))
        matches = []
        for offset, codec, data in [(None, None, image), *streams]:
            found = {kind: [match.start() for match in pattern.finditer(data)]
                     for kind, pattern in patterns.items()}
            if any(found.values()):
                matches.append(dict(packed_offset=offset, codec=codec, matches=found))
        scans.append(dict(image=name, sha256=sha256(image).hexdigest(),
                          decoded_streams=len(streams), matches=matches))
    assert len(scans) == 12 and sum(item['decoded_streams'] for item in scans) == 144
    assert [row['image'] for row in scans if row['matches']] == ['original.trd', 'AWAK_SDC.SCL']
    for row, base in ((scans[0], ENTRIES[4]['offset']),
                      (next(item for item in scans if item['image'] == 'AWAK_SDC.SCL'), 0x2E91)):
        assert row['matches'] == [dict(packed_offset=None, codec=None,
                                     matches={kind: [base + offset] for kind, offset in expected_offsets.items()})]
    return dict(scans=scans, prior_station_instruction_PC=0x735E, prior_station_instruction_hex='c9',
                addresses_variable=True, other_machine_implementations_excluded=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source_archive', type=Path)
    args = parser.parse_args()
    with ZipFile(args.source_archive) as archive:
        disk = archive.read('awk6.trd')
    quantities, names = read_declarations(disk)
    station = payload(4)
    fuel = b'\r' + names[0] + b'\n'
    delivery = 'Доставка грузов ко времени'.encode('cp866')
    assert station[0x9066:0x90B1].startswith(fuel + delivery + b'\r')
    assert not any(name in station[0x9066:0x90B1] for name in names[1:])
    report = dict(passed=True, archive_sha256=sha256(args.source_archive.read_bytes()).hexdigest(),
                  member='awk6.trd', authored_count='DATA_M.a:WSKMI', authored_text='DATAT.a:TWSKM1',
                  authored_quantities=quantities.hex(), authored_names=[name.decode('cp866') for name in names],
                  original_text_address=NAMES, original_quantity_address=QUANTITIES,
                  original_marker_byte=station[0x3904], original_text_names_present=1,
                  original_has_delivery_after_fuel=True, authored_trade_events=[7, 8],
                  lang_reader=check_lang_reader(disk),
                  archived_interface=check_archived_interface(disk, station),
                  machine_copies=inspect_machine_copies(args.source_archive.parent, station),
                  profiles=check_marker(quantities), native_execution=False, assembly_executed=False)
    (ROOT / 'Tools/Disasm/Reports/SecondaryEquipmentArchiveLayoutVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Сверены WSKMI, TWSKM1 и 28 исполнений исходного печатателя.')


if __name__ == '__main__':
    main()
