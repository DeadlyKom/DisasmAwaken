"""Прямые чтения QuadrantCode и условный псевдоним таблицы переходов KARTA.

Документация: ../../../Docs/ArcWorkspace.md#прямые-чтения-байта-и-соседнего-слова
"""
from hashlib import sha256
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[3]


def conditional_clip_dispatch_alias(flow,disk,entries):
    """Код D вне девяти допустимых сторон читает QuadrantCode как старший байт цели."""
    from collections import Counter
    from CheckActionParameterActivation import RecordedBanks
    from CheckMusic import Simulator,get_registers,PC,SP
    from skoolkit.simutils import H,L
    code={row['address']:row for group in flow if group['name']=='Map'
          for row in group['instructions'] if 0xD48B<=row['address']<0xD4DD}
    # Проверка исходных байтов всего диспетчера и двух разнесённых чтений цели.
    for pc,row in code.items():
        raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
        assert disk[offset:offset+len(raw)]==raw
    assert code[0xD4D0]['operation']=='LD H,#DE'
    assert [code[pc]['operation'] for pc in (0xD4D2,0xD4D3,0xD4D4,0xD4D5,0xD4DC)]==[
        'LD E,(HL)','INC H','LD D,(HL)','EX DE,HL','JP (HL)']
    valid_sides=(0,1,2,4,5,6,8,9,10)
    valid_codes=[((side^15)<<4)|side for side in valid_sides]
    valid_indices=set()
    # Проверка всех 81 пар настоящих кодов с исходным обменом внутреннего первого конца.
    for first in valid_codes:
        for second in valid_codes:
            if first==0xF0:first_code,second_code=second,first
            else:first_code,second_code=first,second
            valid_indices.add(((~first_code)&0xF0)|(second_code&15))
    assert 0xAD not in valid_indices and 0x2D not in valid_codes
    class ObservedMemory(RecordedBanks):
        def __getitem__(self,address):
            value=super().__getitem__(address)
            if getattr(self,'recording',False) and address==0xDFAD:
                self.quadrant_reads.append((self.instruction_pc,address,value))
            return value
    entry=entries[7];source=disk[entry['offset']:entry['offset']+entry['length']]
    low=source[0x1EAD];targets=[]
    # Проверка всех байтов QuadrantCode, коды 5A и 2D намеренно задают недопустимый индекс AD.
    for quadrant in range(256):
        banks=[bytearray(0x4000) for _ in range(8)]
        banks[1][:len(source)]=source
        memory=ObservedMemory(banks=banks,out7ffd=0x11)
        memory[0xDE33]=0x5A;memory[0xDE38]=0x2D;memory[0xDFAD]=quadrant
        memory[0xBFFE]=255;memory[0xBFFF]=63
        expected=[bank.copy() for bank in memory.banks]
        expected[1][0x1E3A]=1;expected[1][0x1E3B]=0
        expected[2][0x3FF8:0x3FFE]=bytes.fromhex('DDD4')*3
        writes=[(1,0x1E3A,1),(1,0x1E3B,0)]
        writes.extend((2,offset,value) for offset,value in enumerate(bytes.fromhex('DDD4')*3,0x3FF8))
        cpu=Simulator(memory)
        cpu.registers[:]=get_registers(dict(PC=0xD48B,SP=0xBFFE),None,False)
        memory.quadrant_reads=[];memory.writes=[];memory.recording=True
        for _ in range(64):
            pc=cpu.registers[PC];memory.instruction_pc=pc
            cpu.run()
            if pc==0xD4DC:break
        else:raise AssertionError('Не достигнут табличный JP (HL)')
        memory.recording=False
        target=(quadrant<<8)|low
        assert cpu.registers[PC]==target and (cpu.registers[H]<<8|cpu.registers[L])==target
        assert cpu.registers[SP]==0xBFF8 and memory.o7ffd==0x11
        assert memory.quadrant_reads==[(0xD4D4,0xDFAD,quadrant)]
        assert Counter(memory.writes)==Counter(writes)
        assert all(actual==wanted for actual,wanted in zip(memory.banks,expected))
        targets.append(target)
    return dict(CPU_profiles=256,entry=0xD48B,first_ClipCodes=0x5A,second_ClipCodes=0x2D,
        second_code_not_emitted_by_normal_outcode_classifier=True,dispatch_index=0xAD,
        indirect_read_PC=0xD4D4,quadrant_address=0xDFAD,physical_bank=1,
        low_byte_address=0xDEAD,low_byte_value=low,
        target_words_by_QuadrantCode=targets,full_eight_bank_RAM_and_write_multiplicity_compared=True,
        fake_return_words=3,SP_after_indirect_jump=0xBFF8,target_instruction_executed=False,
        valid_code_pair_combinations_checked=81,valid_dispatch_indices=sorted(valid_indices),
        valid_code_pairs_never_select_AD=True,
        original_dispatch_instructions_checked=len(code),
        CPU_helper_source_sha256={name:sha256((Path(__file__).parent/name).read_bytes()).hexdigest()
            for name in ('CheckMusic.py','CheckActionParameterActivation.py')},
        native_path_to_invalid_codes_proved=False,IRQ_executed=False,assembly_executed=False)


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    code = {row['address']: row for group in flow if group['name'] == 'Map'
            for row in group['instructions']}

    # Проверяем прямые обращения всех модулей, не смешивая числовой адрес с доказательством банка.
    all_regions_accesses = []
    checked_instructions = 0
    for region in flow:
        for row in region['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            checked_instructions += 1
            load = re.fullmatch(r'LD (A|HL|DE|BC|IX|IY|SP),\(#([0-9A-F]{4})\)', row['operation'])
            store = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|HL|DE|BC|IX|IY|SP)', row['operation'])
            if not (load or store):
                continue
            register, address = (load[1], int(load[2], 16)) if load else (store[2], int(store[1], 16))
            width = 1 if register == 'A' else 2
            if any(((address + index) & 0xFFFF) == 0xDFAD for index in range(width)):
                all_regions_accesses.append(dict(region=region['name'], pc=row['address'],
                    slot=row['slot'], operation=row['operation'], width=width,
                    kind='read' if load else 'write'))
    assert len(all_regions_accesses) == 14
    assert all(row['region'] == 'Map' for row in all_regions_accesses)
    assert [row['pc'] for row in all_regions_accesses if row['kind'] == 'write'] == [0xC09E]

    # Поиск абсолютных загрузок, чей байт или слово перекрывает QuadrantCode.
    reads = []
    addresses = sorted(code)
    for index, pc in enumerate(addresses):
        match = re.fullmatch(r'LD (A|HL|DE|BC|IX|IY|SP),\(#([0-9A-F]{4})\)',
                             code[pc]['operation'])
        if not match:
            continue
        start = int(match[2], 16)
        width = 1 if match[1] == 'A' else 2
        if start <= 0xDFAD < start + width:
            reads.append(dict(pc=pc, operation=code[pc]['operation'], start=start,
                width=width, register=match[1], context=[dict(pc=q,
                operation=code[q]['operation']) for q in addresses[index:index + 9]]))

    # Проверка полного списка прямых чтений, включая слово от предыдущего адреса.
    byte_pcs = [0xE044, 0xE05F, 0xE0F9, 0xE11E, 0xE165, 0xE194, 0xE1AC]
    word_pcs = [0xDFE6, 0xE0C6, 0xE12A, 0xE176, 0xE20C, 0xE27C]
    assert [r['pc'] for r in reads if r['width'] == 1] == byte_pcs
    assert [r['pc'] for r in reads if r['width'] == 2] == word_pcs
    assert all(r['start'] == 0xDFAD for r in reads)
    assert all(r['register'] == ('A' if r['width'] == 1 else 'DE') for r in reads)

    # Проверка следующей инструкции после каждого байтового чтения.
    for pc in byte_pcs:
        assert code[pc + 3]['operation'] in ('BIT 0,A', 'BIT 1,A')

    # Проверка трёх загрузок слова перед корнем, E554 получает радиус в D.
    for pc, prefix in ((0xE0C6, ['LD A,C']), (0xE12A, ['LD A,C']),
                       (0xE176, ['LD A,(#DFC2)', 'ADD A,B'])):
        following = [code[q]['operation'] for q in addresses if q > pc]
        assert following[:len(prefix) + 1] == prefix + ['CALL #E554']

    # Проверка двух помощников, отрицательный радиус берётся из D, а не из E.
    for pc in (0xE20C, 0xE27C):
        following = [code[q]['operation'] for q in addresses if q > pc]
        assert following[:6] == ['LD A,D', 'NEG', 'EXX', 'LD C,A', 'LD E,#00', 'EXX']

    report = dict(passed=True, method='all_registered_regions_absolute_LD_accesses_and_Map_consumer_inventory',
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        all_registered_instructions_checked=checked_instructions,
        all_regions_absolute_LD_accesses=all_regions_accesses,
        SP_word_loads_and_stores_included=True,
        numeric_absolute_accesses_outside_Map_found=False,
        arbitrary_region_bank_contexts_proved=False,
        registered_Map_instructions_checked=len(code), quadrant_address=0xDFAD,
        direct_byte_reads=len(byte_pcs), direct_word_reads=len(word_pcs), reads=reads,
        word_read_from_previous_byte_found=False,
        all_direct_byte_reads_immediately_test_bit_0_or_1=True,
        word_reads_preserve_full_quadrant_byte_in_E=True,
        conditional_invalid_clip_dispatch_alias=conditional_clip_dispatch_alias(flow,disk,entries),
        indirect_and_block_read_graph_complete=False, generated_code_checked=False,
        global_high_bit_purpose_proved=False, assembly_executed=False,
        CPU_execution=True,CPU_execution_scope='256_prepared_invalid_clip_code_dispatch_prefixes',native_execution=False)
    (reports / 'ArcQuadrantDirectReadsInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: report[key] for key in ('passed', 'registered_Map_instructions_checked',
        'direct_byte_reads', 'direct_word_reads')}, ensure_ascii=False))
    return report


if __name__ == '__main__':
    inspect()
