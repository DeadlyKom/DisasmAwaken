"""Парное исполнение продажи с изменением только бита 3 исходных Flags.

Документация: ../../../Docs/ItemToggle.md#бит-3-в-парном-исполнении-продажи
"""
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path

import CheckShipSaleMouseOrigin as sale
from skoolkit.simutils import PC, SP, A, F, T


ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'
FLAGS = tuple(0x3101 + 16 * index for index in range(46))
CACHE = 0x0A20
SAVED_AF = (0x1C3D, 0x1C3E)


def compare(left, right):
    # На каждой границе сравниваются все регистры и физические банки.
    assert left['registers'] == right['registers'], 'Различаются регистры CPU'
    assert left['page'] == right['page'], 'Различается порт страниц'
    differences = []
    unexpected = []
    for bank, (before, after) in enumerate(zip(left['banks'], right['banks'])):
        for offset, (a, b) in enumerate(zip(before, after)):
            if a == b:
                continue
            difference = dict(bank=bank, offset=offset, baseline=a, bit3_set=b)
            differences.append(difference)
            flag_copy = bank == 0 and (offset in FLAGS or offset == CACHE) and a ^ b == 8
            # Остаток AF допускается только после наблюдённого PUSH и точного POP.
            restored_AF_residue = (bank == 2 and offset in SAVED_AF
                                   and left['last_restored_AF'] is not None
                                   and right['last_restored_AF'] is not None)
            if not (flag_copy or restored_AF_residue):
                unexpected.append(difference)
    assert all(left['banks'][0][offset] ^ right['banks'][0][offset] == 8 for offset in FLAGS)
    assert left['banks'][5][:0x1B00] == right['banks'][5][:0x1B00]
    return dict(PC=left['registers'][PC], page=left['page'],
                instruction_counts=[left['instruction_count'], right['instruction_count']],
                instruction_path_prefix_equal=(left['instruction_count'] == right['instruction_count']
                    and left['instruction_path_sha256'] == right['instruction_path_sha256']),
                registers_sha256=sha256(json.dumps(left['registers']).encode()).hexdigest(),
                screen_sha256=sha256(left['banks'][5][:0x1B00]).hexdigest(),
                baseline_bank_sha256=[sha256(bank).hexdigest() for bank in left['banks']],
                bit3_set_bank_sha256=[sha256(bank).hexdigest() for bank in right['banks']],
                baseline_last_restored_AF=left['last_restored_AF'],
                bit3_set_last_restored_AF=right['last_restored_AF'],
                actual_differences=differences, unexpected_differences=unexpected)


def check():
    opening = sale.opening
    original_loader = opening.check_intro_transition
    retained = {name: (REPORTS / name).read_bytes() for name in (
        'ShipSaleMouseOriginVerification.json', 'ShipCallbackFirstPressChordVerification.json')}
    variants = []
    try:
        for mask in (0, 8):
            snapshots = []
            watched_writes = []
            AF_saves = []
            pending_AF = None
            last_restored_AF = None
            initial_flags = []
            active = False
            instruction_trace = bytearray()
            AF_trace = bytearray()
            path_hash = sha256()
            io_events = []
            expected_io_instructions = 0

            def capture(cpu):
                assert pending_AF is None, 'Граница кадра внутри сохранения AF обработчиком IRQ'
                if last_restored_AF is not None:
                    assert (cpu.memory.banks[2][0x1C3D] +
                            256 * cpu.memory.banks[2][0x1C3E]) == last_restored_AF
                snapshots.append(dict(registers=list(cpu.registers), page=cpu.memory.o7ffd,
                                      instruction_count=len(instruction_trace) // 3,
                                      instruction_path_sha256=path_hash.hexdigest(),
                                      last_restored_AF=last_restored_AF,
                                      banks=tuple(bytes(bank) for bank in cpu.memory.banks)))

            def loader(*args, **kwargs):
                original_probe = kwargs['cpu_probe']
                original_phase = kwargs['flight_check']

                def probe(cpu):
                    original_probe(cpu)
                    old_set_tracer = cpu.set_tracer

                    def attach_port_observers():
                        for name in ('in_a_n_tracer', 'in_r_c_tracer', 'ini_tracer'):
                            original = getattr(cpu, name)
                            if original is None:
                                continue

                            def read(registers, port, original=original):
                                pc, time = registers[PC], registers[T]
                                value = original(registers, port)
                                if active:
                                    io_events.append(('in', pc, time, port, value, None))
                                return value

                            setattr(cpu, name, read)
                        original = cpu.out_tracer
                        if original is not None:
                            def write(registers, port, value, offset, original=original):
                                pc, time = registers[PC], registers[T]
                                result = original(registers, port, value, offset)
                                if active:
                                    io_events.append(('out', pc, time, port, value, offset))
                                return result

                            cpu.out_tracer = write

                    def set_tracer(*args, **kwargs):
                        result = old_set_tracer(*args, **kwargs)
                        attach_port_observers()
                        return result

                    # Смена устройства родительским сценарием сохраняется, добавляются только наблюдатели.
                    cpu.set_tracer = set_tracer
                    attach_port_observers()
                    for opcode, original in enumerate(tuple(cpu.opcodes)):
                        def execute(original=original):
                            nonlocal pending_AF, last_restored_AF, expected_io_instructions
                            # Наблюдатель ничего не меняет в состоянии исполняемой машины.
                            if active and cpu.registers[PC] == 0x9A81 and cpu.memory.o7ffd & 7 == 0:
                                capture(cpu)
                            pc, sp = cpu.registers[PC], cpu.registers[SP]
                            io_before = len(io_events)
                            expects_io = False
                            if active:
                                token = bytes((cpu.memory.o7ffd, pc & 255, pc >> 8))
                                instruction_trace.extend(token)
                                AF_trace.extend((cpu.registers[A], cpu.registers[F]))
                                path_hash.update(token)
                                opcode = cpu.memory[pc]
                                second = cpu.memory[(pc + 1) & 65535] if opcode == 0xED else None
                                expects_io = opcode in (0xDB, 0xD3) or opcode == 0xED and (
                                    second & 0xC6 == 0x40 or second in (0xA2, 0xA3, 0xAA, 0xAB, 0xB2, 0xB3, 0xBA, 0xBB))
                            before = bytes(cpu.memory.banks[2][0x1C3D:0x1C3F])
                            if active and pc == 0x9AF6:
                                # Исходный PUSH AF создаёт слово SavedAF собственного стека IRQ.
                                assert sp == 0x9C3F and cpu.memory[pc] == 0xF5
                                assert pending_AF is None
                                pending_AF = 256 * cpu.registers[A] + cpu.registers[F]
                            if active and pc == 0x9C07:
                                # Исходный POP AF должен вернуть именно сохранённую пару.
                                assert sp == 0x9C3D and cpu.memory[pc] == 0xF1
                                assert pending_AF == int.from_bytes(before, 'little')
                            original()
                            if active:
                                # Каждая исполненная стандартная I/O-команда обязана пройти наблюдаемый callback.
                                assert len(io_events) - io_before == int(expects_io), (pc, expects_io)
                                expected_io_instructions += int(expects_io)
                            after = bytes(cpu.memory.banks[2][0x1C3D:0x1C3F])
                            if active and before != after:
                                assert pc == 0x9AF6
                                watched_writes.append(dict(PC=pc, SP=sp,
                                                           before=before.hex(), after=after.hex(),
                                                           boundary_index=len(snapshots)))
                            if active and pc == 0x9AF6:
                                assert int.from_bytes(after, 'little') == pending_AF
                            if active and pc == 0x9C07:
                                assert 256 * cpu.registers[A] + cpu.registers[F] == pending_AF
                                last_restored_AF = pending_AF
                                AF_saves.append(dict(boundary_index=len(snapshots),
                                                     saved_and_restored_AF=pending_AF))
                                pending_AF = None
                        cpu.opcodes[opcode] = execute

                def phase(cpu, *phase_args, **phase_kwargs):
                    nonlocal active
                    assert cpu.memory.o7ffd & 7 == 0
                    # Варьируется только бит 3 полей уже загруженной исходной таблицы.
                    for offset in FLAGS:
                        address = 0xC000 + offset
                        value = cpu.memory[address]
                        assert value & 8 == 0
                        initial_flags.append(value)
                        cpu.memory[address] = value | mask
                    active = True
                    result = original_phase(cpu, *phase_args, **phase_kwargs)
                    capture(cpu)
                    active = False
                    return result

                kwargs.update(cpu_probe=probe, flight_check=phase)
                return original_loader(*args, **kwargs)

            opening.check_intro_transition = loader
            with redirect_stdout(io.StringIO()):
                result = sale.check()
            variants.append(dict(mask=mask, snapshots=snapshots, initial_flags=initial_flags,
                                 instruction_trace=instruction_trace, AF_trace=AF_trace,
                                 io_events=io_events,
                                 expected_io_instructions=expected_io_instructions,
                                 watched_writes=watched_writes,
                                 AF_saves=AF_saves,
                                 transaction=result['transaction'], frames=result['frames'],
                                 original_disk_sha256=result['original_disk_sha256']))
    finally:
        opening.check_intro_transition = original_loader
        # Результаты исходного сценария не подменяются результатами изменённой RAM.
        for name, data in retained.items():
            (REPORTS / name).write_bytes(data)

    baseline, changed = variants
    assert baseline['initial_flags'] == changed['initial_flags']
    assert baseline['transaction'] == changed['transaction']
    assert baseline['frames'] == changed['frames']
    assert baseline['original_disk_sha256'] == changed['original_disk_sha256']
    assert len(baseline['snapshots']) == len(changed['snapshots']) > 1
    boundaries = [compare(left, right) for left, right in zip(
        baseline['snapshots'], changed['snapshots'])]
    # Сравнение полных последовательностей в RAM, не только их контрольных сумм.
    left, right = baseline['instruction_trace'], changed['instruction_trace']
    paths_equal = left == right
    first_difference = None
    if not paths_equal:
        common = min(len(left), len(right)) // 3
        index = next((i for i in range(common) if left[3*i:3*i+3] != right[3*i:3*i+3]), common)

        def position(variant, number):
            token = variant['instruction_trace'][3*number:3*number+3]
            af = variant['AF_trace'][2*number:2*number+2]
            return (dict(page=token[0], PC=token[1] + 256*token[2], A=af[0], F=af[1])
                    if len(token) == 3 else None)

        first_difference = dict(instruction_index=index, baseline=position(baseline, index),
            bit3_set=position(changed, index),
            preceding_positions=[dict(index=i, baseline=position(baseline, i), bit3_set=position(changed, i))
                                 for i in range(max(0, index-3), index)])
    # Сравнение портов включает значения и время, совпадения PC для этого недостаточно.
    left_io, right_io = baseline['io_events'], changed['io_events']
    assert all(variant['expected_io_instructions'] == len(variant['io_events']) > 0 for variant in variants)
    assert all({event[0] for event in variant['io_events']} == {'in', 'out'} for variant in variants)
    io_equal = left_io == right_io
    io_difference = None
    if not io_equal:
        common = min(len(left_io), len(right_io))
        index = next((i for i in range(common) if left_io[i] != right_io[i]), common)
        io_difference = dict(index=index, baseline=left_io[index] if index < len(left_io) else None,
                             bit3_set=right_io[index] if index < len(right_io) else None)
    for name, data in retained.items():
        assert (REPORTS / name).read_bytes() == data
    report = dict(passed=not any(row['unexpected_differences'] for row in boundaries) and paths_equal and io_equal,
                  producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  dependency_sha256={Path(module.__file__).name:
                      sha256(Path(module.__file__).read_bytes()).hexdigest()
                      for module in (sale, opening)},
                  original_disk_sha256=baseline['original_disk_sha256'],
                  varied_RAM_flag_addresses=[0xC000 + offset for offset in FLAGS],
                  original_flag_values=baseline['initial_flags'],
                  cached_flag_address=0xCA20, permitted_difference_mask=8,
                  compared_boundaries=len(boundaries), boundaries=boundaries,
                  instruction_path_comparison=dict(exact_full_trace_comparison=True, equal=paths_equal,
                      instruction_counts=[len(left)//3, len(right)//3],
                      trace_sha256=[sha256(left).hexdigest(), sha256(right).hexdigest()],
                      first_difference=first_difference,
                      token_format='one full 7FFD byte and little-endian PC per CPU opcode dispatch',
                      scope='from deliberate Flags update to final original scenario boundary',
                      intermediate_register_equality_not_implied=True, full_traces_not_saved_to_disk=True),
                  IO_comparison=dict(exact_event_comparison=True, equal=io_equal,
                      event_counts=[len(left_io), len(right_io)],
                      represented_CPU_io_instructions=[variant['expected_io_instructions'] for variant in variants],
                      one_callback_per_standard_IO_instruction_checked=True,
                      events_sha256=[sha256(json.dumps(events, separators=(',', ':')).encode()).hexdigest()
                                     for events in (left_io, right_io)], first_difference=io_difference,
                      event_fields=['direction', 'PC', 'CPU_time_at_callback', 'port', 'value', 'output_offset'],
                      all_original_device_callbacks_forwarded=True, full_events_not_saved_to_disk=True),
                  watched_physical_address=dict(bank=2, offset=0x1C3D, CPU_address=0x9C3D),
                  baseline_watched_writes=baseline['watched_writes'],
                  bit3_set_watched_writes=changed['watched_writes'],
                  baseline_IRQ_AF_saves=baseline['AF_saves'],
                  bit3_set_IRQ_AF_saves=changed['AF_saves'],
                  IRQ_saved_AF_residue_separately_accounted=True,
                  transaction=baseline['transaction'], sale_frames=baseline['frames'],
                  full_registers_equal_at_every_boundary=True,
                  all_eight_banks_compared_at_every_boundary=True,
                  screens_equal_at_every_boundary=True,
                  original_scenario_reports_restored=True,
                  deliberate_RAM_data_variation=True, trdos_calls_substituted=False,
                  all_inputs_or_intermediate_instruction_states_proved=False,
                  global_bit3_unused_proved=False,
                  assembly_executed=False, native_execution=False)
    (REPORTS / 'InterfaceBit3ShipSaleVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Бит 3 Flags, продажа: границ', len(boundaries),
          'кадров продажи', len(baseline['frames']), 'регистры и экран совпадают',
          'необъяснённых различий', sum(len(row['unexpected_differences']) for row in boundaries))
    print('Пути инструкций совпадают:', paths_equal, 'инструкций:', len(left)//3, len(right)//3)
    print('Порты, значения и время совпадают:', io_equal, 'событий:', len(left_io), len(right_io))
    return report


if __name__ == '__main__':
    check()
