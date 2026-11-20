"""Проверка границ доступа к начальным 64-байтовым записям ACTION."""
from collections import Counter
from hashlib import sha256
import json
import re

from CheckScreenUpdate import put
from CheckStationFlightCycle import payload
from TraceFlight import Memory, PC, ROOT, Simulator, main as trace_flight


RECORDS_START = 0xA100
RECORD_SIZE = 0x40
RECORD_COUNT = 26
TAIL_OFFSET = 0x27


def inspect_literal_tail_aliases():
    """Абсолютные операнды и непосредственные указатели в 26 физических хвостов."""
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    watched = {RECORDS_START + RECORD_SIZE * index + offset
               for index in range(RECORD_COUNT) for offset in range(TAIL_OFFSET, RECORD_SIZE)}
    # Слово, начинающееся перед хвостом, также затрагивает его первый байт.
    pointer_starts = watched | {RECORDS_START + RECORD_SIZE * index + TAIL_OFFSET - 1
                                for index in range(RECORD_COUNT)}
    regions = {'ActionBoot', 'Action', 'Controls', 'ThreeD', 'Voxel'}
    counts, accesses, pointers = {}, [], []
    pair = r'(?:HL|DE|BC|SP|IX|IY)'
    for region in json.loads(flow_bytes):
        if region['name'] not in regions:
            continue
        counts[region['name']] = len(region['instructions'])
        for row in region['instructions']:
            raw = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            operation = row['operation']
            # Числовой порт не является абсолютным адресом памяти.
            if operation.startswith(('IN ', 'OUT ')):
                continue
            for match in re.finditer(r'\(#([0-9A-F]{4})\)', operation):
                target = int(match[1], 16)
                word = re.fullmatch(r'LD ' + pair + r',\(#[0-9A-F]{4}\)|LD \(#[0-9A-F]{4}\),' + pair, operation)
                width = 2 if word else 1
                touched = watched.intersection(range(target, target + width))
                if touched:
                    accesses.append(dict(region=region['name'], pc=row['address'], operation=operation,
                                         width=width, addresses=sorted(touched)))
            match = re.fullmatch(r'LD ' + pair + r',#([0-9A-F]{4})', operation)
            if match and int(match[1], 16) in pointer_starts:
                pointers.append(dict(region=region['name'], pc=row['address'], operation=operation))
    assert set(counts) == regions and sum(counts.values()) == 25702
    assert len(watched) == 650 and len(pointer_starts) == 676
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(), original_instruction_counts=counts,
        original_instructions_checked=sum(counts.values()), physical_records=RECORD_COUNT,
        tail_offset_range=[TAIL_OFFSET, RECORD_SIZE - 1], watched_bytes=len(watched),
        immediate_pointer_addresses_checked=len(pointer_starts),
        absolute_byte_and_overlapping_word_accesses=accesses,
        immediate_register_pair_pointers_to_tail_or_previous_byte=pointers,
        word_access_starting_one_byte_before_tail_included=True,
        indexed_computed_block_stack_and_ROM_accesses_not_excluded=True,
        other_loaded_overlays_not_interpreted_as_flight_owners=True,
        complete_consumer_graph_proved=False, code_executed=False,
        assembly_executed=False, native_execution=False)
    (reports / 'ActionRecordTailLiteralAliasesInspection.json').write_text(
        json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(instructions=sum(counts.values()), watched_bytes=len(watched),
                         absolute_accesses=accesses, immediate_pointers=pointers), indent=2))
    return result


class RecordMemory(Memory):
    def __init__(self):
        super().__init__(out7ffd=0x10)
        self.pc = None
        self.accesses = Counter()
        self.absolute_accesses = Counter()

    def observe(self, address, operation):
        # Подстановка дисковых загрузок производится исследовательской моделью.
        if self.pc is None or self.pc == 0x3D13 or not isinstance(address, int):
            return
        if RECORDS_START <= address < RECORDS_START + RECORD_SIZE * RECORD_COUNT:
            offset = (address - RECORDS_START) % RECORD_SIZE
            self.accesses[operation, self.pc, offset] += 1
            self.absolute_accesses[operation, self.pc, address] += 1

    def __getitem__(self, address):
        if isinstance(address, slice):
            indices=range(*address.indices(65536))
            values=[self.memory[index//0x4000][index%0x4000] for index in indices]
            for index in indices:self.observe(index, 'read')
            return values
        self.observe(address, 'read')
        return super().__getitem__(address)

    def __setitem__(self, address, value):
        self.observe(address, 'write')
        super().__setitem__(address, value)


def verify_observer_controls(memory, cpu, action, flow):
    """Контроли каждого хвоста, ../../../Docs/ActionObjectRecords.md#контроли-наблюдателя-хвостов."""
    targets={RECORDS_START+index*RECORD_SIZE+offset for index in range(RECORD_COUNT)
             for offset in range(TAIL_OFFSET,RECORD_SIZE)}
    saved=cpu.registers.copy()
    controls=[]
    # Выбор неизменённых одиночных инструкций из физического ACTION вне наблюдаемого пула.
    for operation,opcode in (('read',0x7E),('write',0x77)):
        row=next(row for region in flow for row in region['instructions']
                 if row['slot']==17 and row['hex']==f'{opcode:02x}'
                 and not RECORDS_START<=0x6000+row['offset']<RECORDS_START+RECORD_COUNT*RECORD_SIZE)
        pc=0x6000+row['offset']
        assert action[row['offset']]==opcode and memory[pc]==opcode
        # Исполнение реальных LD A,(HL) и LD (HL),A по каждому из 650 адресов.
        for address in sorted(targets):
            value=memory.memory[address//0x4000][address%0x4000]
            cpu.registers[:]=saved;cpu.registers[PC]=pc
            cpu.registers[6:8]=[address>>8,address&255];cpu.registers[0]=value
            memory.pc=pc;cpu.run()
            if operation=='read':assert cpu.registers[0]==value
            assert memory.memory[address//0x4000][address%0x4000]==value
        controls.append(dict(operation=operation,PC=pc,slot=17,file_offset=row['offset'],
                             opcode=opcode,addresses_checked=len(targets)))
    wanted=Counter({(control['operation'],control['PC'],address):1
                    for control in controls for address in targets})
    assert memory.absolute_accesses==wanted
    memory.accesses.clear();memory.absolute_accesses.clear()
    # Проверка чтения среза через обе границы пула, внешние адреса не попадают в наблюдения.
    memory.pc=controls[0]['PC'];start=RECORDS_START-1;end=RECORDS_START+RECORD_COUNT*RECORD_SIZE+1
    values=memory[start:end]
    assert values==[memory.memory[address//0x4000][address%0x4000] for address in range(start,end)]
    pool=range(RECORDS_START,RECORDS_START+RECORD_COUNT*RECORD_SIZE)
    assert memory.absolute_accesses==Counter({('read',memory.pc,address):1 for address in pool})
    assert sum(count for (_,_,address),count in memory.absolute_accesses.items() if address in targets)==650
    cpu.registers[:]=saved;memory.pc=None
    memory.accesses.clear();memory.absolute_accesses.clear()
    return dict(original_instruction_controls=controls,same_value_write_control=True,
                slice_read_all_pool_bytes=RECORD_COUNT*RECORD_SIZE,slice_read_tail_bytes=650,
                outside_pool_slice_endpoints_excluded=True,registers_restored_and_controls_cleared=True)


def main():
    reports = ROOT / 'Tools/Disasm/Reports'
    regions = {'ActionBoot', 'Action', 'Controls', 'ThreeD', 'Voxel'}
    indexed_operand = re.compile(r'\(I[XY]\s*\+\s*#(?:2[7-9A-F]|3[0-9A-F])\)', re.IGNORECASE)
    flow = json.loads((reports / 'ControlFlow.json').read_bytes())
    checked = {region['name']: len(region['instructions']) for region in flow if region['name'] in regions}
    assert checked.keys() == regions
    assert all(not indexed_operand.search(instruction['operation'])
               for region in flow if region['name'] in regions for instruction in region['instructions'])

    action = payload(17)
    disk=(reports.parent/'Disk/original.trd').read_bytes()
    manifest=json.loads((reports.parent/'Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entry=next(row for row in manifest['entries'] if row['slot']==17)
    assert action==disk[entry['offset']:entry['offset']+len(action)]
    for index in range(RECORD_COUNT):
        start = RECORDS_START - 0x6000 + index * RECORD_SIZE
        assert action[start + TAIL_OFFSET:start + RECORD_SIZE] == bytes(RECORD_SIZE - TAIL_OFFSET)

    memory = RecordMemory()
    put(memory, 0x6000, action)
    cpu = Simulator(memory, {'PC': 0x6000, 'SP': 0x5FFF, 'IY': 0x5C3A},
                    config={'fast_ldir': False, 'fast_djnz': False})
    controls=verify_observer_controls(memory,cpu,action,flow)

    def observe_instruction(_, memory, registers):
        memory.pc = registers[PC]

    flight = trace_flight(['--verify-flight-cycle', '--frames', '65'], boot_simulator=cpu,
                         save_reports=False, instruction_observer=observe_instruction)
    assert flight['complete_frame_returns'] == 64
    assert not any(offset >= TAIL_OFFSET for _, _, offset in memory.accesses)
    assert memory.accesses['read', 0xE6D3, 1] and memory.accesses['write', 0xE0EC, 0x1B]
    totals = Counter()
    for (operation, _, _), count in memory.accesses.items():
        totals[operation] += count

    report = dict(passed=True, complete_flight_frames=flight['complete_frame_returns'],
                  original_disk_sha256=manifest['sha256'],observer_controls=controls,
                  instruction_counts_by_region=checked, physical_records=RECORD_COUNT,
                  bytes_per_record=RECORD_SIZE, first_tail_field_offset=TAIL_OFFSET,
                  disk_tails_all_zero=True, observed_record_accesses=dict(totals),
                  tail_accesses_in_profile=0, indirect_accesses_in_other_paths_excluded=False,
                  trdos_substituted=True, assembly_executed=False, native_execution=False)
    (reports / 'ActionRecordTailVerification.json').write_text(
        json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))


def inspect_iterator_caller_steps():
    """BC и выравнивание IY в шести прямых вызывающих циклах.

    Документация: ../../../Docs/ActionObjectRecords.md#штатные-прямые-вызовы-nextactiverecord
    """
    from pathlib import Path
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={r['slot']:r for r in manifest['entries']}
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    flow=json.loads(flow_bytes)
    code={r['address']:r for g in flow if g['name']=='Action' for r in g['instructions']}
    direct=[]
    checked=0
    # Проверка всех зарегистрированных прямых передач к итератору по оригинальным байтам.
    branch_pattern=r'(CALL|JP|JR)(?: ([A-Z]+),| )#([0-9A-F]{4})'
    for group in flow:
        for row in group['instructions']:
            raw=bytes.fromhex(row['hex'])
            start=entries[row['slot']]['offset']+row['offset']
            assert disk[start:start+len(raw)]==raw
            checked+=1
            match=re.fullmatch(branch_pattern,row['operation'])
            if match and int(match[3],16)==0xE6D1:
                assert group['name']=='Action'
                direct.append((row['address'],row['operation']))
    calls={0xE674:0xE66D,0xE6F4:0xE6ED,0xE714:0xE70D,
           0xE730:0xE729,0xE74C:0xE745,0xE994:0xE98D}
    assert set(direct)=={(pc,'CALL #E6D1') for pc in calls}|{(0xE6DE,'JP NZ,#E6D1')}
    iterator=[code[pc]['operation'] for pc in (0xE6D1,0xE6D3,0xE6D6,0xE6D8,0xE6D9,0xE6DC,0xE6DE,0xE6E1)]
    assert iterator==['ADD IY,BC','LD A,(IY+#01)','CP #80','RET NZ',
                      'LD A,(IY+#00)','CP #80','JP NZ,#E6D1','RET']
    assert [code[pc]['operation'] for pc in (0xF03D,0xF041,0xF045,0xF049)]==[
        'LD (IY+#01),#80','LD (IY+#00),#00','LD (IY+#18),#FF','RET']

    def walk(operations):
        profiles=[]
        for expected_call,root in calls.items():
            pending=[(root,None,None)]
            seen=set()
            reached=set()
            while pending:
                pc,bc,residue=state=pending.pop()
                if state in seen:
                    continue
                seen.add(state)
                assert len(seen)<500
                row=operations[pc]
                op=row['operation']
                next_pc=pc+len(bytes.fromhex(row['hex']))
                # Установка абстрактных значений из реальных подготовительных команд.
                if match:=re.fullmatch(r'LD BC,#([0-9A-F]{4})',op):
                    bc=int(match[1],16)
                elif match:=re.fullmatch(r'LD IY,#([0-9A-F]{4})',op):
                    residue=int(match[1],16)%64
                elif op=='CALL #E6D1':
                    assert pc==expected_call and bc==64 and residue==0,(hex(pc),bc,residue)
                    reached.add(pc)
                    # Тело итератора сохраняет BC, ADD IY,64 сохраняет остаток ноль.
                elif op=='CALL #F03D':
                    # Проверенные три записи пометки не меняют BC и IY.
                    pass
                elif op=='CALL #E6BE':
                    assert operations[next_pc]['operation']=='INC E'
                    after=next_pc+len(bytes.fromhex(operations[next_pc]['hex']))
                    assert operations[after]['operation']=='RET'
                    continue
                elif op.startswith('RET'):
                    assert op in ('RET','RET Z','RET NZ','RET NC','RET C')
                    if op=='RET':
                        continue
                elif match:=re.fullmatch(branch_pattern,op):
                    assert match[1] in ('JP','JR')
                    pending.append((int(match[3],16),bc,residue))
                    if not match[2]:
                        continue
                else:
                    assert re.fullmatch(r'LD [AE],(?:\(IY\+#12\)|[AED])|CP (?:#[0-9A-F]{2}|D)|INC [AE]|DEC A',op),(hex(pc),op)
                pending.append((next_pc,bc,residue))
            assert reached=={expected_call}
            profiles.append(dict(root=root,call_site=expected_call,abstract_states=len(seen),
                BC_at_every_iterator_call=64,IY_modulo_64_at_call=0,
                iterator_read_offsets_modulo_64=[0,1]))
        return profiles

    profiles=walk(code)
    # Проверка обнаружения подготовки шага, направляющего чтение в хвост.
    changed=dict(code)
    changed[0xE671]=dict(code[0xE671],operation='LD BC,#0066')
    try:
        walk(changed)
    except AssertionError:
        wrong_stride_rejected=True
    else:
        raise AssertionError('Шаг, направляющий чтение в хвост, не обнаружен')
    report=dict(passed=True,source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_instructions_checked=checked,direct_iterator_call_sites=sorted(calls),
        iterator_self_loop=0xE6DE,profiles=profiles,all_conditional_outcomes_followed=True,
        wrong_stride_negative_control_rejected=wrong_stride_rejected,
        tail_offsets_excluded_for_these_initialized_direct_call_paths=True,
        ordinary_helper_returns_and_preserved_control_flow_required=True,
        external_middle_entries_indirect_calls_mutations_and_IRQ_excluded=False,
        whole_object_tail_unusedness_proved=False,CPU_execution=False,
        assembly_executed=False,native_execution=False)
    (reports/'ActionRecordIteratorCallerStepsInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return report


def check_iterator_tail_reads():
    """Подставленные шаги NextActiveRecord из исходной базы перед пулом.

    Документация: ../../../Docs/ActionObjectRecords.md#условные-чтения-хвоста-итератором-nextactiverecord
    """
    from pathlib import Path
    from CheckActionParameterActivation import flat_action
    from CheckMusic import get_registers
    from skoolkit.simutils import A,F,SP,IYh,IYl

    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={r['slot']:r for r in manifest['entries']}
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    code={r['address']:r for g in json.loads(flow_bytes) if g['name']=='Action'
          for r in g['instructions']}
    original=flat_action()
    expected={0xE6D1:'ADD IY,BC',0xE6D3:'LD A,(IY+#01)',0xE6D6:'CP #80',0xE6D8:'RET NZ'}
    # Проверка настоящего тела итератора по TRD и перенесённому снимку ACTION.
    for pc,operation in expected.items():
        row=code[pc]
        assert row['operation']==operation
        raw=bytes.fromhex(row['hex'])
        start=entries[row['slot']]['offset']+row['offset']
        assert disk[start:start+len(raw)]==raw==bytes(original[pc:pc+len(raw)])
    targets={RECORDS_START+RECORD_SIZE*i+offset for i in range(RECORD_COUNT)
             for offset in range(TAIL_OFFSET,RECORD_SIZE)}
    assert len(targets)==650 and all(original[a]==0 for a in targets)

    class IteratorMemory(bytearray):
        recording=False

        def __getitem__(self,address):
            if self.recording and isinstance(address,int) and address in targets:
                self.reads.append((self.cpu.registers[PC],address))
            return super().__getitem__(address)

        def __setitem__(self,address,value):
            if self.recording:
                self.writes.append((address,value))
            super().__setitem__(address,value)

    memory=IteratorMemory(original)
    cpu=Simulator(memory)
    memory.cpu=cpu
    covered=set()
    # Проверка чтения каждого исходного хвостового нуля без изменения базы IY перед пулом.
    for target in sorted(targets):
        memory.recording=False
        put(memory,0xBFFE,[255,63])
        before=bytes(memory)
        step=target-1-0xA0C0
        cpu.registers[:]=get_registers(dict(PC=0xE6D1,SP=0xBFFE,IY=0xA0C0,
            BC=step,IX=0x2468,HL=0x1357,DE=0x4567),None,False)
        memory.reads=[]
        memory.writes=[]
        memory.recording=True
        for _ in range(8):
            if cpu.registers[PC]==0x3FFF:
                break
            cpu.run()
        else:
            raise AssertionError(('Итератор не вернулся',target,step))
        memory.recording=False
        assert memory.reads==[(0xE6D3,target)] and not memory.writes
        assert cpu.registers[IYh]*256+cpu.registers[IYl]==target-1
        assert (cpu.registers[A],cpu.registers[F],cpu.registers[SP])==(0,0x87,0xC000)
        assert bytes(memory)==before
        covered.add(target)
    assert covered==targets
    report=dict(passed=True,source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_instructions_checked=len(expected),cases=650,initial_IY=0xA0C0,
        BC_formula='target_minus_1_minus_A0C0',BC_interval_inclusive=[0x66,0x6BE],
        target_read_PC=0xE6D3,physical_records=26,tail_bytes_per_record=25,
        all_650_original_zero_bytes_read=True,all_returns_A_0_F_87=True,
        full_RAM_unchanged=True,CPU_writes=0,
        offset_profiles=[dict(field=f'Unknown{offset:02X}',offset=offset,records=26,
            first_target=RECORDS_START+offset,last_target=RECORDS_START+25*64+offset,
            first_BC=0x3F+offset,last_BC=0x3F+offset+25*64)
            for offset in range(TAIL_OFFSET,RECORD_SIZE)],
        BC_values_prepared_not_derived_from_original_callers=True,
        all_registers_refresh_or_timing_compared=False,hardware_banking_executed=False,
        CPU_execution=True,IRQ_executed=False,assembly_executed=False,native_execution=False)
    (reports/'ActionRecordTailIteratorReadsVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return report


if __name__ == '__main__':
    main()
