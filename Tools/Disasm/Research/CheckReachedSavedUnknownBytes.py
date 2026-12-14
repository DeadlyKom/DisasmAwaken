"""Обращения CPU к сохранённым полям и хвосту ACTION при вылете мышью.

Документация: ../../../Docs/SavedStateLayout.md#неизвестные-байты-в-достигнутом-полёте
Хвост ACTION: ../../../Docs/ActionArchivedFileEnd.md#посекторная-запись-хвоста-при-вылете
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import CheckMouseDepartureObjectGlyphs as parent
from skoolkit.simutils import PC, A, H, L
from skoolkit.simulator import Simulator
from skoolkit.pagingtracer import SliceableMemory

ROOT = Path(__file__).resolve().parents[3]
STATION = (0x9904,0x9905,0x9907,0x9909)
FLIGHT = (0x9C86,0x9C87,0x9C89,0x9C8B)
ACTION_TAIL_START = 0xF866
POLYGON_SCRATCH = (0xFFDE,0xFFDF)


def inspect():
    original = parent.check_intro_transition
    counts = Counter()
    tail_counts = Counter()
    scratch_events = []
    phase = 'before_station'
    running = False
    snapshots = []
    tail_snapshots = {}

    def probe(cpu):
        memory = cpu.memory

        class Observed(type(memory)):
            def __getitem__(self,address):
                value = super().__getitem__(address)
                if running and isinstance(address,int):
                    if address in STATION+FLIGHT:
                        counts[phase,'read',address,cpu.registers[PC],value] += 1
                    if phase in ('departure','flight') and address >= ACTION_TAIL_START and self.o7ffd & 7 == 0:
                        tail_counts[phase,'read',address,cpu.registers[PC],value] += 1
                        if phase == 'flight' and address in POLYGON_SCRATCH:
                            scratch_events.append(('read',address,cpu.registers[PC],value))
                return value

            def __setitem__(self,address,value):
                if running and isinstance(address,int):
                    if address in STATION+FLIGHT:
                        counts[phase,'write',address,cpu.registers[PC],value] += 1
                    if phase in ('departure','flight') and address >= ACTION_TAIL_START and self.o7ffd & 7 == 0:
                        tail_counts[phase,'write',address,cpu.registers[PC],value] += 1
                        if phase == 'flight' and address in POLYGON_SCRATCH:
                            scratch_events.append(('write',address,cpu.registers[PC],value))
                return super().__setitem__(address,value)

        memory.__class__ = Observed
        for opcode,operation in enumerate(tuple(cpu.opcodes)):
            def execute(operation=operation):
                nonlocal running,phase
                pc = cpu.registers[PC]
                next_phase = ('departure' if pc == 0x4200 and phase == 'station' else
                              'flight' if pc == 0xA85E and phase == 'departure' else phase)
                if next_phase != phase:
                    phase = next_phase
                    # Снимки физических банков не создают ложных чтений CPU.
                    snapshots.append(dict(phase=phase,PC=pc,
                        station=[memory.banks[2][a-0x8000] for a in STATION],
                        flight=[memory.banks[2][a-0x8000] for a in FLIGHT]))
                    tail_snapshots[phase] = bytes(memory.banks[0][ACTION_TAIL_START-0xC000:])
                if phase in ('departure','flight') and pc >= ACTION_TAIL_START and memory.o7ffd & 7 == 0:
                    tail_counts[phase,'opcode',pc,pc,memory.banks[0][pc-0xC000]] += 1
                running = True
                try:
                    operation()
                finally:
                    running = False
            cpu.opcodes[opcode] = execute

    def observed_loader(*args,**kwargs):
        prior = kwargs['cpu_probe']
        prior_flight = kwargs['flight_check']
        def composed(cpu):
            prior(cpu)
            probe(cpu)
        def station_ready(cpu,*arguments,**options):
            nonlocal phase
            assert phase == 'before_station'
            phase = 'station'
            memory = cpu.memory
            snapshots.append(dict(phase=phase,PC=cpu.registers[PC],
                station=[memory.banks[2][a-0x8000] for a in STATION],
                flight=[memory.banks[2][a-0x8000] for a in FLIGHT]))
            result = prior_flight(cpu,*arguments,**options)
            snapshots.append(dict(phase='flight_end',PC=cpu.registers[PC],
                station=[memory.banks[2][a-0x8000] for a in STATION],
                flight=[memory.banks[2][a-0x8000] for a in FLIGHT]))
            tail_snapshots['flight_end'] = bytes(memory.banks[0][ACTION_TAIL_START-0xC000:])
            return result
        kwargs['cpu_probe'] = composed
        kwargs['flight_check'] = station_ready
        return original(*args,**kwargs)

    # Проверка наблюдателя чтением и записью прежнего значения в отдельной памяти.
    control_memory = SliceableMemory(banks=[[0xA5]*16384 for _ in range(8)],out7ffd=0x10)
    control_cpu = Simulator(control_memory)
    probe(control_cpu)
    for address in STATION+FLIGHT:
        control_cpu.registers[H],control_cpu.registers[L] = address>>8,address&255
        control_cpu.registers[A] = 0xA5
        for opcode,mode in ((0x7E,'read'),(0x77,'write')):
            control_memory[0x4000] = opcode
            control_cpu.run(start=0x4000)
            assert counts['before_station',mode,address,0x4000,0xA5] == 1
    assert sum(counts.values()) == 16 and not snapshots
    counts.clear()
    phase = 'departure'
    for bank in (0,1):
        control_memory.out7ffd(0x10 | bank)
        for address in range(ACTION_TAIL_START,0x10000):
            control_cpu.registers[H],control_cpu.registers[L] = address>>8,address&255
            for opcode in (0x7E,0x77):
                control_memory[0x4000] = opcode
                control_cpu.run(start=0x4000)
    assert tail_counts == Counter({('departure',mode,address,0x4000,0xA5):1
        for mode in ('read','write') for address in range(ACTION_TAIL_START,0x10000)})
    tail_counts.clear()
    for bank in (0,1):
        control_memory.out7ffd(0x10 | bank)
        control_memory[ACTION_TAIL_START] = 0
        control_cpu.run(start=ACTION_TAIL_START)
        assert control_cpu.registers[PC] == ACTION_TAIL_START+1
    assert tail_counts == {('departure','opcode',ACTION_TAIL_START,ACTION_TAIL_START,0):1}
    tail_counts.clear()
    phase = 'before_station'
    parent.check_intro_transition = observed_loader
    try:
        underlying = parent.inspect(frames=256)
    finally:
        parent.check_intro_transition = original
    assert [row['phase'] for row in snapshots] == ['station','departure','flight','flight_end']
    assert snapshots[2]['flight'] == snapshots[3]['flight']
    assert underlying['passed'] and underlying['radar_entries'] == 256
    events = [dict(phase=stage,mode=mode,address=address,PC=pc,value=value,count=count)
              for (stage,mode,address,pc,value),count in sorted(counts.items())]
    assert not any(row['phase']=='flight' and row['address'] in FLIGHT for row in events)
    prior_report = ROOT/'Tools/Disasm/Reports/MouseDepartureObjectGlyphsVerification.json'
    prior_bytes = prior_report.read_bytes()
    prior = json.loads(prior_bytes)
    changed_parent_keys = {key for key in prior.keys() | underlying.keys()
                           if prior.get(key) != underlying.get(key)}
    assert changed_parent_keys <= {'symbols_sha256','structure_source_sha256'}, changed_parent_keys
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    action = next(row for row in manifest['entries'] if row['slot']==17)
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256'] == underlying['original_disk_sha256']
    dos = (ROOT/'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    assert sha256(dos).hexdigest() == underlying['trdos_rom_sha256']
    assert dos[0x3FEC:0x3FEE] == bytes.fromhex('ED A2')
    first = action['offset']+ACTION_TAIL_START-0x6000
    original_tail = disk[first:action['offset']+action['length']]
    assert len(original_tail) == 1946 and not any(original_tail)
    assert tail_snapshots['flight'] == original_tail
    changed = {address for address, (old, new) in enumerate(
        zip(original_tail,tail_snapshots['flight_end']),ACTION_TAIL_START) if old != new}
    assert changed == set(POLYGON_SCRATCH)
    expected_load = Counter({('departure','write',address,0x3FEC,value):1
        for address,value in enumerate(original_tail,ACTION_TAIL_START)})
    departure_events = Counter({key: count for key, count in tail_counts.items()
                                if key[0] == 'departure'})
    assert departure_events == expected_load, (departure_events-expected_load, expected_load-departure_events)
    flight_events = Counter({key: count for key, count in tail_counts.items() if key[0] == 'flight'})
    assert flight_events == Counter(('flight',*event) for event in scratch_events)
    assert Counter(event[0] for event in scratch_events) == {'read':236,'write':236}
    last_written = {}
    for mode,address,pc,value in scratch_events:
        if mode == 'write':
            assert pc in (0xD273,0xD3AE)
            last_written[address] = value
        else:
            assert mode == 'read' and last_written[address] == value
    assert all(tail_snapshots['flight_end'][address-ACTION_TAIL_START] == last_written[address]
               for address in POLYGON_SCRATCH)
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        parent_sha256=sha256(Path(parent.__file__).read_bytes()).hexdigest(),
        historical_parent_report_sha256=sha256(prior_bytes).hexdigest(),
        parent_result_unchanged_except_provenance=sorted(changed_parent_keys),
        original_disk_sha256=underlying['original_disk_sha256'],
        underlying_result_sha256=sha256(json.dumps(underlying,sort_keys=True).encode()).hexdigest(),
        station_addresses=STATION,flight_addresses=FLIGHT,physical_bank=2,
        phase_snapshots=snapshots,accesses=events,
        completed_flight_frames=256,
        station_phase_begins_at_loader_callback_after_baseline_frames=True,
        observer_controls=dict(separate_memory=True,reads_and_unchanged_value_writes=16),
        transferred_unknown_bytes_preserved=True,
        no_flight_CPU_access_to_transferred_unknown_bytes=True,
        action_tail=dict(physical_bank=0, first_CPU_address=ACTION_TAIL_START,
            last_CPU_address=0xFFFF, first_disk_offset=first,
            original_byte_count=len(original_tail), original_sha256=sha256(original_tail).hexdigest(),
            prior_ram_sha256=sha256(tail_snapshots['departure']).hexdigest(),
            prior_ram_nonzero=sum(value!=0 for value in tail_snapshots['departure']),
            departure_ROM_INI_PC=0x3FEC, departure_ROM_INI_hex='eda2',
            departure_writes=sum(departure_events.values()),
            departure_reads=0, departure_opcode_starts=0, flight_opcode_starts=0,
            flight_scratch_accesses=[dict(mode=mode,address=address,PC=pc,value=value,count=count)
                for (_,mode,address,pc,value),count in sorted(flight_events.items())],
            flight_other_tail_data_accesses=0,
            last_scratch_bytes=[last_written[address] for address in POLYGON_SCRATCH],
            unchanged_value_control_writes=len(original_tail), opcode_bank_control_passed=True),
        phase_totals=[dict(phase=stage,
            reads=sum(row['count'] for row in events if row['phase']==stage and row['mode']=='read'),
            writes=sum(row['count'] for row in events if row['phase']==stage and row['mode']=='write'))
            for stage in ('before_station','station','departure','flight')],
        scene_stack_and_PC_not_assigned=True,metadata_reads_excluded=True,
        normal_ROM_loader_and_mouse_departure=True,
        original_field_purpose_or_global_nonuse_proved=False,
        CPU_execution=True,assembly_executed=False,native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/ReachedSavedUnknownBytesVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=result['passed'],totals=result['phase_totals'],
                         snapshots=result['phase_snapshots'])))
