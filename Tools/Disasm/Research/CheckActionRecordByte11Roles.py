"""Реестр подтверждённых обращений к байту #11 объектной записи ACTION."""
from hashlib import sha256
import json
import re
from pathlib import Path
from zipfile import ZipFile
from InspectActionRecordByte11Accesses import byte11_operand

from CheckStationFlightCycle import ROOT, payload
from CheckControlsArchivedHyperEffect import read_entry
from CheckActionArchivedPlayerPanel import compare_player
from CheckActionParameterActivation import flat_action
from CheckMusic import Simulator, PC
from skoolkit.simutils import A, F


ROLES = {
    0x6124: 'входной параметр уведомления ребёнка в состоянии 08',
    0x64A6: 'количество пополнения для подбираемой записи класса 13',
    0x790F: 'нулевой параметр шаблонной записи класса 12',
    0x7A61: 'полный параметр SpawnField11 из текущего набора',
    0x7DE5: 'полный параметр SpawnField11 из изменяемого операнда',
    0x7E55: 'запись 6E после несовместимых проверок класса 06 и 07',
    0xE8EA: 'начальный байт 28 для дочерней записи класса 09, при State02 порог младшего байта потока 0',
    0xF212: 'беззнаковый порог младшего байта случайного слова в состоянии 02',
    0xF3E4: 'беззнаковый порог младшего байта случайного слова в состоянии 10',
    0xF45E: 'начальный порог 46 младшего байта потока 0 для дочерней записи класса 03 в State02',
    0xF59F: 'разрешение уведомления при потерянной цели в состоянии 08',
    0xF630: 'разрешение уведомления при достижении цели в состоянии 08',
    0xF66A: 'уменьшаемый по модулю 256 таймер состояния 07',
    0xF724: 'начальное время 12 после перевода в состояние 07',
}


def incompatible_class_tests(flow):
    """Недостижимость четырёх записей при последовательном входе в исходные проверки."""
    memory=list(flat_action());simulator=Simulator(memory);r=simulator.registers
    first=second=0
    before=list(memory)
    for value in range(256):
        for flags in range(256):
            r[A]=value;r[F]=flags;r[PC]=0x7E45
            visited=[]
            for step in range(5):
                if r[PC]==0x7E5D:break
                assert r[PC] in (0x7E45,0x7E47,0x7E49,0x7E4B)
                visited.append(r[PC]);simulator.opcodes[memory[r[PC]]]()
            else:raise AssertionError('Не достигнут StoreState')
            if value==6:
                assert visited==[0x7E45,0x7E47,0x7E49,0x7E4B];second+=1
            else:
                assert visited==[0x7E45,0x7E47];first+=1
            assert r[A]==value
    assert memory==before and (first,second)==(65280,256)
    # Одинаковый CPU-адрес других загруженных программ не доказывает вход в ACTION.
    flight={'Action','ActionBoot','Controls','ThreeD','Voxel'}
    incoming=[];other_overlays=[]
    for region in flow:
        for row in region['instructions']:
            match=re.fullmatch(r'(?:CALL|JP|JR|DJNZ) (?:(?:[A-Z]+),)?#([0-9A-F]{4})',row['operation'])
            if match and 0x7E45<=int(match[1],16)<0x7E5D:
                item=dict(region=region['name'],pc=row['address'],operation=row['operation'])
                (incoming if region['name'] in flight else other_overlays).append(item)
    assert not incoming
    registry_bytes=(ROOT/'Tools/Disasm/Reports/ModifiedCode.json').read_bytes()
    modifications=[row for row in json.loads(registry_bytes)
        if row.get('target_region',row['region'])=='Action'
        and row['target']<0x7E5D and row['target']+row['size']>0x7E42]
    assert not modifications
    return dict(profiles=65536,first_comparison_exits=first,second_comparison_exits=second,
        start=0x7E45,stop=0x7E5D,unreached_writer_addresses=[0x7E4D,0x7E51,0x7E55,0x7E59],
        A_preserved_and_RAM_unchanged=True,registered_direct_incoming_in_flight_regions=incoming,
        same_numeric_targets_in_other_overlays=other_overlays,
        modified_code_registry_sha256=sha256(registry_bytes).hexdigest(),registered_modifications=modifications,
        initial_CP_flags_overwrite_verified=True,original_code_and_no_IRQ_required=True,
        computed_entries_returns_and_unregistered_code_writers_not_excluded=True,
        globally_unreachable_in_all_contexts_proved=False)


def check_companion_regions(flow, functions):
    """Все зарегистрированные индексные операнды #11 в совместимых кодовых областях."""
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    regions = {'Action', 'ActionBoot', 'Controls', 'Voxel', 'ThreeD'}
    counts, accesses = {}, []
    for region in flow:
        if region['name'] not in regions:
            continue
        counts[region['name']] = len(region['instructions'])
        for row in region['instructions']:
            raw = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            if not re.search(r'\((?:IX|IY)\s*\+\s*#11\)', row['operation']):
                continue
            function = next(item for item in functions if item['slot'] == row['slot']
                            and item['offset'] <= row['offset'] < item['end_offset'])
            visual = (region['name'], row['address']) in {('Action', 0x6DF4), ('Voxel', 0xEC7A)}
            source = (ROOT / function['path']).read_text(encoding='utf-8')
            byte11_operand(row['address'], row['operation'], source)
            accesses.append(dict(region=region['name'], pc=row['address'], operation=row['operation'],
                                 path=function['path'], structure='FVisualEffect' if visual else 'FActionRecord'))
    assert set(counts) == regions
    assert {(row['region'], row['pc']) for row in accesses} == (
        {('Action', pc) for pc in ROLES} | {('Action', 0x6DF4), ('Voxel', 0xEC7A)})
    voxel = next(row for row in accesses if row['region'] == 'Voxel')
    assert voxel['operation'] == 'LD (IY+#11),#00'
    return dict(original_disk_sha256=manifest['sha256'], instructions_checked=sum(counts.values()),
                regions=counts, indexed_accesses=accesses, object_accesses=len(ROLES),
                distinct_visual_effect_accesses=2, unregistered_indirect_accesses_excluded=False)


def inspect_decay_state_initializers(flow, functions):
    """Индексные записи по #0A и связь непосредственного State07 с таймером."""
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    regions = {'Action', 'ActionBoot', 'Controls', 'Voxel', 'ThreeD'}
    aliases = {('Action', 0x6940): 'FActionWideVector.Component2.Byte2',
               ('Voxel', 0xEC61): 'FVisualEffect.SavedHL',
               ('Controls', 0xEC36): 'ControlsScrollPatchConst.TargetLow'}
    register_writers = {0x65CD: 'SavedStateCode, проверен на равенство #0D',
                        0xEFAF: 'SavedStateCode', 0xEFF9: 'SavedStateCode',
                        0xF3D4: 'TimedResumeCode', 0xF840: 'выбор между #02 и #05'}
    by_kind = {'direct_value': [], 'register_value': [], 'other_layout': []}
    checked = 0
    for region in flow:
        if region['name'] not in regions:
            continue
        for row in region['instructions']:
            checked += 1
            data = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(data)] == data
            match = re.fullmatch(r'LD \((IX|IY)\+#0A\),(#\w{2}|[ABCDEHL])', row['operation'])
            if not match:
                continue
            site = region['name'], row['address']
            function = next(item for item in functions if item['slot'] == row['slot']
                            and item['offset'] <= row['offset'] < item['end_offset'])
            name = aliases.get(site, 'FActionRecord.StateCode')
            assert name in (ROOT / function['path']).read_text(encoding='utf-8'), (site, name)
            fact = dict(region=site[0], pc=site[1], bytes=row['hex'], path=function['path'], field=name)
            operand = match[2]
            if site in aliases:
                by_kind['other_layout'].append(fact)
            elif operand.startswith('#'):
                by_kind['direct_value'].append(dict(fact, value=int(operand[1:], 16)))
            else:
                by_kind['register_value'].append(dict(fact, operand=operand, source=register_writers[site[1]]))

    assert {row['pc'] for row in by_kind['register_value']} == set(register_writers)
    assert {(row['region'], row['pc']) for row in by_kind['other_layout']} == set(aliases)
    assert [row['pc'] for row in by_kind['direct_value'] if row['value'] & 0x7F == 7] == [0xF720]
    action = {row['address']: row for region in flow if region['name'] == 'Action'
              for row in region['instructions']}
    assert [action[pc]['hex'] for pc in (0xF720, 0xF724, 0xF728, 0xF66A)] == [
        'dd360a07', 'dd361112', 'c9', 'dd3511']
    table_entry = 0xEF50 + 2 * 7
    runtime = flat_action()
    assert int.from_bytes(bytes(runtime[table_entry:table_entry + 2]), 'little') == 0xF66A
    return dict(instructions_checked=checked, sites=by_kind,
                direct_state07_writer=0xF720, initial_counter_writer=0xF724, initial_counter=18,
                state07_dispatch_word=table_entry, state07_target=0xF66A,
                indirect_and_register_derived_state07_writes_excluded=False)


def inspect_literal_record11_aliases():
    """Абсолютные байтовые/словные операнды и непосредственные указатели к #11 всех исходных слотов."""
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    canonical = [0xA100 + 0x40 * index + 0x11 for index in range(26)]
    player_alias = 0xA780 + 0x11
    watched = set(canonical) | {player_alias}
    upper_watched = {address + 0x4000 for address in watched}
    all_watched = watched | upper_watched
    pointer_starts = all_watched | {address - 1 for address in all_watched}
    regions = {'Action', 'ActionBoot', 'Controls', 'ThreeD', 'Voxel'}
    counts, accesses, pointers, upper_accesses, upper_pointers = {}, [], [], [], []
    pair = r'(?:HL|DE|BC|SP|IX|IY)'
    for region in flow:
        if region['name'] not in regions:
            continue
        counts[region['name']] = len(region['instructions'])
        for row in region['instructions']:
            raw = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            operation = row['operation']
            if operation.startswith(('IN ', 'OUT ')):
                continue
            for match in re.finditer(r'\(#([0-9A-F]{4})\)', operation):
                target = int(match[1], 16)
                word = re.fullmatch(r'LD ' + pair + r',\(#[0-9A-F]{4}\)|LD \(#[0-9A-F]{4}\),' + pair, operation)
                width = 2 if word else 1
                touched = all_watched.intersection(range(target, target + width))
                if touched:
                    result = upper_accesses if touched <= upper_watched else accesses
                    result.append(dict(region=region['name'], pc=row['address'], operation=operation,
                                       width=width, addresses=sorted(touched)))
            match = re.fullmatch(r'LD ' + pair + r',#([0-9A-F]{4})', operation)
            if match and int(match[1], 16) in pointer_starts:
                address = int(match[1], 16)
                result = upper_pointers if address >= 0xC000 else pointers
                result.append(dict(region=region['name'], pc=row['address'], operation=operation))
    assert set(counts) == regions and sum(counts.values()) == 25702
    assert len(canonical) == 26 and len(watched) == 27
    assert not accesses and not pointers
    assert not upper_accesses
    assert [(row['region'],row['pc'],row['operation']) for row in upper_pointers] == [
        ('Controls',0xE107,'LD DE,#E211'),('Controls',0xE145,'LD DE,#E211')]
    # Проверка реального ресурса Controls, числовой адрес верхнего окна не определяет физический банк.
    symbols_path=reports/'Symbols.json';symbols=json.loads(symbols_path.read_bytes())
    assert symbols['ControlsThreeRowGlyphs.Solid00']==0xE211
    map_path=reports/'SourceMap.json';mapping=json.loads(map_path.read_bytes())
    glyphs=[row for row in mapping if row['path']=='Source/Controls/Data/ThreeRowGlyphs.asm']
    assert len(glyphs)==1
    glyphs=glyphs[0]
    assert glyphs['slot']==23 and glyphs['origin']==0xE1B1 and glyphs['length']==192
    glyph_start=entries[23]['offset']+glyphs['offset']
    assert sha256(disk[glyph_start:glyph_start+192]).hexdigest()==glyphs['sha256']
    control={row['address']:row for group in flow if group['name']=='Controls' for row in group['instructions']}
    for pc,operation in {0xE10A:'JP P,#E110',0xE10D:'LD DE,#E241',0xE110:'CALL #E14E',
                         0xE148:'JP P,#E14E',0xE14B:'LD DE,#E241'}.items():
        assert control[pc]['operation']==operation
    helper=[row for pc,row in control.items() if 0xE14E<=pc<0xE191]
    assert helper and all(not row['operation'].startswith(('OUT ','CALL ','RST ')) for row in helper)
    for row in upper_pointers:
        row.update(pointed_symbol='ControlsThreeRowGlyphs.Solid00',expected_upper_bank=1,
            source=glyphs['path'],bank2_numeric_alias=0xA211,
            original_Control_bank1_fetch_helper_and_no_IRQ_required=True,
            physical_Record_Unknown11_access_in_qualified_context=False,
            arbitrary_paging_or_copied_code_contexts_excluded=False)
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        source_map_sha256=sha256(map_path.read_bytes()).hexdigest(),
        symbols_sha256=sha256(symbols_path.read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), original_instruction_counts=counts,
        original_instructions_checked=sum(counts.values()), canonical_Record_Unknown11_addresses=canonical,
        separate_PLAYER_alias_address=player_alias, PLAYER_alias_role_not_assigned_from_record_type=True,
        absolute_byte_and_overlapping_word_accesses=accesses,
        immediate_register_pair_pointers_to_fields_or_previous_byte=pointers,
        upper_bank2_numeric_alias_addresses=sorted(upper_watched),
        upper_alias_absolute_byte_and_word_accesses=upper_accesses,
        upper_alias_immediate_pointer_candidates=upper_pointers,
        word_access_starting_one_byte_before_field_included=True,
        indexed_and_computed_pointer_accesses_not_excluded=True,
        block_stack_and_ROM_accesses_not_excluded=True,
        other_loaded_overlays_not_interpreted_as_flight_owners=True,
        complete_consumer_graph_proved=False, code_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'ActionRecordByte11LiteralAliasesInspection.json').write_text(
        json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print('25702 инструкции, 26 байтов #11 и отдельный PLAYER-псевдоним, абсолютных перекрытий нет.')
    return result


def check_archived_spawn_field(archive):
    source_disk = archive.read('awk1.trd')
    generator = read_entry(source_disk, b'OBJGENERa')[1].split(b'\r')
    setter = read_entry(source_disk, b'BODY    a')[1].split(b'\r')
    parameters = read_entry(source_disk, b'3DTABS  a')[1].split(b'\r')
    assert generator[374:377] == [b'\x06\x8c\x05 \x06\x83\x03~,(PSSK+1)',
        b'\x06\x8c\x05+\x06\x83\x05|', b'\x06\x8c\x05 \x06\x83\x03\x83+LZS),\x05~']
    assert generator[890:892] == [b'PSSK\x06\x88\x05+\x06\x83#20',
        b'\x06\x8c\x05 \x06\x83\x03\x83+LZS),\x05~']
    assert setter[667] == b'\x06\x8c\x05 \x06\x83(PSSK+1),\x05~'
    comment = 'СРЕДНЯЯ СКОРОСТРЕЛЬНОСТЬ КОРАБЛЕЙ'
    assert parameters[159] == comment.encode('cp866')
    energy_comments = ['СРЕДНИЙ УРОВЕНЬ ЭНЕРГИИ КОРАБЛЕЙ', 'МАКСИМАЛЬНЫЙ УРОВЕНЬ ЭНЕРГИИ КОРАБЛЕЙ']
    assert parameters[157:159] == [value.encode('cp866') for value in energy_comments]
    assert setter[661] == b'\x06\x8c\x05 \x06\x83(PSUEK+1),\x05~'
    assert setter[664] == b'\x06\x8c\x05 \x06\x83(PMUEK+1),\x05~'
    assert generator[387] == b'\x06\x8c\x05 \x06\x83\x03~,(PSUEK+1)'
    assert generator[390] == b'\x06\x8c\x05 \x06\x83\x03~,(PMUEK+1)'
    assert generator[902:904] == [b'PSUEK\x06\x87\x05+\x06\x8350',
                                  b'PMUEK\x06\x87\x05 \x06\x83\x03{,100']

    origin, archived, _ = read_entry(archive.read('awk5.trd'), b'SP      C')
    current = bytes(flat_action())
    assert origin == 0x6000
    old_creator = archived[0x7E75-origin:0x7F3E-origin]
    new_creator = current[0x7DD4:0x7E9D]
    assert len(old_creator) == len(new_creator) == 201
    relocations = [(0x7DD4 + index, old, new)
                   for index, (old, new) in enumerate(zip(old_creator, new_creator)) if old != new]
    assert relocations == [(0x7DD9, 0xD7, 0xC6), (0x7DF9, 0xEC, 0xDB), (0x7E02, 0xDE, 0xCD),
                          (0x7E1F, 0xEE, 0xDD), (0x7E8D, 0xB0, 0xCC), (0x7E8E, 0xAB, 0xAA)]
    assert archived[0x7E84-origin:0x7E89-origin] == current[0x7DE3:0x7DE8] == bytes.fromhex('F620DD7711')
    assert archived[0x7C47-origin:0x7C49-origin] == current[0x7BA6:0x7BA8] == bytes.fromhex('3826')
    assert archived[0xAD79-origin:0xAD7D-origin] == bytes.fromhex('7E32487C')
    assert current[0xACA6:0xACAA] == bytes.fromhex('7E32E47D')
    assert archived[0x7AFE-origin:0x7B05-origin] == bytes.fromhex('3A487CB5DD7711')
    assert current[0x7A5D:0x7A64] == bytes.fromhex('3AE47DB5DD7711')
    assert archived[0x7C6B-origin:0x7C6F-origin] == current[0x7BCA:0x7BCE] == bytes.fromhex('3802D1C9')
    assert archived[0xAD6F-origin:0xAD79-origin] == bytes.fromhex('7E326B7C237E326D7C23')
    assert current[0xAC9C:0xACA6] == bytes.fromhex('7E32077E237E32097E23')
    assert archived[0x7B28-origin:0x7B30-origin] == bytes.fromhex('3A6B7CB56F3A6D7C')
    assert current[0x7A87:0x7A8F] == bytes.fromhex('3A077EB56F3A097E')
    assert archived[0x7EA7-origin:0x7EB5-origin] == current[0x7E06:0x7E14] == bytes.fromhex(
        'F6322664BC38027C3DDD77137BF6')
    classes = read_entry(source_disk, b'EQUS    a')[1].split(b'\r')
    assert classes[336:338] == [bytes.fromhex(value) for value in (
        '545f55464f068705660682233036fe93948e', '545f55464f32068605660682233037fe93948e32')]
    ufo_source = generator[929:939]
    assert ufo_source == [bytes.fromhex(value) for value in (
        '068c05200683037e2c05832b5459504529', '068c052c0683545f55464f',
        '068c05c320474e523139', '068c052c068337', '068c05c320474e523139',
        '068c0520068303832b454e45524759292c323430', '068c0520068303832b4d454e45292c323530',
        '068c0520068303832b4c5a53292c313130', '068c0520068303832b464f52534147292c30',
        '474e523139')]
    ufo_code = bytes.fromhex('DD7E12 FE06 2014 FE07 2010 DD3613F0 DD3622FA DD36116E DD362400')
    assert archived[0x7EE3-origin:0x7EFE-origin] == current[0x7E42:0x7E5D] == ufo_code
    assert archived.count(ufo_code) == 1
    return dict(author_symbol='PSSK', author_parameter_comment=comment,
                author_lines=dict(OBJGENER=[375, 891], BODY=668, three_d_tables=160),
                compared_initializer_bytes=201, differing_address_bytes=relocations,
                archived=dict(member='awk5.trd', file='SP.C', writer=0xAD7A,
                              alternate_reader=0x7AFE, stored_to_relative_offset=0x7C48,
                              fixed_OR_operand=0x7E85),
                current=dict(writer=0xACA7, alternate_reader=0x7A5D,
                             stored_to_OR_operand=0x7DE4, corresponding_relative_offset=0x7BA7),
                energy_pair=dict(field_offsets=[12, 13], author_symbols=['PSUEK', 'PMUEK'],
                    author_comments=energy_comments,
                    archived_writer_pcs=[0xAD70, 0xAD75], archived_alternate_reader_pcs=[0x7B28, 0x7B2D],
                    archived_targets=[0x7C6B, 0x7C6D], archived_target_opcodes=['JR C', 'POP DE'],
                    archived_initializer_operands=[0x7EA8, 0x7EAA],
                    current_writer_pcs=[0xAC9D, 0xACA2], current_alternate_reader_pcs=[0x7A87, 0x7A8C],
                    current_targets=[0x7E07, 0x7E09], current_target_initial_values=[50, 100]),
                incompatible_class_initializers=dict(source='awk1.trd:OBJGENER.a',
                    source_lines=list(range(930, 940)), source_hex=[line.hex() for line in ufo_source],
                    class_definition_lines=[337, 338], class_symbols={'T_UFO': 6, 'T_UFO2': 7},
                    class_definition_hex=[line.hex() for line in classes[336:338]],
                    original_machine_bytes_hex=ufo_code.hex(), archived_start=0x7EE3,
                    current_start=0x7E42, byte_count=len(ufo_code),
                    writes=[dict(archived_field='ENERGY', current_field='EffectReserve', immediate=0xF0),
                            dict(archived_field='MENE', current_field='ReserveCeiling', immediate=0xFA),
                            dict(archived_field='LZS', current_field='Unknown11', immediate=0x6E),
                            dict(archived_field='FORSAG', current_field='OffsetScaleHigh', immediate=0)],
                    sequential_branches_must_match_both_classes=True),
                historical_source_and_compiled_destinations_differ=True,
                author_comment_used_as_current_global_field_name=False)


def main():
    reports = ROOT / 'Tools/Disasm/Reports'
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    action = next(region for region in flow if region['name'] == 'Action')
    all_functions = json.loads((reports / 'Functions.json').read_bytes())
    companion_regions = check_companion_regions(flow, all_functions)
    functions = [row for row in all_functions if row['region'] == 'Action']
    indexed = [row for row in action['instructions'] if re.search(r'\((?:IX|IY)\s*\+\s*#11\)', row['operation'])]
    assert {row['address'] for row in indexed} == set(ROLES) | {0x6DF4}
    rows = []
    for row in indexed:
        function = next(item for item in functions if item['slot'] == row['slot']
                        and item['offset'] <= row['offset'] < item['end_offset'])
        source = (ROOT / function['path']).read_text(encoding='utf-8')
        if row['address'] == 0x6DF4:
            assert row['operation'] == 'LD H,(IX+#11)' and 'FVisualEffect.FrameHeight' in source
            continue
        byte11_operand(row['address'], row['operation'], source)
        rows.append(dict(pc=row['address'], operation=row['operation'], path=function['path'],
                         role=ROLES[row['address']]))

    symbols = json.loads((reports / 'Symbols.json').read_bytes())
    indirect = symbols['Action.RequestAimOrCollectTarget.Entry.ReadPayload']
    code = {row['address']: row for row in action['instructions']}
    prefix = b''.join(bytes.fromhex(code[indirect + offset]['hex']) for offset in (0, 1, 3, 4, 5, 7, 8))
    assert prefix == bytes.fromhex('7D C6 11 6F 5E C6 EE 6F 7E')
    assert 0x12 + 0x11 + 0xEE == 0x111
    # Границы проверок берём из самого потока, между CP нет изменения A.
    before_write = [row for row in action['instructions'] if 0x7E40 <= row['address'] < 0x7E55]
    comparisons = [row['operation'] for row in before_write if row['operation'].startswith('CP ')]
    assert comparisons == ['CP #06', 'CP #07']
    assert sum(row['operation'].startswith('JR NZ,') for row in before_write) == 2
    start = next(index for index, row in enumerate(before_write) if row['operation'] == 'CP #06')
    tests = [row['operation'] for row in before_write[start:start + 4]]
    assert tests[0] == 'CP #06' and tests[2] == 'CP #07'
    assert tests[1] == tests[3] and tests[1].startswith('JR NZ,')
    contradictory_tests=incompatible_class_tests(flow)
    # Сопоставление архивного LZS с параметром происхождения текущей ракеты.
    archive_path = ROOT / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenSources.zip'
    archive_hash = sha256(archive_path.read_bytes()).hexdigest()
    assert archive_hash == 'd3a9efb3b7d4dbd9a2c44f5ed4d43801723a2a9f6393e7266c7ebb57c6c3647b'
    with ZipFile(archive_path) as archive:
        _, equs, _ = read_entry(archive.read('awk1.trd'), b'EQUS    a')
        archived_spawn_field = check_archived_spawn_field(archive)
    source_lines = equs.split(b'\r')
    assert b'LZS\x06\x89\x05f\x06\x8217' in source_lines
    owner_note = 'П LZS'.encode('cp866') + b'\x06\x820 ' + 'РАКЕТА ПЕРСОНАЖА <>0 ИГРОКА'.encode('cp866')
    assert owner_note in source_lines
    shooter_note = 'П RAND КТО ПУСТИЛ РАКЕТУ'.encode('cp866')
    target_note = 'П MSPD НА КОГО НАПРАВЛЕНА РАКЕТА'.encode('cp866')
    assert shooter_note in source_lines and target_note in source_lines
    player = compare_player(archive_path)
    assert player['authored_bytes'] == 21 and player['current_player'] == 0xA780
    assert 0xA100 + 64 * 0x1A == player['current_player']
    expected = {0x60D7: ('LD A,#01', '3e01'), 0x60D9: ("EX AF,AF'", '08'),
                0xF26C: ("EX AF,AF'", '08'), 0xF26D: ('XOR A', 'af'),
                0xF26E: ("EX AF,AF'", '08'), 0xF27D: ('JP #60E8', 'c3e860'),
                0x6124: ('LD (IY+#11),A', 'fd7711'),
                0x60E6: ('LD B,#1A', '061a'),
                0x611D: ('LD (IY+#0D),B', 'fd700d'),
                0x6120: ('LD (IY+#0F),C', 'fd710f')}
    original = payload(17)
    ownership_operations = []
    for address, (operation, encoded) in expected.items():
        row = code[address]
        assert row['slot'] == 17 and row['operation'] == operation and row['hex'] == encoded
        assert original[row['offset']:row['offset'] + len(bytes.fromhex(encoded))] == bytes.fromhex(encoded)
        ownership_operations.append(dict(address=address, operation=operation, hex=encoded))
    report = dict(passed=True, control_flow_sha256=sha256(flow_bytes).hexdigest(),
                  producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  functions_sha256=sha256((reports / 'Functions.json').read_bytes()).hexdigest(),
                  original_disk_sha256=companion_regions['original_disk_sha256'],
                  indexed_source_sha256={path: sha256((ROOT / path).read_bytes()).hexdigest()
                      for path in sorted({row['path'] for row in companion_regions['indexed_accesses']})},
                  cross_bank_indexed_operand_audit=companion_regions,
                  indexed_decay_state_initializers=inspect_decay_state_initializers(flow, all_functions),
                  indexed_object_accesses=rows, excluded_visual_effect_access=0x6DF4,
                  indirect_pickup_reader=indirect + 8, indexed_contexts_audited=True,
                  unused_sequential_class_6_and_7_block=contradictory_tests,
                  archived_spawn_field=archived_spawn_field,
                  archived_lzs_ownership=dict(archive_sha256=archive_hash,
                      source='awk1.trd:EQUS.a', field_offset=17, note_cp866_hex=owner_note.hex(),
                      player_initializer_value=1, character_initializer_value=0,
                      shooter_note_cp866_hex=shooter_note.hex(), target_note_cp866_hex=target_note.hex(),
                      player_shooter_index=0x1A, player_address=player['current_player'],
                      matched_archived_player_bytes=player['authored_bytes'],
                      current_original_operations=ownership_operations,
                      ownership_does_not_replace_other_state_and_class_roles=True),
                  original_function_models_used=[
                      'ActionTimedDecayStateVerification.json', 'ActionLinkedTargetStateVerification.json',
                      'ActionTimedLinkedStateVerification.json', 'ActionTractorCollectVerification.json',
                      'ActionSpawnedClass3ThresholdVerification.json',
                      'ActionChildInitialByte11Verification.json'],
                  whole_program_indirect_accesses_excluded=False, assembly_executed=False)
    for name in report['original_function_models_used']:
        assert json.loads((reports / name).read_bytes())['passed']
    report['original_function_model_sha256'] = {
        name: sha256((reports / name).read_bytes()).hexdigest()
        for name in report['original_function_models_used']}
    report['retained_function_models_rerun_in_this_check'] = False
    (reports / 'ActionRecordByte11RolesVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Сверены 25702 инструкции, 14 индексных обращений объекта, два обращения высоты эффекта и косвенный подбор.')


def check_state0E_free_link_byte11():
    """State0E класса 09 при освобождённой цели, все значения байта #11.

    Исходные обработчики и общий арифметический хвост исполняются полностью.
    Подготовлены запись, ссылка и CPU-контекст, создание ребёнка и IRQ не исполняются.
    """
    from CheckActionParameterActivation import initial_registers
    from skoolkit.simutils import SP
    flat=list(flat_action())
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    action_entry=entries[17]
    assert payload(17)==disk[action_entry['offset']:action_entry['offset']+action_entry['length']]
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    instructions=next(row['instructions'] for row in flow if row['name']=='Action')
    by_pc={row['address']:row for row in instructions}
    read_pc=next(row['address'] for row in instructions
                 if 0xF009<=row['address']<0xF03D and row['operation']=='LD A,(HL)')
    write_pc=next(row['address'] for row in instructions
                  if row['address']>=0xC000 and row['operation']=='LD (HL),A')
    watched=0xA711

    class ByteMemory(list):
        watching=False
        cpu=None

        def __init__(self,values):
            super().__init__(values)
            self.events=[]

        def observe(self,operation,index,value):
            if self.watching and index==watched:
                self.events.append(dict(operation=operation,pc=self.cpu.registers[PC],value=value))

        def __getitem__(self,index):
            value=super().__getitem__(index)
            if isinstance(index,int):
                self.observe('read',index,value)
            elif self.watching and watched in range(*index.indices(len(self))):
                self.observe('read',watched,super().__getitem__(watched))
            return value

        def __setitem__(self,index,value):
            if isinstance(index,int):
                self.observe('write',index,value)
            elif self.watching:
                for address,byte in zip(range(*index.indices(len(self))),value):
                    self.observe('write',address,byte)
            super().__setitem__(index,value)

    visited=set()
    profiles=[]
    for value in range(256):
        memory=ByteMemory(flat)
        memory[0xA700:0xA740]=[0]*64
        memory[0xA701]=1
        memory[0xA70A]=0x0E
        memory[0xA70B]=1
        memory[0xA711]=value
        memory[0xA712]=9
        memory[0xA140:0xA142]=[0,128]
        memory[0xBFFE:0xC000]=[255,63]
        cpu=Simulator(memory,config={'fast_ldir':False})
        memory.cpu=cpu
        # Положительный контроль наблюдателя выполняет настоящие LD A,(HL) и LD (HL),A.
        cpu.registers[6],cpu.registers[7],cpu.registers[A]=watched>>8,watched&255,value
        memory.watching=True
        for pc in (read_pc,write_pc):
            cpu.registers[PC]=pc
            cpu.run()
        memory.watching=False
        assert [event['operation'] for event in memory.events]==['read','write']
        assert all(event['value']==value for event in memory.events)
        memory.events.clear()
        cpu.registers[:]=initial_registers(0xF009,ix=0xA700)
        memory.watching=True
        for steps in range(50000):
            pc=cpu.registers[PC]
            if pc==0x3FFF:break
            visited.add(pc)
            cpu.run()
        else:
            raise AssertionError(('instruction_limit',value,hex(cpu.registers[PC])))
        memory.watching=False
        assert not memory.events,(value,memory.events)
        assert memory[watched]==value and memory[0xA70A]==1 and memory[0xA70B]==255
        assert cpu.registers[SP]==0xC000
        profiles.append(dict(byte11=value,final_byte11=memory[watched],final_state=1,
                             final_link=255,instructions=steps))
    # Сверка исходных инструкций всех посещённых мест до допустимой самомодификации хвоста.
    for pc in visited|{read_pc,write_pc}:
        row=by_pc[pc]
        raw=bytes.fromhex(row['hex'])
        position=entries[row['slot']]['offset']+row['offset']
        assert bytes(flat[pc:pc+len(raw)])==raw==disk[position:position+len(raw)]
    report=dict(passed=True,cases=len(profiles),profiles=profiles,
                original_disk_sha256=manifest['sha256'],
                original_instruction_sites_checked=len(visited|{read_pc,write_pc}),
                original_site_bytes_checked_before_runtime_operand_patches=True,
                byte11_CPU_accesses=0,observer_read_and_write_controls_passed=True,
                complete_handler_class_dispatch_and_transform_tail_executed=True,
                prepared_class=9,prepared_saved_state=0,prepared_linked_header=0x8000,
                initial_geometry_and_records_prepared=True,child_creation_executed=False,
                other_State0E_paths_exhausted=False,IRQ_executed=False,
                native_execution=False,assembly_executed=False)
    destination=ROOT/'Tools/Disasm/Reports/ActionState0EFreeLinkByte11Verification.json'
    destination.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,cases=len(profiles),instruction_sites=len(visited),
                         report=destination.relative_to(ROOT).as_posix())))
    return report


def check_attack_threshold_domain():
    """Все пары порога и L до попытки атаки либо создания ракеты, без исполнения детей.

    Документация ../../../Docs/ActionObjectRecords.md#порог-выбора-связанной-атаки
    """
    from collections import Counter
    from CheckMusic import get_registers
    from CheckMusicGateTicks import Memory

    memory = Memory(flat_action())
    memory[0xA112], memory[0xA114] = 0, 0
    cpu = Simulator(memory)
    counts, matrices = {}, []
    for state, entry, attack_call in ((2, 0xF211, 0xF217), (16, 0xF3E3, 0xF3EA)):
        paths = Counter()
        matrix = bytearray()
        for threshold in range(256):
            memory.recording = False
            memory[0xA111] = threshold
            for low in range(256):
                cpu.registers[:] = get_registers({'PC': entry, 'SP': 0xBFFE,
                    'IX': 0xA100, 'HL': 0x5F00 | low}, None, False)
                memory.writes, memory.recording = [], True
                for _ in range(24):
                    pc = cpu.registers[PC]
                    if pc in (attack_call, 0xF23C, 0xF0F8):
                        break
                    cpu.run()
                else:
                    raise AssertionError(('Не достигнута граница выбора', state, threshold, low))
                memory.recording = False
                expected = attack_call if low < threshold else 0xF23C if low == 0xF0 else 0xF0F8
                assert cpu.registers[PC] == expected and not memory.writes, (state, threshold, low)
                code = 0 if expected == attack_call else 1 if expected == 0xF23C else 2
                matrix.append(code)
                paths[('linked_attack_call', 'missile_create_call', 'common_tail')[code]] += 1
        counts[f'{state:02X}'] = dict(paths)
        matrices.append(matrix)
    assert matrices[0] == matrices[1]
    assert counts['02'] == counts['10'] == dict(linked_attack_call=32640,
        missile_create_call=241, common_tail=32655)
    # Установление причины отказа по фактически исполненному условному переходу.
    rejection = {0xF224: 'low', 0xF22A: 'high', 0xF232: 'class', 0xF239: 'delay'}
    profiles = [(0xF0, 0xF0, high, 0, 0) for high in range(256)]
    profiles.extend((0xF0, 0xF0, 0x5F, kind, 0) for kind in range(256))
    profiles.extend((0xF0, 0xF0, 0x5F, 0, delay) for delay in range(256))
    profiles.extend(((0xF1, 0xF0, 0xFF, 0, 0), (0xF0, 0xF1, 0xFF, 0, 0)))
    matrix_counts = {}
    visited = set()
    for state, entry, attack_call in ((2, 0xF211, 0xF217), (16, 0xF3E3, 0xF3EA)):
        paths = Counter()
        for threshold, low, high, kind, delay in profiles:
            memory.recording = False
            memory[0xA111], memory[0xA112], memory[0xA114] = threshold, kind, delay
            cpu.registers[:] = get_registers({'PC': entry, 'SP': 0xBFFE,
                'IX': 0xA100, 'HL': (high << 8) | low}, None, False)
            memory.writes, memory.recording = [], True
            previous = entry
            for _ in range(24):
                pc = cpu.registers[PC]
                if pc in (attack_call, 0xF23C, 0xF0F8):
                    break
                visited.add(pc)
                previous = pc
                cpu.run()
            else:
                raise AssertionError(('Не достигнута граница выбора', state, threshold, low, high, kind, delay))
            memory.recording = False
            actual = rejection[previous] if pc == 0xF0F8 else 'attack' if pc == attack_call else 'missile'
            expected = ('attack' if low < threshold else 'low' if low != 0xF0 else
                        'high' if high < 0x5F else 'class' if kind == 9 else
                        'delay' if delay != 0 else 'missile')
            assert actual == expected and not memory.writes, (state, threshold, low, high, kind, delay)
            paths[actual] += 1
        matrix_counts[f'{state:02X}'] = dict(paths)
    assert matrix_counts['02'] == matrix_counts['10'] == {
        'low': 1, 'high': 95, 'class': 1, 'delay': 255, 'attack': 1, 'missile': 417}
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    slots = {entry['slot']: entry['offset'] for entry in manifest['entries']}
    flow = json.loads((reports / 'ControlFlow.json').read_bytes())
    action = next(region for region in flow if region['name'] == 'Action')
    originals = {row['address']: row for row in action['instructions']}
    for pc in visited:
        row = originals[pc]
        raw = bytes.fromhex(row['hex'])
        offset = slots[row['slot']] + row['offset']
        assert bytes(memory[pc:pc + len(raw)]) == disk[offset:offset + len(raw)] == raw
    result = dict(passed=True, total_cases=131072, all_threshold_and_low_byte_pairs=True,
        entries=[0xF211, 0xF3E3], stop_before_linked_attack_call=[0xF217, 0xF3EA],
        stop_before_missile_create_call=0xF23C, common_tail_stop=0xF0F8,
        counts=counts, matrices_equal=True, selection_matrix_sha256=sha256(matrices[0]).hexdigest(),
        matrix_order='threshold_0_to_255_then_L_0_to_255',
        matrix_codes=dict(linked_attack_call=0, missile_create_call=1, common_tail=2),
        fixture_H=0x5F, fixture_ClassCode=0, fixture_MissileDelay=0,
        missile_create_possible_threshold_inclusive=[0, 0xF0],
        missile_create_excluded_threshold_inclusive=[0xF1, 0xFF],
        missile_gate_cases=2 * len(profiles), missile_gate_counts=matrix_counts,
        whole_high_class_delay_domains_varied_one_at_a_time=True,
        missile_gate_original_instruction_positions=len(visited), original_disk_sha256=manifest['sha256'],
        memory_writes_in_executed_prefixes=0, children_executed=False,
        random_stream_distribution_proved=False, full_state_entry_executed=False,
        IRQ_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'ActionAttackThresholdDomainVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return result


if __name__ == '__main__':
    main()
