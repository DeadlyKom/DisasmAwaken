"""Явные записи R в разобранном коде и условное исполнение фрагмента TR-DOS.

Документация: ../../../Docs/ActionNoiseExit.md#источники-старшего-бита-r
"""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

from CheckIntro import ROOT
from CheckMusic import Simulator, get_registers, PC, SP
from skoolkit import ROM48, ROM128
from skoolkit.simutils import R, A, F, H, L, D, E, B, C
from InspectZ80 import decoder


def positions(data, needle):
    return [index for index in range(len(data) - len(needle) + 1)
            if data[index:index + len(needle)] == needle]


def restore_context(dos):
    """Адресные зависимости восстановления R, без исполнения дискового ввода."""
    flat = list(dos) + [0] * 49152
    code = {row.address: row for row in decoder(flat).disassemble(0x2E43, 0x2EC4, 'h')}
    expected = {
        0x2E43: 'LD SP,#40F0', 0x2E52: 'LD HL,(#5CE6)', 0x2E55: 'PUSH HL',
        0x2E56: 'LD DE,(#5CEB)', 0x2E5A: 'PUSH DE',
        0x2E74: 'LD HL,#4100', 0x2E77: 'LD B,#BF',
        0x2E79: 'PUSH BC', 0x2E7A: 'PUSH DE', 0x2E7B: 'CALL #2F1B',
        0x2E7E: 'LD DE,#0100', 0x2E81: 'ADD HL,DE', 0x2E82: 'POP DE',
        0x2E9C: 'POP BC', 0x2E9D: 'DJNZ #2E79',
        0x2E9F: 'POP DE', 0x2EA0: 'POP HL', 0x2EA1: 'LD SP,HL',
        0x2EA2: 'LD A,(#4011)', 0x2EA5: 'PUSH AF',
        0x2EB6: 'LD HL,#4000', 0x2EB9: 'CALL #2F1B',
        0x2EBC: 'POP AF', 0x2EBD: "EX AF,AF'", 0x2EBE: 'POP AF',
        0x2EBF: 'LD R,A', 0x2EC1: 'POP AF', 0x2EC2: 'LD I,A',
    }
    assert all(code[pc].operation == operation for pc, operation in expected.items())
    # Проверка полного локального тела сохраняет и команды выбора дорожки,
    # нельзя выдавать список выбранных адресов за непрерывный путь CPU.
    rows = []
    cursor = 0x2E43
    for pc, row in sorted(code.items()):
        assert pc == cursor and bytes(row.bytes) == dos[pc:pc + len(row.bytes)]
        rows.append(dict(PC=pc, operation=row.operation, hex=bytes(row.bytes).hex()))
        cursor += len(row.bytes)
    assert cursor == 0x2EC4
    bulk = [0x4100 + 0x100 * index for index in range(0xBF)]
    assert len(bulk) == 191 and bulk[-1] == 0xFF00
    return dict(method='static_original_ROM_restore_context',
        rom_sha256=sha256(dos).hexdigest(), instructions=rows,
        setup_SP=0x40F0, saved_resume_SP_word_address=0x5CE6,
        saved_resume_SP_stack_address=0x40EE,
        saved_disk_position_word_address=0x5CEB,
        bulk_call=0x2E7B, bulk_read_calls_on_completed_loop=191,
        bulk_first_destination=bulk[0], bulk_last_destination=bulk[-1], destination_step=0x100,
        final_read_call=0x2EB9, final_destination=0x4000,
        RAM_4000_to_FFFF_covered_if_each_call_transfers_256_bytes=True,
        register_R_source_offset_from_restored_SP=1,
        register_I_source_offset_from_restored_SP=3,
        offsets_measured_after_temporary_AF_POP_at_2EBC=True,
        R_value_not_derived_from_current_R_by_this_fragment=True,
        balanced_returning_subcall_stacks_required=True,
        disk_transfers_or_error_paths_executed=False,
        callers_and_game_reachability_proved=False,
        numeric_layout_is_not_native_execution=True)


def file_read_dispatch(dos):
    """Первый адрес команды C=0E, без исполнения последующего загрузчика."""
    assert dos[0x3D13:0x3D16] == bytes.fromhex('0018e7')
    assert dos[0x3CFD:0x3D00] == bytes.fromhex('c33c28')
    table, cursor = [], 0x288C
    while dos[cursor] != 0xFF:
        table.append(dict(address=cursor, command=dos[cursor],
                          target=int.from_bytes(dos[cursor+1:cursor+3], 'little')))
        cursor += 3
    assert len(table) == 25 and cursor == 0x28D7
    assert [row['command'] for row in table] == list(range(25))
    assert table[14]['target'] == 0x290F
    memory = list(dos) + [0] * 49152
    code = {row.address: row for row in decoder(memory).disassemble(0x2866, 0x288C, 'h')}
    memory[0x5D02:0x5D06] = [0x57, 0x13, 0x68, 0x24]
    paths = set()
    # Проверка всех начальных R заодно подтверждает, что диспетчер не создаёт
    # его старший бит, восстановленный AF и адрес возврата проверяются отдельно.
    for refresh, saved_a in product(range(256), (0xA5, 0xFF)):
        memory[0xBFFC:0xC000] = [0, 0, 0x37, saved_a]
        cpu = Simulator(memory)
        cpu.registers[:] = get_registers(dict(PC=0x2866, SP=0xBFFE,
            AF=0x1234, BC=0x360E, HL=0x1111, DE=0x2222, R=refresh), None, False)
        before = memory.copy()
        path = []
        for _ in range(300):
            pc = cpu.registers[PC]
            if pc == 0x290F:
                break
            assert pc in code
            path.append(pc)
            cpu.run()
        else:
            raise AssertionError('Диспетчер C=0E не достиг 290F')
        regs = cpu.registers
        assert regs[SP] == 0xBFFE
        assert [regs[index] for index in (A, F, H, L, D, E, B, C)] == [
            saved_a, 0x37, 0x13, 0x57, 0x24, 0x68, 0x36, 0x0E]
        expected = before.copy()
        expected[0xBFFC:0xC000] = [0x0F, 0x29, 0xD3, 0x01]
        assert memory == expected
        # Расчёт M1 учитывает префикс ED у LD DE,(nn), число команд
        # само по себе не равно числу выборок, увеличивающих R.
        m1 = sum(2 if code[pc].bytes[0] in (0xDD, 0xFD, 0xED, 0xCB) else 1
                 for pc in path)
        assert regs[R] == (refresh & 0x80) | ((refresh + m1) & 0x7F)
        paths.add(tuple(path))
    assert len(paths) == 1
    path = next(iter(paths))
    handler = list(decoder(memory).disassemble(0x290F, 0x2926, 'h'))
    assert tuple(row.operation for row in handler) == (
        'OR A', 'LD (#5CD6),A', 'LD (#5CD9),HL', 'LD (#5CDB),DE',
        'CALL #1CB3', 'CALL #18A4', 'CALL #18AB', 'JP #1921')
    return dict(method='original_ROM_prepared_dispatch_core',
        public_entry=0x3D13, public_JR_target=0x3CFD, common_setup_entry=0x283C,
        command_table=table, terminator_address=cursor,
        command=0x0E, prepared_core_entry=0x2866, first_handler=0x290F,
        expected_handler_return=0x01D3, cases=512, saved_A_values=[0xA5, 0xFF],
        all_initial_R_and_preserved_bit7_checked=True,
        restored_AF_HL_DE_BC_stack_and_full_memory_checked=True,
        executed_PC_path=list(path), M1=m1,
        first_handler_instructions=[dict(PC=row.address, operation=row.operation,
            hex=bytes(row.bytes).hex()) for row in handler],
        common_setup_children_and_file_handler_executed=False,
        later_reachability_of_restore_routine_excluded=False,
        irq_executed=False, assembly_executed=False, native_execution=False)


def flight_interrupt_controls(flow, entries, disk):
    """Явные управления IFF полётных модулей и переход от временного SP узла."""
    regions = {'Action', 'ActionBoot', 'Controls', 'ThreeD', 'Voxel'}
    controls, checked, code = [], 0, {}
    for region in flow:
        if region['name'] not in regions:
            continue
        for row in region['instructions']:
            raw = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start+len(raw)] == raw
            checked += 1
            if region['name'] == 'Action':
                code[row['address']] = row
            if row['operation'] in ('DI', 'EI', 'RETN', 'RETI'):
                controls.append(dict(region=region['name'], PC=row['address'],
                    operation=row['operation'], slot=row['slot'], hex=row['hex']))
    assert checked == 25702
    assert [(row['region'], row['PC']) for row in controls if row['operation'] == 'EI'] == [('Action', 0x607A)]
    assert not [row for row in controls if row['operation'] in ('RETN', 'RETI')]
    assert code[0xA82D]['operation'] == 'DI'
    assert [code[pc]['operation'] for pc in (0x607A, 0x607B, 0x607C)] == ['EI', 'HALT', 'DI']
    # Проверка полного продолжения подтверждает замену SP до обращения
    # к данным следующей записи, отдельного CALL или PUSH между ними нет.
    continuation = [code[pc] for pc in (0xE0E2, 0xE0E3, 0xE0E4)]
    assert [row['operation'] for row in continuation] == ['EXX', 'ADD HL,BC', 'LD SP,HL']
    assert all(len(bytes.fromhex(row['hex'])) == 1 for row in continuation)
    return dict(regions=sorted(regions), original_instructions_checked=checked,
        explicit_interrupt_controls=controls, StartFlight_DI=0xA82D,
        only_registered_flight_EI=0x607A, noise_HALT=0x607B, noise_DI=0x607C,
        registered_RETN_RETI=[], node_continuation=continuation,
        node_plus_3_SP_replaced_without_stack_access=True,
        continuation_changes_IFF=False,
        zero_IFF_invariant_requires_no_external_code_or_modified_or_generated_opcodes=True,
        all_runtime_code_or_ROM_call_effects_exhausted=False,
        hardware_IRQ_frame_role_of_node_unknown_bytes_proved=False,
        CPU_execution=False, native_execution=False)


def main():
    reports = ROOT / 'Tools/Disasm/Reports'
    flow = json.loads((reports / 'ControlFlow.json').read_bytes())
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {entry['slot']: entry for entry in manifest['entries']}
    writers, checked = [], 0
    # Сверка каждого зарегистрированного опкода с оригинальным физическим образом.
    for region in flow:
        for row in region['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            if row['operation'] == 'LD R,A':
                writers.append(dict(region=region['name'], address=row['address'],
                                    slot=row['slot'], file_offset=row['offset']))
            checked += 1
    assert not writers and checked == 50959
    roms = []
    # Поиск во всех байтах выбранных ROM, совпадение в общем случае ещё не является точкой исполнения.
    for path in (Path(ROM48), *(Path(value) for value in ROM128),
                 ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'):
        data = path.read_bytes()
        sites = positions(data, bytes.fromhex('ED4F'))
        is_dos = path.name == 'trdos504t.rom'
        assert len(data) == 16384 and sites == ([0x2EBF] if is_dos else [])
        roms.append(dict(path=path.resolve().relative_to(ROOT).as_posix(),
                         sha256=sha256(data).hexdigest(), bytes=len(data),
                         raw_ED4F_offsets=sites))
        if is_dos:
            dos = data
    assert dos[0x2EBE:0x2EC4] == bytes.fromhex('F1ED4FF1ED47')
    memory = list(dos) + [0] * 49152
    cpu = Simulator(memory)
    cases = 0
    # Проверка восстановления R из явно подготовленного слова AF, полный вызов TR-DOS не подменяется этим входом.
    for value in range(256):
        memory[0xBFF0:0xBFF2] = [0x37, value]
        before = memory.copy()
        cpu.registers[:] = get_registers(dict(SP=0xBFF0, R=0x5A, AF=0xA569), None, False)
        cpu.run(start=0x2EBE, stop=0x2EC1)
        assert cpu.registers[PC] == 0x2EC1 and cpu.registers[SP] == 0xBFF2
        assert cpu.registers[:2] == [value, 0x37] and cpu.registers[R] == value
        assert memory == before
        cases += 1
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        registered_regions_checked=len(flow), original_instructions_checked=checked,
        registered_LD_R_A_writers=writers, selected_roms=roms,
        trdos_fragment=dict(start=0x2EBE, stop=0x2EC1,
            original_bytes_hex='F1ED4F', cases=cases, all_256_R_values_restored=True,
            stack_AF_word_explicitly_prepared=True, whole_dos_entry_executed=False,
            native_game_reaches_this_fragment_proved=False),
        trdos_restore_context=restore_context(dos),
        trdos_file_read_dispatch=file_read_dispatch(dos),
        flight_interrupt_controls=flight_interrupt_controls(flow,entries,disk),
        raw_disk_ED4F_offsets=positions(disk, bytes.fromhex('ED4F')),
        raw_disk_pair_is_not_instruction_proof=True,
        generated_modified_or_other_entry_code_excluded=False,
        native_refresh_bit7_reachability_proved=False,
        native_execution=False, assembly_executed=False)
    (reports / 'RefreshRegisterWritersInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{checked} original instructions, no registered LD R,A, 256 R restores, 512 C=0E dispatch cases passed')


if __name__ == '__main__':
    main()
