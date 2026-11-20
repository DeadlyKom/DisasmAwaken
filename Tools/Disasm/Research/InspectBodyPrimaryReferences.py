"""Буквальные кандидаты D227 в полном оригинальном TRD, отдельно от косвенных вызовов.

Документация: ../../../Docs/ControlsBodyPrimaryMask.md#поиск-буквального-адреса-в-полном-образе
"""
from hashlib import sha256
import json
import re

from CheckStationFlightCycle import ROOT
from CheckDeletedArticleLoader import decode_hr21


def occurrences(data, word):
    return [offset for offset in range(len(data)-1) if data[offset:offset+2]==word]


def modified_transfer_targets(flow, disk, entries):
    """Цели зарегистрированных изменений CALL/JR, без вывода о неизвестных писателях."""
    path = ROOT/'Tools/Disasm/Reports/ModifiedCode.json'
    registry_bytes = path.read_bytes()
    registry = json.loads(registry_bytes)
    rows = [row for row in registry if row['region']=='Controls'
            and row.get('target_operation','').startswith(('CALL ','JP ','JR ','RET'))]
    assert sorted(row['writer'] for row in rows)==[0xCC6F,0xCC72,0xCEAE,0xD70A,0xD802,0xD8F4]
    code = {row['address']:row for region in flow if region['name']=='Controls'
            for row in region['instructions']}

    def checked(address, operation):
        row = code[address]
        assert row['operation']==operation
        raw = bytes.fromhex(row['hex'])
        start = entries[row['slot']]['offset']+row['offset']
        assert disk[start:start+len(raw)]==raw
        return row

    # Обе ветви подготовки HL замкнуты внутри этого пятикомандного участка.
    for address, operation in ((0xCC66,'LD HL,#CE16'),(0xCC69,'JP P,#CC6F'),
                               (0xCC6C,'LD HL,#CE5D'),(0xCC6F,'LD (#CD31),HL'),
                               (0xCC72,'LD (#CDFC),HL')):
        checked(address,operation)
    result = []
    for row in rows:
        writer = code[row['writer']]
        checked(row['writer'],writer['operation'])
        instruction = checked(row['target_instruction'],row['target_operation'])
        raw = bytes.fromhex(instruction['hex'])
        if row['target_operation'].startswith('CALL '):
            assert (row['writer'],row['target_instruction'],row['target'],row['size']) in (
                (0xCC6F,0xCD30,0xCD31,2),(0xCC72,0xCDFB,0xCDFC,2))
            assert raw==bytes.fromhex('cd16ce')
            targets = [0xCE16,0xCE5D]
        else:
            # Любой байт операнда JR означает одно из 256 знаковых относительных смещений.
            assert row['target_operation'].startswith('JR ') and raw[0]==0x18 and len(raw)==2
            assert row['size']==1 and row['target']==row['target_instruction']+1
            targets = [(row['target_instruction']+2+offset)&65535 for offset in range(-128,128)]
        assert 0xD227 not in targets
        # Компактное описание полного непрерывного диапазона не раздувает отчёт 1024 числами.
        if len(targets)==256:
            assert targets==list(range(targets[0],targets[0]+256))
            domain = dict(first=targets[0],last=targets[-1],count=256)
        else:
            domain = dict(values=targets)
        result.append(dict(writer=row['writer'],instruction=row['target_instruction'],
            operation=row['target_operation'],possible_target_domain=domain,
            target_D227_possible=False))
    return dict(passed=True,registry_sha256=sha256(registry_bytes).hexdigest(),
        registered_transfers_checked=len(result),paths=result,
        CALL_values_checked_from_contiguous_original_prefix=True,
        CALL_original_prefix_entry_required=0xCC66,interference_excluded_by_precondition=True,
        JR_all_256_displacements_checked=True,unregistered_writers_excluded=False,
        code_generation_exhausted=False)


def main():
    reports = ROOT/'Tools/Disasm/Reports'
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert len(disk)==655360 and sha256(disk).hexdigest()==manifest['sha256']
    word = bytes.fromhex('27d2')
    physical_hits = occurrences(disk,word)
    assert physical_hits==[0x6771,0x210A5]

    # Проверка единственного совпадения в логических файлах, включая удалённые записи.
    logical_hits = []
    for entry in manifest['entries']:
        data = disk[entry['offset']:entry['offset']+entry['length']]
        assert sha256(data).hexdigest()==entry['payload_sha256']
        for offset in occurrences(data,word):
            logical_hits.append(dict(slot=entry['slot'],file_offset=offset,
                                     disk_offset=entry['offset']+offset))
    assert logical_hits==[dict(slot=6,file_offset=0x12A5,disk_offset=0x210A5)]
    flow = json.loads((reports/'ControlFlow.json').read_bytes())
    instruction = next(row for region in flow if region['name']=='D3D'
                       for row in region['instructions'] if row['address']==0xD2A4)
    assert (instruction['slot'],instruction['offset'],instruction['operation'],instruction['hex'])==(
        6,0x12A4,'LD (#D227),A','3227d2')
    entry = next(row for row in manifest['entries'] if row['slot']==6)
    assert disk[entry['offset']+0x12A4:entry['offset']+0x12A7]==bytes.fromhex('3227d2')

    # Полный поиск зарегистрированных прямых передач не смешивается с поиском слов в данных.
    direct_calls = [dict(region=region['name'],**row)
                    for region in flow for row in region['instructions']
                    if re.fullmatch(r'(?:CALL|JP) (?:(?:NZ|Z|NC|C|PO|PE|P|M),)?#D227',row['operation'])]
    assert not direct_calls

    # Проверка косвенных JP по опкодам, включая индексные варианты, во всём зарегистрированном Controls.
    controls = [row for region in flow if region['name']=='Controls' for row in region['instructions']]
    entries = {row['slot']:row for row in manifest['entries']}
    register_jumps = []
    for row in controls:
        raw = bytes.fromhex(row['hex'])
        start = entries[row['slot']]['offset']+row['offset']
        assert disk[start:start+len(raw)]==raw
        if raw in (b'\xE9',b'\xDD\xE9',b'\xFD\xE9'):
            register_jumps.append(row)
    assert len(controls)==5632 and not register_jumps

    # Проверка входа по последовательному исполнению, относительному переходу и обычному возврату вызова.
    before_entry = [row for row in controls
                    if row['address']+len(bytes.fromhex(row['hex']))==0xD227]
    assert len(before_entry)==1
    assert (before_entry[0]['address'],before_entry[0]['operation'],before_entry[0]['hex'])==(
        0xD224,'JP #D232','c332d2')
    relative_entries = [row for row in controls
                        if re.fullmatch(r'(?:JR (?:(?:NZ|Z|NC|C),)?|DJNZ )#D227',row['operation'])]
    ordinary_returns = [dict(region=region['name'],**row)
                        for region in flow for row in region['instructions']
                        if row['operation'].startswith(('CALL ','RST '))
                        and (row['address']+len(bytes.fromhex(row['hex'])))&65535==0xD227]
    assert not relative_entries and not ordinary_returns
    controls_region = next(region for region in flow if region['name']=='Controls')
    analysis_root = 0xD227 in controls_region['roots']
    assert analysis_root

    # Таблица перенаправленного RET радара хранит обычные слова, а не раздельные плоскости байтов.
    radar_start = entries[23]['offset']+0x793
    radar_words = [int.from_bytes(disk[radar_start+i:radar_start+i+2],'little') for i in range(0,32,2)]
    assert radar_words==[0xE2DB,0xE2F6,0xE30F,0xE328,0xE341,0xE35A,0xE373,0xE38C,
                         0xE3A5,0xE3BE,0xE3D7,0xE3F0,0xE409,0xE422,0xE43B,0xE454]
    assert 0xD227 not in radar_words

    # Проверка архивного совпадения внутри входного потока, а не в распакованной статье.
    archive = json.loads((reports/'DeletedArticleLoaderVerification.json').read_bytes())
    member = next(row for row in archive['directory_members'] if row['disk_offset']==0x5F00)
    assert archive['passed'] and archive['original_disk_sha256']==manifest['sha256']
    raw = disk[0x5F00:0x5F00+member['sector_count']*256]
    assert raw[:4]==b'hr21'
    packed_bytes = int.from_bytes(raw[6:8],'little')
    assert 0x5F08<=0x6771<0x6773<=0x5F08+packed_bytes
    decoded = decode_hr21(raw)
    assert len(decoded)==member['output_bytes']==6808
    assert sha256(decoded).hexdigest()==member['output_sha256']
    assert decoded==(ROOT/member['decoded_path']).read_bytes()
    assert not occurrences(decoded,word)

    result = dict(passed=True,method='whole_original_TRD_literal_word_and_registered_transfer_search',
        original_disk_sha256=manifest['sha256'],disk_bytes_checked=len(disk),target=0xD227,
        logical_files_checked=len(manifest['entries']),logical_hits=logical_hits,
        physical_word_offsets=physical_hits,registered_direct_transfers=direct_calls,
        registered_controls_instructions_checked=len(controls),
        registered_controls_indirect_register_jumps=register_jumps,
        ordinary_incoming_edges=dict(previous_instruction=before_entry[0],
            previous_instruction_is_unconditional_jump_away=True,
            relative_transfers=relative_entries,CALL_or_RST_return_addresses=ordinary_returns,
            registered_as_disassembly_root=analysis_root,root_is_not_proof_of_game_caller=True,
            arbitrary_RET_targets_or_interrupt_stack_changes_excluded=False),
        radar_RET_table=dict(slot=23,file_offset=0x793,targets=radar_words,
                             target_D227_present=False,arbitrary_stack_RET_targets_excluded=False),
        registered_modified_transfers=modified_transfer_targets(flow,disk,entries),
        D3D_match=dict(instruction=instruction,physical_bank=4,
                       purpose='PreviewPolygonState.LeftHeight',is_CONTROL0_call=False),
        compressed_article_match=dict(disk_offset=0x6771,stream_disk_offset=0x5F00,
            packed_bytes=packed_bytes,decoded_bytes=len(decoded),
            decoded_sha256=sha256(decoded).hexdigest(),decoded_word_offsets=[],
            packed_bytes_not_interpreted_as_CPU_pointer=True),
        computed_or_split_byte_targets_excluded=False,runtime_generated_code_excluded=False,
        all_other_packed_resources_exhausted=False,current_primary_body_caller_proved=False,
        global_unreachability_proved=False,assembly_executed=False,native_execution=False)
    (reports/'BodyPrimaryReferencesInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Проверен весь TRD: два совпадения D227, прямых зарегистрированных передач нет, штатный вызов не установлен.')


if __name__=='__main__':
    main()
