"""Стековые чтения пересечений, с полным повторным обходом помощников.

Документация: ../../../Docs/PreviewRootSamples.md#стековые-чтения-арифметики-пересечений
"""
from hashlib import sha256
import json
from pathlib import Path

from InspectPreviewClipArithmeticStackDomains import walk
from InspectPreviewClipCaseStackDomains import walk as case_walk, SIDES
from InspectPreviewClipDispatcherStack import prefix

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'


def inspect():
    flow_bytes = (REPORTS / 'ControlFlow.json').read_bytes()
    functions_bytes = (REPORTS / 'Functions.json').read_bytes()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    allocation = next(row for row in manifest['entries'] if row['slot'] == 6)
    code = {row['address']: row for group in json.loads(flow_bytes) if group['name'] == 'D3D'
            for row in group['instructions']}
    for row in code.values():
        raw = bytes.fromhex(row['hex'])
        start = allocation['offset'] + row['offset']
        assert disk[start:start + len(raw)] == raw
    names = tuple('BuildPreviewClip' + side + 'Product' for side in ('Top', 'Bottom', 'Left', 'Right'))
    names += tuple('AppendPreviewClip' + side + 'Intersection' for side in ('Top', 'Bottom', 'Left', 'Right'))
    functions = [row for row in json.loads(functions_bytes) if row['region'] == 'D3D' and row['name'] in names]
    assert len(functions) == 8
    reads, proofs = set(), []
    for function in functions:
        proof = walk(code, function['address'])
        assert proof['exit_SP_offsets'] == [2]
        assert min(proof['write_offsets_from_entry_SP']) >= -6
        local = {pc for pc in proof['visited'] if code[pc]['operation'].startswith(('POP ', 'RET'))}
        reads.update(local)
        proofs.append(dict(name=function['name'], entry=function['address'], read_PCs=sorted(local), **proof))
    assert len(reads) == 19
    ordinary_reads = sorted(reads)
    # Проверка настоящей подготовки трёх служебных слов диспетчера до косвенного перехода.
    dispatcher = prefix({pc: row for pc, row in code.items() if 0xEAB6 <= pc < 0xEB10})
    assert dispatcher['handler_SP_offset'] == -6 and dispatcher['pushed_words'] == [0xEB08] * 3
    data = disk[allocation['offset']:allocation['offset'] + allocation['length']]
    entries = sorted({data[0xC00 + 16 * first + second] + 256 * data[0xD00 + 16 * first + second]
                      for first in SIDES for second in SIDES})
    assert len(entries) == 71
    frame_pops = {0xE85D, 0xE85E, 0xE85F, 0xEB0B, 0xEB0C}
    assert all(code[pc]['operation'].startswith('POP ') for pc in frame_pops)
    case_proofs, depth = [], 0
    for entry in entries:
        proof = case_walk(code, entry, frame_pops)
        assert proof['exit_SP_offsets_from_handler'] == [8]
        local = {pc for pc in proof['visited'] if code[pc]['operation'].startswith(('POP ', 'RET'))}
        reads.update(local)
        depth = max(depth, -min(proof['write_offsets_from_handler_SP'], default=0))
        case_proofs.append(dict(entry=entry, read_PCs=sorted(local),
            abstract_states=proof['abstract_states'],
            write_offsets_from_handler_SP=proof['write_offsets_from_handler_SP'],
            ordinary_epilogue_possible=proof['ordinary_epilogue_possible'],
            special_unwind_possible=proof['special_unwind_possible']))
    assert depth == 8 and len(reads) == 54
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        stack_walker_sha256=sha256((ROOT / 'Tools/Disasm/Research/InspectPreviewClipArithmeticStackDomains.py').read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(), roots=proofs, read_PCs=sorted(reads),
        ordinary_root_read_PCs=ordinary_reads,
        ordinary_root_read_bounds_relative_to_entry_SP=[-6, 1],
        ordinary_root_sufficient_entry_SP_interval=[0x4006, 0xBFFE],
        case_stack_walker_sha256=sha256((ROOT / 'Tools/Disasm/Research/InspectPreviewClipCaseStackDomains.py').read_bytes()).hexdigest(),
        dispatcher_stack_walker_sha256=sha256((ROOT / 'Tools/Disasm/Research/InspectPreviewClipDispatcherStack.py').read_bytes()).hexdigest(),
        dispatcher_prefix=dispatcher, case_roots=case_proofs,
        valid_case_table_side_codes=list(SIDES),
        handler_read_bounds_relative_to_handler_SP=[-8, 7],
        sufficient_handler_SP_interval=[0x4008, 0xBFF8], handler_SP_relative_to_dispatcher_SP=-6,
        conditional_absolute_read_bounds=[0x4000, 0xBFFF],
        ordinary_POP_requires_saved_data_special_POP_consumes_synthetic_frame=True,
        RET_requires_ordinary_or_synthetic_or_external_return_token=True,
        external_root_return_word_prepared_by_caller_required=True,
        original_code_no_stack_alias_corruption_and_no_IRQ_required=True,
        all_actual_caller_SP_values_or_global_preconditions_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (REPORTS / 'PreviewArithmeticStackReadsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('54 stack read positions, eight ordinary roots and 71 synthetic-frame roots.')
    return result


if __name__ == '__main__':
    inspect()
