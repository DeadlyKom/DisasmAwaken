"""Извлечение TRD без запуска игры, дизассемблера или сборочных инструментов."""

from pathlib import Path
import argparse
import hashlib
import json
import re


ROOT = Path(__file__).resolve().parents[2]
SECTOR_SIZE = 256
TRACK_SECTORS = 16
CATALOG_SLOTS = 128
SYSTEM_SIZE = 4096


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def store(relative, data):
    # Сохранение нового артефакта без перезаписи отличающихся пользовательских данных.
    path = ROOT / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_bytes() != data:
        raise ValueError(f"Отказ от перезаписи отличающегося файла: {path}")
    if not path.exists():
        path.write_bytes(data)
    return {"path": relative, "size": len(data), "sha256": sha256(data)}


def verify_existing(image_path=None, include_archived=False):
    """Проверка сохранённого извлечения, без экспорта и изменения исходных артефактов."""
    manifest_path = ROOT / 'Tools/Disasm/Disk/Manifest.json'
    manifest_raw = manifest_path.read_bytes()
    manifest = json.loads(manifest_raw)
    image_path = image_path or ROOT / 'Tools/Disasm/Disk/original.trd'
    image = image_path.read_bytes()
    checked_paths = set()

    def require(condition, message):
        if not condition:
            raise ValueError(message)

    def read(relative):
        candidate = Path(relative)
        require(not candidate.drive and not candidate.root, 'Путь артефакта должен быть относительным')
        resolved = (ROOT / candidate).resolve()
        require(resolved.is_relative_to(ROOT), 'Артефакт находится вне проекта')
        checked_paths.add(candidate.as_posix())
        return resolved.read_bytes()

    # Сверка носителя и геометрии до доверия смещениям из манифеста.
    require(len(image) == manifest['size'] == 655360, 'Размер образа не совпадает')
    require(sha256(image) == manifest['sha256'], 'SHA256 образа не совпадает')
    require(manifest['sector_size'] == SECTOR_SIZE and manifest['sectors_per_track'] == TRACK_SECTORS,
            'Геометрия манифеста не совпадает')
    reconstructed = bytearray(len(image))
    covered = bytearray(len(image))
    physical_count = 0
    # Восстановление только в памяти, original.trd не используется вместо физических компонентов.
    for component in manifest['components']:
        data = read(component['path'])
        require(len(data) == component['size'] and sha256(data) == component['sha256'],
                'Размер или SHA256 компонента не совпадает: ' + component['path'])
        if 'offset' not in component:
            continue
        require((ROOT / component['path']).resolve() not in {
                    image_path.resolve(), (ROOT / 'Tools/Disasm/Disk/original.trd').resolve()},
                'Исходный образ не должен заменять физические компоненты извлечения')
        begin = component['offset']
        end = begin + len(data)
        require(0 <= begin < end <= len(image), 'Граница компонента вне образа')
        require(not any(covered[begin:end]), 'Физические компоненты пересекаются')
        reconstructed[begin:end] = data
        covered[begin:end] = b'\x01' * len(data)
        physical_count += 1
    require(all(covered) and reconstructed == image, 'Компоненты не воспроизводят полный TRD')

    # Все непустые заголовки должны иметь запись и четыре сохранённых представления файла.
    present = {slot for slot in range(CATALOG_SLOTS) if image[16 * slot]}
    slots = [entry['slot'] for entry in manifest['entries']]
    require(len(slots) == len(set(slots)) and set(slots) == present, 'Состав записей каталога не совпадает')
    deleted = 0
    for entry in manifest['entries']:
        header = image[16 * entry['slot']:16 * (entry['slot'] + 1)]
        length = int.from_bytes(header[11:13], 'little')
        allocated = header[13] * SECTOR_SIZE
        offset = (header[15] * TRACK_SECTORS + header[14]) * SECTOR_SIZE
        require(header[14] < TRACK_SECTORS and SYSTEM_SIZE <= offset and length <= allocated,
                'Некорректная исходная геометрия записи')
        require(offset + allocated <= len(image), 'Выделенные сектора выходят за образ')
        require(entry['raw_name_hex'] == header[:8].hex() and entry['extension'] == chr(header[8]),
                'Имя или тип записи не совпадает')
        require(entry['parameter'] == int.from_bytes(header[9:11], 'little') and
                entry['length'] == length and entry['sector_count'] == header[13] and
                entry['first_sector'] == header[14] and entry['first_track'] == header[15] and
                entry['offset'] == offset and entry['allocated_length'] == allocated and
                entry['tail_length'] == allocated - length, 'Поля записи не совпадают с каталогом')
        require(entry['deleted'] == (header[0] == 1), 'Признак удаления записи не совпадает')
        stem = entry['path']
        payload = read(stem + '.bin')
        sectors = read(stem + '.sectors.bin')
        require(read(stem + '.header.bin') == header, 'Сохранённый заголовок не совпадает: ' + stem)
        require(payload == image[offset:offset + length] and sha256(payload) == entry['payload_sha256'],
                'Логический файл не совпадает: ' + stem)
        require(sectors == image[offset:offset + allocated] and sha256(sectors) == entry['sectors_sha256'],
                'Выделенные сектора не совпадают: ' + stem)
        require(read(stem + '.tail.bin') == image[offset + length:offset + allocated],
                'Секторный хвост не совпадает: ' + stem)
        deleted += entry['deleted']
    require(manifest['system_hex_08e0_0900'] == image[0x8E0:0x900].hex(), 'Служебная область не совпадает')
    report = dict(passed=True, method='verify_existing_extraction_without_export',
                original_disk_sha256=sha256(image), manifest_sha256=sha256(manifest_raw),
                catalogue_slots_checked=CATALOG_SLOTS, nonempty_entries=len(slots),
                active_entries=len(slots)-deleted, deleted_entries=deleted,
                physical_components=physical_count, covered_bytes=sum(covered),
                reconstructed_sha256=sha256(reconstructed), byte_identical=True,
                distinct_artifact_paths_checked=len(checked_paths), all_record_presentations_checked=True,
                original_and_extracted_files_modified=False, assembly_performed=False,
                semantic_completeness_proved=False, native_execution=False)
    if include_archived:
        # Архивные файлы уже входят в свободную физическую область, повторного покрытия не создаётся.
        registration_path = ROOT / 'Tools/Disasm/Reports/ArchiveMenuHandoffVerification.json'
        registration_raw = registration_path.read_bytes()
        registration = json.loads(registration_raw)
        require(registration['passed'] and registration['original_disk_sha256'] == manifest['sha256'],
                'Реестр архивных записей относится к другому носителю')
        archive_rows = registration['disabled_catalogue_entries']
        zero_name_headers = {
            slot for slot in range(CATALOG_SLOTS) if slot not in present
            and any(image[16 * slot + 1:16 * (slot + 1)])
        }
        require(len(archive_rows) == 4 and {row['slot'] for row in archive_rows} == zero_name_headers,
                'Состав распознанных архивных записей не совпадает')
        free_components = [row for row in manifest['components']
                           if row['path'].startswith('Tools/Disasm/Disk/Unallocated/') and 'offset' in row]
        archived = []
        archive_covered = bytearray(len(image))
        for row in archive_rows:
            slot = row['slot']
            header = image[16 * slot:16 * (slot + 1)]
            length = int.from_bytes(header[11:13], 'little')
            allocated = header[13] * SECTOR_SIZE
            offset = (header[15] * TRACK_SECTORS + header[14]) * SECTOR_SIZE
            require(header[0] == 0 and header.hex() == row['raw_header_hex'], 'Архивный заголовок не совпадает')
            require(row['original_header_offset'] == 16 * slot and row['logical_length'] == length and
                    row['catalogue_parameter'] == int.from_bytes(header[9:11], 'little') and
                    row['physical_sectors'] == header[13] and row['original_disk_offset'] == offset,
                    'Архивная разметка не совпадает с исходным заголовком')
            require(header[14] < TRACK_SECTORS and SYSTEM_SIZE <= offset < offset + allocated <= len(image)
                    and length <= allocated, 'Архивная запись выходит за границы')
            require(not any(archive_covered[offset:offset + allocated]), 'Архивные выделенные области пересекаются')
            enclosing = [component for component in free_components
                         if component['offset'] <= offset
                         and offset + allocated <= component['offset'] + component['size']]
            require(len(enclosing) == 1, 'Архивное выделение выходит за исходную свободную область')
            component, = enclosing
            archive_covered[offset:offset + allocated] = b'\x01' * allocated
            values = dict(header=header, logical=image[offset:offset + length],
                          sectors=image[offset:offset + allocated], tail=image[offset + length:offset + allocated])
            for kind, expected in values.items():
                artifact = row['extracted'][kind]
                require(artifact['path'].startswith('Tools/Disasm/Extracted/Archived/'),
                        'Архивный артефакт находится вне своего раздела')
                data = read(artifact['path'])
                require(data == expected and len(data) == artifact['size'] and sha256(data) == artifact['sha256'],
                        'Архивный файл не совпадает: ' + artifact['path'])
            archived.append(dict(slot=slot, header_first_byte=0, logical_bytes=length,
                                 allocated_bytes=allocated, disk_offset=offset,
                                 physical_component=component['path'],
                                 offset_in_physical_component=offset - component['offset'],
                                 sector_sha256=sha256(values['sectors'])))
        report.update(method='verify_existing_and_archived_extraction_without_export',
                      archived_zero_header_entries_checked=len(archived), archived_entries=archived,
                      zero_name_slots_with_nonzero_header_bytes=sorted(zero_name_headers),
                      remaining_zero_name_slots_are_all_zero=True,
                      archive_registration_sha256=sha256(registration_raw),
                      archived_ranges_counted_again_in_physical_coverage=False,
                      distinct_artifact_paths_checked=len(checked_paths))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, nargs='?')
    parser.add_argument('--verify-only', action='store_true')
    parser.add_argument('--verify-archived', action='store_true')
    parser.add_argument('--verification-report', type=Path)
    args = parser.parse_args()
    if args.verification_report and not args.verify_only:
        parser.error('--verification-report требует --verify-only')
    if args.verify_archived and not args.verify_only:
        parser.error('--verify-archived требует --verify-only')
    if args.verify_only:
        report = verify_existing(args.image, include_archived=args.verify_archived)
        if args.verification_report:
            target = (ROOT / args.verification_report).resolve()
            if args.verification_report.drive or args.verification_report.root or target.suffix != '.json' or not target.is_relative_to(ROOT / 'Tools/Disasm/Reports'):
                parser.error('Отчёт должен быть относительным JSON-путём внутри Tools/Disasm/Reports')
            target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return
    if args.image is None:
        parser.error('Для извлечения требуется путь исходного образа')
    image = args.image.resolve().read_bytes()

    # Проверка геометрии перед чтением каталога и выделенных областей.
    if len(image) != 655360:
        raise ValueError("Ожидался TRD размером 655360 байт")
    occupied = bytearray(len(image))
    occupied[:SYSTEM_SIZE] = b"\x01" * SYSTEM_SIZE
    entries = []
    components = []
    disk = "Tools/Disasm/Disk"
    components.append(store(f"{disk}/original.trd", image))
    system = store(f"{disk}/System.bin", image[:SYSTEM_SIZE])
    system["offset"] = 0
    components.append(system)

    # Поиск всех непустых записей, включая записи с признаком удаления.
    for slot in range(CATALOG_SLOTS):
        header = image[slot * 16:slot * 16 + 16]
        if header[0] == 0:
            continue
        deleted = header[0] == 1
        raw_name = header[:8].decode("latin1")
        name = ("_" + raw_name[1:] if deleted else raw_name).strip()
        extension = chr(header[8])
        safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", name)
        safe_extension = re.sub(r"[^A-Za-z0-9_.-]", "_", extension)
        category = "Deleted" if deleted else "Active"
        stem = f"Tools/Disasm/Extracted/{category}/{slot:02d}_{safe_name}.{safe_extension}"
        length = int.from_bytes(header[11:13], "little")
        start = int.from_bytes(header[9:11], "little")
        sector_count, sector, track = header[13:16]
        offset = (track * TRACK_SECTORS + sector) * SECTOR_SIZE
        allocated = sector_count * SECTOR_SIZE

        # Проверка исходных границ без предположения о назначении хвостов.
        if sector >= TRACK_SECTORS or offset < SYSTEM_SIZE:
            raise ValueError(f"Недопустимое размещение записи {slot}")
        if length > allocated or offset + allocated > len(image):
            raise ValueError(f"Недопустимая длина записи {slot}")
        if any(occupied[offset:offset + allocated]):
            raise ValueError(f"Пересечение выделенных областей записи {slot}")
        occupied[offset:offset + allocated] = b"\x01" * allocated
        payload = image[offset:offset + length]
        sectors = image[offset:offset + allocated]
        payload_info = store(stem + ".bin", payload)
        sectors_info = store(stem + ".sectors.bin", sectors)
        sectors_info["offset"] = offset
        components.append(sectors_info)
        store(stem + ".header.bin", header)
        store(stem + ".tail.bin", sectors[length:])
        entries.append({
            "slot": slot, "deleted": deleted, "raw_name_hex": header[:8].hex(),
            "name": name, "extension": extension, "parameter": start,
            "length": length, "sector_count": sector_count,
            "first_sector": sector, "first_track": track, "offset": offset,
            "allocated_length": allocated, "tail_length": allocated - length,
            "path": stem, "payload_sha256": payload_info["sha256"],
            "sectors_sha256": sectors_info["sha256"],
        })

    # Сохранение свободных областей с исходными физическими смещениями.
    position = SYSTEM_SIZE
    while position < len(image):
        if occupied[position]:
            position += 1
            continue
        begin = position
        while position < len(image) and not occupied[position]:
            position += 1
        item = store(f"{disk}/Unallocated/{begin:06X}.bin", image[begin:position])
        item["offset"] = begin
        components.append(item)

    # Проверка полного непересекающегося покрытия диска извлечёнными компонентами.
    reconstructed = bytearray(len(image))
    covered = bytearray(len(image))
    physical = [item for item in components if "offset" in item]
    for item in physical:
        data = (ROOT / item["path"]).read_bytes()
        begin = item["offset"]
        end = begin + len(data)
        if any(covered[begin:end]):
            raise ValueError("Повторное покрытие байтов диска")
        reconstructed[begin:end] = data
        covered[begin:end] = b"\x01" * len(data)
    if not all(covered) or reconstructed != image:
        raise ValueError("Извлечённые компоненты не воспроизводят исходный диск")
    manifest = {
        "source_filename": args.image.name, "size": len(image),
        "sha256": sha256(image), "sector_size": SECTOR_SIZE,
        "sectors_per_track": TRACK_SECTORS,
        "system_hex_08e0_0900": image[0x8E0:0x900].hex(),
        "entries": entries, "components": physical,
        "verification": {"covered_bytes": sum(covered),
                         "byte_identical": True,
                         "reconstructed_sha256": sha256(reconstructed),
                         "assembly_performed": False},
    }
    store(f"{disk}/Manifest.json",
          (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(json.dumps({"entries": len(entries),
                      "active": sum(not e["deleted"] for e in entries),
                      "deleted": sum(e["deleted"] for e in entries),
                      "components": len(physical),
                      "verification": manifest["verification"]}, indent=2))


if __name__ == "__main__":
    main()
