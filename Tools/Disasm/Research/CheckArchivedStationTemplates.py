"""Авторские шаблоны блоков станции, все 192 байта и ограничитель 80FF.

Документация: ../../../Docs/ActionSpawnPhysicalRows.md#авторские-блоки-станции-и-слово-80ff
"""
from hashlib import sha256
import json
import re
from zipfile import ZipFile

from ArchivedSourceInventory import load_sources
from CheckActionParameterActivation import flat_action
from CheckControlsArchivedHyperEffect import read_entry
from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers
from skoolkit.simutils import IXh, IXl, IYh, IYl
from SpawnPhysicalRows import parse
from VerifySources import structure_symbols


def inspect_sp_spawn_rows(old, relocated, pointers, templates):
    memory = [0] * 65536
    memory[0x6000:0x6000+len(old)] = old
    memory[0x6000:len(relocated)] = relocated[0x6000:]
    assert bytes(memory[0xE9B2:0xE9BB]) == bytes.fromhex('FD 21 C0 A1 11 40 00 FD 19')
    assert bytes(memory[0x7705:0x770E]) == bytes.fromhex('CD B2 E9 C8 D9 E5 D5 C5 C5')
    assert bytes(memory[0x778F:0x7796]) == bytes.fromhex('FD 36 18 10 32 92 77')
    slots = list(range(0xA200, 0xA840, 0x40))
    assert all(memory[a:a+2] == [0, 0x80] and memory[a+0x18] == 0 for a in slots)
    assert memory[0xA840:0xA842] == [0x80, 0x80]
    memory[0xBFFE:0xC000] = [0xFF, 0x3F]
    main = (0x2345, 0x3456, 0x4567)
    cases = []
    for selector, start in enumerate(pointers):
        rows = [bytes.fromhex(raw) for raw in templates[start]['rows']]
        for free_count in (0, 1, 25):
            for base_y in (0x0102, 0x7D8F, 0x7D90):
                alternate = (0x1234, base_y, 0x0506)
                initial = memory.copy()
                for address in slots[:len(slots)-free_count]:
                    initial[address+1] = 0
                cpu = Simulator(initial.copy())
                cpu.registers[:] = get_registers(dict(IX=start, SP=0xBFFE,
                    HL=main[0], DE=main[1], BC=main[2],
                    **{'^HL': alternate[0], '^DE': alternate[1], '^BC': alternate[2]}), None, False)
                cpu.run(start=0x7705, stop=0x3FFF)
                assert cpu.registers[PC] == 0x3FFF and cpu.registers[SP] == 0xC000
                assert cpu.memory[0xA840:0xA880] == initial[0xA840:0xA880]
                free = slots[len(slots)-free_count:]
                overflow = bool(free and len(rows) == 2 and base_y == 0x7D90)
                produced = []
                expected_pool = initial[0xA200:0xA840]
                for index, (address, row) in enumerate(zip(free, rows)):
                    relative = address-0xA200
                    base = alternate if index == 0 else (main[0], 0x0040, main[2])
                    position = [(value+int.from_bytes(row[i:i+2], 'little')) & 0xFFFF
                                for i, value in zip((0, 2, 4), base)]
                    physical = expected_pool[relative:relative+0x40]
                    x, y, z = [list(word.to_bytes(2, 'little')) for word in position]
                    if overflow:
                        physical[:4] = [0, 0x80, *y]
                        physical[0x18] = 0xFF
                    else:
                        physical[:0x0E] = [*x, *y, *z, row[6], 0, row[7], 0, 9, 0, 0, 0]
                        physical[0x0F:0x19] = [0, 0, 0, 0x12, 0xFF, 0xFF, 0xFF, 0, 0, 0x10 if index == 0 else 0]
                        physical[0x24] = 0
                        produced.append(dict(address=address, coordinates=position, model_offset=row[6], phase=row[7]))
                    expected_pool[relative:relative+0x40] = physical
                    if overflow:
                        break
                assert cpu.memory[0xA200:0xA840] == expected_pool, (selector, free_count, base_y)
                assert cpu.memory[0x7792] == (0 if produced else 0x10)
                assert (cpu.registers[IXh] << 8 | cpu.registers[IXl]) == start+8*len(produced)
                if free and not overflow and len(produced) == len(rows):
                    assert (cpu.registers[IYh] << 8 | cpu.registers[IYl]) == free[len(rows)-1]
                cases.append(dict(selector=selector, free_slots=free_count, alternate_y=base_y,
                    overflow_release=overflow, records=produced))
    assert len(cases) == 144
    assert [(case['selector'], case['alternate_y']) for case in cases if len(case['records']) == 2] == [
        (7, 0x0102), (7, 0x7D8F)]
    return dict(start=0x7705, main_coordinates=list(main), free_record_range=[0xA200, 0xA840],
                cases=cases, scenario_count=len(cases), IRQ_modelled=False)


def inspect_sp_table(archive, current):
    with ZipFile(archive) as bundle:
        origin, old, _ = read_entry(bundle.read('awk5.trd'), b'SP      C')
    assert origin == 0x6000
    # Первый перенос оставляет HL у начала второго блока, который возвращается на #6000.
    assert old[0x36:0x43] == bytes.fromhex('21 43 60 11 00 42 D5 01 FA 01 ED B0 C9')
    assert old[0x43:0x4F] == bytes.fromhex('31 00 C0 E5 11 00 60 01 95 1D ED B0')
    shift = 0x6043 + 0x01FA - origin
    memory = bytes(origin) + old[shift:shift + 0x1D95]
    assert memory[0x76F7:0x7705] == bytes.fromhex('26 00 29 11 0A 76 19 7E 23 DD 6F 7E DD 67')
    assert memory[0x7799:0x77A7] == current[0x7935:0x7943]
    pointers = [int.from_bytes(memory[a:a+2], 'little') for a in range(0x760A, 0x762A, 2)]
    cpu = Simulator(list(memory) + [0] * (65536-len(memory)))
    for index, pointer in enumerate(pointers):
        cpu.registers[:] = get_registers(dict(HL=0xFF00+index, SP=0xBFFE), None, False)
        cpu.run(start=0x76F7, stop=0x7705)
        assert cpu.registers[PC] == 0x7705 and cpu.registers[SP] == 0xBFFE
        assert (cpu.registers[IXh] << 8 | cpu.registers[IXl]) == pointer
    starts = sorted(set(pointers))
    assert starts == [0x762A, 0x7634, *range(0x7646, 0x76BE, 10)]
    templates = {}
    for start, end in zip(starts, starts[1:] + [0x76BE]):
        body = memory[start:end-2]
        assert len(body) in (8, 16) and memory[end-2:end] == b'\xFF\x80'
        templates[start] = dict(address=start, file_offset=start-origin+shift,
            rows=[body[i:i+8].hex() for i in range(0, len(body), 8)],
            model_offsets=list(body[6::8]), terminator_address=end-2)
    assert templates[0x762A]['rows'] == ['000000000000bc00']
    assert templates[0x7634]['rows'] == ['000070020000c000', '0000c4fc0000c42a']
    common = memory[0x7646:0x76BE]
    assert len(common) == 120 and common == current[0x77C3:0x783B]
    cpu.memory[0xBFF8:0xC000] = [0x68, 0x24, 0x9C, 0x36, 0xD0, 0x47, 0xFF, 0x3F]
    tail_cases = []
    for template in templates.values():
        for index in range(len(template['rows'])):
            address = template['address']+8*index
            terminal = address+8 == template['terminator_address']
            stop = 0x3FFF if terminal else 0x7705
            cpu.registers[:] = get_registers(dict(IX=address, SP=0xBFF8), None, False)
            cpu.run(start=0x7799, stop=stop)
            assert cpu.registers[PC] == stop and cpu.registers[SP] == (0xC000 if terminal else 0xBFFE)
            assert (cpu.registers[IXh] << 8 | cpu.registers[IXl]) == address+8
            tail_cases.append(dict(row_address=address, checked_address=address+9,
                checked_value=memory[address+9], stop_PC=stop))
    assert len(tail_cases) == 15 and sum(case['stop_PC'] == 0x7705 for case in tail_cases) == 1
    return dict(member='awk5.trd', name='SP.C', sha256=sha256(old).hexdigest(),
        origin=origin, relocated_source=origin+shift, relocated_bytes=0x1D95,
        table_address=0x760A, table_file_offset=0x1847, selectors=pointers,
        selector_cpu_cases=len(pointers), selector_cpu_start=0x76F7, selector_cpu_stop=0x7705,
        templates=list(templates.values()), common_contiguous_bytes=len(common),
        old_common_start=0x7646, current_common_start=0x77C3,
        terminator_check=0x7799, current_terminator_check=0x7935, tail_cpu_cases=tail_cases,
        observed_spawn_rows=inspect_sp_spawn_rows(old, memory, pointers, templates))


def main():
    archive = ROOT/'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenSources.zip'
    archive_hash = sha256(archive.read_bytes()).hexdigest()
    assert archive_hash == 'd3a9efb3b7d4dbd9a2c44f5ed4d43801723a2a9f6393e7266c7ebb57c6c3647b'
    sources,_,_ = load_sources()
    assert len(sources) == 129
    obj = next(s for s in sources if s['member'] == 'awk1.trd' and s['slot'] == 32)
    listing = next(s for s in sources if s['member'] == 'awk1.trd' and s['slot'] == 63)
    lines = obj['content'].split(b'\r')
    assert 'ДАННЫЕ О 3D БЛОКАХ СТАНЦИИ'.encode('cp866') in lines
    word_prefix = bytes.fromhex('068c05680683')
    byte_prefix = bytes.fromhex('068c05670683')
    # Значения берутся из авторского листинга, не подбираются по текущей модели.
    model_offsets = {}
    offset_records = []
    for number,line in enumerate(listing['content'].split(b'\r'),1):
        match = re.fullmatch(rb'(IST(?:[1-9]|1[0-6]))\x06[\x80-\xff]\x04f([0-9]+)',line)
        if match:
            name = match[1].decode('ascii')
            assert name not in model_offsets
            model_offsets[name] = int(match[2])
            offset_records.append(dict(line=number,name=name,value=int(match[2]),raw_hex=line.hex()))
    assert set(model_offsets) == {'IST'+str(i) for i in range(1,17)}
    assert all(model_offsets['IST'+str(i)] == ((0xC4+4*(i-1))&255) for i in range(1,17))
    table_line = lines.index(b'STATTB')
    pointer_names = []
    for line in lines[table_line+1:table_line+17]:
        assert line.startswith(word_prefix)
        name = line[len(word_prefix):].decode('ascii')
        assert re.fullmatch(r'ST(?:[1-9]|1[0-6])k',name)
        pointer_names.append(name)
    assert len(set(pointer_names)) == 16
    # Размещение нормализуется к уже существующей таблице текущей игры.
    base = 0x7799
    positions = {}
    payload = bytearray()
    declarations = []
    for number in range(1,17):
        label = 'ST'+str(number)+'k'
        position = lines.index(label.encode('ascii'))
        assert lines[position+1] == word_prefix+b'#0000,#0000,#0000'
        assert lines[position+2] == byte_prefix+('IST'+str(number)+',#00').encode('ascii')
        assert lines[position+3] == word_prefix+b'#80FF'
        positions[label] = base+32+len(payload)
        raw = bytes(6)+bytes((model_offsets['IST'+str(number)],0,0xFF,0x80))
        payload.extend(raw)
        declarations.append(dict(label=label,current_address=positions[label],authored_model='St'+str(number),
            model_offset=model_offsets['IST'+str(number)],line=position+1,
            source_records_hex=[x.hex() for x in lines[position:position+4]],bytes_hex=raw.hex()))
    serialized = b''.join(positions[name].to_bytes(2,'little') for name in pointer_names)+payload
    assert len(serialized) == 192
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(e for e in manifest['entries'] if e['slot'] == 17)
    original = (ROOT/(entry['path']+'.bin')).read_bytes()
    assert original == disk[entry['offset']:entry['offset']+entry['length']]
    memory = flat_action()
    assert bytes(memory[0x6000:0x7F8F]) == original[0x23D:0x21CC]
    assert bytes(memory[base:base+192]) == serialized
    assert original[0x23D+base-0x6000:0x23D+base-0x6000+192] == serialized
    typed,labels = parse((ROOT/'Source/Action/Data/SpawnTemplates.asm').read_text(encoding='utf-8'))
    assert typed == serialized
    models = json.loads((ROOT/'Tools/Disasm/Reports/ResourceSemanticLimits.json').read_bytes())['model_name_provenance']['named_models']
    models = {m['name']:m for m in models}
    rows = []
    for index,label in enumerate(pointer_names):
        number = int(label[2:-1])
        address = positions[label]
        assert labels[label] == address-base
        assert labels['End'+format(index,'02')] == address-base+8
        offset = model_offsets['IST'+str(number)]
        pointer = memory[0x9E00+offset] | memory[0x9E01+offset] << 8
        authored = models['St'+str(number)]
        model = next(m for m in models.values() if m['address'] == pointer)
        assert (ROOT/model['source_path']).exists()
        if number < 16:
            assert model['name'] == authored['name']
        else:
            # Байтовый IST16 оборачивается в начало 9E, слово St16 остаётся в следующей странице.
            assert offset == 0 and pointer == 0xC000 and model['name'] == 'KN01pol1'
            assert memory[0x9F00] | memory[0x9F01] << 8 == authored['address']
            assert memory[0x9F02] | memory[0x9F03] << 8 == authored['address']
        near_pointer = memory[0x9E00+offset+2] | memory[0x9E00+offset+3] << 8
        near_model = next(m for m in models.values() if m['address'] == near_pointer)
        rows.append(dict(index=index,archived_label=label,current_address=address,
            source_template=label,source_end='End'+format(index,'02'),
            authored_model_name=authored['name'],authored_model_bank4_address=authored['address'],
            current_selector_matches_authored_name=model['name'] == authored['name'],
            model_offset=offset,model_name=model['name'],model_bank4_address=pointer,model_source=model['source_path'],
            near_model_name=near_model['name'],near_model_bank4_address=near_pointer))
    fields = structure_symbols()
    assert (fields['FSPAWNTEMPLATEEND.UNKNOWN00'],fields['FSPAWNTEMPLATEEND.ENDCODE']) == (0,1)
    flow = next(x for x in json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()) if x['name'] == 'Action')
    reads = [x for x in flow['instructions'] if x['slot'] == 17 and 0x7859 <= x['address'] < 0x7AC6 and x['operation'] == 'LD A,(IX+#01)']
    assert len(reads) == 1
    read = reads[0]
    assert read['hex'] == 'dd7e01'
    assert bytes(memory[read['address']:read['address']+5]) == bytes.fromhex('dd7e01fe80')
    assert original[read['offset']:read['offset']+5] == bytes.fromhex('dd7e01fe80')
    assert bytes(memory[read['address']:read['address']+9]) == bytes.fromhex('dd7e01fe80c1d1e1c8')
    assert bytes(memory[0xAACC:0xAAD3]) == bytes.fromhex('6f269e7e2c666f')
    assert original[0x4ACC:0x4AD3] == bytes.fromhex('6f269e7e2c666f')
    result = dict(passed=True,method='authored_OBJGENER_station_templates_and_LABELS_offsets_normalized_to_current_layout',
        archive_sha256=archive_hash,original_disk_sha256=manifest['sha256'],
        source=dict(member=obj['member'],slot=obj['slot'],name=obj['name'],sha256=sha256(obj['content']).hexdigest()),
        offset_listing=dict(member=listing['member'],slot=listing['slot'],name=listing['name'],
            sha256=sha256(listing['content']).hexdigest(),records=offset_records),
        normalized_current_base=base,archived_absolute_addresses_proved=False,
        bytes_matched=192,serialized_sha256=sha256(serialized).hexdigest(),
        archived_word_terminators=16,terminator_word=0x80FF,rows=rows,declarations=declarations,
        archived_sp_relocated_templates=inspect_sp_table(archive, bytes(memory)),
        current_model_names_match_count=sum(r['current_selector_matches_authored_name'] for r in rows),
        IST16_byte_alias_to_KN01pol1_preserved=True,
        current_EndCode_read=dict(address=read['address'],offset=read['offset'],hex='dd7e01fe80'),
        direct_terminator_predicate_reads_high_only=True,header_reader_byte_index_in_9e_proved=True,
        header_reader_prefix_hex='6f269e7e2c666f',
        standalone_low_FF_role_proved=False,all_indirect_consumers_excluded=False,
        execution_model_run=True,native_execution=False,assembly_executed=False)
    path = ROOT/'Tools/Disasm/Reports/ArchivedStationTemplatesVerification.json'
    data = (json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode()
    if path.exists():
        previous = json.loads(path.read_bytes())
        for row in previous['rows']:
            if row['source_template'] == f"Template{row['index']:02d}":
                row['source_template'] = row['archived_label']
        old_fields = previous.pop('archived_sp_relocated_templates', {})
        assert all(result['archived_sp_relocated_templates'][key] == value for key, value in old_fields.items())
        assert all(result[key] == value for key, value in previous.items() if key != 'execution_model_run')
    path.write_bytes(data)
    print(json.dumps(dict(passed=True,bytes=192,templates=16,word_terminators=16,matching_authored_models=15,IST16_current_model='KN01pol1'),ensure_ascii=False))


if __name__ == '__main__':
    main()
