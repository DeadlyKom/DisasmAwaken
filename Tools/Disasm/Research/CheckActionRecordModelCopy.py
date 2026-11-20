"""Связанный путь от подготовленной записи до копии, без подмены очереди.

Документация: Docs/ActionObjectStreamStorage.md.
"""
from hashlib import sha256
import json

from CheckActionObjectStreamStorage import ROOT, TrackedStorage, Simulator, trace_flight, put, PortTrace, PC, SP, packet


class IndexTraceMemory(TrackedStorage):
    registers = None
    track_index = False
    index_stores = None
    watch_queue = False
    queue_writes = None

    def __setitem__(self, address, value):
        if self.watch_queue and 0x8F00 <= address < 0x8F0E:
            self.queue_writes.append(dict(pc=self.registers[PC],address=address,
                old=super().__getitem__(address),value=value,SP=self.registers[SP],page=self.o7ffd))
        if self.track_index and self.registers is not None and address == 0x9B8E:
            self.index_stores.append(dict(pc=self.registers[PC], value=value,
                                         HL=self.registers[6]*256+self.registers[7],
                                         SP=self.registers[SP], page=self.o7ffd))
        super().__setitem__(address, value)


def inspect(observe_candidate_gate=False, continue_renderer=False):
    assert not (observe_candidate_gate and continue_renderer)
    # Проверка источника перед штатной модельной инициализацией.
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    digest = sha256(disk).hexdigest()
    assert len(disk) == 655360
    assert digest == '55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    entry = disk[17*16:18*16]
    start = (entry[15]*16+entry[14])*256
    source = (ROOT/'Tools/Disasm/Extracted/Active/17_ACTION.C.bin').read_bytes()
    assert len(source) == 0xA000 and source == disk[start:start+len(source)]
    ready = TrackedStorage(out7ffd=0x10)
    put(ready,0x6000,source)
    boot = Simulator(ready,{'PC':0x6000,'SP':0x5FFF,'IY':0x5C3A})
    flight = trace_flight(['--frames','2'],boot_simulator=boot,save_reports=False)
    assert flight['reason'] == 'requested_frame_entries' and boot.registers[PC] == 0xA85E
    flow = json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    code = {r['address']:r for region in flow if region['name'] == 'Action' for r in region['instructions']}
    functions = json.loads((ROOT/'Tools/Disasm/Reports/Functions.json').read_bytes())
    insert, = [r['address'] for r in functions if r['region'] == 'Action' and r['name'] == 'InsertRenderQueue']
    read_queue, = [r['address'] for r in functions if r['region'] == 'Action' and r['name'] == 'ReadRenderQueue']
    producer, = [pc for pc,row in code.items() if 0xE0E4 <= pc < 0xE12D and row['operation'] == 'LD (#9B8E),A']
    profiles = []
    for model in (0x16,0x17):
        memory = IndexTraceMemory(banks=[bytearray(bank) for bank in ready.banks],out7ffd=0x10)
        memory.recording = False
        initial_index = memory[0x9B8E]
        pointer_table = bytes(memory[0x9E00:0x9F00])
        fixture = bytes.fromhex('000000000020')+bytes((model,0,0,0))
        # Подготовка только первой записи и внешнего возврата, матрица и очередь берутся из живого снимка.
        put(memory,0xA100,fixture)
        put(memory,0x5FFE,(255,63))
        cpu = Simulator(memory,{'PC':0xE020,'SP':0x5FFE,'IX':0xA100,'IY':0x5C3A},config={'fast_ldir':False})
        memory.registers = cpu.registers
        memory.index_stores = []
        memory.track_index = True
        ports = PortTrace(cpu)
        cpu.set_tracer(ports)
        events = [];headers = [];copy_started = False;copy_input = None
        stage_addresses = {0xE020,0xE1B9,insert,read_queue,0xD5C9,0xAAE2,0xD5D0}
        for count in range(100000):
            r = cpu.registers;pc = r[PC]
            if pc in stage_addresses and memory.o7ffd & 7 == 0:
                events.append(dict(pc=pc,SP=r[SP],page=memory.o7ffd))
            if pc == 0xE1B9:
                headers.append(dict(index=memory[0x9B8E],HL=r[6]*256+r[7]))
                assert 1 <= r[6] <= 6
            if pc == 0xD5C9:
                assert not copy_started and memory[0x9B8E] == model
                assert bytes(memory[0xA100:0xA10A]) == fixture
                assert bytes(memory[0x9E00:0x9F00]) == pointer_table
                for checked in (0xD5C9,0xD5CC,0xD5CD):
                    row = code[checked];raw = bytes.fromhex(row['hex'])
                    disk_header = disk[row['slot']*16:(row['slot']+1)*16]
                    offset = (disk_header[15]*16+disk_header[14])*256+row['offset']
                    assert bytes(memory[checked:checked+len(raw)]) == raw == disk[offset:offset+len(raw)]
                # Чтение независимого ожидаемого потока без переключения фактической страницы CPU.
                view = bytes(memory[0:0xC000])+bytes(memory.banks[4])
                pointer = view[0x9E00+model] | view[0x9E00+((model+1)&255)] << 8
                expected,_,_ = packet(view,pointer)
                assert len(headers) == 1 and headers[0] == dict(index=model,HL=int.from_bytes(expected[:2],'little'))
                caller_sp = r[SP]
                assert pointer+len(expected) <= 0x9F1C or pointer >= 0x9F1C+len(expected)
                assert pointer+len(expected) <= caller_sp-6 or pointer >= caller_sp
                before = [bytes(bank) for bank in memory.banks]
                memory.targets = set(range(0x9F1C,0x9F1C+len(expected)))
                memory.written = set();memory.old_reads = [];memory.writes = []
                port_start = len(ports.writes)
                memory.recording = True;copy_started = True
            if pc == 0xAAE2 and copy_started:
                copy_input = dict(L=r[7],SP=r[SP],return_word=int.from_bytes(bytes(memory[r[SP]:r[SP]+2]),'little'))
                assert copy_input == dict(L=model,SP=caller_sp-2,return_word=0xD5D0)
            if pc == 0xD5D0 and copy_started:
                break
            assert pc != 0x3FFF, ('Копия не достигнута',model,events)
            cpu.run()
        else:
            raise AssertionError(('Путь не завершился в пределах проверки',model))
        memory.recording = False
        assert copy_input is not None and r[SP] == caller_sp and memory.o7ffd == 0x10
        assert ports.writes[port_start:] == [(0x7FFD,0x14),(0x7FFD,0x10)]
        assert memory.written == memory.targets and not memory.old_reads
        stores = [(offset+0x8000,value) for bank,offset,value in memory.writes
                  if bank == 2 and offset+0x8000 in memory.targets]
        assert stores == list(enumerate(expected,0x9F1C))
        assert bytes(memory[0x9F1C:0x9F1C+len(expected)]) == expected
        for bank in range(8):
            for offset,(old,new) in enumerate(zip(before[bank],memory.banks[bank])):
                if old != new:
                    logical = offset+(0x4000 if bank == 5 else 0x8000 if bank == 2 else 0)
                    assert (bank == 2 and logical in memory.targets) or (bank == 5 and caller_sp-6 <= logical < caller_sp)
        produced = [e for e in memory.index_stores if e['pc'] == producer]
        assert len(produced) == 1 and produced[0]['value'] == model
        assert produced[0]['HL'] == model and produced[0]['SP'] == 0xA108
        assert code[0xE4BB]['operation'] == 'LD (#9B8D),HL'
        restored = [e for e in memory.index_stores if e['pc'] == 0xE4BB]
        assert len(restored) == 1 and restored[0]['HL'] == (model << 8) | 1
        positions = [e['pc'] for e in events]
        assert insert in positions and read_queue in positions
        assert positions.index(insert) < positions.index(read_queue) < positions.index(0xD5C9)
        profiles.append(dict(record=0xA100,prepared_model=model,prepared_first_ten_bytes=fixture.hex(),
            prepared_coordinates=[0,0,0x2000],initial_global_ModelByteOffset=initial_index,
            global_index_and_queue_not_patched=True,model_index_stores=memory.index_stores,
            header=headers[0],stage_events=events,CPU_instructions=count,
            copy_source=pointer,copy_bytes=len(expected),copy_end_exclusive=0x9F1C+len(expected),
            copy_input=copy_input,actual_return_PC=r[PC],actual_return_SP=r[SP],
            copy_store_sequence_compared=True,all_banks_outside_copy_and_temporary_stack_unchanged=True,
            writes_from_candidate_list_start=[dict(address=a,value=v) for a,v in stores if a >= 0xA01C],
            changed_bytes_from_candidate_list_start=[dict(address=a,old=before[2][a-0x8000],new=v)
                for a,v in stores if a >= 0xA01C and before[2][a-0x8000] != v],
            restored_HeaderWord0=restored[0]['HL'],
            continuation_D5D0_not_executed=True))
        if continue_renderer:
            # Продолжение того же CPU после настоящего RET копировщика, без подготовки нового входа.
            list_after_copy = bytes(memory[0xA01C:0xA027])
            queue_before = bytes(memory[0x8F00:0x8F0E])
            memory.queue_writes = []
            memory.watch_queue = True
            stage_hits = []
            queue_selection = None
            boundaries = {row['address']:row['name'] for row in functions if row['region'] == 'Action'
                          and row['name'] in ('ClassifyProjectedVertices','RenderInsideRecords',
                                             'RenderClippedRecords','SelectRenderQueueNode')}
            for continuation_count in range(1000000):
                pc = r[PC]
                if pc == 0x3FFF:
                    stop_reason = 'renderer_return'
                    break
                # Проверка реального выбора следующего узла после записи в используемое поле.
                if pc == 0xE4FF and any(e['address'] not in (0x8F01,0x8F02) for e in memory.queue_writes):
                    queue_selection = dict(pc=pc,A=r[0],HL=r[6]*256+r[7],SP=r[SP])
                if pc == 0xE4B1 and queue_selection is not None:
                    stop_reason = 'corrupted_next_node_selected'
                    break
                if pc in boundaries and memory.o7ffd & 7 == 0:
                    stage_hits.append(dict(pc=pc,name=boundaries[pc],SP=r[SP]))
                cpu.run()
            else:
                raise AssertionError(('Лимит шагов без возврата или повторного выбора узла',model,r[PC],r[SP]))
            memory.watch_queue = False
            assert memory.o7ffd == 0x10
            if stop_reason == 'renderer_return':
                assert r[SP] == 0x6000
            else:
                assert queue_before[0] == 1
                assert queue_selection == dict(pc=0xE4FF,A=memory[0x8F00],HL=0x8F00,SP=0x5FFE)
                assert queue_selection['A'] != 1
                assert r[6]*256+r[7] == 0x8F00+queue_selection['A'] and r[SP] == 0x5FFE
                assert all(code[e['pc']]['operation'] in ('PUSH HL','PUSH DE') for e in memory.queue_writes)
            assert bytes(memory[0xA100:0xA10A]) == fixture
            assert bytes(memory[0xA01C:0xA027]) == list_after_copy
            profiles[-1]['renderer_continuation'] = dict(entry=0xD5D0,stage_hits=stage_hits,
                instructions=continuation_count,stop_reason=stop_reason,stop_PC=r[PC],stop_SP=r[SP],
                stop_HL=r[6]*256+r[7],page=memory.o7ffd,
                queue_before=queue_before.hex(),queue_after=bytes(memory[0x8F00:0x8F0E]).hex(),
                first_queue_writes=memory.queue_writes,queue_selection=queue_selection,
                no_additional_input_preparation=True,first_ten_record_bytes_preserved=True,
                candidate_list_before=list_after_copy.hex(),candidate_list_after=bytes(memory[0xA01C:0xA027]).hex(),
                next_game_frame_not_executed=True)
            profiles[-1]['continuation_D5D0_not_executed'] = False
        if observe_candidate_gate:
            # Проверка реального потребителя на той же RAM, класс и список не подменяются.
            class_code = memory[0xA10A]
            cursor = 0xA01C
            scanned = []
            if class_code in (0,4,5,8,1,9):
                while memory[cursor] == 0xFF:
                    scanned.append(dict(address=cursor,value=memory[cursor]))
                    cursor += 1
                    assert cursor < 0x10000
                scanned.append(dict(address=cursor,value=memory[cursor]))
                expected_a = 0xFE if memory[cursor] == 0xFE else memory[cursor]+1
                expected_z = memory[cursor] == 0xFE
                expected_hl = cursor
            else:
                expected_a,expected_z,expected_hl = 0,True,0x5A17
            # Подготовка только входа отдельного читателя и внешнего возврата.
            put(memory,0x5FFE,(255,63))
            baseline = [bytes(bank) for bank in memory.banks]
            gate = Simulator(memory,{'PC':0xEA15,'SP':0x5FFE,'IX':0xA100,
                                    'IY':0x5C3A,'HL':0x5A17},config={'fast_ldir':False})
            gate_reads = []
            for gate_count in range(10000):
                gr = gate.registers
                if gr[PC] == 0x3FFF:
                    break
                # Проверка исходных байтов каждой исполненной инструкции до её выполнения.
                row = code[gr[PC]]
                raw = bytes.fromhex(row['hex'])
                assert bytes(memory[gr[PC]:gr[PC]+len(raw)]) == raw
                if row['operation'] == 'LD A,(HL)':
                    address = gr[6]*256+gr[7]
                    gate_reads.append(dict(address=address,value=memory[address]))
                gate.run()
            else:
                raise AssertionError('Читатель списка не вернулся')
            assert gate_reads == scanned
            assert (gr[0],bool(gr[1]&0x40),gr[6]*256+gr[7]) == (expected_a,expected_z,expected_hl)
            assert gr[SP] == 0x6000 and memory.o7ffd == 0x10
            for bank in range(8):
                for offset,(old,new) in enumerate(zip(baseline[bank],memory.banks[bank])):
                    assert old == new or (bank == 5 and 0x1FFC <= offset < 0x1FFE)
            profiles[-1]['candidate_gate'] = dict(entry=0xEA15,class_code=class_code,
                class_and_list_not_patched=True,reads=gate_reads,A=gr[0],Z=bool(gr[1]&0x40),
                HL=gr[6]*256+gr[7],SP=gr[SP],instructions=gate_count,
                all_banks_outside_temporary_stack_unchanged=True,
                separate_reader_call_not_game_frame_continuation=True)
    assert [p['copy_bytes'] for p in profiles] == [63,325]
    assert [len(p['writes_from_candidate_list_start']) for p in profiles] == [0,69]
    result = dict(passed=True,original_disk_sha256=digest,profiles=profiles,
        conclusions=['Подготовленная запись с ModelOffset=17 проходит реальные подготовку кадра, очередь и CALL копировщика',
                     'Допустимый показатель заголовка не предотвращает копию за начало списка кандидатов'],
        limitations=['Запись и её координаты заданы проверкой, штатный писатель нечётного ModelOffset не установлен',
                     'Подготовка снимка использует подмену TR-DOS, IRQ не исполняются',
                     ('Продолжение ограничено возвратом рендерера либо повторным выбором повреждённого узла, следующий игровой кадр не исполняется'
                      if continue_renderer else 'После возврата в D5D0 продолжение построителя и полный кадр не исполняются'),
                     'Не доказаны все источники индекса, все геометрии, сборка или нативная игра'])
    name = ('ActionRecordModelCopyRendererReturnVerification.json' if continue_renderer else
            'ActionRecordModelCopyCandidateGateVerification.json' if observe_candidate_gate else
            'ActionRecordModelCopyVerification.json')
    (ROOT/'Tools/Disasm/Reports'/name).write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return result


if __name__ == '__main__':
    result = inspect()
    print(json.dumps([dict(model=p['prepared_model'],bytes=p['copy_bytes'],overrun_writes=len(p['writes_from_candidate_list_start']))
                      for p in result['profiles']],ensure_ascii=False))
