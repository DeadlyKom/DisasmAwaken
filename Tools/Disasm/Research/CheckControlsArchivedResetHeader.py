"""Сверяет объявление NDATA и изменённый заголовок нынешнего CONTROL."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from CheckControlsArchivedHyperEffect import compare_reset_context, read_entry
from CheckControlsTemporaryModule import RecordedBanks
from CheckIntro import ROOT
from CheckMusic import PC, Simulator, get_registers
from CheckScreenUpdate import put


RESOURCES = (
    (0x148, 0x150, 'Source/Controls/Resources/LegacyResetRevisedHeader.bin',
     'CONTROL_LEGACY_RESET_REVISED_HEADER',
     'Изменённая часть заголовка исходного NDATA, потребители полей не установлены'),
)


def authored_reset_bytes(source):
    lines = source.split(b'\r')
    start, end = lines.index(b'NDATA'), lines.index(b'RETSTT')
    raw = bytearray()
    for line in filter(None, lines[start + 1:end]):
        declaration = re.fullmatch(rb'\x06\x8c\x05([ghi])\x06\x83([#\dA-F,]+)(?:;.*)?', line)
        assert declaration, line
        kind, values = declaration.groups()
        numbers = [int(v[1:], 16) if v.startswith(b'#') else int(v) for v in values.split(b',')]
        if kind == b'i':
            assert len(numbers) == 1
            raw.extend(bytes(numbers[0]))
        else:
            width = 1 if kind == b'g' else 2
            for number in numbers:
                raw.extend(number.to_bytes(width, 'little'))
    return bytes(raw)


def check_archived_copy(old_control, origin, authored_size):
    start = origin + 0x20F
    target = 0x9BBD
    data = old_control[0x138:0x338]
    assert len(data) == 512
    assert old_control[0x20F:0x21C] == bytes.fromhex('D9 21 4B E1 11 BD 9B 01 00 02 ED B0 D9')
    memory = RecordedBanks(banks=[bytearray(0x4000) for _ in range(8)], out7ffd=0x11)
    put(memory, origin, old_control)
    put(memory, target - 1, b'\xA5' * 514)
    cpu = Simulator(memory)
    cpu.registers[:] = get_registers({'PC': start, 'SP': 0x5FF0}, None, False)
    cpu.run(start, start + 13)
    assert cpu.registers[PC] == start + 13
    assert bytes(memory[target:target + 512]) == data
    assert memory[target - 1] == memory[target + 512] == 0xA5
    assert bytes(memory[target + authored_size:target + authored_size + 13]) == old_control[0x20F:0x21C]
    return dict(archived_copy_entry=start, archived_copy_destination=target, archived_copy_bytes=512,
                authored_data_bytes=authored_size, bytes_copied_after_authored_data=512 - authored_size,
                copy_instructions_in_destination=True)


def inspect_version_matches(archive_path):
    """Точный поиск изменённого заголовка и шаблона во всех байтах известных дисков.

    Документация: ../../../Docs/ControlsTemporaryModule.md#поиск-точной-копии-изменённого-заголовка
    """
    archive_path = Path(archive_path)
    archive_bytes = archive_path.read_bytes()
    digest = sha256(archive_bytes).hexdigest()
    assert digest == 'd3a9efb3b7d4dbd9a2c44f5ed4d43801723a2a9f6393e7266c7ebb57c6c3647b'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert len(disk) == manifest['size'] and sha256(disk).hexdigest() == manifest['sha256']
    origin, control, _ = read_entry(disk, b'CONTROL C')
    assert origin == 0xDADE
    template = control[0x13B:0x1BD]
    header = control[0x148:0x150]
    assert len(template) == 130 and header == bytes.fromhex('06 FF 00 00 D0 07 00 32')
    assert header == (ROOT / RESOURCES[0][2]).read_bytes()

    def occurrences(blob, needle):
        result = []
        start = 0
        while (position := blob.find(needle, start)) >= 0:
            result.append(position)
            start = position + 1
        return result

    # Проверка работы поиска, включая совпадения на соседних позициях.
    assert occurrences(b'aaaa', b'aa') == [0, 1, 2]
    assert occurrences(header, header) == occurrences(template, template) == [0]
    scans = []
    with ZipFile(archive_path) as archive:
        members = sorted(name for name in archive.namelist() if name.lower().endswith('.trd'))
        assert members == ['awk1.trd', 'awk2.trd', 'awk3.trd', 'awk4.trd', 'awk5.trd', 'awk6.trd']
        for name in members:
            image = archive.read(name)
            assert len(image) == 655360
            scans.append(dict(member=name, bytes=len(image), sha256=sha256(image).hexdigest(),
                              header_matches=occurrences(image, header),
                              template_matches=occurrences(image, template)))
    # Положительный контроль на оригинале, сравниваются также реальные смещения CONTROL.
    entry = next(row for row in manifest['entries'] if row['slot'] == 23)
    original_headers = occurrences(disk, header)
    original_templates = occurrences(disk, template)
    assert entry['offset'] + 0x148 in original_headers
    assert entry['offset'] + 0x13B in original_templates
    return dict(passed=True, method='overlapping_exact_byte_search_in_complete_original_and_six_archived_disks',
                original_disk_sha256=manifest['sha256'], archive_sha256=digest,
                header_file_range=[0x148, 0x150], header_hex=header.hex(),
                template_file_range=[0x13B, 0x1BD], template_sha256=sha256(template).hexdigest(),
                original_header_disk_offsets=original_headers,
                original_template_disk_offsets=original_templates, archived_disks=scans,
                archived_header_matches=sum(len(row['header_matches']) for row in scans),
                archived_template_matches=sum(len(row['template_matches']) for row in scans),
                directory_deleted_and_unallocated_bytes_scanned=True,
                missing_exact_copy_does_not_prove_unused=True,
                field_semantics_proved=False, compressed_or_generated_copies_excluded=False,
                runtime_consumers_proved=False, CPU_execution=False,
                assembly_executed=False, native_execution=False)


def check_archived_station_keys(station, origin):
    """Исполняет обращения к первым 13 байтам архивного блока."""
    from skoolkit.simutils import B, C, D, E, F, SP

    starts = {
        0x80E4: '2A57BA 22FBE6 2A59BA 22F8E6',
        0x8182: 'ED5B53BA ED4B55BA',
        0xD6E9: '3A5CBA 325BBA',
        0xE412: ('F5 2A57BA ED5357BA A7 ED52 3E01 2001 3D ED5BF8E6'
                 ' 2A59BA ED5359BA A7 ED52 2807 3E01 325CBA 1803 A7 20F6'
                 ' F1 CAE6DB C3EDDA'),
        0x9A0A: ('3E00 3C 320B9A FE28 D8 AF 320B9A 2A51BA'
                 ' 7D C601 27 6F 7C CE00 27 67 2251BA EB 2A4FBA'
                 ' 7D CE00 27 6F 7C CE00 27 67 224FBA'),
    }
    for pc, spelling in starts.items():
        raw = bytes.fromhex(spelling)
        assert station[pc - origin:pc - origin + len(raw)] == raw

    memory = bytearray(origin) + bytearray(station)
    memory.extend(bytes(0x10000 - len(memory)))
    cpu = Simulator(memory)

    def run(pc, stops, **registers):
        cpu.registers[:] = get_registers(dict(PC=pc, SP=0x5FFE, **registers), None, False)
        for _ in range(40):
            if cpu.registers[PC] in stops:
                registers = cpu.registers
                assert registers[SP] == 0x5FFE
                return dict(pc=registers[PC], de=256 * registers[D] + registers[E],
                            bc=256 * registers[B] + registers[C], f=registers[F])
            cpu.run()
        raise AssertionError((pc, stops))

    def word(address, value):
        memory[address:address + 2] = value.to_bytes(2, 'little')

    initial = bytes(memory[0xBA4F:0xBA5D])
    key_cases = 0
    for first_change, second_change in ((False, False), (True, False), (False, True), (True, True)):
        current = (0x4B38, 0x4AF3)
        selected = (0x3102, 0xFFFE)
        replacement = (selected[0] ^ first_change, selected[1] ^ second_change)
        expected_key = b''.join(value.to_bytes(2, 'little') for value in replacement)
        for index in range(2):
            word(0xBA53 + 2 * index, current[index])
            word(0xBA57 + 2 * index, selected[index])
        run(0x80E4, {0x80F0})
        assert memory[0xE6FB:0xE6FD] == selected[0].to_bytes(2, 'little')
        assert memory[0xE6F8:0xE6FA] == selected[1].to_bytes(2, 'little')
        result = run(0x8182, {0x818A})
        assert (result['de'], result['bc']) == current
        for flags, continuation in ((0, 0xDAED), (0x40, 0xDBE6)):
            for planet in range(256):
                word(0xBA57, selected[0])
                word(0xBA59, selected[1])
                word(0xE6F8, replacement[1])
                memory[0xBA5B:0xBA5D] = bytes((0xA9, planet))
                result = run(0xE412, {0xDAED, 0xDBE6}, DE=replacement[0], AF=0x9C00 | flags)
                assert result['pc'] == continuation and result['f'] == flags
                assert memory[0xBA53:0xBA57] == b'\x38\x4B\xF3\x4A'
                assert memory[0xBA57:0xBA5B] == expected_key
                expected = 1 if first_change or second_change else planet
                assert memory[0xBA5B:0xBA5D] == bytes((0xA9, expected))
                run(0xD6E9, {0xD6EF})
                assert memory[0xBA5B:0xBA5D] == bytes((expected, expected))
                assert memory[0xBA4F:0xBA53] == initial[:4]
                key_cases += 1
    assert key_cases == 2048
    return dict(cases=key_cases, archived_initial_prefix=initial.hex(),
                instruction_spans={hex(pc): spelling for pc, spelling in starts.items()},
                clock_offsets=[0, 1, 2, 3], current_key_offsets=[4, 5, 6, 7],
                selected_key_offsets=[8, 9, 10, 11], current_planet_offset=12,
                selected_planet_offset=13, complete_map_route_executed=False)


def inspect_template_lineage():
    """Поиск NDATA по общим краям и проверка живого архивного экземпляра.

    Документация: ../../../Docs/ControlsTemporaryModule.md#общий-шаблон-ndata
    """
    from CheckArchivedDeliveryOrder import ORIGIN, PACKED, export_accepted_order
    from CheckMissionOfferArchivePresence import find_all, iter_packed_streams
    from CheckStationFlightCycle import DISK

    folder = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    archives = json.loads((folder / 'Manifest.json').read_bytes())['archives']
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(DISK).hexdigest() == manifest['sha256']
    origin, control, _ = read_entry(DISK, b'CONTROL C')
    shift = 0x13B
    template = control[shift:shift + 130]
    edited = template[13:21]
    assert origin == 0xDADE and edited == (ROOT / RESOURCES[0][2]).read_bytes()

    def scan(name, stream_offset, codec, data):
        hits = []
        for offset in find_all(data, template[:12]):
            candidate = data[offset:offset + 130]
            if candidate[21:] == template[21:]:
                hits.append(dict(image=name, stream_offset=stream_offset, codec=codec,
                                 offset=offset, edited_area_hex=candidate[12:21].hex()))
        return hits

    images = [('original.trd', DISK)]
    for row in archives:
        archive_path = ROOT / row['path']
        assert sha256(archive_path.read_bytes()).hexdigest() == row['sha256']
        with ZipFile(archive_path) as bundle:
            for member in row['members']:
                name = member['name']
                if name.lower().endswith(('.scl', '.trd')):
                    blob = bundle.read(name)
                    assert sha256(blob).hexdigest() == member['sha256']
                    images.append((name, blob))

    hits, exact, inventories = [], [], []
    station = None
    for name, blob in images:
        streams = list(iter_packed_streams(blob))
        inventories.append(dict(image=name, sha256=sha256(blob).hexdigest(), decoded_streams=len(streams)))
        for stream_offset, codec, data in [(None, 'raw', blob), *streams]:
            hits.extend(scan(name, stream_offset, codec, data))
            exact.extend(dict(image=name, stream_offset=stream_offset, offset=offset)
                         for offset in find_all(data, edited))
            if name == 'AWAKEN_D.SCL' and stream_offset == PACKED:
                station = data
    assert len(images) == 12 and sum(row['decoded_streams'] for row in inventories) == 144
    assert [(row['image'], row['stream_offset'], row['offset']) for row in hits] == [
        ('original.trd', None, 0x4D03B),
        ('AWAKEN_D.SCL', 0x10B36, 0xEA), ('AWAKEN_D.SCL', PACKED, 0x504F),
        ('AWAKEN_D.SCL', 0x29533, 0x32B1), ('AWAKEN_D.SCL', 0x2C633, 9),
        ('AWAK_SDC.SCL', None, 0x3B0CC), ('awk1.trd', None, 0x88538),
        ('CITY53.SCL', 0x21DDB, 0xEA), ('CITY53.SCL', 0x3A7EE, 0x32B1),
        ('CITY53.SCL', 0x3D8EE, 9),
    ]
    assert [(row['image'], row['stream_offset'], row['offset']) for row in exact] == [
        ('original.trd', None, 0x4D048), ('AWAK_SDC.SCL', None, 0x3B0D9)]
    assert {row['edited_area_hex'] for row in hits} == {
        '0006ff0000d0070032', '0101ffff00409c0000', '0101ffff20e8fd0000'}

    # Полностью сверяется секторная запись CONTROL, содержащая точную копию.
    scl = dict(images)['AWAK_SDC.SCL']
    assert scl[:8] == b'SINCLAIR' and int.from_bytes(scl[-4:], 'little') == sum(scl[:-4])
    index = 20
    header = 9 + index * 14
    start = 9 + 14 * scl[8] + 256 * sum(scl[22:header + 13:14])
    current = next(row for row in manifest['entries'] if row['slot'] == 23)
    size = 256 * scl[header + 13]
    assert scl[header:header + 14] == DISK[23 * 16:23 * 16 + 14]
    assert start + shift == 0x3B0CC and scl[start:start + size] == DISK[current['offset']:current['offset'] + size]

    # Это рабочий станционный блок в старой версии, копирование идёт от его начала.
    base = ORIGIN + 0x504F
    assert base == 0xBA4F and station[base - ORIGIN + 12:base - ORIGIN + 21] == bytes.fromhex('01 01 FF FF 20 E8 FD 00 00')
    exported = export_accepted_order(bytearray(ORIGIN) + station)
    assert exported[:19] == station[base - ORIGIN:base - ORIGIN + 19]
    assert exported[19:21] == b'\x00\xFF'  # контрольные масса и вместимость в существующей модели
    operands = (
        (0xDD1F, 'DD 7E 0F 32 5C BA', 'selected_planet', (13,)),
        (0xA6AC, '3E FF 32 5D BA', 'ship', (14,)),
        (0xA5CE, '3E FF 32 5E BA', 'skimmer', (15,)),
        (0x814B, '3A 5F BA FE 60', 'status', (16,)),
        (0xA4FD, 'ED 5B 60 BA EB A7 ED 52 22 60 BA', 'money', (17, 18)),
        (0x9E8F, '3A 62 BA DD 86 0E 4F 3A 63 BA B9', 'used_and_capacity', (19, 20)),
    )
    fields = []
    for pc, code, name, offsets in operands:
        raw = bytes.fromhex(code)
        assert station[pc - ORIGIN:pc - ORIGIN + len(raw)] == raw, (pc, name)
        fields.append(dict(field=name, station_addresses=[base + offset for offset in offsets],
                           template_offsets=offsets, instruction_address=pc, machine_hex=raw.hex(),
                           original_control_values=[template[offset] for offset in offsets]))
    keys = check_archived_station_keys(station, ORIGIN)
    assert template[:12].hex() == keys['archived_initial_prefix'][:24]
    assert (template[12], bytes.fromhex(keys['archived_initial_prefix'])[12]) == (0, 1)
    keys['current_control_byte_at_archived_current_planet_offset'] = template[12]
    return dict(passed=True, images=inventories, common_edge_matches=hits, exact_edited_area_matches=exact,
                scl_control_container_offset=start, scl_control_physical_bytes=size,
                archived_station_fields=fields, archived_station_export_bytes=len(exported),
                archived_station_keys=keys,
                current_control_runtime_use_proved=False, current_field_roles_proved=False,
                assembly_executed=False, native_execution=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--publish', action='store_true')
    parser.add_argument('--inspect-version-matches', action='store_true')
    parser.add_argument('--inspect-template-lineage', action='store_true')
    args = parser.parse_args()
    if args.inspect_template_lineage:
        if args.publish or args.inspect_version_matches:
            parser.error('--inspect-template-lineage выполняет отдельную проверку')
        assert sha256(args.archive.read_bytes()).hexdigest() == 'd3a9efb3b7d4dbd9a2c44f5ed4d43801723a2a9f6393e7266c7ebb57c6c3647b'
        report = inspect_template_lineage()
        path = ROOT / 'Tools/Disasm/Reports/ControlsResetTemplateLineageInspection.json'
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(f"сверены {len(report['common_edge_matches'])} экземпляров NDATA и архивный экспорт")
        return
    if args.inspect_version_matches:
        if args.publish:
            parser.error('--inspect-version-matches не публикует ресурсы')
        report = inspect_version_matches(args.archive)
        path = ROOT / 'Tools/Disasm/Reports/ControlsResetHeaderVersionMatchesInspection.json'
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(json.dumps({key: report[key] for key in ('passed', 'archived_header_matches',
            'archived_template_matches', 'field_semantics_proved', 'assembly_executed')}, indent=2))
        return
    digest = sha256(args.archive.read_bytes()).hexdigest()
    assert digest == 'd3a9efb3b7d4dbd9a2c44f5ed4d43801723a2a9f6393e7266c7ebb57c6c3647b'
    with ZipFile(args.archive) as archive:
        old_disk = archive.read('awk1.trd')
    old_origin, old, _ = read_entry(old_disk, b'CONTROL C')
    _, source, _ = read_entry(old_disk, b'SETHJRETa')
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    origin, control, _ = read_entry(disk, b'CONTROL C')
    assert old_origin == 0xE013 and origin == 0xDADE
    raw = authored_reset_bytes(source)
    assert len(raw) == 215 and raw == old[0x138:0x20F]
    context = compare_reset_context(old, control)
    assert context['target_template_bytes'] == 130
    assert control[0x147:0x150] == bytes.fromhex('00 06 FF 00 00 D0 07 00 32')
    assert control[0x1BD:0x1CB] == bytes.fromhex('21 A9 DC 11 00 40 01 00 01 ED B0 C3 00 40')
    assert (origin + 0x13B).to_bytes(2, 'little') not in disk
    copy = check_archived_copy(old, old_origin, len(raw))
    report = dict(passed=True, archive_sha256=digest, archived_declaration='awk1.trd:SETHJRET.a:NDATA',
                  revised_header_file_offsets=[0x148, 0x150], revised_header_hex=control[0x148:0x150].hex(),
                  current_template_location=[origin + 0x13B, origin + 0x1BD],
                  current_game_field_semantics_proved=False, assembly_executed=False, native_execution=False,
                  **copy)
    path = ROOT / 'Tools/Disasm/Reports/ControlsArchivedResetHeaderVerification.json'
    path.write_text(json.dumps(report, indent=2) + '\n', 'utf-8')
    print(json.dumps(report, indent=2))
    if args.publish:
        from ClassifyStationWorkspaceResources import publish

        publish(slot=23, origin=origin, ranges=((0x148, 0x150),), resources=RESOURCES,
                tag='ControlsArchivedResetHeader', resource_module='CheckControlsArchivedResetHeader',
                resource_name='CONTROLS_ARCHIVED_RESET_HEADER', proof=dict(archive_proof=path.name))


if __name__ == '__main__':
    main()
