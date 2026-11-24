"""Наблюдение выбранных ключей при ROM-загрузке и открытии карты мышью.

Документация: ../../../Docs/CellMap.md#выбранные-ключи-в-сценарии-открытия-карты
"""
from hashlib import sha256
import json
from pathlib import Path

import CheckMapCallbackMouseOrigin as scenario
from skoolkit.simutils import PC, H, L, D, E, B, C


ROOT = Path(__file__).resolve().parents[3]


def check(*, first_press_chord=False):
    original_loader = scenario.check_intro_transition
    selected = []
    dispatch_entries = []
    current = None
    frame_seen = False

    def word(memory, address):
        return memory[address] + 256 * memory[address + 1]

    def keys(memory):
        assert word(memory, 0x9CA6) == 0xF3DE
        result = []
        for position in range(65):
            pointer = word(memory, 0xF3DE + 2 * position)
            if pointer >> 8 == 1:
                assert len(result) == len(set(result)) and len(result) <= 46
                return result
            key = word(memory, pointer + 1)
            assert 0 <= key < 46
            assert word(memory, 0xF0FD + 16 * key + 12) == pointer
            result.append(key)
        raise AssertionError('Ограничитель списка не найден')

    def loader(*args, **kwargs):
        previous_probe = kwargs['cpu_probe']

        def probe(cpu):
            previous_probe(cpu)
            # Захват каждой исходной команды сохраняет уже установленный наблюдатель сценария.
            for opcode, original in enumerate(tuple(cpu.opcodes)):
                def execute(original=original):
                    nonlocal current, frame_seen
                    memory, r = cpu.memory, cpu.registers
                    pc = r[PC]
                    if memory.o7ffd & 7 == 0:
                        if pc == 0x9A81 and bytes(memory[pc:pc + 3])[:1] == b'\x3e':
                            frame_seen = True
                        if frame_seen and pc == 0x9DBA:
                            dispatch_entries.append(dict(list_keys=keys(memory), EventEnabled=memory[0x9A82]))
                            current = None
                        if frame_seen and pc == 0x9DDC:
                            assert bytes(memory[pc:pc + 3]) == bytes.fromhex('22319e')
                            key = r[H] * 256 + r[L]
                            column, row = r[C], r[B]
                            assert 0 <= row < 24 and 0 <= column < 32
                            owner = memory[0x8600 + 32 * row + column]
                            assert 1 <= owner <= 46
                            pair = 0x8500 + 2 * (owner - 1)
                            assert word(memory, pair) == key and 0 <= key < 46
                            before = keys(memory)
                            current = dict(key=key, owner=owner, cell=[column, row],
                                list_before_cleanup=before, present_before_cleanup=key in before,
                                EventEnabled_before_cleanup=memory[0x9A82], handler_transfer=False)
                            selected.append(current)
                        if frame_seen and pc == 0x9DE6:
                            assert current is not None
                            assert r[H] * 256 + r[L] == r[D] * 256 + r[E] == current['key']
                            after = keys(memory)
                            current.update(list_after_cleanup=after,
                                present_after_cleanup=current['key'] in after,
                                EventEnabled_after_cleanup=memory[0x9A82])
                            if current['present_before_cleanup']:
                                assert current['present_after_cleanup']
                        if frame_seen and pc == 0x9E09:
                            assert current is not None and memory[0x9A82] != 0
                            assert current['present_after_cleanup']
                            target = word(memory, 0xF0FD + 16 * current['key'] + 6) + 3
                            assert r[H] * 256 + r[L] == target
                            assert r[D] * 256 + r[E] == current['key']
                            current.update(handler_transfer=True, target=target)
                    original()
                cpu.opcodes[opcode] = execute
        kwargs['cpu_probe'] = probe
        return original_loader(*args, **kwargs)

    scenario.check_intro_transition = loader
    try:
        underlying = scenario.check(first_press_chord=first_press_chord)
    finally:
        scenario.check_intro_transition = original_loader
    assert dispatch_entries and selected
    assert all('list_after_cleanup' in row for row in selected)
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        scenario_producer_sha256=sha256(Path(scenario.__file__).read_bytes()).hexdigest(),
        original_disk_sha256=underlying['original_disk_sha256'],
        underlying_result_sha256=sha256(json.dumps(underlying, sort_keys=True).encode()).hexdigest(),
        input_profile=underlying['input_profile'],
        dispatch_entries=dispatch_entries, selected_paths=selected,
        selected_paths_count=len(selected), handler_transfers=sum(row['handler_transfer'] for row in selected),
        selected_absent_before_cleanup=sum(not row['present_before_cleanup'] for row in selected),
        selected_absent_after_cleanup=sum(not row['present_after_cleanup'] for row in selected),
        observed_handler_keys=sorted({row['key'] for row in selected if row['handler_transfer']}),
        observer_changed_RAM_registers_or_input=False, original_ISR_entries=underlying['UI_ISR_entries'],
        trdos_calls_substituted=False, all_UI_paths_or_IRQ_schedules_proved=False,
        assembly_executed=False, native_execution=False)
    report_name = ('OwnerMapDispatchMembershipChordVerification.json' if first_press_chord
                   else 'OwnerMapDispatchMembershipVerification.json')
    (ROOT / 'Tools/Disasm/Reports' / report_name).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Выбранных путей:', len(selected), 'передач обработчику:', result['handler_transfers'],
          'отсутствующих ключей:', result['selected_absent_before_cleanup'])
    return result


if __name__ == '__main__':
    check()
