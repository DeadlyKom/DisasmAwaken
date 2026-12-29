"""Поля сцены и бойцов в правильной геометрии и при шести переходах за конец группы.

Документация [границы обращений](../../../Docs/ArchiveEngineAnimation.md#семь-байтов-сцены-и-бойцов)
"""
from CheckFighterAirStep import (ROOT, ARCHIVE, compare_source, checkpoint, new_cpu,
    STATES, REPORTS, PC, SP, IXh, pair, word, ExtendedMemory, interrupt)
from CheckArchiveEngineSource import decoder
from hashlib import sha256
from pathlib import Path
from skoolkit.simutils import D, H
import json

FIELDS = {0x484A, 0x484C, 0x489D, 0x489F, 0x4A51, 0x4A52, 0x4A56}
WRITERS = (0x47E2, 0x479E)


def code_bytes():
    raw = (ARCHIVE / '46_ENGINE.C.sectors.bin').read_bytes()
    instructions = []
    assert compare_source(raw, instructions_out=instructions) == (1325, 653)
    flat = bytearray(65536)
    flat[0x4000:0x5100] = raw
    disassembler = decoder(flat)
    code = set()
    for pc, _ in instructions:
        inst, *_ = disassembler.disassemble(pc, pc + 1, 'h')
        code.update(range(pc, pc + len(inst.bytes)))
    return code

CODE = code_bytes()


class Memory(ExtendedMemory):
    tracking = False
    raster = False

    def fixed(self, address):
        if address >= 0xC000 and self.memory[3] is self.banks[5]:
            return address - 0x8000
        return address

    def __getitem__(self, address):
        value = super().__getitem__(address)
        if self.tracking and isinstance(address, int) and self.fixed(address) in FIELDS:
            self.reads.append([self.cpu.registers[PC], address, value])
        return value

    def __setitem__(self, address, value):
        if address < 0x4000:
            return
        if self.tracking:
            fixed, pc = self.fixed(address), self.cpu.registers[PC]
            assert fixed not in FIELDS, (hex(pc), hex(fixed))
            if self.raster and pc in WRITERS and 0x7600 <= fixed < 0x7700:
                self.lookup_writes[fixed-0x7600] = (self.cpu.registers[PC], super().__getitem__(address), value)
            if pc in WRITERS and fixed in CODE and value != super().__getitem__(address):
                self.damage = (pc, address, super().__getitem__(address), value)
        super().__setitem__(address, value)



def trace(snap, fighter, key, action):
    cpu, m, ports = new_cpu(snap, Memory)
    r = cpu.registers
    m.tracking, m.reads, m.damage, m.lookup_writes = True, [], None, {}
    interrupt(cpu, m, ports, fighter, 0, key)
    assert set(ports.keys) <= set(ports.reads)
    draw, pending, results, restore = None, None, [], []
    frame, start = 0, None
    table_changes = {}
    for n in range(900000):
        pc, ix = r[PC], pair(r, IXh)
        if pc == 0x4753 and ix == fighter and not frame:
            assert bytes(m[0x7600:0x7700]) == bytes(int(f'{x:08b}'[::-1], 2) for x in range(256))
            m.raster = True
            draw = (m[ix], word(m,ix+3), m[ix+17], m[ix+18], m[ix+23])
            assert m[ix+6] == action and m[ix+15] == m[ix+24]
            assert draw[2] == 0 and word(m,ix+1)==255
        # Сверяем фактический адрес результата, включая изменение самой таблицы отражения.
        if pc in (0x47DE,0x47E0,0x4794,0x4799) and pair(r,H) in FIELDS:
            source = pair(r,H)
            assert draw is not None and not frame
            at = (source-255)//2
            x, y = at%256, at//256
            mirror = draw[0] != 0
            destination = draw[1] + (y*(-164) - x if mirror else y*348 + x)
            assert 0x4000 <= destination <= 65535
            mask = m.banks[5][255+2*at-0x4000]
            ink = m.banks[5][256+2*at-0x4000]
            raw_pair = [mask, ink]
            if mirror:
                for val in raw_pair:
                    observed = m[0x7600+val]
                    nominal = int(f'{val:08b}'[::-1],2)
                    if observed != nominal:
                        writer, previous, new = m.lookup_writes[val]
                        assert new == observed and writer == 0x479E
                        table_changes[val] = dict(writer=writer, original=nominal, previous=previous, changed=new)
                mask, ink = m[0x7600+mask], m[0x7600+ink]
            old = m[destination]
            if pending:
                assert pending['destination'] == destination
                pending['source'].append(source)
            else:
                pending = dict(source=[source], destination=destination, before=old, raw_pair=raw_pair, mask=mask, ink=ink)
        if pending and pc in WRITERS:
            assert pair(r,H if pc==0x479E else D)==pending['destination']
            result = (pending['before'] & pending['mask']) | pending['ink']
            assert r[0] == result
            pending['value'] = result
            pending['page'] = (m.o7ffd & 7) | ((m.o7ffd & 64) >> 3) if pending['destination'] >= 0xC000 else (
                2 if pending['destination'] >= 0x8000 else 5)
            results.append(pending)
            pending = None
        # Нулевой размер по горизонтали меняет поведение общего счётчика LDI и DJNZ.
        if pc == 0x472C and frame and ix == fighter:
            if not start:
                start = pair(r,H), pair(r,D)
            restore.append((pair(r,H),pair(r,D)))
        cpu.run()
        if m.damage:
            break
        if r[PC] == 0x4030:
            assert r[SP] == 0x6000
            if frame:
                break
            frame = 1
            interrupt(cpu,m,ports,fighter,0,0)
    else:
        raise AssertionError((action,key,hex(r[PC])))
    m.tracking = False
    assert draw is not None
    side, dest, width, height, bank = draw
    assert side == (fighter == STATES[1]) and not width
    assert height == (0 if action <= 30 else 1 + int(action == 33))
    if not height:
        assert not frame and not restore and len(results) == 6 and not pending
        assert m.damage and m.damage[:2] == ((0x479E, 0x503D) if side else (0x47E2, 0x4000))
        assert m.damage[2] != m.damage[3] and r[PC] == m.damage[0] + 1
        assert [addr for _,addr,_ in m.reads] == sorted(FIELDS)
        for pc, addr, value in m.reads:
            assert pc == ((0x4794,0x4799) if side else (0x47DE,0x47E0))[1-(addr & 1)]
            assert value == (203 if addr == 0x4A51 else 0)
        if side and action == 30:
            assert table_changes[0]['changed'] == 0xF7 and table_changes[203]['changed'] == 0xF4
        else:
            assert not table_changes
    else:
        assert frame == 1 and r[PC] == 0x4030 and r[SP] == 0x6000
        assert not m.damage and not m.reads and not results and not table_changes
        left = dest - (255 if side else 0)
        assert start == (left + 0x4900, left)
        assert restore == [(start[0]+i*603+x, left+i*603+x) for i in range(height) for x in range(511)]
    return dict(fighter=fighter, key=key, action=action, mirror=side, frame_dest=dest, height=height,
                sprite_bank=bank, first_changed_instruction=m.damage, stop_PC=r[PC], steps=n+1,
                reads=m.reads, pairs=results, changed_lookups=table_changes,
                next_frame_restore_start=start, next_frame_LDI=len(restore))


def check():
    snapshot, boot = checkpoint()
    cases = []
    for ix in STATES:
        for k, (primary,jump,count) in enumerate(((1,3,17),(5,7,13),(9,8,13))):
            cpu,m,ports = new_cpu(snapshot)
            for i in range(count):
                interrupt(cpu, m, ports, ix, primary, 0)
                cpu.run(stop=0x4030)
                assert (m[ix+6],m[ix+15],m[ix+24]) == (jump,i,count)
            saved = dict(banks=tuple(map(bytes,m.banks)),roms=snapshot['roms'],
                         page=m.o7ffd,registers=tuple(cpu.registers))
            for key in (1,2,4,8):
                cases.append(trace(saved, ix, key, 28+k+3*(key>=4)))
    for first, second in zip(cases[::2],cases[1::2],strict=True):
        assert {k:v for k,v in first.items() if k not in ('key','steps')} == {
            k:v for k,v in second.items() if k not in ('key','steps')}
    assert len(cases) == 24
    return cases, boot



def domains():
    """Отделяем адреса штатных шагов от наложений в шести переходах BAR."""
    import re
    import InspectArchiveFighterUnknownFields as proofs
    from CheckStationFlightCycle import DISK, payload
    from CheckArchiveEngineSource import DISK_OFFSET
    from CheckArchiveEnginePageDomain import check_callers

    raw = (ARCHIVE / '46_ENGINE.C.sectors.bin').read_bytes()
    assert raw == DISK[DISK_OFFSET:DISK_OFFSET+len(raw)]
    dependencies = {}

    def read(name):
        data = (REPORTS / (name + '.json')).read_bytes()
        row = json.loads(data)
        assert row['passed']
        if 'original_engine_sha256' in row:
            assert row['original_engine_sha256'] == sha256(raw).hexdigest()
        if 'original_disk_sha256' in row:
            assert row['original_disk_sha256'] == sha256(DISK).hexdigest()
        dependencies[name] = sha256(data).hexdigest()
        return row

    code = []
    assert compare_source(raw, instructions_out=code) == (1325,653)
    assert set(CODE).isdisjoint(FIELDS)
    direct, indirect = [], []
    for pc, op in code:
        if re.match(r'(?:IN(?:[A-Z],)?|OUT)\(', op):
            continue
        if re.search(r'\((?:HL|DE|BC|SP)\)',op):
            indirect.append(dict(pc=pc,operation=op))
        for match in re.finditer(r'\(#([0-9A-F]+)\)',op):
            address = int(match[1],16)
            # Вторая позиция учитывается для словного переноса, включая SP и индексные пары.
            size = 1 + bool(re.fullmatch(r'LD(?:(?:HL|DE|BC|SP|IX|IY),\(#[0-9A-F]+\)|'
                                        r'\(#[0-9A-F]+\),(?:HL|DE|BC|SP|IX|IY))', op))
            assert FIELDS.isdisjoint((address+i)&65535 for i in range(size)), (pc,op)
            direct.append(pc)
    assert len(indirect) == 80
    ix = read('ArchiveEngineIndexedBasesInspection')
    assert ix['IRQ_incoming_IX_restore_checked'] and len(ix['accesses']) == 127
    assert {v['address'] for v in ix['accesses']} == {p for p,op in code if '(IX+' in op}
    assert all(not FIELDS.intersection(row['data_addresses']) for row in ix['accesses'])
    sp = ix['own_stack_address_domains']
    assert FIELDS.isdisjoint(sp['hardware_IRQ_PC_word_addresses_for_main_contexts'])
    for profile in sp['profiles']:
        for op in ('reads','writes'):
            assert all(FIELDS.isdisjoint(row['addresses']) for row in profile[op])
    writes = read('ArchiveEngineCodeOperandWritesInspection')
    assert not any(writes[key + '_modified_by_these_sites'] for key in
                   ('direct_memory_address_operands','indexed_displacements','opcode_bytes'))
    loads = read('ArchiveEngineLoadDestinationsInspection')
    assert len(loads['loads']) == 7
    for item in loads['loads']:
        assert FIELDS.isdisjoint(range(*item['key_source']))
        assert FIELDS.isdisjoint(range(*item['destination']))
        assert item['upper_window_page'] != 5
    selectors = read('ArchiveEnginePageDomainVerification')
    assert check_callers()['logical_codes'] == selectors['logical_codes'] and 5 not in selectors['logical_codes']
    assert all(not p['selector_CPU_upper_window_accesses'] for p in selectors['profiles'])
    # Применяем все адресные ограничения к одному набору физических байтов.
    watch = dict(watched_addresses=FIELDS)
    fixed = proofs.inspect_fixed_block_transfers(code, **watch)
    loops = proofs.inspect_loop_block_transfers(raw, code, fixed, **watch)
    rows = proofs.inspect_row_block_domains(code, loops, **watch)
    local = proofs.inspect_other_indirect_contexts(code, indirect, fixed, **watch)
    inputs = proofs.inspect_input_address_domains(raw, code, local, **watch)
    bar = proofs.inspect_BAR_address_domains(raw, code, inputs, **watch)
    draw = proofs.inspect_fighter_draw_domains(raw, code, bar, rows, **watch)
    meters = proofs.inspect_timer_and_meter_domains(raw, code, draw, **watch)
    assert rows['all_original_block_sites_count'] == 50 and rows['all_original_block_sites_classified_under_stated_contracts']
    assert meters['combined_classified_nonblock_sites'] == 80 and not meters['remaining_nonblock_sites']
    # Нулевая исходная запись PreviousAddress не подаётся восстановителю на первом кадре.
    ops = dict(code)
    assert [ops[p] for p in (0x40A2,0x40A5,0x4039,0x403F,0x4042)] == [
        'CALL#4236','CALL#405D','CALL#4236','CALL#404B','CALL#405D']
    assert [ops[p] for p in (0x470C,0x4721,0x472C,0x472E,0x474A)] == [
        'LDA,#49','CP#B2','LDI','DJNZ#472C','LDH,#C0']
    assert word(raw,0xA4B) == 92
    graph = read('FighterStepIndexClosureInspection')
    original = graph['original_rule_indices']
    assert graph['archive_engine_sha256'] == sha256(raw).hexdigest()
    poses = payload(39)
    assert graph['BAR_sha256'] == sha256(poses).hexdigest()
    excluded = {tuple(pair) for pair in original['pairs_excluded_by_rules']}
    frames, outside = [], {}
    for group in graph['groups']:
        action, pos = group['action'], group['offset']
        assert word(poses, 2*action) == pos and poses[pos] == group['count']
        for index in group['indices']:
            if (action, index) in excluded:
                continue
            at = pos + 4 + 14*index
            bank, source, w, h = poses[at+9], word(poses,at+10), poses[at+12], poses[at+13]
            if index >= group['count']:
                assert index == group['count'] and w == 0 and source == 255
                outside[action] = h
                continue
            assert 4 <= w <= 13 and 32 <= h <= 105 and bank < 4
            assert 0xC000 <= source and source + 2*w*h <= 0xC000+len(payload(40+bank))
            frames.append((w,h))
    assert len(frames)==203 and outside == {28:0,29:0,30:0,31:1,32:1,33:2}
    # После первой строки CP LastRow сравнивает без знака. При ненулевой высоте число строк не превышает h.
    for y in range(256):
        for h in range(1,106):
            end, k = (y+h)&255, 1
            while ((y+k)&255) < end:
                k += 1
            assert 1 <= k <= h
    # Получаем охватывающие границы при любых байтовых X и Y, даже вне правильного прямоугольника.
    # На строке 178 назначение не меняется, источник заменяется на #C000..#C0FF.
    low, high = 0x7700-12, 0x7700 + 92*(255+104) + 255 + 12
    assert FIELDS.isdisjoint(range(low,high+1))
    assert high+0x4900-0x10000 == 0x420F < min(FIELDS)
    assert low+0x4900 > max(FIELDS)
    assert 0xC0FF+104*92+12 < 65536
    return dict(inputs=dependencies, registered_instructions=len(code), direct=len(direct),
                indexed=len(ix['accesses']), indirect=len(indirect), block=rows['all_original_block_sites_count'],
                watched=sorted(FIELDS), original_pairs=len(frames), out_of_group_height=outside,
                work_bounds=[low,high], restore_source_wrapped_max=0x420F,
                restore_height_cases=256*105, restore_uses_previous_composition=True,
                intact_code_and_data_and_balanced_stack_required=True,
                documented_viewport_meter_timer_and_selector_inputs_required=True,
                external_ROM_internal_accesses_exhausted=False, arbitrary_paging_and_nested_IRQ_covered=False)


if __name__ == '__main__':
    limits = domains()
    cases, boot = check()
    report = dict(passed=True, original_disk_sha256=boot['original_disk_sha256'],
                  producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  helper_sha256={name: sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                                 for name in ('CheckFighterAirStep.py','InspectArchiveFighterUnknownFields.py',
                                              'CheckArchiveEnginePageDomain.py','CheckArchiveResidualSpriteCode.py')},
                  initial_banks=boot['initial_engine_checkpoint']['bank_sha256'],
                  catalogue_restored_in_model=True, interrupts_only_at_frame_boundaries=True,
                  restored_fields_or_forced_call_frames_after_start=False,
                  archived_ENGINE_separate_from_game=True, assembly_executed=False, native_execution=False,
                  domains=limits, paths=len(cases), frames_with_field_reads=sum(bool(row['reads']) for row in cases),
                  cases=cases)
    (REPORTS / 'EngineFieldConsumersVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n',encoding='utf-8')
    print('ENGINE',limits['original_pairs'],'BAR',len(cases),'переходов',report['frames_with_field_reads'],'с чтением')
