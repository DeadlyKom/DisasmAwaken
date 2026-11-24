"""Обращения допуска ScheduleSpawn при opcode исходной свёртки, без исполнения CPU."""
from hashlib import sha256
import json
from pathlib import Path

from CheckActionParameterActivation import flat_action
from InspectZ80 import decoder

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    controls = next(group for group in flow if group['name'] == 'Controls')
    fold = [row for row in controls['instructions'] if 0xDDFB <= row['address'] < 0xDE0A]
    assert [row['operation'] for row in fold] == ['LD A,L', 'XOR H', 'XOR E', 'XOR D',
        'AND #07', 'LD C,A', 'JR NZ,#DE06', 'LD C,#C9', 'LD A,C', 'LD (#7B60),A']
    for row in fold:
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
    # Все возможные байты результата XOR рассматриваются до маски, ключ целиком перебирать не нужно.
    generated = {value & 7 or 0xC9 for value in range(256)}
    assert generated == {1, 2, 3, 4, 5, 6, 7, 0xC9} and 0x0A not in generated
    action = flat_action()
    gate_rows = [row for group in flow if group['name'] == 'Action'
                 for row in group['instructions'] if 0x7B58 <= row['address'] < 0x7B66]
    for row in gate_rows:
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw == bytes(action[row['address']:row['address'] + len(raw)])
    assert bytes(action[0x7B60:0x7B63]) == bytes.fromhex('3e003d')
    profiles = []
    # Меняются только байты изолированного декодируемого снимка, файлы игры не меняются.
    for opcode in sorted(generated | {0x3E}):
        lengths = set()
        operations = set()
        for operand in range(256):
            action[0x7B60:0x7B62] = [opcode, operand]
            row = decoder(action).disassemble(0x7B60, 0x7B61, 'h')[0]
            operation = row.operation
            expected = {1: f'LD BC,#3D{operand:02X}', 2: 'LD (BC),A', 3: 'INC BC',
                4: 'INC B', 5: 'DEC B', 6: f'LD B,#{operand:02X}', 7: 'RLCA',
                0x3E: f'LD A,#{operand:02X}', 0xC9: 'RET'}[opcode]
            assert operation == expected
            lengths.add(len(row.bytes))
            operations.add(operation)
        data_reads = ['SP', '(SP+1) AND FFFF'] if opcode == 0xC9 else []
        profiles.append(dict(opcode=opcode, generated=opcode in generated,
            counter_operand_values_checked=256, instruction_lengths=sorted(lengths),
            distinct_decoded_operations=len(operations),
            non_opcode_data_read_addresses=data_reads,
            non_stack_data_read=False, data_write_address='BC' if opcode == 2 else None))
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_instructions_checked=len(fold) + len(gate_rows), XOR_byte_values_checked=256,
        generated_opcodes=sorted(generated), initial_opcode=0x3E, profiles=profiles,
        decoded_cases=9 * 256, LD_A_indirect_BC_opcode_0A_generated=False,
        all_admitted_gate_modes_have_no_non_stack_data_reads=True,
        opcode_01_consumes_counter_byte_and_following_DEC_A_opcode=True,
        possible_write_through_BC_only_opcode=2,
        assumptions=['Фактический opcode допуска является исходным 3E или результатом проверенной свёртки',
                     'Байт по 7B62 сохраняет исходный opcode DEC A',
                     'Стек RET не пересекается с ограничителями шаблонов'],
        code_fetches_are_not_classified_as_indirect_data_reads=True,
        other_opcode_writers_exhausted=False, later_schedule_reads_exhausted=False,
        global_Unknown00_unused_proved=False, CPU_execution=False,
        assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    report = inspect()
    (ROOT / 'Tools/Disasm/Reports/SpawnGateReadOperandsInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Допуск спавна: 2304 декодирования, opcode 0A свёрткой не создаётся, не-стековых чтений данных нет.')
