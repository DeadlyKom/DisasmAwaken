"""Циклы исходных потоков, каждый переход сверяется настоящим Z80-ядром.

Документация: ../../../Docs/ActionFoldedRandom.md
"""
from collections import Counter
from hashlib import sha256
import json
import argparse
from ActionRandomStreamLayout import STREAMS
from CheckIntro import ROOT
from CheckActionParameterActivation import flat_action, RecordedBanks
from CheckMusic import Simulator, get_registers
from CheckStationFlightCycle import payload
from ReferenceActionFoldedRandom import step


def verify_stream(index=0, state_override=None):
    _, entry, pointer = next(row for row in STREAMS if row[0] == index)
    flat = flat_action()
    original = payload(17)
    flow = json.loads((ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    rows = [i for r in flow if r['name'] == 'Action' for i in r['instructions']
            if 0xEC08 <= i['address'] < 0xEC54]
    assert len(rows) == 61
    for row in rows:
        raw = bytes.fromhex(row['hex'])
        assert bytes(flat[row['address']:row['address'] + len(raw)]) == raw
        assert original[row['offset']:row['offset'] + len(raw)] == raw
    wrapper = bytes((0xD9, 0x21, pointer & 255, pointer >> 8, 0xC3, 0x08, 0xEC))
    assert bytes(flat[entry:entry+7]) == original[entry-0x6000:entry-0x6000+7] == wrapper
    initial_state = flat[pointer] + 256*flat[pointer+1] + 65536*flat[pointer+2]
    assert bytes(flat[pointer:pointer+3]) == original[pointer-0x6000:pointer-0x6000+3]
    banks = [bytearray([0xA0 + i] * 0x4000) for i in range(8)]
    banks[5], banks[2], banks[0] = bytearray(flat[0x4000:0x8000]), bytearray(flat[0x8000:0xC000]), bytearray(flat[0xC000:])
    memory = RecordedBanks(banks=banks, out7ffd=16)
    simulator = Simulator(memory)
    memory[0xBFFE], memory[0xBFFF] = 255, 63
    initial = get_registers({'AF':0x1357,'HL':0x2468,'DE':0x369C,'BC':0x47AD,
        '^AF':0x58BE,'^HL':0x69CF,'^DE':0x7AE0,'^BC':0x8BF1,
        'IX':0x9C12,'IY':0xAD23,'SP':0xBFFE,'PC':entry}, None, False)
    seen, states, refresh_values = {}, [], set()
    if state_override is not None:
        assert 0 <= state_override < (1 << 24)
        initial_state = state_override
        memory[pointer], memory[pointer+1], memory[pointer+2] = initial_state & 255, (initial_state >> 8) & 255, initial_state >> 16
    state = initial_state
    while state not in seen:
        serial = len(states)
        assert serial < 16777216
        seen[state] = serial
        states.append(state)
        word, fold = state & 65535, state >> 16
        assert memory[pointer] + 256 * memory[pointer+1] + 65536 * memory[pointer+2] == state
        value = step(word, fold)
        before = initial.copy()
        before[15] = (serial * 73) & 255
        refresh_values.add(before[15])
        simulator.registers[:] = before
        memory.writes = []
        memory.recording = True
        simulator.run(start=entry, stop=0x3FFF)
        memory.recording = False
        wanted = before.copy()
        wanted[:2] = [value['fold'], value['flags']]
        wanted[6:8] = [value['word'] >> 8, value['word'] & 255]
        wanted[18:24] = [0, value['mixed_low'] & 255, value['word'] >> 8, value['word'] & 255, pointer >> 8, pointer & 255]
        wanted[12], wanted[24] = 0xC000, 0x3FFF
        wanted[15] = (before[15] & 128) | ((before[15] + 66) & 127)
        assert all(simulator.registers[i] == wanted[i] for i in range(len(wanted)) if i != 25), serial
        offset = pointer & 0x3FFF
        expected = [(2,0x3FFC,(pointer+2) & 255),(2,0x3FFD,(pointer+2) >> 8),
            (0,offset+2,value['fold']), (0,offset,value['word'] & 255), (0,offset+1,value['word'] >> 8),
            (2,0x3FFC,value['word'] & 255),(2,0x3FFD,value['word'] >> 8)]
        assert Counter(memory.writes) == Counter(expected), serial
        state = (value['fold'] << 16) | value['word']
        assert memory[pointer] + 256 * memory[pointer+1] + 65536 * memory[pointer+2] == state
    transient = seen[state]
    cycle = states[transient:]
    histogram = [0] * 256
    for cycle_state in cycle:
        histogram[cycle_state & 255] += 1
    assert state == states[transient]
    cumulative = [sum(histogram[:threshold]) for threshold in range(256)]
    if state_override is None:
        assert refresh_values == set(range(256))
    report = dict(passed=True, stream_index=index, entry=entry, state_pointer=pointer,
        initial_LowWord=initial_state & 65535, initial_FoldByte=initial_state >> 16,
        unique_states=len(states), transient_steps=transient, period=len(cycle),
        first_cycle_state=states[transient], repeated_state=state,
        cycle_minimum_state=min(cycle),
        cycle_sorted_states_sha256=sha256(b''.join(value.to_bytes(3,'little') for value in sorted(cycle))).hexdigest(),
        cycle_low_byte_histogram=histogram,
        cycle_samples_below_threshold=cumulative,
        cycle_low_byte_count_range=[min(histogram),max(histogram)],
        original_ACTION_sha256=sha256(original).hexdigest(),
        every_transition_executed_by_original_Z80=True, independent_numeric_recurrence=True,
        full_register_context_except_T_checked=True, initial_R_values=len(refresh_values),
        exact_write_multiplicity_checked=True, stack_write_order_not_claimed=True,
        complete_reachable_orbit_of_original_seed=state_override is None, full_24_bit_state_domain_exhausted=False,
        externally_reseeded_or_irq_modified_states_not_covered=True,
        game_call_sampling_and_probability_not_proved=True,
        irq_executed=False, assembly_executed=False, native_execution=False)
    print('Stream',index,'transient',transient,'period',len(cycle),'Z80 transitions',len(states),flush=True)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--all-streams', action='store_true')
    args = parser.parse_args()
    if args.all_streams:
        streams = [verify_stream(index) for index,_,_ in STREAMS]
        cycles = {}
        for stream in streams:
            key = stream['cycle_minimum_state']
            if key in cycles:
                other = cycles[key]
                assert stream['cycle_sorted_states_sha256'] == other['cycle_sorted_states_sha256']
                assert stream['cycle_low_byte_histogram'] == other['cycle_low_byte_histogram']
            else:
                cycles[key] = stream
        report = dict(passed=True, stream_count=len(streams), streams=streams,
            distinct_reachable_cycles=len(cycles), total_original_Z80_transitions=sum(s['unique_states'] for s in streams),
            all_original_seed_orbits_exhausted=True, full_24_bit_state_domain_exhausted=False,
            game_call_sampling_and_probability_not_proved=True,
            irq_executed=False,assembly_executed=False,native_execution=False)
        name = 'ActionRandomStreamCyclesVerification.json'
    else:
        report = verify_stream()
        name = 'ActionStream0CycleVerification.json'
    (ROOT/'Tools/Disasm/Reports'/name).write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Passed:', name, flush=True)


if __name__ == '__main__':
    main()
