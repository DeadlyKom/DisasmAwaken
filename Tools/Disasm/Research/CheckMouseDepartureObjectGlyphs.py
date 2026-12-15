"""Вылет мышью после ROM-загрузки и обращения к классам и хвостам MMASK.

Документация: ../../../Docs/ControlsObjectProjection.md#вылет-мышью-и-длительный-полёт
"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import contextlib
import io
import json
from pathlib import Path

from CheckAwakenBasicRun import BasicLoadMemory, BasicReadPorts
from CheckBootBankFileReads import check_intro_transition, run_with_rom, watch_addresses
from CheckMusic import Simulator
from skoolkit.simutils import H, L, PC, SP


ROOT=Path(__file__).resolve().parents[3]


class DepartureReached(Exception):
    pass


def check_template_boot_reads(action, template_pairs, events):
    """Различает запись ROM, чтение переноса и использование готового ограничителя."""
    displacement = 0x23D
    cases = []
    for pair in template_pairs:
        for delta, initial in enumerate((0xFF, 0x80)):
            target = pair + delta
            source = target + displacement
            assert action[source - 0x6000] == initial
            wanted = [
                ('write', 0x3FEC, target, action[target - 0x6000]),
                ('write', 0x3FEC, source, initial),
                ('read', 0x420A, target, action[target - 0x6000]),
                ('read', 0x420A, source, initial),
                ('write', 0x420A, target, initial),
                ('write', 0x420A, source, action[source - 0x6000 + displacement]),
            ]
            observed = [row for row in events if row[2] in (target, source)]
            assert observed == wanted, (hex(target), observed, wanted)
            cases.append(dict(original_file_offset=source - 0x6000, load_address=source, final_address=target,
                              value=initial, events=[dict(operation=op, PC=pc, address=address, value=value)
                                                     for op, pc, address, value in observed]))
    return dict(pairs=len(template_pairs), physical_bank=5, fields=cases, reads_of_relocated_markers_before_first_frame=0)


def inspect(frames=256, *, watch_record_fields=False):
    assert 1<=frames<=1024
    basic_path=ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom'
    dos_path=ROOT/'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'
    basic,dos=basic_path.read_bytes(),dos_path.read_bytes()
    assert sha256(basic).hexdigest()=='8d93c3342321e9d1e51d60afcd7d15f6a7afd978c231b43435a7c0757c60b9a3'
    assert sha256(dos).hexdigest()=='e21d37271d087eab5ef8f88d8f3a58c8c19da1fa857b9790eaa974b231db9e13'
    reports=ROOT/'Tools/Disasm/Reports'
    symbols_bytes=(reports/'Symbols.json').read_bytes()
    symbols=json.loads(symbols_bytes)
    radar=symbols['Controls.DrawRadar.Entry']
    masks=range(0xE68D,0xE6BD)
    tails={address for address in masks if (address-masks.start)%6>=2}
    classes={0xA100+64*index+0x12 for index in range(25)}|{0xA792}
    bindings={}
    fields=[]
    if watch_record_fields:
        from VerifySources import structure_symbols
        offsets=structure_symbols()
        fields=['LinkFlags','Unknown11','ReuseByte',
            *('Unknown'+format(offset,'02X') for offset in range(0x27,0x40)),'LinkOverride']
        assert len(fields)==len(set(fields))==29
        records={name.rsplit('.',1)[0]:address-offsets['FACTIONRECORD.UNKNOWN11']
            for name,address in symbols.items() if name.endswith('.Unknown11')}
        assert sorted(records.values())==[0xA100+64*index for index in range(26)]
        for name,base in records.items():
            for field in fields:
                offset=offsets['FACTIONRECORD.'+field.upper()]
                address=base+offset
                assert symbols[name+'.'+field]==address
                bindings[address]=dict(instance=name,base=base,field=field,offset=offset)
    fixed_targets=classes|set(bindings)
    running=flight=armed=loading_flight=False
    events=Counter()
    mask_load_writes=[]
    template_load_accesses=[]
    template_frame_accesses=Counter()
    radar_entries=0
    flight_steps=0
    mouse_frames=[]
    flight_summary={}
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    control=next(row for row in manifest['entries'] if row['slot']==23)
    action_entry=next(row for row in manifest['entries'] if row['slot']==17)
    action=disk[action_entry['offset']:action_entry['offset']+action_entry['length']]
    pointer_offset=0x7799-0x6000+0x23D
    template_pairs=sorted(int.from_bytes(action[offset:offset+2],'little')+8
                          for offset in range(pointer_offset,pointer_offset+32,2))
    template_addresses={address+displacement+part for address in template_pairs
                        for displacement in (0,0x23D) for part in (0,1)}
    template_final_addresses={address+part for address in template_pairs for part in (0,1)}
    assert len(template_addresses)==64 and all(0x6000<=address<0x8000 for address in template_addresses)
    expected_tail=bytes(disk[control['offset']+address-0xDADE] for address in sorted(tails))
    mask_offset=control['offset']+masks.start-0xDADE
    exact_masks=disk[mask_offset:mask_offset+len(masks)]
    sector_number,in_sector=divmod(mask_offset,256)
    track,sector_index=divmod(sector_number,16)
    mask_sector=(track,sector_index+1)
    assert in_sector+len(masks)<=256 and dos[0x3FEC:0x3FEE]==bytes.fromhex('ED A2')

    def probe(cpu):
        memory=cpu.memory

        class Watched(type(memory)):
            def __getitem__(self,address):
                value=super().__getitem__(address)
                if running and loading_flight and isinstance(address,int) and address in template_addresses:
                    template_load_accesses.append(('read',cpu.registers[PC],address,value))
                if running and flight and isinstance(address,int):
                    if address in fixed_targets or address in tails and self.o7ffd&7==1:
                        events['read',address,cpu.registers[PC],value]+=1
                    if address in template_final_addresses:
                        template_frame_accesses['read',cpu.registers[PC],address,value]+=1
                return value

            def __setitem__(self,address,value):
                if running and loading_flight and isinstance(address,int):
                    if address in masks and self.o7ffd&7==1:
                        mask_load_writes.append((address,cpu.registers[PC],value,cpu.tracer.attempts[-1]))
                    if address in template_addresses:
                        template_load_accesses.append(('write',cpu.registers[PC],address,value))
                if running and flight and isinstance(address,int):
                    if address in fixed_targets or address in tails and self.o7ffd&7==1:
                        events['write',address,cpu.registers[PC],value]+=1
                    if address in template_final_addresses:
                        template_frame_accesses['write',cpu.registers[PC],address,value]+=1
                return super().__setitem__(address,value)

        memory.__class__=Watched
        for opcode,operation in enumerate(tuple(cpu.opcodes)):
            def execute(operation=operation):
                nonlocal running,radar_entries,flight_steps
                if armed and cpu.registers[PC]==0x4200:
                    raise DepartureReached()
                if flight:
                    flight_steps+=1
                    assert flight_steps<frames*2000000
                    if cpu.registers[PC]==radar and memory.o7ffd&7==1:
                        radar_entries+=1
                running=True
                try:
                    operation()
                finally:
                    running=False
            cpu.opcodes[opcode]=execute

    def mouse_departure(cpu,ports,basic_rom,dos_rom,set_rom,*,mark_context):
        nonlocal armed,flight,loading_flight
        assert not mark_context
        memory=cpu.memory
        assert list(memory[0xF17D:0xF181])==[1,21,4,2]

        class MousePorts(BasicReadPorts):
            buttons=255

            def read_port(self,registers,port,offset=0):
                if registers[PC]>=0x4000:
                    if port==0xFADF:return self.buttons
                    if port==0xFBDF:return 10
                    if port==0xFFDF:return 168
                return super().read_port(registers,port,offset)

        mouse=MousePorts(memory)
        for key,value in vars(ports).items():
            if key!='memory':setattr(mouse,key,deepcopy(value))
        cpu.set_tracer(mouse)
        armed=True
        reached=False
        for stage,button in enumerate((255,253,255,255,255,255)*3,1):
            mouse.buttons=button
            try:
                cpu.run(0x9A81,0x9A81,interrupts=True)
            except DepartureReached:
                reached=True
            mouse_frames.append(dict(stage=stage,button=button,PC=cpu.registers[PC],
                SP=cpu.registers[SP],page=memory.o7ffd))
            if reached:break
        assert reached,mouse_frames
        armed=False
        mouse.buttons=255
        # Исходный перенесённый загрузчик и ROM, без подстановки файлов или кадров вызова.
        prior_masks=bytes(memory.banks[1][masks.start-0xC000:masks.stop-0xC000])
        destinations_before=len(mouse.read_destinations)
        loading_flight=True
        try:
            with watch_addresses(cpu,masks,1) as mask_load_accesses:
                run_with_rom(cpu,basic_rom,dos_rom,set_rom,0xA85E,step_limit=8000000)
        finally:
            loading_flight=False
        template_boot = check_template_boot_reads(action,template_pairs,template_load_accesses)
        assert all(bytes(memory[address:address+2])==bytes.fromhex('FF 80') for address in template_pairs)
        assert mask_load_accesses==[('write',address,0x3FEC) for address in masks]
        assert mask_load_writes==[(address,0x3FEC,value,mask_sector)
                                  for address,value in zip(masks,exact_masks,strict=True)]
        assert (mask_sector,masks.start-in_sector) in mouse.read_destinations[destinations_before:]
        assert bytes(memory.banks[1][masks.start-0xC000:masks.stop-0xC000])==exact_masks
        assert memory.o7ffd==0x10 and cpu.registers[SP]==0xBFFC
        before=bytes(memory.banks[1][address&0x3FFF] for address in sorted(tails))
        assert before==expected_tail
        record_before={address:memory[address] for address in bindings}
        flight=True
        reads_before=len(mouse.attempts)
        for frame in range(frames):
            cpu.run(0xA85E,0xA85E,interrupts=True)
            assert (cpu.registers[SP],memory.o7ffd)==(0xBFFC,0x10),(frame,cpu.registers[SP],memory.o7ffd)
        flight=False
        after=bytes(memory.banks[1][address&0x3FFF] for address in sorted(tails))
        assert before==after
        assert len(mouse.attempts)==reads_before
        flight_summary.update(frames=frames,PC=cpu.registers[PC],SP=cpu.registers[SP],
            page=memory.o7ffd,tail_bytes_before=before.hex(),tail_bytes_after=after.hex(),
            spawn_template_marker_load=template_boot,
            spawn_template_frame_accesses=[dict(operation=op,PC=pc,address=address,value=value,count=count)
                                          for (op,pc,address,value),count in sorted(template_frame_accesses.items())],
            mask_load=dict(bank=1, slot=23, physical_sector=mask_sector, sector_load_start=masks.start-in_sector,
                prior_bytes=prior_masks.hex(), loaded_bytes=exact_masks.hex(),
                writes=[dict(address=address,PC=pc,value=value) for address,pc,value,_ in mask_load_writes],
                other_accesses_to_mask_bytes_in_bank1=0))
        if bindings:
            flight_summary['record_values_changed']=[dict(address=address,**binding,
                before=record_before[address],after=memory[address])
                for address,binding in sorted(bindings.items()) if memory[address]!=record_before[address]]
            tail_addresses={address for address,binding in bindings.items() if binding['offset']>=0x27}
            assert len(tail_addresses)==26*25
            assert all(memory[address]==record_before[address] for address in tail_addresses)
            assert not any(address in tail_addresses for mode,address,pc,value in events)
            flight_summary['record_tail_bytes_preserved']=len(tail_addresses)
        return flight_summary

    # Отдельная память проверяет каждую цель и запись прежнего значения, игровые данные не подготавливаются.
    isolated=BasicLoadMemory()
    isolated.roms=(basic,basic)
    control_cpu=Simulator(isolated)
    probe(control_cpu)
    banks_before=[bytes(bank) for bank in isolated.banks]
    expected=Counter()
    flight=True
    for bank in (0,1,2):
        isolated.out7ffd(0x10|bank)
        for mode,opcode in (('read',0x7E),('write',0x77)):
            pc=basic.index(bytes((opcode,)))
            for address in sorted(tails|fixed_targets):
                control_cpu.registers[PC]=pc
                control_cpu.registers[H],control_cpu.registers[L]=address>>8,address&255
                control_cpu.registers[0]=isolated[address]
                control_cpu.run()
                assert control_cpu.registers[PC]==pc+1
                if address in fixed_targets or bank==1:
                    expected[mode,address,pc,0]+=1
    flight=False
    assert events==expected and [bytes(bank) for bank in isolated.banks]==banks_before
    controls=dict(separate_memory=True,all_targets_tested=len(tails|fixed_targets),upper_banks=[0,1,2],
        unchanged_value_writes_detected=True,wrong_upper_banks_excluded=True,
        isolated_instruction_executions=2*3*len(tails|fixed_targets))
    events.clear()
    flight_steps=radar_entries=0
    with contextlib.redirect_stdout(io.StringIO()):
        baseline=check_intro_transition(basic,dos,0,mark_context=False,
            cpu_probe=probe,flight_check=mouse_departure)
    assert radar_entries==frames
    tail_events=[dict(mode=mode,address=address,PC=pc,value=value,count=count)
        for (mode,address,pc,value),count in sorted(events.items()) if address in tails]
    class_events=[dict(mode=mode,address=address,PC=pc,value=value,count=count)
        for (mode,address,pc,value),count in sorted(events.items()) if address in classes]
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        loader_sha256=sha256((ROOT/'Tools/Disasm/Research/CheckBootBankFileReads.py').read_bytes()).hexdigest(),
        original_disk_sha256=sha256(disk).hexdigest(),symbols_sha256=sha256(symbols_bytes).hexdigest(),
        basic_rom_sha256=sha256(basic).hexdigest(),trdos_rom_sha256=sha256(dos).hexdigest(),
        baseline_result_sha256=sha256(json.dumps(baseline,sort_keys=True).encode()).hexdigest(),
        station_baseline_frames=baseline['completed_station_frames'],
        mouse_ports=dict(X=10,Y=168),mouse_frames=mouse_frames,flight=flight_summary,
        flight_instructions=flight_steps,radar_entries=radar_entries,
        observer_controls=controls,initial_clear_tails_match_original_CONTROL=True,
        clear_tail_accesses=tail_events,class_accesses=class_events,
        watch_record_fields=watch_record_fields,
        record_field_bindings=[dict(address=address,**binding) for address,binding in sorted(bindings.items())],
        record_field_accesses=[dict(mode=mode,address=address,PC=pc,value=value,count=count,**bindings[address])
            for (mode,address,pc,value),count in sorted(events.items()) if address in bindings],
        record_field_totals=[dict(field=field,
            reads=sum(count for (mode,address,pc,value),count in events.items()
                if mode=='read' and address in bindings and bindings[address]['field']==field),
            writes=sum(count for (mode,address,pc,value),count in events.items()
                if mode=='write' and address in bindings and bindings[address]['field']==field)) for field in fields],
        structure_source_sha256=sha256((ROOT/'Includes/Structs/Include.inc').read_bytes()).hexdigest(),
        class_values_read=sorted({row['value'] for row in class_events if row['mode']=='read'}),
        ports_only_changed_after_station=True,scene_stack_and_PC_not_assigned=True,
        TRDOS_calls_substituted=False,all_class_writers_or_future_frames_proved=False,
        CPU_execution=True,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result=inspect()
    (ROOT/'Tools/Disasm/Reports/MouseDepartureObjectGlyphsVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('passed','flight','radar_entries','class_values_read','clear_tail_accesses')}))
