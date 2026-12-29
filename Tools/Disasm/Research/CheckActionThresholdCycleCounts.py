"""Пороги Stream0 на циклах и после загрузки без оценки игровых частот.

Документация: ../../../Docs/ActionObjectRecords.md#порог-unknown11-и-распределение-stream0
"""
from hashlib import sha256
import json

from CheckIntro import ROOT
from CheckActionParameterActivation import flat_action
from CheckStationFlightCycle import payload
from InspectActionFoldedRandomGraph import successor
from ReferenceActionFoldedRandom import step
from skoolkit.simulator import Simulator
from skoolkit.simutils import H, L, PC, SP, get_registers


def check_first_missile_draw(profile):
    memory = bytearray(flat_action())
    memory[0xBFFE:0xC000] = bytes.fromhex('ff 3f')
    memory[0xEBDE:0xEBE1] = profile['seed'].to_bytes(3, 'little')
    cpu = Simulator(memory)
    state = profile['seed']
    witness = profile['first_missile_draw']
    for draw in range(1, witness + 1):
        cpu.registers[:] = get_registers(dict(SP=0xBFFE, R=profile['initial_R']), None, False)
        cpu.run(start=0xEB72, stop=0x3FFF)
        state = successor(state)
        word = (cpu.registers[H] << 8) | cpu.registers[L]
        assert word == state & 0xFFFF and memory[0xEBDE:0xEBE1] == state.to_bytes(3, 'little')
        assert cpu.registers[SP] == 0xC000
        qualifies = word & 255 == 0xF0 and word >> 8 >= 0x5F
        assert qualifies == (draw == witness)
    assert state == profile['first_missile_state']
    branches = []
    memory[0xA112] = memory[0xA114] = 0
    for entry, attack in ((0xF211, 0xF217), (0xF3E3, 0xF3EA)):
        for threshold in (0x28, 0x44, 0x46, 0xF0, 0xF1):
            memory[0xA111] = threshold
            cpu.registers[:] = get_registers(dict(PC=entry, SP=0xBFFE, IX=0xA100, HL=word), None, False)
            expected = 0xF23C if threshold <= 0xF0 else attack
            for _ in range(24):
                if cpu.registers[PC] in (0xF23C, attack, 0xF0F8):
                    break
                cpu.run()
            assert cpu.registers[PC] == expected and cpu.registers[SP] == 0xBFFE
            branches.append(dict(entry=entry, threshold=threshold, next_PC=expected))
    return dict(initial_R=profile['initial_R'], advanced_draws=witness, first_word=word, branches=branches)


def missile_word_spacing(states):
    """Расстояния в выдачах между подходящими словами в замкнутом цикле."""
    hits = [index for index, state in enumerate(states)
            if state & 255 == 0xF0 and (state >> 8) & 255 >= 0x5F]
    assert hits
    wrapped = hits[1:] + [hits[0] + len(states)]
    gaps = [after - before for before, after in zip(hits, wrapped, strict=True)]
    assert all(gap > 0 for gap in gaps) and sum(gaps) == len(states)
    # Проверка границы для старта с любой фазы, в том числе сразу после подходящего слова.
    waiting = [0] * len(states)
    for before, after in zip(hits, wrapped, strict=True):
        for index in range(before, after):
            waiting[index % len(states)] = after - index
    assert min(waiting) == 1 and max(waiting) == max(gaps)
    hit_indices = set(hits)
    for index, delay in enumerate(waiting):
        expected = 1 if index in hit_indices else delay + 1
        assert waiting[index - 1] == expected
    return dict(qualifying_words=len(hits), shortest_gap=min(gaps), longest_gap=max(gaps),
                linked_threshold_upper_bound=0xF0, gaps_in_cycle_order=gaps)


def inspect_post_init_draws(seeds, binding, rings):
    ring_by_state = {state: identity for identity, states in rings.items() for state in states}
    profiles = []
    thresholds = (0x28, 0x44, 0x46)
    for seed, previous in zip(seeds['profiles'], binding['profiles'], strict=True):
        initial_R = seed['initial_R']
        assert initial_R == previous['initial_R'] and seed['sampled_R'] == previous['sampled_R']
        initial = state = seed['states'][0]
        cycle_id, transient = previous['cycle_ids'][0], previous['transient_steps'][0]
        assert initial not in ring_by_state and transient > 0
        histogram = [0] * 256
        first_draw = first_state = None
        missile_transient = 0
        entry_state = None
        for draw in range(1, transient + len(rings[cycle_id])):
            state = successor(state)
            if draw < transient:
                assert state not in ring_by_state
                histogram[state & 255] += 1
            elif draw == transient:
                assert ring_by_state[state] == cycle_id
                entry_state = state
            qualifies = state & 255 == 0xF0 and (state >> 8) & 255 >= 0x5F
            if qualifies:
                if first_draw is None:
                    first_draw, first_state = draw, state
                missile_transient += draw < transient
        assert sum(histogram) == transient - 1 and entry_state == successor(state)
        assert first_draw is not None
        profiles.append(dict(initial_R=initial_R, seed=initial, cycle_id=cycle_id,
                             first_cycle_draw=transient, first_cycle_state=entry_state,
                             transient_outputs=transient - 1, transient_missile_words=missile_transient,
                             transient_linked_words={f'{threshold:02X}': sum(histogram[:threshold])
                                                     for threshold in thresholds},
                             first_missile_draw=first_draw, first_missile_state=first_state,
                             first_missile_in_transient=first_draw < transient))
    assert len(profiles) == 256 and len({row['seed'] for row in profiles}) == 256
    earliest = min(profiles, key=lambda row: row['first_missile_draw'])
    latest = max(profiles, key=lambda row: row['first_missile_draw'])
    boundary_profiles = [row for row in profiles
                         if row['first_missile_draw'] in (earliest['first_missile_draw'], latest['first_missile_draw'])
                         or not row['first_missile_in_transient']]
    return dict(profiles=profiles, earliest_first_missile=earliest['first_missile_draw'],
                latest_first_missile=latest['first_missile_draw'],
                transient_outputs_across_profiles=sum(row['transient_outputs'] for row in profiles),
                first_missile_in_transient_inputs=sum(row['first_missile_in_transient'] for row in profiles),
                initial_state_not_counted_as_draw=True,
                CPU_boundary_checks=[check_first_missile_draw(row) for row in boundary_profiles])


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
    rings = {}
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
        rings[int(identity)] = states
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
                           below_0x28=cumulative[0x28], below_0x46=cumulative[0x46],
                           missile_word_spacing=missile_word_spacing(states)))
    seed_bytes = (reports / 'ActionBootRandomCycleSeedsVerification.json').read_bytes()
    seeds = json.loads(seed_bytes)
    assert seeds['passed'] and seeds['original_ACTION_sha256'] == action_hash
    raw['ActionBootRandomCycleSeedsVerification'] = seed_bytes
    post_init = inspect_post_init_draws(seeds, binding, rings)
    report = dict(passed=True, original_ACTION_sha256=action_hash,
                  input_report_sha256={name: sha256(data).hexdigest() for name, data in raw.items()},
                  cycle_count=len(cycles), numeric_states_recomputed=sum(row['period'] for row in cycles),
                  byte_threshold_count=256, cycles=cycles,
                  previous_original_Z80_cycle_evidence_cross_checked=True,
                  new_Z80_execution=True, transient_states_counted=True, post_init_stream0_draws=post_init,
                  initial_R_distribution_proved=False, game_branch_frequency_proved=False,
                  field_global_role_resolved=False, assembly_executed=False, native_execution=False)
    (reports / 'ActionThresholdCycleCountsVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, profiles=len(post_init['profiles']),
                          earliest=post_init['earliest_first_missile'], latest=post_init['latest_first_missile'],
                          first_missile_in_transient=post_init['first_missile_in_transient_inputs'])))
    for row in cycles:
        print({key: row[key] for key in ('period', 'initial_R_inputs', 'below_0x28', 'below_0x46')})


if __name__ == '__main__':
    main()
