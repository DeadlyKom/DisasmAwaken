"""Полный функциональный граф числовой рекурсии, без сборки и больших файлов.

Документация: ../../../Docs/ActionFoldedRandom.md
"""
from array import array
from hashlib import sha256
import json
import argparse
from collections import Counter
from CheckIntro import ROOT
from ReferenceActionFoldedRandom import step
from CheckStationFlightCycle import payload

DOMAIN = 1 << 24


def successor(state):
    word, fold = state & 65535, state >> 16
    previous = (word - 1) & 65535
    mixed = (8 * word & 65535) + (64 * previous & 65535) + 3 * word
    low = mixed & 65535
    carry_fold = (fold + (previous >> 10).bit_count() + (mixed >> 16)) & 255
    difference = 256 * carry_fold + (low >> 8) - (low & 255)
    temporary = difference & 65535
    return (((carry_fold - (difference < 0) - (low < temporary)) & 255) << 16) | ((low - temporary - 1) & 65535)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--boot-seeds',action='store_true')
    args=parser.parse_args()
    # Проверка компактной формы против отдельной формулы перехода на трёх полных срезах.
    for fold in (0, 127, 255):
        for word in range(65536):
            value = step(word, fold)
            assert successor((fold << 16) | word) == (value['fold'] << 16) | value['word']
    # Сверка текущего оригинала и реестра реально проверенных дисковых орбит.
    seed_report = json.loads((ROOT/'Tools/Disasm/Reports/ActionRandomStreamCyclesVerification.json').read_bytes())
    digest = sha256(payload(17)).hexdigest()
    assert all(s['original_ACTION_sha256'] == digest and s['every_transition_executed_by_original_Z80'] for s in seed_report['streams'])
    status = bytearray(DOMAIN)
    component = array('I', [0]) * DOMAIN
    distance = array('I', [0]) * DOMAIN
    cycles = []
    completed = 0
    next_progress = 1 << 20
    for start in range(DOMAIN):
        if status[start]:
            continue
        path = []
        state = start
        while not status[state]:
            status[state] = 1
            path.append(state)
            state = successor(state)
        if status[state] == 1:
            # Создание записи цикла, все его вершины лежат в текущем пути.
            first = path.index(state)
            ring = path[first:]
            number = len(cycles) + 1
            histogram = [0] * 256
            for index, vertex in enumerate(ring):
                assert successor(vertex) == ring[(index + 1) % len(ring)]
                status[vertex] = 2
                component[vertex] = number
                histogram[vertex & 255] += 1
            cycles.append(dict(cycle_id=number, period=len(ring), minimum_state=min(ring),
                sorted_states_sha256=sha256(b''.join(v.to_bytes(3,'little') for v in sorted(ring))).hexdigest(),
                low_byte_histogram=histogram, basin_size=len(ring), maximum_transient=0))
            tail = path[:first]
            depth = 0
        else:
            number = component[state]
            depth = distance[state]
            tail = path
        cycle = cycles[number - 1]
        # Присоединение предшественников к уже определённому циклу и расчёт расстояния до него.
        for vertex in reversed(tail):
            depth += 1
            status[vertex] = 2
            component[vertex] = number
            distance[vertex] = depth
        cycle['basin_size'] += len(tail)
        cycle['maximum_transient'] = max(cycle['maximum_transient'], depth)
        completed += len(path)
        if completed >= next_progress:
            print('Classified states:', completed, 'cycles:',len(cycles),flush=True)
            next_progress = completed + (1 << 20)
    assert completed == DOMAIN and status.count(2) == DOMAIN
    assert sum(c['basin_size'] for c in cycles) == DOMAIN
    # Проверка привязки всех реально исполненных орбит к полному числовому графу.
    seed_bindings = []
    for seed in seed_report['streams']:
        state = (seed['initial_FoldByte'] << 16) | seed['initial_LowWord']
        cycle = cycles[component[state] - 1]
        assert distance[state] == seed['transient_steps']
        assert cycle['period'] == seed['period']
        assert cycle['sorted_states_sha256'] == seed['cycle_sorted_states_sha256']
        assert cycle['low_byte_histogram'] == seed['cycle_low_byte_histogram']
        seed_bindings.append(dict(stream_index=seed['stream_index'], cycle_id=cycle['cycle_id']))
    report = dict(passed=True, states=DOMAIN, cycles=cycles, original_seed_bindings=seed_bindings,
        cycle_count=len(cycles), cyclic_states=sum(c['period'] for c in cycles),
        maximum_transient=max(c['maximum_transient'] for c in cycles),
        optimized_formula_reference_comparisons=3*65536,
        every_numeric_state_classified=True, every_cycle_edge_verified=True,
        basin_sizes_partition_whole_numeric_domain=True,
        original_ACTION_sha256=digest, all_original_Z80_seed_orbits_match_graph=True,
        every_24_bit_state_executed_by_Z80=False,
        graph_basin_size_is_not_game_seed_probability=True,
        large_arrays_saved_to_disk=False,
        irq_executed=False, assembly_executed=False,native_execution=False)
    target=ROOT/'Tools/Disasm/Reports/ActionFoldedRandomGraphInspection.json'
    if args.boot_seeds:
        # Сопоставление с прежним полным графом не заменяет и не перезаписывает его отчёт.
        assert json.loads(target.read_bytes())==report
        seeds=json.loads((ROOT/'Tools/Disasm/Reports/ActionBootRandomCycleSeedsVerification.json').read_bytes())
        assert seeds['passed'] and seeds['actual_Z80_initialization_executed'] and seeds['original_ACTION_sha256']==digest
        assert len(seeds['profiles'])==256 and {p['initial_R'] for p in seeds['profiles']}==set(range(256))
        order=seeds['stream_order']
        assert sorted(order)==list(range(15))
        profiles=[]
        per_stream=[]
        for profile in seeds['profiles']:
            assert len(profile['states'])==15
            profiles.append(dict(initial_R=profile['initial_R'],sampled_R=profile['sampled_R'],
                cycle_ids=[component[s] for s in profile['states']],
                transient_steps=[distance[s] for s in profile['states']]))
        for position,index in enumerate(order):
            counts=Counter(p['cycle_ids'][position] for p in profiles)
            depths=[p['transient_steps'][position] for p in profiles]
            per_stream.append(dict(stream_index=index,cycle_counts=dict(counts),
                cycle_periods={key:cycles[key-1]['period'] for key in counts},
                distinct_post_init_states=len({p['states'][position] for p in seeds['profiles']}),
                transient_range=[min(depths),max(depths)]))
            assert sum(counts.values())==256
        binding=dict(passed=True,initial_R_values=256,stream_order=order,per_stream=per_stream,profiles=profiles,
            original_ACTION_sha256=digest,
            all_boot_states_from_verified_original_Z80=True,basin_binding_uses_numeric_graph=True,
            boot_to_cycle_paths_fully_executed_by_Z80=False,
            initial_R_distribution_and_game_probability_not_proved=True,
            IRQ_executed=False,assembly_executed=False,native_execution=False,
            large_arrays_saved_to_disk=False)
        output=ROOT/'Tools/Disasm/Reports/ActionBootRandomCycleBindingInspection.json'
        output.write_text(json.dumps(binding,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        for entry in per_stream:print('Boot stream:',entry,flush=True)
    else:
        target.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Completed:',DOMAIN,'states,',len(cycles),'cycles, maximum transient',report['maximum_transient'],flush=True)
    for cycle in cycles:
        print('Cycle:',{k:v for k,v in cycle.items() if k != 'low_byte_histogram'},flush=True)


if __name__ == '__main__':
    main()
