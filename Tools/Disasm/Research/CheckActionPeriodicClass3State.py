"""State0B, общий четырёхбитный период, поиск и заполнение ребёнка класса 3 до RET."""
from collections import Counter
import json
from CheckIntro import ROOT
from CheckActionParameterActivation import RecordedBanks,flat_action
from CheckMusic import Simulator,get_registers
from ReferenceActionChildSpawn import SpawnMachine
from CheckActionNearestCandidate import NearestMachine
from CheckActionRegionType import reference as region
from ReferenceActionClampVectorWords import logical_flags
from CheckActionMissileConsume import dec_flags
from CheckActionRecordIndex import add_flags
from ReferenceControlsPointRespawn import cp_flags


class PeriodicMachine(SpawnMachine,NearestMachine):
    def reset(self):
        self.pair(6,0)
        for address in (0xE5B0,0xE5CF,0xE5EA):self.put_word(address,0)
        return self.finish(5)

    def classify(self):
        code,flags,m1=region(self.r[6],self.r[7]);self.r[0:2]=[code,flags];return self.finish(m1)

    def periodic(self):
        ix=self.r[8]*256+self.r[9];phase=(self.read(0xF3F1)+1)&15
        self.put(0xF3F1,phase);self.r[0:2]=[phase,logical_flags(phase)|16];self.m1(5)
        if phase:self.path.append('phase_skip');return self.reset()
        self.call(0xE9A1,0xF3FE,self.reusable);self.m1(1)
        if self.r[1]&64:self.path.append('no_child_slot');return self.reset()
        iy=self.r[10]*256+self.r[11];self.r[0]=self.read(ix+13);self.m1(2)
        self.call(0xE6A7,0xF407,self.index_address);pointer=self.r[6]*256+self.r[7]
        self.r[7]=(self.r[7]+1)&255;high=self.read(pointer+1);self.r[0:2]=[high,cp_flags(high,128)];self.m1(4)
        if high==128:
            self.put(ix+10,9);self.m1(3);self.path.append('linked_unavailable');return self.reset()
        self.put_word(iy,self.word(ix));self.m1(8)
        self.m1(2);b=(self.r[15]&1)+1;self.pair(2,b*256+128);self.m1(4)
        y=(self.word(ix+2)+b*256+128)&65535;self.put_word(iy+2,y);self.m1(9)
        self.put_word(iy+4,self.word(ix+4));self.m1(8)
        self.pair(6,self.word(0x9BC1));self.m1(1);self.call(0x6E2B,0xF447,self.classify)
        model=16+4*self.r[0];self.r[0:2]=[model,add_flags(model-16,16)];self.put(iy+6,model);self.m1(5)
        for field,value in ((15,150),(7,64),(8,0),(9,0),(17,70),(10,2),(22,12),(12,0),(18,3),(20,0)):
            self.put(iy+field,value);self.m1(2)
        linked=self.read(ix+13);self.r[0]=linked;self.m1(2)
        for field,value in ((21,255),(11,linked),(19,100),(16,30),(37,2)):
            self.put(iy+field,value);self.m1(2)
        old=self.read(ix+22);value=(old-1)&255;self.r[0:2]=[value,dec_flags(old,0)]
        self.put(ix+22,value);self.m1(6)
        if value==0:self.put(ix+10,9);self.m1(2);self.path.append('parent_state_09')
        self.m1(1);self.path.append('class3_child_written');return self.reset()


def profiles():
    for phase in range(256):
        for timer in range(256):yield phase,timer,phase,(phase+timer)%4,24,((phase<<8)|timer),'all_phase_and_parent_counter_bytes'
    for coordinate in range(65536):yield 15,2,coordinate&255,2,24,coordinate,'all_region_coordinates'
    for r in range(256):
        for style in range(4):
            for index in (0,24,254,255):yield 15,r,r,style,index,(0x4B38,0x4835,0x4839,0)[style],'all_R_and_index_edges'


def main():
    flat=flat_action();banks=[bytearray([0xA0+i]*0x4000) for i in range(8)]
    banks[5],banks[2],banks[0]=bytearray(flat[0x4000:0x8000]),bytearray(flat[0x8000:0xC000]),bytearray(flat[0xC000:])
    memory=RecordedBanks(banks=banks,out7ffd=16);baseline=[bytearray(bank) for bank in banks]
    simulator=Simulator(memory);cases=0;paths=Counter();counts=Counter()
    for phase,timer,r,style,index,coordinate,profile in profiles():
        memory.recording=False
        for page in (0,2,5):memory.banks[page][:]=baseline[page]
        for row in range(25):
            pointer=0xA100+64*row;memory[pointer],memory[pointer+1],memory[pointer+24]=0,1,0
        for row in range((0,1,2,2)[style]):memory[0xA101+64*row]=128
        if style==3:memory[0xA118]=255
        memory[0xA740],memory[0xA741]=128,128
        ix=0xA700
        for axis,value in enumerate((0x1234,0x7FFF,0xFF80)):memory[ix+axis*2],memory[ix+axis*2+1]=value&255,value>>8
        memory[ix+10],memory[ix+13],memory[ix+22]=11,index,timer
        memory[0x9BC1],memory[0x9BC2]=coordinate&255,coordinate>>8;memory[0xF3F1]=phase
        stack=0xBFFE;memory[stack],memory[stack+1]=255,63
        initial=get_registers({'PC':0xF3F0,'SP':stack,'AF':(cases*109)&65535,'HL':0x1357,'DE':0x2468,'BC':0x369C,
            '^AF':0xDEF0,'^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC,'IX':ix,'IY':0x5C3A},None,False)
        initial[14],initial[15],initial[26],initial[27]=cases&255,r,cases&1,cases%3
        model=PeriodicMachine(memory.banks,initial);model.periodic()
        simulator.registers[:]=initial;memory.writes=[];memory.recording=True
        for _ in range(1500):
            if simulator.registers[24]==0x3FFF:break
            simulator.run()
        else:raise AssertionError(('нет возврата',phase,timer,index))
        memory.recording=False
        assert all(model.r[i]==simulator.registers[i] for i in (*range(25),26,27)),(cases,model.path,[(i,model.r[i],simulator.registers[i]) for i in (*range(25),26,27) if model.r[i]!=simulator.registers[i]])
        assert memory.banks==model.banks and Counter(memory.writes)==Counter(model.writes),(cases,'RAM')
        counts[profile]+=1;paths.update(model.path);cases+=1
        if cases%65536==0:print(str(cases)+' periodic class3 cases passed',flush=True)
    assert cases==135168 and paths['parent_state_09'] and paths['linked_unavailable'] and paths['skip_once']
    result=dict(passed=True,total_cases=cases,profiles=dict(counts),paths=dict(paths),all_phase_parent_counter_products=True,
        all_65536_region_coordinates=True,all_256_R_values_with_four_list_styles_and_index_edges=True,
        exact_registers_flags_r_sp=True,full_eight_bank_ram_and_write_multiplicity_compared=True,
        real_allocator_index_region_and_reset_children_executed=True,maximum_additional_stack_bytes=2,
        complete_external_return=True,all_input_products_exhausted=False,
        assembly_executed=False,irq_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ActionPeriodicClass3StateVerification.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2))


def check_record_tails():
    """Обращения CPU к хвостам на ограниченных путях State0B.

    Документация: ../../../Docs/ActionObjectRecords.md#хвосты-при-периодическом-создании-класса-3
    """
    from hashlib import sha256
    from pathlib import Path
    from CheckMusic import PC, SP
    reports = ROOT / 'Tools/Disasm/Reports'
    previous = (reports / 'ActionPeriodicClass3StateVerification.json').read_bytes()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    action = (ROOT / 'Tools/Disasm/Extracted/Active/17_ACTION.C.bin').read_bytes()
    start = entries[17]['offset']
    assert action == disk[start:start + len(action)]
    flow = json.loads((reports / 'ControlFlow.json').read_bytes())
    instructions = {row['address']: row for group in flow if group['name'] == 'Action'
                    for row in group['instructions']}
    targets = {0xA100 + 64 * slot + offset
               for slot in range(26) for offset in range(0x27, 0x40)}

    class TailBanks(RecordedBanks):
        cpu_pc = None

        def __getitem__(self, address):
            if self.recording:
                assert isinstance(address, int), 'Неподдержанное чтение среза во время шага CPU'
                if address in targets:
                    self.tail_reads[self.cpu_pc, address] += 1
            return super().__getitem__(address)

        def __setitem__(self, address, value):
            if self.recording and isinstance(address, int) and address in targets:
                self.tail_writes[self.cpu_pc, address] += 1
            super().__setitem__(address, value)

    flat = flat_action()
    banks = [bytearray([0xA0 + i] * 0x4000) for i in range(8)]
    banks[5], banks[2], banks[0] = (bytearray(flat[0x4000:0x8000]),
                                  bytearray(flat[0x8000:0xC000]), bytearray(flat[0xC000:]))
    memory = TailBanks(banks=banks, out7ffd=16)
    memory.tail_reads, memory.tail_writes = Counter(), Counter()
    memory.writes = []
    baseline = [bytearray(bank) for bank in banks]
    simulator = Simulator(memory, config={'fast_ldir': False, 'fast_djnz': False})
    controls = []
    # Проверка наблюдателя исходными LD A,(HL) и LD (HL),A на всех хвостовых адресах.
    for operation, opcode in (('read', 0x7E), ('write', 0x77)):
        row = next(row for row in instructions.values() if row['hex'] == f'{opcode:02x}'
                   and flat[row['address']] == opcode and row['address'] not in targets)
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        memory.recording = True
        memory.cpu_pc = row['address']
        for address in sorted(targets):
            value = memory.banks[2][address - 0x8000]
            simulator.registers[:] = get_registers(
                {'PC': row['address'], 'HL': address, 'AF': value << 8}, None, False)
            simulator.run()
            assert memory.banks[2][address - 0x8000] == value
            if operation == 'read':
                assert simulator.registers[0] == value
        memory.recording = False
        controls.append(dict(operation=operation, PC=row['address'], addresses=len(targets)))
    assert memory.tail_reads == Counter({(controls[0]['PC'], address): 1 for address in targets})
    assert memory.tail_writes == Counter({(controls[1]['PC'], address): 1 for address in targets})
    # Проверка исключения соседних адресов, не принадлежащих хвостам.
    memory.recording = True
    for address in (0xA126, 0xA780):
        simulator.registers[:] = get_registers(
            {'PC': controls[0]['PC'], 'HL': address}, None, False)
        simulator.run()
    memory.recording = False
    assert sum(memory.tail_reads.values()) == len(targets)
    memory.tail_reads.clear()
    memory.tail_writes.clear()

    def selected_profiles():
        for pattern in ('zero', 'FF', 'address_pattern'):
            # Проверка всех байтов исходной общей фазы, профиль 15 входит в перебор слотов ниже.
            for phase in range(256):
                if phase != 15:
                    yield phase, 2, 0, 'free', pattern
            # Проверка каждого слота ребёнка и крайних значений родительского счётчика.
            for child in range(25):
                for counter in (0, 1, 2, 255):
                    yield 15, counter, child, 'free', pattern
            for style in ('no_slot', 'linked_unavailable', 'skip_once'):
                yield 15, 2, 0, style, pattern

    cases, paths, profiles_count, executed = 0, Counter(), Counter(), set()
    for phase, counter, child, style, pattern in selected_profiles():
        memory.recording = False
        for page in (0, 2, 5):
            memory.banks[page][:] = baseline[page]
        # Подготовка активных строк и сохранённого исходного маркера.
        for slot in range(25):
            pointer = 0xA100 + 64 * slot
            memory[pointer], memory[pointer + 1], memory[pointer + 24] = 0, 1, 0
        memory[0xA740], memory[0xA741] = 128, 128
        parent = (child + 1) % 25 if style == 'free' else 24
        ix = 0xA100 + 64 * parent
        for axis, value in enumerate((0x1234, 0x7FFF, 0xFF80)):
            memory[ix + 2 * axis], memory[ix + 2 * axis + 1] = value & 255, value >> 8
        linked = parent
        if style == 'free':
            memory[0xA101 + 64 * child] = 128
        elif style == 'linked_unavailable':
            memory[0xA101], memory[0xA141], linked = 128, 128, 1
        elif style == 'skip_once':
            memory[0xA101], memory[0xA141], memory[0xA118] = 128, 128, 255
        memory[ix + 10], memory[ix + 13], memory[ix + 18], memory[ix + 22] = 11, linked, 18, counter
        memory[0x9BC1], memory[0x9BC2], memory[0xF3F1] = cases & 255, (cases >> 8) & 255, phase
        # Подготовка разных исходных значений каждого хвоста без изменения рабочих полей.
        for address in targets:
            memory[address] = (0 if pattern == 'zero' else 255 if pattern == 'FF'
                               else ((address * 37) ^ (address >> 8) ^ 0xA5) & 255)
        tail_before = bytes(memory.banks[2][address - 0x8000] for address in sorted(targets))
        stack = 0xBFFE
        memory[stack], memory[stack + 1] = 255, 63
        initial = get_registers(
            {'PC': 0xF3F0, 'SP': stack, 'AF': (cases * 109) & 65535,
             'HL': 0x1357, 'DE': 0x2468, 'BC': 0x369C,
             '^AF': 0xDEF0, '^HL': 0x1234, '^DE': 0x5678, '^BC': 0x9ABC,
             'IX': ix, 'IY': 0x5C3A}, None, False)
        initial[14], initial[15], initial[26], initial[27] = cases & 255, cases & 255, cases & 1, cases % 3
        model = PeriodicMachine(memory.banks, initial)
        model.periodic()
        simulator.registers[:] = initial
        memory.writes = []
        # Исполнение CPU до внешнего RET с наблюдением чтений, включая вычисленные указатели.
        for _ in range(1500):
            pc = simulator.registers[PC]
            if pc == 0x3FFF:
                break
            if pc not in executed:
                row = instructions[pc]
                raw = bytes.fromhex(row['hex'])
                offset = entries[row['slot']]['offset'] + row['offset']
                assert disk[offset:offset + len(raw)] == raw
                for delta, value in enumerate(raw):
                    if pc + delta != 0xF3F1:
                        assert memory[pc + delta] == value
                executed.add(pc)
            memory.cpu_pc = pc
            memory.recording = True
            simulator.run()
            memory.recording = False
        else:
            raise AssertionError(('нет возврата', phase, counter, child, style, pattern))
        assert simulator.registers[SP] == 0xC000
        assert all(model.r[i] == simulator.registers[i] for i in (*range(25), 26, 27))
        assert memory.banks == model.banks and Counter(memory.writes) == Counter(model.writes)
        assert not memory.tail_reads and not memory.tail_writes
        assert bytes(memory.banks[2][address - 0x8000] for address in sorted(targets)) == tail_before
        paths.update(model.path)
        profiles_count[style] += 1
        cases += 1
    assert cases == 1074
    assert all(paths[name] for name in ('phase_skip', 'no_child_slot', 'linked_unavailable',
                                      'skip_once', 'class3_child_written', 'parent_state_09'))
    assert (reports / 'ActionPeriodicClass3StateVerification.json').read_bytes() == previous
    report = dict(passed=True, method='original_cpu_with_tail_access_observer_and_existing_numeric_model',
        total_cases=cases, profiles=dict(profiles_count), paths=dict(paths),
        original_disk_sha256=manifest['sha256'], original_ACTION_bytes_checked=len(action),
        original_executed_instruction_positions_checked=len(executed),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        physical_records=26, tail_offsets=[0x27, 0x3F], watched_bytes=len(targets),
        observer_controls=controls, neighbouring_addresses_excluded=[0xA126, 0xA780],
        same_value_write_control=True, CPU_tail_reads=0, CPU_tail_writes=0,
        all_25_child_slots=True, all_256_initial_phase_bytes=True,
        parent_counter_values=[0, 1, 2, 255], tail_patterns=['zero', 'FF', 'address_pattern'],
        exact_registers_flags_r_and_eight_banks=True, write_multiplicity_compared=True,
        all_external_returns_SP_0xC000=True, legacy_report_preserved=True,
        original_legacy_report_sha256=sha256(previous).hexdigest(),
        profile_inputs_prepared=True, interrupts_executed=False, native_reachability_proved=False,
        all_State0B_inputs_exhausted=False, global_tail_unused_proved=False, assembly_executed=False)
    (reports / 'ActionPeriodicClass3TailVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, cases=cases, paths=dict(paths), tail_reads=0, tail_writes=0)))
    return report


def check_created_child_first_state(*, follow_frames=False, follow_restored_state=False,
                                    seek_native_threshold=False, seek_native_linked_action=False):
    """Первый State02 реально созданного ребёнка в подготовленном снимке полёта.

    Документация: ../../../Docs/ActionObjectRecords.md#первый-state02-после-периодического-создания
    Кадры: ../../../Docs/ActionObjectRecords.md#возврат-созданного-ребёнка-в-state02-через-полётные-кадры
    State02 кадра: ../../../Docs/ActionObjectRecords.md#первый-кадровый-вызов-восстановленного-state02
    Повторное сравнение: ../../../Docs/ActionObjectRecords.md#повторное-сравнение-unknown11-в-обычных-кадрах
    Связанное действие: ../../../Docs/ActionObjectRecords.md#связанное-действие-из-повторного-state02
    """
    from hashlib import sha256
    from pathlib import Path
    from CheckActionRecordTail import RecordMemory, verify_observer_controls
    from CheckMusic import PC, SP
    from CheckScreenUpdate import PortTrace, put
    from TraceFlight import FlightCycleChecks, Ports, main as trace_flight
    from skoolkit.simutils import IXh, IXl
    assert not follow_restored_state or follow_frames
    assert not seek_native_threshold or follow_restored_state
    assert not seek_native_linked_action or seek_native_threshold
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    action = (ROOT / 'Tools/Disasm/Extracted/Active/17_ACTION.C.bin').read_bytes()
    start = entries[17]['offset']
    assert action == disk[start:start + len(action)]
    flow = json.loads((reports / 'ControlFlow.json').read_bytes())
    instructions = {row['address']: row for group in flow if group['name'] == 'Action'
                    for row in group['instructions']}
    memory = RecordMemory()
    put(memory, 0x6000, action)
    boot = Simulator(memory, {'PC': 0x6000, 'SP': 0x5FFF, 'IY': 0x5C3A},
                     config={'fast_ldir': False, 'fast_djnz': False})
    controls = verify_observer_controls(memory, boot, action, flow)
    flight = trace_flight(['--verify-flight-cycle', '--frames', '9'],
                         boot_simulator=boot, save_reports=False)
    assert flight['complete_frame_returns'] == 8
    parent, child, stack = 0xA100, 0xA140, 0xBFFE
    assert memory[parent + 1] != 128 and memory[parent + 10] == 9 and memory[parent + 18] == 18
    assert memory[child + 1] == 128
    baseline = [bytearray(bank) for bank in memory.banks]
    boot_registers = boot.registers.copy()
    targets = sorted(0xA100 + 64 * slot + offset
                     for slot in range(26) for offset in range(0x27, 0x40))
    state02 = memory[0xEF54] + 256 * memory[0xEF55]
    assert state02 == 0xF138
    executed, profiles = set(), []

    def run_to_return(cpu, limit, events=None):
        visited = set()
        for steps in range(limit):
            pc = cpu.registers[PC]
            if pc == 0x3FFF:
                memory.pc = None
                assert cpu.registers[SP] == 0xC000
                return steps, visited
            visited.add(pc)
            if events is not None and pc == 0xF211:
                events['stream_word'] = cpu.registers[6] * 256 + cpu.registers[7]
                events['threshold'] = memory.banks[2][child + 0x11 - 0x8000]
                events['StateCode_at_threshold'] = memory.banks[2][child + 0x0A - 0x8000]
            if events is not None and pc in (0xF217, 0xF222):
                events['selected_branch'] = pc
                events['comparison_Carry'] = cpu.registers[1] & 1
            if pc not in executed:
                row = instructions[pc]
                raw = bytes.fromhex(row['hex'])
                offset = entries[row['slot']]['offset'] + row['offset']
                assert disk[offset:offset + len(raw)] == raw
                executed.add(pc)
            memory.pc = pc
            cpu.run()
        memory.pc = None
        raise AssertionError(('не достигнут внешний возврат', cpu.registers[PC]))

    patterns = ('zero',) if follow_frames else ('zero', 'FF', 'address_pattern')
    high_values = (0,) if follow_frames else (0, 1, 127, 128, 255)
    for pattern in patterns:
        for inherited_scale_high in high_values:
            memory.pc = None
            for page in range(8):
                memory.banks[page][:] = baseline[page]
            memory.out7ffd(0x10)
            # Подготовка State0B на активном родителе, обычная связь с PLAYER и два разрешённых создания.
            memory[parent + 10], memory[parent + 13], memory[parent + 22] = 11, 26, 2
            memory[0xF3F1] = 15
            # Проверка наследования старшего масштаба, создатель это поле ребёнка не заполняет.
            memory[child + 0x24] = inherited_scale_high
            for address in targets:
                memory[address] = (0 if pattern == 'zero' else 255 if pattern == 'FF'
                                   else ((address * 37) ^ (address >> 8) ^ 0xA5) & 255)
            tail_before = bytes(memory.banks[2][address - 0x8000] for address in targets)
            put(memory, stack, (255, 63))
            memory.accesses.clear()
            memory.absolute_accesses.clear()
            cpu = Simulator(memory, config={'fast_ldir': False, 'fast_djnz': False})
            cpu.registers[:] = boot_registers
            cpu.registers[PC], cpu.registers[SP] = 0xF3F0, stack
            cpu.registers[IXh], cpu.registers[IXl] = parent >> 8, parent & 255
            ports = PortTrace(cpu)
            cpu.set_tracer(ports)
            create_steps, _ = run_to_return(cpu, 5000)
            assert cpu.registers[10] * 256 + cpu.registers[11] == child
            assert memory[child + 10] == 2 and memory[child + 18] == 3
            assert memory[child + 0x24] == inherited_scale_high
            written_by_creator = {address for (operation, _, address) in memory.absolute_accesses
                                  if operation == 'write'}
            assert child + 0x24 not in written_by_creator
            create_tail = [key for key in memory.absolute_accesses if key[2] in targets]
            assert not create_tail
            memory.accesses.clear()
            memory.absolute_accesses.clear()
            # Вызов первого State02 на полученном ребёнке без изменения его остальных полей и потоков.
            put(memory, stack, (255, 63))
            cpu.registers[PC], cpu.registers[SP] = state02, stack
            cpu.registers[IXh], cpu.registers[IXl] = child >> 8, child & 255
            threshold_events = {}
            state_steps, visited = run_to_return(cpu, 200000, threshold_events)
            inherited_reads = sorted((address - child, pc, count)
                for (operation, pc, address), count in memory.absolute_accesses.items()
                if operation == 'read' and child <= address < child + 64
                and address not in written_by_creator)
            assert inherited_reads == [(0x24, 0xF132, 1)]
            assert memory[child + 10] == 0x11 and memory[child + 0x19] == 2
            assert memory[child + 0x24] == 0
            assert 0x62B5 in visited and 0xF0F8 in visited and 0xF211 in visited
            assert threshold_events['threshold'] == 70
            assert threshold_events['StateCode_at_threshold'] == 0x11
            below = (threshold_events['stream_word'] & 255) < 70
            assert threshold_events['selected_branch'] == (0xF217 if below else 0xF222)
            assert threshold_events['comparison_Carry'] == int(below)
            assert not ports.writes
            assert not any(address in targets for (_, _, address) in memory.absolute_accesses)
            assert bytes(memory.banks[2][address - 0x8000] for address in targets) == tail_before
            profile = dict(tail_pattern=pattern, inherited_OffsetScaleHigh=inherited_scale_high,
                child=child, creation_CPU_steps=create_steps, State02_CPU_steps=state_steps,
                inherited_reads=[dict(offset=offset, PC=pc, count=count)
                                 for offset, pc, count in inherited_reads],
                threshold_observation=threshold_events,
                final_StateCode=0x11, TimedResumeCode=2, final_OffsetScaleHigh=0,
                complete_external_returns=2, CPU_tail_reads=0, CPU_tail_writes=0)
            if follow_frames:
                # Восстановление контекста остановленного кадрового входа, состояние объектов остаётся результатом двух вызовов.
                cpu.registers[:] = boot_registers
                frame_stack = boot_registers[SP]
                memory.banks[2][frame_stack - 0x8000:0x4000] = baseline[2][frame_stack - 0x8000:0x4000]
                assert cpu.registers[PC] == 0xA85E and cpu.registers[SP] == frame_stack
                assert memory[frame_stack] + 256 * memory[frame_stack + 1] == 0xA85C
                frame_ports = Ports(memory)
                cpu.set_tracer(frame_ports)
                memory.accesses.clear()
                memory.absolute_accesses.clear()
                initial_timer = memory[child + 0x17]
                dispatches, frame_states = [], []
                all_dispatch_counts = Counter()
                frame_calls = []
                complete_frames = 0
                restoration_frame = None
                restored_event = None
                restored_events = []
                restored_active = False
                restored_before = Counter()
                stop_reason = None
                # Исполнение обычных кадров до восстановления State02, IRQ и дисковые вызовы здесь не подменяются.
                for steps in range(10000000 if seek_native_threshold else 5000000):
                    pc = cpu.registers[PC]
                    assert pc != 0x3D13, 'Неожиданный дисковый вызов при продолжении кадров'
                    if pc in FlightCycleChecks.FRAME_CALL_SITES:
                        assert cpu.registers[SP] == frame_stack
                        frame_calls.append((pc, memory.o7ffd))
                    if pc == 0xF843 and memory.o7ffd & 7 == 0:
                        selected = cpu.registers[IXh] * 256 + cpu.registers[IXl]
                        selected_state = memory.banks[2][selected + 10 - 0x8000]
                        selected_class = memory.banks[2][selected + 18 - 0x8000]
                        all_dispatch_counts[selected_state, selected_class] += 1
                        if selected == child:
                            dispatches.append(dict(frame=complete_frames + 1,
                                StateCode=memory.banks[2][child + 10 - 0x8000],
                                PhaseMoveTimer=memory.banks[2][child + 0x17 - 0x8000]))
                    # Наблюдение естественного вызова State02 после восстановления таймером.
                    if follow_restored_state and restoration_frame is not None and memory.o7ffd & 7 == 0:
                        selected = cpu.registers[IXh] * 256 + cpu.registers[IXl]
                        if pc == state02 and selected == child:
                            assert not restored_active
                            restored_active = True
                            restored_before = memory.absolute_accesses.copy()
                            restored_event = dict(frame=complete_frames + 1, entry_PC=pc,
                                entry_StateCode=memory.banks[2][child + 10 - 0x8000],
                                entry_record_prefix_hex=bytes(memory.banks[2][child - 0x8000:child - 0x8000 + 39]).hex(),
                                visited_PC=[], visited_PC_collected_with_page0_selected=True,
                                threshold_observation=None)
                        if restored_active:
                            restored_event['visited_PC'].append(pc)
                            if pc == 0xF211:
                                restored_event['threshold_observation'] = dict(
                                    stream_word=cpu.registers[6] * 256 + cpu.registers[7],
                                    threshold=memory.banks[2][child + 0x11 - 0x8000])
                            if pc == 0xF209:
                                restored_event['motion_gate'] = dict(
                                    H=cpu.registers[6], L=cpu.registers[7], maximum=cpu.registers[0])
                            if pc == 0xF20B and 'motion_gate' in restored_event:
                                restored_event['motion_gate']['comparison_Carry'] = cpu.registers[1] & 1
                            if pc == 0xE804:
                                restored_event['linked_action'] = dict(entry_PC=pc,
                                    ViewPosition_X_High=memory.banks[2][child + 0x1B - 0x8000],
                                    LinkedIndex=memory.banks[2][child + 11 - 0x8000])
                            if pc == 0xF21A and 'linked_action' in restored_event:
                                restored_event['linked_action']['return_Carry'] = cpu.registers[1] & 1
                                restored_event['linked_action']['return_PC'] = pc
                            if pc == 0xE822 and 'linked_action' in restored_event:
                                restored_event['linked_action']['R_gate'] = dict(
                                    value=cpu.registers[0], limit=memory.banks[0][0xE823 - 0xC000])
                            if pc == 0xE824 and 'linked_action' in restored_event:
                                restored_event['linked_action']['R_gate']['comparison_Carry'] = cpu.registers[1] & 1
                            if pc == 0xE837 and 'linked_action' in restored_event:
                                restored_event['linked_action']['depth_gate'] = dict(
                                    first_high=cpu.registers[0], second_high=cpu.registers[4])
                            if pc in (0xF217, 0xF222) and restored_event['threshold_observation'] is not None:
                                restored_event['threshold_observation']['selected_branch'] = pc
                                restored_event['threshold_observation']['comparison_Carry'] = cpu.registers[1] & 1
                            if pc == 0xF85E:
                                difference = memory.absolute_accesses - restored_before
                                restored_event['child_record_accesses'] = [
                                    dict(operation=operation, PC=source_pc, offset=address - child, count=count)
                                    for (operation, source_pc, address), count in sorted(difference.items())
                                    if child <= address < child + 64]
                                restored_event['exit_PC'] = pc
                                restored_event['exit_StateCode'] = memory.banks[2][child + 10 - 0x8000]
                                restored_event['visited_PC'] = sorted(set(restored_event['visited_PC']))
                                if 'linked_action' in restored_event:
                                    restored_event['linked_action']['ToggleTargetOverlay_reached'] = 0xEB41 in restored_event['visited_PC']
                                restored_events.append(restored_event)
                                restored_active = False
                    if pc == 0xA85C:
                        assert cpu.registers[SP] == frame_stack + 2 and memory.o7ffd == 0x10
                        assert tuple(frame_calls) == FlightCycleChecks.FRAME_CALLS
                        frame_calls.clear()
                        complete_frames += 1
                    if pc == 0xA85E and steps:
                        assert cpu.registers[SP] == frame_stack and memory.o7ffd == 0x10
                        memory.pc = None
                        frame_states.append(dict(frame=complete_frames,
                            StateCode=memory[child + 10], PhaseMoveTimer=memory[child + 0x17]))
                        if restoration_frame is None and memory[child + 10] == 2 and any(row['StateCode'] == 0x10 for row in dispatches):
                            restoration_frame = complete_frames
                        if seek_native_threshold:
                            if any(address in targets for (_, _, address) in memory.absolute_accesses):
                                stop_reason = 'tail_access'
                            elif seek_native_linked_action and any(
                                    row['threshold_observation'] is not None
                                    and row['threshold_observation']['selected_branch'] == 0xF217
                                    for row in restored_events):
                                stop_reason = 'native_linked_action'
                            elif not seek_native_linked_action and any(row['threshold_observation'] is not None for row in restored_events):
                                stop_reason = 'native_threshold'
                            elif memory[child + 1] == 128 or memory[child + 18] != 3:
                                stop_reason = 'child_inactive_or_retyped'
                            elif complete_frames >= 200:
                                stop_reason = 'frame_limit'
                            if stop_reason is not None:
                                break
                        else:
                            if restoration_frame is not None and complete_frames >= restoration_frame + int(follow_restored_state):
                                break
                            assert complete_frames < 128, 'За 128 кадров исходное состояние не восстановлено'
                    memory.pc = pc
                    cpu.run()
                else:
                    raise AssertionError('Исчерпан предел инструкций кадрового продолжения')
                memory.pc = None
                assert len(frame_states) == complete_frames
                assert 5 <= initial_timer <= 20
                expected_dispatches = ([(0x11, value) for value in range(initial_timer, 0, -1)]
                                       + [(0x10, value) for value in range(70, 0, -1)])
                assert [(row['StateCode'], row['PhaseMoveTimer']) for row in dispatches[:initial_timer + 70]] == expected_dispatches
                assert restoration_frame == initial_timer + 70
                if not seek_native_threshold:
                    assert complete_frames == restoration_frame + int(follow_restored_state)
                    assert [row['frame'] for row in dispatches] == list(range(1, complete_frames + 1))
                else:
                    assert stop_reason is not None
                assert frame_states[initial_timer - 1]['StateCode'] == 0x10
                assert frame_states[initial_timer - 1]['PhaseMoveTimer'] == 70
                assert frame_states[restoration_frame - 1]['StateCode'] == 2 and frame_states[restoration_frame - 1]['PhaseMoveTimer'] == 0
                if follow_restored_state:
                    if not seek_native_threshold:
                        assert len(dispatches) == restoration_frame + 1 and dispatches[-1]['StateCode'] == 2
                    assert restored_events and not restored_active
                    restored_event = restored_events[0]
                    assert restored_event['entry_StateCode'] == 2 and restored_event['exit_PC'] == 0xF85E
                    gate = restored_event['motion_gate']
                    assert gate['maximum'] == max(gate['H'], gate['L']) >= 6
                    assert gate['comparison_Carry'] == 0
                    assert 0xF20B in restored_event['visited_PC'] and 0xF0F8 in restored_event['visited_PC']
                    assert 0xF20E not in restored_event['visited_PC'] and restored_event['threshold_observation'] is None
                tail_events = [dict(operation=operation, PC=source_pc, address=address, count=count)
                    for (operation, source_pc, address), count in sorted(memory.absolute_accesses.items())
                    if address in targets]
                tails_preserved = bytes(memory.banks[2][address - 0x8000] for address in targets) == tail_before
                if not seek_native_threshold:
                    assert not tail_events and tails_preserved
                # Проверка наблюдавшихся сравнений, без требования, что окно атаки вообще откроется.
                for event in restored_events:
                    observed = event['threshold_observation']
                    if observed is not None:
                        gate = event['motion_gate']
                        assert gate['maximum'] == max(gate['H'], gate['L']) < 6
                        assert gate['comparison_Carry'] == 1
                        below = (observed['stream_word'] & 255) < observed['threshold']
                        assert observed['selected_branch'] == (0xF217 if below else 0xF222)
                        assert observed['comparison_Carry'] == int(below)
                        if below:
                            assert event['linked_action']['entry_PC'] == 0xE804
                            assert event['linked_action']['return_PC'] == 0xF21A
                            assert (0xF21C in event['visited_PC']) == bool(event['linked_action']['return_Carry'])
                            linked_action = event['linked_action']
                            if 'R_gate' in linked_action:
                                r_gate = linked_action['R_gate']
                                assert r_gate['comparison_Carry'] == int(r_gate['value'] < r_gate['limit'])
                            if linked_action['return_Carry'] == 0 and not linked_action['ToggleTargetOverlay_reached']:
                                depths = linked_action['depth_gate']
                                assert depths['first_high'] & depths['second_high'] & 128
                                assert 0xE838 in event['visited_PC']
                        assert any(row['operation'] == 'read' and row['PC'] == 0xF212 and row['offset'] == 0x11
                                   for row in event['child_record_accesses'])
                if stop_reason != 'child_inactive_or_retyped':
                    assert memory[child + 0x19] == 2
                profile['first_State02_final_StateCode'] = profile['final_StateCode']
                profile['final_StateCode'] = memory[child + 10]
                profile['flight_resume'] = dict(complete_frames=complete_frames, CPU_steps=steps,
                    frame_entry_SP=frame_stack, frame_return_SP=frame_stack + 2,
                    restored_stack_bytes=0xC000 - frame_stack,
                    full_frame_call_sequences_checked=complete_frames,
                    expected_calls_per_frame=len(FlightCycleChecks.FRAME_CALLS),
                    initial_PhaseMoveTimer=initial_timer, dispatches=dispatches,
                    frame_states=frame_states, final_StateCode=memory[child + 10],
                    final_TimedResumeCode=memory[child + 0x19],
                    restoration_frame=restoration_frame, restored_State02_event=restored_event,
                    native_threshold_stop_reason=stop_reason,
                    restored_State02_summaries=[dict(frame=row['frame'], entry_StateCode=row['entry_StateCode'],
                        exit_StateCode=row['exit_StateCode'], motion_gate=row.get('motion_gate'),
                        threshold_observation=row['threshold_observation'],
                        linked_action=row.get('linked_action')) for row in restored_events],
                    last_restored_State02_event=restored_events[-1] if seek_native_threshold and restored_events else None,
                    paging_event_count=len(frame_ports.events),
                    paging_by_PC_and_value=[dict(PC=pc, value=value, count=count)
                        for (pc, value), count in sorted(Counter(
                            (row['pc'], row['value']) for row in frame_ports.events).items())],
                    all_object_dispatch_counts=[dict(StateCode=state, ClassCode=code, count=count)
                        for (state, code), count in sorted(all_dispatch_counts.items())],
                    CPU_tail_reads=sum(row['count'] for row in tail_events if row['operation'] == 'read'),
                    CPU_tail_writes=sum(row['count'] for row in tail_events if row['operation'] == 'write'),
                    tail_events=tail_events, tail_bytes_preserved=tails_preserved,
                    restored_frame_registers_and_return_word=True, objects_not_restored_to_boot_snapshot=True,
                    IRQ_executed=False, trdos_calls_during_frames=0)
            profiles.append(profile)
    assert len(profiles) == (1 if follow_frames else 15)
    method = ('bounded_flight_frames_until_native_linked_action_or_earlier_terminal_observation' if seek_native_linked_action else
              'bounded_flight_frames_until_native_threshold_or_earlier_terminal_observation' if seek_native_threshold else
              'original_boot_snapshot_created_child_and_restored_State02_in_flight_frames' if follow_restored_state else
              'original_boot_snapshot_created_child_and_resumed_flight_frames' if follow_frames
              else 'original_boot_snapshot_creation_and_first_State02')
    report = dict(passed=True, method=method,
        total_cases=len(profiles), profiles=profiles,
        original_disk_sha256=manifest['sha256'], original_ACTION_bytes_checked=len(action),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_instruction_positions_checked=len(executed), boot_complete_frames=8,
        parent=parent, child=child, parent_StateCode_prepared=0x0B, link_prepared=0x1A,
        parent_counter_prepared=2, SpawnPhase_prepared=15,
        observer_controls=controls, watched_bytes=len(targets),
        State02_reached_EnterTimedPhaseFromMotion=True, State02_reached_common_F0F8=True,
        State02_reached_threshold_F211=True, inherited_OffsetScaleHigh_read_then_cleared=True,
        all_650_tail_bytes_preserved=all(row.get('flight_resume', {}).get('tail_bytes_preserved', True) for row in profiles),
        geometry_not_replaced_between_two_handler_calls=True,
        child_first_state_invoked_directly=True, full_next_flight_frame_executed=follow_frames,
        restored_State02_invoked_by_frame_dispatcher=follow_restored_state,
        trdos_substituted_during_boot=True, hardware_boot_verified=False,
        IRQ_during_two_handler_calls=False, native_reachability_proved=False,
        all_State02_paths_exhausted=False, global_tail_unused_proved=False, assembly_executed=False)
    name = ('ActionPeriodicClass3NativeLinkedActionVerification.json' if seek_native_linked_action else
            'ActionPeriodicClass3NativeThresholdVerification.json' if seek_native_threshold else
            'ActionPeriodicClass3RestoredStateVerification.json' if follow_restored_state else
            'ActionPeriodicClass3FlightResumeVerification.json' if follow_frames else
            'ActionPeriodicClass3FirstStateVerification.json')
    (reports / name).write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, cases=len(profiles), final_StateCode=profiles[-1]['final_StateCode'],
                         inherited_read_offset=36,
                         tail_reads=sum(row.get('flight_resume', {}).get('CPU_tail_reads', 0) for row in profiles),
                         tail_writes=sum(row.get('flight_resume', {}).get('CPU_tail_writes', 0) for row in profiles))))
    return report


if __name__=='__main__':main()
