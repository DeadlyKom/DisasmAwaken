"""Вылет исходной кнопкой 8 после ROM-загрузки, без прямого входа 7E5A.

Документация: ../../../Docs/StationExit.md#вылет-кнопкой-после-rom-загрузки
Документация: ../../../Docs/StationExit.md#действие-1-и-повторные-нажатия-кнопки-вылета
Документация: ../../../Docs/StationExit.md#callback-вылета-при-подготовленном-отсутствии-корабля
"""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from CheckAwakenBasicRun import BasicReadPorts
from CheckBootBankFileReads import check_intro_transition, watch_addresses
from CheckControlsLegacySectorRead import run_with_rom
from skoolkit.simutils import PC, SP, H, L, D, E, F, A, xA


ROOT = Path(__file__).resolve().parents[3]


def inspect_bootstrap_tails(cpu, basic_rom, dos_rom, set_rom, source):
    fixed_addresses = [0xA100+64*record+offset for record in range(26) for offset in range(0x27,0x40)]
    aliases = [address+0x4000 for address in fixed_addresses]
    original = bytes(source[address-0x6000] for address in fixed_addresses)
    assert original == bytes(650)
    checkpoints = []
    for stop in (0xA82D,0xA85E):
        entry = cpu.registers[PC]
        assert bytes(cpu.memory[address] for address in fixed_addresses) == original
        with watch_addresses(cpu,(*fixed_addresses,*aliases),2) as accesses:
            run_with_rom(cpu,basic_rom,dos_rom,set_rom,stop,step_limit=5000000)
        assert bytes(cpu.memory[address] for address in fixed_addresses) == original
        assert not accesses, accesses[:12]
        checkpoints.append(dict(entry=entry,stop=stop,SP=cpu.registers[SP],page=cpu.memory.o7ffd,
                                observed_accesses=len(accesses)))
    return dict(fixed_addresses=650, aliases=650, physical_bank=2, original_values_preserved=True,
                original_tail_sha256=sha256(original).hexdigest(), checkpoints=checkpoints,
                no_IRQ_delivered_in_observed_intervals=True, ordinary_flight_frames_executed=0)


def check(*, repeat_profile=False, missing_ship=False, watch_bootstrap_tail=False):
    assert not (repeat_profile and missing_ship)
    assert not watch_bootstrap_tail or not (repeat_profile or missing_ship)
    active = False
    steps = IRQs = 0
    frames, activations, callback_calls, activation_returns = [], [], [], []
    target = {}
    preparation = None
    pending_close = None
    callback_returns = []

    class CopiedExitReached(Exception):
        pass

    def word(memory, address):
        return memory[address] + 256 * memory[address + 1]

    def owner_key(memory, column, row):
        owner = memory[0x8600 + 32 * row + column]
        if owner == 0:
            return None
        assert 1 <= owner <= 128
        return word(memory, 0x8500 + 2 * (owner - 1))

    def probe(cpu):
        for opcode, original in enumerate(tuple(cpu.opcodes)):
            def execute(original=original):
                nonlocal steps, IRQs, pending_close
                memory, r = cpu.memory, cpu.registers
                pc = r[PC]
                if active:
                    steps += 1
                    assert steps < 2000000, hex(pc)
                    if pc == 0x9AEA:
                        IRQs += 1
                    if pc == 0x4200:
                        raise CopiedExitReached()
                    if memory.o7ffd & 7 == 0:
                        if pc == action_target:
                            assert bytes(memory[pc:pc + 3]) == bytes.fromhex('cd21cc')
                            activations.append(dict(frame=len(frames) + 1, HL=r[H] * 256 + r[L], DE=r[D] * 256 + r[E],
                                A=r[0], F=r[F], SP=r[SP], return_word=word(memory, r[SP])))
                        if pc == 0x7E59:
                            activation_returns.append(dict(PC=pc, A=r[0], F=r[F], Carry=bool(r[F] & 1),
                                installed_callback=word(memory, 0x9E8B), next_callback=word(memory, 0xCCA4)))
                        if pc == 0x9E8A and word(memory, 0x9E8B) == action_target:
                            assert pending_close is None
                            pending_close = dict(PC=pc, SP=r[SP], saved_HL=word(memory, r[SP]),
                                saved_DE=word(memory, r[SP] + 2), caller_return=word(memory, r[SP] + 4))
                            callback_calls.append(dict(pending_close))
                        if pending_close is not None and pc == pending_close['caller_return']:
                            assert r[SP] == pending_close['SP'] + 6
                            assert r[H] * 256 + r[L] == pending_close['saved_HL']
                            assert r[D] * 256 + r[E] == pending_close['saved_DE']
                            assert memory[0x9E78] == 0 and word(memory, 0x9E8B) == 0x9A58
                            callback_returns.append(dict(PC=pc, SP=r[SP], HL=r[H] * 256 + r[L],
                                DE=r[D] * 256 + r[E], restored_frame=True))
                            pending_close = None
                original()
            cpu.opcodes[opcode] = execute

    def mouse_phase(cpu, ports, basic_rom, dos_rom, set_rom, *, mark_context):
        nonlocal active, steps, preparation
        assert not mark_context
        memory = cpu.memory
        if missing_ship:
            saved_registers = list(cpu.registers)
            stack = cpu.registers[SP]
            saved_stack = bytes(memory[stack - 8:stack])
            calls = []

            def invoke(entry, accumulator=None, alternate=None):
                r = cpu.registers
                r[SP] = stack - 2
                memory[stack - 2], memory[stack - 1] = 255, 63
                if accumulator is not None:
                    r[A] = accumulator
                if alternate is not None:
                    r[xA] = alternate
                r[PC] = entry
                for _ in range(1000):
                    if r[PC] == 0x3FFF:
                        break
                    cpu.run()
                else:
                    raise AssertionError(('Подготовительный вызов не вернулся', hex(entry), hex(r[PC])))
                assert r[SP] == stack
                calls.append(dict(entry=entry, A=r[A], F=r[F], page=memory.o7ffd))

            original_ship = memory[0x9849]
            invoke(0x639F, accumulator=0x16)
            assert bytes(memory[0xC199:0xC19C]) == bytes.fromhex('cd1daa')
            invoke(0xC199, alternate=0)
            assert memory[0x9849] == 0xFF
            invoke(0x639F, accumulator=0x10)
            assert memory.o7ffd == memory[0x6306] == 0x10
            for index, value in enumerate(saved_stack):
                memory[stack - 8 + index] = value
            cpu.registers[:] = saved_registers
            preparation = dict(original_ShipIndex=original_ship, resulting_ShipIndex=memory[0x9849],
                setter_entry=0xC199, alternate_A_mode=0, original_calls=calls,
                standalone_setter_invocation=True, CPU_context_and_temporary_stack_restored_by_host=True,
                ship_field_written_by_original_setter=True, full_sale_UI_executed=False)

        class MousePorts(BasicReadPorts):
            x, y, buttons = 16, 176, 255
            release_after_samples = None

            def read_port(self, registers, port, offset=0):
                if registers[PC] >= 0x4000:
                    if port == 0xFADF:
                        if self.release_after_samples == 0:
                            self.buttons = 255
                        elif self.release_after_samples is not None:
                            self.release_after_samples -= 1
                        self.button_samples.append(self.buttons)
                        return self.buttons
                    if port == 0xFBDF:
                        return self.x
                    if port == 0xFFDF:
                        return self.y
                return super().read_port(registers, port, offset)

        mouse = MousePorts(memory)
        for name, value in vars(ports).items():
            if name != 'memory':
                setattr(mouse, name, deepcopy(value))
        cpu.set_tracer(mouse)
        cells = [(c, r) for r in range(24) for c in range(32) if owner_key(memory, c, r) == 8]
        assert cells
        column, row = cells[len(cells) // 2]
        mouse.x, mouse.y = (8 * column + 4) // 2, (-(8 * row + 4) // 2) & 255
        target.update(cell=[column, row], ports=[mouse.x, mouse.y], pixels=[8 * column + 4, 8 * row + 4])
        active = True
        reached = False
        sequence = [('button', buttons, None) for buttons in (255, 253, 255, 255, 255, 255)]
        if repeat_profile:
            sequence = [('background', 255, None), ('background', 253, None), ('background', 255, None),
                ('button', 254, 8), ('button', 254, 8), ('button', 254, 8), ('button', 254, 8),
                ('button', 255, None),
                ('button', 255, None), ('button', 255, None)]
        background = None
        for location, buttons, release_after in sequence:
            if location == 'background':
                if background is None:
                    cells = [(c, r) for r in range(3, 24) for c in range(32) if owner_key(memory, c, r) is None]
                    assert cells
                    background = cells[len(cells) // 2]
                c, r = background
                mouse.x, mouse.y = (8 * c + 4) // 2, (-(8 * r + 4) // 2) & 255
            else:
                if repeat_profile:
                    cells = [(c, r) for r in range(24) for c in range(32) if owner_key(memory, c, r) == 8]
                    assert cells
                    c, r = cells[len(cells) // 2]
                    target.update(cell=[c, r], ports=[(8 * c + 4) // 2, (-(8 * r + 4) // 2) & 255],
                        pixels=[8 * c + 4, 8 * r + 4])
                mouse.x, mouse.y = target['ports']
            mouse.buttons, steps = buttons, 0
            mouse.release_after_samples, mouse.button_samples = release_after, []
            try:
                cpu.run(0x9A81, 0x9A81, interrupts=True)
            except CopiedExitReached:
                reached = True
            frames.append(dict(buttons=buttons, PC=cpu.registers[PC], SP=cpu.registers[SP],
                page=memory.o7ffd, instructions=steps, pointer=list(memory[0x6307:0x6309]),
                location=location, actual_button_samples=mouse.button_samples,
                requested_mouse_ports=[mouse.x, mouse.y],
                Item08_geometry=(list(memory[0xF17D:0xF181]) if memory.o7ffd & 7 == 0 else None),
                Active=memory[0x9E78], active_key=word(memory, 0x9E7E),
                callback=word(memory, 0x9E8B), EventCode=memory[0x9839]))
            if reached:
                break
            assert (cpu.registers[PC], cpu.registers[SP], memory.o7ffd) == (0x9A81, 0x5FFF, 0x10)
            if location == 'button':
                assert list(memory[0x6307:0x6309]) == target['pixels']
        active = False
        if (repeat_profile or missing_ship) and not reached:
            return dict(PC=cpu.registers[PC], SP=cpu.registers[SP], page=memory.o7ffd,
                copied_exit_reached=False, ACTION_loaded=False)
        assert reached, ('Кнопка не достигла загрузчика', frames, activations, callback_calls)
        context = bytes(memory[0x4000:0x4200])
        start_reads = len(mouse.attempts)
        run_with_rom(cpu, basic_rom, dos_rom, set_rom, 0x6000, step_limit=5000000)
        action = next(entry for entry in manifest['entries'] if entry['slot'] == 17)
        source = disk[action['offset']:action['offset'] + action['length']]
        expected = bytearray(source)
        expected[0x9BBD - 0x6000:0x9DBD - 0x6000] = context
        assert bytes(memory[0x6000:0x10000]) == bytes(expected)
        assert bytes(memory[0x9BBD:0x9DBD]) == context
        assert cpu.registers[PC] == 0x6000 and cpu.registers[SP] == 0x6000
        reads = [(track, sector) for track, sector in mouse.attempts[start_reads:] if track]
        first = action['offset'] // 256
        expected_reads = [(index // 16, index % 16 + 1) for index in range(first, first + action['sector_count'] + 1)]
        assert reads == expected_reads
        next_sector = expected_reads[-1]
        extra_destinations = [address for sector, address in mouse.read_destinations[start_reads:]
                              if sector == next_sector]
        assert extra_destinations == [0x5D25]
        departure = dict(PC=cpu.registers[PC], SP=cpu.registers[SP], page=memory.o7ffd,
            context_sha256=sha256(context).hexdigest(), action_sectors=reads,
            extra_next_file_sector_destination=extra_destinations,
            copied_exit_reached=True, ACTION_loaded=True,
            full_ACTION_and_context_compared=True)
        if watch_bootstrap_tail:
            departure['bootstrap_tail_observation'] = inspect_bootstrap_tails(cpu,basic_rom,dos_rom,set_rom,source)
        return departure

    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    station = next(entry for entry in manifest['entries'] if entry['slot'] == 4)
    pointer_offset = station['offset'] + 0x90FD + 16 * 8 + 6
    event_handler = int.from_bytes(disk[pointer_offset:pointer_offset + 2], 'little')
    action_target = event_handler + 3
    draw_handler = int.from_bytes(disk[pointer_offset + 6:pointer_offset + 8], 'little')
    assert event_handler == 0x7E53 and action_target == 0x7E56
    paths = ['Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom',
             'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom']
    roms = [(ROOT / path).read_bytes() for path in paths]
    assert [sha256(raw).hexdigest() for raw in roms] == [
        '8d93c3342321e9d1e51d60afcd7d15f6a7afd978c231b43435a7c0757c60b9a3',
        'e21d37271d087eab5ef8f88d8f3a58c8c19da1fa857b9790eaa974b231db9e13']
    underlying = check_intro_transition(*roms, 0, mark_context=False,
        cpu_probe=probe, flight_check=mouse_phase)
    if not repeat_profile and not missing_ship:
        assert activations and all(row['DE'] == 8 and row['HL'] == action_target for row in activations), activations
        assert activation_returns and all(not row['Carry'] and row['installed_callback'] == action_target
            for row in activation_returns)
        assert len(activations) == 1 and not callback_calls
        assert len(frames) == 2 and frames[-1]['buttons'] == 253
    elif repeat_profile:
        assert len(frames) == 10 and len(activations) == len(activation_returns) == 2
        assert all(row['A'] == 0 and row['DE'] == 8 and row['HL'] == action_target for row in activations)
        assert all(row['Carry'] and row['installed_callback'] == 0x9A58 for row in activation_returns)
        assert not callback_calls and not underlying['flight_transition']['ACTION_loaded']
        assert all(row['Active'] == 0 and row['EventCode'] == 0 for row in frames)
        assert [row['frame'] for row in activations] == [4, 6]
        assert frames[3]['Item08_geometry'] == [6, 4, 20, 10]
        assert frames[5]['Item08_geometry'] == [1, 21, 4, 2]
    else:
        assert preparation['resulting_ShipIndex'] == 0xFF
        assert len(frames) == 6 and len(activations) == len(activation_returns) == 2
        assert [(row['frame'], row['A'], row['HL'], row['DE']) for row in activations] == [
            (2, 1, action_target, 8), (3, 0, draw_handler, 8)]
        assert activations[1]['F'] == 0x44 and activations[1]['return_word'] == 0x9E8D
        assert not activation_returns[0]['Carry'] and activation_returns[1]['Carry']
        assert activation_returns[1]['next_callback'] == draw_handler
        assert frames[1]['Active'] == 255 and frames[1]['callback'] == action_target
        assert frames[2]['Active'] == 0 and frames[2]['callback'] == 0x9A58
        assert frames[2]['Item08_geometry'] == [6, 4, 20, 10]
        assert len(callback_calls) == len(callback_returns) == 1 and pending_close is None
        assert not underlying['flight_transition']['ACTION_loaded']
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], target=target, UI_frames=frames,
        repeat_input_profile=repeat_profile,
        missing_ship_profile=missing_ship, preparation=preparation,
        event_handler=event_handler, dispatcher_action_target=action_target,
        original_DrawHandler=draw_handler,
        activation_entries=activations, activation_returns=activation_returns,
        CloseActiveItem_callback_calls=callback_calls,
        CloseActiveItem_callback_returns=callback_returns,
        original_station_ISR_entries=IRQs, departure=underlying['flight_transition'],
        underlying_result_sha256=sha256(json.dumps(underlying, sort_keys=True).encode()).hexdigest(),
        dependency_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
            for name in ('CheckBootBankFileReads.py', 'CheckControlsLegacySectorRead.py')},
        ROM_sha256={path: sha256(raw).hexdigest() for path, raw in zip(paths, roms)},
        UI_RAM_registers_callback_and_stack_not_assigned=True,
        trdos_calls_substituted=False, all_mouse_paths_or_IRQ_schedules_proved=False,
        ACTION_bootstrap_or_flight_frames_executed=watch_bootstrap_tail,
        assembly_executed=False, native_execution=False)
    report_name = ('DepartureMissingShipVerification.json' if missing_ship else
                   'DepartureRepeatMouseOriginVerification.json' if repeat_profile
                   else 'DepartureBootstrapRecordTailsVerification.json' if watch_bootstrap_tail
                   else 'DepartureMouseOriginVerification.json')
    (ROOT / 'Tools/Disasm/Reports' / report_name).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Профиль повтора:', repeat_profile, 'ACTION загружен:', underlying['flight_transition']['ACTION_loaded'],
          'активаций:', len(activations),
          'вызовов callback закрытия:', len(callback_calls), 'ISR:', IRQs)
    return result


if __name__ == '__main__':
    check()
