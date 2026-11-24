"""Условная запись семи полей Unknown03 через полный индекс писателя LANG i.

Документация: ../../../Docs/StationTransportTradeTables.md#условная-запись-корабельных-полей-через-lang-i
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckIndexedWriters import Memory, Simulator, get_registers
from skoolkit.simutils import PC, SP, D, E, H, L, B, C


ROOT = Path(__file__).resolve().parents[3]


def run_to(cpu, start, stop, limit):
    cpu.registers[PC] = start
    for _ in range(limit):
        if cpu.registers[PC] == stop:
            return
        cpu.run()
    raise AssertionError(('Не достигнут возврат', hex(cpu.registers[PC]), hex(stop)))


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    original = bytearray(65536)
    # Проверка физических источников станции и фиксированного окна LANG.
    for slot, address in ((4, 0x6000), (5, 0xC000)):
        entry = entries[slot]
        raw = disk[entry['offset']:entry['offset'] + entry['allocated_length']]
        assert sha256(raw).hexdigest() == entry['sectors_sha256']
        original[address:address + len(raw)] = raw
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    checked = 0
    for group in flow:
        if group['name'] != 'Text':
            continue
        for row in group['instructions']:
            assert row['slot'] == 5
            raw = bytes.fromhex(row['hex'])
            offset = entries[5]['offset'] + row['offset']
            assert original[row['address']:row['address'] + len(raw)] == raw == disk[offset:offset + len(raw)]
            checked += 1
    assert checked > 0
    symbols_bytes = (reports / 'Symbols.json').read_bytes()
    symbols = json.loads(symbols_bytes)
    assert symbols['Text.PushSecondQuantityWriter.Entry'] == 0xC6E4
    assert symbols['Text.ReadSecondQuantity.Entry'] == 0xC1EC
    memory = Memory(65536)
    memory[:] = original
    cpu = Simulator(memory)
    initial = get_registers({'SP': 0x7FFE, 'HL': 0x1357, 'DE': 0x247A, 'BC': 0x36C9,
        'AF': 0x5A5C, 'IX': 0xB000, 'IY': 0x5C3A, '^HL': 0xB800,
        '^DE': 0x47AD, '^BC': 0x58BE, '^AF': 0x69CF}, None, False)
    factories = invocations = 0
    profiles = []
    for index in range(7):
        target = 0x9805 + 5 * index
        selector = (target - 0x98F6 + 1) & 0xFFFF
        assert (0x98F6 + selector - 1) & 0xFFFF == target
        text = f'{selector};'.encode('ascii')
        original_byte = original[target]
        for captured_byte in range(256):
            memory.recording = False
            memory[target] = captured_byte
            memory[0xB000:0xB000 + len(text)] = text
            memory[0x7FFE:0x8000] = b'\xFF\x3F'
            cpu.registers[:] = initial
            memory.writes.clear()
            memory.recording = True
            run_to(cpu, 0xC6E4, 0x3FFF, 1000)
            memory.recording = False
            captured = captured_byte if captured_byte < 128 else captured_byte ^ 255
            assert int.from_bytes(memory[0xC6CD:0xC6CF], 'little') == target
            assert memory[0xC6D0] == captured and memory[target] == captured_byte
            assert all(address != target for address, value in memory.writes)
            assert memory[0xB800:0xB802] == b'\xCB\xC6'
            assert cpu.registers[SP] == 0x8000
            factories += 1
            for current in (captured_byte, captured_byte ^ 128):
                for right in (0, 1, 127, 128, 255, 256, 65535):
                    for operator in (0xC488, 0xC491):
                        memory[target] = current
                        cpu.registers[:] = initial
                        registers = cpu.registers
                        registers[SP] = 0x7FFA
                        registers[B], registers[C] = right >> 8, right & 255
                        memory[0x7FFA:0x7FFE] = operator.to_bytes(2, 'little') + b'\xFF\x3F'
                        memory.writes.clear()
                        memory.recording = True
                        run_to(cpu, 0xC6CB, 0x3FFF, 100)
                        memory.recording = False
                        # Расчёт насыщенной арифметики и кодирования по текущему старшему биту цели.
                        result = min(captured + right, 65535) if operator == 0xC488 else max(captured - right, 0)
                        stored = (result & 255) ^ (255 if current & 128 else 0)
                        assert memory[target] == stored
                        assert registers[D] * 256 + registers[E] == result
                        assert registers[H] * 256 + registers[L] == target
                        assert registers[B] * 256 + registers[C] == right
                        assert registers[SP] == 0x7FFE
                        assert memory[0x7FFC:0x7FFE] == b'\xFF\x3F'
                        assert memory.writes == [(0x7FFA, target & 255), (0x7FFB, target >> 8),
                            (0x7FF8, 0xDB), (0x7FF9, 0xC6), (target, stored)]
                        invocations += 1
        profiles.append(dict(record=index, target=target, selector_number=selector,
                             original_byte=original_byte, captured_values=256,
                             current_marker_variants_per_capture=2))
        memory[target] = original_byte
    assert factories == 1792 and invocations == 50176
    dependencies = ['CheckIndexedWriters.py', 'CheckGeometryReturnEntries.py']
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        symbols_sha256=sha256(symbols_bytes).hexdigest(), Text_instructions_checked=checked,
        imported_helpers_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
                                 for name in dependencies},
        profiles=profiles, factory_cases=factories, arithmetic_invocations=invocations,
        original_factory_reader_and_store_executed=True, factory_does_not_write_target=True,
        exact_Invoke_RAM_write_sequence_checked=True,
        captured_operand_and_current_marker_distinguished=True,
        all_256_initial_field_values_checked=True,
        explicit_numeric_text_stack_and_fixed_LANG_window_prepared=True,
        token_dispatch_and_original_game_path_executed=False,
        native_large_index_reachability_or_speed_units_proved=False,
        global_nonuse_or_all_writers_proved=False,
        interrupts_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'ShipSpeedWriterAliasesVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'LANG i: {factories} захвата, {invocations} арифметических записей семи полей, проверки прошли.')
    return result


if __name__ == '__main__':
    check()
