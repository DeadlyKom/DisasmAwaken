"""Условное исключение Flags из всех зарегистрированных стековых записей D3D.

Документация: ../../../Docs/PreviewQueue.md#стековые-писатели-и-flags
"""
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'
TARGET = 0xCEFA


def offset_sets(node):
    """Все явно опубликованные относительные области записи, без списков посещённых PC."""
    result = []
    if isinstance(node, dict):
        for key, value in node.items():
            if ('write_offsets' in key or key == 'ordinary_offsets') and isinstance(value, list):
                assert all(type(item) is int for item in value), key
                if value:
                    result.append(value)
            else:
                result.extend(offset_sets(value))
    elif isinstance(node, list):
        for value in node:
            result.extend(offset_sets(value))
    return result


def fixed_domain(interval, offsets):
    low, high = interval
    assert 0 <= low <= high <= 65535 and offsets
    result = [low + min(offsets), high + max(offsets)]
    assert 0 <= result[0] <= result[1] <= 65535
    return result


def inspect():
    raw = (REPORTS / 'PreviewStackCoverageSummary.json').read_bytes()
    summary = json.loads(raw)
    assert summary['passed']
    assert summary['source_script_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewStackCoverageSummary.py').read_bytes()).hexdigest()
    assert summary['original_disk_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest()
    for key, filename in (('control_flow_sha256', 'ControlFlow.json'),
                          ('functions_sha256', 'Functions.json')):
        assert summary[key] == sha256((REPORTS / filename).read_bytes()).hexdigest()
    inventory_raw = (REPORTS / 'PreviewStackWriterCoverageInspection.json').read_bytes()
    assert summary['initial_inventory_sha256'] == sha256(inventory_raw).hexdigest()
    inventory = json.loads(inventory_raw)
    sites = {row['PC'] for row in inventory['sites']}
    assert len(sites) == 340
    angle_raw = (REPORTS / 'PreviewAngleStackDomainsInspection.json').read_bytes()
    assert inventory['local_angle_stack_report_sha256'] == sha256(angle_raw).hexdigest()
    angle = json.loads(angle_raw)
    contexts, covered = [], set()

    def save(name, pcs, bounds, source, conditions=None):
        selected = set(pcs) & sites
        assert selected and not selected & covered
        assert all(0 <= low <= high <= 65535 and not low <= TARGET <= high for low, high in bounds)
        covered.update(selected)
        contexts.append(dict(name=name, writer_PCs=sorted(selected), domains=bounds,
                             source=source, sufficient_SP_conditions=conditions))

    # Начальные 33 позиции включают упаковку C7, проекцию C6, обычный и заимствованный стек.
    for group in angle['groups']:
        pcs = [row.get('PC', row.get('pc', row.get('address'))) for row in group['writer_sites']]
        save(group['name'], pcs, [group['domain_inclusive']],
             'Tools/Disasm/Reports/PreviewAngleStackDomainsInspection.json',
             group.get('sufficient_entry_SP_interval'))
    assert len(covered) == 33
    dependencies = {'PreviewAngleStackDomainsInspection.json': sha256(angle_raw).hexdigest()}
    for item in summary['proof_increments']:
        path = ROOT / item['report']
        report_raw = path.read_bytes()
        assert sha256(report_raw).hexdigest() == item['sha256']
        report = json.loads(report_raw)
        assert report['passed'] and report['newly_covered_stack_sites'] == item['added']
        assert report['source_script_sha256'] == sha256((ROOT / item['script']).read_bytes()).hexdigest()
        dependencies[path.name] = sha256(report_raw).hexdigest()
        # Каждая обычная рамка получает опубликованный достаточный интервал, не новый адрес стека.
        intervals = [value for key, value in report.items()
                     if key.startswith('sufficient_') and 'SP_interval' in key]
        if path.name == 'PreviewFaceTraversalStackInspection.json':
            assert not intervals
            conditions, bounds = [], []
            for function in report['functions']:
                interval = function['sufficient_entry_SP_interval']
                conditions.append(dict(entry=function['entry'], interval=interval))
                bounds.append(fixed_domain(interval, function['normal_write_offsets']))
            assert report['fill_ordinary_and_borrowed_stack_protocol']['ordinary_offsets'] == [-2, -1]
            borrowed = report['borrowed_absolute_write_addresses']
            bounds.append([min(borrowed), max(borrowed)])
        else:
            assert len(intervals) == 1, path.name
            offsets = [offset for values in offset_sets(report) for offset in values]
            assert offsets, path.name
            bounds = [fixed_domain(intervals[0], offsets)]
            conditions = intervals[0]
        save(path.stem, item['added'], bounds, item['report'], conditions)
    assert covered == sites and len(contexts) == 20
    # Положительные контроли пересечения не позволяют перенести исключение на любую цель в RAM.
    all_bounds = [bounds for context in contexts for bounds in context['domains']]
    for target in (0x4000, 0xBFFD, 0xC600, 0xC7F0, 0xFFDA):
        assert any(low <= target <= high for low, high in all_bounds), hex(target)
    assert not any(low <= TARGET <= high for low, high in all_bounds)
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=summary['original_disk_sha256'],
        control_flow_sha256=summary['control_flow_sha256'], functions_sha256=summary['functions_sha256'],
        coverage_summary_sha256=sha256(raw).hexdigest(), dependency_report_sha256=dependencies,
        target=TARGET, registered_stack_write_positions=340,
        conditionally_excluded_positions=len(covered), pending_local_positions=0,
        contexts=contexts, intersection_controls=5,
        sufficient_intervals_inherited_not_memory_allocations=True,
        original_entries_saved_SP_frames_and_callee_contracts_required=True,
        IRQ_NMI_and_external_alias_corruption_excluded_by_precondition=True,
        all_actual_callers_and_global_preconditions_proved=False,
        generated_code_modified_operands_other_regions_and_global_unused_bits_proved=False,
        parent_CPU_series_reexecuted=False, CPU_execution=False,
        assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (REPORTS / 'PreviewFlagStackDomainsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Flags CEFA: 340 stack write positions conditionally excluded, 0 pending local positions')
