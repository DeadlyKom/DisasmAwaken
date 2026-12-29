"""Исходные указатели, одиночные маски, очистка и двенадцать форм объектного прохода."""
import re
from PreviewSceneTables import render as render_records, parse as parse_records
from ControlsThreeRowGlyphs import FIELDS as GLYPH_FIELDS

SHAPES = ('BarI','BottomT','OpenRight','Solid','LowerLeft','HorzBars',
          'RightBar','Hollow','VerticalBars','Slash','Cross','Plus')
ARCHIVED_POINTER_NAMES = ('MPIRAT','MTRADER','MARMY','MPOLICE','MHUNTER','MPIRAT',
                         'MUFO','MUFO','MOTSHEL','MMIKR',*('MTRADER',)*6,
                         'MUNKNOWN','MROKET','MSTATION','MCARGO')
POINTER_FIELDS = (('Target',2,'адрес восьми фаз значка класса, порядок MOTAB и определения T_* подтверждены'),)
PIXEL_FIELDS = (('Mask',1,'одиночный бит X внутри экранного байта'),)
CLEAR_FIELDS = (('LeftMask',1,'сохраняемые биты левой части строки'),
                ('RightMask',1,'сохраняемые биты правой части строки'),
                ('StrideWord0',2,'промежуток шага, при классе 25+3*p адрес рисунка, штатный выбор не установлен'),
                ('StrideWord1',2,'промежуток шага, при классе 26+3*p адрес рисунка, штатный выбор не установлен'))
TABLES = (
    ('ControlsObjectGlyphPointers','Source/Controls/Data/ObjectGlyphPointers.asm',0xB7F,0xBA7,
     'FObjectGlyphPointer',POINTER_FIELDS,tuple('Kind'+format(i,'02X') for i in range(20))),
    ('ControlsObjectPixelMasks','Source/Controls/Data/ObjectPixelMasks.asm',0xBA7,0xBAF,
     'FObjectPixelMask',PIXEL_FIELDS,tuple('Phase'+format(i,'02X') for i in range(8))),
    ('ControlsObjectClearMasks','Source/Controls/Data/ObjectClearMasks.asm',0xBAF,0xBDF,
     'FObjectGlyphClearPhase',CLEAR_FIELDS,tuple('Phase'+format(i,'02X') for i in range(8))),
    ('ControlsObjectGlyphs','Source/Controls/Data/ObjectGlyphs.asm',0xBDF,0xE1F,
     'FThreeRowGlyphPhase',GLYPH_FIELDS,tuple(name+format(i,'02X') for name in SHAPES for i in range(8))))


def glyph_targets():
    # первая из восьми физических фаз каждого рисунка
    module, _, start, end, _, fields, names = TABLES[3]
    stride = sum(width for _, width, _ in fields)
    assert stride == 6 and len(names) == 96 and end - start == stride * len(names)
    return {module + '.' + name: 0xDADE + start + index * stride
            for index, name in enumerate(names) if index % 8 == 0}


def render(source, table):
    text, symbols = render_records(source,table,0xDADE)
    if table[0] == 'ControlsObjectClearMasks':
        # Уточнение роли каждого физического байта без приписывания ему штатного игрового назначения.
        lines=text.splitlines(keepends=True)
        phase=None
        for index,line in enumerate(lines):
            if match:=re.match(r'Phase([0-9A-F]{2}):',line):
                phase=int(match[1],16)
            if match:=re.search(r'; StrideWord([01]),',line):
                assert phase is not None and 0<=phase<8
                word=int(match[1])
                kind=25+3*phase+word
                comment=(f'; StrideWord{word}, при ClassCode #{kind:02X}/#{kind+128:02X} исходный адрес #0000 в ПЗУ')
                lines[index]=line[:line.index(';')]+comment+('\n' if line.endswith('\n') else '')
        text=''.join(lines)
        # Шаг совпадает с рисунком, обе условные адресные пары сохраняются физически.
        note = (
            '                ; шаг шесть байтов общий с фазами рисунка, DrawRadar использует только первые две маски на всех трёх строках\n'
            '                ; фаза p = X AND 7, общая маска LeftMask и RightMask равна #FFFF XOR (#E000 >> p)\n'
            '                ; [условные указатели](../../../Docs/ControlsObjectProjection.md#маски-очистки-как-условные-указатели), обычный выбор этих адресов в игре не установлен\n'
        )
        text=text.replace('                assert $ == #E68D',note+'                assert $ == #E68D',1)
    if table[0] == 'ControlsObjectGlyphPointers':
        labels = {address: label for label, address in glyph_targets().items()}
        for address in set(int.from_bytes(source[i:i+2], 'little') for i in range(table[2], table[3], 2)):
            text = text.replace(('#%04X' % address).ljust(60) + '; Target',
                                labels[address].ljust(60) + '; Target')
        for index,name in enumerate(ARCHIVED_POINTER_NAMES):
            old='исходная физическая запись Kind'+format(index,'02X')
            text=text.replace(old,old+', авторский '+name)
    return text.replace('[подготовка и обход объектов](../../../Docs/PreviewQueueBuild.md)',
        '[координаты и значки объектов](../../../Docs/ControlsObjectProjection.md)'), symbols


def parse(text,table):
    module,path,start,end,structure,fields,names=table
    clean=[line.partition(';')[0].strip() for line in text.splitlines()]
    clean=[line for line in clean if line]
    assert clean.pop(0)=='module '+module and clean.pop(0)=='assert $ == #'+format(0xDADE+start,'04X')
    targets = glyph_targets() if table == TABLES[0] else {}
    for name in names:
        assert clean.pop(0)==(name+':').ljust(16)+structure+' {'
        for index,(_,width,_) in enumerate(fields):
            item = clean.pop(0)
            if targets:
                assert item in targets, (name, item)
            else:
                assert re.fullmatch(r'#[0-9A-F]{'+str(width*2)+'}'+(',' if index+1<len(fields) else ''),item)
        assert clean.pop(0)=='}'
    assert clean==['assert $ == #'+format(0xDADE+end,'04X'),'endmodule']
    if targets:
        # разрешать только начало целой формы, исключая отдельные фазы и числовые адреса
        lines = (line.partition(';')[0].strip() for line in text.splitlines())
        text = '\n'.join('#%04X' % targets[line] if line in targets else line for line in lines)
    return parse_records(text,table,0xDADE)


def verify_space_masks(control, root):
    from CheckActionArchivedFileEnd import read_space_entry
    from CheckMusic import PC, SP, Simulator, get_registers
    from CheckMusicGateTicks import Memory

    archive = root / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenSpace.zip'
    old, metadata = read_space_entry(archive, b'CONTROL C')
    assert (metadata['scl_slot'], metadata['origin'], metadata['logical_length']) == (1, 0xC000, 0x084F)
    assert old[0x5A7:0x5DF] == control[0xBA7:0xBDF]
    assert old[0x51B:0x536] == bytes.fromhex('DD7E12 CB27 C67F 6F 3EC5 CE00 67 7E 23 66 6F 09 E5 21AFC5 09 46 23 4E E1')

    class ObservedMemory(Memory):
        def __getitem__(self, address):
            if self.recording and isinstance(address, int) and 0xC57F <= address < 0xC5DF:
                self.reads.append((cpu.registers[PC], address))
            return super().__getitem__(address)

    memory = ObservedMemory(list(bytes(0xC000) + old + bytes(0x4000 - len(old))))
    memory.recording = False
    cpu = Simulator(memory)
    changed = []
    for kind in range(20):
        previous = int.from_bytes(old[0x57F + 2 * kind:0x581 + 2 * kind], 'little')
        current = int.from_bytes(control[0xB7F + 2 * kind:0xB81 + 2 * kind], 'little')
        if old[previous - 0xC000:previous - 0xC000 + 48] != control[current - 0xDADE:current - 0xDADE + 48]:
            changed.append(kind)
    assert changed == [2, 5, 6, 9, 16]

    cases = 0
    tail_classes = set()
    for kind in range(256):
        memory[0xA112] = kind
        for phase in range(8):
            # На входе растеризатора адрес назначения уже рассчитан, X берётся из E'.
            destination = 0x506C
            pixels = [(destination + offset, (kind + phase + 21 * offset) & 255)
                      for offset in (0, 1, 0x100, 0x101, 0x200, 0x201)]
            for address, value in pixels:
                memory[address] = value
            pointer = 0xC57F + ((2 * kind) & 255)
            glyph = (int.from_bytes(memory[pointer:pointer + 2], 'little') + 6 * phase) & 65535
            mask = 0xC5AF + 6 * phase
            left, right = memory[mask:mask + 2]
            source = [memory[(glyph + offset) & 65535] for offset in range(6)]
            cpu.registers[:] = get_registers({'DE':destination, '^DE':phase, 'IX':0xA100,
                                             'SP':0xBFFE, 'PC':0xC50F}, None, False)
            memory.reads, memory.writes = [], []
            memory.recording = True
            for _ in range(96):
                if cpu.registers[PC] == 0xC3EA:
                    break
                cpu.run()
            memory.recording = False
            assert (cpu.registers[PC], cpu.registers[SP]) == (0xC3EA, 0xBFFE)
            assert [(pc, address) for pc, address in memory.reads if pc in (0xC532, 0xC534)] == [
                (0xC532, mask), (0xC534, mask + 1)]
            if 0xC5AF <= pointer < 0xC5DF and (pointer - 0xC5AF) % 6 in (2, 4):
                assert [(pc, address) for pc, address in memory.reads if pc in (0xC528, 0xC52A)] == [
                    (0xC528, pointer), (0xC52A, pointer + 1)]
                assert glyph == 6 * phase
                tail_classes.add(kind)
            assert sorted(memory.writes[:2]) == [(0xBFFC, glyph & 255), (0xBFFD, glyph >> 8)]
            expected = [(address, (value & (right if i & 1 else left)) | source[i])
                        for i, (address, value) in enumerate(pixels)]
            assert memory.writes[2:] == expected, (kind, phase, memory.writes, expected)
            cases += 1
    assert tail_classes == {25 + 3 * phase + delta + high
                            for phase in range(8) for delta in (0, 1) for high in (0, 128)}
    return dict(**metadata, archived_clear_masks=0xC5AF, current_clear_masks=0xE68D,
                matching_clear_and_pixel_mask_bytes=56, changed_nominal_glyph_codes=changed,
                raster_entry=0xC50F, raster_cases=cases, old_tail_pointer_classes=sorted(tail_classes),
                all_three_rows_use_the_same_two_masks=True, prepared_raster_entry=True,
                current_field_usage_fully_proved=False)


def verify_demo_masks(control, root):
    from hashlib import sha256
    from zipfile import ZipFile
    from CheckActionArchivedFileEnd import read_space_entry
    from CheckControlsAuthorDemoHyperJump import CONTROL, unpack
    from CheckMusic import PC, SP, Simulator, get_registers
    from CheckMusicGateTicks import Memory

    archive = root/'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenAuthor.zip'
    with ZipFile(archive) as bundle:
        scl = bundle.read('AWAKEN_D.SCL')
    image = unpack(scl, CONTROL)
    compressed_end = CONTROL + int.from_bytes(scl[CONTROL+4:CONTROL+6], 'little')
    assert scl[compressed_end:compressed_end+13] == b'CONTROL C\x00\xC0\x44\x1D'
    assert image[0xEDC:0xF14] == control[0xBA7:0xBDF]
    assert image[0xE48:0xE6B] == bytes.fromhex(
        '3A7B92 3C DD7E12 2002 3E01 CB27 C6B4 6F 3ECE CE00 67 7E 23 66 6F 09 E5 21E4CE 09 46 23 4E E1')
    space, _ = read_space_entry(root/'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenSpace.zip',
                                b'CONTROL C')
    differs_from_current, differs_from_space = [], []
    for kind in range(20):
        pointers = [int.from_bytes(data[offset+2*kind:offset+2*kind+2],'little')-origin
                    for data,offset,origin in ((image,0xEB4,0xC000),(control,0xB7F,0xDADE),(space,0x57F,0xC000))]
        demo_glyph, current_glyph, space_glyph = [data[pointer:pointer+48]
                                                for data,pointer in zip((image,control,space),pointers)]
        assert len(demo_glyph) == len(current_glyph) == len(space_glyph) == 48
        if demo_glyph != current_glyph:
            differs_from_current.append(kind)
        if demo_glyph != space_glyph:
            differs_from_space.append(kind)
    assert differs_from_current == [6,9] and differs_from_space == [2,5,16]
    assert image[0xEB4+2:0xEB4+4] == image[0xEB4+18:0xEB4+20]

    class ObservedMemory(Memory):
        def __getitem__(self, address):
            if self.recording and isinstance(address,int) and 0xCEB4 <= address < 0xCF14:
                self.reads.append((cpu.registers[PC],address))
            return super().__getitem__(address)

    memory = ObservedMemory(list(bytes(0xC000)+image+bytes(0x4000-len(image))))
    memory.recording = False
    cpu = Simulator(memory)
    profiles = []
    for selector in (0x00,0xFF):
        memory[0x927B] = selector
        tails = set()
        for kind in range(256):
            memory[0xA112] = kind
            effective_kind = 1 if selector == 0xFF else kind
            pointer = 0xCEB4+((2*effective_kind) & 255)
            shape = int.from_bytes(memory[pointer:pointer+2],'little')
            for phase in range(8):
                mask = 0xCEE4+6*phase
                glyph = (shape+6*phase) & 65535
                destination = 0x506C
                pixels = [(destination+offset,(kind+phase+21*offset) & 255)
                          for offset in (0,1,0x100,0x101,0x200,0x201)]
                for address,value in pixels:
                    memory[address] = value
                left,right = memory[mask:mask+2]
                source = [memory[(glyph+i) & 65535] for i in range(6)]
                cpu.registers[:] = get_registers(dict(DE=destination,IX=0xA100,SP=0xBFFE,PC=0xCE3C,
                    **{'^DE':phase}),None,False)
                memory.reads, memory.writes = [], []
                memory.recording = True
                for _ in range(96):
                    if cpu.registers[PC] == 0xCD17:
                        break
                    cpu.run()
                memory.recording = False
                assert (cpu.registers[PC],cpu.registers[SP]) == (0xCD17,0xBFFE)
                assert [(pc,address) for pc,address in memory.reads if pc in (0xCE67,0xCE69)] == [
                    (0xCE67,mask),(0xCE69,mask+1)]
                if 0xCEE4 <= pointer < 0xCF14 and (pointer-0xCEE4) % 6 in (2,4):
                    assert [(pc,address) for pc,address in memory.reads if pc in (0xCE5D,0xCE5F)] == [
                        (0xCE5D,pointer),(0xCE5F,pointer+1)]
                    assert glyph == 6*phase
                    tails.add(kind)
                assert sorted(memory.writes[:2]) == [(0xBFFC,glyph & 255),(0xBFFD,glyph >> 8)]
                expected = [(address,(value & (right if i & 1 else left)) | source[i])
                            for i,(address,value) in enumerate(pixels)]
                assert memory.writes[2:] == expected
        assert tails == ({25+3*p+delta+high for p in range(8) for delta in (0,1) for high in (0,128)}
                         if selector == 0 else set())
        profiles.append(dict(selector=selector,raster_cases=2048,tail_pointer_classes=sorted(tails)))
    return dict(archive_sha256=sha256(archive.read_bytes()).hexdigest(),stream_offset=CONTROL,
        scl_sha256=sha256(scl).hexdigest(),expanded_sha256=sha256(image).hexdigest(),
        origin=0xC000,matching_mask_bytes=56,table=0xCEB4,clear_masks=0xCEE4,
        glyph_codes_different_from_current=differs_from_current,glyph_codes_different_from_space=differs_from_space,
        demo_class_09_uses_class_01_shape=True,
        selector_address=0x927B,raster_entry=0xCE3C,raster_exit=0xCD17,profiles=profiles,
        fixed_screen_pointer_and_class_prepared=True,current_game_reachability_proved=False)


def verify_archived_roles():
    """Сверка MOTAB, MPALKA, MMASK и всех форм без публикации исходников."""
    from hashlib import sha256
    import json
    from zipfile import ZipFile
    from CheckControlsArchivedHyperEffect import read_entry
    from CheckIntro import ROOT

    archive_path = ROOT / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenSources.zip'
    digest = sha256(archive_path.read_bytes()).hexdigest()
    assert digest == 'd3a9efb3b7d4dbd9a2c44f5ed4d43801723a2a9f6393e7266c7ebb57c6c3647b'
    with ZipFile(archive_path) as archive:
        disk_member = archive.read('awk1.trd')
        _, source, _ = read_entry(disk_member, b'PANEL   a')
        _, definitions, _ = read_entry(disk_member, b'EQUS    a')
        _, model_notes, _ = read_entry(disk_member, b'3DTABS  a')
    lines = source.split(b'\r')
    shape_labels = ('MCARGO', 'MROKET', 'MSTATION', 'MTRADER', 'MARMY', 'MMIKR',
                    'MOTSHEL', 'MHUNTER', 'MUFO', 'MUNKNOWN', 'MPIRAT', 'MPOLICE')
    # Чтение токенизированных байтовых объявлений, выражения и неизвестные команды не исполняются.
    def read_bytes(label, count):
        start = lines.index(label.encode('ascii'))
        data = bytearray()
        for line in lines[start + 1:start + 1 + count]:
            match = re.fullmatch(rb'\x06[\x80-\x8f]\x05g\x06\x83([%#0-9A-F,]+)', line)
            assert match, (label, line)
            for literal in match[1].split(b','):
                value = int(literal[1:], 2) if literal.startswith(b'%') else (
                    int(literal[1:], 16) if literal.startswith(b'#') else int(literal))
                assert 0 <= value <= 255
                data.append(value)
        return bytes(data)

    begin, end = lines.index(b'MOTAB'), lines.index(b'MPALKA')
    pointers = []
    for line in lines[begin + 1:end]:
        match = re.fullmatch(rb'\x06[\x80-\x8f]\x05h\x06\x83(M[A-Z]+)', line)
        if match:
            pointers.append(match[1].decode('ascii'))
        else:
            assert line == b'\x06\x8c\x05\x9f 6:\x05hMTRADER:\x05\xa0'
            pointers.extend(['MTRADER'] * 6)
    assert len(pointers) == 20
    assert pointers == ['MPIRAT', 'MTRADER', 'MARMY', 'MPOLICE', 'MHUNTER', 'MPIRAT',
                        'MUFO', 'MUFO', 'MOTSHEL', 'MMIKR'] + ['MTRADER'] * 6 + [
                        'MUNKNOWN', 'MROKET', 'MSTATION', 'MCARGO']
    assert tuple(pointers) == ARCHIVED_POINTER_NAMES
    # Сверка каждого указателя с текущим адресом физической формы и всех 632 растровых байтов.
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    _, control, _ = read_entry(disk, b'CONTROL C')
    addresses = {label: 0xE6BD + index * 48 for index, label in enumerate(shape_labels)}
    pointer_bytes = b''.join(addresses[label].to_bytes(2, 'little') for label in pointers)
    pixel_masks, clear_masks = read_bytes('MPALKA', 8), read_bytes('MMASK', 8)
    glyphs = b''.join(read_bytes(label, 24) for label in shape_labels)
    expected = pointer_bytes + pixel_masks + clear_masks + glyphs
    assert len(expected) == 672 and expected == control[0xB7F:0xE1F]
    assert len(clear_masks) == 48 and all(clear_masks[i + 2:i + 6] == bytes(4) for i in range(0, 48, 6))
    roles = [dict(class_code=index, archived_label=label, current_address=addresses[label],
                  current_shape=SHAPES[shape_labels.index(label)]) for index, label in enumerate(pointers)]
    # Проверка числовых определений типов, имя MUNKNOWN само по себе не определяет смысл класса.
    type_definitions = {}
    for line in definitions.split(b'\r'):
        match = re.fullmatch(rb'(T_[A-Z0-9]+)\x06[\x80-\x8f]\x05f\x06\x82#([0-9A-F]+)\xfe(.+)', line)
        if match:
            type_definitions[match[1].decode('ascii')] = dict(value=int(match[2], 16),
                comment=match[3].decode('cp866'), raw_hex=line.hex())
    expected_types = dict(T_PIRAT=0, T_TRADER=1, T_MILITARY=2, T_POLICE=3, T_LEGIONER=4,
        T_PIRAT2=5, T_UFO=6, T_UFO2=7, T_HERMIT=8, T_MIKR=9, T_CHIP=16,
        T_ROKET=17, T_STATION=18, T_CARGO=19, T_TRASH=20, T_TARGET=22)
    assert {name:row['value'] for name,row in type_definitions.items()} == expected_types
    assert type_definitions['T_MIKR']['comment'] == 'МИКРО КОРАБЛЬ'
    assert type_definitions['T_CHIP']['comment'] == 'ОСКОЛОК'
    assert 'МИКРО КОРАБЛИКИ\rВЫЛЕТАЮТ ИЗ ДРУГИХ\rIMIK1:'.encode('cp866') in model_notes
    assert roles[9]['archived_label']=='MMIKR' and roles[16]['archived_label']=='MUNKNOWN'
    for role in roles:
        role['type_constants'] = [name for name,row in type_definitions.items() if row['value']==role['class_code']]
    # Связь с текущим создателем, инструкция проверяется в зарегистрированном коде ACTION.
    flow = json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    action_flow = next(region['instructions'] for region in flow if region['name']=='Action')
    micro_writes = [row for row in action_flow if row['operation']=='LD (IY+#12),#09']
    assert len(micro_writes)==1 and 0xE86B<=micro_writes[0]['address']<0xE91E
    _, action, _ = read_entry(disk, b'ACTION  C')
    writer = micro_writes[0]
    assert writer['slot']==17 and bytes.fromhex(writer['hex'])==bytes.fromhex('FD 36 12 09')
    assert action[writer['offset']:writer['offset']+4]==bytes.fromhex(writer['hex'])
    # Связь ACTN с нынешним LinkFlags и конкретными писателями ракетного состояния.
    record_offsets = {}
    for line in definitions.split(b'\r'):
        match = re.fullmatch(rb'(SUBJ|ACTN|RAND|MSPD|RSPD|LZS|TYPE)\x06[\x80-\x8f]\x05f\x06\x82(\d+)', line)
        if match:
            record_offsets[match[1].decode('ascii')] = int(match[2])
    assert record_offsets == dict(SUBJ=11, ACTN=12, RAND=13, MSPD=15, RSPD=16, LZS=17, TYPE=18)
    definition_rows = definitions.split(b'\r')
    actn = next(i for i,line in enumerate(definition_rows) if line.startswith(b'ACTN\x06'))
    flag_notes = definition_rows[actn+1:actn+4]
    assert flag_notes[:2] == [b'\xfeBITS:', b'\xfe0-ATACK YOU,1-ROKET ATACK,2-ROKET KILLED YOU']
    current_code = {row['address']:row for row in action_flow}
    expected_writers = {0x6127:('LD (IY+#12),#11','fd361211'),
        0x613B:('SET 1,(HL)','cbce'), 0xF585:('SET 1,(IY+#0C)','fdcb0cce'),
        0xF62C:('SET 2,(IY+#0C)','fdcb0cd6')}
    rocket_writers = []
    for address,(operation,code_hex) in expected_writers.items():
        row=current_code[address]
        assert row['operation']==operation and row['hex']==code_hex
        assert action[row['offset']:row['offset']+len(bytes.fromhex(code_hex))]==bytes.fromhex(code_hex)
        rocket_writers.append(dict(address=address,operation=operation,hex=code_hex))
    report = dict(passed=True, archive_sha256=digest, original_disk_sha256=sha256(disk).hexdigest(),
        source='awk1.trd:PANEL.a', matched_bytes=672, matched_pointer_bytes=40,
        pixel_mask_bytes=8, clear_mask_bytes=48, glyph_bytes=576,
        archived_repeat_six_traders_expanded=True, roles=roles,
        clear_phase_declared_bytes=6, clear_phase_zero_tail_bytes=4,
        space_control_comparison=verify_space_masks(control, ROOT),
        demo_control_comparison=verify_demo_masks(control, ROOT),
        zero_tail_global_unusedness_proved=False,
        type_definitions=type_definitions, micro_ship_class_code=9, chip_class_code=16,
        current_micro_ship_class_writer=micro_writes[0]['address'],
        current_micro_ship_write_hex=writer['hex'],
        archived_record_offsets=record_offsets,archived_actn_notes_hex=[line.hex() for line in flag_notes],
        current_rocket_class_and_flag_writers=rocket_writers,
        trader_icon_only_alias_codes=list(range(10,16)),
        unresolved_archived_names=[],
        shared_icon_does_not_prove_equal_gameplay_classes=True,
        full_class_behavior_proved=False, assembly_executed=False, native_execution=False)
    path = ROOT / 'Tools/Disasm/Reports/ArchivedObjectGlyphRolesVerification.json'
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return report
