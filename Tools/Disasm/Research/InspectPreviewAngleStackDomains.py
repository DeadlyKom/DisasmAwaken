"""Пять локальных стековых доказательств и байты параметров вращения.

Документация: ../../../Docs/PreviewFrame.md#стековые-области-и-параметры-вращения
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckIntro import ROOT


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code = {row['address']: row for group in flow if group['name'] == 'D3D' for row in group['instructions']}
    for row in code.values():
        raw = bytes.fromhex(row['hex'])
        start = entries[6]['offset'] + row['offset']
        assert disk[start:start + len(raw)] == raw
    targets = {0xCDC7, 0xCDC8, 0xCDC9}
    inputs, results = {}, []

    def read(name):
        raw = (reports / (name + '.json')).read_bytes()
        value = json.loads(raw)
        assert value['passed'] and value['original_disk_sha256'] == manifest['sha256']
        inputs[name + '.json'] = sha256(raw).hexdigest()
        return value

    def add(name, domain, writers, assumptions, relative=None, entry_SP=None):
        low, high = domain
        assert low <= high and not targets.intersection(range(low, high + 1))
        for writer in writers:
            pc = writer.get('address', writer.get('pc'))
            assert code[pc]['operation'] == writer['operation']
        results.append(dict(name=name, domain_inclusive=domain, writer_sites=writers,
                            assumptions=assumptions, relative_domain=relative,
                            sufficient_entry_SP_interval=entry_SP))

    queue = read('PreviewQueueAllChainWriteDomainsInspection')
    writers = [row for row in queue['stores'] if row['kind'] == 'stack']
    assert len(writers) == 7 and queue['stack_store_domain_inclusive'] == [0xC6F3, 0xC7FE]
    add('InsertPreviewQueue', queue['stack_store_domain_inclusive'], writers, [queue['scope']])

    build = read('PreviewQueueBuildSavedStackDomainsInspection')
    assert build['own_stack_write_domain_relative_to_entry_SP'] == [-4, -1]
    assert len(build['push_sites']) == 4
    # Проверка достаточного интервала настоящего S, включая неизменяемое внешнее слово возврата.
    for stack in range(0x4004, 0xBFFF):
        assert 0x4000 <= stack - 4 <= stack - 1 < 0xC000 and stack + 1 < 0xC000
        assert not targets.intersection(range(stack - 4, stack))
    add('BuildPreviewQueue_own_pushes', [0x4000, 0xBFFD], build['push_sites'], build['assumptions'],
        relative=[-4, -1], entry_SP=[0x4004, 0xBFFE])

    perspective = read('PreviewPerspectiveWorkStackDomainsInspection')
    assert perspective['own_write_domain_relative_to_entry_SP'] == [-6, -1]
    assert perspective['single_vertex_domain_for_arbitrary_C6_cursor_inclusive'] == [0xC5FA, 0xC6FE]
    assert len(perspective['stores']) == 6
    assert any(row['operation'] == 'LD (#0000),BC' for row in perspective['stores'])
    add('ProjectPreviewVertex', [0xC5FA, 0xC6FE], perspective['stores'],
        perspective['assumptions'] + ['Входной рабочий p находится на странице C6'], relative=[-6, -1])

    fill = read('PreviewFillStackDomainInspection')
    addresses = fill['result']['write_addresses']
    assert addresses == list(range(0xFFDA, 0xFFE0))
    assert len(fill['result']['write_sites']) == 7
    add('FillPreviewPolygon_borrowed_SP', [min(addresses), max(addresses)],
        fill['result']['write_sites'], fill['prerequisites'])

    face = read('PreviewFaceStackDomainInspection')
    assert face['result']['write_offsets_from_entry_SP'] == list(range(-12, 0))
    assert face['sufficient_fixed_RAM_entry_SP_interval'] == [0x400C, 0xBFFE]
    assert len(face['result']['write_sites']) == 10
    assert any(row['operation'] == 'EX (SP),HL' for row in face['result']['write_sites'])
    for stack in range(0x400C, 0xBFFF):
        assert 0x4000 <= stack - 12 <= stack - 1 < 0xC000 and stack + 1 < 0xC000
        assert not targets.intersection(range(stack - 12, stack))
    add('ComputePreviewFaceOrientation_with_multiplier', [0x4000, 0xBFFD],
        face['result']['write_sites'], face['prerequisites'],
        relative=[-12, -1], entry_SP=face['sufficient_fixed_RAM_entry_SP_interval'])

    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), original_D3D_instructions_checked=len(code),
        target_bytes=sorted(targets), input_report_sha256=inputs, groups=results,
        groups_checked=5, local_writer_records_checked=sum(len(row['writer_sites']) for row in results),
        no_angle_overlap_under_each_local_contract=True,
        perspective_modified_absolute_operand_included=True, face_EX_SP_HL_included=True,
        sufficient_intervals_are_conditions_not_memory_allocations=True,
        all_frame_stack_sites_and_S_provenance_closed=False,
        external_callees_interrupts_generated_code_or_modified_commands_exhausted=False,
        global_angle_preservation_or_full_mixed_frame_reachability_proved=False,
        saved_local_proofs_reused_without_CPU_reexecution=True,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'PreviewAngleStackDomainsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, stack_groups=5,
                         local_writer_records=result['local_writer_records_checked'], angle_overlap=False)))


if __name__ == '__main__':
    inspect()
