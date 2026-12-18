"""Полная специальная ветвь цели PLAYER в четырёх редакциях.

Документация: ../../../Docs/ActionPanelPhysicalData.md#отдельный-выбор-player-в-четырёх-редакциях
"""
from hashlib import sha256
import json
from zipfile import ZipFile

from CheckActionArchivedFileEnd import read_space_file
from CheckControlsArchivedHyperEffect import read_entry
from CheckControlsAuthorDemoHyperJump import MAIN, unpack
from CheckMapCharacterTextIdentity import constant_HL_candidates
from CheckStationFlightCycle import DISK, ENTRIES, ROOT, payload
from InspectFlightIndexedAccesses import indexed_access
from InspectRenderHeaderAbsoluteAccesses import absolute_operand
from skoolkit.simulator import Simulator
from skoolkit.simutils import A, B, C, D, E, F, H, L, PC, SP, IYh, IYl, get_registers


ORIGIN = 0x6000
OPERANDS = (16, 20, 24, 28, 34, 41, 45)
OPEN_OFFSETS = (0x0D, 0x0E, 0x11, 0x13)


class PanelWatch(bytearray):
    def __init__(self, source, player):
        super().__init__(source)
        self.player = player
        self.panel_reads = []

    def __getitem__(self, address):
        if isinstance(address, int) and self.player <= address < self.player + 21:
            self.panel_reads.append(address)
        return super().__getitem__(address)


def trace_branch(raw, entry, player, record, destinations):
    memory = PanelWatch(bytes(ORIGIN) + raw, player)
    bounds = slice(entry, entry + 49)
    selected = memory[bounds]
    limits = tuple(int.from_bytes(selected[pos:pos + 2], 'little') for pos in OPERANDS)
    assert limits == (*destinations, player)
    template = bytearray(selected)
    for pos in OPERANDS:
        template[pos:pos + 2] = bytes(2)
    assert template == bytes.fromhex('FD210000 DD7E0B FE1A 2026 010000 ED430000 ED430000 ED430000 ED430000'
                                    ' 21B0FF 220000 11FFFF ED530000 FD210000 A7 C9')
    stack = 0x5FFE
    memory[stack:stack + 2] = bytes.fromhex('FF3F')
    baseline = bytes(memory)
    cpu = Simulator(memory)
    for target in range(256):
        memory[:] = baseline
        memory[record + 0x0B] = target
        cpu.registers[:] = get_registers(dict(PC=entry, SP=stack, IX=record, IY=0xAFFF,
                                             BC=0x1245, DE=0x2345, HL=0x3456), None, False)
        take = target == 0x1A
        stop = 0x3FFF if take else entry + len(selected)
        memory.panel_reads.clear()
        for _ in range(20):
            if cpu.registers[PC] == stop:
                break
            cpu.run()
        assert cpu.registers[PC] == stop and not memory.panel_reads
        assert cpu.registers[SP] == stack + (2 if take else 0)
        assert cpu.registers[IYh] << 8 | cpu.registers[IYl] == (player if take else 0)
        expected = bytearray(baseline)
        expected[record + 0x0B] = target
        if take:
            assert tuple(cpu.registers[index] for index in (H, L, D, E, B, C, A, F)) == (
                0xFF, 0xB0, 0xFF, 0xFF, 0, 0, 0x1A, 0x18)
            for dest, value in zip(destinations, ('0000', '0000', '0000', '0000', 'B0FF', 'FFFF'), strict=True):
                expected[dest:dest + 2] = bytes.fromhex(value)
        assert memory == expected
    return dict(entry=entry, player=player, ordinary_object_base=record, special_code=0x1A,
                alternate_branch_entry=entry + len(selected), written_words=destinations,
                compared_codes=256, panel_reads_in_prefix=0,
                initial_panel=baseline[player:player + 21].hex())


def inspect_current_absolute_accesses(player, literal_hits):
    reports = ROOT / 'Tools/Disasm/Reports'
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    source_map = json.loads((reports / 'SourceMap.json').read_bytes())
    fields = {player + offset for offset in OPEN_OFFSETS}
    aliases = {address + 0x4000 for address in fields}
    watched = fields | aliases
    instructions, access_sites = [], []
    for group in flow:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            start = ENTRIES[row['slot']]['offset'] + row['offset']
            assert DISK[start:start + len(raw)] == raw
            instructions.append((row, len(raw)))
            decoded = absolute_operand(raw)
            if decoded is not None:
                _, address, width = decoded
                if watched.intersection((address + index) & 65535 for index in range(max(1, width))):
                    access_sites.append(dict(region=group['name'], PC=row['address'], operand=decoded))
    assert not access_sites

    locations = []
    for field_offset, hits in literal_hits.items():
        for offset in hits:
            containing = [row for row, size in instructions
                          if row['slot'] == 17 and row['offset'] <= offset < row['offset'] + size]
            owners = [span for span in source_map if span['slot'] == 17
                      and span['offset'] <= offset < span['offset'] + span['length']]
            assert len(owners) == 1
            owner = owners[0]
            locations.append(dict(field=player + field_offset, file_offset=offset, owner=owner['path'],
                                  kind=owner['kind'], code_positions=[dict(PC=row['address'], hex=row['hex'],
                                      operation=row['operation']) for row in containing]))
    expected = [(0xA78D, 0x7C2A, ['LD A,(#8D5A)']), (0xA78D, 0x7CA2, ['LD (#8D4A),DE']),
                (0xA78D, 0x7D78, ['LD A,(#8D5A)']), (0xA793, 0x5E1B, [])]
    observed = [(row['field'], row['file_offset'], [op['operation'] for op in row['code_positions']])
                for row in locations]
    assert observed == expected, observed
    assert locations[-1]['owner'] == 'Source/Resources/17_ACTION/EmbeddedAuthorNotes.bin'
    control = absolute_operand(bytes.fromhex('2A8CA7'))
    assert control == ('read', player + 0x0C, 2) and player + 0x0D in range(control[1], control[1] + control[2])
    alias_control = absolute_operand(bytes.fromhex('2A8CE7'))
    assert alias_control == ('read', player + 0x400C, 2)
    assert watched.intersection(range(alias_control[1], alias_control[1] + alias_control[2])) == {player + 0x400D}
    indexed_prefixes = inspect_player_index_prefixes(flow, functions, watched, aliases)
    return dict(instructions_verified=len(instructions), control_flow_sha256=sha256(flow_bytes).hexdigest(),
                functions_sha256=sha256(functions_bytes).hexdigest(),
                hits=locations, absolute_access_sites=access_sites, spanning_word_control=control,
                fixed_fields=sorted(fields), upper_window_bank2_aliases=sorted(aliases),
                upper_window_spanning_word_control=alias_control, indexed_prefixes=indexed_prefixes,
                computed_addresses_excluded=False)


def inspect_player_index_prefixes(flow, functions, watched, aliases):
    bases = {(address - displacement) & 65535 for address in watched for displacement in range(-128, 128)}
    possible_upper_bases = {(address - displacement) & 65535
                           for address in aliases for displacement in range(-128, 128)}
    code = {(region['name'], row['address']): row for region in flow for row in region['instructions']}
    candidates = []
    for register in ('IX', 'IY'):
        accepted = constant_HL_candidates(flow, functions, bases, observed_pair=register)['candidates']
        for row in accepted:
            pc = row['instruction_prefix'][-1]['address']
            instruction = code[row['region'], pc]
            following = pc + len(bytes.fromhex(instruction['hex']))
            item = code[row['region'], following]
            access = indexed_access(bytes.fromhex(item['hex']))
            if access is not None and access[0] == register:
                assert ((row['value'] + access[1]) & 65535) not in watched
            candidates.append(dict(register=register, PC=pc, next_PC=following,
                                   next_operation=item['operation'], **row))
    expected = [
        ('IX','Action',0x6D48,0xA783), ('IX','Action',0x75BF,0xA780),
        ('IX','Action',0x75ED,0xA780), ('IX','Controls',0xDDD2,0xA783),
        ('IY','Action',0x6CF7,0xA783), ('IY','Action',0xE7BF,0xA780),
    ]
    assert [(row['register'],row['region'],row['PC'],row['value']) for row in candidates] == expected
    assert not any(row['value'] in possible_upper_bases for row in candidates)
    return dict(possible_base_values=len(bases), candidates=candidates,
                upper_window_constant_base_candidates=0, immediate_next_accesses_to_fields=0,
                dispatched_effect_path=inspect_bank3_effect_prefixes(code,functions,watched),
                linked_player_path=inspect_linked_player_prefixes(code,functions,watched),
                ejected_object_path=inspect_ejected_object_prefixes(code,functions,watched),
                inherited_or_computed_registers_across_branches_and_calls_excluded=False)


def inspect_bank3_effect_prefixes(code, functions, watched):
    # Проверяем происхождение HL во всех прямых входах банкового диспетчера.
    calls = sorted(pc for (region,pc),row in code.items()
                   if region=='Action' and row['operation'].endswith('#6CEF')
                   and row['operation'].startswith(('CALL ','JP ','JR ')))
    assert calls==[0x7A20,0x7C5A,0xEA59,0xF70C]
    call_targets = []
    for pc in calls:
        push_before = int(pc==0xEA59)*2
        if push_before:
            assert code['Action',pc-2]['operation']=='PUSH IX'
        target = 0xEC1B if push_before else 0xEC00
        assert code['Action',pc-3-push_before]['operation']==f'LD HL,#{target:04X}'
        call_targets.append(dict(PC=pc,target=target))
    assert [code['Action',pc]['operation'] for pc in (0x6CEF,0x6CF0,0x6CF1,0x6CF3,0x6CF6,0x6CF7,0x6CFB,0x6CFE,0x6CFF)]==[
        "EX AF,AF'",'LD E,A','LD A,#13','CALL #AB1B','LD A,E','LD IY,#A783','LD DE,#6D00','PUSH DE','JP (HL)']

    def body(name):
        owner = next(row for row in functions if row['region']=='Voxel' and row['name']==name)
        return [row['operation'] for (region,_),row in code.items() if region=='Voxel' and row['slot']==owner['slot']
                and owner['offset']<=row['offset']<owner['end_offset']]

    assert body('CreateSmallEffect')==['LD HL,#D800','LD DE,#00C0','LD (#EC5A),A','LD A,#0C','LD (#EC7D),A']
    assert body('ConfigureSmallEffect')==['LD A,#0C','LD (#EC79),A','LD A,#0D','LD (#EC6C),A','JP #EC33']
    assert body('CreateLargeEffect')==['LD HL,#C400','LD DE,#0280','LD (#EC5A),A','LD A,#14',
        'LD (#EC7D),A','LD A,#14','LD (#EC79),A','LD A,#08','LD (#EC6C),A']
    assert body('AllocateEffect')[:6]==['LD BC,#0012','ADD IY,BC','LD A,(IY+#07)','AND A','RET M','JR NZ,#EC36']
    offsets = {int(op.split('(IY+#')[1][:2],16) for op in body('AllocateEffect') if '(IY+' in op}
    assert offsets<=set(range(18))
    effect_bytes = set(range(0xA783+18,0xA783+18*9))
    marker = 0xA783+18*9+7
    assert marker==0xA82C and payload(17)[marker-ORIGIN]==0xFF
    assert not watched.intersection(effect_bytes|{marker})
    return dict(calls=call_targets, callback_code_bank=3, initial_IY=0xA783, stride=18,
                effect_address_interval=[min(effect_bytes),max(effect_bytes)], first_marker_state=marker,
                requires_original_effect_terminator_and_unlocked_paging=True,
                indirect_calls_into_dispatcher_exhausted=False)


def inspect_linked_player_prefixes(code, functions, watched):
    calls = sorted(pc for (region,pc),row in code.items()
                   if region=='Action' and row['operation'].endswith('#E794')
                   and row['operation'].startswith(('CALL ','JP ','JR ')))
    assert calls==[0xE81C,0xF1D9]
    assert [code['Action',pc]['operation'] for pc in (0xE7BF,0xE7C3,0xE7C4)]==['LD IY,#A780','AND A','RET']
    overlay = ['RET C','LD A,R','CP #4A','JR C,#E835','SET 0,(IY+#0C)',
               'PUSH HL','PUSH IX','POP HL','CALL #E6C7','POP HL','LD (IY+#0B),A']
    pc = 0xE81F
    writes = []
    for operation in overlay:
        row = code['Action',pc]
        assert row['operation']==operation
        raw = bytes.fromhex(row['hex'])
        if access := indexed_access(raw):
            register,displacement,_,mode = access
            assert register=='IY' and mode in ('write','read_write')
            writes.append(dict(PC=pc,address=0xA780+displacement,mode=mode))
        pc += len(raw)
    assert pc==0xE835 and [row['address'] for row in writes]==[0xA78C,0xA78B]
    assert not watched.intersection(row['address'] for row in writes)
    conversion = next(row for row in functions if row['region']=='Action' and row['name']=='RecordAddressToIndex')
    assert conversion['address']==0xE6C7
    converter_body = [row['operation'] for (phase,_),row in code.items() if phase=='Action'
                      and row['slot']==conversion['slot'] and conversion['offset']<=row['offset']<conversion['end_offset']]
    assert converter_body[-1]=='RET' and not any('IY' in op or op.startswith(('CALL','JP','JR','RST')) for op in converter_body)
    assert [code['Action',pc]['operation'] for pc in (0xF1DC,0xF1DF)]==['JP C,#F21C','LD A,(IX+#14)']
    return dict(calls=calls,special_link_returns_IY=0xA780,special_link_return_reads_no_IY_data=True,
                overlay_prefix_ends_before=0xE835,overlay_writes_on_R_gate=writes,
                state_prefix_ends_at=0xF1DF,state_first_data_operand_uses='IX',
                later_child_pointer_domains_exhausted=False)


def inspect_ejected_object_prefixes(code, functions, watched):
    calls = [(0x75BF,0x75C3),(0x75ED,0x75F1)]
    for load,call in calls:
        assert code['Action',load]['operation']=='LD IX,#A780'
        assert code['Action',call]['operation']=='CALL #6441'
    owner = next(row for row in functions if row['region']=='Action' and row['name']=='CreateCargoAndUpdateList')
    reads = []
    for (phase,pc),row in code.items():
        if phase!='Action' or pc<0x6441 or row['slot']!=owner['slot'] or row['offset']>=owner['end_offset']:
            continue
        if (access := indexed_access(bytes.fromhex(row['hex']))) is not None and access[0]=='IX':
            assert access[3]=='read'
            reads.append(dict(PC=pc,address=0xA780+access[1]))
    assert [row['address'] for row in reads]==[0xA780+n for n in (0,1,2,3,4,5,7,8,9,16)]
    assert not watched.intersection(row['address'] for row in reads)
    assert code['Action',0x6443]['operation']=='CALL #E9A1' and code['Action',0x6446]['operation']=='RET Z'
    assert [code['Action',pc]['operation'] for pc in (0xE9A1,0xE9A5,0xE9A8,0xE9AA,0xE9AD,0xE9B1,0xE9B4,0xE9B6)]==[
        'LD IY,#A0C0','LD DE,#0040','ADD IY,DE','LD A,(IY+#01)','CP #80','LD A,(IY+#00)','CP #80','RET Z']
    original = payload(17)
    assert original[0xA740-ORIGIN:0xA742-ORIGIN]==b'\x80\x80'

    # Обход списка читает только старший байт первой компоненты по каждому допустимому индексу.
    assert [code['Action',pc]['operation'] for pc in (0x64D2,0x64D5,0x64D6)]==['CALL #E6A7','INC L','LD A,(HL)']
    assert [code['Action',pc]['operation'] for pc in (0xE6A7,0xE6A9,0xE6AB,0xE6AD,0xE6AF,0xE6B1,0xE6B3,0xE6B4)]==[
        'LD L,#00','SRL A','RR L','SRL A','RR L','ADD A,#A1','LD H,A','RET']
    list_targets = {(0xA100+64*index+1)&0xFFFF for index in range(0xFE)}
    assert not list_targets.intersection(watched) and 0xA781 in list_targets
    assert original[0xA026-ORIGIN]==0xFE
    return dict(player_IX_load_and_call_sites=calls, reads_from_player_IX=reads,
        object_allocator_marker=0xA740, original_candidate_list_marker=0xA026,
        list_high_coordinate_read_domain_size=len(list_targets),
        list_high_coordinate_can_read_PLAYER_0xA781=True, watched_open_fields_touched=False,
        requires_both_original_terminator_values=True, subsequent_message_calls_exhausted=False)


def inspect_panel_literals(cases):
    copies = []
    for name, raw, _, player, _, _ in cases:
        hits = {}
        for offset in (*OPEN_OFFSETS, 0x0C, 0x0F, 0x14):
            word = (player + offset).to_bytes(2, 'little')
            hits[offset] = [position for position in range(len(raw) - 1) if raw.startswith(word, position)]
        assert all(hits[offset] for offset in (0x0C, 0x0F, 0x14))
        copies.append(dict(copy=name, player=player, file_bytes=len(raw), matches=hits))
    assert [row['matches'][0x11] for row in copies] == [[0x18F8, 0x1905, 0x1A8A], [], [], []]
    assert all(not row['matches'][offset] for row in copies[:3] for offset in (0x0D, 0x0E, 0x13))
    current = copies[-1]
    return dict(copies=copies, current=inspect_current_absolute_accesses(
        current['player'], {offset: current['matches'][offset] for offset in OPEN_OFFSETS}))


def inspect():
    base = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    space, old_metadata = read_space_file(base / 'ArchiveAwakenSpace.zip')
    with ZipFile(base / 'ArchiveAwakenAuthor.zip') as archive:
        demo = unpack(archive.read('AWAKEN_D.SCL'), MAIN)
    with ZipFile(base / 'ArchiveAwakenSources.zip') as archive:
        origin, sp, _ = read_entry(archive.read('awk5.trd'), b'SP      C')
    assert old_metadata['origin'] == origin == ORIGIN
    cases = (
        ('SPACE.SCL:SPACE.C', space, 0xFA65, 0xA440, 0xA100, (0xE491, 0xCBB1, 0xCC1E, 0xCC90, 0xE3D3, 0xE3B1)),
        ('AWAKEN_D.SCL:SPACE.C', demo, 0xF7F9, 0xAE80, 0xA800, (0xE3C7, 0xCBB1, 0xCC1E, 0xCC90, 0xE2D6, 0xE2B4)),
        ('awk5.trd:SP.C', sp, 0xE7A5, 0xA880, 0xA200, (0xD9B8, 0xAFD3, 0xAFE1, 0xAFF4, 0xD7C6, 0xD7A4)),
        ('Awakenv02:ACTION', payload(17), 0xE794, 0xA780, 0xA100, (0xD9B6, 0xAF48, 0xAF56, 0xAF69, 0xD7C4, 0xD7A2)),
    )
    copies = [dict(copy=name, sha256=sha256(raw).hexdigest(), **trace_branch(raw, entry, player, record, targets))
              for name, raw, entry, player, record, targets in cases]
    panels = [bytes.fromhex(row['initial_panel']) for row in copies]
    assert [index for index in range(21) if panels[0][index] != panels[3][index]] == [0x0A, 0x0F]
    assert [index for index in range(21) if panels[1][index] != panels[3][index]] == [0x0F]
    assert panels[2] == panels[3]
    return dict(passed=True, disk_sha256=sha256(DISK).hexdigest(), copies=copies,
                panel_literal_operands=inspect_panel_literals(cases),
                test_cases=4 * 256, branch_after_non_special_entry_executed=False,
                known_player_fields_preserved=True, independent_player_data_usage_proved=False,
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ArchivedSpecialPlayerTargetVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверено 1024 вызова выбора PLAYER и начальные поля четырёх редакций')
