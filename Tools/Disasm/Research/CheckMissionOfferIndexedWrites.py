"""Косвенная запись промежуточных байтов предложения либо тела NEWS через LANG.

Документация: ../../../Docs/MissionOffer.md#условный-писатель-через-lang
Профиль --news: ../../../Docs/StationNewsTransfer.md#условная-запись-через-lang
Текст присваивания подставляется в RAM модели, исходники игры не меняются.
"""
from collections import Counter
import argparse
from hashlib import sha256
import json
import re
from pathlib import Path

from CheckRowHighlight import SliceableMemory
from CheckScreenUpdate import PortTrace, put
from CheckStationFlightCycle import DISK, ROOT, payload
from ProbeShipPreviewCallbacks import make_context
from skoolkit.simulator import Simulator
from skoolkit.simutils import PC, SP, get_registers


STATE = 0x983B
QUANTITIES = 0x98F6
TARGETS = tuple(range(0x98B4, 0x98BC))
NEWS_TARGETS = tuple(range(0x98C0, 0x98C6))
SCRIPT = 0xCA8F


class ObservedMemory(SliceableMemory):
    recording = False

    def __getitem__(self, address):
        value = super().__getitem__(address)
        if self.recording and isinstance(address, int) and address in self.observed_targets:
            self.target_reads.append((address, self.registers[PC], value))
        return value

    def __setitem__(self, address, value):
        if self.recording and isinstance(address, int) and STATE <= address < STATE + 512:
            self.state_writes.append((address, self.registers[PC], value))
        super().__setitem__(address, value)


def check_cargo_index_numbering():
    """Два способа задания индекса g для младших байтов четырёх промежуточных слов."""
    reports = ROOT / 'Tools/Disasm/Reports'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(DISK).hexdigest() == manifest['sha256']
    for slot in (4, 5):
        entry = next(row for row in manifest['entries'] if row['slot'] == slot)
        assert payload(slot) == DISK[entry['offset']:entry['offset'] + entry['length']]
    functions = json.loads((reports / 'Functions.json').read_bytes())
    entry = next(row['address'] for row in functions if row['region'] == 'Text' and row['name'] == 'ReadCargoField')
    index_owner = next(row for row in functions if row['region'] == 'Text' and row['name'] == 'GetCargoIndex')
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    index_body = [row for group in json.loads(flow_bytes) if group['name'] == 'Text'
                  for row in group['instructions'] if index_owner['offset'] <= row['offset'] < index_owner['end_offset']]
    assert [row['operation'] for row in index_body] == [
        'LD A,(#7068)', 'LD C,A', 'LD A,(#7026)', 'ADD A,C', 'LD C,A', 'LD B,#00', 'RET']
    cargo_row, cargo_base = [int(re.fullmatch(r'LD A,\(#([0-9A-F]{4})\)', index_body[index]['operation'])[1], 16)
                             for index in (0, 2)]
    _, _, banks = make_context()
    banks = [bytearray(bank) for bank in banks]
    lang = payload(5)
    banks[6][:len(lang)] = lang
    profiles = []
    for index in range(49, 53):
        target = 0x9852 + 2 * index
        number = index + 1
        assert target == 0x98B4 + 2 * (index - 49)
        for value in (0, 0x23, 0xE5):
            for explicit in (False, True):
                memory = ObservedMemory(banks=[bytearray(bank) for bank in banks], out7ffd=0x16)
                memory.observed_targets = TARGETS
                cpu = Simulator(memory)
                cpu.set_tracer(PortTrace(cpu))
                memory.registers = cpu.registers
                memory[cargo_base], memory[cargo_row], memory[target] = index, 0, value
                suffix = str(number).encode('ascii') if explicit else b''
                put(memory, SCRIPT, suffix + b'\0')
                put(memory, 0x7FFE, bytes.fromhex('ff3f'))
                snapshot = bytes(memory[STATE:STATE + 512])
                cpu.registers[:] = get_registers(dict(PC=entry, SP=0x7FFE, IX=SCRIPT, IY=0x5C3A), None, False)
                memory.target_reads, memory.state_writes, memory.recording = [], [], True
                for _ in range(1000):
                    if cpu.registers[PC] == 0x3FFF:
                        break
                    cpu.run()
                else:
                    raise AssertionError(('Чтение g не вернулось', index, explicit))
                memory.recording = False
                r = cpu.registers
                assert r[6] * 256 + r[7] == target
                assert r[4] * 256 + r[5] == value
                assert r[8] * 256 + r[9] == SCRIPT + len(suffix)
                assert r[SP] == 0x8000 and memory.o7ffd == 0x16
                assert len(memory.target_reads) == 1 and memory.target_reads[0][::2] == (target, value)
                assert not memory.state_writes and bytes(memory[STATE:STATE + 512]) == snapshot
                profiles.append(dict(ui_index=index, explicit_g_number=number, explicit_number_used=explicit,
                                     target=target, read_value=value, target_read_PC=memory.target_reads[0][1]))
    assert len(profiles) == 24
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        cases=len(profiles), profiles=profiles, original_reader_and_number_parser_executed=True,
        scripts_prepared_in_RAM_only=True, byte_bit7_preserved=True,
        save_state_preserved=True, ordinary_return_and_cursor_checked=True,
        natural_out_of_list_index_generation_proved=False,
        field_original_purpose_proved=False, IRQ_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'MissionOfferCargoIndexNumberingVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return result


def main(news=False):
    targets = NEWS_TARGETS if news else TARGETS
    _, _, banks = make_context()
    banks = [bytearray(bank) for bank in banks]
    lang = payload(5)
    banks[6][:len(lang)] = lang
    # Исходный сценарий заканчивается первым полным нулём, байт команды i в нём отсутствует вообще.
    original_script = lang[SCRIPT - 0xC000:]
    original_script = original_script[:original_script.index(0) + 1]
    assert len(original_script) == 1161 and b'i' not in original_script
    original = payload(4)[STATE - 0x6000:STATE - 0x6000 + 512]
    assert len(original) == 512
    memory = ObservedMemory(banks=banks, out7ffd=0x16)
    memory.observed_targets = targets
    cpu = Simulator(memory)
    cpu.set_tracer(PortTrace(cpu))
    memory.registers = cpu.registers
    initial = get_registers({'PC': 0xC000, 'SP': 0x7FFE, 'IY': 0x5C3A}, None, False)
    counts = Counter()
    profiles = []
    values = (0, 35, 127, 128, 255, 256, 65535)
    for target in targets:
        # Обратный расчёт явного десятичного номера с учётом DEC HL и оборачивания суммы.
        number = (target - QUANTITIES + 1) & 65535
        assert 1 <= number <= 65535 and len(str(number)) == 5
        assert (QUANTITIES + number - 1) & 65535 == target
        for old in range(256):
            for value in values:
                memory.recording = False
                block = bytearray(original)
                block[target - STATE] = old
                put(memory, STATE, block)
                # Строка заменяет только текст сценария, выполняется настоящий интерпретатор LANG.
                text = f'=i{number}:{value}\r'.encode('ascii') + b'\0'
                put(memory, SCRIPT, text)
                put(memory, 0x7FFE, b'\xFF\x3F')
                memory[0x6306] = 0x16
                cpu.registers[:] = initial
                memory.target_reads, memory.state_writes = [], []
                memory.recording = True
                for _ in range(25000):
                    if cpu.registers[PC] == 0x3FFF:
                        break
                    cpu.run()
                else:
                    raise AssertionError(('нет возврата', target, old, value, cpu.registers[PC]))
                memory.recording = False
                # Первый читатель захватывает адрес, Store повторно читает прежний бит 7 перед записью.
                assert memory.target_reads == [(target, 0xC1DC, old), (target, 0xC6DC, old)], (
                    target, old, value, memory.target_reads)
                stored = (value & 255) ^ (255 if old & 128 else 0)
                assert memory.state_writes == [(target, 0xC6E2, stored)], (
                    target, old, value, memory.state_writes)
                block[target - STATE] = stored
                assert bytes(memory[STATE:STATE + 512]) == block
                assert cpu.registers[SP] == 0x8000 and memory.o7ffd == 0x16
                counts[target] += 1
        profiles.append(dict(address=target, decimal_script_index=number, cases=counts[target]))
    assert counts.total() == len(targets) * 256 * len(values)
    report = dict(passed=True, cases=counts.total(), profiles=profiles,
        original_disk_sha256=sha256(DISK).hexdigest(), lang_sha256=sha256(lang).hexdigest(),
        original_market_script_bytes=len(original_script),
        original_market_script_sha256=sha256(original_script).hexdigest(),
        original_market_script_contains_literal_i=False,
        runtime_script_mutations_excluded=False,
        all_old_byte_values=True, right_values=list(values),
        original_lang_instructions_executed=True, substituted_script_text=True,
        exact_target_reads_and_state_writes=True, all_512_state_bytes_compared=True,
        ordinary_stack_return_and_bank_preserved=True,
        original_script_contains_these_assignments_proved=False,
        original_game_data_purpose_proved=False, global_writer_graph_complete=False,
        irq_executed=False, assembly_executed=False, native_execution=False)
    # Выбор отдельного отчёта NEWS сохраняет прежнее доказательство для предложения.
    report_name = 'NewsIndexedWritesVerification.json' if news else 'MissionOfferIndexedWritesVerification.json'
    (ROOT / 'Tools/Disasm/Reports' / report_name).write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, cases=counts.total(), profiles=profiles), indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--news', action='store_true', help='проверить шесть байтов тела NEWS вместо предложения')
    main(news=parser.parse_args().news)
