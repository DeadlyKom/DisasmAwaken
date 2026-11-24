"""Архивный T_PERS и действующие базы унарных режимов LANG.

Документация: ../../../Docs/StationScriptFields.md#архивный-t_pers-и-текущая-база-p
"""
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

from ArchivedSourceInventory import ARCHIVE, ARCHIVE_SHA256, load_sources
from CheckControlsArchivedHyperEffect import read_entry
from InspectMarketScriptCommandWrites import inspect_other_commands


ROOT = Path(__file__).resolve().parents[3]


def check():
    sources, _, _ = load_sources()
    source = next(row for row in sources if row['member'] == 'awk6.trd' and row['slot'] == 48)
    lines = source['content'].split(b'\r')
    label = lines.index(b'T_PERS')
    # Проверка подписи и тела архивного обработчика отдельно от байтов машинного файла.
    assert lines[label + 1].decode('cp866') == 'ВКЛ. ПЕРСОНАЖЕЙ'
    assert lines[label + 2:label + 9] == [
        b'\x06\x8c\x054 TAKENUM', b'\x06\x8c\x05 \x06\x83\x03\x8b,t_PERS-1',
        b'$P31', b'\x06\x8c\x05%\x06\x82\x03\x8c,\x05\x8b', b'\x06\x8c\x05\xa9',
        b'\x06\x8c\x05 \x06\x83\x03\x7d,\x05\x7e', b'\x06\x8c\x05$']
    binding_line = b'\x06\x8c\x05g"p":\x05hT_PERS'
    assert lines.count(binding_line) == 1
    assert sha256(ARCHIVE.read_bytes()).hexdigest() == ARCHIVE_SHA256
    with ZipFile(ARCHIVE) as archive:
        origin, archived, _ = read_entry(archive.read('awk6.trd'), b'LANG    C')
    assert origin == 0xC000 and len(archived) == 4204
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 5)
    current = disk[entry['offset']:entry['offset'] + entry['length']]
    assert len(current) == 3864
    profiles = []
    # Сверка всех четырёх обёрток, разрешены только исходные двухбайтовые базы LD DE,nn.
    for address, end, old_base, new_base in (
            (0xC177, 0xC181, 0x9AE5, 0x9A1D),
            (0xC181, 0xC189, 0x9B17, 0x9A1E),
            (0xC189, 0xC191, 0x9B2B, 0x9A32),
            (0xC191, 0xC199, 0x9B3A, 0x9A41)):
        start, stop = address - 0xC000, end - 0xC000
        old, new = archived[start:stop], current[start:stop]
        assert old[:4] == new[:4] == bytes.fromhex('CDEAC611')
        assert int.from_bytes(old[4:6], 'little') == old_base
        assert int.from_bytes(new[4:6], 'little') == new_base
        assert old[6:] == new[6:]
        assert new[6:] == (bytes.fromhex('190877C9') if address == 0xC177 else
                           bytes((0x18, (0xC17D - end) & 255)))
        profiles.append(dict(entry=address, end_exclusive=end, archived_base=old_base,
                             current_base=new_base, archived_hex=old.hex(), current_hex=new.hex(),
                             unchanged_bytes=len(old) - 2))
    assert archived[0xA55:0xA58] == current[0xA55:0xA58] == bytes.fromhex('7077C1')
    # Сверка трёх связанных тел, изменяемые слова перечислены явно, остальные машинные байты обязаны совпасть.
    selector_profiles = []
    for start, end, words in (
            (0xC10E, 0xC177, ((0xC116, 0xD06C, 0xCF18),
                              (0xC12F, 0x9AE4, 0x9A1C), (0xC145, 0x9AE5, 0x9A1D),
                              (0xC169, 0x9AE4, 0x9A1C), (0xC16D, 0x9AE4, 0x9A1C))),
            (0xC355, 0xC362, ((0xC35A, 0x9AE4, 0x9A1C), (0xC35E, 0x9AE4, 0x9A1C))),
            (0xC849, 0xC86F, ((0xC851, 0x9B42, 0x9A49),))):
        old = archived[start - origin:end - origin]
        new = current[start - origin:end - origin]
        allowed = set()
        for address, old_value, new_value in words:
            offset = address - start
            assert old[offset:offset + 2] == old_value.to_bytes(2, 'little')
            assert new[offset:offset + 2] == new_value.to_bytes(2, 'little')
            allowed.update((offset, offset + 1))
        assert all(old[i] == new[i] for i in range(len(old)) if i not in allowed)
        selector_profiles.append(dict(entry=start, end_exclusive=end,
                                      archived_hex=old.hex(), current_hex=new.hex(),
                                      address_word_changes=[dict(operand=pc, archived_value=a, current_value=b)
                                                            for pc, a, b in words],
                                      unchanged_bytes_outside_address_words=len(old) - len(allowed)))
    assert 0xD06C == origin + len(archived) and 0xCF18 == origin + len(current)
    references = []
    for number, raw in enumerate(lines, 1):
        if b'(PERSONAJ)' in raw or b'(SCENA' in raw:
            references.append(dict(line=number, bytes_hex=raw.hex()))
    assert [row['line'] for row in references] == [317, 330, 355, 356, 666, 667]
    # Проверка выбора унарного p в неизменённом исходном сценарии, наличие обработчика само по себе недостаточно.
    source_map_bytes = (ROOT / 'Tools/Disasm/Reports/SourceMap.json').read_bytes()
    script_span = next(row for row in json.loads(source_map_bytes)
                       if row['path'] == 'Source/Text/Data/MarketScript.asm')
    assert (script_span['slot'], script_span['origin'], script_span['length']) == (5, 0xCA8F, 1161)
    assert script_span['offset'] == 0xA8F
    script = current[script_span['offset']:script_span['offset'] + script_span['length']]
    assert len(script) == 1161 and script[-1] == 0 and 0 not in script[:-1]
    command_proof = inspect_other_commands(script, current, disk, manifest)
    assert command_proof['selected_unary_symbols'] == ['K']
    assert not any(row['symbol'] == 'p' for row in command_proof['unary_literal_candidates'])
    assert command_proof['unchanged_literal_command_stream_and_original_entry_positions_required']
    assert command_proof['after_W_handoff_execution_excluded']
    active_p = dict(script_origin=script_span['origin'], script_length=len(script),
                    script_bytes_sha256=sha256(script).hexdigest(),
                    source_map_sha256=sha256(source_map_bytes).hexdigest(),
                    unary_p_literal_candidates=[],
                    literal_p_dispatch_from_original_MarketScript_excluded=True,
                    command_path_proof=command_proof,
                    direct_entry_other_streams_and_whole_game_excluded=False,
                    current_character_or_ABONS_slot_identity_proved=False)
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  original_disk_sha256=manifest['sha256'], author_archive_sha256=ARCHIVE_SHA256,
                  archived_source='awk6.trd:LANG.a', archived_source_sha256=sha256(source['content']).hexdigest(),
                  archived_T_PERS_lines=[dict(line=i + 1, bytes_hex=lines[i].hex())
                                         for i in range(label, label + 9)],
                  archived_binding_line=lines.index(binding_line) + 1,
                  archived_binding_line_hex=binding_line.hex(),
                  archived_machine_sha256=sha256(archived).hexdigest(),
                  current_machine_sha256=sha256(current).hexdigest(), profiles=profiles,
                  selector_profiles=selector_profiles,
                  archived_PERSONAJ_and_SCENA_references=references,
                  archived_PERSONAJ_address=0x9AE4, archived_SCENA_address=0x9AE5,
                  current_GroupCount_address=0x9A1C, current_RecordCount_address=0x9A1D,
                  archived_text_search_start=0xD06C, current_text_search_start=0xCF18,
                  both_text_search_starts_equal_respective_logical_LANG_end=True,
                  current_allocated_suffix_bytes=entry['allocated_length'] - entry['length'],
                  current_allocated_suffix_not_assumed_empty_or_dialogue=True,
                  p_binding=dict(address=0xCA55, symbol=0x70, handler=0xC177, unchanged=True),
                  first_two_archived_bases_distance=50, first_two_current_bases_distance=1,
                  current_physical_array_length_inferred_from_distance=False,
                  current_character_or_ABONS_slot_identity_proved=False,
                  current_ABONS_base=0x99A3, current_p_write_base=0x9A1D,
                  current_p_base_is_not_ABONS=True,
                  original_MarketScript_p_dispatch=active_p,
                  CPU_execution=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ArchivedCharacterModeBasesVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, wrappers=4, unchanged_instruction_bytes=26,
                          old_p_base=0x9AE5, current_p_base=0x9A1D,
                          current_character_identity_proved=False)))
    return result


if __name__ == '__main__':
    check()
