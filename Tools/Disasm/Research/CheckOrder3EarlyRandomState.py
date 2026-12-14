"""Влияние станционных количеств на начальный Stream0 после гиперперехода.

Документация: ../../../Docs/ActionRandomInitialization.md#разные-количества-оснащения-перед-вылетом
"""
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from unittest.mock import patch

from CheckActionStationTemplateFlight import ALTERNATE_GATE, FRAME, FlightKeys, observe_sites
from CheckBootBankFileReads import check_intro_transition
import CheckPurchasedHyperJump as station
from CheckPurchasedHyperJump import check_flight
from CheckStationFlightCycle import DISK, ROOT, payload
from ReferenceActionFoldedRandom import step
from skoolkit.simutils import A, C, D, E, F, H, L, PC, R, SP, T


STREAM0 = 0xEBDE
STREAM_OFFSET = STREAM0 - 0xC000
STREAM_BLOCK = slice(0xEBDB - 0xC000, 0xEC08 - 0xC000)
STREAM0_RELATIVE = STREAM0 - 0xEBDB
STREAM2_RELATIVE = 0xEBEA - 0xEBDB
SECONDARY = {0x98F6: 0xFE, 0x98F7: 1, 0x9903: 0xFC}


def load_profile(basic, dos, symbols, *, quantities, display_tonnage_override=None):
    state = {}
    seeds = []
    purchase = station.purchase
    select_map_key = station.select_map_key
    call_station = station.call_station

    def trace_map(cpu, *args, **kwargs):
        registers = cpu.registers
        before = (registers[R], registers[T])
        calls = []

        def watch_call(cpu, pc):
            start = (registers[R], registers[T])
            tonnage = None
            if pc == symbols['Station.RebuildInterface.Entry']:
                previous = cpu.memory[0x9850]
                if display_tonnage_override is not None:
                    cpu.memory[0x9850] = display_tonnage_override
                tonnage_prints = []
                preparing = None

                def trace_print(address):
                    nonlocal preparing
                    if address == 0x7F78:
                        assert preparing is None
                        preparing = dict(input=registers[C], tens_comparisons=0)
                    elif address == 0x7F7B:
                        assert preparing is not None
                        tonnage_prints.append(preparing)
                        preparing = None
                    elif preparing is not None:
                        preparing['tens_comparisons'] += 1

                original_ops = cpu.opcodes.copy()
                observe_sites(cpu, (0x7F78, 0x7F7B, 0xBCE7), trace_print)
                try:
                    result = call_station(cpu, pc)
                finally:
                    cpu.opcodes[:] = original_ops
                    if display_tonnage_override is not None:
                        cpu.memory[0x9850] = previous
                assert len(tonnage_prints) == 1 and preparing is None
                tonnage = tonnage_prints[0]
            else:
                result = call_station(cpu, pc)
            calls.append(dict(PC=pc, before=start, after=(registers[R], registers[T]), tonnage=tonnage))
            return result

        with patch.object(station, 'call_station', watch_call):
            result = select_map_key(cpu, *args, **kwargs)
        state['map_boundary'] = dict(before=before, after=(registers[R], registers[T]), calls=calls)
        return result

    def trace_purchase(cpu, stock):
        path = []
        original_ops = tuple(cpu.opcodes)
        registers = cpu.registers
        before = (registers[R], registers[T])

        def watch(operation):
            def execute():
                pc = registers[PC]
                cursor = registers[D] << 8 | registers[E] if pc in (0xC8D2, 0xC8D8) else None
                path.append((cpu.memory.o7ffd, pc, cursor))
                return operation()
            return execute

        try:
            cpu.opcodes[:] = [watch(operation) for operation in original_ops]
            return purchase(cpu, stock)
        finally:
            cpu.opcodes[:] = original_ops
            state['purchase_trace'] = dict(path=path, before=before, after=(registers[R], registers[T]))

    def trace_load(cpu, *args, **kwargs):
        memory = cpu.memory
        assert all(memory[address] == 0xFF for address in SECONDARY)
        for address, value in quantities.items():
            memory[address] = value
        ld_l_a = cpu.opcodes[0x6F]

        def capture_random_sample():
            registers = cpu.registers
            if registers[PC] == 0x430E and memory[0x430C:0x430F] == [0xED, 0x5F, 0x6F]:
                assert registers[A] == registers[R]
                seeds.append(dict(sample=registers[A], T=registers[T], initial_state=bytes(
                    memory.banks[0][STREAM_OFFSET:STREAM_OFFSET + 3]).hex()))
            return ld_l_a()

        cpu.opcodes[0x6F] = capture_random_sample
        try:
            with patch.object(station, 'purchase', trace_purchase), patch.object(station, 'select_map_key', trace_map):
                result = check_flight(cpu, *args, **kwargs, stock=(7, 0), symbols=symbols,
                                      coordinates=(250, 68), finish_first_frame=False)
        finally:
            cpu.opcodes[0x6F] = ld_l_a
        assert cpu.registers[PC] == FRAME and cpu.registers[SP] == 0xBFFC and memory.o7ffd == 16
        assert len(seeds) == 2
        state.update(cpu=cpu, registers=tuple(cpu.registers), banks=tuple(bytes(bank) for bank in memory.banks),
                     seeds=seeds)
        return result

    with redirect_stdout(io.StringIO()):
        result = check_intro_transition(basic, dos, 0, mark_context=False, flight_check=trace_load)
    assert result['flight_transition']['accepted']
    state['jump'] = result['flight_transition']
    return state


def trace_spawn(profile, streams, sampled_r):
    cpu = profile['cpu']
    memory = cpu.memory
    for bank, saved in zip(memory.banks, profile['banks'], strict=True):
        bank[:] = saved
    memory.out7ffd(16)
    memory.banks[0][STREAM_BLOCK] = streams
    cpu.registers[:] = profile['registers']
    cpu.registers[R] = sampled_r
    cpu.set_tracer(FlightKeys(memory))
    checks, branches, stream0_calls, class_selections, class_rejections = [], [], [], [], []
    state_before_spawn = b''
    stream2_high = None

    def observe(pc):
        nonlocal state_before_spawn, stream2_high
        if pc == 0x7B66:
            state_before_spawn = bytes(memory.banks[0][STREAM_OFFSET:STREAM_OFFSET + 3])
        elif pc == 0xEB72 and memory.o7ffd & 7 == 0:
            address = cpu.registers[SP]
            caller = int.from_bytes(memory[address:address + 2], 'little') - 3
            data = bytes(memory.banks[0][STREAM_OFFSET:STREAM_OFFSET + 3])
            stream0_calls.append(dict(frame=frame, caller=caller, entry_state=data.hex()))
        elif pc == 0x7B6A:
            current = cpu.registers
            threshold = memory[0x7B6B]
            assert current[A] == current[L]
            state = step(int.from_bytes(state_before_spawn[:2], 'little'), state_before_spawn[2])
            assert current[H] << 8 | current[L] == state['word']
            checks.append(dict(frame=frame, word=state['word'], threshold=threshold, stream_input=state_before_spawn.hex()))
        elif pc == 0x7B6C:
            assert bool(cpu.registers[F] & 1) == (cpu.registers[A] < checks[-1]['threshold'])
        elif pc == 0x7B7B:
            stream2_high = cpu.registers[H]
        elif pc == 0x7BCC:
            threshold = memory[0x7BC7]
            assert stream2_high >= threshold and not cpu.registers[F] & 1
            class_rejections.append(dict(frame=frame, source_high=stream2_high, top_threshold=threshold))
        elif pc == 0x7BDB:
            class_selections.append(dict(frame=frame, source_high=stream2_high, selected_class=cpu.registers[C]))
        else:
            branches.append((frame, pc))

    original = cpu.opcodes.copy()
    observe_sites(cpu, (0x7B66, 0x7B6A, 0x7B6C, ALTERNATE_GATE, 0x7B78, 0x7B7B, 0x7BCC, 0x7BDB, 0xEB72), observe)
    try:
        for frame in range(1, 17):
            cpu.run(FRAME, FRAME, interrupts=True)
    finally:
        cpu.opcodes[:] = original
    assert [row['frame'] for row in checks] == [8, 16]
    assert branches == [(row['frame'], ALTERNATE_GATE if row['word'] & 255 < row['threshold'] else 0x7B78)
                        for row in checks]
    expected = streams[STREAM0_RELATIVE:STREAM0_RELATIVE + 3]
    for event in stream0_calls:
        assert event['entry_state'] == expected.hex()
        state = step(int.from_bytes(expected[:2], 'little'), expected[2])
        expected = state['word'].to_bytes(2, 'little') + bytes((state['fold'],))
        event['exit_state'] = expected.hex()
    assert bytes(memory.banks[0][STREAM_OFFSET:STREAM_OFFSET + 3]) == expected
    return dict(checks=checks, branches=branches, stream0_calls=stream0_calls,
                class_selections=class_selections, class_rejections=class_rejections)


def inspect():
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    symbols = json.loads((ROOT / 'Tools/Disasm/Reports/Symbols.json').read_bytes())
    action = payload(17)
    assert payload(5)[0x8D2:0x8DC] == bytes.fromhex('1A13B7F2D9C82F32E1C8')
    assert payload(4)[0x221E:0x2227] == bytes.fromhex('ED4B50980600CDBEBB')
    assert payload(4)[0x5CE4:0x5CE9] == bytes.fromhex('3CED4230FB')
    assert action[0x14F:0x152] == bytes.fromhex('ED5F6F')
    assert action[0x1DA3:0x1DAC] == bytes.fromhex('CD72EB7DFEFDDA4B79')
    assert action[0x7D9:0x7DC] == bytes.fromhex('CD72EB')
    assert action[0x1DB5:0x1DB8] == bytes.fromhex('CDB8EB')
    assert action[0x1E03:0x1E05] == bytes.fromhex('FE70') and action[0x1E09:0x1E0B] == bytes.fromhex('D1C9')
    assert action[0x1E18:0x1E1B] == bytes.fromhex('DD7112')
    equivalent_negative = SECONDARY | {0x98F7: 0xFE}
    original, changed, negative = [load_profile(basic, dos, symbols, quantities=values)
                                   for values in ({}, SECONDARY, equivalent_negative)]
    assert original['jump'] == changed['jump'] == negative['jump']
    old_purchase, new_purchase, negative_purchase = [profile['purchase_trace']
                                                    for profile in (original, changed, negative)]
    assert old_purchase == negative_purchase
    skipped_cpl = (0x16, 0xC8D8, 0x98F8)
    assert old_purchase['path'].count(skipped_cpl) == 17 and skipped_cpl not in new_purchase['path']
    assert [row for row in old_purchase['path'] if row != skipped_cpl] == new_purchase['path']
    assert old_purchase['before'] == new_purchase['before']
    assert tuple(left - right for left, right in zip(old_purchase['after'], new_purchase['after'], strict=True)) == (17, 68)
    assert negative['seeds'] == changed['seeds'] != original['seeds']
    restored_display = load_profile(basic, dos, symbols, quantities=equivalent_negative, display_tonnage_override=21)
    old_map, positive_map, negative_map = (profile['map_boundary'] for profile in (original, changed, negative))
    assert old_map['calls'][1]['tonnage'] == dict(input=21, tens_comparisons=3)
    assert positive_map['calls'][1]['tonnage'] == negative_map['calls'][1]['tonnage'] == dict(input=45, tens_comparisons=5)
    assert positive_map['calls'][1]['after'] == negative_map['calls'][1]['after']
    assert restored_display['map_boundary'] == old_map
    assert restored_display['seeds'] == original['seeds'] and restored_display['jump'] == original['jump']
    samples = [profile['seeds'][-1]['sample'] for profile in (original, changed)]
    assert len(set(samples)) == 2
    initial = [profile['banks'][0][STREAM_OFFSET:STREAM_OFFSET + 3] for profile in (original, changed)]
    assert initial[0] != initial[1]
    for profile, sample, loaded in zip((original, changed), samples, initial, strict=True):
        word, fold = 0xC900 + sample, bytes.fromhex(profile['seeds'][-1]['initial_state'])[2]
        for _ in range((sample & 3) + 8):
            state = step(word, fold)
            word, fold = state['word'], state['fold']
        assert word.to_bytes(2, 'little') + bytes((fold,)) == loaded
    runs = []
    contexts = (original, changed)
    for index, profile in enumerate((original, changed)):
        other = contexts[1 - index]
        streams = profile['banks'][0][STREAM_BLOCK]
        other_streams = other['banks'][0][STREAM_BLOCK]
        stream0_swapped = bytearray(streams)
        stream0_swapped[STREAM0_RELATIVE:STREAM0_RELATIVE + 3] = initial[1 - index]
        stream02_swapped = stream0_swapped.copy()
        stream02_swapped[STREAM2_RELATIVE:STREAM2_RELATIVE + 3] = other_streams[STREAM2_RELATIVE:STREAM2_RELATIVE + 3]
        normal_r = profile['registers'][R]
        cases = ((streams, normal_r), (streams, other['registers'][R]),
                 (stream0_swapped, normal_r), (other_streams, normal_r), (stream02_swapped, normal_r))
        runs.append([trace_spawn(profile, records, initial_r) for records, initial_r in cases])
    assert runs[0][0] == runs[0][1] == runs[1][3], runs
    assert runs[1][0] == runs[1][1] == runs[0][3], runs
    assert runs[0][0] == runs[1][4] and runs[1][0] == runs[0][4], runs
    for own, other in (runs, runs[::-1]):
        assert own[2]['checks'][0] == other[0]['checks'][0]
        assert own[2]['branches'][0] == other[0]['branches'][0]
    assert runs[1][2]['branches'][1] != runs[0][0]['branches'][1]
    assert runs[0][0]['branches'] != runs[1][0]['branches']
    assert [row['frame'] for row in runs[1][2]['class_rejections']] == [8]
    assert [(row['frame'], row['caller']) for row in runs[1][4]['stream0_calls']] == [
        (8, 0x7B66), (8, 0x659C), (16, 0x7B66), (16, 0x659C)]
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(), seed_samples=[
                    profile['seeds'] for profile in (original, changed)],
                bytes_changed_in_station_RAM=SECONDARY, stream0_after_reload=[state.hex() for state in initial],
                R_at_first_frame=[profile['registers'][R] for profile in (original, changed)],
                frames_per_spawn_profile=16, profiles=runs,
                run_order_by_profile=['own_state', 'other_R_only', 'other_Stream0_only', 'other_full_stream_block',
                                      'other_Stream0_and_Stream2'],
                successful_hyperjump_same_in_both=True, cause_of_differing_seed_sample_completely_proved=False,
                equivalent_negative_encoding=dict(changed_codes=equivalent_negative, seed_samples=negative['seeds']),
                purchase_trace_comparison=dict(skipped_PC=0xC8D8, read_address=0x98F7, skipped_count=17,
                    all_remaining_instruction_addresses_and_pages_match=True, same_initial_R_and_T=True,
                    R_and_T_after_original=old_purchase['after'], R_and_T_after_positive_code=new_purchase['after']),
                map_boundaries=[profile['map_boundary'] for profile in (original, changed, negative)],
                display_tonnage_control=dict(temporary_override=21, preserved_modified_quantities=True,
                    all_map_checkpoints_and_loader_seed_samples_match_original=True),
                other_spawn_paths_proved=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/Order3EarlyRandomStateVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Первая развилка следует за Stream0, обе развилки воспроизводятся переносом состояний потоков')
