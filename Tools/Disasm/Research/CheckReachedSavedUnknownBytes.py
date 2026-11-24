"""Обращения CPU к четырём неизвестным байтам состояния при вылете мышью.

Документация: ../../../Docs/SavedStateLayout.md#неизвестные-байты-в-достигнутом-полёте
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


def inspect():
    original = parent.check_intro_transition
    counts = Counter()
    phase = 'before_station'
    running = False
    snapshots = []

    def probe(cpu):
        memory = cpu.memory

        class Observed(type(memory)):
            def __getitem__(self,address):
                value = super().__getitem__(address)
                if running and isinstance(address,int) and address in STATION+FLIGHT:
                    counts[phase,'read',address,cpu.registers[PC],value] += 1
                return value

            def __setitem__(self,address,value):
                if running and isinstance(address,int) and address in STATION+FLIGHT:
                    counts[phase,'write',address,cpu.registers[PC],value] += 1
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
    assert json.loads(prior_bytes) == underlying
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        parent_sha256=sha256(Path(parent.__file__).read_bytes()).hexdigest(),
        historical_parent_report_sha256=sha256(prior_bytes).hexdigest(),
        parent_result_unchanged=True,
        original_disk_sha256=underlying['original_disk_sha256'],
        underlying_result_sha256=sha256(json.dumps(underlying,sort_keys=True).encode()).hexdigest(),
        station_addresses=STATION,flight_addresses=FLIGHT,physical_bank=2,
        phase_snapshots=snapshots,accesses=events,
        completed_flight_frames=256,
        station_phase_begins_at_loader_callback_after_baseline_frames=True,
        observer_controls=dict(separate_memory=True,reads_and_unchanged_value_writes=16),
        transferred_unknown_bytes_preserved=True,
        no_flight_CPU_access_to_transferred_unknown_bytes=True,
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
