"""Адресный домен выбранных IM1-обработчиков при системном IY во время загрузки.

Документация: ../../../Docs/ActionNewsOrdersAndJumpCost.md#адресный-домен-системного-irq
"""
from contextlib import redirect_stdout
from collections import Counter
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path

from CheckActionNoiseIrqAddressDomain import check_rom, walk_irq, qualify_rom128_irq_output_ports
from CheckActionNoiseExit import ROOT, ROM48, ROM128, flat_action
from Analyze import decoder
from CheckMusic import Simulator, PC, SP, IFF, get_registers


NEWS_START, NEWS_END = 0x9C41,0x9C88
STACK_RANGES = ((0x4F00,0x5000),(0x5F00,0x6000))


def dos_iy_candidates(rom):
    """Байтовый наднабор возможных изменений IY, без признания всех совпадений исполняемым кодом."""
    opcodes = {0x09,0x19,0x29,0x39,0x21,0x23,0x2B,0x2A,0xE1,0xE3,
               0x24,0x25,0x26,0x2C,0x2D,0x2E,*range(0x60,0x70)}
    dis = decoder(rom+bytes(65536-len(rom)))
    candidates = []
    assert rom[-1] != 0xFD
    for pc in range(len(rom)-1):
        if rom[pc] != 0xFD or rom[pc+1] not in opcodes:
            continue
        instruction = dis.disassemble(pc,pc+1,'h')[0]
        assert pc+len(instruction.bytes) <= len(rom)
        candidates.append(dict(pc=pc,operation=instruction.operation,hex=bytes(instruction.bytes).hex()))
    assert [(r['pc'],r['operation']) for r in candidates] == [
        (0x00A1,'LD IY,#5C3A'),(0x295B,'ADD IY,DE'),(0x2ED5,'POP IY')]
    # Проверка перекрытия кандидата с операндом CALL в конкретном последовательном представлении.
    context = dis.disassemble(0x294A,0x2961,'h')
    assert any(r.address == 0x295A and r.operation == 'CALL #19FD' and bytes(r.bytes) == bytes.fromhex('cdfd19')
               for r in context)
    assert 0x295B not in {r.address for r in context}
    # Проверка контекста восстановления IY, предшествующий DI сам по себе не устанавливает источник снятого слова.
    restore = dis.disassemble(0x2EC4,0x2EDD,'h')
    assert restore[0].operation == 'DI'
    assert any(r.address == 0x2ED5 and r.operation == 'POP IY' for r in restore)
    candidates[0]['meaning'] = 'literal_system_IY_assignment'
    candidates[1]['meaning'] = 'inside_CALL_operand_in_decoding_from_294A'
    candidates[2]['meaning'] = 'IY_restored_from_stack_in_decoding_from_2EC4'
    return dict(byte_scan_includes_data_and_operand_positions=True,possible_opcode_candidates=candidates,
        code_context_294A=[dict(pc=r.address,operation=r.operation,hex=bytes(r.bytes).hex()) for r in context],
        code_context_2EC4=[dict(pc=r.address,operation=r.operation,hex=bytes(r.bytes).hex()) for r in restore],
        alternate_entries_or_indirect_control_transfers_excluded=False,
        POP_IY_stack_word_provenance_established=False,
        whole_file_load_IY_invariant_proved=False)


def inspect_saved_iy_frame(rom):
    """Совместимость исходных фрагментов сохранения и восстановления произвольного IY."""
    dis = decoder(rom+bytes(65536-len(rom)))
    save = dis.disassemble(0x2A56,0x2A6F,'h')
    restore = dis.disassemble(0x2EBC,0x2ED7,'h')
    assert [r.operation for r in save] == ['PUSH AF','PUSH BC','PUSH DE','PUSH HL','PUSH IX','PUSH IY',
        'EXX','PUSH BC','PUSH DE','PUSH HL',"EX AF,AF'",'PUSH AF','LD A,I','PUSH AF','LD A,R',
        'PUSH AF','LD HL,#0000','ADD HL,SP','PUSH HL']
    assert any(r.address == 0x2ED5 and r.operation == 'POP IY' for r in restore)
    memory = bytearray(65536)
    memory[:len(rom)] = rom
    cpu = Simulator(memory)
    entry_sp = 0x5FFF
    for value in range(65536):
        cpu.registers[:] = get_registers({'PC':0x2A56,'SP':entry_sp,'IY':value,'IX':0xABCD,
            'HL':0x1357,'DE':0x2468,'BC':0x369C,'AF':0x5AA5,
            '^HL':0x47AD,'^DE':0x58BE,'^BC':0x69CF,'^AF':0xC33C},None,False)
        cpu.registers[IFF] = value&1
        for _ in range(len(save)):
            cpu.run()
        r = cpu.registers
        assert r[PC] == 0x2A6F and r[SP] == entry_sp-26
        frame = r[SP]
        assert memory[frame+14]+256*memory[frame+15] == value
        # Подмена только текущего IY перед входом восстановителя, сохранённое слово остаётся исходным.
        r[10],r[11] = (value^65535)>>8,(value^65535)&255
        r[PC] = 0x2EBC
        for _ in range(25):
            if r[PC] == 0x2ED7:
                break
            cpu.run()
        else:
            raise AssertionError(('Фрагмент восстановления не завершился',value,r[PC]))
        assert r[10]*256+r[11] == value and r[SP] == entry_sp-10 and r[IFF] == 0
    return dict(IY_values=65536,save_entry=0x2A56,save_stop=0x2A6F,
        restore_entry=0x2EBC,restore_stop=0x2ED7,prepared_entry_SP=entry_sp,
        frame_SP=entry_sp-26,IY_word_offset=14,PUSH_IY=0x2A5C,POP_IY=0x2ED5,
        current_IY_inverted_before_restore=True,original_CPU_fragments_executed=True,
        all_IY_values_restored=True,full_disk_snapshot_cycle_executed=False,
        active_file_load_path_reaching_restore_proved=False)


def inspect_command_dispatch(rom):
    """Исходный выбор машинного сервиса из таблицы, без исполнения выбранного обработчика."""
    table = []
    cursor = 0x288C
    while rom[cursor] != 255:
        table.append(dict(address=cursor,command=rom[cursor],target=int.from_bytes(rom[cursor+1:cursor+3],'little')))
        cursor += 3
        assert cursor < 0x290F
    assert [r['command'] for r in table] == list(range(25))
    assert table[14] == dict(address=0x28B6,command=14,target=0x290F)
    memory = bytearray(65536)
    memory[:len(rom)] = rom
    cpu = Simulator(memory)
    targets = {r['command']:r['target'] for r in table}
    # Сравнение с C предшествует проверке ограничителя, FF читает указатель из следующих байтов кода.
    terminator_alias = int.from_bytes(rom[cursor+1:cursor+3],'little')
    assert terminator_alias == 0xCDF5
    targets[255] = terminator_alias
    stops = set(targets.values())|{0x01D3}
    profiles = []
    for command in range(256):
        entry_sp = 0x5F00
        saved_af = (command*257)^0xA55A
        input_hl,input_de = 0x1357,0x2468
        iy = (command*257)^0x5C3A
        memory[entry_sp],memory[entry_sp+1] = saved_af&255,saved_af>>8
        memory[0x5D02],memory[0x5D03] = input_hl&255,input_hl>>8
        memory[0x5D04],memory[0x5D05] = input_de&255,input_de>>8
        cpu.registers[:] = get_registers({'PC':0x2866,'SP':entry_sp,'BC':command,'IY':iy},None,False)
        for count in range(500):
            if cpu.registers[PC] in stops:
                break
            cpu.run()
        else:
            raise AssertionError(('Селектор не завершился',command,cpu.registers[PC]))
        r = cpu.registers
        assert r[PC] == targets.get(command,0x01D3)
        assert r[0]*256+r[1] == saved_af and r[10]*256+r[11] == iy
        if command in targets:
            assert r[SP] == entry_sp and memory[entry_sp]+256*memory[entry_sp+1] == 0x01D3
            assert r[6]*256+r[7] == input_hl and r[4]*256+r[5] == input_de
        else:
            assert r[SP] == entry_sp+2
        profiles.append(dict(command=command,target=r[PC],SP=r[SP],instructions=count,
                             terminator_alias=command == 255))
    return dict(entry=0x2866,table_address=0x288C,terminator_address=cursor,table=table,
        command_values=256,profiles=profiles,C0E_target=0x290F,handler_not_executed=True,
        saved_AF_and_IY_preserved=True,HL_DE_restored_for_registered_commands=True,
        selected_handler_return_word=0x01D3,dispatcher_prologue_not_executed=True,
        CFF_target_from_bytes_following_terminator=terminator_alias,
        nested_file_handler_reachability_or_IY_invariant_proved=False)


def inspect_code_load_preparation(rom, disk):
    """Подготовка CODE по исходным заголовкам каталога, до чтения секторов."""
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entries = [r for r in manifest['entries'] if r['extension'] == 'C']
    assert len(entries) == 33
    memory = bytearray(65536)
    memory[:len(rom)] = rom
    cpu = Simulator(memory)
    cases = 0
    files = []
    helper_entries = Counter()
    for entry in entries:
        header = disk[16*entry['slot']:16*(entry['slot']+1)]
        assert header[8] == 0x43
        assert int.from_bytes(header[9:11],'little') == entry['parameter']
        assert int.from_bytes(header[11:13],'little') == entry['length']
        count = entry['sector_count']
        assert header[13] == count
        use_logical_length = count in (entry['length']>>8,(entry['length']>>8)+1)
        transfer_length = entry['length'] if use_logical_length else count*256
        for flags in range(256):
            for iy in (0x5C3A,0x9C40):
                memory[0x5CDD:0x5CED] = header
                memory[0x5CD6] = 0
                memory[0x5CD9:0x5CDD] = bytes.fromhex('57136824')
                memory[0x5FFE:0x6000] = bytes.fromhex('ff3f')
                cpu.registers[:] = get_registers({'PC':0x18AB,'SP':0x5FFE,'IY':iy,
                    'AF':0xA500|flags,'BC':0x36A5,'HL':0x1357,'DE':0x2468},None,False)
                for steps in range(100):
                    if cpu.registers[PC] == 0x3FFF:
                        break
                    if cpu.registers[PC] in (0x191B,0x1EAC,0x1EBC):
                        helper_entries[cpu.registers[PC]] += 1
                    cpu.run()
                else:
                    raise AssertionError(('Подготовка CODE не вернулась',entry['slot'],flags,iy,cpu.registers[PC]))
                r = cpu.registers
                assert r[SP] == 0x6000 and r[10]*256+r[11] == iy
                assert r[6]*256+r[7] == entry['parameter']
                assert r[4]*256+r[5] == entry['first_sector']+256*entry['first_track']
                assert r[2] == transfer_length>>8 and r[3] == 0xA5
                assert r[0:2] == [0x43,0x42]
                assert int.from_bytes(memory[0x5CDB:0x5CDD],'little') == transfer_length
                assert memory[0x5CD6] == (3 if use_logical_length else 0)
                cases += 1
        files.append(dict(slot=entry['slot'],name=entry['name'],deleted=entry['deleted'],
            header_hex=header.hex(),load_address=entry['parameter'],logical_length=entry['length'],
            catalogue_sector_count=count,prepared_length=transfer_length,
            prepared_full_sectors=transfer_length>>8,remainder_bytes=transfer_length&255,
            resulting_mode=3 if use_logical_length else 0))
    return dict(entry=0x18AB,stop=0x3FFF,prepared_external_return=True,CODE_headers=len(files),
        cases=cases,input_mode=0,all_256_input_F=True,IY_samples=[0x5C3A,0x9C40],
        files=files,real_helper_entry_counts=dict(helper_entries),helper_calls_not_stubbed=True,
        disk_io_or_file_search_executed=False,whole_C0E_path_proved=False,
        usage_of_each_catalogue_file_by_active_game_proved=False)


def qualify(profile, iy=0x5C3A):
    targets = set(range(NEWS_START,NEWS_END))
    indexed = [dict(pc=r['pc'],address=(iy+r['offset'])&65535,writes=r['writes'])
               for r in profile['iy_accesses']]
    absolute = [dict(pc=r['pc'],addresses=[r['address'],(r['address']+1)&65535])
                for r in profile['absolute_accesses']]
    stack = [[low-profile['stack_bytes_including_irq_pc'],high] for low,high in STACK_RANGES]
    ordinary = [(r['addresses_inclusive'][0],r['addresses_inclusive'][1])
                for r in profile['other_indirect_accesses']]
    nonstack_addresses = {r['address'] for r in indexed}
    nonstack_addresses.update(a for row in absolute for a in row['addresses'])
    for low,high in ordinary:
        nonstack_addresses.update(range(low,high+1))
    stack_addresses = {a for low,high in stack for a in range(low,high)}
    # Проверка неперекрывающейся рамки, на которой основан исходный разбор PUSH/POP обработчика.
    assert nonstack_addresses.isdisjoint(stack_addresses)
    aliases = sorted(targets.intersection(nonstack_addresses|stack_addresses))
    return dict(rom=profile['rom'],sha256=profile['sha256'],instructions=profile['instructions'],
        control_states=profile['control_states'],IY=iy,indexed=indexed,
        other_indirect_accesses=profile['other_indirect_accesses'],absolute=absolute,
        incoming_SP_ranges_inclusive=STACK_RANGES,stack_intervals_end_exclusive=stack,
        maximum_stack_bytes=profile['stack_bytes_including_irq_pc'],NEWS_ORDER_possible_accesses=aliases)


def inspect():
    reports = ROOT/'Tools/Disasm/Reports'
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == '55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    action = flat_action()
    originals = [check_rom(ROM48,action,extended=False),check_rom(ROM128[1],action,extended=True)]
    profiles = [qualify(p) for p in originals]
    assert all(not p['NEWS_ORDER_possible_accesses'] for p in profiles)
    # Контроль чувствительности к неверному IY, соседняя индексная ячейка теперь попадает в NEWS.
    negative = qualify(originals[0],iy=NEWS_START-1)
    assert NEWS_START in negative['NEWS_ORDER_possible_accesses']
    dos = (ROOT/'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    assert sha256(dos).hexdigest() == 'e21d37271d087eab5ef8f88d8f3a58c8c19da1fa857b9790eaa974b231db9e13'
    instructions,states,max_words = walk_irq(dos)
    assert {pc:r.operation for pc,r in instructions.items()} == {0x38:'EI',0x39:'RET'}
    assert max_words == 1
    dos_profile = dict(rom='trdos504t.rom',sha256=sha256(dos).hexdigest(),instructions=2,
        control_states=states,iy_accesses=[],other_indirect_accesses=[],absolute_accesses=[],
        stack_bytes_including_irq_pc=2)
    profiles.append(qualify(dos_profile))
    with redirect_stdout(StringIO()):
        ports = qualify_rom128_irq_output_ports()
    assert ports['no_output_matching_7FFD_decode_mask_8002']
    # Сопоставление всех групп ранее выполненной трассы с условиями текущего статического разбора.
    trace_path = reports/'ActionOriginalNewsOrderHyperEpochBothRomIrqVerification.json'
    trace_bytes = trace_path.read_bytes()
    trace = json.loads(trace_bytes)
    assert trace['passed'] and trace['original_disk_sha256'] == sha256(disk).hexdigest()
    assert trace['basic_rom_sha256'] == profiles[1]['sha256']
    assert trace['dos_rom_sha256'] == profiles[2]['sha256']
    epochs = trace['flight_cycle']['epochs']
    assert len(epochs) == 2
    coverage = []
    basic_vector = Path(ROM128[1]).read_bytes()[0x38:0x40].hex()
    for epoch_index,epoch in enumerate(epochs):
        assert epoch['original_bytes_written'] == epoch['context_bytes_restored'] == 71
        assert not epoch['read_between_original_write_and_context_restore']
        assert not epoch['other_writes_in_that_epoch']
        window = epoch['irq_mask_observation']
        contexts = window['enabled_contexts']
        assert sum(c['boundaries'] for c in contexts) == window['IFF1_enabled_boundaries']
        assert len(contexts) == 2
        qualified = []
        for context in contexts:
            assert context['IM'] == 1 and context['IY'] == 0x5C3A
            vector = context['vector_0038_hex']
            if vector == dos[0x38:0x40].hex():
                profile = profiles[2]
            else:
                assert vector == basic_vector
                profile = profiles[1]
            assert any(low <= context['min_SP'] <= context['max_SP'] <= high for low,high in STACK_RANGES)
            qualified.append(dict(IM=context['IM'],IY=context['IY'],vector=vector,
                observed_boundaries=context['boundaries'],incoming_SP_inclusive=[context['min_SP'],context['max_SP']],
                matched_rom=profile['rom'],matched_rom_sha256=profile['sha256']))
        coverage.append(dict(epoch=epoch_index,enabled_boundaries=window['IFF1_enabled_boundaries'],contexts=qualified))
    result = dict(passed=True,original_disk_sha256=sha256(disk).hexdigest(),
        NEWS_ORDER_CPU_range_end_exclusive=[NEWS_START,NEWS_END],profiles=profiles,
        incorrect_IY_probe_detects_NEWS_alias=True,
        ROM128_outputs_cannot_switch_7FFD=True,ROM128_port_report='ActionNoiseRom128IrqOutputPortsInspection.json',
        ordinary_indirect_ranges_reused_from_verified_ROM_analysis=True,
        observed_context_coverage=coverage,all_observed_IFF1_enabled_groups_covered=True,
        previous_trace_report=trace_path.name,previous_trace_sha256=sha256(trace_bytes).hexdigest(),
        previous_loader_trace_rerun=False,
        TRDOS_IY_candidate_inspection=dos_iy_candidates(dos),
        TRDOS_saved_IY_frame=inspect_saved_iy_frame(dos),
        TRDOS_command_dispatch=inspect_command_dispatch(dos),
        TRDOS_CODE_preparation=inspect_code_load_preparation(dos,disk),
        limitations=['Доказательство требует IM1, системного IY и указанных диапазонов входного SP',
                    'Границы остальных косвенных адресов взяты из существующего разбора этих точных ROM',
                    'Предпосылки сопоставлены со всеми группами опубликованной трассы, все возможные загрузочные пути не доказаны',
                    'Код основного дискового чтения, NMI, иные ROM и аппаратные тайминги здесь не анализируются',
                    'Отсутствие обращений этих обработчиков не устанавливает назначения полей NEWS/ORDER'],
        CPU_executed=True,IRQ_address_graph_CPU_executed=False,
        original_CPU_fragment_checks=['TRDOS_saved_IY_frame','TRDOS_command_dispatch','TRDOS_CODE_preparation'],
        assembly_executed=False,native_execution=False)
    (reports/'NewsOrderSystemIrqDomainInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return result


if __name__ == '__main__':
    result = inspect()
    print([(p['rom'],p['instructions'],p['NEWS_ORDER_possible_accesses']) for p in result['profiles']])
