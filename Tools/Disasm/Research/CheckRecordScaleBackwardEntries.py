"""Обратные входы изменяемого JR масштаба при подготовленных e=8 и e=9.

Документация: ../../../Docs/ActionRecordScale.md#обратные-входы-при-показателях-8-и-9
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckMusic import Simulator, get_registers, PC, SP
from InspectZ80 import decoder
from skoolkit.simutils import R, T

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'


def check():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 17)
    original = bytes(0x6000) + disk[entry['offset']:entry['offset'] + entry['length']]
    flow_bytes = (REPORTS / 'ControlFlow.json').read_bytes()
    code = {row['address']: row for region in json.loads(flow_bytes) if region['name'] == 'Action'
            for row in region['instructions']}
    prefix = [code[pc] for pc in (0xE594, 0xE596, 0xE597, 0xE59A, 0xE59D)]
    constants = ROOT / 'Includes/Const/Include.inc'
    section = constants.read_text('utf-8').split('module ActionRecordScaleConst', 1)[1].split('endmodule', 1)[0]
    binding = re.search(r'^StackLoopEntry\s+equ\s+#([0-9A-F]+)\s*;', section, re.M)
    assert binding and int(binding[1], 16) == 0xE59C
    # Сверка точного префикса, читается только H до замены HL на 00C8.
    assert [row['operation'] for row in prefix] == [
        'LD A,#06', 'SUB H', 'LD HL,#00C8', 'LD (#E59E),A', 'JR #E59D']
    for row in prefix:
        raw = bytes.fromhex(row['hex'])
        assert original[row['address']:row['address'] + len(raw)] == raw
    # Проверка перекрывающегося PUSH, физически это старший байт адреса E59E.
    overlap = decoder(original).disassemble(0xE59C, 0xE59D, 'h')[0]
    assert overlap.operation == 'PUSH HL' and bytes(overlap.bytes) == b'\xE5'
    modified_bytes = (REPORTS / 'ModifiedCode.json').read_bytes()
    writers = [row for row in json.loads(modified_bytes)
               if row['region'] == 'Action' and row['writer'] == 0xE59A and row['target'] == 0xE59E]
    assert len(writers) == 1 and writers[0]['size'] == 1 and writers[0]['target_bank'] == 0
    cases = []
    for exponent in (8, 9):
        memory = bytearray(original)
        cpu = Simulator(memory)
        cpu.registers[:] = get_registers(dict(AF=0x5A5D, HL=exponent * 256 + 0x5A,
            DE=0x2468, BC=0x369C, IX=0xA100, IY=0x5C3A, SP=0xBFFE, PC=0xE594, R=0xF3), None, False)
        initial_r = cpu.registers[R]
        # Исполнение настоящей записи смещения, JR ещё не выполняется.
        for pc in (0xE594, 0xE596, 0xE597, 0xE59A):
            assert cpu.registers[PC] == pc
            cpu.run()
        delta = (6 - exponent) & 255
        expected = bytearray(original)
        expected[0xE59E] = delta
        assert memory == expected and cpu.registers[PC] == 0xE59D
        assert cpu.registers[0] == delta and cpu.registers[6:8] == [0, 200]
        prepared = cpu.registers.copy()
        target = 0xE59D if exponent == 8 else 0xE59C
        iterations = 128
        # Проверка каждого повтора и всех стековых слов в области, не пересекающей исходный код.
        if exponent == 9:
            cpu.run()
            assert cpu.registers[PC] == target
        for index in range(iterations):
            if exponent == 9:
                assert cpu.registers[PC] == 0xE59C
                cpu.run()
                stack = 0xBFFE - 2 * (index + 1)
                expected[stack:stack + 2] = b'\xC8\x00'
                assert cpu.registers[SP] == stack and cpu.registers[PC] == 0xE59D
            cpu.run()
            assert cpu.registers[PC] == target and memory == expected
        m1 = iterations if exponent == 8 else 1 + 2 * iterations
        registers = prepared.copy()
        registers[PC] = target
        registers[SP] = 0xBFFE if exponent == 8 else 0xBFFE - 2 * iterations
        registers[R] = (prepared[R] & 128) | ((prepared[R] + m1) & 127)
        # Время не участвует в доказательстве цикла при исключённых IRQ и внешних изменениях.
        registers[T] = cpu.registers[T]
        assert cpu.registers == registers
        assert cpu.registers[R] == (initial_r & 128) | ((initial_r + 4 + m1) & 127)
        cases.append(dict(exponent_fixture=exponent, displacement=delta, first_target=target,
            repeated_instruction_PCs=[0xE59D] if exponent == 8 else [0xE59C, 0xE59D],
            iterations=iterations, M1_after_prefix=m1, final_PC=cpu.registers[PC],
            final_SP=cpu.registers[SP], stack_bytes_written=0 if exponent == 8 else 2 * iterations,
            full_memory_checked_after_each_iteration=True, all_registers_except_time_checked=True,
            prefix_HL_low_byte_fixture=0x5A, canonical_prefix_reads_only_H_before_LD_HL=True))
    # Продолжение того же e=9 до первой записи в три байта самого цикла.
    loop_bytes = {0xE59C, 0xE59D, 0xE59E}
    first_hit = next(n for n in range(129, 32769)
                     if {(0xBFFE - 2 * n) & 65535, (0xBFFF - 2 * n) & 65535} & loop_bytes)
    assert first_hit == 27952
    ram_writes, rom_writes = 256, 0
    for n in range(129, first_hit + 1):
        assert cpu.registers[PC] == 0xE59C and memory[0xE59C:0xE59F] == bytes.fromhex('e518fd')
        cpu.run()
        stack = (0xBFFE - 2 * n) & 65535
        for address, value in ((stack, 0xC8), ((stack + 1) & 65535, 0)):
            if address >= 0x4000:
                expected[address] = value
                ram_writes += 1
            else:
                rom_writes += 1
        assert cpu.registers[SP] == stack and cpu.registers[PC] == 0xE59D and memory == expected
        if n != first_hit:
            cpu.run()
            assert cpu.registers[PC] == 0xE59C
    # Новый JR только декодируется, дальнейшее исполнение после повреждения цикла не запускается.
    changed_jump = decoder(memory).disassemble(0xE59D, 0xE59F, 'h')[0]
    assert cpu.registers[SP] == 0xE59E and memory[0xE59D:0xE59F] == bytes.fromhex('18c8')
    assert changed_jump.operation == 'JR #E567'
    registers = prepared.copy()
    registers[PC], registers[SP] = 0xE59D, 0xE59E
    registers[R] = (prepared[R] & 128) | ((prepared[R] + 2 * first_hit) & 127)
    registers[T] = cpu.registers[T]
    assert cpu.registers == registers and (ram_writes, rom_writes) == (39520, 16384)
    overwrite = dict(pushes_since_prefix=first_hit, completed_PUSH_JR_repetitions=first_hit - 1,
        writer_pc=0xE59C, writer_operation='PUSH HL', implicit_stack_write=True,
        RAM_byte_writes=ram_writes, ignored_ROM_byte_writes=rom_writes,
        final_PC=cpu.registers[PC], final_SP=cpu.registers[SP],
        first_loop_byte_written=0xE59E, previous_value=0xFD, new_value=0xC8,
        additional_byte_written=0xE59F, additional_byte_value=0,
        pending_JR_hex='18c8', pending_JR_target=0xE567, pending_JR_not_executed=True,
        ROM_stack_writes_suppressed_by_simulator=True, no_interrupts_or_external_writers=True,
        full_memory_checked_after_each_push=True)
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(), modified_code_sha256=sha256(modified_bytes).hexdigest(),
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(), original_prefix=prefix,
        overlap_entry_alias=dict(name='ActionRecordScaleConst.StackLoopEntry', address=0xE59C,
            path=constants.relative_to(ROOT).as_posix(), source_sha256=sha256(constants.read_bytes()).hexdigest()),
        existing_operand_writer=writers[0], overlapping_PUSH=dict(address=0xE59C, original_hex='e5',
            containing_instruction=0xE59A, containing_operation='LD (#E59E),A'), cases=cases,
        e8_self_loop_proved_if_no_interrupt_or_external_opcode_change=True,
        e9_stack_consumption_formula='SP(n) = (entry_SP - 2*n) AND FFFF while loop bytes remain unchanged',
        e9_first_loop_overwrite=overwrite,
        e9_execution_after_loop_instruction_overwrite_not_performed=True,
        entry_is_local_prefix_after_header_read=True, original_header_reader_not_executed=True,
        exponent_values_are_fixtures_not_original_model_headers=True,
        natural_game_origin_of_8_or_9_not_proved=True,
        CPU_execution=True, IRQ_executed=False, assembly_executed=False, native_execution=False)
    (REPORTS / 'RecordScaleBackwardEntriesVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('e=8: JR на себя, e=9: 27952 PUSH до изменения операнда JR, дальнейший JR не исполнен.')
    return result


if __name__ == '__main__':
    check()
