"""Статическая сверка исходников с исходными байтами и реестром, без сборки."""

from pathlib import Path
import hashlib
import json
import re
import sys


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Tools/Disasm/Research"))
from MarketScriptTable import PATH as MARKET_SCRIPT_PATH, START as MARKET_SCRIPT_START, parse as parse_market_script
from SourcePresentation import structure_source_lines


def record_role_offsets(symbols):
    text = (ROOT / 'Includes/Const/Include.inc').read_text('utf-8')
    block, = re.findall(r'(?ms)^ +module ActionRecordRole\s*$(.*?)^ +endmodule\s*$', text)
    aliases = {}
    for line in block.splitlines():
        code = line.split(';',1)[0].strip()
        if not code or code == 'assert FActionRecord.Unknown11 == #11':
            continue
        name, equ, field = code.split()
        assert equ == 'equ' and field == 'FActionRecord.Unknown11' and name not in aliases
        aliases[name] = symbols[field.upper()]
    assert set(aliases) == {'DecayCount','AttackThreshold','PlayerMissile','CargoAmount'}
    assert set(aliases.values()) == {0x11} and symbols['FACTIONRECORD'] == 64
    return {'ACTIONRECORDROLE.' + name.upper():value for name,value in aliases.items()}


def structure_symbols(source_path=None):
    """Чтение DB/DW/DS и вложенных STRUCT из фактических объявлений, без внешнего реестра."""
    symbols = {}
    current = None
    offset = 0
    source_path=Path(source_path) if source_path is not None else ROOT / "Includes/Structs/Include.inc"
    for _, line in structure_source_lines(source_path):
        code = line.split(";", 1)[0].strip()
        declaration = re.fullmatch(r"struct\s+(\w+)", code, re.I)
        if declaration:
            current, offset = declaration[1].upper(), 0
        elif current and code.lower() == "ends":
            symbols[current] = offset
            current = None
        elif current and code:
            field = re.fullmatch(r"(\w+)\s+(db|dw|ds|text)\s+(.+)", code, re.I)
            if not field:
                nested = re.fullmatch(r"(\w+)\s+(\w+)", code)
                if not nested or nested[2].upper() not in symbols:
                    raise ValueError("Не поддержано поле структуры: " + code)
                prefix=current+'.'+nested[1].upper();kind=nested[2].upper()
                symbols[prefix]=offset
                # Создание относительных имён вложенных полей по уже объявленной реальной структуре.
                children=[(name[len(kind):],value) for name,value in symbols.items() if name.startswith(kind+'.')]
                for suffix,value in children:symbols[prefix+suffix]=offset+value
                offset+=symbols[kind]
                continue
            symbols[current + "." + field[1].upper()] = offset
            if field[2].lower() in ("ds", "text"):
                count = field[3].split(",", 1)[0].strip().replace("#", "0x")
                offset += int(count, 0)
            else:
                offset += (1 if field[2].lower() == "db" else 2) * len(field[3].split(","))
    return symbols


def read_json(name):
    return json.loads((ROOT / "Tools/Disasm/Reports" / name).read_text(encoding="utf-8"))


def verify_source_allocations(manifest, sources, disk):
    """Привязка извлечённых секторов к каталогу и байтам оригинального TRD."""
    # Проверка полного оригинала до использования извлечённых копий как эталона.
    digest = hashlib.sha256(disk).hexdigest()
    if len(disk) != 655360 or len(disk) != manifest['size'] or digest != manifest['sha256']:
        raise ValueError("Оригинальный TRD отличается от зарегистрированного образа")
    entries = manifest['entries']
    slots = [entry['slot'] for entry in entries]
    actual_slots = {slot for slot in range(128) if disk[16 * slot] != 0}
    if len(slots) != len(set(slots)) or set(slots) != actual_slots or set(sources) != actual_slots:
        raise ValueError("Набор извлечённых записей отличается от каталога TRD")
    verified_bytes = 0
    for entry in entries:
        header = disk[16 * entry['slot']:16 * entry['slot'] + 16]
        # Расчёт физического диапазона по самому дисковому заголовку, не по копии манифеста.
        offset = (header[15] * 16 + header[14]) * 256
        length = header[13] * 256
        if header[14] >= 16 or offset < 4096 or offset + length > len(disk):
            raise ValueError("Диапазон записи выходит за область файлов TRD")
        if (entry['offset'], entry['allocated_length']) != (offset, length):
            raise ValueError("Физический диапазон манифеста отличается от каталога TRD")
        data = sources[entry['slot']]
        # Сверка всей выделенной области, включая хвост последнего сектора и удалённые записи.
        if data != disk[offset:offset + length] or hashlib.sha256(data).hexdigest() != entry['sectors_sha256']:
            raise ValueError("Извлечённые сектора отличаются от оригинального TRD, слот " + str(entry['slot']))
        verified_bytes += length
    return dict(original_disk_sha256=digest, original_disk_bytes=len(disk),
                extracted_allocations_checked=len(entries), extracted_allocation_bytes_checked=verified_bytes,
                allocation_offsets_derived_from_original_catalogue=True,
                deleted_allocations_and_sector_tails_included=True)



def verify_slot_menu_rows(symbols, station, source_map):
    """Две таблицы подписей, исходные номера позиций и границы прохода PrintText."""
    def lines(path):
        return [code for line in (ROOT / path).read_text('utf-8').splitlines()
                if (code := line.split(';', 1)[0].strip())]

    # размеры полей берутся из действующего объявления структуры
    fields = {'Caption': 0, 'VisibleDigit': 10, 'BreakCode': 11}
    stride = symbols['FSLOTMENUROW']
    assert stride == 12 and all(symbols['FSLOTMENUROW.' + k.upper()] == v for k, v in fields.items())
    order = lines('Source/Files/04_STATIONF.inc')
    labels, counts = {}, {}
    for kind, first, caption in [('Save', 0xDE53, 'В позицию '), ('Load', 0xDE8F, 'С позиции ')]:
        stem = kind + 'SlotLabels'
        path = 'Source/Station/Data/' + stem + '.asm'
        begin = first - 0x6000
        end = first + 5 * stride
        row, = (r for r in source_map if r['path'] == path)
        assert (row['slot'], row['offset'], row['length'], row['origin'], row['kind']) == (
            4, begin, 5 * stride, first, 'typed_data')
        inc = f'include "../Station/Data/{stem}.asm"'
        pos = order.index(inc)
        assert order.count(inc) == 1 and order[pos-2:pos+3] == [
            f'assert $ == #{begin:04X}', f'disp #{first:04X}', inc,
            'ent', f'assert $ == #{end-0x6000:04X}']
        assert not any(stem + '.bin' in line for line in order)
        # адрес начала задаёт физическая метка первой строки
        start = kind + 'Options'
        labels['SaveSlotText.' + start] = first
        panel = lines(f'Source/Station/Draw{kind}SlotPanel.asm')
        assert panel.count('LD HL, SaveSlotText.' + start) == 1
        code = lines(path)
        assert code[:3] == ['module SaveSlotText', f'assert $ == #{first:04X}', start + ':']
        assert code[-3:] == [f'assert {kind}Row5 == {start} + 4 * FSlotMenuRow',
                             f'assert $ == #{end:04X}', 'endmodule']
        assert len(code) == 6 + 5 * 5
        actual = bytearray()
        for i in range(5):
            name = f'{kind}Row{i+1}'
            label = 'SaveSlotText.' + name
            labels[label] = first + len(actual)
            labels.update({label + '.' + field: labels[label] + offset for field, offset in fields.items()})
            decl, text, digit, control, close = code[3+5*i:8+5*i]
            assert decl == name + ':'.ljust(16-len(name)) + 'FSlotMenuRow {' and close == '}'
            assert text.startswith('{ ') and text.endswith(' },') and digit.endswith(',')
            # сверяем отдельно префикс CP866, видимую цифру и управляющий байт
            tokens = text[2:-3].split(', ') + [digit[:-1]]
            assert all(re.fullmatch(r'#[0-9A-F]{2}', v) for v in tokens)
            data = bytes(int(v[1:], 16) for v in tokens)
            assert data == caption.encode('cp866') + bytes([0x31 + i])
            assert control == ('TextConst.CarriageReturn' if i < 4 else 'TextConst.LineFeed')
            actual.extend(data)
            actual.append(symbols[control.upper()])
        expected = station[begin:end-0x6000]
        assert actual == expected == (ROOT / f'Source/Station/Resources/{stem}.bin').read_bytes()
        counts[stem] = dict(rows=5, bytes=len(actual), first=first, last_control=actual[-1])
    assert {k.upper():v for k, v in labels.items()} == {
        k:v for k, v in symbols.items() if k.startswith('SAVESLOTTEXT.')}
    return counts


def verify_panel_records(symbols, station):
    """Сверить реальные имена с результатом поиска LF/CR на тех же байтах."""
    from StationPanelTextResources import RESOURCES, records, path

    def lines(filename):
        return [code for line in (ROOT / filename).read_text('utf-8').splitlines()
                if (code := line.split(';', 1)[0].strip())]

    evidence = read_json('StationPhysicalTextSelectorsVerification.json')
    assert evidence['passed'] and evidence['real_original_skip_code'] and evidence['registers_and_carry_checked']
    tables = {t['name']: t for t in evidence['tables']}
    bases = {'EquipmentDescriptions':'EquipmentText', 'DecodedMessages':'DecodedMessageText',
             'QueuedMessages':'QueuedMessageText', 'EnvironmentLabels':'EnvLabels', 'GameSettingsLabels':'FlightLabels'}
    order = lines('Source/Files/04_STATIONF.inc')
    checked = {}
    for start, end, stem, count, sep, consumer in RESOURCES:
        if stem not in bases:
            continue
        # один вызов процедуры получает начало таблицы, а поиск возвращает первый байт выбранной записи
        first = start + 0x6000
        module = bases[stem]
        assert lines(f'Source/Station/{consumer}.asm').count(f'LD HL, {module}.Entry') == 1
        include = f'include "../Station/Data/{stem}.asm"'
        pos = order.index(include)
        assert order.count(include) == 1 and order[pos-2:pos+3] == [
            f'assert $ == #{start:04X}', f'disp #{first:04X}', include, 'ent', f'assert $ == #{end:04X}']
        assert not any(stem + '.bin' in item for item in order)
        code = lines(f'Source/Station/Data/{stem}.asm')
        assert code[:2] == ['module ' + module, f'assert $ == #{first:04X}']
        assert code[-2:] == [f'assert $ == #{0x6000+end:04X}', 'endmodule']
        blob = (ROOT / path(stem)).read_bytes()
        assert blob == station[start:end]
        actual = bytearray()
        labels = {}
        for entry in code[2:-2]:
            label, _, op = entry.rpartition(':')
            op = op.strip()
            if label:
                name = (module + '.' + label).upper()
                assert name not in labels and symbols[name] == first + len(actual)
                labels[name] = symbols[name]
            if op.startswith('db '):
                operands = op[3:].split(', ')
                assert set(operands) <= {'TextConst.CarriageReturn', 'TextConst.LineFeed', 'TextConst.Space'}
                actual.extend(symbols[k.upper()] for k in operands)
            else:
                item = re.fullmatch(r'incbin "\.\./Resources/(\w+)\.bin", #([0-9A-F]+), #([0-9A-F]+)', op)
                assert item and item[1] == stem, op
                off, size = int(item[2],16), int(item[3],16)
                assert off == len(actual) and size and off+size <= len(blob)
                part = blob[off:off+size]
                assert not ({10, 13} & set(part)) and part.strip(b' ')
                actual.extend(part)
        assert actual == blob and symbols[module.upper()+'.ENTRY'] == first
        assert labels == {k:v for k,v in symbols.items() if k.startswith(module.upper()+'.')}
        # CR внутри уведомления не открывает следующую запись LF, конечный LF не является подписью
        found = tables[stem]
        assert found['base'] == first and found['delimiter'] == (10 if sep=='LF' else 13)
        addresses = [first+offset for offset, _ in records(blob, sep)]
        assert len(addresses) == count and list(labels.values()) == [first, *addresses]
        assert addresses == [row['address'] for row in found['physical_indices_checked']]
        checked[stem] = dict(bytes=len(actual), records=count)
    assert set(checked) == set(bases)
    return checked


def verify_station_text(symbols, station):
    """Сопоставление полей CP866 и команд печати с байтами STATIONF."""
    def lines(path):
        return [code for line in (ROOT / path).read_text('utf-8').splitlines()
                if (code := line.split(';', 1)[0].strip())]

    order = lines('Source/Files/04_STATIONF.inc')
    counts = {}
    for stem, module, first, end, fields in (
        ('SubscriberSystemRows', 'SubscriberRows', 0xE0E4, 0xE262, 34),
        ('FuelAndDeliveryLabels', 'FuelAndDelivery', 0xF066, 0xF0B2, 7),
    ):
        include = f'include "../Station/Data/{stem}.asm"'
        pos = order.index(include)
        assert order.count(include) == 1 and order[pos-2:pos+3] == [
            f'assert $ == #{first-0x6000:04X}', f'disp #{first:04X}', include,
            'ent', f'assert $ == #{end-0x6000:04X}']
        source = lines(f'Source/Station/Data/{stem}.asm')
        assert source[:2] == ['module '+module, f'assert $ == #{first:04X}']
        assert source[-2:] == [f'assert $ == #{end:04X}', 'endmodule']
        expected = station[first-0x6000:end-0x6000]
        blob = (ROOT / f'Source/Station/Resources/{stem}.bin').read_bytes()
        assert blob == expected
        parts = list(re.finditer(rb'[\x20-\xff]+|[\x00-\x1f]+', expected))
        assert len(parts) == len(source)-4
        emitted = bytearray()
        names = {}
        slices = 0
        for line, part in zip(source[2:-2], parts):
            label, _, op = line.rpartition(':')
            op = op.strip()
            if label:
                name = (module+'.'+label).upper()
                assert name not in names and symbols[name] == first+len(emitted)
                names[name] = symbols[name]
            if part[0][0] >= 32:
                item = re.fullmatch(r'incbin "\.\./Resources/(\w+)\.bin", #([\dA-F]+), #([\dA-F]+)', op)
                assert item and item[1] == stem and label, line
                offset, size = int(item[2], 16), int(item[3], 16)
                assert offset == part.start() and size == len(part[0])
                emitted.extend(blob[offset:offset+size])
                slices += 1
            else:
                assert op.startswith('db TextConst.') and bool(label) == (part.start() == 0)
                emitted.extend(symbols[v.upper()] for v in op[3:].split(', '))
            assert emitted[part.start():] == part[0], line
        assert names == {k: v for k, v in symbols.items() if k.startswith(module.upper()+'.')}
        assert slices == fields and emitted == expected
        counts[stem] = dict(fields=slices, labels=len(names), bytes=len(emitted))
    assert station[0x8262] == symbols['TEXTCONST.LINEFEED'] == 10
    assert symbols['FUELANDDELIVERY.ENTRY'] == 0xF066
    return counts


def verify_map_math(symbols, sources):
    """Литералы KARTA в другом порядке относительно двух физических таблиц CONTROL0."""
    from ControlsRootCacheData import validate as root_bytes
    from ControlsSquareTable import validate as square_bytes
    unit = (ROOT/'Source/Files/07_KARTA.inc').read_text('utf8')
    include = 'include "../Map/Data/DistanceTables.asm"'
    assert unit.count(include) == 1
    assert re.search(r'assert \$ == #2900\s+disp #E900\s+' + re.escape(include) +
                     r'\s+ent\s+assert \$ == #2E00', unit)
    path = ROOT/'Source/Map/Data/DistanceTables.asm'
    lines = [line.partition(';')[0].strip() for line in path.read_text('utf8').splitlines()]
    ops = [line for line in lines if line and not line.startswith('assert ')]
    assert ops.pop(0) == 'module MapMathTables' and ops.pop() == 'endmodule'
    layout = [('SquareLow', 'Squares', 0, 256), ('SquareHigh', 'Squares', 256, 256)]
    for page, low, high in ((0,'Seed','DirectSeed'), (256,'OffsetLow','DirectLow'), (512,'OffsetHigh','DirectHigh')):
        layout.extend(((low,'RootSeeds',page,233), (high,'RootSeeds',page+233,23)))
    emitted = bytearray()
    for op, item in zip(ops, layout, strict=True):
        part = re.fullmatch(r'(\w+): +incbin "\.\./Resources/(Squares|RootSeeds)\.bin", #([0-9A-F]+), #([0-9A-F]+)', op)
        assert part and (part[1], part[2], int(part[3],16), int(part[4],16)) == item, op
        label, stem, offset, size = item
        assert symbols['MAPMATHTABLES.'+label.upper()] == 0xE900+len(emitted)
        raw = (path.parent.parent/'Resources'/(stem+'.bin')).read_bytes()
        emitted.extend(raw[offset:offset+size])
    assert symbols['MAPCONST.SQUARELOWPAGE'] == 0xE9
    assert [symbols['MAPROOTCONST.'+name] for name in ('SEEDPAGE','OFFSETLOWPAGE','OFFSETHIGHPAGE')] == [235,236,237]
    assert symbols['MAPROOTCONST.DIRECTSTART'] == 233
    assert symbols['FSQUARETABLEBYTE'] == symbols['FROOTCACHEBYTE'] == 1
    assert emitted == sources[7][0x2900:0x2E00] == square_bytes(sources[22]) + root_bytes(sources[22])
    return dict(labels=len(layout), bytes=len(emitted), planes=5, first_direct_index=233)


def verify_state_transfer(symbols):
    # В блоке после ACTION разрешены только проверки адресов, не выделяющие память.
    path = ROOT / 'Builder/StateTransfer.inc'
    entry = 'include "../Source/Files/17_ACTION.inc"'
    check = 'include "StateTransfer.inc"'
    main = (ROOT / 'Builder/Main.asm').read_text('utf-8')
    assert main.count(check) == 1 and main.index(entry) < main.index(check) < main.index('"S17.C"')
    def side(text):
        # Суммы, разности и произведения смещений без исполнения текста исходника.
        fields = re.split(r'\s+([+-])\s+', text)
        value = 0
        for i in range(0, len(fields), 2):
            term = 1
            for name in fields[i].split(' * '):
                term *= int(name) if name.isdecimal() else symbols[name.upper()]
            value += -term if i and fields[i-1] == '-' else term
        return value

    pairs = []
    for line in path.read_text('utf-8').splitlines():
        statement = line.partition(';')[0].strip()
        if not statement:
            continue
        match = re.fullmatch(r'assert (.+?) (==|<=) (.+)', statement)
        assert match, statement
        left, right = side(match[1]), side(match[3])
        assert (left == right if match[2] == '==' else left <= right), statement
        pairs.append((left, right))
    # Контроль в том числе обеих границ наложения и последнего смещения второго набора.
    # Каждая пара кодов оснащения покрывает строку груза, остаток рынка и цена попадают в соседние слова.
    sales = tuple(a for j in range(4) for a in (0x98B4+2*j,0x98B5+2*j,
                   0x98B4+2*j,0x98B5+2*j,0x95B7+2*j,0x95B8+2*j))
    offsets = (0x7ED5,*sales,0x9849,0x984A,14,15,16,17,19,21,22,0x9BCB,0x9BCC,0x9BCD,0x9BCE,
               0x9C32,0x9C36,0x9C38,0x9C3A,0x9C3C,0x9C3E,0x9C40,
               0x9C36,0x9C37,0x9C38,0x9C39,0x9C3A,0x9C3C,0x9C3D,
               0x98B5,0x98B6,0x98B7,0x98B8,0x98BA,0x98BB,0x98BC,
               0x9C3B,0x9C3E,0x9C3F,0x99A3,0x9D25,0x9D25,0x99AE,0x9D30,
               0x99A3,0x99A4,0x99A5,0x99A6,0x99A7,0x99A8,0x99A9,0x99AA,
               0x99AB,0x99AC,0x99AD,0x99AE,0x99AF,0x99B0,
               0x9D25,0x9D27,0x9D2B,0x9D2F,0x9D30,0x9D3F,0x9D3F,
               0x84,0x85,0x86,0x88,0x8A,0x8B,0x9B,0xAB,
               # Все 14 кодов количества, затем размеры трёх наборов и граница Order3.
               *range(0xBB,0xC9),60,30,60,0x9632,30,28,14,14,0x9C88)
    assert pairs == [(n,n) for n in offsets]+[(0xCB,481),(481,481)]


def verify_modified_sources(records, indexed, globals_checked):
    """Связать каждый байт записи с командами до подмены и с реальным исходником."""
    direct = indirect = anchored = 0
    sites, touched, pairs, seen = set(), set(), {}, set()
    # Для косвенных обращений отдельно проверяем множество известных целей.
    through_hl = {
        ('Action',0xE54D): ('DEC (HL)', (0xE507,)),
        ('Music',0xE642): ('LD (HL),A', (0xDE4D,)),
        ('Music',0xE693): ('LD (HL),A', (0xDEDB,)),
        ('Music',0xE6EB): ('LD (HL),#00', (0xE2B9,)),
        ('Controls',0xDE88): ('LD (HL),A', (0x7B97,)),
        ('Controls',0xDE93): ('LD (HL),A', tuple(range(0x7B9D,0x7BC8,6)))
    }
    for row in records:
        key = row['writer_slot'],row['writer_offset']
        start = row['target_slot'],row['target_offset']
        assert (key,start) not in seen, row
        seen.add((key,start))
        path,writer,operand,code,_ = indexed[key]
        assert (path,writer) == (row['path'],row['writer']), row
        target, size = row['target'], row['size']
        # У прямой записи размер задаёт исходный регистр, адрес стоит в конце команды.
        store = re.fullmatch(r'LD \(([^)]+)\), (HL|DE|BC|IX|SP|A)',operand)
        if store and store[1] != 'HL':
            assert re.fullmatch(r'[A-Za-z_]\w*(?:\.\w+)+(?:\s*\+\s*(?:[0-9]+|#[0-9A-Fa-f]+))?',store[1]), operand
            assert size == (1 if store[2] == 'A' else 2), row
            assert bytes.fromhex(code['hex'])[-2:] == target.to_bytes(2,'little')
            direct += 1
        else:
            op, allowed = through_hl[row['region'],writer]
            assert size == 1 and code['operation'] == op and target in allowed, row
            indirect += 1
        # Файловое смещение обязательно. Один адрес CPU используют разные образы и разные страницы.
        delta = target - row['target_instruction']
        slot,pos = start
        dst = indexed[slot,pos-delta]
        path,pc,_,ins,placements = dst
        assert (path,pc,ins['operation']) == (row['target_path'],row['target_instruction'],row['target_operation']), row
        length = len(bytes.fromhex(ins['hex']))
        assert 0 <= delta < length and 0 <= row['target_bank'] < 8, row
        sites.add((slot,pos,size))
        if delta in placements:
            anchored += 1
        for j in range(size):
            touched.add((slot,pos+j))
        # Старший байт слова иногда меняет код следующей команды.
        if delta+size > length:
            assert delta+size == length+1 and size == 2
            path2,pc2,_,following,_ = indexed[slot,pos+1]
            assert path2 == path and pc2 == target+1, row
            first = bytes.fromhex(ins['hex'])[delta:]
            second = bytes.fromhex(following['hex'])[:1]
            value = (first+second).hex().upper()
            pairs.setdefault((slot,target,row['target_bank'],value),[]).append(writer)
            assert delta in placements or target in (0x6E75,0x6E88,0x6E9B), row
    expected = {
        (17,0x6E75,5,'0000'):[0x7649,0x7666], (17,0x6E88,5,'0000'):[0x764C,0x7669],
        (17,0x6E9B,5,'0000'):[0x764F,0x766C], (22,0xD600,1,'0030'):[0xD59E],
        (4,0xAED6,2,'4826'):[0xAD43,0xADA2], (4,0xC17C,0,'722C'):[0xBF51],
        (4,0x6309,5,'75ED'):[0x42AC],
    }
    for address,pc in zip((0xCB54,0xCB8B,0xCB6F,0xCBD8,0xCBBC,0xCBEE),
                          (0xAD24,0xAD27,0xAD32,0xAD35,0xAD40,0xAD43)):
        expected[17,address,0,'00CB'] = [pc]
    expected[3,0x6839,5,'0000'] = [0x67FF]
    assert pairs == expected, pairs
    # Из двенадцати записей StationBoot шесть диапазонов уже имеют других писателей.
    assert (direct,indirect,len(sites),len(touched)) == (1626,13,955,1218)
    return dict(direct=direct, indirect=indirect, physical_target_ranges=len(sites),
                physical_bytes=len(touched), writes_with_placement_assertion=anchored,
                checked_module_labels=len(globals_checked),
                split_instruction_writes=sum(map(len,pairs.values())),
                split_targets=[dict(slot=slot,address=address,bank=bank,original_bytes=raw,writers=writers)
                               for (slot,address,bank,raw),writers in sorted(pairs.items())],
                runtime_reachability_proved=False, indirect_writers_exhausted=False)


def verify_vertex_return(symbols, sources, addresses, actual, placements):
    """Проверка нетипичного пути к RET, адреса слов принадлежат разным банкам."""
    action, model = sources[17], sources[24]
    # Указатель начинается со старшего байта одной записи и захватывает младший байт другой.
    lo = symbols['ACTIONOBJECTPOINTERS.OFFSET98.TARGET'] - 0x6000
    hi = symbols['ACTIONOBJECTPOINTERS.OFFSET9A.TARGET'] - 0x6000
    assert hi - lo == symbols['FOBJECTDATAPOINTER'] == 2
    target = symbols['ACTIONMODELS.CRG1']
    assert action[lo:hi+2] == target.to_bytes(2, 'little') * 2
    pointer = int.from_bytes(action[lo+1:hi+1], 'little')
    assert lo + 1 == 0x3E99 and pointer == 0xD2D8
    # В OBJECT3D пара состоит из последнего индекса грани и заголовка следующей грани Kd14.
    assert pointer == symbols['ACTIONMODELS.R128A_09'] + symbols['FACTIONMODELPRIMITIVE4.VERTEX3']
    assert pointer + 1 == symbols['ACTIONMODELS.R128A_0A'] + symbols['FACTIONMODELPRIMITIVE4.HEADER']
    offset = pointer - 0xC000
    assert model[offset:offset+2] == bytes.fromhex('23 14')
    # Для показателя #14 смещение отрицательно. Цель JR должна совпасть с RET после LD SP,nn.
    delta = symbols['ACTIONOBJECTVERTICESCONST.SCALELIMIT'] - model[offset+1]
    pc = symbols['ACTIONPERSPECTIVESTATE.DEPTHSHIFTSKIP'] + 1 + delta
    assert delta == -14 and pc == symbols['ACTION.PROJECTRENDERVERTEXGROUP.RETURNVIASP'] == addresses[-1]
    assert actual[-1] == ('ReturnViaSP', 'RET') and placements[len(actual)-2, 1] == 'ActionVertexGroupState.SavedSP'
    assert action[pc-0x6000-3:pc-0x6000+1] == bytes.fromhex('31 00 00 C9')
    # По рабочему SP младший байт берётся из ClipCode первой точки, старший из Second следующей.
    page = symbols['ACTIONVERTEXGROUPCONST.WORKPAGE']
    stack = page + symbols['FRENDERPROJECTEDPOINT.CLIPCODE']
    assert stack == 0x8E04 and stack + 1 == page + symbols['FRENDERPROJECTEDPOINT'] + symbols['FRENDERPROJECTEDPOINT.SECOND']
    return dict(action_slot=17, pointer_offset=lo+1, object3d_slot=24, header_offset=offset,
                exponent=model[offset+1], signed_displacement=delta, return_pc=pc, working_stack=stack)


def verify_scroll_words(item, data, operations, placements):
    """Связь адресов POP/PUSH исходного CONTROL с изменяемыми словами окна."""
    assert (item['slot'], item['offset'], item['origin'], len(data)) == (23, 0x124A, 0xED28, 668)
    # Для каждой строки первое слово задаёт левый край, второе стоит сразу справа от двенадцати байтов.
    block = bytes.fromhex('31 34 51 E1 D1 C1 F1 D9 C1 D1 31 20 51 D5 C5 D9 F5 C5 D5 E5')
    assert data[:4] == bytes.fromhex('ED 73 C1 EF')
    for index in range(30):
        begin = 4 + len(block) * index
        address = item['origin'] + begin
        assert data[begin:begin+len(block)] == block
        assert operations[address] == 'LD SP, ControlsScrollPatchConst.RawSource'
        assert operations[address+10] == 'LD SP, ControlsScrollPatchConst.RawTargetSP'
    # После копии идут две загрузки слов заполнения, шесть групп очистки и восстановление стека.
    cursor = 4 + len(block) * 30
    assert data[cursor:cursor+6] == bytes.fromhex('11 00 01 21 00 00')
    for scan in range(6):
        offset = cursor + 6 + scan * 9
        top = int.from_bytes(data[offset+1:offset+3], 'little')
        assert data[offset] == 0x31 and top == 0x5100 + scan * 0x100
        assert data[offset+3:offset+9] == (b'\xD5' if scan & 1 else b'\xE5') + b'\xE5' * 5
    assert data[-4:] == bytes.fromhex('31 00 00 C9')
    assert placements[len(operations)-2, 1] == 'ControlsTextDisplayState.SavedScrollSP'
    return dict(slot=23, bank=1, first_pair=[0xED2D, 0xED37], last_pair=[address+1, address+11],
                pair_count=30, patch_bytes=120, stride=len(block), restore_operand=0xEFC1,
                uninitialized_source_y=137, uninitialized_target_y=129, bottom_row_y=[184, 189])


def verify_loader_targets(item, data, operations, source_map, sources, disk):
    """Проверка физического ключа, команды выбора банка и имени приёмника прямого LoadFile."""
    # Один адрес #DB00 обозначает музыку или справку, а #C000 бывает началом кода или данных.
    # Адреса в таблице относятся к перенесённым загрузчикам, файловые смещения отсчитываются внутри слота.
    bindings = {
        "Source/StationBoot/StartStation.asm": (
            (0x4075, 0x407A, 0x4085, 1, 7, "Map.DrawMapScene.Entry"),
            (0x408F, 0x4094, 0x409F, 3, 10, "Music.Initialize.Entry"),
            (0x40AC, 0x40B1, 0x40BC, 7, 8, "Help.IndexTextLines.Entry"),
            (0x40C6, 0x40CB, 0x40D6, 4, 6, "PreviewEdgeMasks.Even0"),
            (0x4107, 0x410C, 0x4117, 6, 5, "Text.RunMarketScript.Entry"),
        ),
        "Source/ActionBoot/InitializeFlight.asm": (
            (0x420C, 0x4216, 0x4221, 6, 25, "ScreenUpdateConst.BankWindow"),
            (0x4232, 0x4245, 0x4250, 3, 21, "Voxel.CreateSmallEffect.Entry"),
        ),
    }
    rows = bindings.get(item["path"])
    if not rows:
        return []
    station = item["slot"] == 4
    keys, = (row for row in source_map if row["slot"] == item["slot"]
             and row["path"].endswith("Boot/Data/FileKeys.asm"))
    result = []
    for page_pc, key_pc, destination_pc, bank, slot, name in rows:
        # Определение номера страницы непосредственно по LD A,n и следующему CALL селектора.
        page = page_pc - item["origin"]
        page_call = bytes.fromhex("CD9F63" if station else "CD1BAB")
        if data[page] != 0x3E or data[page+1] & 7 != bank or data[page+2:page+5] != page_call:
            raise ValueError(f"Команда выбора банка {bank} перед {name} не совпала с оригиналом")
        # LD HL,ключ, копирование девяти байтов через LDIR и выбор записи TR-DOS по имени с типом.
        start = key_pc - item["origin"]
        destination = destination_pc - item["origin"]
        if data[start] != 0x21 or data[start+3:destination] != bytes.fromhex("11DD5C010900EDB0"):
            raise ValueError(f"Подготовка ключа {name} не совпала с оригиналом")
        delta = int.from_bytes(data[start+1:start+3], "little") - keys["origin"]
        if delta % 9 or not 0 <= delta <= keys["length"] - 9:
            raise ValueError(f"Ключ {name} не попадает в таблицу загрузчика")
        file_offset = keys["offset"] + delta
        key = sources[item["slot"]][file_offset:file_offset+9]
        if key != disk[16*slot:16*slot+9]:
            raise ValueError(f"Ключ {name} не совпал с записью {slot} в каталоге TRD")
        # PANEL распаковывается на месте, остальные адреса относятся к началу размеченного файла.
        first, = (row for row in source_map if row["slot"] == slot and row["offset"] == 0)
        target = 0xC000 if slot == 25 else first["origin"]
        setup = bytes.fromhex("0E0E3E03CD133D" if station else "E53E030E0ECD133D")
        expected = bytes([0x21]) + target.to_bytes(2, "little") + setup
        if data[destination:destination+len(expected)] != expected:
            raise ValueError(f"Неверный адрес или режим LoadFile для {name}")
        if operations[destination_pc] != "LD HL, " + name:
            raise ValueError(f"Ожидается имя {name} для слота {slot} в банке {bank}")
        result.append(dict(loader=item["slot"], slot=slot, key=key.decode("ascii"), page_PC=page_pc,
                           bank=bank, destination_PC=destination_pc, address=target, symbol=name))
    return result


def main():
    source_map = read_json("SourceMap.json")
    flow = read_json("ControlFlow.json")
    instructions = {(i["slot"],i["offset"]):i for r in flow for i in r["instructions"]}
    manifest = json.loads((ROOT / "Tools/Disasm/Disk/Manifest.json").read_text(encoding="utf-8"))
    sources = {e["slot"]:(ROOT / (e["path"]+".sectors.bin")).read_bytes() for e in manifest["entries"]}
    original_disk = (ROOT / "Tools/Disasm/Disk/original.trd").read_bytes()
    provenance = verify_source_allocations(manifest, sources, original_disk)
    boot_destinations = []
    scroll_words = None
    vertex_entries = []
    vertex_return = None
    # в банке 4 разделитель может оказаться в байте адреса либо индексного смещения
    price_operands = {
        0x1842:(1,'PreviewVertexGroupState.OffsetTarget'),
        0x18A2:(1,'PreviewPricePatch.InitOffset'),
        0x1A0D:(1,'PreviewPricePatch.SaveOffset'),
        0x1F4C:(1,'PreviewPricePatch.ReadOffset'),
        0x2C34:(1,'PreviewPricePatch.Coeff11High'),
        0x2E52:(2,'PreviewPricePatch.HeadKeyHigh'),
        0x2E84:(2,'PreviewPricePatch.NextKeyHigh'),
    }
    price_sites = set()
    preview_rom_loop = False
    symbols = read_json("Symbols.json")
    symbols.update({"TrDos.Dispatch":0x3D13,"StationState.CurrentPage":0x6306,
                    "StationState.ItemIndex":0x8500,"StationState.DirtyCells":0x8600,
                    "StationState.Items":0xF0FD,"StationState.DrawList":0xF3DE})
    symbols = {key.upper():value for key,value in symbols.items()}
    symbols.update(structure_symbols())
    # Начала подтаблиц нужны до проверки операндов. Ниже сверяем каждый адрес с физической записью.
    from TokenTables import GROUPS as token_groups, WINDOWS as token_windows
    token_records = read_json('TokenBindings.json')
    assert len(token_records) == 102 and symbols['FSCRIPTTOKEN'] == 3
    for index, row in enumerate(token_records):
        name = row['symbol_name'].upper()
        assert row['offset'] == 0x935 + 3*index and name not in symbols
        symbols[name] = 0xC000 + row['offset']
    from ActionArchivedFields import FIELDS as archived_fields, LABELS as archived_labels, verify_archived_fields
    verify_archived_fields(ROOT, sources[17])
    for structure, fields in archived_fields.items():
        assert symbols[structure.upper()] == 9
        assert all(symbols[f'{structure}.{name}'.upper()] == offset for name, offset in fields.items())
    assert all(symbols[name.upper()] == address for name, address in archived_labels.items())
    from StationArchivedJobs import START as jobs_start, END as jobs_end, PATH as jobs_path
    from StationArchivedJobs import layout_symbols as archived_job_symbols, parse as parse_archived_jobs
    assert parse_archived_jobs((ROOT / jobs_path).read_text('utf-8')) == sources[4][jobs_start:jobs_end]
    assert all(symbols[name.upper()] == value for name, value in archived_job_symbols().items())
    # Чтение адресных привязок из исходника, без выделения памяти и ассемблирования.
    for include in ("Includes/Variables/Include.inc", "Includes/Const/Include.inc"):
        current_module = None
        for _, line in structure_source_lines(ROOT / include):
            code = line.split(";", 1)[0].strip()
            module = re.fullmatch(r"module\s+(\w+)", code, re.I)
            binding = re.fullmatch(r"(\w+)\s+equ\s+#([0-9A-Fa-f]+)", code, re.I)
            if module:
                current_module = module[1].upper()
            elif code.lower() == "endmodule":
                current_module = None
            elif current_module and binding:
                symbols[current_module + "." + binding[1].upper()] = int(binding[2], 16)

    # проверка имён, которые ссылаются на один реальный байт структуры при разных состояниях
    roles = record_role_offsets(symbols)
    symbols.update(roles)
    verify_state_transfer(symbols)
    map_math = verify_map_math(symbols, sources)
    station_text = verify_station_text(symbols, sources[4])
    slot_menu = verify_slot_menu_rows(symbols, sources[4], source_map)
    panel_records_checked = verify_panel_records(symbols, sources[4])

    def number(expression):
        expression = expression.strip()
        if expression.lstrip('@').upper() in symbols:
            return symbols[expression.lstrip('@').upper()]
        if expression.startswith("#"):
            return int(expression[1:],16)
        return int(expression)

    def normalize(operation):
        operation = operation.upper()
        # преобразование адресов и полей в числа с сохранением мнемоники
        mnemonic, separator, operands = operation.partition(' ')
        if separator:
            operands = re.sub(r'(?<![\w#.])@?([A-Z_]\w*(?:\.\w+)*)',
                              lambda match: f'#{symbols[match[1]]:X}' if match[1] in symbols else match[0], operands)
            operation = mnemonic + separator + operands
        # Байт адреса, из которого StartStation собирает JP для собственного обработчика IM 2.
        operation = re.sub(r"\b(LOW|HIGH)\(#([0-9A-F]+)\)",
                           lambda m: "#" + format(int(m[2], 16) >> (8 if m[1] == 'HIGH' else 0) & 255, "X"),
                           operation)
        # Вычисление числа соседних записей перед сложением с именованным полем.
        operation = re.sub(r"(?<![#A-Z0-9_])([0-9]+)\s*\*\s*#([0-9A-F]+)",
                           lambda m: "#" + format(int(m[1]) * int(m[2], 16), "X"), operation)
        operation = re.sub(r"#([0-9A-F]+)\s*\+\s*([0-9]+)",
                           lambda m: "#" + format(int(m[1], 16) + int(m[2]), "X"), operation)
        operation = re.sub(r"#([0-9A-F]+)\s*\+\s*#([0-9A-F]+)",
                           lambda m: "#" + format(int(m[1], 16) + int(m[2], 16), "X"), operation)
        # Вычисление именованного адреса перед таблицей без подмены исходной инструкции.
        operation = re.sub(r"#([0-9A-F]+)\s*-\s*([0-9]+)",
                           lambda m: "#" + format((int(m[1], 16) - int(m[2])) & 0xFFFF, "X"), operation)
        operation = re.sub(r"#([0-9A-F]+)\s*-\s*#([0-9A-F]+)",
                           lambda m: "#" + format((int(m[1], 16) - int(m[2], 16)) & 0xFFFF, "X"), operation)
        operation = re.sub(r",\s*-#([0-9A-F]+)$",
                           lambda m: ",#" + format(-int(m[1], 16) & 0xFFFF, "X"), operation)
        operation = re.sub(r",\s*([0-9]+)\s*-\s*#([0-9A-F]+)$",
                           lambda m: ",#" + format((int(m[1]) - int(m[2], 16)) & 0xFFFF, "X"), operation)
        operation = re.sub(r"#([0-9A-F]+)", lambda m: "#" + format(int(m[1], 16), "X"), operation)
        operation = re.sub(r"(?<![#A-Z0-9_])\b[0-9]+\b(?![A-Z0-9_])",
                           lambda m: "#" + format(int(m[0]), "X"), operation)
        return re.sub(r"\s+", "", operation)

    from StationScriptFields import START as SCRIPT_FIELDS_START, END as SCRIPT_FIELDS_END
    from StationScriptFields import ORIGIN as SCRIPT_FIELDS_ORIGIN, PATH as SCRIPT_FIELDS_PATH
    from StationScriptFields import parse as parse_script_fields, render as render_script_fields
    _, script_fields_symbols = render_script_fields(sources[4])
    script_fields = parse_script_fields((ROOT / SCRIPT_FIELDS_PATH).read_text('utf-8'))
    assert script_fields == sources[4][SCRIPT_FIELDS_START:SCRIPT_FIELDS_END]
    assert all(symbols.get(label.upper()) == address for label, address in script_fields_symbols.items())
    assert all(symbols[kind] == 1 for kind in ('FSCRIPTMODEBYTE', 'FSCRIPTGROUPSTART', 'FSCRIPTRECORDSTART'))
    assert (symbols['FSCRIPTRESOURCESELECTION'], symbols['FSCRIPTRESOURCESELECTION.GROUPCOUNT'],
            symbols['FSCRIPTRESOURCESELECTION.RECORDCOUNT']) == (2, 0, 1)
    script_fields_row = next(row for row in source_map if row['path'] == SCRIPT_FIELDS_PATH)
    assert (script_fields_row['slot'], script_fields_row['offset'], script_fields_row['length'],
            script_fields_row['origin'], script_fields_row['kind']) == (
                4, SCRIPT_FIELDS_START, len(script_fields), SCRIPT_FIELDS_ORIGIN, 'typed_data')

    # Проверка физических текстовых потоков станции без подстановки перевода в образ.
    from StationPanelTextResources import RESOURCES as PANEL_TEXTS, path as panel_path, records as panel_records
    for start,end,name,count,separator,consumer in PANEL_TEXTS:
        raw=(ROOT/panel_path(name)).read_bytes()
        assert raw==sources[4][start:end] and len(panel_records(raw,separator))==count
        if name in slot_menu:
            assert slot_menu[name]['bytes'] == end-start and slot_menu[name]['rows'] == count
            continue
        rows=[p for p in source_map if p['path']==panel_path(name)]
        assert len(rows)==1 and rows[0]['kind']=='binary_resource'
        assert (rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(start,end-start,start+0x6000)

    # Проверка подписей интерфейса и общих физических ограничителей LF.
    from StationInterfaceTextResources import RESOURCES as INTERFACE_TEXTS, path as interface_text_path, verify as verify_interface_texts
    verify_interface_texts(sources[4])
    for start,end,name,consumer,lf,cr in INTERFACE_TEXTS:
        assert (ROOT/interface_text_path(name)).read_bytes()==sources[4][start:end]
        rows=[p for p in source_map if p['path']==interface_text_path(name)]
        assert len(rows)==1 and rows[0]['kind']=='binary_resource'
        assert (rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(start,end-start,start+0x6000)

    # Проверка двух физических входных записей коррекции точек и генератора.
    from ActionInputContextData import TABLES as INPUT_CONTEXT_TABLES, parse as parse_input_context
    for table in INPUT_CONTEXT_TABLES:
        raw,labels=parse_input_context((ROOT/table[1]).read_text('utf-8'),table)
        assert raw==sources[17][table[2]:table[3]]
        assert all(symbols.get(k.upper())==v for k,v in labels.items())
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and rows[0]['kind']=='typed_data'
        assert (rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(table[2],table[3]-table[2],table[2]+0x6000)
    for table,alias in zip(INPUT_CONTEXT_TABLES,('ControlsPointMotionState','ControlsParameterTablesState')):
        for field,width,meaning in table[5]:
            assert symbols[(alias+'.'+field).upper()]==symbols[(table[0]+'.Value.'+field).upper()]
    assert symbols['FFLIGHTCONTROLS']==3 and symbols['FPARAMETERSEEDS']==5
    assert symbols['FFLIGHTCONTROLS.YCONTROL']==0 and symbols['FFLIGHTCONTROLS.XCONTROL']==1 and symbols['FFLIGHTCONTROLS.TURNCONTROL']==2
    assert symbols['FPARAMETERSEEDS.SEEDFIRST']==0 and symbols['FPARAMETERSEEDS.SEEDSECOND']==2 and symbols['FPARAMETERSEEDS.STEPCONTROL']==4

    # Проверка физических ячеек пятибайтового результата исходных моделей ACTION.
    from ActionProjectedPointsData import TABLE as PROJECTED_POINTS_TABLE, parse as parse_projected_points
    raw,labels=parse_projected_points((ROOT/PROJECTED_POINTS_TABLE[1]).read_text('utf-8'))
    assert raw==sources[17][0x2E00:0x2EC8]
    assert all(symbols.get(k.upper())==v for k,v in labels.items())
    assert symbols['FRENDERPROJECTEDPOINT']==5 and symbols['FRENDERPROJECTEDPOINT.SECOND']==0
    assert symbols['FRENDERPROJECTEDPOINT.FIRST']==2 and symbols['FRENDERPROJECTEDPOINT.CLIPCODE']==4
    assert symbols['ACTIONVERTEXGROUPCONST.WORKPAGE']==labels['ActionProjectedPoints.Point00']
    rows=[p for p in source_map if p['path']==PROJECTED_POINTS_TABLE[1]]
    assert len(rows)==1 and (rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(0x2E00,200,0x8E00)

    # Проверка физических упакованных концов линии и полных кодов режима.
    from ActionRasterWorkData import TABLES as INPUT_CONTEXT_TABLES, parse as parse_input_context
    for table in INPUT_CONTEXT_TABLES:
        raw,labels=parse_input_context((ROOT/table[1]).read_text('utf-8'),table)
        assert raw==sources[17][table[2]:table[3]]
        assert all(symbols.get(k.upper())==v for k,v in labels.items())
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and rows[0]['kind']=='typed_data'
        assert (rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(table[2],table[3]-table[2],table[2]+0x6000)
    for alias,target in (('FirstPoint','ActionRasterPoints.FirstPoint'),('SecondPoint','ActionRasterPoints.SecondPoint'),
                         ('PixelOpcode','ActionRasterMode.Value.PixelOpcode'),('BranchOpcode','ActionRasterMode.Value.BranchOpcode')):
        assert symbols[('ActionLineRasterState.'+alias).upper()]==symbols[target.upper()]
    assert symbols['FLINERASTERPOINT']==2 and symbols['FLINERASTERMODE']==2
    assert symbols['FLINERASTERPOINT.SECOND']==0 and symbols['FLINERASTERPOINT.FIRST']==1
    assert symbols['FLINERASTERMODE.PIXELOPCODE']==0 and symbols['FLINERASTERMODE.BRANCHOPCODE']==1

    # Проверка двух физических префиксов CF00..CF07.
    from ClipDispatchPrefixData import TABLES as CLIP_PREFIX_TABLES, parse as parse_clip_prefix
    for slot,origin,table in CLIP_PREFIX_TABLES:
        raw,labels=parse_clip_prefix((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]]==bytes.fromhex('D3E488003D7B9500')
        assert all(symbols.get(k.upper())==v for k,v in labels.items())
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],8,0xCF00)
        assert symbols['FCLIPDISPATCHPREFIX']==8
        for i,(field,width,meaning) in enumerate(table[5]):assert symbols[('FClipDispatchPrefix.'+field).upper()]==i
    assert symbols['ACTIONCLIPPOINTWRITERSSTATE.CORNERBLOCK']==symbols['ACTIONCLIPDISPATCHPREFIX.VALUE.CORNERBLOCK']
    assert symbols['ACTIONCLIPCASESSTATE.SEENFLAGS']==symbols['ACTIONCLIPDISPATCHPREFIX.VALUE.SEENFLAGS']

    # Проверка физических таблиц старших адресов, шаблонов и разреженных пар масок.
    from PolygonFillPhysicalData import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических младших байтов адресов с сохранением встроенных рабочих полей.
    from ClipTargetLowPhysicalData import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from ActionQueueParameterPhysicalData import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from ActionPanelPhysicalData import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from ActionLocalContextPhysicalData import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from ActionRenderHeaderPhysicalData import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка исходных графических байтов scene1po, загрузчик и палитра этим не доказываются.
    import Scene1PixelPairs as scene1
    scene1_rows=[r for r in source_map if r['slot']==scene1.SLOT]
    assert [(r['offset'],r['length'],r['kind'],r['path']) for r in scene1_rows]==[
        (0,scene1.LOGICAL_BYTES,'binary_resource',scene1.PATH),
        (scene1.LOGICAL_BYTES,12,'binary_resource',scene1.TAIL_PATH)]
    scene1_data=(ROOT/scene1.PATH).read_bytes()
    assert scene1_data==sources[scene1.SLOT][:scene1.LOGICAL_BYTES]
    assert scene1.pack(scene1.unpack(scene1_data))==scene1_data

    # Проверка реальных заголовков, всех растров и сохранённых промежутков BANK.
    from BankScreenStrips import verify_published as verify_bank_screen_strips
    verify_bank_screen_strips(sources,source_map,symbols)

    # Проверка физических записей, их полей и исходного расположения.
    from ActionOwnedCargoPhysicalData import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from ActionTractorCargoRules import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from ActionHyperReloadFileKey import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка всех 29 строк, исходного CP866, терминаторов и именованных адресов CONTROL.
    import ControlsFlightMessages as flight_text
    flight_rows=flight_text.records(sources[23])
    assert (ROOT/flight_text.PATH).read_bytes()==sources[23][flight_text.START:flight_text.END]
    for row in flight_rows:assert symbols[('ControlsFlightText.'+row['name']).upper()]==row['address']

    # Проверка 4992 физических битов шестистрочных пар знаков CONTROL0.
    import ControlsTextFont as text_font
    text_font_raw=(ROOT/text_font.PATH).read_bytes()
    assert text_font_raw==sources[22][text_font.START:text_font.END]
    assert text_font.pack(text_font.unpack(text_font_raw))==text_font_raw
    assert symbols['CONTROLSTEXTFONT.PIXELS']==0xC600

    # Проверка физических записей, их полей и исходного расположения.
    from ActionClippedLineWorkData import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from ControlsStationRelayFileKeys import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физической роли выделенных суффиксов, чтение игрой не исключается.
    from AllocatedSectorSuffixResources import RANGES as ALLOCATED_SUFFIX_RANGES, TYPED_SUFFIX_PATHS, check_mirrors as check_suffix_mirrors
    from BARDirectoryFragment import parse as parse_bar_directory, validate_layout as validate_bar_directory_layout
    validate_bar_directory_layout(symbols)
    sector_suffix_mirror_bytes = check_suffix_mirrors(sources)
    for slot,start,end,path,declared in ALLOCATED_SUFFIX_RANGES:
        assert slot!=3 and start>=declared
        assert (ROOT/path).read_bytes()==sources[slot][start:end]
        published_path=TYPED_SUFFIX_PATHS.get(slot,path)
        if slot in TYPED_SUFFIX_PATHS:
            raw,labels=parse_bar_directory((ROOT/published_path).read_text('utf-8'))
            assert raw==sources[slot][start:end]
            assert all(symbols.get(k.upper())==v for k,v in labels.items())
        rows=[r for r in source_map if r['path']==published_path]
        kind='typed_data' if slot in TYPED_SUFFIX_PATHS else 'binary_resource'
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['kind'])==(slot,start,end-start,kind)
        assert rows[0]['format']=='ORIGINAL_ALLOCATED_SECTOR_SUFFIX'

    # Проверка физических записей, их полей и исходного расположения.
    from ActionNewsOrdersAndJumpCost import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from FinalSyncAndPreviewRecord import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from InterfaceEventAndSpecialRecord import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from MapDistanceAndRenderState import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from ControlsResetVectorTemplates import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from StationBootResourceTables import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from StationInitialIndexPairs import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from EquipmentPhysicalTables import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from ControlsParameterTemplates import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from PreviewEdgeMaskPages import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from PreviewClipTablePages import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from EquipmentTypeSets import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from PreviewRootSamples import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from ActionContextControlPairs import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from StationTransportTradeTables import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from ActionPolygonScratch import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from StationOrderCompatibleSlots import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from StationPrimaryQuantityTail import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from IntroStackSnapshot import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from VoxelRotationTables import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from CargoLoadScale import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from PreviewObjectEnd import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from MapClipTablePages import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from BankArchiveRouteCopies import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from ActionPolygonExtraMaskPairs import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    import ActionContextMapRecords as context_map
    if any(row['path'] == context_map.PATH for row in source_map):
        context_text, context_labels, _ = context_map.render(sources[17], sources[4])
        assert (ROOT/context_map.PATH).read_text('utf-8') == context_text
        assert all(symbols[name.upper()] == address for name,address in context_labels.items())

    # Проверка физических записей, их полей и исходного расположения.
    from ActionTransferredPlayerFields import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from FinalIrqStackData import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from StationNewsTransfer import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from ActionArchivedPlayerPanel import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    # Проверка физических записей, их полей и исходного расположения.
    from IntroStackSampleBytes import TABLES as POLYGON_PHYSICAL_TABLES, BINDINGS as POLYGON_PHYSICAL_BINDINGS, parse as parse_polygon_physical, validate_sources as validate_polygon_physical
    validate_polygon_physical(sources)
    for slot,origin,table in POLYGON_PHYSICAL_TABLES:
        raw,labels=parse_polygon_physical((ROOT/table[1]).read_text('utf-8'),origin,table)
        assert raw==sources[slot][table[2]:table[3]] and all(symbols.get(k.upper())==v for k,v in labels.items())
        offset=0
        for field,width,meaning in table[5]:
            assert symbols[(table[4]+'.'+field).upper()]==offset
            offset+=width
        assert symbols[table[4].upper()]==offset
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(slot,table[2],table[3]-table[2],origin+table[2])
    for owner,name,address,target in POLYGON_PHYSICAL_BINDINGS:assert symbols[(owner+'.'+name).upper()]==symbols[target.upper()]==address

    code_count = 0
    local_label_count = 0
    literal_addresses = []
    patch_rows = read_json('ModifiedCode.json')
    patch_keys = set()
    for rec in patch_rows:
        patch_keys.add((rec['writer_slot'],rec['writer_offset']))
        pos = rec['target_offset'] - rec['target'] + rec['target_instruction']
        patch_keys.add((rec['target_slot'],pos))
        if rec['size'] == 2:
            patch_keys.add((rec['target_slot'],rec['target_offset']+1))
    patch_source = {}
    module_labels = set()
    preserve_writers = [row for row in patch_rows
                        if row['target_slot'] == 6 and row['target_offset'] == 0x1BC0]
    if len(preserve_writers) != 1:
        raise ValueError('В D3D ожидается один прямой писатель адреса PreserveTarget')
    preserve = preserve_writers[0]
    if (preserve['writer_slot'], preserve['writer_offset'], preserve['writer_bank'],
            preserve['writer'], preserve['target_bank'], preserve['target_instruction'],
            preserve['target'], preserve['size']) != (6, 0x1BB2, 4, 0xDBB2, 4, 0xDBBE, 0xDBC0, 2):
        raise ValueError('Писатель PreserveTarget не совпал с физической командой D3D')
    if sources[6][0x1BB2:0x1BB5] != bytes.fromhex('22 C0 DB') or sources[6][0x1BBE:0x1BC2] != bytes.fromhex('ED 43 00 00'):
        raise ValueError('Изменились исходные команды сохранения стекового слова D3D')
    preserve_checked = False
    coverage = {e["slot"]:bytearray(e["allocated_length"]) for e in manifest["entries"] if not e["deleted"]}
    for item in source_map:
        slot, offset, length = item["slot"], item["offset"], item["length"]
        data = sources[slot][offset:offset+length]
        # Проверка непересекающегося полного покрытия каждой действующей области.
        if any(coverage[slot][offset:offset+length]):
            raise ValueError("Пересечение исходных диапазонов")
        coverage[slot][offset:offset+length] = b"\x01"*length
        if hashlib.sha256(data).hexdigest() != item["sha256"]:
            raise ValueError("Контрольная сумма исходного диапазона не совпала")
        if item["kind"] in ("unclassified", "binary_resource"):
            if (ROOT/item["path"]).read_bytes() != data:
                raise ValueError("Изменились сохраняемые исходные байты " + item["path"])
        elif item["kind"] == "code":
            expected = []
            addresses = []
            sizes = []
            positions = []
            placements = {}
            position = offset
            while position < offset+length:
                instruction = instructions[(slot,position)]
                raw = bytes.fromhex(instruction["hex"])
                if sources[slot][position:position+len(raw)] != raw:
                    raise ValueError("Декодированные байты не совпали с оригиналом")
                addresses.append(instruction['address'])
                positions.append(position)
                sizes.append(len(raw))
                expected.append(normalize(instruction["operation"]))
                position += len(raw)
            actual = []
            scope = None
            modules = []
            local = {}
            code_lines = (ROOT/item["path"]).read_text(encoding="utf-8").splitlines()
            if item["path"] == 'Source/Final/InitializeFinal.asm':
                # Проверяем цепочку NOP по её границам в исходном файле FINALF.
                lines = [line.split(';', 1)[0].strip() for line in code_lines]
                start = lines.index('rept FinalDisplayChainConst.DelayNops')
                stop = lines.index('endr', start)
                count = number('FinalDisplayChainConst.DelayNops')
                assert lines[start-1] == '.DelaySecond' and lines[start+1:stop] == ['NOP']
                assert number('Final.InitializeFinal.Entry.DelaySecond') == 0x60D5 == number('FinalFrameState.FrameDelay')+1
                assert count == 0x6107-0x60D5 and sources[29][0xD5:0x107] == bytes(count)
                assert number('FinalFrameState.InterruptJump') == 0xBFBF
                code_lines[start:stop+1] = code_lines[start+1:stop]*count
            if item["path"] == 'Source/Intro/RunAttributeWriter.asm':
                # В исходном файле каждая из 32 будущих пар команд занимает четыре NOP.
                # Разбираем только эту запись, не исполняя директивы из файлов проекта.
                lines = [line.split(';', 1)[0].strip() for line in code_lines]
                start = lines.index('rept IntroAttrConst.WriterWords')
                stop = lines.index('endr', start)
                count = number('IntroAttrConst.WriterWords')
                assert lines[start+1:stop] == ['NOP']*4
                assert count == number('IntroAttrConst.WriterRows') * number('IntroAttrConst.WordsPerRow') == 32
                assert (number('IntroAttrConst.PopWord'), number('IntroAttrConst.StoreWord')) == (0xE1, 0x22)
                assert addresses[2] == number('IntroAttrState.Writer') == 0x68A9
                assert addresses[2+4*count]+1 == number('IntroAttrState.SavedSP') == 0x692A
                code_lines[start:stop+1] = code_lines[start+1:stop]*count
            for line in code_lines:
                if not line.strip() or line.lstrip().startswith(";"):
                    continue
                operation = line[16:].split(";",1)[0].strip()
                if module := re.fullmatch(r'module\s+(\w+)', operation, re.I):
                    modules.append(module[1])
                    scope = None
                    continue
                if operation.lower() == 'endmodule':
                    modules.pop()
                    scope = None
                    continue
                if entry := re.match(r'^([A-Za-z_]\w*):', line):
                    scope = entry[1]
                    symbol = '.'.join([*modules,scope]).upper()
                    address = addresses[len(actual)] if len(actual) < len(addresses) else addresses[-1]+sizes[-1]
                    if symbol in module_labels or symbols.get(symbol) != address:
                        raise ValueError(f'Метка {symbol} не совпадает с адресом в {item["path"]}')
                    module_labels.add(symbol)
                elif label := re.match(r'^\.([A-Za-z_]\w*)(?=[\s:])', line):
                    key = (scope, label[1])
                    if scope is None or key in local or len(actual) >= len(addresses):
                        raise ValueError(f'Некорректная локальная метка {label[0]} в {item["path"]}')
                    address = addresses[len(actual)]
                    symbol = '.'.join([*modules, *key])
                    if symbols.get(symbol.upper()) != address:
                        raise ValueError(f'Адрес локальной метки {symbol} отличается от реестра')
                    local[key] = address
                    local_label_count += 1
                if not operation:
                    continue
                # У LD (IX+d), n константа n идёт за префиксом, кодом команды и смещением d.
                # Проверки адресов из таблиц станции не занимают байтов в потоке команд.
                if operation.startswith('assert ') and '$' not in operation:
                    relation = re.fullmatch(r'assert ([\w.]+) == ([\w.]+) ([+*]) (#[0-9A-Fa-f]+)', operation)
                    high = re.fullmatch(r'assert HIGH\(([\w.]+)\) == ([\w.]+)', operation)
                    if high:
                        left, right = number(high[1]) >> 8, number(high[2])
                    elif relation:
                        left, base_value, delta = map(number, (relation[1], relation[2], relation[4]))
                        right = base_value + delta if relation[3] == '+' else base_value * delta
                    else:
                        raise ValueError(f'Неизвестный формат проверки: {operation}')
                    if left != right:
                        raise ValueError(f'Расхождение адресов в {item["path"]}: {operation}')
                    continue
                # Начало команды тоже может быть изменяемым байтом.
                current = re.fullmatch(r'assert \$ == ([A-Za-z_]\w*(?:\.\w+)+)(?: \+ (\d+))?', operation)
                if current:
                    index = len(actual)
                    if index >= len(addresses) or number(current[1])+int(current[2] or 0) != addresses[index]:
                        raise ValueError(f'Изменяемый код не совпал с адресом в {item["path"]}')
                    placements[index,0] = current[1]
                    continue
                placement = re.fullmatch(r'assert \$ \+ (1|2|3) == ([A-Za-z_]\w*(?:\.\w+)+)', operation)
                if placement:
                    index, delta, name = len(actual), int(placement[1]), placement[2]
                    if index >= len(addresses) or delta >= sizes[index]:
                        raise ValueError(f'Смещение операнда {name} вне инструкции')
                    if number(name) != addresses[index] + delta:
                        raise ValueError(f'Адрес операнда {name} отличается от оригинала')
                    # Смещение привязано к этой инструкции и к физическому блоку исходного файла.
                    placements[len(actual), delta] = name
                    continue
                index = len(actual)
                if index < len(addresses) and re.search(r'\(\s*#[0-9A-Fa-f]{4}\s*\)', operation):
                    literal_addresses.append(dict(slot=slot, offset=positions[index], address=addresses[index],
                                                  path=item['path'], operation=operation))
                if index < len(addresses) and slot == 6 and positions[index] in price_operands:
                    pos = positions[index]
                    delta, name = price_operands[pos]
                    if placements.get((index, delta)) != name or sources[6][pos+delta] != 13:
                        raise ValueError(f'Утрачена привязка разделителя цены к операнду {name}')
                    price_sites.add(pos)
                if index < len(addresses) and slot == 6 and positions[index] == 0x2D33:
                    assert placements.get((index, 1)) == 'PreviewQueueBuildState.RomLoop'
                    assert sources[6][0x2D33:0x2D35] == bytes.fromhex('C602')
                    assert sources[6][0x102C:0x1100] == bytes(212)
                    assert number('PreviewQueueBuildState.SizeSkip') + 1 + 6 - (0xAF & 127) == addresses[index] + 1
                    preview_rom_loop = True
                if index < len(addresses) and slot == 6 and positions[index] == 0x1BBE:
                    if placements.get((index, 2)) != 'PreviewPerspectiveState.PreserveTarget':
                        raise ValueError('Адрес записи по SP-6 не привязан к операнду PreserveTarget')
                    preserve_checked = True
                actual.append((scope, operation))
            if item["path"] in ("Source/StationBoot/StartStation.asm", "Source/ActionBoot/InitializeFlight.asm"):
                named = dict(zip(addresses, (op for scope, op in actual), strict=True))
                boot_destinations.extend(verify_loader_targets(item, data, named, source_map, sources, original_disk))
            if item["path"] == "Source/Action/ProjectRenderVertexGroup.asm":
                assert slot == 17
                vertex_return = verify_vertex_return(symbols, sources, addresses, actual, placements)
            if item["path"] == "Source/Action/ProjectRenderVertex.asm":
                # Для основного входа CB 35 остаётся одной командой. Отдельно сверяем все три цели JR по байту 35.
                assert slot == 17
                for label, pc in (('DepthShiftSkip', 0xD7AB), ('FirstShiftSkip', 0xD7C6), ('SecondShiftSkip', 0xD9B8)):
                    assert placements[addresses.index(pc), 1] == 'ActionPerspectiveState.' + label
                    assert sources[17][pc-0x6000:pc-0x6000+2] == bytes.fromhex('18 FE')
                for name, branch, exponent in (('DepthDec', 0xD7AB, 0xCD), ('AxisDecNear', 0xD9B8, 0xCB),
                                               ('AxisDecFar', 0xD9B8, 0x8E)):
                    entry = branch + 2 + ((6 - exponent) & 255)
                    index = addresses.index(entry - 1)
                    assert placements[index, 1] == 'ActionPerspectiveState.' + name
                    assert actual[index][1] == 'SLL L' and positions[index] == entry - 1 - 0x6000
                    assert sources[17][positions[index]:positions[index]+2] == bytes.fromhex('CB 35')
                    vertex_entries.append(dict(slot=17, bank=0, name=name, branch=branch, exponent=exponent,
                                               address=entry, offset=positions[index]+1, operation='DEC (HL)'))
            if item["path"] == "Source/Controls/ScrollTextWindow.asm":
                named = dict(zip(addresses, (op for scope, op in actual), strict=True))
                scroll_words = verify_scroll_words(item, data, named, placements)
            if modules:
                raise ValueError(f'Не закрыт модуль в {item["path"]}')
            for i,pos in enumerate(positions):
                if (slot,pos) in patch_keys:
                    anchors = {d:name for (index,d),name in placements.items() if i == index}
                    patch_source[slot,pos] = (item['path'],addresses[i],actual[i][1],instructions[slot,pos],anchors)
            actual = [normalize(re.sub(r'(?<![\w@.])\.([A-Za-z_]\w*)',
                                       lambda match: f'#{local[scope, match[1]]:04X}', operation))
                      for scope, operation in actual]
            if actual != expected:
                raise ValueError("Текст инструкций отличается от исходной разметки " + item["path"])
            code_count += len(actual)
    patch_summary = verify_modified_sources(patch_rows,patch_source,module_labels)
    price_target_checked = price_sites == set(price_operands)
    if not price_target_checked or not preview_rom_loop or len(boot_destinations) != 7:
        raise ValueError("Не проверены семь приёмников LoadFile или операнд внутри D3D")
    if not preserve_checked:
        raise ValueError('Не проверена команда записи по SP-6 в D3D')
    if not all(all(c) for c in coverage.values()):
        raise ValueError("Неполное покрытие действующих областей")

    # Проверка разнесённых физических указателей музыкальных эффектов, код между ними не считается таблицей.
    from MusicEffectTables import TABLES as MUSIC_EFFECT_TABLES, parse as parse_music_effect_table
    music_effect_records = 0
    for table in MUSIC_EFFECT_TABLES:
        module, path, start, entries = table
        matches = [item for item in source_map if item['path'] == path]
        if not matches:
            continue
        assert len(matches) == 1
        item = matches[0]
        raw, labels = parse_music_effect_table((ROOT/path).read_text('utf-8'), table, symbols)
        assert (item['slot'], item['offset'], item['length'], item['origin']) == (10, start-0xDB00, len(entries)*2, start)
        assert raw == sources[10][start-0xDB00:start-0xDB00+len(raw)]
        assert all(symbols.get(k) == v for k, v in labels.items())
        assert symbols['FMUSICEFFECTTARGET'] == 2 and symbols['FMUSICEFFECTTARGET.HANDLER'] == 0
        music_effect_records += len(entries)
    assert music_effect_records in (0, 21)

    # Проверка физических таблиц музыки, размеров полей и каждого исходного байта.
    from MusicPlayerTables import TABLES as MUSIC_PLAYER_TABLES, parse as parse_music_player_table
    music_player_records = {}
    for table in MUSIC_PLAYER_TABLES:
        module, path, start, end, structure, fields, names = table
        matches = [item for item in source_map if item['path'] == path]
        if not matches:
            continue
        assert len(matches) == 1
        item = matches[0]
        raw, labels = parse_music_player_table((ROOT/path).read_text('utf-8'), table)
        assert (item['slot'], item['offset'], item['length'], item['origin']) == (10, start, end-start, 0xDB00+start)
        assert raw == sources[10][start:end]
        assert all(symbols.get(key.upper()) == value for key, value in labels.items())
        field_offset = 0
        for name, width, _ in fields:
            assert symbols[structure.upper()+'.'+name.upper()] == field_offset
            field_offset += width
        assert symbols[structure.upper()] == field_offset
        music_player_records[path] = len(names)
    assert len(music_player_records) in (0, 6)

    # Проверка двух байтов каждого элемента очереди банка 1 и отдельного конечного маркера.
    from ControlsTextQueueFacts import TABLE as TEXT_QUEUE_TABLE, parse as parse_text_queue
    text_queue_records = 0
    queue_entries = [item for item in source_map if item['path'] == TEXT_QUEUE_TABLE[1]]
    if queue_entries:
        assert len(queue_entries) == 1
        item = queue_entries[0]
        raw, labels = parse_text_queue((ROOT/TEXT_QUEUE_TABLE[1]).read_text('utf-8'))
        assert (item['slot'], item['offset'], item['length'], item['origin']) == (23, 0x11A2, 34, 0xEC80)
        assert raw == sources[23][0x11A2:0x11C4]
        assert all(symbols.get(key.upper()) == value for key, value in labels.items())
        assert symbols['FTEXTQUEUEITEM'] == 2 and symbols['FTEXTQUEUEITEM.HIGHKIND'] == 0 and symbols['FTEXTQUEUEITEM.LOWVALUE'] == 1
        assert symbols['FTEXTQUEUEINSERTFRAME'] == 8
        assert [symbols['FTEXTQUEUEINSERTFRAME.'+name] for name in ('SAVEDAF','SAVEDBC','SAVEDHL','CALLERRETURN')] == [0,2,4,6]
        if 'FACTIONTEXTQUEUEFRAME' in symbols:
            assert symbols['FACTIONTEXTQUEUEFRAME'] == 8
            assert [symbols['FACTIONTEXTQUEUEFRAME.'+name] for name in ('SAVEDHL','SAVEDBC','SAVEDAF','CALLERRETURN')] == [0,2,4,6]
        text_queue_records = 17

    # Проверка восьми физических фаз XOR-маркера, всех четырёх полей и исходных 32 байтов.
    from ControlsMarkerFacts import TABLE as MARKER_TABLE, parse as parse_marker
    marker_records = 0
    marker_entries = [item for item in source_map if item['path'] == MARKER_TABLE[1]]
    if marker_entries:
        assert len(marker_entries) == 1
        item = marker_entries[0]
        raw, labels = parse_marker((ROOT / MARKER_TABLE[1]).read_text('utf-8'))
        assert (item['slot'], item['offset'], item['length'], item['origin']) == (23, 0x160F, 32, 0xF0ED)
        assert raw == sources[23][0x160F:0x162F]
        assert all(symbols.get(key.upper()) == value for key, value in labels.items())
        assert symbols['FMARKERPHASEMASKS'] == 4
        assert [symbols['FMARKERPHASEMASKS.' + name] for name in ('VERTICAL', 'CENTRALLEFT', 'CENTRALMIDDLE', 'CENTRALRIGHT')] == [0, 1, 2, 3]
        marker_records = 8

    # Проверка 35 физических записей Y,X и исходных нулевых инициализаторов.
    from ControlsBufferPointsFacts import TABLE as BUFFER_POINTS_TABLE, parse as parse_buffer_points
    buffer_point_records = 0
    buffer_point_entries = [item for item in source_map if item['path'] == BUFFER_POINTS_TABLE[1]]
    if buffer_point_entries:
        assert len(buffer_point_entries) == 1
        item = buffer_point_entries[0]
        raw, labels = parse_buffer_points((ROOT / BUFFER_POINTS_TABLE[1]).read_text('utf-8'))
        assert (item['slot'], item['offset'], item['length'], item['origin']) == (22, 0x500, 70, 0xC500)
        assert raw == sources[22][0x500:0x546]
        assert all(symbols.get(key.upper()) == value for key,value in labels.items())
        assert symbols['FBUFFERPOINT'] == 2 and symbols['FBUFFERPOINT.Y'] == 0 and symbols['FBUFFERPOINT.X'] == 1
        buffer_point_records = 35

    # Проверка 256 физических знаковых отсчётов исходной синусоиды ACTION.
    from ActionSineTable import TABLE as ACTION_SINE_TABLE, parse as parse_action_sine, validate as validate_action_sine
    action_sine_records = 0
    action_sine_entries = [item for item in source_map if item['path'] == ACTION_SINE_TABLE[1]]
    if action_sine_entries:
        assert len(action_sine_entries) == 1
        item = action_sine_entries[0]
        raw, labels = parse_action_sine((ROOT / ACTION_SINE_TABLE[1]).read_text('utf-8'))
        assert (item['slot'], item['offset'], item['length'], item['origin']) == (17, 0x3900, 256, 0x9900)
        assert raw == validate_action_sine(sources[17])
        assert all(symbols.get(key.upper()) == value for key,value in labels.items())
        assert symbols['FFIXEDSINEVALUE'] == 1 and symbols['FFIXEDSINEVALUE.VALUE'] == 0
        action_sine_records = 256

    # Проверка трёх физических записей LowWord и FoldByte, не адресных псевдонимов.
    from ActionFoldedRandomData import TABLES as FOLDED_STATES, parse as parse_folded_state
    folded_random_records = 0
    for table in FOLDED_STATES:
        entries = [item for item in source_map if item['path']==table[1]]
        if not entries:
            continue
        assert len(entries)==1
        item=entries[0]
        assert (item['slot'],item['offset'],item['length'],item['origin'])==(17,table[2],3,table[2]+0x6000)
        raw,bindings=parse_folded_state((ROOT/table[1]).read_text('utf-8'),table)
        assert raw==sources[17][table[2]:table[3]]
        assert all(symbols.get(key.upper())==value for key,value in bindings.items())
        assert symbols['FFOLDEDRANDOMSTATE']==3
        assert symbols['FFOLDEDRANDOMSTATE.LOWWORD']==0 and symbols['FFOLDEDRANDOMSTATE.FOLDBYTE']==2
        folded_random_records+=1

    # Проверка двух физических слов состояния генератора ACTION.
    from ActionWordRandomState import TABLE as WORD_RANDOM, parse as parse_word_random
    word_random_records = 0
    entries = [item for item in source_map if item['path'] == WORD_RANDOM[1]]
    if entries:
        assert len(entries) == 1
        item = entries[0]
        raw, labels = parse_word_random((ROOT/WORD_RANDOM[1]).read_text('utf-8'))
        assert (item['slot'], item['offset'], item['length'], item['origin']) == (17, 0x3B15, 4, 0x9B15)
        assert raw == sources[17][0x3B15:0x3B19]
        assert all(symbols.get(key.upper()) == value for key, value in labels.items())
        assert symbols['FWORDRANDOMSTATE'] == 4
        assert symbols['FWORDRANDOMSTATE.FIRST'] == 0 and symbols['FWORDRANDOMSTATE.SECOND'] == 2
        word_random_records = 1

    # Проверка 256 исходных кодов отношения, без генерации идеальной тригонометрической таблицы.
    from ActionSignedRatioCodesData import TABLE as RATIO_CODES, parse as parse_ratio_codes, validate as validate_ratio_codes
    signed_ratio_code_records = 0
    entries = [item for item in source_map if item['path'] == RATIO_CODES[1]]
    if entries:
        assert len(entries) == 1
        item = entries[0]
        raw, labels = parse_ratio_codes((ROOT / RATIO_CODES[1]).read_text('utf-8'))
        assert (item['slot'],item['offset'],item['length'],item['origin']) == (17,0x3A00,256,0x9A00)
        assert raw == validate_ratio_codes(sources[17])
        assert all(symbols.get(key.upper()) == value for key,value in labels.items())
        assert symbols['FSIGNEDRATIOCODE'] == 1 and symbols['FSIGNEDRATIOCODE.CODE'] == 0
        signed_ratio_code_records = 256

    # Проверка ровно 26 физических адресов классов, без соседних инструкций.
    from ActionObjectStateHandlersData import TABLE as STATE_HANDLERS, parse as parse_state_handlers
    state_handler_records = 0
    entries = [item for item in source_map if item['path'] == STATE_HANDLERS[1]]
    if entries:
        assert len(entries) == 1
        item = entries[0]
        raw, labels = parse_state_handlers((ROOT / STATE_HANDLERS[1]).read_text('utf-8'))
        assert (item['slot'], item['offset'], item['length'], item['origin']) == (17, 0x8F50, 44, 0xEF50)
        assert raw == sources[17][0x8F50:0x8F7C]
        assert all(symbols.get(key.upper()) == value for key, value in labels.items())
        assert symbols['FOBJECTSTATEHANDLER'] == 2 and symbols['FOBJECTSTATEHANDLER.HANDLER'] == 0
        state_handler_records = 22

    from ActionClassHandlersData import TABLE as CLASS_HANDLERS, parse as parse_class_handlers
    class_handler_records = 0
    entries = [item for item in source_map if item['path'] == CLASS_HANDLERS[1]]
    if entries:
        assert len(entries) == 1
        item = entries[0]
        raw, labels = parse_class_handlers((ROOT / CLASS_HANDLERS[1]).read_text('utf-8'))
        assert (item['slot'],item['offset'],item['length'],item['origin']) == (17,0x72D,52,0x64F0)
        assert raw == sources[17][0x72D:0x761]
        assert all(symbols.get(key.upper()) == value for key,value in labels.items())
        assert symbols['FCLASSHANDLER'] == 2 and symbols['FCLASSHANDLER.HANDLER'] == 0
        class_handler_records = 26

    # Проверка трёх физических FComponent24, старших знаковых слов и сохранённых младших байтов.
    from ActionComponentWorkData import TABLE as COMPONENT_WORK, parse as parse_component_work, validate as validate_component_work
    component_work_records = 0
    component_entries = [item for item in source_map if item['path'] == COMPONENT_WORK[1]]
    if component_entries:
        assert len(component_entries) == 1
        item = component_entries[0]
        raw, labels = parse_component_work((ROOT / COMPONENT_WORK[1]).read_text('utf-8'))
        assert (item['slot'], item['offset'], item['length'], item['origin']) == (17, 0x3B1E, 9, 0x9B1E)
        assert raw == validate_component_work(sources[17])
        assert all(symbols.get(key.upper()) == value for key,value in labels.items())
        assert symbols['FCOMPONENT24'] == 3
        assert [symbols['FCOMPONENT24.'+field] for field in ('LOW','MIDDLE','HIGH')] == [0,1,2]
        component_work_records = 3

    # Проверка всех физических байтов и вложенных полей шести исходных широких векторов.
    from ActionWideVectorsData import PATH as WIDE_VECTORS, parse as parse_wide_vectors
    wide_vector_records = 0
    wide_entries = [item for item in source_map if item['path'] == WIDE_VECTORS]
    if wide_entries:
        assert len(wide_entries) == 1
        item = wide_entries[0]
        raw, labels = parse_wide_vectors((ROOT / WIDE_VECTORS).read_text('utf-8'))
        assert (item['slot'], item['offset'], item['length'], item['origin']) == (17, 0x3B27, 72, 0x9B27)
        assert raw == sources[17][0x3B27:0x3B6F]
        assert all(symbols.get(key.upper()) == value for key,value in labels.items())
        assert symbols['FACTIONWIDECOMPONENT'] == 4 and symbols['FACTIONWIDEVECTOR'] == 12
        for component in range(3):
            assert symbols['FACTIONWIDEVECTOR.COMPONENT'+str(component)] == 4*component
            for byte in range(4):
                assert symbols['FACTIONWIDEVECTOR.COMPONENT'+str(component)+'.BYTE'+str(byte)] == 4*component+byte
        wide_vector_records = 6

    # Проверка физического 24-битного рабочего вектора и смещений всех вложенных полей.
    from ActionWorkVectorData import PATH as WORK_VECTOR, MODULE as WORK_MODULE, TRANSFORM_PATH, TRANSFORM_MODULE, parse as parse_work_vector
    signed_work_vector_records = 0
    for path, origin, module in ((WORK_VECTOR, 0x9B78, WORK_MODULE), (TRANSFORM_PATH, 0x9B6F, TRANSFORM_MODULE)):
        work_entries = [item for item in source_map if item['path'] == path]
        if not work_entries:
            continue
        assert len(work_entries) == 1
        item = work_entries[0]
        raw, labels = parse_work_vector((ROOT / path).read_text('utf-8'), origin, module)
        start = origin - 0x6000
        assert (item['slot'], item['offset'], item['length'], item['origin']) == (17, start, 9, origin)
        assert raw == sources[17][start:start+9]
        assert all(symbols.get(key.upper()) == value for key,value in labels.items())
        assert symbols['FACTIONWORKCOMPONENT24'] == 3 and symbols['FACTIONWORKVECTOR24'] == 9
        assert symbols['FACTIONWORKCOMPONENT24.LOWWORD'] == 0 and symbols['FACTIONWORKCOMPONENT24.HIGH'] == 2
        for component in range(3):
            assert symbols['FACTIONWORKVECTOR24.COMPONENT'+str(component)] == 3*component
        signed_work_vector_records += 1

    from ActionVisualEffectData import PATH as EFFECTS_PATH, START as EFFECTS_START, END as EFFECTS_END
    from ActionVisualEffectData import parse as parse_visual_effects
    visual_effect_records = 0
    visual_effect_entries = [item for item in source_map if item['path'] == EFFECTS_PATH]
    if visual_effect_entries:
        assert len(visual_effect_entries) == 1
        item = visual_effect_entries[0]
        assert (item['slot'], item['offset'], item['length'], item['origin']) == (17, EFFECTS_START, EFFECTS_END - EFFECTS_START, 0xA795)
        raw, labels = parse_visual_effects((ROOT / EFFECTS_PATH).read_text('utf-8'))
        assert raw == sources[17][EFFECTS_START:EFFECTS_END]
        assert all(symbols.get(key.upper()) == value for key, value in labels.items())
        assert symbols['FVISUALEFFECT'] == 18
        frame_offsets = {
            'FRAMEPOINTER': 0x08, 'FIRSTFRAME': 0x0A,
            'FRAMECOUNT': 0x0C, 'FRAMERELOAD': 0x0D, 'FRAMESTRIDE': 0x0E,
            'FRAMEWIDTH': 0x10, 'FRAMEHEIGHT': 0x11,
        }
        assert all(symbols[f'FVISUALEFFECT.{field}'] == offset
                   for field, offset in frame_offsets.items())
        visual_effect_records = 8

    # Проверка трёх физических страниц корня, включая особый старший диапазон и исходные исключения.
    from ControlsRootCacheData import TABLE as ROOT_CACHE, parse as parse_root_cache, validate as validate_root_cache
    root_cache_records = 0
    root_cache_entries = [item for item in source_map if item['path'] == ROOT_CACHE[1]]
    if root_cache_entries:
        assert len(root_cache_entries) == 1
        item = root_cache_entries[0]
        raw, labels = parse_root_cache((ROOT / ROOT_CACHE[1]).read_text('utf-8'))
        assert (item['slot'], item['offset'], item['length'], item['origin']) == (22, 0, 768, 0xC000)
        assert raw == validate_root_cache(sources[22])
        assert all(symbols.get(key.upper()) == value for key,value in labels.items())
        assert symbols['FROOTCACHEBYTE'] == 1 and symbols['FROOTCACHEBYTE.VALUE'] == 0
        root_cache_records = 768

    # Проверка обеих физических плоскостей квадратов и всех 512 экземпляров структуры.
    from ControlsSquareTable import TABLE as SQUARE_TABLE, parse as parse_squares, validate as validate_squares
    square_records = 0
    square_entries = [item for item in source_map if item['path'] == SQUARE_TABLE[1]]
    if square_entries:
        assert len(square_entries) == 1
        item = square_entries[0]
        raw, labels = parse_squares((ROOT / SQUARE_TABLE[1]).read_text('utf-8'))
        assert (item['slot'], item['offset'], item['length'], item['origin']) == (22, 0x300, 512, 0xC300)
        assert raw == validate_squares(sources[22])
        assert all(symbols.get(key.upper()) == value for key,value in labels.items())
        assert symbols['FSQUARETABLEBYTE'] == 1 and symbols['FSQUARETABLEBYTE.VALUE'] == 0
        square_records = 512

    # Проверка затравок малых масок и реально записываемых 12 строковых байтов.
    from ControlsSmallMaskTables import TABLES as SMALL_MASK_TABLES, parse as parse_small_masks, validate as validate_small_masks
    small_mask_records = 0
    for table in SMALL_MASK_TABLES:
        matches = [item for item in source_map if item['path'] == table[1]]
        if not matches:
            continue
        validate_small_masks(sources[22])
        assert len(matches) == 1
        item = matches[0]
        raw, labels = parse_small_masks((ROOT / table[1]).read_text('utf-8'), table)
        assert (item['slot'], item['offset'], item['length'], item['origin']) == (22, table[2], table[3]-table[2], 0xC000+table[2])
        assert raw == sources[22][table[2]:table[3]]
        assert all(symbols.get(key.upper()) == value for key,value in labels.items())
        assert symbols[table[4].upper()] == 1 and symbols[(table[4]+'.'+table[5][0][0]).upper()] == 0
        small_mask_records += len(table[6])

    # Проверка физического экземпляра входных полей проекции без типизации неизвестного рабочего хвоста.
    from ControlsBodyProjection import TABLE as BODY_PROJECTION, parse as parse_body_projection
    body_projection_records = 0
    projection_entries = [item for item in source_map if item['path'] == BODY_PROJECTION[1]]
    if projection_entries:
        assert len(projection_entries) == 1
        item = projection_entries[0]
        raw, labels = parse_body_projection((ROOT / BODY_PROJECTION[1]).read_text('utf-8'))
        assert (item['slot'], item['offset'], item['length'], item['origin']) == (22, 0x117D, 4, 0xD17D)
        assert raw == sources[22][0x117D:0x1181]
        assert all(symbols.get(key.upper()) == value for key,value in labels.items())
        assert symbols['FBODYPROJECTION'] == 4
        assert [symbols['FBODYPROJECTION.'+name.upper()] for name,_,_ in BODY_PROJECTION[5]] == [0,1,2,3]
        body_projection_records = 1

    # Проверка каждого поля физической рабочей записи большого контура.
    from ControlsCircleWork import TABLE as CIRCLE_WORK, parse as parse_circle_work
    circle_work_records = 0
    entries = [item for item in source_map if item['path'] == CIRCLE_WORK[1]]
    if entries:
        assert len(entries) == 1
        item = entries[0]
        raw, labels = parse_circle_work((ROOT/CIRCLE_WORK[1]).read_text('utf-8'))
        assert (item['slot'], item['offset'], item['length'], item['origin']) == (22, 0x1181, 12, 0xD181)
        assert raw == sources[22][0x1181:0x118D]
        assert all(symbols.get(key.upper()) == value for key, value in labels.items())
        assert symbols['FCIRCLERASTERWORK'] == 12
        offset = 0
        for name, width, _ in CIRCLE_WORK[5]:
            assert symbols['FCIRCLERASTERWORK.'+name.upper()] == offset
            offset += width
        circle_work_records = 1

    # Проверка пятнадцати физических правил формирования параметров.
    from ControlsParameterCoefficients import TABLE as PARAMETER_RULES, parse as parse_parameter_rules
    parameter_rule_records = 0
    entries = [item for item in source_map if item['path'] == PARAMETER_RULES[1]]
    if entries:
        assert len(entries) == 1
        item = entries[0]
        raw, labels = parse_parameter_rules((ROOT/PARAMETER_RULES[1]).read_text('utf-8'))
        assert (item['slot'], item['offset'], item['length'], item['origin']) == (23, 0x486, 45, 0xDF64)
        assert raw == sources[23][0x486:0x4B3]
        assert all(symbols.get(key.upper()) == value for key, value in labels.items())
        assert symbols['FPARAMETERCOEFFICIENT'] == 3
        assert [symbols['FPARAMETERCOEFFICIENT.'+name.upper()] for name,_,_ in PARAMETER_RULES[5]] == [0,1,2]
        parameter_rule_records = 15

    # Проверка всех физических фаз четырёх трёхстрочных знаков.
    from ControlsThreeRowGlyphs import TABLE as THREE_ROW_RULES, parse as parse_three_row_rules
    three_row_glyph_records = 0
    entries = [item for item in source_map if item['path'] == THREE_ROW_RULES[1]]
    if entries:
        assert len(entries) == 1
        item = entries[0]
        raw, labels = parse_three_row_rules((ROOT/THREE_ROW_RULES[1]).read_text('utf-8'))
        assert (item['slot'], item['offset'], item['length'], item['origin']) == (23, 0x6D3, 192, 0xE1B1)
        assert raw == sources[23][0x6D3:0x793]
        assert all(symbols.get(key.upper()) == value for key, value in labels.items())
        assert symbols['FTHREEROWGLYPHPHASE'] == 6
        assert [symbols['FTHREEROWGLYPHPHASE.'+name.upper()] for name,_,_ in THREE_ROW_RULES[5]] == [0,1,2,3,4,5]
        three_row_glyph_records = 32

    # Проверка четырёх физических записей входов трёх знаков.
    from ActionGlyphIndicatorState import PATH as GLYPH_INPUT_PATH, STRUCTURES as GLYPH_INPUT_STRUCTURES, parse as parse_glyph_inputs
    glyph_input_records = 0
    entries = [item for item in source_map if item['path'] == GLYPH_INPUT_PATH]
    if entries:
        assert len(entries) == 1
        item = entries[0]
        raw, labels = parse_glyph_inputs((ROOT/GLYPH_INPUT_PATH).read_text('utf-8'))
        assert (item['slot'],item['offset'],item['length'],item['origin']) == (17,0x3B81,12,0x9B81)
        assert raw == sources[17][0x3B81:0x3B8D]
        assert all(symbols.get(key.upper()) == value for key,value in labels.items())
        for name,fields in GLYPH_INPUT_STRUCTURES.items():
            assert symbols[name.upper()] == 3
            assert [symbols[name.upper()+'.'+field.upper()] for field,_ in fields] == [0,1,2]
        glyph_input_records = 4

    # Проверка шестнадцати физических адресов для RET, смысл полных хвостов не подменяется этой проверкой.
    from ControlsRasterReturns import TABLE as RASTER_RETURNS, parse as parse_raster_returns
    raster_return_records = 0
    entries = [item for item in source_map if item['path'] == RASTER_RETURNS[1]]
    if entries:
        assert len(entries) == 1
        item = entries[0]
        raw,labels = parse_raster_returns((ROOT/RASTER_RETURNS[1]).read_text('utf-8'))
        assert (item['slot'],item['offset'],item['length'],item['origin']) == (23,0x793,32,0xE271)
        assert raw == sources[23][0x793:0x7B3]
        assert all(symbols.get(key.upper()) == value for key,value in labels.items())
        assert symbols['FRETURNDISPATCHENTRY'] == 2 and symbols['FRETURNDISPATCHENTRY.TARGET'] == 0
        raster_return_records = 16

    # Проверка 672 физических байтов указателей, масок и фаз объектных значков.
    from ControlsObjectGlyphData import TABLES as OBJECT_GLYPH_TABLES, parse as parse_object_glyph_data
    object_glyph_records = 0
    for table in OBJECT_GLYPH_TABLES:
        entries = [item for item in source_map if item['path']==table[1]]
        if entries:
            assert len(entries)==1
            item=entries[0]
            raw,labels=parse_object_glyph_data((ROOT/table[1]).read_text('utf-8'),table)
            assert (item['slot'],item['offset'],item['length'],item['origin'])==(23,table[2],table[3]-table[2],0xDADE+table[2])
            assert raw==sources[23][table[2]:table[3]]
            assert all(symbols.get(key.upper())==value for key,value in labels.items())
            assert symbols[table[4].upper()]==sum(field[1] for field in table[5])
            offset=0
            for name,width,note in table[5]:
                assert symbols[table[4].upper()+'.'+name.upper()]==offset
                offset+=width
            object_glyph_records+=len(table[6])

    # Проверка семи физических масок частичного столбца шкалы.
    from ControlsGaugeMasks import TABLE as GAUGE_MASKS, parse as parse_gauge_masks
    gauge_mask_records=0
    entries=[item for item in source_map if item['path']==GAUGE_MASKS[1]]
    if entries:
        assert len(entries)==1
        item=entries[0]
        raw,labels=parse_gauge_masks((ROOT/GAUGE_MASKS[1]).read_text('utf-8'))
        assert (item['slot'],item['offset'],item['length'],item['origin'])==(23,0xE95,7,0xE973)
        assert raw==sources[23][0xE95:0xE9C]
        assert all(symbols.get(key.upper())==value for key,value in labels.items())
        assert symbols['FGAUGEPARTIALMASK']==1 and symbols['FGAUGEPARTIALMASK.PATTERN']==0
        gauge_mask_records=7

    # Проверка физической пары Preferred/Fallback, игровая семантика здесь не подменяется.
    from ActionPreferredByteState import TABLE as PREFERRED_BYTES, parse as parse_preferred_bytes
    preferred_byte_records=0
    entries=[item for item in source_map if item['path']==PREFERRED_BYTES[1]]
    if entries:
        assert len(entries)==1
        item=entries[0]
        raw,labels=parse_preferred_bytes((ROOT/PREFERRED_BYTES[1]).read_text('utf-8'))
        assert (item['slot'],item['offset'],item['length'],item['origin'])==(17,0x3C10,2,0x9C10)
        assert raw==sources[17][0x3C10:0x3C12]
        assert all(symbols.get(key.upper())==value for key,value in labels.items())
        assert symbols['FPREFERREDBYTEPAIR']==2
        assert symbols['FPREFERREDBYTEPAIR.PREFERRED']==0 and symbols['FPREFERREDBYTEPAIR.FALLBACK']==1
        preferred_byte_records=1

    # Проверка 26 отдельных указателей и 27 пар IN, перекрывающееся слово 704B/704C не эмитируется повторно.
    from ActionKeyScanTables import TABLES as KEY_SCAN_TABLES, parse as parse_key_scan_table, origin as key_scan_origin
    key_scan_records=0
    for table in KEY_SCAN_TABLES:
        entries=[item for item in source_map if item['path']==table[1]]
        if entries:
            assert len(entries)==1
            item=entries[0]
            raw,labels=parse_key_scan_table((ROOT/table[1]).read_text('utf-8'),table)
            assert (item['slot'],item['offset'],item['length'],item['origin'])==(17,table[2],table[3]-table[2],key_scan_origin(table)+table[2])
            assert raw==sources[17][table[2]:table[3]]
            assert all(symbols.get(key.upper())==value for key,value in labels.items())
            assert symbols[table[4].upper()]==2
            offset=0
            for field,width,note in table[5]:
                assert symbols[table[4].upper()+'.'+field.upper()]==offset
                offset+=width
            key_scan_records+=len(table[6])

    # Проверка физической пары двух байтов остатка ракет и обратного порядка полей.
    from ActionMissileStockFacts import TABLE as MISSILE_STOCK, parse as parse_missile_stock
    missile_stock_records=0
    entries=[item for item in source_map if item['path']==MISSILE_STOCK[1]]
    if entries:
        assert len(entries)==1
        item=entries[0]
        raw,labels=parse_missile_stock((ROOT/MISSILE_STOCK[1]).read_text('utf-8'))
        assert (item['slot'],item['offset'],item['length'],item['origin'])==(17,0x3C12,2,0x9C12)
        assert raw==sources[17][0x3C12:0x3C14]
        assert all(symbols.get(key.upper())==value for key,value in labels.items())
        assert symbols['FMISSILESTOCK']==2 and symbols['FMISSILESTOCK.FALLBACK']==0 and symbols['FMISSILESTOCK.PREFERRED']==1
        missile_stock_records=1

    # Проверка трёх физических кодов захвата, исходные значения не заменяются.
    from ActionMissileLaunchFacts import TABLE as MISSILE_TARGETS, parse as parse_missile_targets
    missile_target_records=0
    entries=[item for item in source_map if item['path']==MISSILE_TARGETS[1]]
    if entries:
        assert len(entries)==1
        item=entries[0]
        raw,labels=parse_missile_targets((ROOT/MISSILE_TARGETS[1]).read_text('utf-8'))
        assert (item['slot'],item['offset'],item['length'],item['origin'])==(17,0x3B1B,3,0x9B1B)
        assert raw==sources[17][0x3B1B:0x3B1E]
        assert all(symbols.get(k.upper())==v for k,v in labels.items())
        assert symbols['FMISSILETARGETS']==3
        assert [symbols['FMISSILETARGETS.TARGET'+str(i)] for i in range(3)]==[0,1,2]
        missile_target_records=1

    # Проверка шестнадцати знаковых поправок и исходного физического смещения.
    from ActionTypeDeltaFacts import TABLE as TYPE_DELTAS, parse as parse_type_deltas
    type_delta_records=0
    entries=[i for i in source_map if i['path']==TYPE_DELTAS[1]]
    if entries:
        assert len(entries)==1
        item=entries[0]
        raw,labels=parse_type_deltas((ROOT/TYPE_DELTAS[1]).read_text('utf-8'))
        assert (item['slot'],item['offset'],item['length'],item['origin'])==(17,0x588,16,0x634B)
        assert raw==sources[17][0x588:0x598]
        assert all(symbols.get(k.upper())==v for k,v in labels.items())
        assert symbols['FINDEXEDDELTA']==1 and symbols['FINDEXEDDELTA.DELTA']==0
        type_delta_records=16

    # Проверка всех байтов физических записей и вложенных смещений по реальным STRUCT.
    from ActionObjectRecords import PATH as OBJECT_RECORDS, parse as parse_object_records, SCHEMA as OBJECT_STRUCTS, layout as object_layout
    object_records=0
    entries=[i for i in source_map if i['path']==OBJECT_RECORDS]
    if entries:
        assert len(entries)==1
        item=entries[0]
        raw,labels=parse_object_records((ROOT/OBJECT_RECORDS).read_text('utf-8'))
        assert (item['slot'],item['offset'],item['length'],item['origin'])==(17,0x4100,1664,0xA100)
        assert raw==sources[17][0x4100:0x4780]
        assert all(symbols.get(k.upper())==v for k,v in labels.items())
        for structure in OBJECT_STRUCTS:
            size,fields=object_layout(structure)
            assert symbols[structure.upper()]==size
            assert all(symbols.get((structure+'.'+field).upper())==value for field,value in fields.items())
        object_records=26

    # Проверка пяти исходных потоков, физических строк, терминаторов и каждого поля STRUCT.
    from ActionAyStreams import GROUPS as AY_STREAM_GROUPS, parse as parse_ay_streams, bounds as ay_stream_bounds
    ay_stream_records=0
    for path,streams in AY_STREAM_GROUPS:
        entries=[i for i in source_map if i['path']==path]
        if not entries:continue
        assert len(entries)==1
        start,end=ay_stream_bounds(streams);item=entries[0]
        raw,labels=parse_ay_streams((ROOT/path).read_text('utf-8'),streams)
        assert (item['slot'],item['offset'],item['length'],item['origin'])==(17,start,end-start,start+0x6000)
        assert raw==sources[17][start:end]
        assert all(symbols.get(k.upper())==v for k,v in labels.items())
        assert symbols['FACTIONAYFRAME']==4
        for offset,field in enumerate(('ToneLow','ToneHigh','MixerBits','Volume')):
            assert symbols[('FActionAyFrame.'+field).upper()]==offset
        ay_stream_records+=sum(s[2] for s in streams)

    # Проверка всех исходных байтов нормированных квадратов и каждого физического поля.
    from ActionProjectionClipFacts import TABLE as PROJECTION_SQUARES, parse as parse_projection_squares
    projection_square_values=0
    entries=[i for i in source_map if i['path']==PROJECTION_SQUARES[1]]
    if entries:
        assert len(entries)==1
        item=entries[0]
        raw,labels=parse_projection_squares((ROOT/PROJECTION_SQUARES[1]).read_text('utf-8'))
        assert (item['slot'],item['offset'],item['length'],item['origin'])==(17,0x3800,256,0x9800)
        assert raw==sources[17][0x3800:0x3900]
        assert list(raw)==[min(i,255-i)**2//127 for i in range(256)]
        assert all(symbols.get(k.upper())==v for k,v in labels.items())
        assert symbols['FSYMMETRICSQUAREVALUE']==1 and symbols['FSYMMETRICSQUAREVALUE.VALUE']==0
        projection_square_values=256

    # Проверка всех исходных little-endian указателей OBJECT3D и полей реальных STRUCT.
    from ActionObjectPointersData import TABLE as OBJECT_POINTER_TABLE, parse as parse_object_pointers
    pointer_path=OBJECT_POINTER_TABLE[1]
    pointer_records=[i for i in source_map if i['path']==pointer_path]
    assert len(pointer_records)==1
    pointer_item=pointer_records[0]
    assert (pointer_item['slot'],pointer_item['offset'],pointer_item['length'],pointer_item['origin'])==(17,0x3E00,256,0x9E00)
    pointer_raw,pointer_labels=parse_object_pointers((ROOT/pointer_path).read_text('utf-8'))
    assert pointer_raw==sources[17][0x3E00:0x3F00]
    assert all(symbols.get(k.upper())==v for k,v in pointer_labels.items())
    assert symbols['FOBJECTDATAPOINTER']==2 and symbols['FOBJECTDATAPOINTER.TARGET']==0

    from ActionObjectPointersData import TAIL_TABLE, parse_tail
    tail_path = TAIL_TABLE[1]
    tail_items = [item for item in source_map if item['path'] == tail_path]
    if tail_items:
        assert len(tail_items) == 1
        item = tail_items[0]
        assert (item['slot'], item['offset'], item['length'], item['origin']) == (17, 0x3F00, 28, 0x9F00)
        raw, labels = parse_tail((ROOT / tail_path).read_text('utf-8'), symbols)
        assert raw == sources[17][0x3F00:0x3F1C]
        assert all(symbols[key.upper()] == value for key, value in labels.items())

    # Проверка реальных четырёх FClipProduct, всех полей и физических исходных байтов.
    from ActionClipProductsData import PATH as CLIP_PRODUCTS_PATH, parse as parse_clip_products
    clip_raw,clip_labels=parse_clip_products((ROOT/CLIP_PRODUCTS_PATH).read_text('utf-8'))
    assert clip_raw==sources[17][0x6F2B:0x6F3B]
    assert all(symbols.get(k.upper())==v for k,v in clip_labels.items())
    assert symbols['FCLIPPRODUCT']==4 and symbols['FCLIPPRODUCT.LOWWORD']==0 and symbols['FCLIPPRODUCT.HIGHWORD']==2
    clip_items=[x for x in source_map if x['path']==CLIP_PRODUCTS_PATH]
    assert len(clip_items)==1 and (clip_items[0]['offset'],clip_items[0]['length'],clip_items[0]['origin'])==(0x6F2B,16,0xCF2B)

    # Проверка шестнадцати FLinePixelMask, всех полей и физических исходных байтов.
    from ActionLineMasksData import PATH as LINE_MASKS_PATH, parse as parse_line_masks
    line_mask_raw,line_mask_labels=parse_line_masks((ROOT/LINE_MASKS_PATH).read_text('utf-8'))
    assert line_mask_raw==sources[17][0x8010:0x8020]
    assert all(symbols.get(k.upper())==v for k,v in line_mask_labels.items())
    assert symbols['FLINEPIXELMASK']==1 and symbols['FLINEPIXELMASK.MASK']==0
    line_mask_items=[x for x in source_map if x['path']==LINE_MASKS_PATH]
    assert len(line_mask_items)==1 and (line_mask_items[0]['offset'],line_mask_items[0]['length'],line_mask_items[0]['origin'])==(0x8010,16,0xE010)

    # Проверка кодов корабля и скиммера по всей физической раскладке исходного документа.
    from ActionEquipmentData import TABLES as EQUIPMENT_TABLES, parse as parse_equipment
    for table in EQUIPMENT_TABLES:
        raw,labels=parse_equipment((ROOT/table[1]).read_text('utf-8'),table)
        assert raw==sources[17][table[2]:table[3]]
        assert all(symbols.get(k.upper())==v for k,v in labels.items())
        rows=[p for p in source_map if p['path']==table[1]]
        assert len(rows)==1 and (rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(table[2],table[3]-table[2],table[2]+0x6000)
    assert symbols['FEQUIPMENTCODE']==1 and symbols['FEQUIPMENTCODE.VALUE']==0

    # Проверка девяти физических слов базиса и их двух байтовых полей.
    from ActionRenderBasisData import TABLE as RENDER_BASIS_TABLE, parse as parse_render_basis
    raw,labels=parse_render_basis((ROOT/RENDER_BASIS_TABLE[1]).read_text('utf-8'))
    assert raw==sources[17][0x3B00:0x3B12]
    assert all(symbols.get(k.upper())==v for k,v in labels.items())
    assert symbols['FBASISWORD']==2 and symbols['FBASISWORD.LOW']==0 and symbols['FBASISWORD.HIGH']==1
    rows=[p for p in source_map if p['path']==RENDER_BASIS_TABLE[1]]
    assert len(rows)==1 and (rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(0x3B00,18,0x9B00)

    # Проверка физических десяти исходных пропусков и завершающего кода списка.
    from ActionCandidateListData import TABLE as CANDIDATE_LIST_TABLE, parse as parse_candidate_list
    raw,labels=parse_candidate_list((ROOT/CANDIDATE_LIST_TABLE[1]).read_text('utf-8'))
    assert raw==sources[17][0x401C:0x4027]==bytes([255])*10+bytes([254])
    assert all(symbols.get(k.upper())==v for k,v in labels.items())
    assert symbols['FCANDIDATECODE']==1 and symbols['FCANDIDATECODE.CODE']==0
    rows=[p for p in source_map if p['path']==CANDIDATE_LIST_TABLE[1]]
    assert len(rows)==1 and (rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(0x401C,11,0xA01C)

    # Проверка физических STRUCT двух малых ресурсов связанных состояний.
    from ActionLinkedStateData import TABLES as LINKED_STATE_TABLES, parse as parse_linked_state_data
    for table in LINKED_STATE_TABLES:
        _,path,start,end,_,_,_=table
        raw,labels=parse_linked_state_data((ROOT/path).read_text('utf-8'),table)
        assert raw==sources[17][start:end]
        assert all(symbols.get(k.upper())==v for k,v in labels.items())
        rows=[p for p in source_map if p['path']==path]
        assert len(rows)==1 and (rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(start,end-start,start+0x6000)
    assert symbols['FOVERLAYLINE']==4 and symbols['FMISSILEREPEATDELAY']==1

    # Проверка двух физических точек, их вложенных координат и кода, а не только адресных EQU.
    from ActionClipPointsData import POINTS as CLIP_POINTS, parse as parse_clip_point
    for name,offset,path in CLIP_POINTS:
        point_raw,point_labels=parse_clip_point((ROOT/path).read_text('utf-8'),name,offset)
        assert point_raw==sources[17][offset:offset+5]
        assert all(symbols.get(k.upper())==v for k,v in point_labels.items())
        items=[x for x in source_map if x['path']==path]
        assert len(items)==1 and (items[0]['offset'],items[0]['length'],items[0]['origin'])==(offset,5,offset+0x6000)
    assert symbols['FRENDERPROJECTEDPOINT']==5 and symbols['FRENDERPROJECTEDPOINT.CLIPCODE']==4

    # Проверка отдельно собираемых физических записей побайтовой копии 3DPART, со своими метками слота 19.
    from ThreeDOverlayData import verify_data as verify_three_d_overlay_data
    verify_three_d_overlay_data(ROOT,sources,source_map,symbols)

    # Проверка физических заголовков, групп и примитивов всех потоков OBJECT3D.
    from ActionModelPhysicalData import parse as parse_action_model, verify_bound_mantissa
    models=[item for item in source_map if item['slot']==24 and item['kind']=='typed_data']
    assert len(models)==102 and sum(item['length'] for item in models)==10576
    empty_models = []
    for item in models:
        raw,labels=parse_action_model((ROOT/item['path']).read_text('utf-8'))
        assert raw==sources[24][item['offset']:item['offset']+item['length']]
        assert all(symbols.get(name.upper())==address for name,address in labels.items())
        if not verify_bound_mantissa(raw):
            empty_models.append(item['offset'])
    assert empty_models == [0x18B2]
    assert symbols['FACTIONMODELHEADER']==2 and symbols['FACTIONMODELGROUP']==4
    assert symbols['FACTIONMODELHEADER.BOUNDMANTISSA']==0 and symbols['FACTIONMODELHEADER.SCALEEXPONENT']==1
    assert symbols['FACTIONMODELGROUP.MASK']==0 and symbols['FACTIONMODELGROUP.COMPONENT2']==3

    # Проверка физических строк палитры и двух анимаций VOXAL.
    from VoxelPhysicalData import TABLES as VOXEL_ROWS, parse as parse_voxel_rows
    for module,path,start,end,width,count in VOXEL_ROWS:
        rows=[item for item in source_map if item['path']==path]
        assert len(rows)==1 and rows[0]['slot']==20 and rows[0]['offset']==start
        raw,labels=parse_voxel_rows((ROOT/path).read_text('utf-8'))
        assert len(raw)==width*count and raw==sources[20][start:end]
        assert all(symbols.get(name.upper())==address for name,address in labels.items())
    assert symbols['FEFFECTBYTEROW16']==16 and symbols['FEFFECTBYTEROW32']==32
    assert symbols['FEFFECTBYTEROW16.PAIR15']==15 and symbols['FEFFECTBYTEROW32.PAIR31']==31

    # Проверка всех шести ключей ресурсов перенесённого загрузчика полёта.
    from ActionBootFileKeys import PATH as action_boot_file_keys_path, parse as parse_action_boot_keys, render as render_action_boot_keys
    action_boot_keys_raw=sources[17][0x113:0x149]
    assert parse_action_boot_keys((ROOT/action_boot_file_keys_path).read_text('utf-8'))==action_boot_keys_raw
    _, action_boot_keys_labels=render_action_boot_keys(action_boot_keys_raw)
    assert all(symbols[key.upper()]==value for key,value in action_boot_keys_labels.items())

    # Проверка исходного bitmap вступления, физических строк атрибутов и всего прочитанного упакованного потока.
    from IntroScreenResources import BITMAP as intro_bitmap, ATTRIBUTES as intro_attributes
    from IntroScreenResources import PACKED as intro_packed, TAIL as intro_screen_tail
    from IntroScreenResources import DETACHED_TAIL as intro_detached_tail
    from IntroScreenResources import parse_attributes as parse_intro_attributes, render_attributes as render_intro_attributes
    assert (ROOT/intro_bitmap).read_bytes()==sources[3][0xB31:0x2331]
    assert parse_intro_attributes((ROOT/intro_attributes).read_text('utf-8'))==sources[3][0x2331:0x2631]
    _, intro_screen_labels=render_intro_attributes(sources[3][0x2331:0x2631])
    assert all(symbols[key.upper()]==value for key,value in intro_screen_labels.items())
    assert (ROOT/intro_packed).read_bytes()==sources[3][0x26CB:0x2C6B]
    if any(row['path'] == intro_screen_tail for row in source_map):
        assert (ROOT/intro_screen_tail).read_bytes() == sources[3][0x2C6B:0x2D00]
    else:
        tail = [row for row in source_map if row['slot'] == 3 and 0x2C6B <= row['offset'] < 0x2D00]
        assert [(row['offset'], row['length'], row['kind']) for row in tail] == [
            (0x2C6B, 41, 'binary_resource'), (0x2C94, 3, 'code'), (0x2C97, 54, 'code'),
            (0x2CCD, 11, 'code'), (0x2CD8, 12, 'code'),
            (0x2CE4, 8, 'code'), (0x2CEC, 19, 'code'), (0x2CFF, 1, 'binary_resource'),
        ]
        assert tail[0]['path']==intro_detached_tail
        assert tail[0]['format']=='UNUSED_DETACHED_INTRO_SCREEN_TAIL'
        assert tail[0]['usage_status']=='unused_in_current_version'
        assert (ROOT/intro_detached_tail).read_bytes()==sources[3][0x2C6B:0x2C94]
        assert (ROOT/tail[-1]['path']).read_bytes() == sources[3][0x2CFF:0x2D00] == b'\x28'

    # Проверка двух физических экранов выбора, без предположения об их загрузке.
    from PublishChooseScreens import parse_attributes as parse_choose_attributes
    for slot,name in ((31,'choose1'),(32,'choose2')):
        prefix=f'Source/Resources/{slot}_{name}/'
        assert (ROOT/(prefix+'Bitmap.bin')).read_bytes()==sources[slot][:6144]
        assert parse_choose_attributes((ROOT/(prefix+'Attributes.asm')).read_text('utf-8'))==sources[slot][6144:6912]
    assert symbols['FCHOOSESCREENATTRIBUTES']==32

    # Проверка отдельной дисковой копии начального блока полётного состояния.
    mirror=(ROOT/'Source/Resources/18_DATAS/ActionInitialBlock.bin').read_bytes()
    assert mirror==sources[18][:0x1C2D]==sources[17][0x2C00:0x482D]
    assert (ROOT/'Source/Resources/18_DATAS/SectorTail.bin').read_bytes()==sources[18][0x1C2D:]

    # Проверка каждого физического поля SAVE по общим структурам станции.
    from SavedStateLayout import SLOTS as SAVE_SLOTS, structures as save_structures, parse as parse_save
    save_types = save_structures()
    for slot, name in SAVE_SLOTS:
        for item in source_map:
            if item['slot'] != slot or item['kind'] != 'typed_data':
                continue
            text = (ROOT / item['path']).read_text('utf-8')
            raw, labels = parse_save(text, save_types)
            assert raw == sources[slot][item['offset']:item['offset'] + item['length']]
            module = re.search(r'module\s+(\w+)', text)[1]
            for label, relative in labels.items():
                assert symbols[(module + '.' + label).upper()] == item['offset'] + relative

    # Проверка связанного набора BAR и BD, геометрии каждого кадра и сохранения неизвестных хвостов.
    from FighterAssetData import parse as parse_fighter, decode as decode_fighter
    bar = sources[39][:3076]
    banks = [sources[40 + bank][:length] for bank, length in enumerate((16268,16152,16248,12048))]
    _, _, sprites, _ = decode_fighter(bar, banks)
    text = (ROOT/'Source/Resources/39_BAR/PoseSequences.asm').read_text('utf-8')
    actual, labels = parse_fighter(text)
    assert actual == bar
    for label, offset in labels.items():
        assert symbols[('FighterPoseData.' + label).upper()] == offset
    assert symbols['FFIGHTERPOSEPOINTER'] == 2 and symbols['FFIGHTERPOSEHEADER'] == 4
    assert symbols['FFIGHTERPOSESTEP'] == 14
    for field, offset in (('BANKINDEX',9),('SPRITEADDRESS',10),('WIDTHBYTES',12),('HEIGHT',13)):
        assert symbols['FFIGHTERPOSESTEP.' + field] == offset
    for bank, offset, width, height in sprites:
        path = f'Source/Resources/{40+bank}_BD{bank}/Sprite{offset:04X}.bin'
        assert (ROOT/path).read_bytes() == banks[bank][offset:offset + 2*width*height]

    # Проверка трёх исходных диагностических строк и управляющих CR/LF.
    from DiagnosticMessages import PATH as diagnostic_path, DATA as diagnostic_data, LABELS as diagnostic_labels, parse as parse_diagnostic
    raw, labels = parse_diagnostic((ROOT/diagnostic_path).read_text('utf-8'))
    assert raw == diagnostic_data == sources[17][0x4CD6:0x4CEA]
    assert labels == diagnostic_labels
    assert all(symbols[('ActionDiagnosticMessages.'+label).upper()]==address for label,address in labels.items())

    # Проверка 728 байтов физического состояния игрока и его дисковых копий.
    from PlayerSavedFields import verify_all as verify_player_saved_fields, TABLES as PLAYER_SAVED_TABLES
    assert verify_player_saved_fields() == 728
    for slot,name in ((4,'STATIONF'),*SAVE_SLOTS):
        for _,module,_,_ in PLAYER_SAVED_TABLES:
            path=('Source/Station/Data/' if slot==4 else f'Source/Resources/{slot}_{name}/')+module+'.asm'
            item=next(item for item in source_map if item['path']==path)
            raw,labels=parse_save((ROOT/path).read_text('utf-8'),save_types)
            prefix=module if slot==4 else name.title()+module
            base=item['origin'] if item['origin'] is not None else item['offset']
            assert all(symbols[(prefix+'.'+label).upper()]==base+offset for label,offset in labels.items())

    # Проверка всех физических шаблонов, ограничителей и пар параметров создания.
    from SpawnPhysicalRows import TABLES as SPAWN_TABLES, TYPES as SPAWN_TYPES, parse as parse_spawn
    for start,end,module,path in SPAWN_TABLES:
        raw,labels=parse_spawn((ROOT/path).read_text('utf-8'))
        offset=start-0x6000+0x23D
        assert raw==sources[17][offset:offset+end-start]
        assert all(symbols[(module+'.'+label).upper()]==start+relative for label,relative in labels.items())
        rows = [row for row in source_map if row['path'] == path]
        assert len(rows) == 1
        assert (rows[0]['slot'], rows[0]['offset'], rows[0]['length'], rows[0]['origin'], rows[0]['kind']) == (
            17, offset, end - start, start, 'typed_data')
    for kind,fields in SPAWN_TYPES.items():
        offset=0
        for field,size in fields:
            assert symbols[(kind+'.'+field).upper()]==offset
            offset+=size
        assert symbols[kind.upper()]==offset

    # Проверка синусоиды D3D и двух восьмифазных форм прицельного значка.
    from OverlayPreviewTables import TABLES as OVERLAY_PREVIEW_TABLES, parse as parse_overlay_preview, verify_originals as verify_overlay_preview
    verify_overlay_preview()
    for slot,offset,origin,size,module,path,kind in OVERLAY_PREVIEW_TABLES:
        raw,labels=parse_overlay_preview((ROOT/path).read_text('utf-8'))
        assert raw==sources[slot][offset:offset+size]
        assert all(symbols[(module+'.'+label).upper()]==origin+position for label,position in labels.items())
    assert symbols['FOVERLAYGLYPHPHASE']==16

    # Проверка исходного BASIC и адреса, указанного обеими формами числа USR.
    from BasicProgramData import PARTS as BASIC_PROGRAM_PARTS, parse as parse_basic_program, original_program
    original_program()
    for start,end,origin,name,_ in BASIC_PROGRAM_PARTS:
        text=(ROOT/f'Source/Basic/Data/{name}.asm').read_text('utf-8')
        raw,labels=parse_basic_program(text,origin)
        assert raw==sources[3][start:end]
        module=re.search(r'module (\w+)',text)[1]
        assert all(symbols[(module+'.'+label).upper()]==address for label,address in labels.items())
    assert symbols['FBASICLINEHEADER']==4 and symbols['FBASICSMALLINTEGER']==5

    # Проверка отдельного числового представления в первом секторе за логическим BASIC.
    from BasicProgramData import (
        DETACHED_LINE_START, DETACHED_LINE_END, DETACHED_LINE_PATH, detached_line_suffix,
        DETACHED_NUMBER_START, DETACHED_NUMBER_END, DETACHED_NUMBER_PATH, detached_sector_number,
    )
    for start, end, path, decode in (
        (DETACHED_LINE_START, DETACHED_LINE_END, DETACHED_LINE_PATH, detached_line_suffix),
        (DETACHED_NUMBER_START, DETACHED_NUMBER_END, DETACHED_NUMBER_PATH, detached_sector_number),
    ):
        detached = [item for item in source_map if item['path'] == path]
        assert len(detached) == 1 and detached[0]['kind'] == 'typed_data' and detached[0]['origin'] is None
        assert (detached[0]['slot'], detached[0]['offset'], detached[0]['length']) == (3, start, end - start)
        text = (ROOT / path).read_text('utf-8')
        raw, labels = parse_basic_program(text, start)
        assert raw == decode(sources[3])
        module = re.search(r'module (\w+)', text)[1].upper()
        assert all(symbols[module + '.' + label.upper()] == address for label, address in labels.items())

    # Проверка физических параметров вступления и каждой исходной записи, включая два состояния фаз.
    from IntroPhysicalParameters import BLOCKS as intro_parameter_blocks, TYPES as intro_parameter_types
    from IntroPhysicalParameters import parse as parse_intro_parameters, render as render_intro_parameters, source_path
    for block in intro_parameter_blocks:
        offset, length, _, filename = block
        raw = sources[3][offset:offset+length]
        assert parse_intro_parameters(block, (ROOT/source_path(filename)).read_text('utf-8')) == raw
        _, labels = render_intro_parameters(block, raw)
        assert all(symbols[key.upper()] == value for key, value in labels.items())
    for name, field, _ in intro_parameter_types:
        assert symbols[name.upper()] == 1 and symbols[(name+'.'+field).upper()] == 0

    # Проверка исходных отсчётов, нулевая вторая половина не заменяется результатом исполнения.
    from IntroCoordinateSeed import PATH as intro_coordinate_path, parse as parse_intro_coordinate_seed
    assert parse_intro_coordinate_seed((ROOT/intro_coordinate_path).read_text('utf-8'))==sources[3][256:512]
    assert symbols['FINTROCOORDINATESAMPLE']==1
    assert all(symbols[f'INTROCOORDINATESEED.INDEX{index:02X}']==0x6400+index for index in range(256))

    # Проверка реального служебного маркера автозапуска сразу после логического BASIC.
    autostart=(ROOT/'Source/Basic/Data/Autostart.asm').read_text('utf-8')
    values=re.search(r'Entry:\s+FTrDosBasicAutostart\s*\{([^}]+)\}', '\n'.join(line.partition(';')[0] for line in autostart.splitlines()))[1]
    fields=[int(value.strip()[1:],16) for value in values.split(',')]
    assert fields==[0x80,0xAA,20] and sources[3][119:123]==bytes((fields[0],fields[1],fields[2]&255,fields[2]>>8))
    assert symbols['FTRDOSBASICAUTOSTART']==4 and symbols['FTRDOSBASICAUTOSTART.LINENUMBER']==2
    assert symbols['BASICPROGRAMAUTOSTART.ENTRY']==119

    # Проверка трёх физических фаз и вложенных полей создаваемого узла очереди.
    from ActionRenderPhasesData import PATH as RENDER_PHASES_PATH, parse as parse_render_phases
    phase_records=[i for i in source_map if i['path']==RENDER_PHASES_PATH]
    assert len(phase_records)==1
    phase_item=phase_records[0]
    assert (phase_item['slot'],phase_item['offset'],phase_item['length'],phase_item['origin'])==(17,0x3B12,3,0x9B12)
    phase_raw,phase_labels=parse_render_phases((ROOT/RENDER_PHASES_PATH).read_text('utf-8'))
    assert phase_raw==sources[17][0x3B12:0x3B15]
    assert all(symbols.get(k.upper())==v for k,v in phase_labels.items())
    assert symbols['FRENDERPHASES']==3 and symbols['FACTIONRENDERNODE']==14
    for index in range(3):
        assert symbols['FRENDERPHASES.PHASE'+str(index)]==index
        assert symbols['FACTIONRENDERNODE.PHASES.PHASE'+str(index)]==5+index

    # Проверка двух исходных байтов сопровождающей точки и физических полей X/Y.
    from ActionAimPointData import PATH as AIM_POINT_PATH, parse as parse_aim_point
    aim_records=[i for i in source_map if i['path']==AIM_POINT_PATH]
    assert len(aim_records)==1
    aim_item=aim_records[0]
    assert (aim_item['slot'],aim_item['offset'],aim_item['length'],aim_item['origin'])==(17,0x3B19,2,0x9B19)
    aim_raw,aim_labels=parse_aim_point((ROOT/AIM_POINT_PATH).read_text('utf-8'))
    assert aim_raw==sources[17][0x3B19:0x3B1B]
    assert all(symbols.get(k.upper())==v for k,v in aim_labels.items())
    assert (symbols['FACTIONAIMPOINT'],symbols['FACTIONAIMPOINT.X'],symbols['FACTIONAIMPOINT.Y'])==(2,0,1)

    # Проверка физических записей композиции и точной грамматики фактических DB-команд.
    from MusicCompositionSource import descriptions as composition_descriptions, parse as parse_composition, STRUCTURES as COMPOSITION_STRUCTURES
    composition = sources[10][0xC00:0x1C29]
    music_composition_parts = 0
    for item_description in composition_descriptions(composition):
        path = item_description['path']
        matches = [item for item in source_map if item['path'] == path]
        if not matches:
            continue
        assert len(matches) == 1
        item = matches[0]
        start, length = item_description['offset'], item_description['length']
        raw, labels = parse_composition((ROOT/path).read_text('utf-8'), composition, item_description)
        assert (item['slot'], item['offset'], item['length'], item['origin']) == (10, 0xC00+start, length, 0xE700+start)
        assert raw == composition[start:start+length]
        assert all(symbols.get(key.upper()) == value for key, value in labels.items())
        music_composition_parts += 1
    assert music_composition_parts in (0, 72)
    if music_composition_parts:
        for structure, fields in COMPOSITION_STRUCTURES.items():
            offset = 0
            for name, width, directive, note in fields:
                assert symbols[structure.upper()+'.'+name.upper()] == offset
                offset += width
            assert symbols[structure.upper()] == offset

    # Проверка фактически записанного CP866-сценария по DB и адресам его именованных входов.
    market_script_bytes = 0
    market_script_labels = 0
    script_entries = [item for item in source_map if item["path"] == MARKET_SCRIPT_PATH]
    if script_entries:
        if len(script_entries) != 1:
            raise ValueError("Сценарий зарегистрирован неоднозначно")
        item = script_entries[0]
        raw, labels = parse_market_script((ROOT / MARKET_SCRIPT_PATH).read_text(encoding="utf-8"))
        end = sources[5].index(0, MARKET_SCRIPT_START) + 1
        if (item["slot"], item["offset"], item["length"], item["origin"]) != (5, MARKET_SCRIPT_START, end - MARKET_SCRIPT_START, 0xC000 + MARKET_SCRIPT_START):
            raise ValueError("Неверная физическая граница сценария")
        if raw != sources[5][MARKET_SCRIPT_START:end]:
            raise ValueError("Изменились исходные байты сценария LANG")
        if any(symbols.get(key.upper()) != value for key, value in labels.items()):
            raise ValueError("Адреса меток сценария отличаются от реестра")
        market_script_bytes = len(raw)
        market_script_labels = len(labels)

    # Проверка фактических DB двух описательных CP866-потоков и физических адресов всех записей.
    from PreviewDescriptionTables import TABLES as PREVIEW_TEXT_TABLES, parse as parse_preview_text
    preview_description_bytes = 0
    preview_description_labels = 0
    for _, path, start, end, _ in PREVIEW_TEXT_TABLES:
        entries = [item for item in source_map if item['path'] == path]
        if not entries:
            continue
        if len(entries) != 1:
            raise ValueError('Неоднозначная регистрация описаний D3D')
        item = entries[0]
        raw, labels = parse_preview_text((ROOT/path).read_text(encoding='utf-8'), 0xC000+start)
        if (item['slot'], item['offset'], item['length'], item['origin']) != (6, start, end-start, 0xC000+start):
            raise ValueError('Изменилось физическое размещение описаний D3D')
        if raw != sources[6][start:end] or any(symbols.get(key.upper()) != value for key,value in labels.items()):
            raise ValueError('Изменились байты либо метки описаний D3D')
        preview_description_bytes += len(raw)
        preview_description_labels += len(labels)

    # Проверка фактических байтов CP866 цен и их управляющих разделителей.
    from PreviewPriceTable import PATH as PREVIEW_PRICE_PATH, START as PREVIEW_PRICE_START, END as PREVIEW_PRICE_END, parse as parse_preview_prices
    from PreviewPriceTable import CONTROL as PRICE_CONTROL, verify_trade_prices
    preview_price_bytes = 0
    preview_price_labels = 0
    price_entries = [item for item in source_map if item['path'] == PREVIEW_PRICE_PATH]
    if price_entries:
        if len(price_entries) != 1:
            raise ValueError('Неоднозначная регистрация цен D3D')
        item = price_entries[0]
        raw, labels = parse_preview_prices((ROOT/PREVIEW_PRICE_PATH).read_text(encoding='utf-8'), 0xC000+PREVIEW_PRICE_START)
        if (item['slot'], item['offset'], item['length'], item['origin']) != (6, PREVIEW_PRICE_START, PREVIEW_PRICE_END-PREVIEW_PRICE_START, 0xC000+PREVIEW_PRICE_START):
            raise ValueError('Изменилось размещение цен D3D')
        if raw != sources[6][PREVIEW_PRICE_START:PREVIEW_PRICE_END] or any(symbols.get(key.upper()) != value for key,value in labels.items()):
            raise ValueError('Изменились исходные байты либо метки цен D3D')
        assert all(symbols[key.upper()] == value for key,value in PRICE_CONTROL.items())
        assert len(verify_trade_prices(raw, labels, sources[4])) == 11
        preview_price_bytes = len(raw)
        preview_price_labels = len(labels)

    # Проверка шестнадцати физических пар начальных моделей рынка по полям структуры.
    from ModelAvailabilityTable import PATH as MODEL_AVAILABILITY_PATH, START as MODEL_AVAILABILITY_START, END as MODEL_AVAILABILITY_END, FIELDS as MODEL_AVAILABILITY_FIELDS
    model_availability_records = 0
    availability_entries = [item for item in source_map if item['path'] == MODEL_AVAILABILITY_PATH]
    if availability_entries:
        if len(availability_entries) != 1:
            raise ValueError('Неоднозначная регистрация доступности моделей')
        item = availability_entries[0]
        if (item['slot'], item['offset'], item['length'], item['origin']) != (4, MODEL_AVAILABILITY_START, 32, 0x94BC):
            raise ValueError('Изменились границы доступности моделей')
        text = '\n'.join(line.split(';',1)[0] for line in (ROOT/MODEL_AVAILABILITY_PATH).read_text(encoding='utf-8').splitlines())
        records_available = re.findall(r'(Level[0-9]{2}):\s+FModelAvailability\s*\{([^}]+)\}', text)
        if len(records_available) != 16 or symbols['FMODELAVAILABILITY'] != 2:
            raise ValueError('Изменился размер структуры либо число уровней')
        raw = bytearray()
        for i,(label,arguments) in enumerate(records_available):
            if label != 'Level'+str(i+1).zfill(2):
                raise ValueError('Неверный порядок уровней доступности')
            values = [number(value) for value in arguments.split(',')]
            if len(values) != 2:
                raise ValueError('Изменилось число полей доступности')
            address = 0x94BC+2*i
            if symbols['MODELAVAILABILITY.'+label.upper()] != address:
                raise ValueError('Изменилась база физической записи доступности')
            for offset,field in enumerate(MODEL_AVAILABILITY_FIELDS):
                if symbols['FMODELAVAILABILITY.'+field.upper()] != offset or symbols['MODELAVAILABILITY.'+label.upper()+'.'+field.upper()] != address+offset:
                    raise ValueError('Изменилось смещение поля доступности')
            raw.extend(values)
        if raw != sources[4][MODEL_AVAILABILITY_START:MODEL_AVAILABILITY_END]:
            raise ValueError('Изменились исходные пары доступности моделей')
        model_availability_records = len(records_available)

    # Проверка физических исходных параметров, матрицы и пар указателей моделей по реальным полям.
    from PreviewSceneTables import TABLES as PREVIEW_SCENE_TABLES, parse as parse_preview_scene, MODEL_HEADERS
    assert len(MODEL_HEADERS) == 10
    assert all(symbols[name.upper()] == value for name,value in MODEL_HEADERS.items())
    from PreviewDrawStateTable import TABLE as PREVIEW_DRAW_STATE_TABLE
    from PreviewEdgeData import TABLES as PREVIEW_EDGE_TABLES
    from PreviewPolygonData import TABLES as PREVIEWPOLYGONDATA_TABLES
    from PreviewContourData import TABLES as PREVIEW_CONTOUR_TABLES
    from PreviewFaceGateData import TABLES as PREVIEWFACEGATEDATA_TABLES
    from PreviewClipWorkData import TABLES as PREVIEWCLIPWORKDATA_TABLES
    from PreviewClipProductData import TABLES as PREVIEWCLIPPRODUCTDATA_TABLES
    from PreviewLineWorkData import TABLES as PREVIEWLINEWORKDATA_TABLES
    from PreviewQueueRenderData import TABLES as PREVIEWQUEUERENDERDATA_TABLES
    from PreviewFrameData import TABLES as PREVIEWFRAMEDATA_TABLES
    preview_scene_records = {}
    for module,path,start,end,structure,fields,names in (*PREVIEW_SCENE_TABLES, PREVIEW_DRAW_STATE_TABLE, *PREVIEW_EDGE_TABLES, *PREVIEWPOLYGONDATA_TABLES, *PREVIEW_CONTOUR_TABLES, *PREVIEWFACEGATEDATA_TABLES, *PREVIEWCLIPWORKDATA_TABLES, *PREVIEWCLIPPRODUCTDATA_TABLES, *PREVIEWLINEWORKDATA_TABLES, *PREVIEWQUEUERENDERDATA_TABLES, *PREVIEWFRAMEDATA_TABLES):
        entries = [item for item in source_map if item['path'] == path]
        if not entries:
            continue
        if len(entries) != 1:
            raise ValueError('Неоднозначная регистрация '+module)
        item = entries[0]
        if (item['slot'],item['offset'],item['length'],item['origin']) != (6,start,end-start,0xC000+start):
            raise ValueError('Изменилось физическое размещение '+module)
        raw,labels = parse_preview_scene((ROOT/path).read_text(encoding='utf-8'), (module,path,start,end,structure,fields,names))
        if raw != sources[6][start:end] or any(symbols.get(key.upper()) != value for key,value in labels.items()):
            raise ValueError('Изменились исходные байты либо адреса '+module)
        offset = 0
        for field,width,_ in fields:
            if symbols.get(structure.upper()+'.'+field.upper()) != offset:
                raise ValueError('Изменилось поле '+structure)
            offset += width
        if symbols.get(structure.upper()) != offset:
            raise ValueError('Изменился размер '+structure)
        preview_scene_records[module] = len(names)

    # Проверка физической таблицы HELP с отдельным адресом загрузки банка 7.
    from HelpLineIndexFacts import TABLE as HELP_LINE_TABLE
    module,path,start,end,structure,fields,names = HELP_LINE_TABLE
    entries = [item for item in source_map if item['path'] == path]
    if len(entries) != 1 or (entries[0]['slot'],entries[0]['offset'],entries[0]['length'],entries[0]['origin']) != (8,start,end-start,0xDB00+start):
        raise ValueError('Изменилось размещение таблицы HELP')
    raw,labels = parse_preview_scene((ROOT/path).read_text('utf-8'), HELP_LINE_TABLE, 0xDB00)
    if raw != sources[8][start:end] or any(symbols.get(key.upper()) != value for key,value in labels.items()):
        raise ValueError('Изменились указатели либо поля HELP')
    if symbols.get('FHELPLINEPOINTER') != 2 or symbols.get('FHELPLINEPOINTER.TEXTADDRESS') != 0:
        raise ValueError('Изменилась структура указателя HELP')

    # Проверка трёх физических четырёхбайтовых обозначений клавиш в фиксированном банке 2.
    from KeyLabelFacts import TABLE as KEY_LABEL_TABLE
    module,path,start,end,structure,fields,names = KEY_LABEL_TABLE
    entries = [item for item in source_map if item['path'] == path]
    if len(entries) != 1 or (entries[0]['slot'],entries[0]['offset'],entries[0]['length'],entries[0]['origin']) != (4,start,end-start,0x6000+start):
        raise ValueError('Изменилось размещение клавишных обозначений')
    raw,labels = parse_preview_scene((ROOT/path).read_text('utf-8'), KEY_LABEL_TABLE, 0x6000)
    if raw != sources[4][start:end] or any(symbols.get(key.upper()) != value for key,value in labels.items()):
        raise ValueError('Изменились клавишные обозначения либо их поля')
    if symbols.get(structure.upper()) != 4 or any(symbols.get(structure.upper()+'.'+field.upper()) != index for index,(field,_,_) in enumerate(fields)):
        raise ValueError('Изменилась структура клавишного обозначения')

    # Проверка реальных структур, меток и каждого исходного байта префиксов моделей.
    from PreviewModelGroupTables import tables as preview_model_tables, parse as parse_preview_model, STRUCTURES as PREVIEW_MODEL_STRUCTURES
    preview_model_records = {}
    for model in preview_model_tables(sources[6]):
        entries = [item for item in source_map if item['path'] == model['path']]
        if not entries:
            continue
        if len(entries) != 1:
            raise ValueError('Неоднозначная регистрация групп модели')
        item = entries[0]
        if (item['slot'], item['offset'], item['length'], item['origin']) != (6, model['start'], model['end']-model['start'], model['pointer']):
            raise ValueError('Изменилось физическое размещение групп модели')
        raw, labels = parse_preview_model((ROOT/model['path']).read_text('utf-8'), model)
        if raw != sources[6][model['start']:model['end']] or any(symbols.get(key.upper()) != value for key,value in labels.items()):
            raise ValueError('Изменились исходные байты или метки групп модели')
        preview_model_records[model['name']] = len(model['groups'])
    if preview_model_records:
        for structure,fields in PREVIEW_MODEL_STRUCTURES:
            offset = 0
            for field,width,meaning in fields:
                if symbols.get(structure.upper()+'.'+field.upper()) != offset:
                    raise ValueError('Изменилось поле структуры модели')
                offset += width
            if symbols.get(structure.upper()) != offset:
                raise ValueError('Изменился размер структуры модели')

    # Проверка физических пятибайтовых записей и хвоста исходной страницы проекции.
    from PreviewProjectedVertexTable import PATH as PROJECTED_PATH, FIELDS as PROJECTED_FIELDS, parse as parse_projected
    preview_projected_vertices = 0
    projected_entries = [item for item in source_map if item['path'] == PROJECTED_PATH]
    if projected_entries:
        if len(projected_entries) != 1:
            raise ValueError('Неоднозначный буфер проекции')
        item = projected_entries[0]
        if (item['slot'],item['offset'],item['length'],item['origin']) != (6,0x600,256,0xC600):
            raise ValueError('Изменилось размещение исходного буфера проекции')
        raw, labels = parse_projected((ROOT/PROJECTED_PATH).read_text('utf-8'))
        if raw != sources[6][0x600:0x700] or any(symbols.get(key.upper()) != value for key,value in labels.items()):
            raise ValueError('Изменились байты или метки исходного буфера проекции')
        offset = 0
        for field,width,meaning in PROJECTED_FIELDS:
            if symbols.get('FPREVIEWPROJECTEDVERTEX.'+field.upper()) != offset:
                raise ValueError('Изменилось поле пятибайтовой записи')
            offset += width
        if symbols.get('FPREVIEWPROJECTEDVERTEX') != 5:
            raise ValueError('Изменился размер пятибайтовой записи')
        preview_projected_vertices = 51

    # Проверка двух исходных таблиц пиксельных масок и их фактического размещения.
    from PreviewEdgeData import MASK_PATH, parse_bytes as parse_mask_bytes
    preview_pixel_masks = 0
    mask_entries = [item for item in source_map if item['path'] == MASK_PATH]
    if mask_entries:
        if len(mask_entries) != 1:
            raise ValueError('Неоднозначная регистрация масок рёбер')
        item = mask_entries[0]
        if (item['slot'],item['offset'],item['length'],item['origin']) != (6,0xDB0,16,0xCDB0):
            raise ValueError('Изменилось размещение масок рёбер')
        raw, labels = parse_mask_bytes((ROOT/MASK_PATH).read_text('utf-8'),0xCDB0)
        if raw != sources[6][0xDB0:0xDC0] or raw != bytes([128>>i for i in range(8)]+[255^(128>>i) for i in range(8)]):
            raise ValueError('Изменились исходные маски пикселя')
        if any(symbols.get(key.upper()) != value for key,value in labels.items()):
            raise ValueError('Изменились метки масок пикселя')
        preview_pixel_masks = 16

    from PreviewModelPrimitiveStreams import tables as preview_streams, parse as parse_preview_stream
    for stream in preview_streams(sources[6]):
        start,end=stream['start'],stream['end']
        rows=[row for row in source_map if row['path']==stream['path']]
        assert len(rows)==1 and (rows[0]['slot'],rows[0]['offset'],rows[0]['length'],rows[0]['origin'])==(6,start,end-start,0xC000+start)
        raw,labels=parse_preview_stream((ROOT/stream['path']).read_text('utf-8'),stream)
        assert raw==sources[6][start:end] and all(symbols.get(name.upper())==address for name,address in labels.items())

    # Проверка исходных DB свёрнутых квадратов и точной целочисленной формулы всей страницы.
    from PreviewSquareTable import PATH as PREVIEW_SQUARE_PATH, START as PREVIEW_SQUARE_START, END as PREVIEW_SQUARE_END, parse as parse_preview_square
    preview_square_bytes = 0
    square_entries = [item for item in source_map if item['path'] == PREVIEW_SQUARE_PATH]
    if square_entries:
        if len(square_entries) != 1:
            raise ValueError('Неоднозначная регистрация свёрнутых квадратов')
        item = square_entries[0]
        raw, labels = parse_preview_square((ROOT/PREVIEW_SQUARE_PATH).read_text(encoding='utf-8'), 0xC300)
        if (item['slot'], item['offset'], item['length'], item['origin']) != (6, PREVIEW_SQUARE_START, PREVIEW_SQUARE_END-PREVIEW_SQUARE_START, 0xC300):
            raise ValueError('Изменилось размещение свёрнутых квадратов D3D')
        if raw != sources[6][PREVIEW_SQUARE_START:PREVIEW_SQUARE_END] or raw != bytes(min(i,255-i)**2//127 for i in range(256)):
            raise ValueError('Изменились исходные байты таблицы квадратов D3D')
        if labels != {'FoldedSquare127.Values':0xC300} or any(symbols.get(key.upper()) != value for key,value in labels.items()):
            raise ValueError('Изменились адресные метки таблицы квадратов')
        preview_square_bytes = len(raw)

    # Проверка физических узлов очереди D3D, полей структуры и исходных невыделенных значений.
    from PreviewQueueTable import PATH as PREVIEW_QUEUE_PATH, START as PREVIEW_QUEUE_START, END as PREVIEW_QUEUE_END, FIELDS as PREVIEW_QUEUE_FIELDS, parse as parse_preview_queue
    preview_queue_records = 0
    queue_entries = [item for item in source_map if item['path'] == PREVIEW_QUEUE_PATH]
    if queue_entries:
        if len(queue_entries) != 1:
            raise ValueError('Неоднозначная регистрация очереди D3D')
        item = queue_entries[0]
        if (item['slot'], item['offset'], item['length'], item['origin']) != (6, PREVIEW_QUEUE_START, PREVIEW_QUEUE_END-PREVIEW_QUEUE_START, 0xC700):
            raise ValueError('Изменилось физическое размещение очереди D3D')
        raw, labels = parse_preview_queue((ROOT/PREVIEW_QUEUE_PATH).read_text(encoding='utf-8'))
        if raw != sources[6][PREVIEW_QUEUE_START:PREVIEW_QUEUE_END] or any(symbols.get(key.upper()) != value for key,value in labels.items()):
            raise ValueError('Изменились исходные байты либо метки узлов D3D')
        offset = 0
        for field,width,_ in PREVIEW_QUEUE_FIELDS:
            if symbols.get('FPREVIEWQUEUENODE.'+field.upper()) != offset:
                raise ValueError('Изменилось физическое поле узла D3D')
            offset += width
        if symbols.get('FPREVIEWQUEUENODE') != offset or offset != 14:
            raise ValueError('Изменился размер физического узла D3D')
        preview_queue_records = 18

    # Проверка физических инициализаторов интерфейса по полям его структуры.
    text = (ROOT/"Source/Station/Data/InterfaceItems.asm").read_text(encoding="utf-8")
    text = "\n".join(line.split(";",1)[0] for line in text.splitlines())
    records = re.findall(r"FInterfaceItem\s*\{([^}]+)\}",text)
    widths = [1]*6+[2]+[1]*4+[2,2]
    packed = bytearray()
    for record in records:
        values = [number(value) for value in record.split(",")]
        if len(values) != len(widths):
            raise ValueError("Неверное число полей FInterfaceItem")
        for value,width in zip(values,widths):
            packed += value.to_bytes(width,"little")
    packed += b"\x80"
    if packed != sources[4][0x90FD:0x90FD+len(packed)] or len(records) != 46:
        raise ValueError("Инициализаторы интерфейса отличаются от оригинала")

    # Сверка границ начального списка в STATIONF и расположения единственного поля Handler.
    draw_path = "Source/Station/Data/DrawList.asm"
    draw_spans = [(row["slot"], row["offset"], row["length"], row["origin"], row["kind"])
                  for row in source_map if row["path"] == draw_path]
    if draw_spans != [(4, 0x93DE, 22, 0xF3DE, "typed_data")] or 0x90FD + len(packed) != 0x93DE:
        raise ValueError("Неверные границы списка сразу за таблицей элементов STATIONF")
    if symbols["FDRAWLISTENTRY"] != 2 or symbols["FDRAWLISTENTRY.HANDLER"] != 0:
        raise ValueError("Изменён размер FDrawListEntry или смещение Handler")
    # Исключаем комментарии, сохраняя все директивы и физические экземпляры в исходном порядке.
    draw_lines = [line.split(";", 1)[0].strip() for line in (ROOT / draw_path).read_text(encoding="utf-8").splitlines()]
    draw_lines = [line for line in draw_lines if line]
    if (len(draw_lines) != 15 or draw_lines[:2] != ["module InterfaceDrawList", "assert $ == #F3DE"]
            or draw_lines[-2:] != ["assert $ == #F3F4", "endmodule"]):
        raise ValueError("Нарушены границы или число записей InterfaceDrawList")
    # Проверка десяти имён обработчиков по Symbols и ограничителя End по исходным секторам TRD.
    draw_labels = set()
    for index, line in enumerate(draw_lines[2:-2]):
        entry = re.fullmatch(r"(\w+):\s+FDrawListEntry\s*\{\s*(Station\.\w+\.Entry|#0101)\s*\}", line)
        if not entry or entry[1] in draw_labels:
            raise ValueError("Неверный именованный экземпляр FDrawListEntry, " + line)
        draw_labels.add(entry[1])
        if (entry[1] == "End") != (index == 10) or (entry[2] == "#0101") != (index == 10):
            raise ValueError("Ограничитель InterfaceDrawList.End должен находиться по #F3F2")
        # Физическое смещение слова в слоте 4, загруженном с #6000.
        offset = 0x93DE + 2 * index
        if number(entry[2]).to_bytes(2, "little") != sources[4][offset:offset + 2]:
            raise ValueError("Слово InterfaceDrawList отличается от оригинала, " + entry[1])

    # Проверка каждого физического экземпляра таблиц токенов по исходному символу и адресу.
    token_text = (ROOT / "Source/Text/Data/TokenBindings.asm").read_text(encoding="utf-8")
    token_text = "\n".join(line.split(";", 1)[0].strip() for line in token_text.splitlines())
    tokens = []
    token_bytes = bytearray()
    modules = re.findall(r"(?ms)^module (?!ScriptTokens$)(\w+)\n(.*?)^endmodule$", token_text)
    assert len(modules) == len(token_groups)
    anchors = {'Fields': 'ReadAnchor', 'Operators': 'OperatorAnchor', 'Writers': 'WriteAnchor', 'Unary': 'UnaryAnchor'}
    for (begin, end, group), (_, _, counter, _, _), (module, body) in zip(
            token_groups, token_windows, modules, strict=True):
        assert module == group and begin == 0x935 + len(token_bytes)
        if group in anchors:
            assert number('ScriptTables.' + anchors[group]) + 3 == 0xC000 + begin
        items = re.findall(r"(?m)^(\w+):\s+FScriptToken\s*\{([^}]+)\}", body)
        assert len(items) == number('ScriptConst.' + counter) == (end-begin)//3
        assert body.strip().endswith(f'assert $ == {items[0][0]} + ScriptConst.{counter} * FScriptToken')
        for label, token in items:
            name = f'ScriptTokens.{group}.{label}'
            values = [number(value) for value in token.split(",")]
            row = token_records[len(tokens)]
            assert name == row['symbol_name'] and values == [row['symbol'], row['handler']]
            assert number(name) == 0xC935 + len(token_bytes)
            token_bytes += values[0].to_bytes(1, "little") + values[1].to_bytes(2, "little")
            tokens.append(name)
    if len(tokens) != 102 or token_bytes != sources[5][0x935:0xA67]:
        raise ValueError("Физические записи токенов отличаются от оригинала")

    # Проверка трёх физических записей фазы по исходным словам Phase, Step и StepDelta.
    phase_text = (ROOT / "Source/Intro/Data/TexturePhases.asm").read_text(encoding="utf-8")
    phase_text = "\n".join(line.split(";", 1)[0] for line in phase_text.splitlines())
    phases = re.findall(r"FTexturePhase\s*\{([^}]+)\}", phase_text)
    phase_bytes = bytearray()
    for phase in phases:
        values = [number(value) for value in phase.split(",")]
        if len(values) != 3:
            raise ValueError("Неверное число полей FTexturePhase")
        phase_bytes += b"".join(value.to_bytes(2, "little") for value in values)
    if len(phases) != 3 or phase_bytes != sources[3][0x98A:0x99C]:
        raise ValueError("Физические записи фаз отличаются от оригинала")

    # Проверка всех физических переходов глифа, если в выпуске уже выделена эта таблица.
    glyph_routes = []
    glyph_path = ROOT / "Source/Station/Data/GlyphRoutes.asm"
    if glyph_path.exists():
        text = "\n".join(line.split(";", 1)[0] for line in glyph_path.read_text(encoding="utf-8").splitlines())
        glyph_routes = re.findall(r"FGlyphRoute\s*\{([^}]+)\}", text)
        route_bytes = bytearray()
        for route in glyph_routes:
            values = [number(value) for value in route.split(",")]
            if len(values) != 2:
                raise ValueError("Неверное число полей FGlyphRoute")
            route_bytes += b"".join(value.to_bytes(2, "little") for value in values)
        if len(glyph_routes) != 128 or route_bytes != sources[4][0x3200:0x3400]:
            raise ValueError("Таблица переходов глифа отличается от оригинала")
        if symbols["FGLYPHROUTE"] != 4 or symbols["FGLYPHFRAME"] != 16:
            raise ValueError("Не совпали размеры записи перехода или кадра глифа")

    # Проверка физических полей масок указателя и восьми пар сохранённого фона.
    pointer_counts = {}
    for path, structure, offset, length, count, field_count in (
            ("Source/Station/Data/PointerSprites.asm", "FPointerRasterRow", 0, 0x300, 192, 4),
            ("Source/Station/Data/PointerBackground.asm", "FPointerSavedRow", 0x821, 16, 8, 2)):
        if not any(item["path"] == path for item in source_map):
            continue
        text = "\n".join(line.split(";", 1)[0] for line in (ROOT / path).read_text(encoding="utf-8").splitlines())
        entries = re.findall(structure + r"\s*\{([^}]+)\}", text)
        raw = bytearray()
        for record in entries:
            values = [number(value) for value in record.split(",")]
            if len(values) != field_count:
                raise ValueError("Неверное число полей " + structure)
            raw.extend(values)
        if len(entries) != count or raw != sources[4][offset:offset+length]:
            raise ValueError("Физические записи указателя отличаются от оригинала " + path)
        if symbols[structure.upper()] != field_count:
            raise ValueError("Не совпал физический размер " + structure)
        pointer_counts[structure] = len(entries)

    # Проверка единственного физического состояния мыши по девяти исходным байтам.
    mouse_records = 0
    mouse_path = "Source/Station/Data/MouseInput.asm"
    if any(item["path"] == mouse_path for item in source_map):
        text = "\n".join(line.split(";",1)[0] for line in (ROOT / mouse_path).read_text(encoding="utf-8").splitlines())
        mouse = re.findall(r"FMouseInput\s*\{([^}]+)\}",text)
        raw = bytes(number(v) for record in mouse for v in record.split(","))
        if len(mouse) != 1 or symbols["FMOUSEINPUT"] != 9 or raw != sources[4][0x831:0x83A]:
            raise ValueError("Физическая запись мыши отличается от оригинала")
        mouse_records = len(mouse)

    # Проверка физических флагов, направлений и клавиш по их реальным размерам и исходным байтам.
    pointer_input_records = {}
    for path, structure, offset, size, count, widths in (
            ("Source/Station/Data/InputFlags.asm","FInputFlags",0x994,6,1,[1]*6),
            ("Source/Station/Data/PointerDirections.asm","FPointerDirection",0x99A,32,16,[2]),
            ("Source/Station/Data/PointerKeys.asm","FKeyBinding",0x39B6,12,6,[1,1])):
        if not any(item["path"] == path for item in source_map):
            continue
        text = "\n".join(line.split(";",1)[0] for line in (ROOT / path).read_text(encoding="utf-8").splitlines())
        records_input = re.findall(structure+r"\s*\{([^}]+)\}",text)
        raw = bytearray()
        for record in records_input:
            values = [number(v) for v in record.split(",")]
            if len(values) != len(widths):
                raise ValueError("Не совпало число полей "+structure)
            for value,width in zip(values,widths):raw.extend(value.to_bytes(width,"little"))
        if len(records_input) != count or symbols[structure.upper()] != sum(widths) or raw != sources[4][offset:offset+size]:
            raise ValueError("Физические записи ввода отличаются от оригинала "+path)
        pointer_input_records[structure] = len(records_input)

    # Проверка физического BCD-счётчика, собственного стека ISR и цепочки возвратов рисователя.
    station_irq_records = {}
    for path, structure, offset, size, count, widths in (
            ("Source/Station/Data/StationTimer.asm","FStationBcdCounter",0x383B,4,1,[1]*4),
            ("Source/Station/Data/InterruptStack.asm","FStationIrqStorage",0x3C13,48,1,[2]*24),
            ("Source/Station/Data/WindowFillChain.asm","FWindowReturnChain",0x4102,20,1,[2]*10)):
        if not any(item["path"] == path for item in source_map):continue
        text = "\n".join(line.split(";",1)[0] for line in (ROOT / path).read_text(encoding="utf-8").splitlines())
        entries_irq = re.findall(structure+r"\s*\{([^}]+)\}",text)
        raw = bytearray()
        for record in entries_irq:
            values = [number(v) for v in record.split(",")]
            if len(values) != len(widths):raise ValueError("Не совпало число полей "+structure)
            for value,width in zip(values,widths):raw.extend(value.to_bytes(width,"little"))
        if len(entries_irq) != count or symbols[structure.upper()] != sum(widths) or raw != sources[4][offset:offset+size]:
            raise ValueError("Физические записи ISR отличаются от оригинала "+path)
        station_irq_records[structure] = len(entries_irq)

    # Проверка якоря и всех 62 позиций кодов, нулевые пары являются исходными физическими записями.
    matrix_key_records = 0
    matrix_path = "Source/Station/Data/KeyboardCodes.asm"
    if any(item["path"] == matrix_path for item in source_map):
        text = "\n".join(line.split(";",1)[0] for line in (ROOT / matrix_path).read_text(encoding="utf-8").splitlines())
        keys = re.findall(r"FKeyBinding\s*\{([^}]+)\}",text)
        raw = bytearray()
        for record in keys:
            values = [number(v) for v in record.split(",")]
            if len(values) != 2:raise ValueError("Не совпало число полей сигнатуры клавиши")
            raw.extend(values)
        if len(keys) != 63 or raw != sources[4][0x36AA:0x3728]:
            raise ValueError("Физические коды клавиш отличаются от оригинала")
        matrix_key_records = len(keys)

    # Проверка тегированных слов настроек, включая ещё не установленные игровые назначения второго блока.
    setting_records = {}
    for path, offset, count in (("Source/Station/Data/InterfaceChoices.asm",0x39AE,4),
                                ("Source/Station/Data/InterfaceColors.asm",0x39C2,3),
                                ("Source/Station/Data/ControlOptions.asm",0x39C8,43)):
        if not any(item["path"] == path for item in source_map):continue
        text = "\n".join(line.split(";",1)[0] for line in (ROOT / path).read_text(encoding="utf-8").splitlines())
        entries = re.findall(r"(FSettingWord|FScriptResourceSelection)\s*\{([^}]+)\}",text)
        expected_types = ['FSettingWord'] * count
        if path.endswith('/ControlOptions.asm'):
            expected_types[-1] = 'FScriptResourceSelection'
        assert [kind for kind, _ in entries] == expected_types
        raw = bytearray()
        for kind, record in entries:
            values = [number(v) for v in record.split(",")]
            if len(values) != 2 or symbols[kind.upper()] != 2:
                raise ValueError("Не совпала раскладка настроек " + kind)
            raw.extend(values)
        if len(entries) != count or symbols["FSETTINGWORD"] != 2 or raw != sources[4][offset:offset+2*count]:
            raise ValueError("Физические настройки отличаются от оригинала "+path)
        setting_records[path] = len(entries)
    # Проверка исходных изменяемых подписей, строковые литералы и байтовые управляющие коды сохраняются.
    setting_text_bytes = 0
    path = "Source/Station/Data/SettingsText.asm"
    if any(item["path"] == path for item in source_map):
        raw = bytearray()
        for line in (ROOT / path).read_text(encoding="utf-8").splitlines():
            operation = re.search(r'\bdb\s+(.+)',line.split(";",1)[0],re.I)
            if operation:
                for quoted,encoded in re.findall(r'"([^"]*)"|#([0-9A-Fa-f]+)',operation[1]):
                    raw.extend(quoted.encode("ascii") if not encoded else bytes([int(encoded,16)]))
        if raw != sources[4][0x3728:0x3762]:raise ValueError("Подписи настроек отличаются от оригинала")
        setting_text_bytes = len(raw)

    # Проверка восьми исходных команд контекстного меню с семью CR и завершающим LF.
    context_menu_bytes = 0
    path = "Source/Station/Data/ContextMenuText.asm"
    if any(item["path"] == path for item in source_map):
        raw = bytearray()
        for line in (ROOT / path).read_text(encoding="utf-8").splitlines():
            operation = re.search(r'\bdb\s+(.+)',line.split(";",1)[0],re.I)
            if operation:raw.extend(int(v,16) for v in re.findall(r'#([0-9A-Fa-f]+)',operation[1]))
        end = sources[4].index(10,0x832E)+1
        if raw != sources[4][0x832E:end] or raw.count(13) != 7 or raw.count(10) != 1:
            raise ValueError("Команды контекстного меню отличаются от оригинала")
        context_menu_bytes = len(raw)

    # Проверка семи физических трёхбайтовых состояний, код генератора не заменяет их исходные значения.
    random_state_records = 0
    path = "Source/Station/Data/RandomStates.asm"
    if any(item["path"] == path for item in source_map):
        text = (ROOT / path).read_text(encoding="utf-8")
        rows = re.findall(r"FRandomState\s*\{([^}]+)\}", text)
        raw = bytearray()
        for row in rows:
            values = [number(value) for value in row.split(",")]
            if len(values) != 2:
                raise ValueError("Не совпали поля FRandomState")
            raw.extend(values[0].to_bytes(2, "little"))
            raw.append(values[1])
        if len(rows) != 7 or raw != sources[4][0x48AC:0x48C1]:
            raise ValueError("Состояния генератора отличаются от оригинала")
        random_state_records = len(rows)

    # Проверка исходного пятибайтового входа характеристики по трём физическим полям.
    signature_input_records = 0
    path = "Source/Station/Data/CurrentSignature.asm"
    if any(item["path"] == path for item in source_map):
        text = (ROOT / path).read_text(encoding="utf-8")
        records_found = re.findall(r"FSignatureInput\s*\{([^}]+)\}", text)
        if len(records_found) != 1:
            raise ValueError("Не найден единственный FSignatureInput")
        values = [number(value) for value in records_found[0].split(",")]
        if len(values) != 3:
            raise ValueError("Не совпали поля FSignatureInput")
        raw = values[0].to_bytes(2, "little") + values[1].to_bytes(2, "little") + bytes([values[2]])
        if raw != sources[4][0x383F:0x3844]:
            raise ValueError("Вход характеристики отличается от оригинала")
        signature_input_records = 1

    # Проверка физических категорий и тридцати двухбайтовых правил и строк рынка.
    market_records = {}
    for path, structure, start, end in (
        ("Source/Station/Data/MarketCategories.asm", None, 0x34DC, 0x34FA),
        ("Source/Station/Data/MarketRules.asm", "FMarketRule", 0x3518, 0x3555),
        ("Source/Station/Data/MarketRows.asm", "FMarketRow", 0x3555, 0x3592)):
        if not any(item["path"] == path for item in source_map):
            continue
        text = (ROOT / path).read_text(encoding="utf-8")
        raw = bytearray()
        count = 0
        for line in text.splitlines():
            code = line.split(";", 1)[0]
            record = re.search((structure or "NoStructure") + r"\s*\{([^}]+)\}", code)
            byte = re.search(r"\bdb\s+(#[0-9A-Fa-f]+)\s*$", code, re.I)
            if record:
                values = [number(value) for value in record[1].split(",")]
                if len(values) != 2:
                    raise ValueError("Неверное число полей " + structure)
                raw.extend(values)
                count += 1
            elif byte:
                raw.append(number(byte[1]))
        if raw != sources[4][start:end]:
            raise ValueError("Не совпали физические байты рынка " + path)
        if structure and count != 30:
            raise ValueError("Не найдено 30 физических записей " + structure)
        market_records[structure or "CategoryBytes"] = count if structure else len(raw)

    # Проверка физической записи присваивания и двух слов вложенного RHS.
    assignment_records = 0
    path = "Source/Text/Data/AssignmentScratch.asm"
    if any(item["path"] == path for item in source_map):
        text = (ROOT / path).read_text(encoding="utf-8")
        found = re.findall(r"FAssignmentExpression\s*\{([^}]+)\}", text)
        if len(found) != 1:
            raise ValueError("Не найден физический FAssignmentExpression")
        values = [number(value) for value in found[0].split(",")]
        if len(values) != 3:
            raise ValueError("Неверное число полей FAssignmentExpression")
        raw = b"".join(value.to_bytes(2, "little") for value in values)
        nested = re.findall(r"FAssignmentNestedTail\s*\{([^}]+)\}", text)
        if len(nested) != 1:
            raise ValueError("Не найден физический FAssignmentNestedTail")
        nested_values = [number(value) for value in nested[0].split(",")]
        if len(nested_values) != 2:
            raise ValueError("Неверное число полей FAssignmentNestedTail")
        raw += b"".join(value.to_bytes(2, "little") for value in nested_values)
        if raw != sources[5][0xA7B:0xA85]:
            raise ValueError("Изменились исходные байты рабочего экземпляра присваивания")
        assignment_records = 1

    # Проверка десяти физических слов стека выражений, без утверждения о допустимой глубине.
    expression_stack_records = 0
    path = "Source/Text/Data/ExpressionStack.asm"
    if any(item["path"] == path for item in source_map):
        text = (ROOT / path).read_text(encoding="utf-8")
        found = re.findall(r"FExpressionStackStorage\s*\{([^}]+)\}", text)
        if len(found) != 1:
            raise ValueError("Не найден физический FExpressionStackStorage")
        values = [number(value) for value in found[0].split(",")]
        if len(values) != 10:
            raise ValueError("Неверное число слов стека выражений")
        raw = b"".join(value.to_bytes(2, "little") for value in values)
        if raw != sources[5][0xA67:0xA7B]:
            raise ValueError("Изменились исходные слова стека выражений")
        expression_stack_records = 1

    # Проверка физического имени ACTION, размер текста и байт типа заданы STRUCT.
    action_file_keys = 0
    path = "Source/StationExit/Data/ActionFileName.asm"
    if any(item["path"] == path for item in source_map):
        text = (ROOT / path).read_text(encoding="utf-8")
        found = re.findall(r'FTrDosFileKey\s*\{\s*\{\s*"([^"]*)"\s*\}\s*,\s*#([0-9A-Fa-f]+)\s*\}', text)
        if len(found) != 1 or len(found[0][0]) != 8:
            raise ValueError("Не найден физический девятибайтовый FTrDosFileKey")
        raw = found[0][0].encode("ascii") + bytes([int(found[0][1], 16)])
        if raw != sources[4][0x21B4:0x21BD]:
            raise ValueError("Изменились имя либо тип ACTION")
        action_file_keys = 1

    # Проверка исходного общего имени SAVE1 как физического FTrDosFileKey.
    save_slot_file_keys = 0
    path = "Source/Station/Data/SaveSlotFileName.asm"
    entries = [item for item in source_map if item['path'] == path]
    if entries:
        if len(entries) != 1 or (entries[0]['slot'], entries[0]['offset'], entries[0]['length'], entries[0]['origin']) != (4, 0x17DC, 9, 0x7530):
            raise ValueError('Изменилось размещение ключа SAVE1')
        text = (ROOT / path).read_text(encoding='utf-8')
        found = re.findall(r'FTrDosFileKey\s*\{\s*\{\s*"([^"]*)"\s*\}\s*,\s*#([0-9A-Fa-f]+)\s*\}', text)
        if len(found) != 1 or len(found[0][0]) != 8:
            raise ValueError('Не найден физический ключ SAVE1')
        raw = found[0][0].encode('ascii') + bytes([int(found[0][1], 16)])
        if raw != sources[4][0x17DC:0x17E5] or symbols.get('SAVESLOTFILENAME.ENTRY') != 0x7530:
            raise ValueError('Изменились имя, тип либо адрес ключа SAVE1')
        save_slot_file_keys = 1

    # Проверка физического имени FINALF в перенесённом финальном выходе.
    final_file_keys = 0
    path = "Source/StationFinalExit/Data/FinalFileName.asm"
    if any(item["path"] == path for item in source_map):
        text = (ROOT / path).read_text(encoding="utf-8")
        found = re.findall(r'FTrDosFileKey\s*\{\s*\{\s*"([^"]*)"\s*\}\s*,\s*#([0-9A-Fa-f]+)\s*\}', text)
        if len(found) != 1 or len(found[0][0]) != 8:
            raise ValueError("Не найден физический ключ FINALF")
        raw = found[0][0].encode("ascii") + bytes([int(found[0][1], 16)])
        if raw != sources[4][0x1119:0x1122]:
            raise ValueError("Изменились имя либо тип FINALF")
        final_file_keys = 1

    # Проверка семи LF-строк, шести физических порогов и подписи ранга.
    rank_threshold_records = 0
    rank_text_bytes = 0
    path = "Source/Station/Data/PlayerRanks.asm"
    if any(item["path"] == path for item in source_map):
        raw = bytearray()
        for line in (ROOT / path).read_text(encoding="utf-8").splitlines():
            code = line.split(";", 1)[0].strip()
            item = re.fullmatch(r"\w+:\s+(db|FRankThreshold)\s+(.+)", code, re.I)
            if not item:
                continue
            values = item[2].strip().strip("{}").strip()
            data = bytes(number(value) for value in values.split(","))
            if item[1].lower() == "frankthreshold":
                if len(data) != 2:
                    raise ValueError("Неверный размер физического порога ранга")
                rank_threshold_records += 1
            else:
                rank_text_bytes += len(data)
            raw.extend(data)
        if rank_threshold_records != 6 or rank_text_bytes != 70 or raw != sources[4][0x4CE3:0x4D35]:
            raise ValueError("Изменились исходные строки либо пороги рангов")

    # Проверка полного исходного экземпляра состояния предложения, включая Unknown-поля.
    mission_offer_records = 0
    path = "Source/Station/Data/MissionOffer.asm"
    if any(item["path"] == path for item in source_map):
        text = (ROOT / path).read_text(encoding="utf-8")
        text = "\n".join(line.split(";", 1)[0] for line in text.splitlines())
        found = re.findall(r"FMissionOfferState\s*\{([^}]+)\}", text)
        if len(found) != 1:
            raise ValueError("Не найден физический FMissionOfferState")
        values = [number(value) for value in found[0].split(",")]
        if len(values) != 9:
            raise ValueError("Неверное число физических полей предложения")
        raw = b"".join(value.to_bytes(2, "little") for value in values[:7]) + bytes(values[7:])
        if raw != sources[4][0x38B0:0x38C0]:
            raise ValueError("Изменились исходные поля состояния предложения")
        mission_offer_records = 1

    # Проверка начального LF и всех шестнадцати исходных префиксов имени системы.
    system_prefix_bytes = 0
    path = "Source/Map/Data/SystemPrefixes.asm"
    if any(item["path"] == path for item in source_map):
        raw = bytearray()
        for line in (ROOT / path).read_text(encoding="utf-8").splitlines():
            code = line.split(";", 1)[0].strip()
            found = re.fullmatch(r"\w+:\s+db\s+(.+)", code, re.I)
            if found:
                raw.extend(number(value) for value in found[1].split(","))
        if len(raw) != 88 or raw.count(10) != 17 or raw != sources[7][0x2721:0x2779]:
            raise ValueError("Изменились исходные LF-префиксы имени системы")
        system_prefix_bytes = len(raw)

    # Проверка двух исходных предупреждений миссии, включая оба управляющих ограничителя.
    mission_message_bytes = 0
    for path,begin,end in (("Source/Station/Data/MissionTonnageMessage.asm",0x11EE,0x11F9),
                           ("Source/Station/Data/MissionCancelMessage.asm",0x1261,0x1271)):
        if not any(item["path"] == path for item in source_map):
            continue
        text = (ROOT / path).read_text(encoding="utf-8")
        found = re.findall(r"^Entry:\s+db\s+([^;\n]+)", text, re.M | re.I)
        if len(found) != 1:
            raise ValueError("Не найдена исходная строка предупреждения миссии")
        raw = bytes(number(value) for value in found[0].split(","))
        if raw != sources[4][begin:end] or raw[0] != 13 or raw[-1] != 10:
            raise ValueError("Изменилось предупреждение миссии")
        mission_message_bytes += len(raw)

    # Проверка исходного байтового размера выходного списка пересечений.
    clip_output_size_bytes = 0
    clip_output_size_path = "Source/Map/Data/ClipOutputSize.asm"
    if any(item["path"] == clip_output_size_path for item in source_map):
        text = (ROOT/clip_output_size_path).read_text(encoding="utf-8")
        values = re.findall(r"^OutputSize:\s+db\s+([^;\n]+)",text,re.M | re.I)
        if len(values) != 1 or bytes([number(values[0])]) != sources[7][0x1E3B:0x1E3C]:
            raise ValueError("Изменён физический счётчик выходных пересечений")
        clip_output_size_bytes = 1

    # Проверка физических экземпляров рабочих точек и произведений в исходных ячейках таблицы.
    clip_work_records = {}
    for path,structure,offset,length,widths,count in (
        ("Source/Map/Data/ClipEndpoints.asm","FProjectedPoint",0x1E2F,10,[2,2,1],2),
        ("Source/Map/Data/ClipProducts.asm","FClipProduct",0x1E6B,16,[2,2],4),
        ("Source/Map/Data/ClipCornerState.asm","FClipCornerState",0x1E39,2,[1,1],1)):
        if not any(item["path"] == path for item in source_map):
            continue
        text = "\n".join(line.split(";",1)[0] for line in (ROOT/path).read_text(encoding="utf-8").splitlines())
        instances = re.findall(structure+r"\s*\{([^}]+)\}",text)
        raw = bytearray()
        for instance in instances:
            values = [number(value) for value in instance.split(",")]
            if len(values) != len(widths):
                raise ValueError("Изменилось число полей рабочего состояния отсечения")
            for value,width in zip(values,widths):
                raw.extend(value.to_bytes(width,"little"))
        if len(instances) != count or symbols[structure.upper()] != sum(widths) or raw != sources[7][offset:offset+length]:
            raise ValueError("Изменились рабочие физические записи отсечения")
        if structure == "FClipCornerState":
            base = 0xC000 + offset
            for field in ("SeenFlags", "BlockCode"):
                declared_address = base + symbols[f"FCLIPCORNERSTATE.{field.upper()}"]
                if symbols[f"MAPCLIPWORK.CORNERS.{field.upper()}"] != declared_address:
                    raise ValueError("Смещение поля состояния углов изменилось: " + field)
            if (symbols["MAPCLIPSTATE.CORNERBLOCK"] != symbols["MAPCLIPWORK.CORNERS.BLOCKCODE"]
                    or text.count("assert MapClipState.CornerBlock == Corners.BlockCode\n") != 1):
                raise ValueError("CornerBlock должен указывать на физический байт BlockCode")
        clip_work_records[structure] = count

    # Проверка десяти дополнительных ключей и общих кодов без добавленного ограничителя.
    auxiliary_map_keys = auxiliary_map_code_bytes = 0
    auxiliary_keys_path = "Source/Station/Data/MapAuxiliaryPoints.asm"
    if any(item["path"] == auxiliary_keys_path for item in source_map):
        text = "\n".join(line.split(";",1)[0] for line in (ROOT/auxiliary_keys_path).read_text(encoding="utf-8").splitlines())
        instances = re.findall(r"Key([0-9]{2}):\s+FMapCoordinateKey\s*\{([^}]+)\}",text)
        if [int(index) for index,_ in instances] != list(range(10)) or symbols["FMAPCOORDINATEKEY"] != 4:
            raise ValueError("Изменились физические дополнительные ключи карты")
        raw = bytearray()
        for _,instance in instances:
            values = [number(value) for value in instance.split(",")]
            if len(values) != 2:
                raise ValueError("Изменилось число слов дополнительного ключа")
            raw.extend(values[0].to_bytes(2,"little")+values[1].to_bytes(2,"little"))
        if raw != sources[4][0x397B:0x39A3]:
            raise ValueError("Изменились исходные байты дополнительных ключей")
        auxiliary_map_keys = 10
    auxiliary_codes_path = "Source/Station/Data/MapAuxiliaryCodes.asm"
    if any(item["path"] == auxiliary_codes_path for item in source_map):
        text = "\n".join(line.split(";",1)[0] for line in (ROOT/auxiliary_codes_path).read_text(encoding="utf-8").splitlines())
        instances = re.findall(r"State:\s+FMapMarkerCodes\s*\{([^}]+)\}",text)
        if len(instances) != 1:
            raise ValueError("Изменилось число экземпляров общих кодов карты")
        values = [number(value) for value in instances[0].split(",")]
        fields = ["ActiveCode","CompletionCode"]+["Unknown"+format(i,"02d") for i in range(2,11)]
        if len(values) != 11 or symbols["FMAPMARKERCODES"] != 11 or bytes(values) != sources[4][0x39A3:0x39AE]:
            raise ValueError("Изменились исходные общие коды карты")
        if any(symbols["FMAPMARKERCODES."+field.upper()] != offset for offset,field in enumerate(fields)):
            raise ValueError("Изменились физические смещения общих кодов карты")
        auxiliary_map_code_bytes = 11

    # Проверка всех исходных фаз шести ресурсов маркеров и их сохранённых конечных байтов.
    marker_sprite_phase_records = 0
    for name,address in (("Selected",0xCDC3),("Secondary",0xCE43),("ActiveAux",0xCEC3),
                         ("Cursor",0xCF43),("Primary",0xCFC3),("Stored",0xD043)):
        path = "Source/Map/Resources/Marker"+name+".asm"
        if not any(item["path"] == path for item in source_map):
            continue
        text = "\n".join(line.split(";",1)[0] for line in (ROOT/path).read_text(encoding="utf-8").splitlines())
        instances = re.findall(r"Phase([0-7]):\s+FMapMarkerPhase\s*\{([^}]+)\}",text)
        if [int(phase) for phase,_ in instances] != list(range(8)):
            raise ValueError("Изменились физические фазы маркера " + name)
        raw = bytearray()
        for phase,instance in instances:
            values = [number(value) for value in instance.split(",")]
            if len(values) != 16:
                raise ValueError("Изменилось число байтов фазы маркера " + name)
            raw.extend(values)
        fields = ["Row"+str(row)+side for row in range(7) for side in ("Left","Right")]+["StrideGap0","StrideGap1"]
        if symbols["FMAPMARKERPHASE"] != 16 or any(symbols["FMAPMARKERPHASE."+field.upper()] != offset for offset,field in enumerate(fields)):
            raise ValueError("Изменились поля физической фазы маркера")
        if raw != sources[7][address-0xC000:address-0xC000+128]:
            raise ValueError("Изменились исходные байты маркера " + name)
        marker_sprite_phase_records += 8

    # Проверка циклических смещений, однобайтовых ограничителей и всех трёхстрочных фаз.
    variant_path_points = variant_sprite_phases = 0
    for radius,address in ((7,0xCA45),(10,0xCA7E),(13,0xCACF),(16,0xCB38),(19,0xCBB9),(22,0xCC52)):
        path = "Source/Map/Data/VariantPath"+str(radius)+".asm"
        if not any(item["path"] == path for item in source_map):
            continue
        text = "\n".join(line.split(";",1)[0] for line in (ROOT/path).read_text(encoding="utf-8").splitlines())
        instances = re.findall(r"Point([0-9]{2}):\s+FMapPathPoint\s*\{([^}]+)\}",text)
        if [int(index) for index,_ in instances] != list(range(4*radius)) or symbols["FMAPPATHPOINT"] != 2:
            raise ValueError("Изменились физические записи циклической траектории")
        if symbols["FMAPPATHPOINT.OFFSETX"] != 0 or symbols["FMAPPATHPOINT.OFFSETY"] != 1:
            raise ValueError("Изменились поля смещений траектории")
        raw = bytearray()
        for _,instance in instances:
            values = [number(value) for value in instance.split(",")]
            if len(values) != 2:
                raise ValueError("Изменилось число координат смещения")
            raw.extend(values)
        terminator = re.findall(r"End:\s+db\s+(#[0-9A-F]+)",text,re.I)
        if len(terminator) != 1 or number(terminator[0]) != 0x80:
            raise ValueError("Изменился отдельный байт завершения траектории")
        raw.append(0x80)
        if raw != sources[7][address-0xC000:address-0xC000+8*radius+1]:
            raise ValueError("Изменились исходные смещения траектории")
        variant_path_points += 4*radius
    for name,address in (("Default",0xCD03),("Current",0xCD33),("Route",0xCD63),("Selected",0xCD93)):
        path = "Source/Map/Resources/Variant"+name+".asm"
        bindings = [item for item in source_map if item["path"] == path]
        assert len(bindings) == 1 and bindings[0]["slot"] == 7
        assert (bindings[0]["origin"], bindings[0]["offset"], bindings[0]["length"]) == (address,address-0xC000,48)
        code = [line.split(";",1)[0].strip() for line in (ROOT/path).read_text(encoding="utf-8").splitlines()]
        directives = [line for line in code if line]
        assert directives[:3] == ["module MapVariantSprites","module "+name,"assert $ == #"+format(address,"04X")]
        assert directives[-3:] == ["assert $ == #"+format(address+48,"04X"),"endmodule","endmodule"]
        assert len(directives) == 14
        for phase in range(8):
            key = "MAPVARIANTSPRITES."+name.upper()+".PHASE"+str(phase)
            assert symbols[key] == address+6*phase
            for row in range(3):
                for side,label in enumerate(("LEFT","RIGHT")):
                    assert symbols[key+".ROW"+str(row)+label] == address+6*phase+row*2+side
        text = "\n".join(line.split(";",1)[0] for line in (ROOT/path).read_text(encoding="utf-8").splitlines())
        instances = re.findall(r"Phase([0-7]):\s+FMapVariantPhase\s*\{([^}]+)\}",text)
        fields = ["Row"+str(row)+side for row in range(3) for side in ("Left","Right")]
        if [int(index) for index,_ in instances] != list(range(8)) or symbols["FMAPVARIANTPHASE"] != 6:
            raise ValueError("Изменились физические фазы варианта")
        if any(symbols["FMAPVARIANTPHASE."+field.upper()] != offset for offset,field in enumerate(fields)):
            raise ValueError("Изменились поля фазы варианта")
        raw = bytearray()
        for _,instance in instances:
            values = [number(value) for value in instance.split(",")]
            if len(values) != 6:
                raise ValueError("Изменилось число байтов трёхстрочной фазы")
            raw.extend(values)
        if raw != sources[7][address-0xC000:address-0xC000+48]:
            raise ValueError("Изменились исходные байты спрайта варианта")
        variant_sprite_phases += 8

    # Проверка всех полей физического снимка дуги, включая исходные ненулевые значения.
    arc_workspace_records = 0
    arc_workspace_path = "Source/Map/Data/ArcWorkspace.asm"
    if any(item["path"] == arc_workspace_path for item in source_map):
        from ArcWorkspaceTable import RASTER_FIELDS

        fields = ("AbsY", "AbsX", "QuadrantCode", "Radius", "OffsetY", "OffsetX", "RowY", "CenterX", "StartY",
                  "RasterStack", "SqrtTarget", "LeftMask", "RasterDown", "UpperRow", "LowerRow",
                  "MaxY", "ReferenceX", "HalfY", "HalfXLimit", "HalfXSquare")
        widths = [1]*9 + [2, 2, 1, 1, 2, 2] + [1]*5
        text = "\n".join(line.split(";", 1)[0] for line in (ROOT/arc_workspace_path).read_text(encoding="utf-8").splitlines())
        instances = re.findall(r"State:\s+FMapArcWorkspace\s*\{([^}]+)\}", text)
        if len(instances) != 1:
            raise ValueError("Изменилось число физических экземпляров состояния дуги")
        values = [number(value) for value in instances[0].split(",")]
        if len(values) != len(fields):
            raise ValueError("Изменилось число полей состояния дуги")
        raw = bytearray()
        for field, width, value in zip(fields, widths, values):
            if symbols["FMAPARCWORKSPACE."+field.upper()] != len(raw):
                raise ValueError("Изменилось физическое смещение поля дуги " + field)
            namespace = "MapState" if field in RASTER_FIELDS else "MapArcState"
            alias = f"{namespace}.{field}"
            address = 0xDFAB + len(raw)
            if symbols[alias.upper()] != address or symbols[f"MAPARCWORK.STATE.{field.upper()}"] != address:
                raise ValueError("Адресное имя не соответствует полю дуги " + alias)
            if text.count(f"assert {alias} == State.{field}\n") != 1:
                raise ValueError("Нет однозначной проверки адресного имени " + alias)
            raw.extend(value.to_bytes(width, "little"))
        if symbols["FMAPARCWORKSPACE"] != 24 or raw != sources[7][0x1FAB:0x1FC3]:
            raise ValueError("Изменились исходные 24 байта состояния дуги")
        arc_workspace_records = 1

    # Проверка физических точек, байтов режима и двух наборов масок рисователя отрезков.
    map_line_records = {}
    for path,structure,offset,length,widths,count in (
        ("Source/Map/Data/MapLinePoints.asm","FClipOutputPoint",0x1E2B,4,[1,1],2),
        ("Source/Map/Data/MapLineMode.asm","FMapLineMode",0x1E3C,2,[1,1],1),
        ("Source/Map/Data/MapLineMasks.asm","FMapLineMaskSet",0x1420,16,[1]*8,2)):
        if not any(item["path"] == path for item in source_map):
            continue
        text = "\n".join(line.split(";",1)[0] for line in (ROOT/path).read_text(encoding="utf-8").splitlines())
        instances = re.findall(structure+r"\s*\{([^}]+)\}",text)
        raw = bytearray()
        for instance in instances:
            values = [number(value) for value in instance.split(",")]
            if len(values) != len(widths):
                raise ValueError("Изменилось число полей физического состояния отрезка")
            raw.extend(values)
        if len(instances) != count or symbols[structure.upper()] != sum(widths) or raw != sources[7][offset:offset+length]:
            raise ValueError("Изменились физические точки, режим или маски отрезка")
        map_line_records[structure] = count

    # Проверка текущей и предыдущей физических точек открытой цепочки.
    map_chain_point_records = 0
    for path,offset in (("Source/Map/Data/CurrentMapChainPoint.asm",0x1E0B),("Source/Map/Data/PreviousMapChainPoint.asm",0x1E1B)):
        if not any(item["path"] == path for item in source_map):
            continue
        text = "\n".join(line.split(";",1)[0] for line in (ROOT/path).read_text(encoding="utf-8").splitlines())
        instances = re.findall(r"FProjectedPoint\s*\{([^}]+)\}",text)
        if len(instances) != 1:
            raise ValueError("Изменилось число рабочих точек цепочки")
        values = [number(value) for value in instances[0].split(",")]
        if len(values) != 3 or symbols['FPROJECTEDPOINT'] != 5:
            raise ValueError("Изменились физические поля рабочей точки цепочки")
        raw = values[0].to_bytes(2,'little')+values[1].to_bytes(2,'little')+bytes([values[2]])
        if raw != sources[7][offset:offset+5]:
            raise ValueError("Изменились исходные байты рабочей точки цепочки")
        map_chain_point_records += 1

    # Проверка исходного служебного поля и десяти смещений второго списка.
    stored_map_order_records = 0
    stored_map_order_path = "Source/Station/Data/StoredMapOrder.asm"
    if any(item["path"] == stored_map_order_path for item in source_map):
        text = "\n".join(line.split(";",1)[0] for line in (ROOT / stored_map_order_path).read_text(encoding="utf-8").splitlines())
        instances = re.findall(r"FStoredMapOrder\s*\{([^}]+)\}",text)
        raw = b"".join(bytes(number(value) for value in instance.split(",")) for instance in instances)
        if len(instances) != 1 or symbols["FSTOREDMAPORDER"] != 11 or raw != sources[4][0x3970:0x397B]:
            raise ValueError("Изменилось физическое состояние порядка второго списка")
        stored_map_order_records = 1

    # Проверка физических пятибайтовых записей двух списков карты и отдельных ограничителей.
    stored_map_point_records = 0
    stored_map_point_path = "Source/Station/Data/StoredMapPoints.asm"
    if any(item["path"] == stored_map_point_path for item in source_map):
        text = (ROOT / stored_map_point_path).read_text(encoding="utf-8")
        raw = bytearray()
        for line in text.splitlines():
            match = re.search(r"FStoredMapPoint\s*\{([^}]+)\}",line)
            if match:
                values = [number(value) for value in match[1].split(",")]
                if len(values) != 3:
                    raise ValueError("Изменено число полей сохранённой точки")
                raw.extend(values[0].to_bytes(2,"little")+values[1].to_bytes(2,"little")+bytes([values[2]]))
                stored_map_point_records += 1
            elif re.match(r"^EndByte:",line):
                raw.append(number(line.split("db",1)[1]))
        if stored_map_point_records != 20 or symbols["FSTOREDMAPPOINT"] != 5 or raw != sources[4][0x390A:0x3970]:
            raise ValueError("Изменились физические списки карты")

    # Проверка всех семи LF-потоков условий и выдачи миссионной награды.
    mission_text_bytes = 0
    mission_text_path = "Source/Station/Data/MissionTexts.asm"
    if any(item["path"] == mission_text_path for item in source_map):
        text = (ROOT / mission_text_path).read_text(encoding="utf-8")
        mission_text_records = re.findall(r"^\w+:\s+db\s+([^;\n]+)",text,re.M | re.I)
        raw = b"".join(bytes(number(value) for value in record.split(",")) for record in mission_text_records)
        if len(mission_text_records) != 7 or raw.count(10) != 7 or raw != sources[4][0x4B66:0x4C14]:
            raise ValueError("Изменились исходные строки условий миссии")
        mission_text_bytes = len(raw)

    # Проверка типизированных заголовков, потоков и секторных хвостов всех экранных блоков.
    screens = read_json("Screens.json")
    packed_final_byte_records = 0
    for screen in screens:
        path = ROOT/screen["path"]
        text = path.read_text(encoding="utf-8")
        text = "\n".join(line.split(";", 1)[0] for line in text.splitlines())
        header = re.search(r"FPackedHeader\s*\{([^}]+)\}",text)[1]
        values = [number(v) for v in header.split(",")]
        raw = b"".join(v.to_bytes(2,"little") for v in values)
        final_bytes = re.search(r"FPackedFinalBytes\s*\{([^}]+)\}",text)
        if final_bytes:
            final_words = [number(v) for v in final_bytes[1].split(",")]
            if len(final_words) != 3:
                raise ValueError("Сохранённый конец HR должен содержать три слова")
            raw += b"".join(v.to_bytes(2,"little") for v in final_words)
            packed_final_byte_records += 1
        for name in re.findall(r'incbin\s+"([^"]+)"',text,re.I):
            raw += (path.parent/name).read_bytes()
        offset = screen["offset"]
        if raw != sources[screen["slot"]][offset:offset+screen["allocated_size"]]:
            raise ValueError("Экранный ресурс отличается от оригинала")
    if packed_final_byte_records not in (0, len(screens)):
        raise ValueError("Типизация финальных байтов должна охватывать все HR-ресурсы")
    report = dict(method="text_and_resource_comparison_without_assembly", passed=True,
                  original_allocation_provenance=provenance, station_text=station_text, slot_menu=slot_menu,
                  panel_records=panel_records_checked,
                  instruction_count=code_count, local_labels_checked=local_label_count, active_allocations=len(coverage),
                  numeric_absolute_memory_operands=literal_addresses, D3D_preserve_target_checked=preserve_checked,
                  covered_bytes=sum(len(c) for c in coverage.values()),
                  interface_records=len(records), script_token_records=len(tokens), texture_phase_records=len(phases), glyph_route_records=len(glyph_routes), packed_screens=len(screens),
                  pointer_records=pointer_counts, mouse_records=mouse_records, pointer_input_records=pointer_input_records, station_irq_records=station_irq_records, matrix_key_records=matrix_key_records, setting_records=setting_records, setting_text_bytes=setting_text_bytes, context_menu_bytes=context_menu_bytes, random_state_records=random_state_records, signature_input_records=signature_input_records, market_records=market_records, assignment_records=assignment_records, action_file_keys=action_file_keys, save_slot_file_keys=save_slot_file_keys, final_file_keys=final_file_keys, expression_stack_records=expression_stack_records, rank_threshold_records=rank_threshold_records, rank_text_bytes=rank_text_bytes, mission_offer_records=mission_offer_records, system_prefix_bytes=system_prefix_bytes, mission_message_bytes=mission_message_bytes, mission_text_bytes=mission_text_bytes, stored_map_point_records=stored_map_point_records, stored_map_order_records=stored_map_order_records, clip_work_records=clip_work_records, clip_output_size_bytes=clip_output_size_bytes, semantic_completeness_proved=False)
    report['direct_mode3_targets'] = boot_destinations
    assert scroll_words is not None
    report['scroll_patch_words'] = scroll_words
    assert len(vertex_entries) == 3
    report['vertex_overlapping_entries'] = vertex_entries
    assert vertex_return is not None
    report['vertex_stack_return'] = vertex_return
    report['D3D_price_target_checked'] = price_target_checked
    report['D3D_price_operand_count'] = len(price_sites)
    report['D3D_preview_ROM_loop_operand'] = preview_rom_loop
    report['initial_draw_list_records'] = len(draw_labels)
    report['map_line_records'] = map_line_records
    report['packed_final_byte_records'] = packed_final_byte_records
    report['map_chain_point_records'] = map_chain_point_records
    report['arc_workspace_records'] = arc_workspace_records
    report['marker_sprite_phase_records'] = marker_sprite_phase_records
    report['variant_path_points'] = variant_path_points
    report['variant_sprite_phases'] = variant_sprite_phases
    report['auxiliary_map_keys'] = auxiliary_map_keys
    report['auxiliary_map_code_bytes'] = auxiliary_map_code_bytes
    report['market_script_bytes'] = market_script_bytes
    report['market_script_labels'] = market_script_labels
    report['preview_description_bytes'] = preview_description_bytes
    report['preview_description_labels'] = preview_description_labels
    report['preview_price_bytes'] = preview_price_bytes
    report['preview_price_labels'] = preview_price_labels
    report['model_availability_records'] = model_availability_records
    report['preview_queue_records'] = preview_queue_records
    report['preview_square_bytes'] = preview_square_bytes
    report['key_abbreviation_records'] = 3
    report['help_line_cache_records'] = 1024
    report['preview_scene_records'] = preview_scene_records
    report['preview_model_group_records'] = preview_model_records
    report['preview_projected_vertices'] = preview_projected_vertices
    report['preview_pixel_masks'] = preview_pixel_masks
    report['music_effect_records'] = music_effect_records
    report['music_player_records'] = music_player_records
    report['music_composition_parts'] = music_composition_parts
    report['text_queue_records'] = text_queue_records
    report['marker_phase_records'] = marker_records
    report['buffer_point_records'] = buffer_point_records
    report['action_sine_records'] = action_sine_records
    report['word_random_records'] = word_random_records
    report['folded_random_records'] = folded_random_records
    report['signed_ratio_code_records'] = signed_ratio_code_records
    report['class_handler_records'] = class_handler_records
    report['state_handler_records'] = state_handler_records
    report['component_work_records'] = component_work_records
    report['wide_vector_records'] = wide_vector_records
    report['signed_work_vector_records'] = signed_work_vector_records
    report['visual_effect_records'] = visual_effect_records
    report['map_math_tables'] = map_math
    report['root_cache_records'] = root_cache_records
    report['square_table_records'] = square_records
    report['small_mask_records'] = small_mask_records
    report['body_projection_records'] = body_projection_records
    report['circle_work_records'] = circle_work_records
    report['three_row_glyph_records'] = three_row_glyph_records
    report['raster_return_records'] = raster_return_records
    report['object_glyph_records'] = object_glyph_records
    report['gauge_mask_records'] = gauge_mask_records
    report['preferred_byte_records'] = preferred_byte_records
    report['key_scan_records'] = key_scan_records
    report['missile_stock_records'] = missile_stock_records
    report['missile_target_records'] = missile_target_records
    report['type_delta_records'] = type_delta_records
    report['projection_square_values'] = projection_square_values
    report['action_ay_stream_records'] = ay_stream_records
    report['object_data_pointer_records'] = len(OBJECT_POINTER_TABLE[-1])
    report['action_object_records'] = object_records
    report['station_script_fields_bytes'] = len(script_fields)
    report['sector_suffix_mirror_bytes'] = sector_suffix_mirror_bytes
    report['glyph_input_records'] = glyph_input_records
    report['parameter_rule_records'] = parameter_rule_records
    report['modified_source_bindings'] = patch_summary
    report['candidate_list_records'] = len(CANDIDATE_LIST_TABLE[-1])
    report['render_basis_word_records'] = len(RENDER_BASIS_TABLE[-1])
    report['equipment_code_records'] = sum(len(table[-1]) for table in EQUIPMENT_TABLES)
    (ROOT/"Tools/Disasm/Reports/SourceVerification.json").write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__ == "__main__":
    main()
