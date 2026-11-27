"""Клавиатурная граница BAR в непрерывном цикле копии загруженного ENGINE.

Документация: ../../../Docs/ArchiveEngineAnimation.md
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckBankStripArchiveConsumer import ArchivePorts, ExtendedMemory
from CheckArchiveEngineSource import ROOT, ARCHIVE, compare_source, decoder
from CheckMusic import Simulator, PC, SP
from skoolkit.simutils import IFF, T, IXh, IXl
from CheckArchiveResidualSpriteCode import check as boot_check


def check():
    result = {}

    def observe(snapshot, *, attack_index=16, control=False):
        raw = (ARCHIVE / '46_ENGINE.C.sectors.bin').read_bytes()
        instructions = []
        assert compare_source(raw, instructions_out=instructions) == (1325, 653)
        flat = bytearray(65536)
        flat[0x4000:0x5100] = raw
        disassembler = decoder(flat)
        code = set()
        for pc, _ in instructions:
            instruction, *_ = disassembler.disassemble(pc, pc + 1, 'h')
            code.update(range(pc, pc + len(instruction.bytes)))
        events, reads, frames, invalid_draws = [], [], [], []
        fields = {0x484A, 0x484C, 0x489D, 0x489F, 0x4A51, 0x4A52, 0x4A56}
        flag_fields = {0x485F, 0x48B2}

        class Memory(ExtendedMemory):
            running = False

            def canonical(self, address):
                if 0x4000 <= address < 0x8000:
                    return address
                if address >= 0xC000 and self.memory[3] is self.banks[5]:
                    return address - 0x8000
                return None

            def __getitem__(self, address):
                value = super().__getitem__(address)
                if self.running and isinstance(address, int) and self.cpu.registers[PC] in (0x47DE, 0x47E0):
                    fixed = self.canonical(address)
                    if fixed in fields | flag_fields:
                        reads.append(dict(PC=self.cpu.registers[PC], address=address, frame=len(frames) - 1,
                                          fixed_address=fixed, value=value))
                return value

            def __setitem__(self, address, value):
                # ROM остаётся доступным для чтения, записи растрового цикла в ROM не сохраняются.
                if address < 0x4000:
                    return
                if self.running and self.cpu.registers[PC] in (0x479E, 0x47E2):
                    fixed = self.canonical(address)
                    if fixed in code and value != super().__getitem__(address) and not events:
                        events.append(dict(writer_PC=self.cpu.registers[PC], address=address,
                                           fixed_address=fixed, old_value=super().__getitem__(address),
                                           new_value=value, frame=len(frames) - 1))
                super().__setitem__(address, value)

        class Ports(ArchivePorts):
            pressed = {}
            input_reads = 0

            def read_port(self, registers, port):
                self.input_reads += 1
                return 255 ^ self.pressed.get(port, 0)

        memory = Memory()
        for bank, data in zip(memory.banks, snapshot['banks']):
            bank[:] = data
        memory.roms = tuple(bytearray(image) for image in snapshot['roms'])
        memory.out7ffd(snapshot['page'])
        cpu = Simulator(memory)
        memory.cpu = cpu
        cpu.registers[:] = snapshot['registers']
        assert cpu.registers[PC] == 0x4030 and cpu.registers[SP] == 0x6000
        ports = Ports(memory)
        cpu.set_tracer(ports)
        steps = 0

        def step():
            nonlocal steps
            # Фиксация уже вычисленной исходным циклом геометрии перед первым входом рисователя.
            if (cpu.registers[PC] == 0x4753 and cpu.registers[IXh] * 256 + cpu.registers[IXl] == 0x4842
                    and memory[0x4851] >= memory[0x485A]):
                invalid_draws.append(dict(frame=len(frames) - 1, PC=0x4753,
                    request=memory[0x4847], loaded=memory[0x4848],
                    index=memory[0x4851], count=memory[0x485A],
                    frame_source=memory[0x4843] + 256 * memory[0x4844],
                    width=memory[0x4853], height=memory[0x4854], sprite_bank=memory[0x4859]))
            memory.running = True
            try:
                cpu.run()
            finally:
                memory.running = False
            steps += 1

        def until_frame():
            for _ in range(1000000):
                if cpu.registers[PC] == 0x4030 or events:
                    return
                step()
            raise AssertionError('Не достигнута граница кадрового цикла')

        triggered = False
        # Нажатие задаётся только ответом исходного порта, поля бойцов не подменяются.
        for frame in range(18):
            state = dict(frame=frame, request=memory[0x4847], loaded=memory[0x4848],
                         index=memory[0x4851], count=memory[0x485A], ticks=memory[0x4852])
            extra = not triggered and state['loaded'] == 3 and state['index'] == attack_index
            if extra:
                triggered = True
            offset = 0x3C if extra else (0x2D if memory[0x4842] else 0x1E)
            address = 0x4842 + offset
            port = memory[address] + 256 * memory[address + 1]
            ports.pressed = {port: memory[address + 2]}
            state.update(extra=extra, key_port=port, key_mask=memory[address + 2])
            frames.append(state)
            # IRQ принимается только на границе кадра и возвращается на сохранённый PC #4030.
            assert cpu.registers[IFF]
            cpu.registers[T] = (cpu.registers[T] // cpu.frame_duration + 1) * cpu.frame_duration
            assert cpu.accept_interrupt(cpu.registers, memory, 0x4048)
            until_frame()
            assert cpu.registers[PC] == 0x4030
            step()
            until_frame()
            if events:
                break
            assert cpu.registers[SP] == 0x6000

        if control:
            # Проверка той же загрузочной RAM без атаки либо с атакой до последнего индекса прыжка.
            assert len(frames) == 18 and not events and not reads and not invalid_draws
            assert cpu.registers[PC] == 0x4030 and cpu.registers[SP] == 0x6000
            assert triggered == (attack_index is not None)
            assert sum(row['extra'] for row in frames) == int(triggered)
            if triggered:
                attack = next(row for row in frames if row['extra'])
                assert attack['index'] == attack_index
                assert frames[attack['frame'] + 1]['loaded'] == 0x1C
            return dict(passed=True, attack_index=attack_index, frames=frames,
                        first_pixel_code_changes=events, observed_field_reads=reads,
                        invalid_geometry_at_draw_entry=invalid_draws,
                        stop_PC=cpu.registers[PC], stop_SP=cpu.registers[SP],
                        keyboard_IN_count=ports.input_reads, instruction_steps=steps)

        # Проверка достигнутой клавиатурной цепочки, а не одного лишь успешного завершения модели.
        assert len(frames) == 18 and triggered
        assert frames[0]['loaded'] == 0 and frames[1]['loaded'] == 3
        assert sum(row['extra'] for row in frames) == 1 and frames[-1]['extra']
        assert invalid_draws == [dict(frame=17, PC=0x4753, request=0x1C, loaded=0x1C,
            index=16, count=16, frame_source=0xFF, width=0, height=0, sprite_bank=0xFA)]
        assert len(events) == 1 and events[0]['writer_PC'] == 0x47E2
        assert (events[0]['fixed_address'], events[0]['old_value'], events[0]['new_value']) == (0x4000, 0x31, 0x55)
        assert fields <= {row['fixed_address'] for row in reads if row['frame'] == 17}
        assert [(row['PC'], row['fixed_address'], row['value']) for row in reads
                if row['fixed_address'] in flag_fields] == [(0x47DE, 0x485F, 0), (0x47E0, 0x48B2, 0)]
        assert cpu.registers[PC] == 0x47E3 and ports.input_reads == 342
        controls = [observe(snapshot, attack_index=None, control=True),
                    observe(snapshot, attack_index=15, control=True)]
        result.update(passed=True, source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
            initial_registers=list(snapshot['registers']),
            initial_bank_sha256=[sha256(bank).hexdigest() for bank in snapshot['banks']],
            frames=frames, instruction_steps=steps, extra_triggered=triggered,
            invalid_geometry_at_draw_entry=invalid_draws,
            first_pixel_code_changes=events, observed_field_reads=reads,
            all_seven_fields_read=fields <= {row['fixed_address'] for row in reads},
            both_ActionFlags_read=True, negative_controls=controls,
            stop_PC=cpu.registers[PC], stop_SP=cpu.registers[SP], keyboard_IN_count=ports.input_reads,
            final_fighter_record=bytes(memory[0x4842:0x4895]).hex(),
            continuous_main_loop_after_boot_checkpoint=True,
            fighter_fields_and_return_stack_not_assigned=True,
            original_archive_instructions_compared=1325, original_archive_data_bytes_compared=653,
            stopped_before_execution_of_corrupted_instruction=True,
            IRQ_scheduled_only_at_frame_boundaries=True,
            cycle_accurate_interrupt_schedule=False, restored_catalogue_fixture=True,
            native_execution=False, assembly_executed=False)

    producer = boot_check(engine_snapshot_observer=observe)
    assert result and producer['passed']
    assert result['initial_bank_sha256'] == producer['initial_engine_checkpoint']['bank_sha256']
    report = ROOT / 'Tools/Disasm/Reports/ArchiveResidualSpriteCodeVerification.json'
    result['boot_report_sha256'] = sha256(report.read_bytes()).hexdigest()
    result['boot_source_script_sha256'] = producer['source_script_sha256']
    result['original_disk_sha256'] = producer['original_disk_sha256']
    result['BASIC_ROM_sha256'] = producer['BASIC_ROM_sha256']
    result['DOS_ROM_sha256'] = producer['DOS_ROM_sha256']
    path = ROOT / 'Tools/Disasm/Reports/ArchiveContinuousKeyboardBoundaryVerification.json'
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(frames=len(result['frames']), extra=result['extra_triggered'],
        changes=result['first_pixel_code_changes'], all_seven=result['all_seven_fields_read']), ensure_ascii=False))
    return result


if __name__ == '__main__':
    check()
