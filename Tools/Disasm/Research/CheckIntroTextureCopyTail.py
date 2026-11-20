"""Сравнение двух прогонов вступления с разным содержимым 41 байта хвоста."""
import json
import argparse
from hashlib import sha256

from CheckIntroStationTransition import (
    IntroInput, IntroMemory, ROOT, Simulator, get_registers, original_memory,
)


SOURCE = 0x8F6B
RELOCATED = 0x746B
TEXTURE = 0xE3AB
LENGTH = 41


def execute(flat, rom, frames, tail):
    banks = [bytearray(0x4000) for _ in range(8)]
    banks[5][:] = bytes(flat[0x4000:0x8000])
    banks[2][:] = bytes(flat[0x8000:0xC000])
    banks[2][SOURCE - 0x8000:SOURCE - 0x8000 + LENGTH] = tail
    memory = IntroMemory(banks=banks, out7ffd=16)
    memory.roms = (list(rom), list(rom))
    memory.out7ffd(16)
    memory[0x5C00] = memory[0x5C04] = 255
    sim = Simulator(memory)
    trace = IntroInput(sim, frames)
    sim.set_tracer(trace)
    sim.registers[:] = get_registers({'PC': 0x6500, 'SP': 0x5FFF, 'IY': 0x5C3A}, None, False)
    sim.registers[27] = 1
    memory.registers = sim.registers

    # Прерывания выполняются по ROM, граница прогона находится перед первым вызовом TR-DOS.
    sim.run(0x6500, 0x5D3B, interrupts=True)
    sim.run(0x5D3B, 0x3D13, interrupts=True)
    memory.registers = None

    # Сверяем обе копии и проверяем перезапись временной копии до её чтения.
    assert bytes(memory[RELOCATED:RELOCATED + LENGTH]) == tail
    assert bytes(memory.scratch_copied[address] for address in range(TEXTURE, TEXTURE + LENGTH)) == tail
    assert set(range(TEXTURE, TEXTURE + LENGTH)) <= memory.scratch_overwritten[0x6A1B, 0xFF]
    assert not memory.scratch_pending and not memory.scratch_reads
    assert trace.polls == min(300, frames + 1)
    return memory, sim.registers, trace.writes


def check_station_load():
    """Сравнение до кадров станции с настоящим TR-DOS, полёт здесь не запускается."""
    from CheckBootBankFileReads import check_intro_transition
    basic_path = ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom'
    dos_path = ROOT/'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'
    basic,dos = basic_path.read_bytes(),dos_path.read_bytes()
    assert sha256(dos).hexdigest()=='e21d37271d087eab5ef8f88d8f3a58c8c19da1fa857b9790eaa974b231db9e13'
    original = bytes(original_memory()[SOURCE:SOURCE+LENGTH])
    changed = bytes(range(0x20,0x20+LENGTH))
    assert all(left!=right for left,right in zip(original,changed))
    profiles = []
    for frames in (0,2):
        snapshots = []

        def capture_station(cpu,ports,*args,**kwargs):
            # Граница после начальной загрузки и семи кадров станции, до начала проверки вылета.
            snapshots.append(dict(registers=cpu.registers[:],
                banks=[bytes(bank) for bank in cpu.memory.banks],page=cpu.memory.o7ffd,
                sectors=ports.attempts[:],commands=ports.commands[:]))
            return dict(executed=False,scope='stop_before_flight_transition')

        print(f'Вступление {frames} кадров, исходный хвост',flush=True)
        reference = check_intro_transition(basic,dos,frames,mark_context=False,
                                           flight_check=capture_station)
        print(f'Вступление {frames} кадров, помеченный хвост',flush=True)
        candidate = check_intro_transition(basic,dos,frames,mark_context=False,
                                           flight_check=capture_station,intro_tail=changed)
        assert len(snapshots)==2
        assert snapshots[0]==snapshots[1],('Различие после загрузки станции',frames)
        assert reference==candidate,('Различие проверенных путей загрузки',frames)
        state = snapshots[0]
        profiles.append(dict(frames=frames,compared_ram_bytes=sum(map(len,state['banks'])),
            all_registers_including_simulator_T_equal=True,all_eight_banks_equal=True,
            disk_sector_sequence_equal=True,disk_command_sequence_equal=True,
            sectors_read=len(state['sectors']),station_frames=reference['completed_station_frames'],
            final_page=state['page'],flight_transition_executed=False))
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    report = dict(passed=True,method='paired_original_ROM_and_disk_controller_execution_to_station_frames',
        original_disk_sha256=sha256(disk).hexdigest(),basic_rom_sha256=sha256(basic).hexdigest(),
        dos_rom_sha256=sha256(dos).hexdigest(),source=SOURCE,relocated=RELOCATED,length=LENGTH,
        original=original.hex(),replacement=changed.hex(),profiles=profiles,
        original_station_payload_compared_at_load_entry=True,
        trdos_calls_substituted=False,original_game_bytes_changed_only_in_model=True,
        model_controller_used=True,all_peripheral_state_or_port_events_compared=False,
        all_intro_inputs_exhausted=False,global_unusedness_proved=False,
        native_execution=False,assembly_executed=False)
    target = ROOT/'Tools/Disasm/Reports/IntroTextureTailStationLoadVerification.json'
    target.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))


def main():
    flat = original_memory()
    rom = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/48.rom').read_bytes()
    original = bytes(flat[SOURCE:SOURCE + LENGTH])
    # Каждая позиция получает свою метку, отличную от исходного байта.
    changed = bytes(range(0x20, 0x20 + LENGTH))
    assert all(before != after for before, after in zip(original, changed))
    profiles = []
    for frames in (0, 1, 2, 300):
        reference, reference_registers, reference_ports = execute(flat, rom, frames, original)
        candidate, candidate_registers, candidate_ports = execute(flat, rom, frames, changed)
        assert reference_registers == candidate_registers
        assert reference_ports == candidate_ports
        assert reference.o7ffd == candidate.o7ffd
        assert reference.accesses == candidate.accesses
        differences = [
            (bank, offset)
            for bank, (before, after) in enumerate(zip(reference.banks, candidate.banks))
            for offset, (left, right) in enumerate(zip(before, after))
            if left != right
        ]
        # Проверяем все восемь банков, включая сохранённую текстуру и оба экрана.
        assert differences == [(5, RELOCATED - 0x4000 + offset) for offset in range(LENGTH)], differences
        profiles.append(dict(frames=frames, equal_port_writes=len(reference_ports),
                             compared_ram_bytes=8 * 0x4000, ram_differences=len(differences)))

    report = dict(passed=True, source=SOURCE, relocated=RELOCATED, texture=TEXTURE,
                  texture_bank=1, overwrite_pc=0x6A1B, stop_pc=0x3D13,
                  length=LENGTH, original=original.hex(), replacement=changed.hex(),
                  profiles=profiles, disk_modified=False, assembly_executed=False)
    result = json.dumps(report, indent=2) + '\n'
    (ROOT / 'Tools/Disasm/Reports/IntroTextureCopyTailVerification.json').write_text(result, encoding='utf-8')
    print(result, end='')


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--station-load',action='store_true',help='сравнить состояния после настоящей загрузки станции')
    if parser.parse_args().station_load:
        check_station_load()
    else:
        main()
