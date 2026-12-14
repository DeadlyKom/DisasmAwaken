"""9F1C, отсутствие чтений прежнего буфера при копировании всех исходных моделей."""
from collections import Counter
import json
import re
from CheckIntro import ROOT
from CheckActionParameterActivation import flat_action,RecordedBanks
from CheckActionObjectCopy import packet
from CheckMusic import PC, SP, Simulator, get_registers
from CheckScreenUpdate import PortTrace, put
from SpawnPhysicalRows import TABLES as SPAWN_TABLES
from TraceFlight import main as trace_flight
from skoolkit.simutils import A, L


class TrackedStorage(RecordedBanks):
    targets=set()
    written=set()
    old_reads=[]
    def __getitem__(self,index):
        if self.recording and isinstance(index,int) and index in self.targets and index not in self.written:
            self.old_reads.append(index)
        return super().__getitem__(index)
    def __setitem__(self,index,value):
        if self.recording and isinstance(index,int) and index in self.targets:self.written.add(index)
        super().__setitem__(index,value)


class RecordTailStorage(TrackedStorage):
    registers=None
    tail_write=None
    class_write=None
    observe_link=False
    link_write=None
    observe_reuse=False
    reuse_write=None

    def __setitem__(self,index,value):
        if self.recording and self.observe_reuse and self.registers is not None and index==0xA118:
            assert self.reuse_write is None
            self.reuse_write=dict(pc=self.registers[PC],address=index,value=value,
                source_address=self.registers[6]*256+self.registers[7],page_at_write=self.o7ffd)
        if self.recording and self.observe_link and self.registers is not None and index==0xA10C:
            assert self.link_write is None
            self.link_write=dict(pc=self.registers[PC],address=index,value=value,
                                 source_address=self.registers[6]*256+self.registers[7],
                                 page_at_write=self.o7ffd)
        if self.recording and self.registers is not None and index==0xA112:
            assert self.class_write is None
            self.class_write=dict(pc=self.registers[PC],address=index,value=value)
        if self.recording and self.registers is not None and index==0xA127:
            assert self.tail_write is None
            self.tail_write=dict(pc=self.registers[PC],address=index,value=value)
        super().__setitem__(index,value)


class FlightModelMemory(RecordedBanks):
    registers = None
    model_fields = frozenset(range(0xA106, 0xA746, 64))

    def __init__(self):
        super().__init__(out7ffd=0x10)
        self.model_writes = Counter()
        self.table_writes = Counter()

    def __setitem__(self, address, value):
        if self.registers is not None:
            pc = self.registers[PC]
            if address in self.model_fields:
                self.model_writes[pc, address, value] += 1
            if 0x9E00 <= address < 0x9F00:
                self.table_writes[pc, address, value] += 1
        super().__setitem__(address, value)


def check_model_offsets_during_flight():
    memory = FlightModelMemory()
    source = (ROOT / 'Tools/Disasm/Extracted/Active/17_ACTION.C.bin').read_bytes()
    put(memory, 0x6000, source)
    boot = Simulator(memory, {'PC': 0x6000, 'SP': 0x5FFF, 'IY': 0x5C3A},
                     config={'fast_ldir': False, 'fast_djnz': False})
    memory.registers = boot.registers
    indices = {0xAACC: Counter(), 0xAAE2: Counter()}

    def observe(_, __, registers):
        pc = registers[PC]
        if pc in indices:
            indices[pc][registers[A if pc == 0xAACC else L]] += 1

    flight = trace_flight(['--frames', '65'], boot_simulator=boot, save_reports=False,
                          instruction_observer=observe)
    assert flight['reason'] == 'requested_frame_entries' and flight['frame_entries'] == 65
    assert not memory.table_writes
    assert memory.model_writes and {pc for pc, _, _ in memory.model_writes} == {0x78EC}
    assert all(not value & 1 for _, _, value in memory.model_writes)
    assert indices[0xAACC] and all(not value & 1 for counts in indices.values() for value in counts), indices
    return dict(frame_entries=65, trdos_stub=True, keys_pressed=False, model_table_writes=0,
                record_writes=[dict(pc=pc, address=address, value=value, count=count)
                               for (pc, address, value), count in sorted(memory.model_writes.items())],
                consumer_indices={f'{pc:04X}': dict(sorted(counts.items())) for pc, counts in indices.items()})


def check_indexed_model_writers(physical, copy_lengths):
    regions = json.loads((ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    relevant = {'Action', 'ActionBoot', 'Controls', 'ThreeD', 'Voxel'}
    indexed = r'\(I[XY]\s*\+\s*#06\)'
    writes = re.compile(rf'(?:LD {indexed},.*|(?:INC|DEC|RL|RR|RLC|RRC|SLA|SLL|SRA|SRL) {indexed}|(?:SET|RES) .*,{indexed})')
    actual = {(region['name'], row['address']): row['operation']
              for region in regions if region['name'] in relevant for row in region['instructions']
              if writes.fullmatch(row['operation'])}
    values = {
        0x6106: [0x90],
        0x61DA: [0xC0],
        0x6472: [0x98],
        0x78EC: physical['distinct_values']['template_rows'],
        0x79DF: sorted({((raw & 0x1C) | 0x40) + bias for raw in range(256) for bias in (0, 0x20)}),
        0x7BF6: physical['distinct_values']['class_choices'],
        0xE8D1: [0x88, 0x8C],
        0xF44B: [0x10 + 4 * region for region in range(4)],
    }
    other = {('Action', 0x6918): 'FActionWideVector.Component1.Byte2',
             ('Voxel', 0xEC57): 'FVisualEffect.Mode'}
    assert set(actual) == {('Action', address) for address in values} | set(other)
    action = {row['address']: row['operation'] for region in regions if region['name'] == 'Action'
              for row in region['instructions']}
    for address in (0x6106, 0x61DA, 0x6472):
        assert action[address].endswith(f',#{values[address][0]:02X}')
    assert [action[address] for address in (0x79BA, 0x79BE, 0x79C0, 0x79D9, 0x79DB, 0x79DD)] == [
        'LD A,#20', 'LD A,#00', 'LD (#79DE),A', 'AND #1C', 'OR #40', 'ADD A,#00']
    assert [action[address] for address in (0xF444, 0xF447, 0xF448, 0xF449)] == [
        'CALL #6E2B', 'RLCA', 'RLCA', 'ADD A,#10']
    assert [action[address] for address in (0xE8C8, 0xE8CF, 0xEAA3, 0xEAA5)] == [
        'LD C,#88', 'LD C,#8C', 'LD A,#B8', 'LD (DE),A']
    mutations = json.loads((ROOT / 'Tools/Disasm/Reports/ModifiedCode.json').read_bytes())
    assert {row['writer'] for row in mutations if row['region'] == 'Action' and row['target'] == 0x79DE} == {0x79C0}
    known_indices = set(physical['distinct_values']['initial_records']) | {0xB8}
    known_indices.update(value for group in values.values() for value in group)
    assert all(not value & 1 for value in known_indices)
    maximum = max(copy_lengths[value] for value in known_indices)
    return dict(indexed_record_writers=[dict(pc=address, operation=action[address], values=group)
                                        for address, group in sorted(values.items())],
                other_indexed_writers=[dict(region=region, pc=pc, field=field)
                                       for (region, pc), field in other.items()],
                known_indirect_record_writer=dict(pc=0xEAA5, operation=action[0xEAA5], value=0xB8),
                known_indices=sorted(known_indices), maximum_copy_bytes_from_initial_table=maximum,
                maximum_copy_indices=sorted(value for value in known_indices if copy_lengths[value] == maximum),
                arbitrary_indirect_writers_audited=False)


def check_extended_original_copies(flat, objects, baseline):
    origin = 0xC000
    buffer = 0x9F1C
    even_copy_end = 0xA00A
    next_resource = 0xA01C
    odd_cases, odd_outside_file, tail_cases = [], [], []

    def execute(index, pointer, original_pointer_address=None):
        data, fixed, lengths = packet(objects, pointer - origin)
        end = buffer + len(data)
        assert end <= next_resource
        memory = TrackedStorage(banks=[bank.copy() for bank in baseline], out7ffd=16)
        if original_pointer_address is not None:
            memory[0x9E00] = flat[original_pointer_address]
            memory[0x9E01] = flat[original_pointer_address + 1]
        memory[0xBFFE], memory[0xBFFF] = 0xFF, 0x3F
        memory.targets = set(range(buffer, next_resource))
        memory.written, memory.old_reads, memory.writes = set(), [], []
        sim = Simulator(memory)
        trace = PortTrace(sim)
        sim.set_tracer(trace)
        sim.registers[:] = get_registers({'PC': 0xAAE2, 'SP': 0xBFFE, 'HL': index}, None, False)
        memory.recording = True
        sim.run(0xAAE2, 0x3FFF)
        memory.recording = False
        assert (sim.registers[PC], sim.registers[SP], memory.o7ffd) == (0x3FFF, 0xC000, 0x10)
        assert trace.writes == [(0x7FFD, 0x14), (0x7FFD, 0x10)]
        assert not memory.old_reads and memory.written == set(range(buffer, end))
        actual = [(offset + 0x8000, value) for bank, offset, value in memory.writes
                  if bank == 2 and offset + 0x8000 in memory.targets]
        assert actual == list(enumerate(data, buffer))
        assert bytes(memory[end:next_resource]) == bytes(flat[end:next_resource])
        assert bytes(memory.banks[4][:len(objects)]) == objects
        return dict(index=index, pointer=pointer, size=len(data), destination_end=end,
                    fixed_records=fixed, variable_records=len(lengths),
                    extra_destination_bytes=max(0, end - even_copy_end))

    for index in range(1, 256, 2):
        pointer = flat[0x9E00 + index] | flat[0x9E00 + ((index + 1) & 255)] << 8
        if origin <= pointer < origin + len(objects):
            odd_cases.append(execute(index, pointer))
        else:
            odd_outside_file.append(dict(index=index, pointer=pointer))
    for address in range(0x9F00, 0x9F1C, 2):
        pointer = flat[address] | flat[address + 1] << 8
        tail_cases.append(dict(execute(0, pointer, address), physical_pointer_address=address))
    assert len(odd_cases) == 20 and len(odd_outside_file) == 108 and len(tail_cases) == 14
    assert max(row['destination_end'] for row in odd_cases) == 0xA016
    assert max(row['destination_end'] for row in tail_cases) == 0xA017
    gip_start, gip_end = 0xE859, 0xE954
    tail_aliases = [row for row in odd_cases if 0xE469 <= row['pointer'] < gip_end]
    assert [(row['index'], row['pointer'], row['size']) for row in tail_aliases] == [
        (0xB3, 0xE8D9, 123), (0xB5, 0xE8D9, 123)]
    gip_stream, _, primitive_lengths = packet(objects, gip_start - origin)
    assert len(gip_stream) == gip_end - gip_start
    first_primitive = gip_start + 2 + 9 * 4 + 1
    alias_start = first_primitive + sum(primitive_lengths[:0x13])
    assert alias_start == 0xE8D9
    assert objects[alias_start-origin:alias_start-origin+5] == bytes.fromhex('34 19 4B 41 05')
    assert all(row['pointer'] + row['size'] == gip_end for row in tail_aliases)
    return dict(original_odd_entries_in_file=odd_cases, odd_entries_outside_logical_file=odd_outside_file,
                odd_aliases_into_tail_packet=dict(indices=[row['index'] for row in tail_aliases],
                    packet='GipPl', primitive_index=0x13, alias_start=alias_start,
                    interpreted_header=0x1934, bytes_copied=123, source_end_exclusive=gip_end),
                physical_tail_pointer_fixtures=tail_cases, game_reachability_proved=False,
                bytes_compared_in_original_order=True)


def check_odd_entries_after_flight_boot(stop_at_record_tail=False,observe_class=False,observe_link=False,observe_header=False,observe_reuse=False):
    assert not observe_class or stop_at_record_tail
    assert not observe_link or stop_at_record_tail
    assert not observe_reuse or stop_at_record_tail
    buffer, candidate_list, first_record = 0x9F1C, 0xA01C, 0xA100
    boundary = first_record + (0x27 if stop_at_record_tail else 0)
    stack = 0x5FFE
    source = (ROOT / 'Tools/Disasm/Extracted/Active/17_ACTION.C.bin').read_bytes()
    original = TrackedStorage(out7ffd=0x10)
    put(original, 0x6000, source)
    boot = Simulator(original, {'PC': 0x6000, 'SP': 0x5FFF, 'IY': 0x5C3A})
    flight = trace_flight(['--frames', '2'], boot_simulator=boot, save_reports=False)
    assert flight['reason'] == 'requested_frame_entries'
    assert original.o7ffd == 0x10 and boot.registers[PC] == 0xA85E
    original.out7ffd(0x14)
    snapshot = bytes(original[0:0x10000])
    cases = []
    for index in range(1, 256, 2):
        pointer = snapshot[0x9E00 + index] | snapshot[0x9E00 + ((index + 1) & 255)] << 8
        raw, _, _ = packet(snapshot, pointer)
        end = buffer + len(raw)
        assert end <= pointer or pointer + len(raw) <= buffer
        assert pointer >= stack + 2 or pointer + len(raw) <= stack - 4
        memory = (RecordTailStorage if stop_at_record_tail else TrackedStorage)(
            banks=[bytearray(bank) for bank in original.banks], out7ffd=0x10)
        put(memory, stack, (0xFF, 0x3F))
        memory.targets = set(range(buffer, boundary + 1))
        memory.written, memory.old_reads, memory.writes = set(), [], []
        cpu = Simulator(memory, {'PC': 0xAAE2, 'SP': stack, 'HL': index},
                        config={'fast_ldir': False} if stop_at_record_tail else None)
        if stop_at_record_tail:
            memory.registers=cpu.registers
            memory.observe_link=observe_link
            memory.observe_reuse=observe_reuse
        ports = PortTrace(cpu)
        cpu.set_tracer(ports)
        observed_header=None
        if observe_header:
            # Чтение заголовка до копии тем же фиксированным помощником, без выполнения масштаба.
            header_cpu=Simulator(memory,{'PC':0xAACC,'SP':stack,'AF':index<<8})
            header_ports=PortTrace(header_cpu);header_cpu.set_tracer(header_ports)
            for header_steps in range(64):
                if header_cpu.registers[PC]==0x3FFF:break
                header_cpu.run()
            else:raise AssertionError('Не вернулось чтение заголовка нечётного указателя')
            word=header_cpu.registers[6]*256+header_cpu.registers[7]
            assert word==int.from_bytes(raw[:2],'little')
            assert header_cpu.registers[SP]==stack+2 and memory.o7ffd==0x10
            assert header_ports.writes==[(0x7FFD,0x14),(0x7FFD,0x10)]
            observed_header=dict(word=word,mantissa=word & 255,exponent=word>>8,
                                 admissible_scale=1 <= word>>8 <= 6,
                                 CPU_instructions=header_steps)
        memory.recording = True
        for _ in range(10000):
            if cpu.registers[PC] == 0x3FFF or boundary in memory.written:
                break
            cpu.run()
        else:
            raise AssertionError((index, pointer, cpu.registers[PC]))
        memory.recording = False
        stopped = end > boundary
        written = raw[:boundary + 1 - buffer]
        written_addresses = set(range(buffer, buffer + len(written)))
        assert memory.written == written_addresses and written_addresses.isdisjoint(memory.old_reads), (
            hex(index), hex(pointer), len(written), len(memory.written), memory.old_reads[:8])
        actual = [(offset + 0x8000, value) for bank, offset, value in memory.writes
                  if bank == 2 and offset + 0x8000 in memory.targets]
        assert actual == list(enumerate(written, buffer))
        if stopped:
            assert memory.o7ffd == 0x14 and ports.writes == [(0x7FFD, 0x14)]
        else:
            assert (cpu.registers[PC], cpu.registers[SP]) == (0x3FFF, stack + 2)
            assert ports.writes == [(0x7FFD, 0x14), (0x7FFD, 0x10)]
        item=dict(index=index, source=pointer, predicted_bytes=len(raw), checked_bytes=len(written),
                          reached_candidate_list=end > candidate_list,
                          source_reads_in_gap_after_candidate_list=sorted({
                              address for address in memory.old_reads if 0xA027 <= address < first_record}),
                          stopped_at_first_record_byte=stopped and not stop_at_record_tail)
        if observe_header:item['header_read_before_copy']=observed_header
        if stop_at_record_tail:
            item.update(reached_first_record=end>first_record,stopped_at_first_record_tail_byte=stopped,
                        first_record_bytes_written=max(0,len(written)-(first_record-buffer)),
                        first_tail_write=memory.tail_write,
                        stop_PC=cpu.registers[PC],stop_SP=cpu.registers[SP])
            assert (memory.tail_write is not None)==stopped
            if stopped:assert memory.tail_write['value']==written[-1]
            if observe_class:
                item['first_record_ClassCode_write']=memory.class_write
                item['first_record_written_prefix_hex']=written[max(0,first_record-buffer):].hex()
                expected=written[0xA112-buffer] if end>0xA112 else None
                assert (memory.class_write is not None)==(expected is not None)
                if memory.class_write is not None:assert memory.class_write['value']==expected
            if observe_link:
                item['first_record_LinkFlags_write']=memory.link_write
                expected=written[0xA10C-buffer] if end>0xA10C else None
                assert (memory.link_write is not None)==(expected is not None)
                if memory.link_write is not None:
                    assert memory.link_write['value']==expected
                    assert snapshot[memory.link_write['source_address']]==expected
            if observe_reuse:
                item['first_record_ReuseByte_write']=memory.reuse_write
                expected=written[0xA118-buffer] if end>0xA118 else None
                assert (memory.reuse_write is not None)==(expected is not None)
                if memory.reuse_write is not None:
                    assert memory.reuse_write['value']==expected
                    assert snapshot[memory.reuse_write['source_address']]==expected
        cases.append(item)
    result=dict(cases=cases, snapshot_frame_entry=2, original_table_unchanged=True,
                forced_odd_input_indices=True, game_use_proved=False, trdos_stub=True)
    if stop_at_record_tail:result['stop_boundary']=boundary
    if observe_class:result['snapshot_TargetIdentity']=snapshot[0x9C2B]
    if observe_link:result['snapshot_record00_LinkFlags']=snapshot[0xA10C]
    if observe_reuse:result['snapshot_record00_ReuseByte']=snapshot[0xA118]
    return result


def check_odd_copy_ReuseByte_writes():
    """Условный блочный писатель ReuseByte, без предположения о штатном нечётном индексе.

    Документация: ../../../Docs/ActionObjectRecords.md#reusebyte-при-выходе-копии-модели
    """
    from hashlib import sha256
    from pathlib import Path
    reports=ROOT/'Tools/Disasm/Reports'
    previous=(reports/'ActionObjectStreamStorageVerification.json').read_bytes()
    result=check_odd_entries_after_flight_boot(stop_at_record_tail=True,observe_reuse=True)
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    code={r['address']:r for g in json.loads(flow_bytes) if g['name']=='Action' for r in g['instructions']}
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={r['slot']:r for r in manifest['entries']}
    writes=[r['first_record_ReuseByte_write'] for r in result['cases'] if r['first_record_ReuseByte_write'] is not None]
    for w in writes:
        row=code[w['pc']];raw=bytes.fromhex(row['hex'])
        offset=entries[row['slot']]['offset']+row['offset']
        assert disk[offset:offset+len(raw)]==raw and row['operation'] in ('LDI','LDIR')
        assert w['page_at_write']==0x14
    assert (reports/'ActionObjectStreamStorageVerification.json').read_bytes()==previous
    report=dict(passed=True,**result,original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(),cases_count=len(result['cases']),
        ReuseByte_address=0xA118,ReuseByte_write_cases=len(writes),
        written_values=sorted({w['value'] for w in writes}),
        writer_PCs=sorted({w['pc'] for w in writes}),
        source_addresses_and_all_copied_prefix_values_compared=True,
        existing_storage_report_sha256=sha256(previous).hexdigest(),existing_storage_report_preserved=True,
        copy_stopped_by_first_tail_write_or_full_return=True,
        normal_odd_ModelOffset_provenance_established=False,
        whole_game_and_all_record_ReuseByte_writers_exhausted=False,
        IRQ_executed=False,assembly_executed=False,native_execution=False)
    (reports/'ReuseByteModelCopyAliasesVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:report[k] for k in ('cases_count','ReuseByte_write_cases','written_values','writer_PCs')}))
    return report


def check_odd_copy_LinkFlags_writes():
    """Условные блочные писатели старшей тетрады LinkFlags, без утверждения естественного нечётного индекса."""
    from hashlib import sha256
    result=check_odd_entries_after_flight_boot(stop_at_record_tail=True,observe_link=True)
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    code={r['address']:r for region in flow if region['name']=='Action' for r in region['instructions']}
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    digest=sha256(disk).hexdigest()
    assert len(disk)==655360 and digest=='55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    # Проверка начальных байтов поля у 25 слотов и отдельного маркера по физическому ACTION.
    header=disk[17*16:18*16]
    action_base=(header[15]*16+header[14])*256
    initial=[]
    for index in range(26):
        offset=0x4100+64*index
        row=disk[action_base+offset:action_base+offset+64]
        assert len(row)==64 and int.from_bytes(row[:2],'little')==(0x8000 if index<25 else 0x8080)
        assert row[2:]==bytes(62)
        initial.append(dict(index=index,marker=index==25,LinkFlags=row[12]))
    writes=[]
    for case in result['cases']:
        event=case['first_record_LinkFlags_write']
        if event is None:
            continue
        row=code[event['pc']]
        assert row['operation'] in ('LDI','LDIR')
        header=disk[row['slot']*16:(row['slot']+1)*16]
        offset=(header[15]*16+header[14])*256+row['offset']
        raw=bytes.fromhex(row['hex'])
        assert disk[offset:offset+len(raw)]==raw
        assert event['address']==0xA10C and event['page_at_write']==0x14
        source_address=event['source_address']
        source_bank=(5 if source_address<0x8000 else 2 if source_address<0xC000 else event['page_at_write'] & 7) if source_address>=0x4000 else None
        writes.append(dict(index=case['index'],stream_source=case['source'],
                           writer_bank=2,writer_slot=row['slot'],writer_offset=row['offset'],
                           original_hex=row['hex'],operation=row['operation'],
                           target_bank=2,target_initial_slot=17,target_initial_offset=0x410C,
                           source_bank=source_bank,source_is_ROM=source_address<0x4000,**event))
    assert len(writes)==32 and all(r['value'] & 0xF0 for r in writes)
    assert next(r for r in writes if r['index']==0x8F)['value']==0x28
    result.update(passed=True,original_disk_sha256=digest,
        copies=len(result['cases']),conditional_LinkFlags_writes=writes,
        original_record_LinkFlags=initial,
        writer_PC_counts=dict(Counter(hex(r['pc']) for r in writes)),
        written_value_histogram=dict(Counter(hex(r['value']) for r in writes)),
        all_observed_LinkFlags_writes_have_nonzero_high_nibble=True,
        actual_store_PC_and_source_HL_captured=True,
        source_value_compared_with_prepared_snapshot_without_extra_observer_memory_reads=True,
        conclusions=['При заданных нечётных индексах исходный блочный копировщик способен вносить старшие биты в LinkFlags',
                     'Набор 17 квалифицированных адресных писателей не исчерпывает все условные писатели поля'],
        limitations=['Индексы принудительные, их естественное появление в нативной игре не доказано',
                     'TR-DOS при подготовке снимка подменён, аппаратные IRQ не исполняются',
                     'Каждая длинная копия остановлена после первой записи A127, последующий возврат и объектный проход в новой серии не исполняются',
                     'Не установлены полный граф писателей и отдельный игровой замысел старших битов',
                     'Сборка и нативная игра не выполнялись'])
    (ROOT/'Tools/Disasm/Reports/ActionOddCopyLinkFlagsVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return result


def check_odd_header_scale_domain():
    """Связь реального заголовка с допустимым локальным диапазоном масштаба."""
    from hashlib import sha256
    result=check_odd_entries_after_flight_boot(stop_at_record_tail=True,observe_link=True,observe_header=True)
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    digest=sha256(disk).hexdigest()
    assert len(disk)==655360 and digest=='55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    flow=json.loads((reports/'ControlFlow.json').read_bytes())
    code={r['address']:r for region in flow if region['name']=='Action' for r in region['instructions']}
    checked=[]
    for pc,row in code.items():
        if 0xAACC <= pc < 0xAAE2 or 0xE1B9 <= pc < 0xE1D1:
            header=disk[row['slot']*16:(row['slot']+1)*16]
            offset=(header[15]*16+header[14])*256+row['offset'];data=bytes.fromhex(row['hex'])
            assert disk[offset:offset+len(data)]==data
            checked.append(pc)
    assert code[0xE1C7]['operation'].startswith('JR ')
    admissible=[];overlapping=[];both=[]
    for case in result['cases']:
        header=case['header_read_before_copy'];h=header['exponent']
        skip=(6-h)&255
        target=(0xE1C9+(skip-256 if skip & 128 else skip)) & 65535
        header['computed_SizeSkip']=skip
        header['computed_first_JR_target']=target
        header['target_is_registered_instruction_start']=target in code
        header['containing_instruction']=next((dict(address=pc,operation=row['operation']) for pc,row in code.items()
            if pc<target<pc+len(bytes.fromhex(row['hex']))),None)
        if header['admissible_scale']:admissible.append(case['index'])
        if case['first_record_LinkFlags_write'] is not None:overlapping.append(case['index'])
        if header['admissible_scale'] and case['first_record_LinkFlags_write'] is not None:both.append(case['index'])
    special=next(c for c in result['cases'] if c['index']==0x8F)
    assert special['header_read_before_copy']['word']==0xC973
    assert not special['header_read_before_copy']['admissible_scale']
    assert admissible==[0x05,0x17,0xFB,0xFD] and not both
    admitted=[c for c in result['cases'] if c['index'] in admissible]
    maximum_admitted_bytes=max(c['predicted_bytes'] for c in admitted)
    admitted_candidate_aliases=[c['index'] for c in admitted if c['reached_candidate_list']]
    assert maximum_admitted_bytes==325 and admitted_candidate_aliases==[0x17]
    result.update(passed=True,original_disk_sha256=digest,
        header_and_scale_original_instructions_checked=checked,
        odd_indices_with_admissible_scale=admissible,
        odd_indices_overwriting_LinkFlags=overlapping,
        odd_indices_with_both_admissible_scale_and_LinkFlags_write=both,
        maximum_copy_bytes_among_admissible_odd_headers=maximum_admitted_bytes,
        admissible_odd_indices_overwriting_candidate_list=admitted_candidate_aliases,
        scale_execution_outside_H_1_to_6_performed=False,
        limitations=['Индексы принудительные, читается снимок перед вторым полётным кадром с подменой TR-DOS',
                     'Принадлежность H диапазону 1..6 не доказывает допустимость остальных полей и достижимость построителя',
                     'При H вне 1..6 код не выполняет явный отказ, это нарушение локального договора, а не доказательство пропуска',
                     'Масштабирование с недопустимым H и полный путь от записи до копировщика в новой серии не исполняются',
                     'IRQ, сборка и нативная игра не проверяются'])
    (reports/'ActionOddHeaderScaleDomainInspection.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return result


def check_odd_copy_ClassCode_writes():
    """Значения ClassCode, создаваемые условным переполнением копии до #A127."""
    from hashlib import sha256
    reports=ROOT/'Tools/Disasm/Reports'
    previous=(reports/'ActionOddCopyRecordTailVerification.json').read_bytes()
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    action=(ROOT/'Tools/Disasm/Extracted/Active/17_ACTION.C.bin').read_bytes()
    start=entries[17]['offset']
    assert action==disk[start:start+len(action)] and len(action)==0xA000
    result=check_odd_entries_after_flight_boot(stop_at_record_tail=True,observe_class=True)
    writes=[dict(index=row['index'],source=row['source'],write=row['first_record_ClassCode_write'])
            for row in result['cases'] if row['first_record_ClassCode_write'] is not None]
    aliases=json.loads((reports/'ObjectClearMaskPointerAliasesVerification.json').read_bytes())
    alias_classes=set(aliases['tail_alias_classes'])
    matches=[row for row in writes if row['write']['value'] in alias_classes]
    # Проверка реальных скопированных координат, класс сам по себе не гарантирует вход в FindIcon.
    from CheckControlsTextQueue import base_memory
    from CheckActionNoiseExit import ROM48
    from pathlib import Path
    rom=Path(ROM48).read_bytes()
    flow=json.loads((reports/'ControlFlow.json').read_bytes())
    code={row['address']:row['operation'] for region in flow if region['name']=='Controls'
          for row in region['instructions']}
    control_base=base_memory()
    checked=0
    for region in flow:
        if region['name']!='Controls':continue
        for row in region['instructions']:
            if 0xE4B7<=row['address']<0xE65D:
                raw=bytes.fromhex(row['hex']);start=entries[row['slot']]['offset']+row['offset']
                assert disk[start:start+len(raw)]==raw==bytes(control_base[row['address']:row['address']+len(raw)])
                checked+=1
    filter_profiles=[]
    for match,target_identity in ((m,t) for m in matches for t in (result['snapshot_TargetIdentity'],255)):
        case=next(row for row in result['cases'] if row['index']==match['index'])
        prefix=bytes.fromhex(case['first_record_written_prefix_hex'])
        assert len(prefix)==40 and prefix[0x12]==match['write']['value']
        memory=list(control_base)
        memory[:0x4000]=rom
        memory[0xA100:0xA128]=prefix
        memory[0xA140:0xA142]=[0x80,0x80]
        memory[0x9C2B]=target_identity
        memory[0xBFFE:0xC000]=[0xFF,0x3F]
        cpu=Simulator(memory,{'PC':0xE4B7,'SP':0xBFFE,'IX':0xA0C0,'IY':0x5C3A})
        visited=[];pointer_reads=[];glyph_reads=[];glyph_source=None
        for _ in range(3000):
            if cpu.registers[PC]==0x3FFF:break
            pc=cpu.registers[PC]
            hl=cpu.registers[6]*256+cpu.registers[7]
            if pc in (0xE606,0xE608):pointer_reads.append(dict(pc=pc,address=hl,value=memory[hl]))
            if pc==0xE60A:glyph_source=hl+cpu.registers[2]*256+cpu.registers[3]
            if code.get(pc)=='OR (HL)':glyph_reads.append(dict(pc=pc,address=hl,value=memory[hl]))
            visited.append(pc);cpu.run()
        else:raise AssertionError('Не завершён фильтр скопированной записи')
        assert 0xE606 in visited and 0xE608 in visited and cpu.registers[SP]==0xC000
        assert len(glyph_reads)==6 and [row['address'] for row in glyph_reads]==list(range(glyph_source,glyph_source+6))
        if target_identity!=255:
            assert [row['address'] for row in pointer_reads]==[0xE6BB,0xE6BC]
            assert [row['value'] for row in pointer_reads]==[0,0] and glyph_source==30
            assert [row['value'] for row in glyph_reads]==list(rom[30:36])
        else:assert [row['address'] for row in pointer_reads]==[0xE65F,0xE660]
        filter_profiles.append(dict(index=match['index'],ClassCode=prefix[0x12],
            TargetIdentity=target_identity,pointer_reads=pointer_reads,glyph_reads=glyph_reads,
            glyph_source=glyph_source,ROM_sha256=sha256(rom).hexdigest(),
            ViewPosition_X_High=prefix[0x1B],ViewPosition_Y_High=prefix[0x1D],
            ViewPosition_Depth_High=prefix[0x1F],visited_PC=visited,
            icon_pointer_read=True,next_record_is_fixture_end_marker=True,
            actual_partial_copy_prefix_used=True,post_copy_frame_or_projection_not_executed=True))
    report=dict(passed=True,**result,ClassCode_address=0xA112,ClassCode_writes=writes,
        original_disk_sha256=manifest['sha256'],original_ACTION_bytes_checked=len(action),
        original_object_pass_instructions_checked=checked,
        written_ClassCode_value_union=sorted({row['write']['value'] for row in writes}),
        MMASK_tail_alias_ClassCode_writes=matches,write_values_and_copy_prefix_compared=True,
        copied_prefix_filter_profiles=filter_profiles,
        previous_tail_report_sha256=sha256(previous).hexdigest(),previous_tail_report_preserved=True,
        object_pass_with_copied_prefix_executed=True,complete_DrawRadar_background_entry_executed=False,
        full_copy_then_next_frame_executed=False,natural_odd_indices_proved=False,
        IRQ_executed=False,assembly_executed=False,native_execution=False)
    assert (reports/'ActionOddCopyRecordTailVerification.json').read_bytes()==previous
    (reports/'ActionOddCopyClassCodeVerification.json').write_text(json.dumps(report,indent=2)+'\n','utf-8')
    print(json.dumps(dict(writes=len(writes),values=report['written_ClassCode_value_union'],
                         MMASK_alias_matches=matches),indent=2))
    return report


def check_odd_copy_player_boundary():
    """Полная копия #3D через маркер массива и физический PLAYER."""
    from hashlib import sha256
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    source=(ROOT/'Tools/Disasm/Extracted/Active/17_ACTION.C.bin').read_bytes()
    start=entries[17]['offset']
    assert len(source)==0xA000 and source==disk[start:start+len(source)]
    memory=TrackedStorage(out7ffd=0x10)
    put(memory,0x6000,source)
    boot=Simulator(memory,{'PC':0x6000,'SP':0x5FFF,'IY':0x5C3A})
    flight=trace_flight(['--frames','2'],boot_simulator=boot,save_reports=False)
    assert flight['reason']=='requested_frame_entries' and boot.registers[PC]==0xA85E
    memory.out7ffd(0x14)
    snapshot=bytes(memory[0:0x10000])
    pointer=snapshot[0x9E3D]|snapshot[0x9E3E]<<8
    raw,_,_=packet(snapshot,pointer)
    assert pointer==0x82CE and len(raw)==2372
    destination=0x9F1C;end=destination+len(raw)
    assert end==0xA860 and pointer+len(raw)<=destination
    memory.out7ffd(0x10)
    put(memory,0x5FFE,(0xFF,0x3F))
    before=[bytes(bank) for bank in memory.banks]
    memory.targets=set(range(destination,end));memory.written=set();memory.old_reads=[];memory.writes=[]
    cpu=Simulator(memory,{'PC':0xAAE2,'SP':0x5FFE,'HL':0x3D},config={'fast_ldir':False})
    ports=PortTrace(cpu);cpu.set_tracer(ports)
    code={row['address']:row for region in json.loads((reports/'ControlFlow.json').read_bytes())
          if region['name']=='Action' for row in region['instructions']}
    observed=[];checked=set();memory.recording=True
    watched={0xA740,0xA741,0xA78D,0xA78E,0xA791,0xA792,0xA793}
    for _ in range(30000):
        pc=cpu.registers[PC]
        if pc==0x3FFF:break
        row=code[pc];encoded=bytes.fromhex(row['hex'])
        original=entries[row['slot']]['offset']+row['offset']
        assert bytes(memory[pc:pc+len(encoded)])==encoded==disk[original:original+len(encoded)]
        checked.add(pc);previous=len(memory.writes)
        cpu.run()
        for bank,offset,value in memory.writes[previous:]:
            address=offset+0x8000
            if bank==2 and address in watched:observed.append(dict(pc=pc,address=address,value=value))
    else:raise AssertionError('Не завершена полная копия #3D')
    memory.recording=False
    assert cpu.registers[SP]==0x6000 and memory.o7ffd==0x10
    assert ports.writes==[(0x7FFD,0x14),(0x7FFD,0x10)]
    actual=[(offset+0x8000,value) for bank,offset,value in memory.writes if bank==2]
    assert actual==list(enumerate(raw,destination))
    assert memory.written==memory.targets and not memory.old_reads
    expected=[bytearray(bank) for bank in before]
    expected[2][destination-0x8000:end-0x8000]=raw
    # За пределами четырёх временных байтов стека сравниваются все восемь банков.
    expected[5][0x1FFA:0x1FFE]=memory.banks[5][0x1FFA:0x1FFE]
    assert all(bytes(expected[bank])==bytes(memory.banks[bank]) for bank in range(8))
    assert {row['address'] for row in observed}==watched and len(observed)==len(watched)
    assert snapshot[0xA740:0xA742]==b'\x80\x80'
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],snapshot_frame_entry=2,
        forced_ModelOffset=0x3D,original_pointer_table_unchanged=True,source=pointer,
        copy_bytes=len(raw),copy_end_exclusive=end,original_instruction_sites_checked=len(checked),
        watched_writes=observed,marker_before_hex=snapshot[0xA740:0xA742].hex(),
        marker_after_hex=bytes(memory[0xA740:0xA742]).hex(),
        player_before_hex=snapshot[0xA780:0xA795].hex(),player_after_hex=bytes(memory[0xA780:0xA795]).hex(),
        full_RAM_except_temporary_stack_compared=True,all_copy_writes_ordered_and_compared=True,
        marker_or_PLAYER_not_modified_in_fixture=True,copy_returned=True,
        natural_odd_index_reachability_proved=False,subsequent_frame_or_allocator_executed=False,
        trdos_stub=True,assembly_executed=False,IRQ_executed=False,native_execution=False)
    (reports/'ActionOddCopyPlayerBoundaryVerification.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))
    return report


def check_complete_odd_copy_radar_pass(observe_link_gate=False,copy_from_model_reader=False):
    """Полная условная копия #8F и объектный проход в тех же восьми банках RAM."""
    assert not copy_from_model_reader or observe_link_gate
    from hashlib import sha256
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    memory=(RecordTailStorage if observe_link_gate else TrackedStorage)(out7ffd=0x10)
    source=(ROOT/'Tools/Disasm/Extracted/Active/17_ACTION.C.bin').read_bytes()
    source_start=entries[17]['offset']
    assert source==disk[source_start:source_start+0xA000] and len(source)==0xA000
    put(memory,0x6000,source)
    boot=Simulator(memory,{'PC':0x6000,'SP':0x5FFF,'IY':0x5C3A})
    flight=trace_flight(['--frames','2'],boot_simulator=boot,save_reports=False)
    assert flight['reason']=='requested_frame_entries' and boot.registers[PC]==0xA85E
    memory.out7ffd(0x14)
    snapshot=bytes(memory[0:0x10000]);table=snapshot[0x9E00:0x9F00]
    pointer=snapshot[0x9E8F]|snapshot[0x9E90]<<8
    raw,_,_=packet(snapshot,pointer)
    assert pointer==0x64CF and len(raw)==652
    memory.out7ffd(0x10)
    put(memory,0x5FFE,(0xFF,0x3F))
    caller_preparation=None
    caller_code={}
    if copy_from_model_reader:
        # Подготовка только глобального байта индекса, входной L сделан отличным от него.
        caller_preparation=dict(variable=0x9B8E,previous=memory[0x9B8E],prepared=0x8F,input_HL=0x5A17)
        put(memory,0x9B8E,(0x8F,))
        caller_flow=json.loads((reports/'ControlFlow.json').read_bytes())
        caller_code={r['address']:r for region in caller_flow if region['name']=='Action' for r in region['instructions']
                     if r['address'] in (0xD5C9,0xD5CC,0xD5CD)}
        assert {pc:r['operation'] for pc,r in caller_code.items()}=={
            0xD5C9:'LD A,(#9B8E)',0xD5CC:'LD L,A',0xD5CD:'CALL #AAE2'}
        for pc,row in caller_code.items():
            data=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
            assert bytes(memory[pc:pc+len(data)])==data==disk[offset:offset+len(data)]
    before=[bytes(bank) for bank in memory.banks]
    memory.targets=set(range(0x9F1C,0x9F1C+len(raw)))
    memory.written=set();memory.old_reads=[];memory.writes=[];memory.recording=True
    cpu=Simulator(memory,{'PC':0xD5C9 if copy_from_model_reader else 0xAAE2,'SP':0x5FFE,
                          'HL':0x5A17 if copy_from_model_reader else 0x8F},config={'fast_ldir':False})
    if observe_link_gate:
        memory.observe_link=True
        memory.registers=cpu.registers
    ports=PortTrace(cpu);cpu.set_tracer(ports)
    return_pc=0xD5D0 if copy_from_model_reader else 0x3FFF
    caller_path=[];copier_input=None
    for _ in range(10000):
        pc=cpu.registers[PC]
        if pc==return_pc:break
        if copy_from_model_reader:
            if pc in caller_code:caller_path.append(pc)
            if pc==0xAAE2:
                copier_input=dict(L=cpu.registers[L],H=cpu.registers[6],SP=cpu.registers[SP],
                                  return_word=int.from_bytes(bytes(memory[0x5FFC:0x5FFE]),'little'))
                assert copier_input==dict(L=0x8F,H=0x5A,SP=0x5FFC,return_word=0xD5D0)
        cpu.run()
    else:raise AssertionError('Не вернулась полная копия #8F')
    memory.recording=False
    assert cpu.registers[SP]==(0x5FFE if copy_from_model_reader else 0x6000) and memory.o7ffd==0x10
    if copy_from_model_reader:
        assert caller_path==[0xD5C9,0xD5CC,0xD5CD] and copier_input is not None
    assert ports.writes==[(0x7FFD,0x14),(0x7FFD,0x10)]
    assert bytes(memory[0x9F1C:0xA1A8])==raw and not memory.old_reads
    assert memory.written==memory.targets and bytes(memory[0x9E00:0x9F00])==table
    # За пределами копии и её временного стека состояние всех физических банков сохраняется.
    for bank in range(8):
        for offset,(old,new) in enumerate(zip(before[bank],memory.banks[bank])):
            if old!=new:assert (bank==2 and 0x1F1C<=offset<0x21A8) or (bank==5 and 0x1FF8<=offset<0x2000)
    link_gate=None
    if observe_link_gate:
        # Проверка соединённого писателя и читателя без замены повреждённых полей записи.
        assert memory.link_write is not None
        assert memory.link_write['value']==memory[0xA10C]==0x28
        assert memory.link_write['pc']==0xAB0E and memory.link_write['source_address']==0x66BF
        after_copy=[bytes(bank) for bank in memory.banks]
        action_flow=json.loads((reports/'ControlFlow.json').read_bytes())
        action_code={r['address']:r for region in action_flow if region['name']=='Action' for r in region['instructions']}
        probe=Simulator(memory,{'PC':0xF759,'SP':0x5FFE,'IX':0xA100,'IY':0x5C3A})
        path=[];loaded=None
        for _ in range(16):
            pc=probe.registers[PC]
            if pc==0xF76A:break
            row=action_code[pc];data=bytes.fromhex(row['hex'])
            original_offset=entries[row['slot']]['offset']+row['offset']
            assert bytes(memory[pc:pc+len(data)])==data==disk[original_offset:original_offset+len(data)]
            path.append(pc)
            probe.run()
            if pc==0xF759:
                assert row['operation']=='LD A,(IX+#0C)'
                loaded=probe.registers[A]
                assert loaded==0x28
        else:raise AssertionError('Читатель не достиг границы сравнения ClassCode')
        assert loaded==0x28 and probe.registers[A]==memory[0xA112]==0x2F
        assert probe.registers[SP]==0x5FFE
        assert all(bytes(bank)==old for bank,old in zip(memory.banks,after_copy))
        assert 0xF7C6 not in path and 0xF843 not in path
        writer=action_code[memory.link_write['pc']]
        writer_raw=bytes.fromhex(writer['hex'])
        writer_offset=entries[writer['slot']]['offset']+writer['offset']
        assert bytes(memory[writer['address']:writer['address']+len(writer_raw)])==writer_raw==disk[writer_offset:writer_offset+len(writer_raw)]
        link_gate=dict(copy_input_L=0x8F,record_ModelOffset_not_patched_to_prepare_call=True,
                       copy_write=memory.link_write,copy_writer_bank=2,copy_source_bank=5,
                       target_LinkFlags_bank=2,reader_entry=0xF759,reader_code_bank=0,
                       reader_loaded_LinkFlags=loaded,ClassCode=memory[0xA112],
                       executed_PC_path=path,stop_PC=probe.registers[PC],
                       final_AF=probe.registers[A]*256+probe.registers[1],
                       whole_RAM_unchanged_by_reader_prefix=True,
                       same_eight_bank_memory_used=True,record_fields_not_replaced_after_copy=True,
                       reader_entry_and_IX_prepared=True,
                       full_UpdateObjects_parent_or_state_handler_executed=False)
    identity=memory[0x9C2B]
    assert identity==0xFE and memory[0xA112]==0x2F
    classes=[memory[0xA112+64*i] for i in range(26)]
    memory.out7ffd(0x11)
    flow=json.loads((reports/'ControlFlow.json').read_bytes())
    code={row['address']:row for region in flow if region['name']=='Controls' for row in region['instructions']}
    checked=0
    for address,row in code.items():
        if 0xE4B7<=address<0xE65D:
            encoded=bytes.fromhex(row['hex'])
            original=entries[row['slot']]['offset']+row['offset']
            assert bytes(memory[address:address+len(encoded)])==encoded==disk[original:original+len(encoded)]
            checked+=1
    put(memory,0x5FFE,(0xFF,0x3F))
    cpu=Simulator(memory,{'PC':0xE4B7,'SP':0x5FFE,'IX':0xA0C0,'IY':0x5C3A})
    pointers=[];glyph_reads=[]
    for count in range(30000):
        pc=cpu.registers[PC]
        if pc==0x3FFF:break
        hl=cpu.registers[6]*256+cpu.registers[7]
        record=cpu.registers[8]*256+cpu.registers[9]
        if pc in (0xE606,0xE608):pointers.append(dict(pc=pc,record=record,address=hl,value=memory[hl]))
        if code[pc]['operation']=='OR (HL)':glyph_reads.append(dict(pc=pc,record=record,address=hl,value=memory[hl]))
        cpu.run()
    else:raise AssertionError('Не завершён объектный проход после полной копии')
    assert cpu.registers[SP]==0x6000
    assert [row['address'] for row in pointers if row['record']==0xA100]==[0xE6BB,0xE6BC]
    first=[row for row in glyph_reads if row['record']==0xA100]
    assert [row['address'] for row in first]==list(range(30,36))
    assert [memory[0xA112+64*i] for i in range(26)]==classes
    report=dict(passed=True,forced_ModelOffset=0x8F,snapshot_frame_entry=2,
        original_disk_sha256=manifest['sha256'],original_ACTION_bytes_checked=len(source),
        copy_source=pointer,copy_bytes=len(raw),copy_end_exclusive=0xA1A8,
        source_packet_and_all_copy_bytes_compared=True,all_eight_banks_outside_copy_and_stack_unchanged=True,
        original_pointer_table_unchanged=True,copy_returned_with_original_bank=True,
        snapshot_TargetIdentity=identity,ClassCode_values_after_copy=classes,
        object_pass_original_instructions_checked=checked,pointer_reads=pointers,glyph_reads=glyph_reads,
        final_record=cpu.registers[8]*256+cpu.registers[9],object_pass_instructions=count,
        selected_ROM_sha256=sha256(bytes(memory[0:0x4000])).hexdigest(),
        same_eight_bank_memory_used=True,record_coordinates_or_class_not_replaced_after_copy=True,
        object_pass_entry_and_bank_selection_prepared=True,full_DrawRadar_background_executed=False,
        next_game_frame_executed=False,natural_odd_ModelOffset_proved=False,
        TRDOS_substituted=True,IRQ_executed=False,assembly_executed=False,native_execution=False)
    report_name='ActionCompleteOddCopyRadarVerification.json'
    if observe_link_gate:
        report['LinkFlags_reader_after_full_copy']=link_gate
        report_name='ActionCompleteOddCopyLinkGateVerification.json'
    if copy_from_model_reader:
        report['model_reader_to_copy']=dict(preparation=caller_preparation,caller_path=caller_path,
            copier_input=copier_input,actual_return_PC=return_pc,actual_return_SP=0x5FFE,
            caller_disk_slot=caller_code[0xD5C9]['slot'],caller_disk_offset=caller_code[0xD5C9]['offset'],
            caller_original_hex=''.join(caller_code[pc]['hex'] for pc in caller_path),
            caller_bank_before_and_after=0,caller_return_continuation_not_executed=True,
            variable_origin_in_native_game_not_proved=True)
        report_name='ActionModelReaderOddCopyLinkGateVerification.json'
    (reports/report_name).write_text(json.dumps(report,indent=2)+'\n','utf-8')
    print(json.dumps(dict(copy_bytes=len(raw),pointer_reads=pointers,glyph_reads=first,
                         final_record=report['final_record']),indent=2))
    return report


def check_first_record_tail_boundary():
    """Принудительные нечётные указатели до первого байта хвоста Record00, без продолжения повреждения данных."""
    from hashlib import sha256
    reports=ROOT/'Tools/Disasm/Reports'
    previous=(reports/'ActionObjectStreamStorageVerification.json').read_bytes()
    result=check_odd_entries_after_flight_boot(stop_at_record_tail=True)
    cases=result['cases']
    tail_cases=[row for row in cases if row['stopped_at_first_record_tail_byte']]
    assert len(cases)==128 and tail_cases
    assert all(row['checked_bytes']==524 and row['first_record_bytes_written']==40 for row in tail_cases)
    flow=json.loads((reports/'ControlFlow.json').read_bytes())
    code={row['address']:row for region in flow if region['name']=='Action' for row in region['instructions']}
    writer_counts=Counter(row['first_tail_write']['pc'] for row in tail_cases)
    original=flat_action()
    for pc in writer_counts:
        row=code[pc];raw=bytes.fromhex(row['hex'])
        assert row['operation'] in ('LDI','LDIR') and bytes(original[pc:pc+len(raw)])==raw
    assert (reports/'ActionObjectStreamStorageVerification.json').read_bytes()==previous
    report=dict(passed=True,**result,first_record=0xA100,first_tail_field=0xA127,
        first_tail_field_name='Record00.Unknown27',case_count=len(cases),
        reached_first_record_cases=sum(row['reached_first_record'] for row in cases),
        reached_first_record_tail_cases=len(tail_cases),
        first_tail_writer_counts={f'{pc:04X}':count for pc,count in sorted(writer_counts.items())},
        stopped_immediately_after_first_tail_write=True,
        copied_prefix_values_and_write_order_compared=True,source_destination_and_stack_disjoint_checked=True,
        original_copy_instructions_and_bank_switches_executed=True,
        previous_storage_report_sha256=sha256(previous).hexdigest(),previous_storage_report_preserved=True,
        all_other_record_tails_or_whole_game_paths_proved=False,
        original_tail_game_semantics_established=False,
        IRQ_executed=False,assembly_executed=False,native_execution=False)
    (reports/'ActionOddCopyRecordTailVerification.json').write_text(json.dumps(report,indent=2)+'\n','utf-8')
    print(json.dumps({key:value for key,value in report.items() if key!='cases'},indent=2))
    return report


def check_physical_model_offsets(flat):
    def word(address):
        return flat[address] | flat[address + 1] << 8

    template_start, template_end = SPAWN_TABLES[0][:2]
    choice_start, choice_end = SPAWN_TABLES[1][:2]
    templates = [word(template_start + 2 * seed) for seed in range(16)]
    choices = [word(choice_start + 2 * code) for code in range(9)]
    assert all(template_start + 32 <= row < template_end - 7 for row in templates)
    assert all(choice_start + 18 <= row <= choice_end - 16 for row in choices)
    values = dict(initial_records=[flat[record + 6] for record in range(0xA100, 0xA740, 64)],
                  template_rows=[flat[row + 6] for row in templates],
                  class_choices=[flat[row + 2 * variant] for row in choices for variant in range(8)])
    assert all(value & 1 == 0 for group in values.values() for value in group)
    return dict(source_counts={name: len(group) for name, group in values.items()},
                distinct_values={name: sorted(set(group)) for name, group in values.items()},
                all_source_bytes_even=True, other_runtime_writers_proved=False)


def main():
    previous=json.loads((ROOT/'Tools/Disasm/Reports/ActionObjectCopyVerification.json').read_text('utf-8'))
    assert previous['passed']
    flat=flat_action();objects=(ROOT/'Tools/Disasm/Extracted/Active/24_OBJECT3D.C.bin').read_bytes()
    banks=[bytearray([160+i]*16384) for i in range(8)]
    banks[5],banks[2],banks[0]=bytearray(flat[0x4000:0x8000]),bytearray(flat[0x8000:0xC000]),bytearray(flat[0xC000:])
    banks[4][:len(objects)]=objects
    memory=TrackedStorage(banks=banks,out7ffd=16);baseline=[bytearray(b) for b in banks]
    simulator=Simulator(memory);counts=Counter();union=set();lengths={}
    for index in range(0,256,2):
        pointer=flat[0x9E00+index]+256*flat[0x9E01+index]
        data,_,_=packet(objects,pointer-0xC000);lengths[index]=len(data)
        for pattern in (None,0,255,165):
            memory.recording=False
            for bank in range(8):memory.banks[bank][:]=baseline[bank]
            memory.out7ffd(16)
            if pattern is not None:
                for address in range(0x9F1C,0xA00A):memory[address]=pattern
            memory[0xBFFE],memory[0xBFFF]=255,63
            initial=get_registers({'PC':0xAAE2,'SP':0xBFFE,'AF':0xA55A,'HL':0x1300|index,'DE':0x2468,'BC':0x369C,
                '^AF':0xDEF0,'^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC,'IX':0xABCD,'IY':0x5C3A},None,False)
            memory.targets=set(range(0x9F1C,0x9F1C+len(data)));memory.written=set();memory.old_reads=[]
            simulator.registers[:]=initial;trace=PortTrace(simulator);simulator.set_tracer(trace)
            memory.writes=[];memory.recording=True
            simulator.run(start=0xAAE2,stop=0x3FFF);memory.recording=False
            assert not memory.old_reads,(index,pattern,memory.old_reads)
            assert memory.written==memory.targets,(index,pattern)
            assert bytes(memory[0x9F1C:0x9F1C+len(data)])==data
            assert trace.writes==[(0x7FFD,20),(0x7FFD,16)] and memory.o7ffd==16
            union.update(memory.written);counts[str(pattern)]+=1
    assert union==set(range(0x9F1C,0xA00A)) and max(lengths.values())==238
    extended = check_extended_original_copies(flat, objects, baseline)
    physical = check_physical_model_offsets(flat)
    result=dict(passed=True,total_cases=counts.total(),profiles=dict(counts),all_128_original_even_pointer_entries=True,
        actual_original_copy_and_bank_switching_executed=True,buffer_start=0x9F1C,maximum_original_copy_bytes=238,
        maximum_original_end_exclusive=0xA00A,read_of_initial_byte_before_first_write=False,
        generated_or_copied_values_not_serialized=True,original_buffer_bytes_preserved=True,
        extended_original_copies=extended,
        odd_snapshot=check_odd_entries_after_flight_boot(),
        physical_model_offsets=physical,
        indexed_model_writers=check_indexed_model_writers(physical, lengths),
        flight_model_offsets=check_model_offsets_during_flight(),
        storage_capacity_for_arbitrary_streams_proved=False,first_reads_in_arbitrary_other_phases_proved=False,
        subsequent_render_consumers_executed_in_this_test=False,assembly_executed=False,irq_executed=False,native_execution=False)
    target=ROOT/'Tools/Disasm/Reports/ActionObjectStreamStorageVerification.json'
    temporary=target.with_suffix('.json.tmp');temporary.write_text(json.dumps(result,indent=2)+'\n','utf-8');temporary.replace(target)
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
