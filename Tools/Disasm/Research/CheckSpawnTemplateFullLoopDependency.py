"""Младший байт ограничителя во всём цикле создания по каждой исходной строке.

Документация: ../../../Docs/ActionSpawnPhysicalRows.md#полный-цикл-создания-и-младший-байт
"""
from hashlib import sha256
import argparse
import json
import re

from CheckActionParameterActivation import flat_action
from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers
from skoolkit.simutils import IXh, IXl


class WatchedMemory(list):
    recording = False

    def __init__(self, data, ends):
        super().__init__(data)
        self.ends = set(ends)
        self.end_reads = []
        self.end_writes = []

    def __getitem__(self, address):
        if self.recording and isinstance(address, int) and (address in self.ends or address-1 in self.ends):
            self.end_reads.append(address)
        return super().__getitem__(address)

    def __setitem__(self, address, value):
        if self.recording and isinstance(address, int) and (address in self.ends or address-1 in self.ends):
            self.end_writes.append((address,value))
        super().__setitem__(address,value)


def execute(initial, row, ends, low):
    memory = WatchedMemory(initial, ends)
    end = row + 8
    memory[end] = low
    memory[0xA100:0xA140] = [0]*64
    memory[0xA101] = 0x80
    memory[0xA140:0xA142] = [0x80,0x80]
    memory[0xBFFE:0xC000] = [255,63]
    memory[0x792E] = 16
    cpu = Simulator(memory)
    cpu.registers[:] = get_registers({'PC':0x78A1,'SP':0xBFFE,'IX':row,
                                     'HL':0,'DE':0,'BC':0,'^HL':0,'^DE':0,'^BC':0},None,False)
    memory.recording = True
    for _ in range(2000):
        if cpu.registers[PC]==0x3FFF:
            break
        cpu.run()
    else:
        raise AssertionError(('Цикл не завершился',row,low,cpu.registers[PC]))
    memory.recording = False
    assert cpu.registers[SP]==0xC000
    assert cpu.registers[IXh]*256+cpu.registers[IXl]==end
    assert memory.end_reads==[end+1] and not memory.end_writes
    assert memory[0xA112]==0x12 and memory[0xA101]!=0x80
    return memory,list(cpu.registers)


def inspect_access_domains():
    """Все ветви одной исходной строки, координатные суммы не ограничены фикстурой."""
    flat = flat_action()
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow = json.loads((reports / 'ControlFlow.json').read_bytes())
    code = {row['address']: row for region in flow if region['name'] == 'Action'
            for row in region['instructions'] if 0x78A1 <= row['address'] < 0x794B
            or 0xE9A1 <= row['address'] < 0xE9C2 or 0xF03D <= row['address'] < 0xF04A}
    for row in code.values():
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset+len(raw)] == raw == bytes(flat[row['address']:row['address']+len(raw)])
    # Точные тела помощников задают область записей и сохраняют IX.
    search = ['LD IY,#A0C0', 'LD DE,#0040', 'ADD IY,DE', 'LD A,(IY+#01)', 'CP #80',
              'JR NZ,#E9A8', 'LD A,(IY+#00)', 'CP #80', 'RET Z', 'LD A,(IY+#18)',
              'LD (IY+#18),#00', 'INC A', 'JR Z,#E9A8', 'RET']
    release = ['LD (IY+#01),#80', 'LD (IY+#00),#00', 'LD (IY+#18),#FF', 'RET']
    assert [code[pc]['operation'] for pc in sorted(code) if 0xE9A1 <= pc < 0xE9C2] == search
    assert [code[pc]['operation'] for pc in sorted(code) if 0xF03D <= pc < 0xF04A] == release
    pointers = [flat[0x7799+2*i] + 256*flat[0x779A+2*i] for i in range(16)]
    assert len(set(pointers)) == 16
    ends = {pointer+8 for pointer in pointers}
    assert all(flat[end:end+2] == [255, 128] for end in ends)
    # Абстрактные A/Z и смещение IX, обе ветви переполнения допускаются независимо.
    pending = [(0x78A1, 0, None, None)]
    visited = set()
    reads = set()
    stores = set()
    exits = set()
    while pending:
        state = pending.pop()
        if state in visited:
            continue
        visited.add(state)
        pc, shift, accumulator, zero = state
        row = code[pc]
        operation = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        targets = [following]
        if operation == 'CALL #E9A1':
            accumulator = zero = None
        elif operation == 'CALL #F03D':
            pass
        elif operation == 'RET Z':
            if zero is not False:
                exits.add(pc)
            targets = [] if zero is True else targets
        elif operation.startswith(('JP ', 'JR ')):
            target = int(operation.rsplit('#', 1)[1], 16)
            assert target != 0x78A1, 'Неожиданное продолжение после исходного ограничителя'
            if ',#' not in operation:
                targets = [target]
            elif operation.startswith('JP PO,'):
                targets = [following, target]
            else:
                assert operation.startswith('JR Z,')
                targets = [target] if zero is True else [following] if zero is False else [following, target]
        elif operation == 'XOR A':
            accumulator, zero = 0, True
        elif operation == 'INC A':
            accumulator = None if accumulator is None else (accumulator+1) & 255
            zero = None if accumulator is None else accumulator == 0
        elif operation == 'OR A':
            zero = None if accumulator is None else accumulator == 0
        elif operation.startswith('ADC HL,'):
            zero = None
        elif operation == 'ADD IX,BC':
            assert code[pc-3]['operation'] == 'LD BC,#0008' and shift == 0
            shift = 8
        elif '(IX+#' in operation:
            match = re.fullmatch(r'LD ([ABC]),\(IX\+#([0-9A-F]{2})\)', operation)
            assert match, operation
            offset = shift + int(match[2], 16)
            reads.add(offset)
            if match[1] == 'A':
                accumulator = 128 if offset == 9 else None
        elif operation == 'CP #80':
            assert pc == 0x793D and accumulator == 128
            zero = True
        elif operation.startswith('LD (IY+#'):
            match = re.fullmatch(r'LD \(IY\+#([0-9A-F]{2})\),(?:[ALH]|#[0-9A-F]{2})', operation)
            assert match, operation
            stores.add(int(match[1], 16))
        elif operation == 'LD (#792E),A':
            pass
        else:
            assert operation in ('EXX', 'PUSH HL', 'PUSH DE', 'PUSH BC', 'POP HL', 'POP DE',
                                 'POP BC', 'EX DE,HL', 'LD BC,#0008'), operation
        pending.extend((target, shift, accumulator, zero) for target in targets)
    assert reads == set(range(8)) | {9}
    assert exits == {0x78A4, 0x7942}
    # При сохранённом маркере A740 помощник не выходит из реального пула.
    pool = set(range(0xA100, 0xA740, 64))
    data_addresses = {row+offset for row in pool for offset in stores | {0, 1, 24}}
    assert not (data_addresses & ends)
    assert not ({row+offset for row in pointers for offset in reads} & ends)
    # Поиск прямых адресных кандидатов включает предшествующий байт для двухбайтового доступа.
    source_map = json.loads((reports / 'SourceMap.json').read_bytes())
    candidates = []
    checked = 0
    for region in flow:
        for instruction in region['instructions']:
            raw = bytes.fromhex(instruction['hex'])
            offset = entries[instruction['slot']]['offset'] + instruction['offset']
            assert disk[offset:offset+len(raw)] == raw
            checked += 1
            values = {int(value, 16) for value in re.findall(
                r'#([0-9A-F]{4})(?![0-9A-F])', instruction['operation'])}
            for value in sorted(values):
                overlapping = sorted(ends & {value, value+1})
                if not overlapping:
                    continue
                owners = [item for item in source_map if item['kind'] == 'code'
                          and item['slot'] == instruction['slot']
                          and item['offset'] <= instruction['offset'] < item['offset']+item['length']]
                assert len(owners) == 1
                candidates.append(dict(region=region['name'], pc=instruction['address'],
                                       operation=instruction['operation'], slot=instruction['slot'],
                                       offset=instruction['offset'], path=owners[0]['path'],
                                       numeric_target=value, overlapping_low_bytes=overlapping))
    assert len(candidates) == 1
    candidate = candidates[0]
    assert (candidate['region'], candidate['pc'], candidate['operation'], candidate['slot']) == (
        'Station', 0x775A, 'JP #77D4', 4)
    target = next(item for item in source_map if item['path'] == candidate['path'])
    assert target['origin'] <= 0x77D4 < target['origin']+target['length']
    assert target['path'] == 'Source/Station/DrawSystemInfoPanel.asm'
    candidate.update(target_path=target['path'], target_slot=target['slot'],
                     target_offset=target['offset']+0x77D4-target['origin'],
                     context='station_code_overlay_not_ACTION_template_data', data_read=False)
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
                  original_instructions_checked=len(code), abstract_states=len(visited),
                  template_count=16, template_read_offsets=sorted(reads),
                  object_write_offsets=sorted(stores), exit_sites=sorted(exits),
                  low_terminator_read_or_write=False, all_overflow_branches_included=True,
                  coordinate_values_not_restricted=True, pool_end_marker_preserved_required=True,
                  stack_and_code_nonalias_required=True, interrupts_excluded=True,
                  helper_bodies_checked=True, global_unusedness_proved=False,
                  literal_scan_instructions_checked=checked, direct_numeric_candidates=candidates,
                  literal_scan_scope='exact_16_bit_immediates_and_one_byte_predecessor_for_word_access',
                  indirect_or_computed_addresses_excluded_from_literal_scan=True,
                  new_CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'SpawnTemplateLoopAccessDomainsInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False))


def main():
    reports=ROOT/'Tools/Disasm/Reports'
    flat=flat_action()
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    flow=json.loads((reports/'ControlFlow.json').read_bytes())
    checked=0
    for region in flow:
        if region['name']!='Action':
            continue
        for row in region['instructions']:
            if 0x78A1<=row['address']<0x7946:
                raw=bytes.fromhex(row['hex']);start=entries[row['slot']]['offset']+row['offset']
                assert disk[start:start+len(raw)]==raw==bytes(flat[row['address']:row['address']+len(raw)])
                checked+=1
    source_map=json.loads((reports/'SourceMap.json').read_bytes())
    table=next(row for row in source_map if row['path']=='Source/Action/Data/SpawnTemplates.asm')
    start=entries[table['slot']]['offset']+table['offset']
    assert disk[start:start+table['length']]==bytes(flat[0x7799:0x7859])
    pointers=[flat[0x7799+2*i]+256*flat[0x779A+2*i] for i in range(16)]
    ends=[row+8 for row in pointers]
    assert len(set(pointers))==16 and all(flat[end:end+2]==[255,128] for end in ends)
    cases=0
    for row in pointers:
        baseline,registers=execute(flat,row,ends,255)
        for low in range(256):
            actual,actual_registers=execute(flat,row,ends,low)
            expected=baseline.copy();expected[row+8]=low
            assert actual==expected,(row,low)
            assert actual_registers==registers,(row,low)
            cases+=1
    # Положительный контроль наблюдателя после всех CPU-профилей, чтение младшего байта должно обнаруживаться.
    actual.recording=True
    assert actual[row+8]==255
    actual.recording=False
    assert actual.end_reads==[row+9,row+8]
    result=dict(passed=True,original_disk_sha256=manifest['sha256'],
                original_template_count=16,variant_profiles=cases,baseline_profiles=16,
                original_loop_instructions_checked=checked,loop_entry=0x78A1,
                low_byte_values_per_template=256,one_free_object_record=True,
                initial_primary_and_alternate_vectors_zero=True,
                full_65536_byte_RAM_compared=True,all_CPU_registers_including_R_and_time_equal=True,
                only_expected_source_low_byte_differs=True,low_byte_reads=0,low_byte_writes=0,
                high_byte_read_once_per_profile=True,all_16_original_templates_created_record=True,
                observer_positive_control_passed=True,template_selector_prefix_executed=False,
                arbitrary_vector_and_capacity_products_exhausted=False,interrupts_executed=False,
                global_unusedness_proved=False,assembly_executed=False,native_execution=False)
    (reports/'SpawnTemplateFullLoopDependencyVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Полный цикл: 16 шаблонов, 4096 вариантов младшего байта, состояние совпало кроме исходной ячейки.')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inspect-access-domains', action='store_true')
    args = parser.parse_args()
    inspect_access_domains() if args.inspect_access_domains else main()
