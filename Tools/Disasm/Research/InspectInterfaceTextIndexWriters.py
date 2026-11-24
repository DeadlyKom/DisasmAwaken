"""Абсолютные писатели 46 полей TextIndex с разделением банкового совпадения.

Документация: ../../../Docs/AuxiliaryMapPoints.md#абсолютные-писатели-textindex
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckPreviewStateDirectWriters import absolute_store
from InspectLanguageInterfaceBankDomain import bank, outputs_port
from VerifySources import structure_symbols


ROOT = Path(__file__).resolve().parents[3]


def own_language_domain(flow, disk, entries, fields):
    """Исключение собственных обращений LANG при сохранённом банке его загрузки."""
    regions = {group['name']: group['instructions'] for group in flow}
    checked = []

    def sequence(region, pc, operations):
        code = {row['address']: row for row in regions[region]}
        for operation in operations:
            row = code[pc]
            assert row['operation'] == operation
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            checked.append(dict(region=region, PC=pc, operation=operation))
            pc += len(raw)

    # Проверка настоящего вызова LANG и выбора страницы перед входом в интерпретатор.
    assert (entries[5]['name'], entries[5]['parameter'], entries[5]['length']) == ('LANG', 0xC000, 3864)
    sequence('Station', 0x6F73, ['LD A,#16', 'CALL #6396', 'LD A,#11',
             'LD (#983A),A', 'CALL #C000', 'LD A,#10', 'CALL #6396'])
    sequence('Station', 0x6396, ['PUSH BC', 'LD C,A', 'LD A,(#6306)',
             'AND #F8', 'OR C', 'POP BC', 'PUSH BC', 'LD (#6306),A',
             'LD BC,#7FFD', 'OUT (C),A', 'POP BC', 'RET'])
    # Проверка всех допустимых старых значений тени порта, переключение должно быть разблокировано.
    old_pages = [value for value in range(256) if not value & 0x20]
    assert len(old_pages) == 128
    assert all(((value & 0xF8) | 0x16) & 7 == 6 for value in old_pages)
    # Проверка исходных инструкций LANG, собственные OUT не должны менять выбранный банк.
    text = regions['Text']
    assert len(text) == 1325
    for row in text:
        raw = bytes.fromhex(row['hex'])
        assert row['slot'] == 5 and row['address'] == 0xC000 + row['offset']
        assert 0 <= row['offset'] and row['offset'] + len(raw) <= entries[5]['length']
        offset = entries[5]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        assert not outputs_port(raw)
    # Проверка всего адресного пространства, произвольный вычисленный указатель также не выбирает банк 0.
    assert {bank(address, 6) for address in range(65536)} == {None, 2, 5, 6}
    assert all(bank(address, 0) == 0 and bank(address, 6) == 6 for address in fields)
    return dict(own_Text_instructions_checked=len(text), original_context_instructions=checked,
                paging_shadow_values_checked=len(old_pages), selected_bank=6,
                Station_TextIndex_bank=0, excluded_TextIndex_addresses=sorted(fields),
                arbitrary_16bit_memory_addresses_allowed=True, own_OUT_instructions=0,
                assumptions=['LANG loaded into bank 6, paging unlocked and shadow consistent',
                             'bank 6 selected during the own instruction, original opcodes preserved',
                             'no IRQ NMI or external paging change within that instruction'],
                external_calls_interrupts_and_generated_code_excluded=False,
                fixed_bank2_map_codes_excluded=False)


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    structs = structure_symbols()
    assert structs['FINTERFACEITEM'] == 16 and structs['FINTERFACEITEM.TEXTINDEX'] == 5
    fields = {0xF0FD + 16 * index + 5: index for index in range(46)}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    checked = stores = 0
    hits = []
    # Проверка каждого исходного opcode, включая слова, которые могли бы захватить поле соседним байтом.
    flow = json.loads(flow_bytes)
    for region in flow:
        for row in region['instructions']:
            raw = bytes.fromhex(row['hex'])
            position = entries[row['slot']]['offset'] + row['offset']
            assert disk[position:position + len(raw)] == raw
            checked += 1
            decoded = absolute_store(raw)
            if decoded is None:
                continue
            stores += 1
            address, width = decoded
            touched = [dict(address=value, index=fields[value])
                       for value in range(address, address + width) if value in fields]
            if touched:
                hits.append(dict(region=region['name'], PC=row['address'], operation=row['operation'],
                                 slot=row['slot'], file_offset=row['offset'], bytes_hex=raw.hex(),
                                 target=address, width=width, numeric_TextIndex_overlaps=touched))
    assert checked == 50959 and stores == 2514
    assert len(hits) == 1
    hit = hits[0]
    assert (hit['region'], hit['PC'], hit['target'], hit['width']) == ('Station', 0x6369, 0xF382, 1)
    assert hit['numeric_TextIndex_overlaps'] == [dict(address=0xF382, index=40)]
    # Проверка актуального доказательства всего помощника и его единственного зарегистрированного прямого вызывающего.
    proof_path = reports / 'InterfaceEventWritersInspection.json'
    proof_bytes = proof_path.read_bytes()
    proof = json.loads(proof_bytes)
    helper = ROOT / 'Tools/Disasm/Research/InspectInterfaceEventWriters.py'
    assert proof['passed'] and proof['source_script_sha256'] == sha256(helper.read_bytes()).hexdigest()
    assert proof['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert proof['original_disk_sha256'] == manifest['sha256']
    caller = proof['numeric_overlaps'][0]
    assert caller['known_direct_caller_region'] == 'D3D' and caller['known_direct_caller'] == 0xE0B1
    assert caller['required_window_bank'] == 4 and caller['Station_interface_table_bank'] == 0
    assert 0x6364 <= hit['PC'] < 0x6396
    variable_bytes = (ROOT / 'Includes/Variables/Include.inc').read_bytes()
    variable_text = variable_bytes.decode('utf-8')
    module = re.search(r'^\s*module PreviewFaceHeaders\s*$([\s\S]*?)^\s*endmodule\s*$', variable_text, re.M)
    assert module is not None
    assert re.findall(r'^Quad1\s+equ\s+#([0-9A-F]{4})\s*(?:;.*)?$', module[1], re.M) == ['F382']
    hit.update(known_direct_caller_region='D3D', known_direct_caller=0xE0B1,
               required_window_bank=4, Station_interface_table_bank=0,
               target_in_known_context='PreviewFaceHeaders.Quad1',
               Station_TextIndex_written_in_known_context=False,
               arbitrary_entry_with_bank0_excluded=False)
    language = own_language_domain(flow, disk, entries, fields)
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
                  absolute_store_decoder_sha256=sha256(Path(__file__).with_name('CheckPreviewStateDirectWriters.py').read_bytes()).hexdigest(),
                  structure_source_sha256=sha256((ROOT / 'Includes/Structs/Include.inc').read_bytes()).hexdigest(),
                  original_instructions_checked=checked, absolute_LD_stores_checked=stores,
                  physical_TextIndex_fields=46, numeric_overlaps=hits,
                  helper_context_report='Tools/Disasm/Reports/InterfaceEventWritersInspection.json',
                  helper_context_report_sha256=sha256(proof_bytes).hexdigest(),
                  helper_context_script_sha256=sha256(helper.read_bytes()).hexdigest(),
                  variable_source_sha256=sha256(variable_bytes).hexdigest(),
                  own_language_bank_domain=language,
                  language_bank_decoder_source_sha256=sha256(Path(__file__).with_name('InspectLanguageInterfaceBankDomain.py').read_bytes()).hexdigest(),
                  direct_absolute_Station_TextIndex_writer_in_known_context_found=False,
                  all_indirect_block_stack_and_generated_writers_excluded=False,
                  original_caption_bindings_globally_immutable_proved=False,
                  current_character_window_or_map_slot_identity_proved=False,
                  CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'InterfaceTextIndexWritersInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, instructions=checked, absolute_stores=stores,
                          fields=46, numeric_overlaps=1, known_Station_writers=0)))
    return result


if __name__ == '__main__':
    inspect()
