"""ISR с D3D в банке 4, первый музыкальный тик и последовательный цикл позиций.

Документация: ../../../Docs/StationInterrupt.md#модель-isr-с-исходным-d3d-в-банке-4
Документация: ../../../Docs/StationInterrupt.md#последовательный-музыкальный-цикл-с-банком-4
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from CheckStationInterrupt import InterruptPorts, Simulator, get_registers, ROOT
from CheckRowHighlight import make_context
from CheckScreenUpdate import put
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simutils import PC, SP, IFF, I


class ObservedBank(SliceableMemory):
    recording = False

    def __getitem__(self, address):
        if isinstance(address, slice):
            return [self[index] for index in range(*address.indices(65536))]
        value = super().__getitem__(address)
        if self.recording and self.o7ffd & 7 == 4 and 0xC000 <= address < 0x10000:
            self.reads.append((self.cpu.registers[PC], address, value))
        return value

    def __setitem__(self, address, value):
        if isinstance(address, slice):
            addresses, values = list(range(*address.indices(65536))), list(value)
            assert len(addresses) == len(values)
            for index, byte in zip(addresses, values):
                self[index] = byte
            return
        if self.recording and self.o7ffd & 7 == 4 and 0xC000 <= address < 0x10000:
            self.writes.append((self.cpu.registers[PC], address, value))
        super().__setitem__(address, value)


class BankedPorts(InterruptPorts):
    def write_port(self, registers, port, value, offset=0):
        if port == 0x7FFD:
            self.outputs.append((port, value))
            self.memory.out7ffd(value)
        elif port & 0xC002 == 0xC000:
            self.outputs.append((port, value))
            self.selected = value & 15
        elif port & 0xC002 == 0x8000:
            self.outputs.append((port, value))
            self.ay[self.selected] = value
        else:
            super().write_port(registers, port, value, offset)


def check(*, sequence=False):
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    station, _, banks = make_context()
    assert bytes(station) == disk[entries[4]['offset']:entries[4]['offset'] + len(station)]
    d3d = disk[entries[6]['offset']:entries[6]['offset'] + entries[6]['allocated_length']]
    assert len(d3d) <= 0x4000
    banks[4][:len(d3d)] = list(d3d)
    logical = (ROOT / 'Tools/Disasm/Extracted/Active/06_D3D.C.bin').read_bytes()
    assert logical == d3d[:int.from_bytes(disk[6 * 16 + 11:6 * 16 + 13], 'little')]
    flow_data = (ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    station_code = [row for group in json.loads(flow_data) if group['name'] == 'Station'
                    for row in group['instructions'] if 0x6000 <= row['address'] < 0x8000]
    probes = [next(row for row in station_code if row['operation'] == operation)
              for operation in ('LD A,(HL)', 'LD (HL),A')]
    probe = ObservedBank(banks=[bank.copy() for bank in banks], out7ffd=0x14)
    cpu = Simulator(probe)
    probe.cpu, probe.reads, probe.writes = cpu, [], []
    for row in probes:
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert raw == disk[offset:offset + len(raw)] == bytes(probe[row['address']:row['address'] + len(raw)])
    original_bank = bytes(probe.banks[4])
    # Проверка каждого адреса банка исходными одиночными командами, запись сохраняет прежнее значение.
    for address in range(0xC000, 0x10000):
        cpu.registers[:] = get_registers({'PC': probes[0]['address'], 'HL': address}, None, False)
        probe.recording = True
        cpu.run()
        cpu.registers[PC] = probes[1]['address']
        cpu.run()
        probe.recording = False
    assert len(probe.reads) == len(probe.writes) == 0x4000
    assert [row[1] for row in probe.reads] == [row[1] for row in probe.writes] == list(range(0xC000, 0x10000))
    assert bytes(probe.banks[4]) == original_bank
    bindings = [tuple(station[address - 0x6000:address - 0x6000 + 2])
                for address in range(0x99B6, 0x99C2, 2)]
    profiles = []
    music_sequence = None
    for mode in (0, 0x81):
        memory = ObservedBank(banks=[bank.copy() for bank in banks], out7ffd=0x14)
        memory.reads, memory.writes = [], []
        cpu = Simulator(memory)
        memory.cpu = cpu
        ports = BankedPorts(bindings, 0, 0xA5)
        ports.memory = memory
        cpu.set_tracer(ports)
        initialization_steps = 0
        if mode == 0x81:
            # Подготовка исходного MUZ1 и исполнение настоящего Initialize, без замены PlayFrame.
            music = disk[entries[10]['offset']:entries[10]['offset'] + entries[10]['allocated_length']]
            memory.banks[3][0x1B00:0x1B00 + len(music)] = list(music)
            memory.out7ffd(0x13)
            put(memory, 0xBFFE, [255, 63])
            cpu.registers[:] = get_registers({'PC': 0xDB00, 'SP': 0xBFFE, 'IY': 0x5C3A}, None, False)
            for initialization_steps in range(100000):
                if cpu.registers[PC] == 0x3FFF:
                    break
                cpu.run()
            else:
                raise AssertionError('Музыкальная инициализация не вернулась')
            assert cpu.registers[SP] == 0xC000
            memory.out7ffd(0x14)
        # Подготовка прежней проверенной геометрии указателя без владельца и аппаратного слова возврата.
        values = {0x6306: 0x14, 0x99B2: mode, 0x9B62: mode ^ 0x81, 0x9B72: 0x5A,
                  0x9B16: 0, 0x9B7E: 1, 0x66CD: 2, 0x66CF: 191, 0x66D1: 255,
                  0x6639: 0, 0x65A8: 0, 0x65CC: 0, 0x65D1: 5, 0x6548: 0xA5}
        for address, value in values.items():
            memory[address] = value
        put(memory, 0x65C7, [0, 0])
        put(memory, 0x6585, [0] * 7 + [43, 212])
        put(memory, 0x6307, [100, 100])
        put(memory, 0x8600, [0] * 768)
        put(memory, 0x4000, [0x96] * 6912)
        put(memory, 0x7FFE, [0, 0x50])
        initial = get_registers({'PC': 0x9AEA, 'SP': 0x7FFE, 'IY': 0x5C3A, 'IX': 0x2468,
                                 'HL': 0x1357, 'DE': 0x247A, 'BC': 0x36C9, 'AF': 0xA5CF,
                                 'I': 0x9A}, None, False)
        cpu.registers[:] = initial
        ports.outputs = []
        before = bytes(memory.banks[4])
        previous_position = memory.banks[3][0x1F98] + 256 * memory.banks[3][0x1F99]
        memory.recording = True
        ticks = 0
        for steps in range(20000):
            if cpu.registers[PC] == 0x5000:
                break
            if cpu.registers[PC] == 0xDB05:
                assert memory.o7ffd & 7 == 3
                ticks += 1
            cpu.run()
        else:
            raise AssertionError(('ISR не вернулся', mode))
        memory.recording = False
        assert cpu.registers[SP] == 0x8000 and cpu.registers[IFF] == 1 and memory.o7ffd == 0x14
        assert all(cpu.registers[index] == initial[index] for index in (*range(12), *range(16, 24), I))
        assert memory.reads == memory.writes == [] and bytes(memory.banks[4]) == before
        assert ticks == int(mode == 0x81)
        profiles.append(dict(mode=mode, steps=steps, music_calls=ticks,
                             initialization_steps=initialization_steps, bank4_reads=0, bank4_writes=0,
                             paging_outs=[value for port, value in ports.outputs if port == 0x7FFD]))
        if sequence and mode == 0x81:
            # Продолжение той же CPU, банков и AY, между ISR подставляется только аппаратный кадр.
            positions = []
            first_frames = [ports.ay[:14]]
            digest = sha256(bytes(first_frames[0]))
            current = memory.banks[3][0x1F98] + 256 * memory.banks[3][0x1F99]
            if current != previous_position:
                positions.append(dict(tick=0, next_position_pointer=current))
            previous_position = current
            total_steps, calls, looped = steps, 1, False
            for ordinal in range(1, 12000):
                put(memory, 0x7FFE, [0, 0x50])
                cpu.registers[PC], cpu.registers[SP], cpu.registers[IFF] = 0x9AEA, 0x7FFE, 0
                ports.outputs.clear()
                ports.reads.clear()
                memory.recording = True
                local_calls = 0
                for local_steps in range(20000):
                    if cpu.registers[PC] == 0x5000:
                        break
                    if cpu.registers[PC] == 0xDB05:
                        assert memory.o7ffd & 7 == 3
                        local_calls += 1
                    cpu.run()
                else:
                    raise AssertionError(('Поздний музыкальный ISR не вернулся', ordinal))
                memory.recording = False
                assert local_calls == 1 and cpu.registers[SP] == 0x8000
                assert cpu.registers[IFF] == 1 and memory.o7ffd == memory[0x6306] == 0x14
                assert all(cpu.registers[index] == initial[index]
                           for index in (*range(12), *range(16, 24), I))
                assert memory.reads == memory.writes == [] and bytes(memory.banks[4]) == before
                assert [value for port, value in ports.outputs if port == 0x7FFD] == [0x10, 0x13, 0x14]
                total_steps += local_steps
                calls += local_calls
                digest.update(bytes(ports.ay[:14]))
                if ordinal < 150:
                    first_frames.append(ports.ay[:14])
                current = memory.banks[3][0x1F98] + 256 * memory.banks[3][0x1F99]
                if current != previous_position:
                    positions.append(dict(tick=ordinal, next_position_pointer=current))
                    if current < previous_position:
                        loop = memory.banks[3][0x1F9F] + 256 * memory.banks[3][0x1FA0]
                        assert current == loop + 1
                        looped = True
                    previous_position = current
                if looped:
                    break
                if calls % 1024 == 0:
                    print(json.dumps(dict(sequential_music_ISR_calls=calls)), flush=True)
            assert looped
            prior_path = ROOT / 'Tools/Disasm/Reports/MusicVerification.json'
            prior_data = prior_path.read_bytes()
            prior = json.loads(prior_data)
            assert prior['passed'] and prior['position_list_loop_verified']
            assert prior['source_sha256'] == entries[10]['payload_sha256']
            assert calls == prior['ticks_checked'] == 5377
            assert positions == prior['positions']
            assert first_frames == [row['ay_registers'] for row in prior['frames'][:150]]
            music_sequence = dict(calls=calls, CPU_steps=total_steps, position_list_loop_verified=True,
                positions=positions, initial_150_AY_frames_match_isolated_player=True,
                AY_register_frames_sha256=digest.hexdigest(), bank4_reads=0, bank4_writes=0,
                physical_bank4_bytes_preserved_after_every_ISR=0x4000,
                music_state_and_AY_preserved_between_calls=True,
                only_PC_SP_IFF_and_hardware_return_word_supplied_between_calls=True,
                foreground_code_between_ISR_calls_executed=False, real_audio_test=False,
                isolated_music_report=prior_path.relative_to(ROOT).as_posix(),
                isolated_music_report_sha256=sha256(prior_data).hexdigest())
    assert [row['paging_outs'] for row in profiles] == [[0x10, 0x14], [0x10, 0x13, 0x14]]
    report = dict(passed=True, original_disk_sha256=sha256(disk).hexdigest(),
        D3D_allocated_bytes=len(d3d), D3D_allocated_sha256=sha256(d3d).hexdigest(),
        control_flow_sha256=sha256(flow_data).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        observer_positive_read_controls=0x4000, observer_positive_same_value_write_controls=0x4000,
        probe_instructions=[dict(pc=row['address'], operation=row['operation']) for row in probes],
        bank4_bytes_preserved_per_profile=0x4000, profiles=profiles,
        original_page=0x14, hardware_return_PC=0x5000, hardware_stack_word_at=0x7FFE,
        supplied_input_bits=0, pointer_owner=0, pointer_update_blocked=False,
        hardware_PUSH_PC_supplied=True, hardware_IM2_entry_or_IRQ_timing_executed=False,
        later_music_ticks_checked=sequence, music_sequence=music_sequence,
        arbitrary_owner_callbacks_or_all_input_states_checked=False,
        whole_D3D_frame_executed=False, global_resource_unusedness_proved=False,
        assembly_executed=False, native_execution=False)
    output = 'StationMusicCycleD3DBankVerification' if sequence else 'StationIrqD3DBankVerification'
    (ROOT / f'Tools/Disasm/Reports/{output}.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return dict(passed=True, profiles=len(profiles), bank4_reads=0, bank4_writes=0,
                positive_read_controls=0x4000, positive_write_controls=0x4000,
                paging_outs=[row['paging_outs'] for row in profiles],
                sequential_music_calls=0 if music_sequence is None else music_sequence['calls'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sequence', action='store_true', help='Продолжить ISR до первого цикла списка позиций')
    arguments = parser.parse_args()
    print(json.dumps(check(sequence=arguments.sequence), ensure_ascii=False))
