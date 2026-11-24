"""Ключ панели отделяет найденную обёртку от произвольного кандидата Append.

Документация: ../../../Docs/PeriodicVariants.md#входной-hl-передаётся-без-ограничения
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckStationExit import ROOT, Simulator, PC, SP, put
from CheckRowHighlight import make_context
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simutils import H, L


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code = {row['address']: row for group in flow if group['name'] == 'Station'
            for row in group['instructions']
            if 0x78BD <= row['address'] < 0x78CD or 0xBE38 <= row['address'] < 0xBE91}
    assert code[0x78CA]['operation'] == 'CALL #BE38'
    assert code[0xBE42]['operation'] == 'JR Z,#BE7F'
    for row in code.values():
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
    _, _, banks = make_context()
    # Проверка полного входного слова HL до выбора ветви поиска либо Append.
    prefix = [code[pc] for pc in sorted(code) if 0x78BD <= pc < 0x78CD]
    assert [row['operation'] for row in prefix] == [
        'LD A,(#9E78)', 'OR A', 'RET NZ', 'XOR A', 'LD (#78D7),A',
        'LD DE,(#788D)', 'CALL #BE38']
    candidate_memory = SliceableMemory(banks=[bytearray(bank) for bank in banks], out7ffd=0x10)
    candidate_memory[0x9E78] = 0
    put(candidate_memory, 0x788D, b'\x14\x00')
    candidate_cpu = Simulator(candidate_memory, {'PC': 0x78BD, 'SP': 0x7FFE})
    initial_registers = candidate_cpu.registers.copy()
    icon_candidates = []
    for candidate in range(65536):
        candidate_cpu.registers[:] = initial_registers
        candidate_cpu.registers[H], candidate_cpu.registers[L] = candidate >> 8, candidate & 255
        candidate_memory[0x78D7] = 0xFF
        for row in prefix:
            pc = candidate_cpu.registers[PC]
            raw = bytes.fromhex(row['hex'])
            assert pc == row['address'] and bytes(candidate_memory[pc:pc + len(raw)]) == raw
            candidate_cpu.run()
        assert candidate_cpu.registers[PC] == 0xBE38
        assert candidate_cpu.registers[H] * 256 + candidate_cpu.registers[L] == candidate
        assert candidate_cpu.registers[SP] == 0x7FFC
        assert bytes(candidate_memory[0x7FFC:0x7FFE]) == b'\xCD\x78'
        assert candidate_memory[0x78D7] == 0
        if 0xA020 <= candidate < 0xA05B:
            icon_candidates.append(candidate)
    assert icon_candidates == list(range(0xA020, 0xA05B))
    profiles = []
    all_visited = set()
    for present in (True, False):
        memory = SliceableMemory(banks=[bytearray(bank) for bank in banks], out7ffd=0x10)
        # Общая подготовленная фикстура не является результатом игрового жизненного цикла окна.
        memory[0x9E78] = 0
        memory[0x78D7] = 0xFF
        put(memory, 0x788D, b'\x14\x00')
        put(memory, 0x9CA6, b'\xDE\xF3')
        put(memory, 0xF3DE, bytes([0xA5]) * 256)
        initial_list = b'\x8C\x78\x01\x01' if present else b'\x01\x01'
        put(memory, 0xF3DE, initial_list)
        original_icon = bytes(memory[0xA020:0xA05B])
        cpu = Simulator(memory, {'PC': 0x78BD, 'SP': 0x7FFE, 'HL': 0xA020},
                        config={'fast_ldir': False})
        visited = set()
        for _ in range(1000):
            pc = cpu.registers[PC]
            if pc == 0x78CD:
                break
            assert pc in code
            raw = bytes.fromhex(code[pc]['hex'])
            assert bytes(memory[pc:pc + len(raw)]) == raw
            visited.add(pc)
            cpu.run()
        else:
            raise AssertionError('Нет возврата MoveItemToTail в RefreshVariantPanel')
        selected = cpu.registers[6] * 256 + cpu.registers[7]
        expected = 0x788C if present else 0xA020
        assert selected == expected
        assert bytes(memory[0xF3DE:0xF3E2]) == expected.to_bytes(2, 'little') + b'\x01\x01'
        assert cpu.registers[SP] == 0x7FFE and memory[0x78D7] == 0
        assert bytes(memory[0xA020:0xA05B]) == original_icon
        assert (0xBE7F in visited) != present
        all_visited.update(visited)
        profiles.append(dict(key_present=present, incoming_HL=0xA020, item_index=20,
            returned_HL=selected, final_list_words=[selected, 0x0101],
            append_taken=not present, stop_PC=0x78CD, stop_SP=cpu.registers[SP],
            executed_original_positions=len(visited), CopyWindowIcon_executed=False))
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_instruction_positions_checked=len(code), executed_original_positions=len(all_visited),
        profiles=profiles, real_refresh_prefix_and_MoveItemToTail_executed=True,
        callee_calls_substituted=False, arbitrary_HL_not_rejected_by_append=True,
        refresh_prefix_candidate_domain=dict(
            input_HL_cases=65536, original_prefix_instructions=7,
            CPU_instruction_executions=65536 * 7, entry=0x78BD, stop=0xBE38,
            incoming_HL_preserved_at_MoveItemToTail_entry_for_every_word=True,
            actual_CALL_and_return_word_checked=True,
            CopyWindowIcon_body_candidates_not_rejected=icon_candidates,
            Active_zero_and_ItemIndex_20_prepared=True,
            MoveItemToTail_not_executed_in_full_word_sweep=True,
            caller_HL_values_or_missing_key_reachability_proved=False),
        missing_key_profile_violates_RefreshVariantPanel_contract=True,
        missing_key_game_reachability_proved=False, lifecycle_or_global_unused_proved=False,
        prepared_station_RAM_and_pointer_fields_are_fixtures=True,
        refresh_rendering_continuation_executed=False, fast_LDIR=False,
        interrupts_executed=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    report = inspect()
    (ROOT / 'Tools/Disasm/Reports/VariantRefreshAppendBoundaryVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('RefreshVariantPanel: найденный ключ отбрасывает A020, отсутствие ключа добавляет A020.')
