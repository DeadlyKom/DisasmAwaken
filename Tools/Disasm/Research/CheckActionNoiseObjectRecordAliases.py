"""Условные обращения шумового ROM IRQ к неизвестным хвостам FActionRecord."""
from hashlib import sha256
import json
from pathlib import Path

from CheckActionNoiseExit import COPY_SEED, R, NoiseIrqMemory, ROM48, ROM128, irq_noise_frame, put, run_to
from CheckActionNoiseLetterCase import LetterA, boot_noise, run_seeded_frame
from CheckIntro import ROOT
from ReferenceControlsPointRespawn import refresh
from Analyze import decoder


def refresh_writer_inventory():
    """Зарегистрированный код и физические ROM, отдельно от доказательства входа в найденный код."""
    reports=ROOT/'Tools/Disasm/Reports'
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    flow=json.loads(flow_bytes)
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    count=0
    for region in flow:
        for row in region['instructions']:
            raw=bytes.fromhex(row['hex']);start=entries[row['slot']]['offset']+row['offset']
            assert disk[start:start+len(raw)]==raw
            assert row['operation']!='LD R,A'
            count+=1
    roms=[]
    for path in (ROM48,*ROM128,ROOT/'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'):
        data=Path(path).read_bytes()
        candidates=[address for address in range(len(data)-1) if data[address:address+2]==b'\xED\x4F']
        is_dos=Path(path).name=='trdos504t.rom'
        assert candidates==([0x2EBF] if is_dos else [])
        sequence=[]
        if is_dos:
            instructions=decoder(data+bytes(0x10000-len(data))).disassemble(0x2EBE,0x2EC5,'h')
            assert [row.operation for row in instructions]==['POP AF','LD R,A','POP AF','LD I,A','DI']
            sequence=[dict(pc=row.address,operation=row.operation,hex=bytes(row.bytes).hex()) for row in instructions]
        roms.append(dict(rom=Path(path).name,sha256=sha256(data).hexdigest(),
                         physical_ED4F_candidates=candidates,register_restore_sequence=sequence))
    return dict(original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
                registered_instructions_checked=count,registered_game_LD_R_A_instructions=0,
                ROMs=roms,ordinary_disk_loading_executes_restore_sequence_proved=False,
                initial_native_R_bit7_established=False,generated_and_unregistered_code_exhausted=False)


class ObjectTailMemory(NoiseIrqMemory):
    watch_objects = False

    def __init__(self):
        super().__init__()
        self.object_accesses = []

    def observe_tail(self, mode, address, value):
        super().observe_tail(mode, address, value)
        if (self.watch_objects and isinstance(address, int) and 0xA100 <= address < 0xA780
                and (address - 0xA100) % 64 >= 0x27 and self.registers[24] < 0x4000):
            self.object_accesses.append((mode, self.registers[24], address, value))


def check_rom(path):
    rom = Path(path).read_bytes()
    words = [int.from_bytes(rom[0x10FE + seed:0x1100 + seed], 'little') for seed in range(256)]
    assert [seed for seed, word in enumerate(words) if word == 0xA72B] == [0x95]
    # Проверка зависимости найденных хвостовых псевдонимов от старшего разряда R.
    low_seed_tail_addresses = sorted({(iy + offset) & 65535 for iy in words[:128]
        for offset in (1, 7, 0x30, 0x40)
        if 0xA100 <= (iy + offset) & 65535 < 0xA780 and ((iy + offset - 0xA100) & 65535) % 64 >= 0x27})
    assert not low_seed_tail_addresses
    cpu = boot_noise(rom, memory_type=ObjectTailMemory)
    memory = cpu.memory
    entry_R=cpu.registers[R]
    assert entry_R & 128==0
    assert all(memory[address] == 0 for address in (0xA72C, 0xA732, 0xA76B))
    cpu.set_tracer(LetterA(cpu, 2))
    memory.watch_objects = True
    iy, increment = run_seeded_frame(cpu, words, 0x95, 0x5C3A)
    assert iy == 0xA72B and increment is None and not memory.object_accesses
    # Второй кадр сохраняет естественный ход R после подготовленного первого копирования.
    run_to(cpu, COPY_SEED)
    second_seed = refresh(cpu.registers[R], 2)
    assert second_seed & 128
    put(memory, 0x5C78, b'\xFF\xFF')
    observed, _, _, increment = irq_noise_frame(cpu, iy)
    assert observed == second_seed
    memory.watch_objects = False
    expected = [('read', 0x0045, 0xA76B, 0), ('write', 0x0045, 0xA76B, 1)]
    if rom[0x3870:0x3874] == bytes.fromhex('fdcb0166'):
        expected.append(('read', 0x3870, 0xA72C, 0))
    expected.extend([('read', 0x02FC, 0xA732, 0), ('read', 0x02FF, 0xA72C, 0),
                     ('read', 0x030B, 0xA72C, 0), ('write', 0x030B, 0xA72C, 0x20)])
    assert memory.object_accesses == expected, memory.object_accesses
    assert increment == dict(address=0xA76B, old=0, new=1, bank0=False)
    assert [memory[address] for address in (0xA72C, 0xA732, 0xA76B)] == [0x20, 0, 1]
    return dict(rom=Path(path).name, rom_sha256=sha256(rom).hexdigest(), first_copy_seed=0x95,
                prepared_noise_entry_R_before_probe=entry_R,
                probe_explicitly_sets_refresh_bit7=True,
                previous_frame_iy=iy, no_aliases_for_seed_bit7_clear=True,
                second_copy_seed=second_seed, second_frame_refresh_not_reassigned=True,
                accesses=[dict(mode=m, pc=pc, address=a, value=v, physical_bank=2)
                          for m, pc, a, v in expected], frame_increment=increment)


def inspect_full_signed_displacement_domain():
    """Полный байтовый индекс и d=-128..127, ../../../Docs/ActionObjectRecords.md#полный-диапазон-смещений-от-шумового-iy."""
    profiles=[]
    tails={0xA100+record*64+offset for record in range(26) for offset in range(0x27,0x40)}
    assert len(tails)==650
    for path in (ROM48,ROM128[1]):
        rom=Path(path).read_bytes()
        words=[int.from_bytes(rom[0x10FE+seed:0x1100+seed],'little') for seed in range(256)]
        aliases=[];low_count=0
        # Проверка всех 65536 сочетаний исходного IY и знакового индексного смещения.
        for seed,iy in enumerate(words):
            hits=[]
            for displacement in range(-128,128):
                address=(iy+displacement)&65535
                if address in tails:
                    hits.append(dict(displacement=displacement,address=address,
                        record=(address-0xA100)//64,field_offset=(address-0xA100)%64))
            if hits:
                aliases.append(dict(seed=seed,IY=iy,alias_count=len(hits),
                    first_address=min(row['address'] for row in hits),
                    last_address=max(row['address'] for row in hits)))
                if seed<128:low_count+=len(hits)
        assert low_count==0
        assert any(row['seed']==0x95 and row['IY']==0xA72B for row in aliases)
        profiles.append(dict(rom=Path(path).name,rom_sha256=sha256(rom).hexdigest(),
            seed_displacement_pairs=65536,bit7_clear_pairs=32768,
            bit7_clear_tail_alias_count=low_count,bit7_set_alias_seeds=aliases))
    report=dict(passed=True,profiles=profiles,physical_tail_bytes=650,
        signed_displacement_range=[-128,127],address_arithmetic_wraps_at_65536=True,
        scope='Арифметический адрес IY+d при IY из words ROM[10FE+seed]. Не доказывает достижимость seed, сохранение IY обработчиком, неизменность таблицы ROM, иные способы адресации или все игровые пути.',
        CPU_executed=False,IRQ_executed=False,assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ActionNoiseIYSignedDisplacementDomainInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2));return report


def inspect_rom_irq_indexed_graph():
    """Прямой граф IRQ фиксированной ROM, ../../../Docs/ActionObjectRecords.md#индексные-команды-в-графе-rom-irq."""
    import re
    profiles=[]
    tails={0xA100+record*64+offset for record in range(26) for offset in range(0x27,0x40)}
    for path in (ROM48,ROM128[1]):
        rom=Path(path).read_bytes();dis=decoder(rom+bytes(0x10000-len(rom)))
        pending=[0x38];seen={};open_edges=[];outputs=[];indexed=[];iy_changes=[]
        # Обход прямых целей и продолжений CALL, обеих сторон условий и циклов.
        while pending:
            pc=pending.pop()
            if pc in seen:continue
            if not 0<=pc<len(rom):
                open_edges.append(dict(target=pc,kind='outside_ROM'));continue
            row=dis.disassemble(pc,pc+1,'h')[0];op=row.operation;raw=bytes(row.bytes)
            assert rom[pc:pc+len(raw)]==raw
            seen[pc]=dict(address=pc,operation=op,hex=raw.hex())
            if 'IY' in op:
                if '(IY+' in op or '(IY-' in op:
                    assert raw[0]==0xFD and len(raw)>=3
                    displacement=raw[2] if raw[2]<128 else raw[2]-256
                    indexed.append(dict(address=pc,operation=op,hex=raw.hex(),displacement=displacement))
                else:iy_changes.append(seen[pc])
            if op.startswith('OUT '):outputs.append(seen[pc])
            branch=re.fullmatch(r'(CALL|JP|JR) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})',op)
            if branch:
                pending.append(int(branch[3],16))
                if branch[1]!='CALL' and branch[2] is None:continue
            elif op.startswith('DJNZ #'):pending.append(int(op.split('#')[1],16))
            elif op.startswith('RST #'):pending.append(int(op.split('#')[1],16))
            elif op in ('RET','RETI','RETN'):continue
            elif op.startswith(('JP ','CALL ','JR ','DEFB')) or op=='HALT':
                open_edges.append(dict(address=pc,operation=op,kind='unresolved_control'));continue
            pending.append(pc+len(raw))
        assert not open_edges and not iy_changes
        assert {row['displacement'] for row in indexed}=={1,7,0x30,0x40}
        aliases=[]
        # Вычисление адресов только для найденных индексных команд, без объявления их достижимыми.
        for seed in range(256):
            iy=int.from_bytes(rom[0x10FE+seed:0x1100+seed],'little')
            hits=[]
            for site in indexed:
                address=(iy+site['displacement'])&65535
                if address in tails:hits.append(dict(instruction=site['address'],operation=site['operation'],address=address))
            if hits:aliases.append(dict(seed=seed,IY=iy,access_candidates=hits))
        assert [row['seed'] for row in aliases]==[0x95]
        assert {hit['address'] for hit in aliases[0]['access_candidates']}=={0xA72C,0xA732,0xA76B}
        port_qualification=None
        if outputs:
            from CheckActionNoiseIrqAddressDomain import qualify_rom128_irq_output_ports
            qualification=qualify_rom128_irq_output_ports()
            assert qualification['rom_sha256']==sha256(rom).hexdigest()
            assert qualification['no_output_matching_7FFD_decode_mask_8002']
            port_qualification='Tools/Disasm/Reports/ActionNoiseRom128IrqOutputPortsInspection.json'
        profiles.append(dict(rom=Path(path).name,rom_sha256=sha256(rom).hexdigest(),
            fixed_image_graph_instructions=len(seen),indexed_sites=sorted(indexed,key=lambda row:row['address']),
            IY_changing_instructions=iy_changes,open_direct_control_edges=open_edges,
            output_instructions=outputs,ROM_selection_effects_of_outputs_not_resolved=False,
            output_port_qualification_report=port_qualification,
            tail_alias_candidates=aliases,seed_E3_has_no_indexed_tail_alias=True))
    report=dict(passed=True,entry=0x38,profiles=profiles,
        scope='Синтаксический граф прямых целей в неизменной ROM. Условия не вычисляются, CALL включает цель и продолжение, RET заканчивает локальный путь. Стековые цели RET и банковые эффекты OUT не доказываются. Арифметические совпадения не объявляются исполненными обращениями.',
        CPU_executed=False,IRQ_executed=False,all_native_IRQ_paths_proved=False,
        assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ActionNoiseRomIRQIndexedGraphInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,profiles=[dict(rom=row['rom'],instructions=row['fixed_image_graph_instructions'],
        indexed_sites=len(row['indexed_sites']),outputs=len(row['output_instructions'])) for row in profiles]),indent=2))
    return report


def main():
    writers=refresh_writer_inventory()
    profiles = [check_rom(path) for path in (ROM48, ROM128[1])]
    fields = [dict(address=0xA72C, instance='ActionObjectRecords.Record18', field='Unknown2C'),
              dict(address=0xA732, instance='ActionObjectRecords.Record18', field='Unknown32'),
              dict(address=0xA76B, instance='ActionObjectRecords.EndMarker', field='Unknown2B')]
    report = dict(passed=True, profiles=profiles, physical_fields=fields,
                  refresh_bit7_writer_inventory=writers,
                  actual_rom_irq_and_viewport_copy_executed=True,
                  refresh_bit7_and_frames_wrap_prepared=True, key_A_prepared_at_second_irq=True,
                  source_record_tail_purpose_proved=False, native_refresh_bit7_reachability_proved=False,
                  action_initialization_trdos_substituted=True,
                  native_execution=False, assembly_executed=False)
    (ROOT / 'Tools/Disasm/Reports/ActionNoiseObjectRecordAliasesVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Обе ROM: подтверждены условные IRQ-псевдонимы Unknown2C, Unknown32 и Unknown2B маркера.')


if __name__ == '__main__':
    main()
