"""Проверка уже собранного TRD, ассемблер не запускается."""

from pathlib import Path
import hashlib
import json
import re


ROOT = Path(__file__).resolve().parents[2]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verify_image(manifest, original, result):
    # Сначала сверяем эталон целиком, включая незанятые сектора и служебную область.
    original_hash = digest(original)
    if len(original) != manifest["size"] or original_hash != manifest["sha256"]:
        raise ValueError("Эталонный TRD не совпадает с размером или SHA-256 в манифесте")
    if len(result) != len(original):
        raise ValueError("Размер собранного образа отличается от оригинала")
    if result != original:
        offset = next(i for i, pair in enumerate(zip(result, original)) if pair[0] != pair[1])
        raise ValueError(f"Первое отличие по физическому смещению #{offset:06X}")
    allocations = []
    for entry in manifest["entries"]:
        offset = entry["offset"]
        data = result[offset:offset+entry["allocated_length"]]
        # Проверка каждой области, включая удалённые файлы и нестандартные хвосты.
        if digest(data) != entry["sectors_sha256"]:
            raise ValueError(f"Отличаются сектора записи {entry['slot']}")
        allocations.append(dict(slot=entry["slot"], deleted=entry["deleted"],
                                allocated_length=len(data), sha256=digest(data)))
    return dict(method="independent_python_full_image_comparison", assembly_performed=False,
                byte_identical=True, size=len(result), sha256=original_hash,
                source_sha256=original_hash, original_digest_verified=True, allocations=allocations)


def verify_active_file_layout(path, text, rows, allocated_bytes):
    position = 0
    displacement = None
    row_index = 0
    final_assertion = False
    for line_number,line in enumerate(text.splitlines(),1):
        operation = line.partition(';')[0].strip()
        if not operation:
            continue
        final_assertion = False
        location = f'{path.relative_to(ROOT).as_posix()}:{line_number}'
        if assertion := re.fullmatch(r'assert \$ == #([0-9a-f]+)',operation,re.I):
            if position!=int(assertion[1],16):
                raise ValueError(f'Некорректная проверка физического смещения в {location}')
            final_assertion = position==allocated_bytes
        elif move := re.fullmatch(r'disp #([0-9a-f]+)',operation,re.I):
            if displacement is not None:
                raise ValueError(f'Незакрытый DISP перед {location}')
            displacement = int(move[1],16)-position
        elif operation.lower()=='ent':
            if displacement is None:
                raise ValueError(f'ENT без DISP в {location}')
            displacement = None
        elif include := re.fullmatch(r'(include|incbin) "([^"]+)"',operation,re.I):
            source = (path.parent/include[2]).resolve()
            if Path(include[2]).anchor or not source.is_relative_to(ROOT) or row_index>=len(rows):
                raise ValueError(f'Подключение вне зарегистрированной разметки в {location}')
            fragment = rows[row_index]
            if (source.relative_to(ROOT).as_posix(),position)!=(fragment['path'],fragment['offset']):
                raise ValueError(f'Подключение, порядок или смещение отличается от SourceMap в {location}')
            if include[1].lower()=='incbin':
                data = source.read_bytes()
                if len(data)!=fragment['length'] or digest(data)!=fragment['sha256']:
                    raise ValueError(f'Двоичные данные отличаются от реестра в {location}')
            elif source.suffix.lower() not in ('.asm','.inc') or not source.is_file():
                raise ValueError(f'Некорректный исходник INCLUDE в {location}')
            origin = fragment.get('origin')
            if origin is None and displacement is not None:
                raise ValueError(f'Адрес исполнения не зарегистрирован для DISP в {location}')
            if origin is not None and (displacement is not None or include[1].lower()=='include'):
                if position+(displacement or 0)!=origin:
                    raise ValueError(f'Адрес исполнения отличается от SourceMap в {location}')
            position += fragment['length']
            row_index += 1
        else:
            raise ValueError(f'Нераспознанная директива физической разметки в {location}')
    if not final_assertion or displacement is not None or position!=allocated_bytes or row_index!=len(rows):
        raise ValueError(f'Не подтверждено полное покрытие {path.relative_to(ROOT).as_posix()}')
    return row_index


def verify_packing_plan(manifest, original):
    disk = ROOT / 'Tools/Disasm/Disk'
    unit_text = (disk / 'BuildUnits.lua').read_text('utf-8')
    unit_pattern = re.compile(r'\{slot=(\d+), offset=(\d+), size=(\d+)(, archived=true)?\},')
    units = []
    for line in unit_text.splitlines():
        if line.strip().startswith('{'):
            match = unit_pattern.fullmatch(line.strip())
            if not match:
                raise ValueError(f'Не распознана запись BuildUnits.lua {line.strip()}')
            slot, offset, size = map(int, match.groups()[:3])
            units.append((slot, offset, size, bool(match[4])))
    active = [(row['slot'], row['offset'], row['allocated_length'], False)
              for row in manifest['entries'] if not row['deleted']]
    if [unit for unit in units if not unit[3]] != active:
        raise ValueError('Действующие области BuildUnits.lua отличаются от манифеста')
    archived = [unit for unit in units if unit[3]]
    if len(archived) != 4 or len(active) != 41 or len({unit[0] for unit in units}) != len(units):
        raise ValueError('Нарушен состав областей сборки')
    archive_path = ROOT / 'Tools/Disasm/Reports/ArchiveFighterReleaseVerification.json'
    archive = json.loads(archive_path.read_bytes())
    if not archive['passed'] or archive['original_disk_sha256'] != digest(original):
        raise ValueError('Реестр архивных областей относится к другому образу')
    archive_entries = []
    for slot, offset, size, _ in archived:
        entry, = [row for row in archive['files'] if row['trd_slot'] == slot]
        if (offset, size) != (entry['original_disk_offset'], entry['allocated_bytes']):
            raise ValueError(f'Отличается размещение архивной записи {slot}')
        header = original[16 * slot:16 * (slot + 1)]
        catalogue_extent = ((header[15] * 16 + header[14]) * 256, header[13] * 256)
        if header.hex() != entry['original_header_hex'] or catalogue_extent != (offset, size):
            raise ValueError(f'Отличается исходный заголовок архивной записи {slot}')
        if digest(original[offset:offset + size]) != entry['physical_sha256']:
            raise ValueError(f'Отличаются исходные сектора архивной записи {slot}')
        archive_entries.append(dict(slot=slot, disk_offset=offset, allocated_bytes=size,
                                    catalogue_header=header.hex(), allocated_sha256=entry['physical_sha256']))

    builder = (ROOT / 'Builder/Main.asm').read_text('utf-8')
    blocks = re.findall(r'(?mi)^\s*ORG 0\s*\n\s*include "(\.\./Source/Files/(\d\d)_[^"\n]+\.inc)"\s*\n'
                        r'\s*assert \$ == #([0-9a-f]+)\s*\n'
                        r'\s*SAVETRD "Awakenv02\.trd", "S(\d\d)\.C", 0, (\d+)\s*$', builder)
    if len(blocks) != len(re.findall(r'(?mi)^\s*SAVETRD\b', builder)) or len(blocks) != len(units):
        raise ValueError('Число областей ORG, include, ASSERT и SAVETRD не совпадает с BuildUnits.lua')
    source_map_bytes = (ROOT / 'Tools/Disasm/Reports/SourceMap.json').read_bytes()
    fragments = {}
    for row in json.loads(source_map_bytes):
        fragments.setdefault(row['slot'],[]).append(row)
    if set(fragments)!={unit[0] for unit in active}:
        raise ValueError('Состав действующих областей SourceMap отличается от BuildUnits.lua')
    verified_fragments = 0
    archive_includes = {44:'44_BASIC.inc',45:'45_RUN.inc',46:'46_ENGINE.inc',47:'47_START.inc'}
    for (include, file_slot, asserted, save_slot, saved_size), (slot, offset, size, is_archived) in zip(blocks, units):
        if (int(file_slot), int(save_slot), int(asserted, 16), int(saved_size)) != (slot, slot, size, size):
            raise ValueError(f'Порядок или размер SAVETRD для записи {slot} отличается от BuildUnits.lua')
        path = (ROOT / 'Builder' / include).resolve()
        if not path.is_relative_to(ROOT/'Source/Files') or not path.is_file():
            raise ValueError(f'Отсутствует исходное подключение записи {slot}')
        if is_archived:
            if path!=ROOT/'Source/Files'/archive_includes.get(slot,''):
                raise ValueError(f'Архивная запись {slot} подключает другой исходный модуль')
        else:
            rows = fragments[slot]
            for row in rows:
                start = offset+row['offset']
                if digest(original[start:start+row['length']])!=row['sha256']:
                    raise ValueError(f'Фрагмент SourceMap в записи {slot} отличается от TRD')
            verified_fragments += verify_active_file_layout(path,path.read_text('utf-8'),rows,size)

    layout_text = (disk / 'Layout.lua').read_text('utf-8')
    layout_pattern = re.compile(r'\{offset=(\d+), size=(\d+), path="([^"]+)"'
                                r'(?:, source_offset=(\d+), source_size=(\d+))?\},')
    components = []
    for line in layout_text.splitlines():
        if not line.strip().startswith('{'):
            continue
        match = layout_pattern.fullmatch(line.strip())
        if not match:
            raise ValueError(f'Не распознана запись Layout.lua {line.strip()}')
        offset, size = map(int, match.groups()[:2])
        source = (ROOT / match[3]).resolve()
        if Path(match[3]).anchor or not source.is_relative_to(ROOT):
            raise ValueError('Компонент Layout.lua выходит за пределы проекта')
        data = source.read_bytes()
        if match[4] is not None:
            start, source_size = map(int, match.groups()[3:])
            if source_size != len(data):
                raise ValueError(f'Изменилась длина компонента {match[3]}')
            data = data[start:start + size]
        if len(data) != size or data != original[offset:offset + size]:
            raise ValueError(f'Компонент {match[3]} отличается от исходных байтов TRD')
        components.append((offset, size))

    end = 0
    for offset, size in sorted(components + [(offset, size) for _, offset, size, _ in units]):
        if offset != end or size <= 0:
            raise ValueError(f'Пропуск или пересечение физических областей около #{end:06X}')
        end = offset + size
    if end != len(original):
        raise ValueError('План упаковки не покрывает весь исходный образ')
    return dict(SAVETRD_units=len(units), active_units=len(active), archived_units=len(archived),
                original_layout_components=len(components), disk_bytes_covered=end,
                builder_lengths_and_order_checked=True, layout_component_bytes_match_original=True,
                active_file_fragment_bindings_checked=verified_fragments,source_map_sha256=digest(source_map_bytes),
                archive_driver_includes_checked=len(archive_includes),
                archived_offsets_and_original_sector_hashes_checked=True,
                archived_catalogue_entries=archive_entries,
                assembly_performed=False)


def main():
    manifest = json.loads((ROOT / "Tools/Disasm/Disk/Manifest.json").read_text(encoding="utf-8"))
    original = (ROOT / "Tools/Disasm/Disk/original.trd").read_bytes()
    result = (ROOT / "Awakenv02.trd").read_bytes()
    report = verify_image(manifest, original, result)
    report['static_packing_plan'] = verify_packing_plan(manifest, original)
    path = ROOT / "Tools/Disasm/Reports/ImageVerification.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(f"PASS: {report['size']} identical bytes, {len(report['allocations'])} disk allocations")
    print("SHA256", report["sha256"])


if __name__ == "__main__":
    main()
