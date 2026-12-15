"""Отдельная опись заголовков архивных процедур, без вывода о полноте смысла.

Документация: ../../../Docs/ConformancePlan.md#заголовки-отдельных-архивных-модулей
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckArchiveEngineSource import ROOT, compare_source
from CheckArchiveStartSource import layer_macro


def header_sections(text):
    first_label = re.search(r'^\w+:', text, re.M)
    header = text[:first_label.start()] if first_label else text
    return {name: bool(re.search(r'^\s*; ' + name + r':\s*$', header, re.M))
            for name in ('In', 'Out', 'Corrupt')}


def included_files(path):
    result = {path}
    for relative in re.findall(r'^\s*include\s+"([^"]+)"', path.read_text('utf-8'), re.M | re.I):
        target = (path.parent / relative).resolve()
        assert target.is_relative_to(ROOT) and target.is_file(), str(target)
        result.update(included_files(target))
    return result


def call_register_gaps(rows, overrides=None):
    """Кандидаты по прямым CALL, текстовый Corrupt не подменяет анализ сохранения."""
    register = re.compile(r"(?<![\w'])\b(?:HL|DE|BC|AF)'?(?![\w'])|\bI[XY]\b")
    functions = {}
    for row in rows:
        text = (overrides or {}).get(row['path'])
        if text is None:
            text = (ROOT / row['path']).read_text('utf-8')
        block = re.search(r'; Corrupt:\n(.*?)(?=\s*; (?:Note:|-{3}))', text, re.S)
        assert block, row['path']
        functions[row['entry'].rsplit('.',1)[0]] = dict(row=row, text=text,
            corrupt=set(register.findall(block[1])),
            code=[line.partition(';')[0].strip() for line in text.splitlines()])
    saved_HL = {('ArchiveEngine.SelectAtmPage','ArchiveEngine.OutputThroughDos'),
                ('ArchiveStart.SelectAtmPage','ArchiveStart.OutputThroughDos'),
                ('ArchiveStart.ApplyOffsetTile','ArchiveStart.BlendLayerTile')}
    swapped_AF = {('ArchiveEngine.SwitchSceneTail','ArchiveEngine.SelectPage'),
                  ('ArchiveRun.MoveSelectionUp','ArchiveRun.ClearSelectionMarker'),
                  ('ArchiveRun.MoveSelectionDown','ArchiveRun.ClearSelectionMarker')}
    ISR = {'ArchiveEngine.Interrupt', 'ArchiveStart.FrameInterrupt', 'ArchiveRun.MenuInterrupt'}
    basic = {'HL','DE','BC','AF',"HL'","DE'","BC'","AF'",'IX'}
    found, calls = [], 0
    for caller, source in functions.items():
        for line_number, line in enumerate(source['text'].splitlines(),1):
            code = line.partition(';')[0]
            match = re.search(r'\bCALL\s+(?:[A-Z]+,\s*)?@?(Archive\w+\.\w+)\.(\w+)',code)
            if not match or match[1] not in functions:
                continue
            calls += 1
            callee = match[1]
            extra = functions[callee]['corrupt'] - source['corrupt']
            if not extra:
                continue
            operations = [re.sub(r'^\w+:\s*','',item) for item in source['code']]
            kind = None
            if 'обычного возврата нет' in source['text']:
                kind = 'nonreturning_caller_promises_no_register_preservation'
            elif caller in ISR and extra <= basic | ({'IY'} if caller == 'ArchiveRun.MenuInterrupt' else set()):
                for token in ('PUSH HL','POP HL','PUSH DE','POP DE','PUSH BC','POP BC','PUSH AF','POP AF'):
                    assert token in operations, (caller,token)
                assert operations.count('EXX') == operations.count("EX AF, AF'") == 2
                kind = 'reviewed_ISR_saves_and_restores_both_register_sets'
            elif (caller,callee) in saved_HL and extra <= {'HL'}:
                assert 'PUSH HL' in operations and 'POP HL' in operations
                assert operations.index('PUSH HL') < operations.index('POP HL')
                kind = 'reviewed_caller_PUSH_POP_HL'
            elif (caller,callee) in swapped_AF and extra <= {'AF'}:
                assert operations.count("EX AF, AF'") == 2
                kind = 'reviewed_primary_AF_preserved_through_alternative_AF'
            found.append(dict(caller=caller, callee=callee, target_label=match[2],
                path=source['row']['path'], line=line_number, extra_registers=sorted(extra),
                review=kind or 'unreviewed', caller_sha256=source['row']['source_sha256'],
                callee_sha256=functions[callee]['row']['source_sha256']))
    return dict(direct_named_CALL_sites=calls, register_gap_candidates=len(found),
        reviewed_candidates=sum(row['review']!='unreviewed' for row in found),
        review_classes=dict(Counter(row['review'] for row in found)),
        unreviewed_candidates=[row for row in found if row['review']=='unreviewed'],
        candidates=found,
        scope='lexical register lists and individually reviewed source patterns, direct named CALL only',
        masks_partial_registers_conditional_paths_and_tail_transfers_not_exhausted=True,
        nonprimary_target_labels_retained_first_entry_header_not_a_separate_contract_for_each_label=True,
        preservation_patterns_are_not_an_automatic_execution_proof=True)


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    archive = ROOT / 'Tools/Disasm/Extracted/Archived'
    profiles = (
        ('ArchiveStart', 47, 'START', 0x8C200, 0x8100, 0x6000, layer_macro()),
        ('ArchiveRun', 45, 'RUN', 0x87400, 0x3D00, 0x6000, None),
        ('ArchiveEngine', 46, 'ENGINE', 0x8B100, 0x1100, 0x4000, None))
    rows, physical_checks = [], []
    for region, slot, name, offset, size, origin, macros in profiles:
        driver = ROOT / f'Source/Files/{slot}_{name}.inc'
        raw = (archive / f'{slot}_{name}.C.sectors.bin').read_bytes()
        assert raw == disk[offset:offset + size]
        instructions, structured = compare_source(raw, driver, origin, macros=macros)
        graph = included_files(driver)
        files = sorted((ROOT / 'Source' / region).glob('*.asm'))
        assert files and set(files) <= graph
        for path in files:
            text = path.read_text('utf-8')
            modules = re.findall(r'^\s*module\s+(\w+)', text, re.M)
            first_entry = re.search(r'^(\w+):\s+\S', text, re.M)
            assert len(modules) == 2 and first_entry, path
            sections = header_sections(text)
            rows.append(dict(path=path.relative_to(ROOT).as_posix(), entry='.'.join(modules + [first_entry[1]]),
                source_sha256=sha256(path.read_bytes()).hexdigest(), sections=sections,
                missing_sections=[key for key, present in sections.items() if not present],
                documentation_link_present=bool(re.search(r'; .*\]\([^\n]+\.md(?:#[^\n)]+)?\)', text))))
        physical_checks.append(dict(region=region, driver=driver.relative_to(ROOT).as_posix(),
            original_physical_sha256=sha256(raw).hexdigest(), instructions=instructions,
            structured_bytes=structured, entry_files=len(files)))
    # Проверка обнаружения отсутствующего раздела, заголовок в теле процедуры не заменяет входной договор.
    assert header_sections(' ; In:\n ; Out:\n ; Corrupt:\nEntry: RET')['Corrupt']
    assert not header_sections(' ; In:\n ; Out:\nEntry: RET\n ; Corrupt:')['Corrupt']
    missing = [row for row in rows if row['missing_sections']]
    review = call_register_gaps(rows)
    controls = []
    # Проверка обнаружения трёх реально исправленных пропусков без изменения файлов игры.
    for relative, omitted, caller in (
        ('Source/ArchiveEngine/ComposeCombatFrame.asm', "HL', DE', BC', ", 'ArchiveEngine.ComposeCombatFrame'),
        ('Source/ArchiveEngine/PrepareCombatScene.asm', "HL', DE', BC', ", 'ArchiveEngine.PrepareCombatScene'),
        ('Source/ArchiveStart/HandleBankFrame.asm', "AF', ", 'ArchiveStart.HandleBankFrame')):
        text = (ROOT / relative).read_text('utf-8')
        block = re.search(r'; Corrupt:\n(.*?)(?=\s*; (?:Note:|-{3}))', text, re.S)
        assert omitted in block[1]
        changed = text[:block.start(1)] + block[1].replace(omitted,'',1) + text[block.end(1):]
        probe = call_register_gaps(rows,{relative:changed})
        assert any(row['caller']==caller for row in probe['unreviewed_candidates']), caller
        controls.append(dict(caller=caller, simulated_header_omission=omitted, detected=True,
            game_source_files_modified=False))
    return dict(inventory_complete=True, original_disk_sha256=manifest['sha256'],
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        physical_source_checks=physical_checks, entry_files=len(rows),
        entries_with_all_header_sections=len(rows) - len(missing),
        entries_with_missing_header_sections=len(missing),
        missing_section_counts=dict(Counter(section for row in missing for section in row['missing_sections'])),
        all_entry_header_sections_present=not missing, missing_headers=missing, entries=rows,
        direct_call_register_review=review, missing_clobber_negative_controls=controls,
        scope='first labelled entry of each included top-level ASM file in three separately decoded archive modules',
        internal_entries_and_runtime_generated_code_not_independently_contracted_by_this_inventory=True,
        header_presence_does_not_prove_register_contract_or_semantic_completion=True,
        CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/ArchiveEntryContractsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: result[key] for key in ('entry_files', 'entries_with_all_header_sections',
        'entries_with_missing_header_sections', 'missing_headers')}, ensure_ascii=False))
