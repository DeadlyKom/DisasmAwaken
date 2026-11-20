"""Области семи загрузок ресурсов ENGINE, с учётом полных секторов.

Документация: ../../../Docs/Scene1PixelPairs.md#области-загрузок-ресурсов-engine
"""
from hashlib import sha256
import json

from CheckArchiveEngineSource import ARCHIVE, DISK_OFFSET, PHYSICAL_SIZE, ROOT, compare_source


def inspect():
    reports = ROOT/'Tools/Disasm/Reports'
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert len(disk) == manifest['size'] and sha256(disk).hexdigest() == manifest['sha256']
    engine = (ARCHIVE/'46_ENGINE.C.sectors.bin').read_bytes()
    assert engine == disk[DISK_OFFSET:DISK_OFFSET + PHYSICAL_SIZE]
    instructions = []
    assert compare_source(engine, instructions_out=instructions) == (1325, 653)
    code = dict(instructions)
    assert [pc for pc, op in instructions if op == 'CALL#3D13'] == [0x4683, 0x4698, 0x46BA, 0x4928]
    # Проверка фактических аргументов четырёх мест DOS и двух источников повторяемого ключа BAR.
    assert [code[pc] for pc in (0x4671,0x4674,0x4677,0x467A,0x467C,0x467F,0x4681)] == [
        'LDHL,#5049','LDDE,#5CDD','LDBC,#9','LDIR','LDHL,#C000','LDC,#E','LDA,#FF']
    assert [code[pc] for pc in (0x4686,0x4689,0x468C,0x468F,0x4691,0x4694,0x4696)] == [
        'LDHL,#5052','LDDE,#5CDD','LDBC,#9','LDIR','LDHL,#D000','LDC,#E','LDA,#FF']
    assert [code[pc] for pc in (0x4916,0x4919,0x491C,0x491F,0x4921,0x4923,0x4925)] == [
        'LDHL,#5040','LDDE,#5CDD','LDBC,#9','LDIR','LDC,#E','LDA,#FF','LDHL,#7700']
    sprite_loop = [op for pc, op in instructions if 0x469C <= pc < 0x46C4]
    assert sprite_loop == ['LDA,#0','LDHL,#47FA','LDB,#4','PUSHBC',"EXAF,AF'",
        'LDDE,#5CDD','LDBC,#9','LDIR','PUSHHL',"EXAF,AF'",'PUSHAF','CALL#5006',
        'LDC,#E','LDHL,#C000','LDA,#FF','CALL#3D13','POPAF','INCA','POPHL','POPBC','DJNZ#46A3','RET']

    trace_path = reports/'ArchiveSceneFieldsRomTraceVerification.json'
    trace = json.loads(trace_path.read_bytes())
    assert trace['passed'] and trace['original_disk_sha256'] == manifest['sha256']
    assert trace['original_engine_sha256'] == sha256(engine).hexdigest()
    loads = trace['engine_loads']
    assert [(row['slot'], row['address'], row['port_value']) for row in loads] == [
        (40,0xC000,0x58),(41,0xC000,0x59),(42,0xC000,0x5A),(43,0xC000,0x5B),
        (30,0x7700,0x5B),(39,0xC000,0x18),(39,0xD000,0x18)]
    key_sources = [0x47FA+9*i for i in range(4)] + [0x5040,0x5049,0x5052]
    expected_pages = [8,9,10,11,11,0,0]
    watched = {0x4A51,0x4A52,0x4A56}
    rows = []
    # Проверка оригинального каталога и каждого выделенного сектора, логический хвост не отбрасывается.
    for load, key_source, page in zip(loads, key_sources, expected_pages):
        slot, address = load['slot'], load['address']
        entry = next(row for row in manifest['entries'] if row['slot'] == slot)
        header = disk[slot*16:slot*16+16]
        key = load['key'].encode('ascii')
        assert len(key) == 9 and header[:9] == key == engine[key_source-0x4000:key_source-0x4000+9]
        sector_count = header[13]
        allocated = sector_count*256
        logical = int.from_bytes(header[11:13], 'little')
        physical = (header[15]*16+header[14])*256
        assert (logical,allocated,physical) == (entry['length'],entry['allocated_length'],entry['offset'])
        assert load['physical_sectors'] == sector_count
        source = (ROOT/(entry['path']+'.sectors.bin')).read_bytes()
        assert source == disk[physical:physical+allocated]
        assert sha256(source).hexdigest() == entry['sectors_sha256']
        end = address+allocated
        assert end <= 65536 and not any(address <= target < end for target in watched)
        assert not any(key_source <= target < key_source+9 for target in watched)
        # Модель Pentagon 256K использует bit6 как старший разряд страницы 7FFD.
        mapped_page = (load['port_value'] & 7) + (8 if load['port_value'] & 64 else 0)
        assert mapped_page == page and mapped_page != 5
        rows.append(dict(slot=slot,key=load['key'],key_source=[key_source,key_source+9],
            destination=[address,end],logical_bytes=logical,allocated_bytes=allocated,
            sector_tail_bytes=allocated-logical,physical_source=[physical,physical+allocated],
            source_sha256=sha256(source).hexdigest(),upper_window_page=page,
            direct_fixed_window_overlap=False,
            upper_window_alias_to_fixed_page_5=False))
    assert rows[4]['destination'] == [0x7700,0xC000]
    return dict(passed=True,method='original_loader_arguments_catalogue_sector_extents_and_cached_ROM_trace',
        original_disk_sha256=manifest['sha256'],original_engine_sha256=sha256(engine).hexdigest(),
        loads=rows,load_requests=7,watched_addresses=sorted(watched),
        total_payload_bytes=sum(row['allocated_bytes'] for row in rows),
        file_payload_and_key_copies_exclude_scene_unknowns=True,
        bank_mapping_scope='Pentagon_256K_7FFD_bit6_model',
        bank_mapping_preserved_during_payload_transfer_required=True,
        other_hardware_mappings_proved=False,
        cached_ROM_trace='Tools/Disasm/Reports/ArchiveSceneFieldsRomTraceVerification.json',
        cached_ROM_trace_sha256=sha256(trace_path.read_bytes()).hexdigest(),
        cached_trace_reexecuted=False,model_catalogue_restored_for_handoff=trace['model_catalogue_restores_archived_names_and_file_count'],
        actual_original_catalogue_routes_proved=False,
        ROM_internal_scratch_and_stack_accesses_exhausted=False,
        initial_ENGINE_load_excluded_from_resource_load_scope=True,
        global_scene_fields_unusedness_proved=False,CPU_execution=False,
        assembly_executed=False,native_execution=False)


if __name__ == '__main__':
    report = inspect()
    (ROOT/'Tools/Disasm/Reports/ArchiveEngineLoadDestinationsInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:report[key] for key in ('passed','load_requests','total_payload_bytes',
        'file_payload_and_key_copies_exclude_scene_unknowns','bank_mapping_scope','cached_trace_reexecuted')},indent=2))
