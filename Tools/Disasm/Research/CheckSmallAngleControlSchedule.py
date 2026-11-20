"""Проверка последовательности малых углов через граф исходных обработчиков управления.

Документация: ../../../Docs/ActionInputContextData.md#временная-несовместимость-последовательности-малых-углов
Порты, другие клавиатурные обработчики и полные игровые кадры здесь не исполняются.
"""
from hashlib import sha256
import json
from pathlib import Path

from ActionControlKeyLayout import ENTRIES
from CheckActionParameterActivation import flat_action
from CheckIntro import ROOT
from CheckMusic import Simulator, get_registers
from ReferenceActionControlDecay import CHANNELS


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    candidate_bytes = (reports / 'SpawnCounterSmallAngleCandidate.json').read_bytes()
    angles = json.loads(candidate_bytes)['angles']
    memory = flat_action()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    checked = 0
    for region in json.loads(flow_bytes):
        if region['name'] == 'Action':
            for row in region['instructions']:
                if 0x6F55 <= row['address'] < 0x7017 or 0x76C7 <= row['address'] < 0x7799:
                    raw = bytes.fromhex(row['hex'])
                    start = entries[row['slot']]['offset'] + row['offset']
                    assert disk[start:start + len(raw)] == raw == bytes(memory[row['address']:row['address'] + len(raw)])
                    checked += 1
    layouts = {}
    for name in ('Y', 'X', 'Turn'):
        negative = next(row for row in ENTRIES if row[3] == name and row[4] < 0)
        positive = next(row for row in ENTRIES if row[3] == name and row[4] > 0)
        channel = next(row for row in CHANNELS if row[3] == negative[10])
        pointers = [memory[0x7017 + 2 * i] | memory[0x7018 + 2 * i] << 8 for i in range(6)]
        assert pointers.index(negative[0]) < pointers.index(positive[0])
        assert negative[7] == positive[8] and positive[7] == negative[8]
        layouts[name] = negative, positive, channel
    orbit = []
    phase = memory[CHANNELS[0][2]]
    assert phase == 0x92 and all(memory[row[2]] == phase for row in CHANNELS)
    while phase not in orbit:
        orbit.append(phase)
        phase = (phase >> 1) | ((phase & 1) << 7)
    assert len(orbit) == 8
    cpu = Simulator(memory)
    memory[0xBFFE:0xC000] = [255, 63]
    cache = {}
    procedure_calls = 0

    def transition(name, state, mask):
        nonlocal procedure_calls
        key = name, state, mask
        if key in cache:
            return cache[key]
        negative, positive, channel = layouts[name]
        value, neg_count, pos_count, phase = state
        memory[0x6F56], memory[0x6F59] = 1, 1
        for old, new, p, address, *_ in CHANNELS:
            memory[old], memory[new], memory[p], memory[address] = 1, 0, 0, 0
        old, new, p, address, *_ = channel
        memory[old], memory[p], memory[address] = 0, phase, value
        memory[negative[7]], memory[positive[7]] = neg_count, pos_count
        selected = ([negative[0]] if mask & 1 else []) + ([positive[0]] if mask & 2 else []) + [0x6F55]
        for start in selected:
            cpu.registers[:] = get_registers(dict(SP=0xBFFE), None, False)
            cpu.run(start, 0x3FFF)
            procedure_calls += 1
        assert memory[old] == memory[new] == 0
        out = memory[address], memory[negative[7]], memory[positive[7]], memory[p]
        cache[key] = out
        return out

    profiles = []
    for axis, name in enumerate(('Y', 'X', 'Turn')):
        # Без клавиш оба накопителя заменяются константами. С одним направлением
        # читается только свой накопитель. При двух отрицательный обработчик
        # заменяет положительный накопитель до его чтения следующим обработчиком.
        initial_outputs = set()
        first_value = angles[0][axis]
        for phase in orbit:
            for mask in range(4):
                for count in range(1 if mask == 0 else 256):
                    state = first_value, (count if mask in (1, 3) else 0), (count if mask == 2 else 0), phase
                    out = transition(name, state, mask)
                    if out[0] == angles[1][axis]:
                        initial_outputs.add(out)
        nodes = initial_outputs
        counts = [len(nodes)]
        empty_at = 2 if not nodes else None
        for index in range(2, len(angles)):
            if not nodes:
                break
            following = set()
            for state in nodes:
                for mask in range(4):
                    out = transition(name, state, mask)
                    if out[0] == angles[index][axis]:
                        following.add(out)
            nodes = following
            counts.append(len(nodes))
            if not nodes:
                empty_at = index + 1
        profiles.append(dict(channel=name, state_counts_after_required_angles=counts,
                             first_impossible_rotation=empty_at))
    assert {row['channel']: row['first_impossible_rotation'] for row in profiles} == {'Y': 23, 'X': 8, 'Turn': 7}
    result = dict(passed=True, source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        candidate_sha256=sha256(candidate_bytes).hexdigest(),
        original_support_instructions_checked=checked, initial_phase_orbit=orbit,
        cached_native_transition_cases=len(cache), native_procedure_calls=procedure_calls,
        profiles=profiles, starting_control_values_admitted_without_proving_origin=True,
        all_initial_counter_pairs_covered_by_overwrite_factorization=True,
        choices=['none', 'negative', 'positive', 'negative_then_positive'],
        Next_request_bytes_zero_and_original_parameters_required=True,
        one_control_update_between_successive_required_angles=True,
        arbitrary_number_of_updates_between_required_angles_exhausted=False,
        input_ports_and_other_handlers_executed=False,
        full_game_path_or_global_counter_unreachability_proved=False,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'SmallAngleControlScheduleVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Граф исходных обработчиков:', len(cache), 'переходов, несовместимость Y=23, X=8, Turn=7')
    return result


if __name__ == '__main__':
    inspect()
