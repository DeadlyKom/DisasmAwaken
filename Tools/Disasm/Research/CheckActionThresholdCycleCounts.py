"""Число состояний Stream0 ниже порога, без предположения об игровых частотах.

Документация: ../../../Docs/ActionObjectRecords.md#порог-unknown11-и-распределение-stream0
"""
from hashlib import sha256
import json

from CheckIntro import ROOT
from CheckStationFlightCycle import payload
from ReferenceActionFoldedRandom import step


def main():
    reports = ROOT / 'Tools/Disasm/Reports'
    names = ('ActionFoldedRandomGraphInspection', 'ActionFoldedRandomGraphCyclesVerification',
             'ActionBootRandomCycleBindingInspection')
    raw = {name: (reports / (name + '.json')).read_bytes() for name in names}
    graph, machine, binding = (json.loads(raw[name]) for name in names)
    assert all(report['passed'] for report in (graph, machine, binding))
    action_hash = sha256(payload(17)).hexdigest()
    assert graph['original_ACTION_sha256'] == binding['original_ACTION_sha256'] == action_hash
    assert machine['every_reported_numeric_cycle_edge_executed_by_original_Z80']
    stream = next(row for row in binding['per_stream'] if row['stream_index'] == 0)
    assert sum(stream['cycle_counts'].values()) == 256
    cycles = []
    # Повторное построение только пяти циклов, доступных Stream0 после указанного инициализатора.
    for identity, inputs in sorted(stream['cycle_counts'].items(), key=lambda item: int(item[0])):
        cycle = next(row for row in graph['cycles'] if row['cycle_id'] == int(identity))
        verified = next(row for row in machine['cycles'] if row['graph_cycle_id'] == int(identity))
        assert verified['original_ACTION_sha256'] == action_hash
        assert verified['every_transition_executed_by_original_Z80']
        states = []
        seen = set()
        state = cycle['minimum_state']
        while state not in seen:
            seen.add(state)
            states.append(state)
            result = step(state & 65535, state >> 16)
            state = result['word'] | (result['fold'] << 16)
        assert state == states[0] and len(states) == cycle['period'] == verified['period']
        digest = sha256(b''.join(value.to_bytes(3, 'little') for value in sorted(states))).hexdigest()
        assert digest == cycle['sorted_states_sha256'] == verified['cycle_sorted_states_sha256']
        histogram = [0] * 256
        for value in states:
            histogram[value & 255] += 1
        assert histogram == cycle['low_byte_histogram'] == verified['cycle_low_byte_histogram']
        # Подсчёт строгого L<threshold для всех байтовых порогов, 256 оставлен контрольной границей.
        cumulative = [0]
        for count in histogram:
            cumulative.append(cumulative[-1] + count)
        assert cumulative[0] == 0 and cumulative[256] == len(states)
        for threshold in (0, 1, 0x28, 0x46, 255, 256):
            assert cumulative[threshold] == sum((value & 255) < threshold for value in states)
        cycles.append(dict(cycle_id=int(identity), period=len(states), initial_R_inputs=inputs,
                           sorted_states_sha256=digest, below_by_threshold_0_to_256=cumulative,
                           below_0x28=cumulative[0x28], below_0x46=cumulative[0x46]))
    report = dict(passed=True, original_ACTION_sha256=action_hash,
                  input_report_sha256={name: sha256(data).hexdigest() for name, data in raw.items()},
                  cycle_count=len(cycles), numeric_states_recomputed=sum(row['period'] for row in cycles),
                  byte_threshold_count=256, cycles=cycles,
                  previous_original_Z80_cycle_evidence_cross_checked=True,
                  new_Z80_execution=False, transient_states_counted=False,
                  initial_R_distribution_proved=False, game_branch_frequency_proved=False,
                  field_global_role_resolved=False, assembly_executed=False, native_execution=False)
    (reports / 'ActionThresholdCycleCountsVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: value for key, value in report.items() if key != 'cycles'}, ensure_ascii=False))
    for row in cycles:
        print({key: row[key] for key in ('period', 'initial_R_inputs', 'below_0x28', 'below_0x46')})


if __name__ == '__main__':
    main()
