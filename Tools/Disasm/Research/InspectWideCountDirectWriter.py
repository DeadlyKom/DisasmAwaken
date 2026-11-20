"""Прямой писатель SeedIndex и область результата свёртки всех входных зерён.

Документация: ../../../Docs/ActionWideMotionPrefix.md#прямой-писатель-счётчика
"""
from hashlib import sha256
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[3]


def mutated_absolute_stores(modified,by_region,disk_hash):
    """Изменяемые байты исходных LD (nn),r, с различением opcode и адреса."""
    candidates=[r for r in modified if re.fullmatch(
        r'LD \(#[0-9A-F]{4}\),(?:A|HL|DE|BC|SP|IX|IY)',r.get('target_operation',''))]
    assert {(r['region'],r['writer']) for r in candidates}=={
        ('D3D',0xDBB2),('Music',0xDFD3),('Music',0xE3A9)}
    sites=[]
    for mutation in candidates:
        row=by_region[mutation['target_region']][mutation['target_instruction']]
        assert row['operation']==mutation['target_operation']
        raw=bytes.fromhex(row['hex'])
        operand_start=row['address']+(2 if raw[0]==0xED else 1)
        address_bytes={operand_start,operand_start+1}
        changed=set(range(mutation['target'],mutation['target']+mutation['size']))
        # Различение записи адресного операнда и переключения первого байта команды.
        if mutation['region']=='D3D':
            assert raw==bytes.fromhex('ed430000') and changed==address_bytes
            kind='address_operand'
        else:
            assert raw in (bytes.fromhex('2298e0'),bytes.fromhex('2298e1'))
            assert changed=={row['address']} and not changed.intersection(address_bytes)
            kind='opcode_only'
        sites.append(dict(region=mutation['region'],writer=mutation['writer'],
            target=mutation['target'],size=mutation['size'],instruction=row['address'],
            operation=row['operation'],mutation_kind=kind,
            original_address=int.from_bytes(raw[-2:],'little')))
    d3d=by_region['D3D']
    for pc,operation in {0xDBAB:'LD HL,#FFFD',0xDBAE:'ADD HL,SP',0xDBAF:'LD B,(HL)',
        0xDBB0:'DEC HL',0xDBB1:'LD C,(HL)',0xDBB2:'LD (#DBC0),HL'}.items():
        assert d3d[pc]['operation']==operation
    path=ROOT/'Tools/Disasm/Reports/PreviewPerspectiveWorkStackDomainsInspection.json'
    proof_bytes=path.read_bytes()
    proof=json.loads(proof_bytes)
    assert proof['passed'] and proof['original_disk_sha256']==disk_hash
    assert proof['mutable_preserve_target_writer']==0xDBB2 and proof['mutable_preserve_target_operand']==0xDBC0
    assert proof['own_write_domain_relative_to_entry_SP']==[-6,-1]
    assert proof['single_vertex_domain_for_arbitrary_C6_cursor_inclusive']==[0xC5FA,0xC6FE]
    music_path=ROOT/'Tools/Disasm/Reports/MusicResetOpcodeDomainVerification.json'
    music_bytes=music_path.read_bytes()
    music=json.loads(music_bytes)
    assert music['passed'] and music['cases']==512 and music['opcode_domain']==[1,0x22]
    assert music['original_disk_sha256']==disk_hash
    assert music['source_script_sha256']==sha256(Path(__file__).read_bytes()).hexdigest()
    assert music['modified_code_sha256']==sha256((ROOT/'Tools/Disasm/Reports/ModifiedCode.json').read_bytes()).hexdigest()
    return dict(original_absolute_store_mutation_sites=sites,
        D3D_address_operand_count=1,Music_opcode_only_count=2,
        D3D_patch_address_relative_to_SP_at_DBAB=-4,
        D3D_existing_work_stack_proof='Tools/Disasm/Reports/PreviewPerspectiveWorkStackDomainsInspection.json',
        D3D_existing_work_stack_proof_sha256=sha256(proof_bytes).hexdigest(),
        D3D_proof_reexecuted=False,D3D_entry_work_SP_C600_to_C6FF_required=True,
        D3D_write_domain_inclusive=[0xC5FA,0xC6FE],count_688B_in_that_domain=False,
        Music_opcode_domain_model='Tools/Disasm/Reports/MusicResetOpcodeDomainVerification.json',
        Music_opcode_domain_model_sha256=sha256(music_bytes).hexdigest(),
        Music_model_reexecuted_in_static_scan=False,Music_registered_opcode_domain=[1,0x22],
        Music_full_frames_and_arbitrary_new_decoding_streams_proved=False,
        mutations_creating_stores_from_other_original_operations_exhausted=False,
        all_modified_address_or_indirect_writers_excluded=False)


def check_music_reset_opcodes():
    """Оба сброса скольжения, все B и реальное исполнение изменённой команды.

    Документация: ../../../Docs/ActionWideMotionPrefix.md#два-музыкальных-переключателя-opcode
    """
    from CheckMusic import Simulator,get_registers
    from skoolkit.simutils import A,F,B,C,H,L,PC,SP
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entry=next(r for r in manifest['entries'] if r['slot']==10)
    source=disk[entry['offset']:entry['offset']+entry['length']]
    flow_bytes=(ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    music={r['address']:r for g in json.loads(flow_bytes) if g['name']=='Music' for r in g['instructions']}
    modified_bytes=(ROOT/'Tools/Disasm/Reports/ModifiedCode.json').read_bytes()
    mutations=json.loads(modified_bytes)
    configs=((0xDFCD,0xDFD3,0xDFD6,0xDE2E,0xE098),
             (0xE3A3,0xE3A9,0xE3AC,0xDEBC,0xE198))
    # Проверка всех зарегистрированных пересечений двух opcode по физическим смещениям MUZ1.
    offsets={target-0xDB00 for _,_,_,target,_ in configs}
    touching=[r for r in mutations if r.get('target_slot')==10
              and offsets.intersection(range(r['target_offset'],r['target_offset']+r['size']))]
    assert {(r['region'],r['writer'],r['target'],r['size']) for r in touching}=={
        ('Music',0xDFD3,0xDE2E,1),('Music',0xE3A9,0xDEBC,1)}

    class ResetMemory(bytearray):
        recording=False
        def __setitem__(self,address,value):
            if self.recording:
                self.writes.append((address,value))
            super().__setitem__(address,value)

    profiles=[]
    for start,writer,stop,target,destination in configs:
        expected={start:'LD A,#01',start+2:f'DJNZ #{writer:04X}',start+4:'LD A,#22',
            writer:f'LD (#{target:04X}),A',target:f'LD (#{destination:04X}),HL'}
        # Проверка каждой исходной команды по дисковым байтам до изменения opcode в модели.
        for pc,operation in expected.items():
            row=music[pc]
            assert row['operation']==operation
            raw=bytes.fromhex(row['hex'])
            assert row['slot']==10 and row['offset']==pc-0xDB00
            assert source[row['offset']:row['offset']+len(raw)]==raw
        counts={1:0,0x22:0}
        for incoming_B in range(256):
            memory=ResetMemory(bytes(65536))
            memory[0xDB00:0xDB00+len(source)]=source
            memory[destination:destination+2]=b'\x5A\xA5'
            before=bytes(memory)
            cpu=Simulator(memory)
            flags=(73*incoming_B+19)&255
            cpu.registers[:]=get_registers(dict(PC=start,SP=0x8000,BC=(incoming_B<<8)|0x5A,
                HL=0x2468,DE=0x1357,AF=0xA500|flags),None,False)
            memory.writes=[]
            memory.recording=True
            # Исполнение селектора до следующего EXX, включая реальную запись opcode.
            for _ in range(5):
                if cpu.registers[PC]==stop:
                    break
                cpu.run()
            else:
                raise AssertionError(('Селектор не завершился',start,incoming_B))
            opcode=0x22 if incoming_B==1 else 1
            assert memory.writes==[(target,opcode)] and cpu.registers[A]==opcode
            assert cpu.registers[B]==(incoming_B-1)&255
            changed=bytearray(before)
            changed[target]=opcode
            assert bytes(memory)==changed
            memory.writes=[]
            cpu.registers[PC]=target
            # Исполнение настоящей трёхбайтовой команды после выбора opcode.
            cpu.run()
            memory.recording=False
            assert cpu.registers[PC]==target+3 and cpu.registers[SP]==0x8000
            assert cpu.registers[F]==flags and cpu.registers[H]*256+cpu.registers[L]==0x2468
            if opcode==1:
                assert not memory.writes and cpu.registers[B]*256+cpu.registers[C]==destination
            else:
                assert memory.writes==[(destination,0x68),(destination+1,0x24)]
                changed[destination:destination+2]=b'\x68\x24'
                assert cpu.registers[B]*256+cpu.registers[C]==0x005A
            assert bytes(memory)==changed
            counts[opcode]+=1
        assert counts=={1:255,0x22:1}
        profiles.append(dict(start=start,writer=writer,target=target,destination=destination,
            cases=256,opcode_01_cases=255,opcode_22_cases=1,
            opcode_22_requires_initial_B=1,initial_B_0_selects_01=True))
    report=dict(passed=True,source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        modified_code_sha256=sha256(modified_bytes).hexdigest(),cases=512,profiles=profiles,
        input_HL_fixture=0x2468,target_word_fixture=0xA55A,
        both_patched_instructions_really_executed=True,full_RAM_and_all_write_events_checked=True,
        opcode_domain=[1,0x22],only_registered_opcode_writers_found=2,
        new_store_address_operands_unchanged=True,count_688B_written=False,
        selector_prefix_only_not_full_music_frame=True,
        arbitrary_unregistered_writes_and_IRQ_excluded=False,
        CPU_execution=True,IRQ_executed=False,assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/MusicResetOpcodeDomainVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return report


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    by_region = {g['name']: {r['address']: r for r in g['instructions']} for g in flow}
    writers = []
    checked = absolute_stores = 0
    # Проверка всех инструкций по TRD, включая словные записи через предыдущий адрес.
    for group in flow:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            checked += 1
            match = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|HL|DE|BC|SP|IX|IY)', row['operation'])
            if not match:
                continue
            absolute_stores += 1
            address = int(match[1], 16)
            width = 1 if match[2] == 'A' else 2
            if any((address + i) & 65535 == 0x688B for i in range(width)):
                writers.append(dict(region=group['name'], pc=row['address'],
                    operation=row['operation'], slot=row['slot'], offset=row['offset'], width=width))
    assert [(r['region'], r['pc'], r['width']) for r in writers] == [('Controls', 0xDE1D, 1)]
    controls = by_region['Controls']
    assert controls[0xDE1A]['operation'] == 'CALL #DE9A'
    assert controls[0xDE1D]['operation'] == 'LD (#688B),A'

    # Проверка точного префикса свёртки и двух обменов, сохраняющих индекс в AF'.
    prefix = [r['operation'] for pc, r in sorted(controls.items()) if 0xDE9A <= pc <= 0xDEA7]
    assert prefix == ['PUSH BC', "EX AF,AF'", 'LD A,H', 'XOR L', 'XOR E', 'XOR D',
                      'AND #07', 'DEC A', 'JP P,#DEA7', 'XOR A', "EX AF,AF'"]
    middle = [r for pc, r in sorted(controls.items()) if 0xDEA8 <= pc < 0xDED9]
    assert not any(r['operation'] == "EX AF,AF'" for r in middle)
    assert {r['operation'] for r in middle if r['operation'].startswith('CALL ')} == {
        'CALL #6E2B', 'CALL #DD5D'}
    assert [controls[p]['operation'] for p in (0xDED9, 0xDEDA, 0xDEDB)] == ["EX AF,AF'", 'POP BC', 'RET']

    # Проверка обоих детей, они не обменивают AF и AF' и не вызывают другие процедуры.
    children = []
    for region, name in (('Action', 'ClassifyCoordinateRegion'), ('Controls', 'StepWordRandom')):
        function = next(f for f in functions if f['region'] == region and f['name'] == name)
        rows = [r for r in by_region[region].values() if r['slot'] == function['slot']
                and function['offset'] <= r['offset'] < function['end_offset']]
        assert rows
        assert not any(r['operation'] == "EX AF,AF'" or r['operation'].startswith('CALL ') for r in rows)
        children.append(dict(region=region, name=name, entry=function['address'], instructions=len(rows)))

    # Точная область XOR независимых полных байтов, без выборки отдельных слов зерна.
    domain = set(range(256))
    domains = [sorted(domain)]
    for _ in range(3):
        domain = {left ^ right for left in domain for right in range(256)}
        domains.append(sorted(domain))
    folded = {value & 7 for value in domain}
    result = {0 if ((value - 1) & 255) & 128 else value - 1 for value in folded}
    assert folded == set(range(8)) and result == set(range(7))
    # Проверка записи самомодификации, совпадение адреса имеет контекст банка Controls.
    modified = json.loads((reports / 'ModifiedCode.json').read_bytes())
    registration = [r for r in modified if r['region'] == 'Controls' and r['writer'] == 0xDE1D]
    assert len(registration) == 1
    assert registration[0]['target'] == 0x688B and registration[0]['target_region'] == 'Action'
    assert registration[0]['writer_bank'] == 1 and registration[0]['target_bank'] == 5
    action_entry = entries[17]
    # Исходный операнд находится внутри переносимого ядра, не по линейному смещению 088B.
    target_instruction = by_region['Action'][0x688A]
    assert target_instruction['operation'] == 'LD A,#00'
    assert target_instruction['slot'] == 17
    assert target_instruction['offset'] + 1 == registration[0]['target_offset']
    original_count = disk[action_entry['offset'] + registration[0]['target_offset']]
    assert original_count == 0
    modified_stores=mutated_absolute_stores(modified,by_region,manifest['sha256'])
    # Проверка обнаружения адресной записи вместо музыкального переключателя opcode.
    changed=[dict(r,target=r['target']+1) if r['region']=='Music' and r['writer']==0xDFD3 else r
             for r in modified]
    try:
        mutated_absolute_stores(changed,by_region,manifest['sha256'])
    except AssertionError:
        opcode_address_mixup_rejected=True
    else:
        raise AssertionError('Смешение адресного операнда и opcode не обнаружено')

    report = dict(passed=True, method='registered_absolute_writer_inventory_and_exact_seed_fold_domain',
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(),
        original_instructions_checked=checked, absolute_store_instructions=absolute_stores,
        operand=0x688B, original_operand=original_count, writers=writers,
        modified_code_sha256=sha256((reports/'ModifiedCode.json').read_bytes()).hexdigest(),
        original_absolute_store_mutations=modified_stores,
        opcode_address_mixup_negative_control_rejected=opcode_address_mixup_rejected,
        overlapping_word_stores_and_address_wrap_included=True,
        xor_domain_sizes_after_each_byte=[len(values) for values in domains],
        xor_domain_after_four_bytes_is_all_256_values=True,
        folded_domain=sorted(folded), result_domain=sorted(result),
        mathematical_seed_input_bits=32, no_sampling_of_seed_words=True,
        children_preserve_saved_alternate_AF_by_absence_of_EX_AF_AF=children,
        repeated_direct_writer_cannot_produce_count_above_6=True,
        assumptions=['исходные команды не изменены, кроме зарегистрированных операндов',
            'стек не перекрывает код и данные вызванной цепочки', 'IRQ не вмешиваются',
            'вызовы детей возвращаются обычным путём'],
        indirect_block_stack_and_modified_address_writers_excluded=False,
        count_above_6_globally_unreachable_proved=False,
        original_field_tail_purpose_proved=False, CPU_execution=False,
        assembly_executed=False, native_execution=False)
    (reports / 'WideCountDirectWriterInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: report[key] for key in ('passed', 'original_instructions_checked',
        'absolute_store_instructions', 'writers', 'result_domain')}, ensure_ascii=False))


if __name__ == '__main__':
    inspect()
