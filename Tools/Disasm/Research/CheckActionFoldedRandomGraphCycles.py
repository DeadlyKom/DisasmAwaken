"""Проверка каждого ребра двенадцати числовых циклов исходными Z80-командами.

Документация: ../../../Docs/ActionFoldedRandom.md
"""
import json
from CheckIntro import ROOT
from CheckActionStream0Cycle import verify_stream


def main():
    graph = json.loads((ROOT/'Tools/Disasm/Reports/ActionFoldedRandomGraphInspection.json').read_bytes())
    results = []
    for cycle in graph['cycles']:
        # Подготовка заданного состояния в Stream0 не объявляется дисковым начальным состоянием.
        result = verify_stream(0, state_override=cycle['minimum_state'])
        assert result['original_ACTION_sha256'] == graph['original_ACTION_sha256']
        assert result['transient_steps'] == 0 and result['period'] == result['unique_states'] == cycle['period']
        assert result['cycle_sorted_states_sha256'] == cycle['sorted_states_sha256']
        assert result['cycle_low_byte_histogram'] == cycle['low_byte_histogram']
        result['graph_cycle_id'] = cycle['cycle_id']
        results.append(result)
    report = dict(passed=True, cycle_count=len(results),
        original_Z80_transitions=sum(c['unique_states'] for c in results), cycles=results,
        every_reported_numeric_cycle_edge_executed_by_original_Z80=True,
        seeds_explicitly_overridden_for_cycle_validation=True,
        every_basin_state_executed_by_Z80=False,
        full_24_bit_state_domain_exhausted=False,
        irq_executed=False,assembly_executed=False,native_execution=False)
    assert report['original_Z80_transitions'] == graph['cyclic_states']
    (ROOT/'Tools/Disasm/Reports/ActionFoldedRandomGraphCyclesVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Verified original Z80 cycle transitions:',report['original_Z80_transitions'],flush=True)


if __name__ == '__main__':
    main()
