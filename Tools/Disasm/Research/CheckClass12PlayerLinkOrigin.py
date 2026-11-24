"""Выбор #1A и чтение PLAYER исходной цепочкой State09 -> State0B.

Документация: ../../../Docs/ActionPreferredRecord.md#код-1a-и-связь-с-player
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckActionParameterActivation import flat_action
from CheckClass12State09Byte11 import ReadBanks
from CheckMusic import Simulator, get_registers, PC
from ReferenceActionFoldedRandom import step
from skoolkit.simutils import A, H, L, SP, R


ROOT = Path(__file__).resolve().parents[3]


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 17)
    source = (ROOT / (entry['path'] + '.bin')).read_bytes()
    assert source == disk[entry['offset']:entry['offset'] + len(source)]
    flat = flat_action()
    assert bytes(flat[0x6000:0x7F8F]) == source[0x23D:0x21CC]
    assert bytes(flat[0x7F8F:0x10000]) == source[0x1F8F:]
    base = [bytearray(0x4000) for _ in range(8)]
    for bank, origin in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        base[bank][:] = bytes(flat[origin:origin + 0x4000])
    # Подбор граничных младших байтов настоящего следующего слова потока 2.
    seeds = {}
    for word in range(65536):
        result = step(word, 0)
        low = result['word'] & 255
        if low in (0, 39, 40, 255):
            seeds.setdefault(low, (word, result))
        if len(seeds) == 4:
            break
    assert set(seeds) == {0, 39, 40, 255}
    memory = ReadBanks(banks=[bank.copy() for bank in base], out7ffd=16)
    memory.watched_offsets = {0x2100 + 64 * i + 17 for i in range(26)}
    cpu = Simulator(memory)
    cases = []
    for status in (0, 79, 80, 95, 96, 127, 128, 255):
        for low, (word, result) in sorted(seeds.items()):
            for refresh in (227, 228, 253):
                memory.watching = memory.recording = False
                for bank in range(8):
                    memory.banks[bank][:] = base[bank]
                # Подготовка опоры класса 0, родителя класса 12, одного свободного слота и маркера.
                for index in range(4):
                    pointer = 0xA100 + 64 * index
                    for offset in range(64):
                        memory[pointer + offset] = 0
                    memory[pointer] = index + 1 if index < 3 else 128
                    memory[pointer + 1] = 1 if index < 2 else 128
                parent = 0xA140
                memory[parent + 18], memory[parent + 10], memory[parent + 17] = 18, 9, 0xA5
                memory[0x9BCD] = status
                memory[0xEBEA], memory[0xEBEB], memory[0xEBEC] = word & 255, word >> 8, 0
                player_before = bytes(memory[0xA780:0xA7C0])
                assert player_before == bytes(flat[0xA780:0xA7C0]) and player_before[1] != 128
                cpu.registers[:] = get_registers({'IX': parent, 'SP': 0xBFFE}, None, False)
                cpu.registers[R] = refresh
                memory.field_reads, memory.writes = [], []
                accesses = []
                # Все семь вызовов сохраняют состояния, фазу и поля, созданные предыдущим вызовом.
                for call in range(7):
                    memory.watching = memory.recording = False
                    memory[0xBFFE], memory[0xBFFF] = 255, 63
                    cpu.registers[SP] = 0xBFFE
                    cpu.registers[PC] = 0xF51E if call == 0 else 0xF3F0
                    memory.watching = memory.recording = True
                    for instructions in range(5000):
                        pc = cpu.registers[PC]
                        if pc == 0x3FFF:
                            break
                        if pc == 0xE6A7:
                            accesses.append(dict(call=call, index=cpu.registers[A]))
                        if pc == 0xF407:
                            accesses[-1]['calculated_address'] = cpu.registers[H] * 256 + cpu.registers[L]
                        if pc == 0xF408:
                            accesses[-1]['read_address'] = cpu.registers[H] * 256 + cpu.registers[L]
                        cpu.run()
                        if pc == 0xF408:
                            accesses[-1]['read_value'] = cpu.registers[A]
                    else:
                        raise AssertionError(('Нет возврата', status, low, refresh, call))
                    memory.watching = memory.recording = False
                    assert memory.o7ffd == 16 and cpu.registers[SP] == 0xC000
                    if call == 0:
                        read_R = (refresh & 128) | ((refresh + 2) & 127)
                        stream_called = read_R >= 0xE6
                        expected = 26 if stream_called and low < 40 and status >= 80 else 0
                        assert [memory[parent + offset] for offset in (10, 13, 22)] == [11, expected, 2]
                        expected_stream = result if stream_called else dict(word=word, fold=0)
                        assert bytes(memory[0xEBEA:0xEBED]) == (
                            expected_stream['word'].to_bytes(2, 'little') + bytes((expected_stream['fold'],)))
                # Проверка фактического преобразования связи и чтения старшего байта связанной записи.
                address = 0xA100 + 64 * expected
                assert accesses == [dict(call=6, index=expected,
                    calculated_address=address, read_address=address + 1,
                    read_value=player_before[1] if expected == 26 else 1)]
                assert [memory[0xA180 + offset] for offset in (10, 11, 17, 18)] == [2, expected, 0x46, 3]
                assert [memory[parent + offset] for offset in (10, 13, 17, 22)] == [11, expected, 0xA5, 1]
                assert bytes(memory[0xA780:0xA7C0]) == player_before
                assert not memory.field_reads
                assert [(offset, byte) for bank, offset, byte in memory.writes
                    if bank == 2 and offset in memory.watched_offsets] == [(0x2191, 0x46)]
                cases.append(dict(StatusCode=status, initial_R=refresh, new_Stream2_low=low,
                    seed_word=word, stream_called=stream_called, selected_index=expected,
                    linked_access=accesses[0]))
    result = dict(passed=True, cases=len(cases), profiles=cases,
        PLAYER_cases=sum(row['selected_index'] == 26 for row in cases),
        fallback_record0_cases=sum(row['selected_index'] == 0 for row in cases),
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], ACTION_sha256=sha256(source).hexdigest(),
        dependency_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
            for name in ('CheckActionParameterActivation.py', 'CheckClass12State09Byte11.py',
                'ReferenceActionFoldedRandom.py')},
        actual_Stream2_generator_executed_when_R_allows=True,
        parent_link_not_assigned_between_handlers=True, original_PLAYER_bytes_retained=True,
        child_LinkedIndex_copied_from_original_selection=True,
        prepared_initial_list_status_and_random_state=True,
        other_records_or_created_child_not_updated_between_parent_calls=True,
        full_UpdateObjects_or_main_loop_executed=False,
        IRQ_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'Class12PlayerLinkOriginVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(len(cases), 'цепочек, PLAYER выбран в', result['PLAYER_cases'], 'случаях')
    return result


if __name__ == '__main__':
    check()
