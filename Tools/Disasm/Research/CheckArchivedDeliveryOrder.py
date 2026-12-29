"""Исполняемые участки заказа доставки в раннем STAT.C.

Документация: ../../../Docs/ActionNewsOrdersAndJumpCost.md#исполняемая-доставка-в-statc
"""
from hashlib import sha256
from itertools import product
import json
import re
from zipfile import ZipFile

from ArchivedSourceInventory import load_sources
from CheckControlsAuthorDemoHyperJump import CONTROL, CONTROL0, MAIN, OBJECTS, initialize, unpack
from CheckMissionOfferArchivePresence import iter_packed_streams
from CheckScreenUpdate import put
from CheckStationFlightCycle import DISK, ROOT, payload, run_to
from skoolkit.simulator import Simulator
from skoolkit.simutils import A, B, C, F, H, IXh, IXl, L, PC, SP, get_registers


ORIGIN, PACKED = 0x6A00, 0x1C836
ACCEPTED, AVAILABLE = 0xBAD1, 0xBB26


def export_accepted_order(station):
    memory = bytearray(station)
    assert ACCEPTED - 0xBA4F == 0x82
    assert memory[0xA3D6:0xA3E1] == bytes.fromhex('214FBA 110040 010002 EDB0')
    key = bytes.fromhex('384B5224')
    row = key + bytes(10) + bytes((5, 7))
    selected_offer = 2
    address = AVAILABLE + 16 * selected_offer
    memory[address:address + 16] = row
    memory[0xBA62:0xBA64] = bytes((0, 0xFF))
    cpu = Simulator(memory)
    cpu.registers[:] = get_registers(dict(PC=0x9E6F, AF=selected_offer << 8, SP=0x5FFE), None, False)
    for _ in range(120):
        if cpu.registers[PC] == 0x9EA9:
            break
        cpu.run()
    else:
        raise AssertionError('архивное принятие заказа не завершилось')
    assert memory[ACCEPTED:ACCEPTED + 16] == row and memory[address] == 0xFF
    assert cpu.registers[SP] == 0x5FFE

    cpu.registers[PC] = 0xA3D6
    for _ in range(520):
        if cpu.registers[PC] == 0xA3E1:
            break
        cpu.run()
    else:
        raise AssertionError('архивный экспорт станционного контекста не завершился')
    context = bytes(memory[0x4000:0x4200])
    assert context == memory[0xBA4F:0xBC4F] and context[0x82:0x92] == row
    assert cpu.registers[SP] == 0x5FFE
    return context


def check_banked_order_load(bank, station):
    archive_path = ROOT / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenAuthor.zip'
    with ZipFile(archive_path) as archive:
        scl = archive.read('AWAKEN_D.SCL')
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    flight, control0, control = (unpack(scl, offset) for offset in (MAIN, CONTROL0, CONTROL))
    packed = scl[OBJECTS:OBJECTS + 0x3400]
    exported = export_accepted_order(station)
    assert flight[0x35:0x40] == bytes.fromhex('210040 113092 010002 EDB0')
    cpu, ports = initialize(scl, flight, control0, control, packed, basic, dos, station_context=exported)
    memory = cpu.memory
    assert len(ports.attempts) == 101 and bytes(memory.banks[6][:len(packed)]) == packed
    orders = exported[0x82:0xC2]
    key = orders[:4]
    assert bytes(memory[0x92B2:0x92F2]) == orders
    subscriber_offsets = slice(0xBB15 - 0xBA4F, 0xBB26 - 0xBA4F)
    subscribers = bytes(station[0xBB15:0xBB26])
    assert subscribers == bytes.fromhex('02010103010102030201010101010101ff')
    assert exported[subscriber_offsets] == bytes(memory[0x92F6:0x9307]) == subscribers
    context = bytes(memory[0x9230:0x92F6])
    assert len(context) == subscriber_offsets.start
    cpu.registers[PC] = 0xA00F
    checkpoints = {}
    for step in range(250000):
        pc = cpu.registers[PC]
        if pc == 0xA047:
            assert memory.o7ffd == 0x19
            assert bytes(memory[0x4000:0x4000 + 0x1F6B]) == packed[:0x1F6B]
            checkpoints[pc] = (step, memory.o7ffd)
        if pc == 0xA04E:
            assert memory.o7ffd == 0x19 and bytes(memory[0xC000:0xC000 + len(bank)]) == bank
            checkpoints[pc] = (step, memory.o7ffd)
        if pc == 0xA059:
            assert memory.o7ffd == 0x19 and bytes(memory[0xC009:0xC0CF]) == context
            assert bytes(memory[0xC08B:0xC0CB]) == orders
            assert bytes(memory[0xC0CF:0xC0E0]) == bank[0xCF:0xE0]
            checkpoints[pc] = (step, memory.o7ffd)
            break
        cpu.run()
    else:
        raise AssertionError('архивная распаковка блока карты не завершилась')

    # Прямой вход в уже загруженный потребитель, открытие интерфейса не моделируется.
    put(memory, 0xDF43, key[:2])
    put(memory, 0xDF40, key[2:])
    cpu.registers[PC] = 0xD2DF
    for _ in range(120):
        if cpu.registers[PC] == 0xD31D:
            break
        cpu.run()
    else:
        raise AssertionError('архивный поиск планеты не завершился')
    assert memory.o7ffd == 0x19 and (memory[0xC016], memory[0xD328], memory[0xD330]) == (7,) * 3

    # Обратные пересылки получают результат поиска из той же RAM.
    returned_context = bytes(memory[0xC009:0xC0CF])
    assert flight[0x9FDE - 0x6000:0x9FE9 - 0x6000] == bytes.fromhex('113092 2109C0 01C600 EDB0')
    cpu.registers[PC] = 0x9FDE
    run_to(cpu, 0x9FE9)
    assert bytes(memory[0x9230:0x92F6]) == returned_context and memory[0x923D] == 7
    assert control0[0xF3D8 - 0xC000:0xF3E3 - 0xC000] == bytes.fromhex('213092 110040 010002 EDB0')
    flight_context = bytes(memory[0x9230:0x9430])
    memory.out7ffd(0x13)
    cpu.registers[PC] = 0xF3D8
    run_to(cpu, 0xF3E3)
    assert bytes(memory[0x4000:0x4200]) == flight_context

    # Эта часть запускает префикс STAT.C после передачи физического буфера между моделями.
    returned_station = bytearray(station)
    assert returned_station[0x8034:0x803F] == bytes.fromhex('210040 114FBA 01D700 EDB0')
    returned_station[0x4000:0x4200] = flight_context
    station_cpu = Simulator(returned_station, {'PC': 0x8034, 'SP': 0x5FFE})
    run_to(station_cpu, 0x803F)
    assert returned_station[0xBA4F:0xBB26] == flight_context[:0xD7]
    assert returned_station[0xBA5C] == 7 and returned_station[ACCEPTED:ACCEPTED + 64] == orders
    assert bytes(returned_station[0xBB15:0xBB26]) == flight_context[subscriber_offsets] == subscribers
    current_station = payload(4)
    current_context_pc = 0x983B
    current_alias_start = current_context_pc + subscriber_offsets.start
    current_alias_end = current_context_pc + subscriber_offsets.stop
    current_alias_bytes = current_station[current_alias_start - 0x6000:current_alias_end - 0x6000]
    assert (current_alias_start, current_alias_end) == (0x9901, 0x9912)
    assert current_alias_bytes != subscribers and current_alias_end <= 0x997B
    assert (0x997B - current_context_pc, 0x99A3 - current_context_pc) == (0x140, 0x168)
    return dict(packed_bank=6, executable_bank=1, executable_load_address=0xC000,
                station_order_records=ACCEPTED, flight_order_records=0x92B2, unpacked_order_records=0xC08B,
                offered_row=2, accepted_row=0, accepted_order_hex=orders[:16].hex(),
                first_handoff_copy_bytes=len(exported), first_handoff_order_offset=0x82,
                original_acceptance_and_station_export_executed=True, original_flight_import_executed=True,
                context_bytes_copied=len(context), checkpoints=checkpoints,
                selected_planet=7,
                reverse_map_copy_pc=0x9FE7, reverse_flight_copy_pc=0xF3E1, reverse_station_copy_pc=0x803D,
                reverse_bytes_copied=[0xC6, 0x200, 0xD7],
                selected_planet_reaches_station_byte=0xBA5C, accepted_rows_preserved_on_return=True,
                archived_subscriber_context=dict(offsets=[subscriber_offsets.start, subscriber_offsets.stop],
                    station_range=[0xBB15, 0xBB26], flight_range=[0x92F6, 0x9307],
                    bytes_hex=subscribers.hex(), starts_at_exclusive_end_of_banked_map_context=True,
                    preserved_by_original_station_flight_roundtrip=True,
                    corresponding_current_station_range=[current_alias_start, current_alias_end],
                    corresponding_current_bytes_hex=current_alias_bytes.hex(),
                    current_marker_key_and_code_offsets=[0x140, 0x168],
                    same_relative_context_offsets_as_current_markers=False),
                native_UI_entry_executed=False, original_decoder_executed=True,
                primary_ROM_disk_sectors=len(ports.attempts))


def check_banked_order_lookup(station):
    folder = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    # Адреса, регистр IX/IY и смещения переходов могут отличаться при сохранении формата записи.
    lookup = re.compile(
        rb'[\xdd\xfd]\x7e\x00\x5f\x3c\x28.[\xdd\xfd]\x56\x01\x2a..\xa7\xed\x52\x20.'
        rb'[\xdd\xfd]\x5e\x02[\xdd\xfd]\x56\x03\x2a..\xa7\xed\x52\x20.'
        rb'[\xdd\xfd]\x7e\x0f\x32..', re.S)
    matches = []
    images = [('original.trd', DISK)]
    for path in sorted(folder.glob('*.zip')):
        with ZipFile(path) as archive:
            images.extend((name, archive.read(name)) for name in archive.namelist()
                          if name.lower().endswith(('.scl', '.trd')))
    stream_count = 0
    for name, image in images:
        assert not lookup.search(image)
        for offset, codec, data in iter_packed_streams(image):
            stream_count += 1
            matches.extend((name, offset, codec, hit.start(), data) for hit in lookup.finditer(data))
    assert len(images) == 12 and stream_count == 144
    assert [(name, offset, codec, start) for name, offset, codec, start, _ in matches] == [
        ('AWAKEN_D.SCL', 0x1C836, 'HR', 0x72FF),
        ('AWAKEN_D.SCL', 0x2C633, 'HR', 0x12E5),
        ('CITY53.SCL', 0x3D8EE, 'HR', 0x12E5),
    ]
    bank = matches[1][-1]
    assert len(bank) == 0x3946 and bank == matches[2][-1]
    identity = json.loads((ROOT / 'Tools/Disasm/Reports/MapCharacterTextIdentityVerification.json').read_bytes())
    assert identity['passed'] and identity['original_disk_sha256'] == sha256(DISK).hexdigest()
    names = [row['name'].encode('cp866') for row in identity['rows']]
    assert len(names) == 16 and all(name in matches[0][-1] and name not in bank for name in names)
    origin, records, planet_byte = 0xC000, 0xC08B, 0xC016
    original = bytearray(0x10000)
    original[origin:origin + len(bank)] = bank
    assert original[records:records + 64] == payload(17)[0x3C48:0x3C88] == (b'\xff' + bytes(15)) * 4
    assert records - origin == 0x98C6 - 0x983B
    paths = {
        0xD2DF: '0604 DD218BC0 DD7E00 5F 3C 2821 DD5601 2A43DF A7 ED52 2016'
                ' DD5E02 DD5603 2A40DF A7 ED52 2008 DD7E0F 3216C0 180A'
                ' 111000 DD19 10D1 3A16C0 3228D3 3230D3',
        0xC9CE: 'DD218BC0 0604 C5 CD19F5 C1 10F9',
        0xDB05: '0604 DD218BC0 C5 E5 D5 DDE5 DD7E00 3C C424DB DDE1 111000 DD19 D1 E1 C1 10E8 C9',
        0xDB24: 'D9 DD6E00 DD6601 DD4E02 DD4603 CD86DB',
        0xF519: 'DD7E00 3C C8 C5 3D 5F DD5601 ED5343DF DD6E02 DD6603 2240DF',
        0xF53F: 'DD7E0F',
        0xF554: 'DD7E0E',
        0xF5B1: 'DD6E0C DD660D',
    }
    for address, raw in paths.items():
        expected = bytes.fromhex(raw)
        assert original[address:address + len(expected)] == expected, hex(address)

    memory = bytearray(original)
    cpu = Simulator(memory)
    key = bytes.fromhex('384B5224')
    lookup_cases = []
    for matched in range(5):
        memory[:] = original
        memory[0xDF43:0xDF45], memory[0xDF40:0xDF42] = key[:2], key[2:]
        memory[planet_byte] = 15
        for row in range(4):
            address = records + 16 * row
            memory[address:address + 4] = key if row >= matched else key[:2] + b'\x53\x24'
            memory[address + 15] = row + 1
        if matched > 0:
            memory[records] = 0xFF
        cpu.registers[:] = get_registers(dict(PC=0xD2DF, SP=0x5FFE), None, False)
        for _ in range(120):
            if cpu.registers[PC] == 0xD31D:
                break
            cpu.run()
        else:
            raise AssertionError(matched)
        wanted = matched + 1 if matched < 4 else 15
        assert (memory[planet_byte], memory[0xD328], memory[0xD330]) == (wanted,) * 3
        assert cpu.registers[SP] == 0x5FFE
        lookup_cases.append(dict(row=matched if matched < 4 else None, planet=wanted))
    return dict(binary_sha256=sha256(bank).hexdigest(),
                scan_images=len(images), decoded_streams=stream_count,
                hits=[dict(member=n, packed_offset=o, unpacked_offset=i) for n, o, _, i, _ in matches],
                banked_load=check_banked_order_load(bank, station),
                accepted_records=records, selected_planet=planet_byte,
                saved_context_relative_offset=records - origin, lookup_cases=lookup_cases,
                literal_CP866_subscriber_names_checked=len(names),
                subscriber_names_present_in_STAT_C_and_absent_from_banked_map=True,
                observed_static_paths={hex(pc): raw for pc, raw in paths.items()},
                first_matching_record_wins=True, earlier_rows_with_same_first_word_rejected=True,
                CPU_execution=True, archived_display_not_executed=True, current_order_readers_proved=False)


def check_archived_time_source():
    sources, _, _ = load_sources()
    source = next(row for row in sources
                  if row['member'] == 'awk6.trd' and row['name'] == 'BLOCK2  a')
    lines = source['content'].split(b'\r')
    checks = {
        77: '068c05200683037c2c03832b3429 068c05200683037b2c03832b3529 068c05200683038b2c2854494d4529',
        82: '068c0533068303782c4e574a 068c0535068303932c4e58544a',
        84: '068c05200683037c2c03832b3629 068c05200683037b2c03832b3729 068c05200683038b2c2854494d452b3229',
        89: '068c0533068303942c4e574a 068c0533068303952c4e58544a',
        393: '068c05200683038c2c2854494d4529 068c0520068303832b38292c057c 068c0520068303832b39292c057b'
             ' 068c05200683037e2c2854494d452b3329 068c0520068303832b3131292c057e 068c0520068303832b3130292c233939',
        612: '068c05200683037e2c03832b313129 068c05250682037e2c057c 068c054b 068c0520068303832b37292c057e'
             ' 068c05200683037e2c03832b3829 068c05260682037e2c057b 068c054b 068c0520068303832b34292c057e'
             ' 068c05200683037e2c03832b3929 068c05260682037e2c30 068c054b 068c0520068303832b35292c057e',
    }
    for line, tokens in checks.items():
        expected = [bytes.fromhex(value) for value in tokens.split()]
        assert lines[line - 1:line - 1 + len(expected)] == expected
    data = next(row for row in sources if row['member'] == 'awk6.trd' and row['name'] == 'DATA_M  a')
    initializer = data['content'].split(b'\r')[741:743]
    assert [line.hex() for line in initializer] == [
        '54494d4506880568068323303132323b84858d9c',
        '068c056706832331302c2331303b9780919b2c8c888d93929b',
    ]
    return dict(member=source['member'], file=source['name'], sha256=source['sha256'],
                original_line_tokens=checks, source_TIME_initializer=[line.hex() for line in initializer])


def check_delivery_map(original):
    instructions = {
        0xD46F: 'AF 3234A2',
        0xD4F7: '067F ED78 CB57 CAE0D5 AF 32E1D5',
        0xD5E0: '3E00 A7 C2A9D4 3E01 32E1D5 3A34A2 EE01 3234A2 C3A9D4',
        0xA22D: '0604 DD21D1BA 3E00 A7 2806 DD2126BB 060A',
        0xA248: 'DD7E00 3C C45CA2 DDE1 111000 DD19 D1 E1 C1 10E3 C9'
                ' D9 DD6E00 DD6601 DD4E02 DD4603',
        0xDCED: '0604 DD21D1BA 3A34A2 A7 2806 DD2126BB 060A DD7E00 5F 3C 2821'
                ' DD5601 2AFBE6 A7 ED52 2016 DD5E02 DD5603 2AF8E6 A7 ED52 2008'
                ' DD7E0F 325CBA 180A 111000 DD19 10D1 3A5CBA 3243DD 324BDD',
    }
    for pc, spelling in instructions.items():
        expected = bytes.fromhex(spelling)
        assert original[pc:pc + len(expected)] == expected, hex(pc)

    memory = bytearray(original)
    cpu = Simulator(memory)

    def run(pc, stops, **registers):
        cpu.registers[:] = get_registers(dict(PC=pc, SP=0x5FFE, **registers), None, False)
        for _ in range(250):
            if cpu.registers[PC] in stops:
                return cpu.registers
            cpu.run()
        raise AssertionError((hex(pc), registers))

    mode, latch = 0xA234, 0xD5E1
    for initial_mode in (0, 1):
        memory[mode], memory[latch] = initial_mode, 0
        run(0xD5E0, {0xD4A9})
        assert (memory[mode], memory[latch]) == (initial_mode ^ 1, 1)
        run(0xD5E0, {0xD4A9})
        assert (memory[mode], memory[latch]) == (initial_mode ^ 1, 1)
        run(0xD500, {0xD504})
        assert memory[latch] == 0
        run(0xD5E0, {0xD4A9})
        assert (memory[mode], memory[latch]) == (initial_mode, 1)

    key = bytes.fromhex('384B5224')
    planet_cases = []
    for selected_mode, base, size in ((0, ACCEPTED, 4), (1, AVAILABLE, 10)):
        for row in range(size + 1):
            memory[:] = original
            memory[mode] = selected_mode
            memory[0xBA5C] = 15
            memory[0xE6FB:0xE6FD], memory[0xE6F8:0xE6FA] = key[:2], key[2:]
            # Обе таблицы содержат похожие ключи, в невыбранной паре есть совпадение.
            other = AVAILABLE if selected_mode == 0 else ACCEPTED
            memory[other:other + 4] = key
            memory[other + 15] = 14
            for index in range(size):
                position = base + 16 * index
                memory[position:position + 4] = key if row <= index else key[:2] + b'\x53\x24'
                memory[position + 15] = index + 1
            register = run(0xDCED, {0xDD37})
            selected = row + 1 if row < size else 15
            assert (memory[0xBA5C], memory[0xDD43], memory[0xDD4B]) == (selected,) * 3
            assert register[SP] == 0x5FFE
            planet_cases.append(dict(mode=selected_mode, first_matching_row=row if row < size else None,
                                     selected_planet=selected))
    for marker in (0x38, 0xFF):
        memory[ACCEPTED:ACCEPTED + 4] = bytes((marker,)) + key[1:]
        register = run(0xA248, {0xA24F, 0xA269}, IX=ACCEPTED)
        if marker == 0xFF:
            assert register[PC] == 0xA24F and register[SP] == 0x5FFE
        else:
            assert register[PC] == 0xA269 and register[SP] == 0x5FFC
            assert (register[H], register[L], register[B], register[C]) == (0x4B, 0x38, 0x24, 0x52)
    return dict(instruction_spans={hex(pc): raw for pc, raw in instructions.items()},
                mode_operand=mode, hold_latch=latch, planet_lookup_profiles=planet_cases,
                first_matching_record_wins=True, markers_projected=False, keyboard_polling_executed=False)


def inspect_delivery_machine_forms(expiry_pattern):
    # Оба рисователя строки выводят четыре цифры дней из +5 и +4,
    # двоеточие и две старшие цифры меньшей части срока из +7.
    high_digit = rb'\xE6\xF0\x0F\x0F\x0F\x0F\xC6\x30'
    low_digit = rb'\xE6\x0F\xC6\x30'
    print_digit = rb'\xCD(?P=digit_printer)'
    order_row = (
        rb'\xDD\x7E\x00\x3C\xC8\xC5\x3D\x5F\xDD\x56\x01\xED\x53..'
        rb'\xDD\x6E\x02\xDD\x66\x03\x22..\xCD..\x21..\xCD..'
        rb'\x3E\x0B\x32(?P<column>..)\xDD\x7E\x0F\x3D\x28\x07\xF5\xCD..'
        rb'\xF1\x18\xF6\xCD..\x3E\x13\x32(?P=column)\xDD\x7E\x0E\xCD..'
        rb'\x3E\x17\x32(?P=column)\xDD\x7E\x05' + high_digit + rb'\xCD(?P<digit_printer>..)'
        rb'\xDD\x7E\x05' + low_digit + print_digit
        + rb'\xDD\x7E\x04' + high_digit + print_digit
        + rb'\xDD\x7E\x04' + low_digit + print_digit
        + rb'\x3E\x3A' + print_digit
        + rb'\xDD\x7E\x07' + high_digit + print_digit
        + rb'\xDD\x7E\x07' + low_digit + print_digit
        + rb'\x3E\x1F\x32(?P=column)\xDD\x6E\x0C\xDD\x66\x0D\xCD..'
        rb'\x3E\x02\x32(?P=column)\x3A(?P<row>..)\x3C\x32(?P=row)'
        rb'\x01\x10\x00\xDD\x09\xC1\xC9'
    )
    patterns = {
        'accepted_deadline': expiry_pattern,
        'proposal_deadline': re.compile(
            rb'\xDD\x6E\x04\xDD\x66\x05\xED\x5B..\xA7\xED\x52\xDA..\x20.'
            rb'\xDD\x6E\x06\xDD\x66\x07\xED\x5B..\xA7\xED\x52\xCA..\xD2..', re.S),
        'creation_timestamp': re.compile(
            rb'\xC5\x2A..\xDD\x75\x08\xDD\x74\x09\x3A..\xDD\x77\x0B\xDD\x36\x0A\x99', re.S),
        'accept_record': re.compile(
            rb'\xEB\x06\x00\x21..\x09\xE5\xDD\xE1\x3A..\xDD\x86\x0E\x4F\x3A..'
            rb'\xB9\x38.\x01\x10\x00\xED\xB0\xDD\x36\x05\x00\xDD\x36\x00\xFF', re.S),
        'map_marker_loop': re.compile(
            rb'\x06\x04\xDD\x21..\xC5\xE5\xD5\xDD\xE5\xDD\x7E\x00\x3C\xC4..'
            rb'\xDD\xE1\x11\x10\x00\xDD\x19\xD1\xE1\xC1\x10.\xC9', re.S),
        'order_row': re.compile(order_row, re.S),
    }
    station_forms = dict(accepted_deadline=[0x8222 - ORIGIN], proposal_deadline=[0x9E31 - ORIGIN],
                         creation_timestamp=[0x9F77 - ORIGIN], accept_record=[0x9E85 - ORIGIN],
                         order_row=[0x9EC3 - ORIGIN])
    map_origin = 0xC000
    map_forms = dict(map_marker_loop=[0xDB05 - map_origin], order_row=[0xF519 - map_origin])
    empty_forms = dict.fromkeys(patterns, [])
    images = [('original.trd', DISK)]
    directory = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    for path in sorted(directory.glob('*.zip')):
        with ZipFile(path) as archive:
            images.extend((name, archive.read(name)) for name in archive.namelist()
                          if name.lower().endswith(('.scl', '.trd')))
    sources = []
    for name, image in images:
        streams = list(iter_packed_streams(image))
        matches = []
        for offset, codec, data in [(None, None, image), *streams]:
            forms = {kind: [match.start() for match in pattern.finditer(data)]
                     for kind, pattern in patterns.items()}
            if any(forms.values()):
                matches.append(dict(packed_offset=offset, codec=codec, forms=forms))
        sources.append(dict(file=name, sha256=sha256(image).hexdigest(),
                            decoded_streams=len(streams), matches=matches))
    assert len(sources) == 12 and sum(row['decoded_streams'] for row in sources) == 144
    found = [(row['file'], row['matches']) for row in sources if row['matches']]
    assert found == [
        ('AWAKEN_D.SCL', [
            dict(packed_offset=PACKED, codec='HR', forms=empty_forms | station_forms),
            dict(packed_offset=0x2C633, codec='HR', forms=empty_forms | map_forms),
        ]),
        ('CITY53.SCL', [dict(packed_offset=0x3D8EE, codec='HR', forms=empty_forms | map_forms)]),
    ], found
    return dict(sources=sources, order_row_bytes=0x9F77 - 0x9EC3,
                fixed_local_order_row_displacements=True,
                absolute_addresses_and_branch_displacements_variable=True,
                alternative_machine_implementations_excluded=False)


def check_display_loop(memory, loop, row_entry, records, key_words, cursor, calls):
    """Исполняет обход до выхода из цикла с наблюдателями внешних вызовов."""
    column, row = cursor
    digit_output, weight_output, payment_output, planet_step, keys_output, *other_calls = calls
    stubs = set(calls)
    payloads = (
        bytes.fromhex('38 4B 52 24 34 12 45 67 89 90 99 23 17 03 05 01'),
        bytes.fromhex('39 4B 53 24 78 56 81 23 90 89 99 24 15 00 03 02'),
        bytes.fromhex('3A 4B 54 24 90 78 99 01 11 22 99 25 03 00 02 03'),
        bytes.fromhex('3B 4B 55 24 01 90 67 45 33 44 99 26 89 00 04 01'),
    )
    initial = bytes(memory)
    cpu = Simulator(memory)
    final_pc = loop + 13
    assert memory[loop:final_pc] == (
        b'\xDD\x21' + records.to_bytes(2, 'little') + b'\x06\x04\xC5\xCD'
        + row_entry.to_bytes(2, 'little') + b'\xC1\x10\xF9')
    scenarios = []
    for occupied in range(16):
        memory[:] = initial
        for index, record in enumerate(payloads):
            address = records + 16 * index
            memory[address:address + 16] = record if occupied & (1 << index) else b'\xFF' + bytes(15)
        memory[row] = 0
        cpu.registers[:] = get_registers(dict(PC=loop, SP=0x5FFE), None, False)
        reg = cpu.registers
        entries = []
        output = []
        for _ in range(800):
            pc = reg[PC]
            if pc == final_pc:
                break
            if pc == row_entry:
                entries.append((reg[IXh] << 8 | reg[IXl]) - records)
            if pc in stubs:
                if pc == keys_output:
                    output.append(('key', *(bytes(memory[key:key + 2]).hex() for key in key_words)))
                elif pc == planet_step:
                    output.append(('planet_step', memory[column]))
                elif pc == digit_output:
                    output.append(('digit', chr(reg[A]), memory[column]))
                elif pc == weight_output:
                    output.append(('weight', reg[A], memory[column]))
                elif pc == payment_output:
                    output.append(('payment', reg[H] << 8 | reg[L], memory[column]))
                else:
                    assert pc in other_calls
                sp = reg[SP]
                reg[PC] = int.from_bytes(memory[sp:sp + 2], 'little')
                reg[SP] += 2
                continue
            cpu.run()
        else:
            raise AssertionError((hex(loop), occupied, hex(reg[PC])))
        first_empty = next((index for index in range(4) if not occupied & (1 << index)), 4)
        expected_output = []
        for record in payloads[:first_empty]:
            printed_term = f'{record[5]:02X}{record[4]:02X}:{record[7]:02X}'
            expected_output.extend([
                ('key', record[:2].hex(), record[2:4].hex()),
                *[('planet_step', 11)] * (record[15] - 1),
                ('weight', record[14], 19),
                *(('digit', digit, 23) for digit in printed_term),
                ('payment', int.from_bytes(record[12:14], 'little'), 31),
            ])
        assert entries == [16 * min(index, first_empty) for index in range(4)]
        assert output == expected_output and memory[row] == first_empty
        assert reg[SP] == 0x5FFE and (reg[IXh] << 8 | reg[IXl]) == records + 16 * first_empty
        scenarios.append(dict(occupied_mask=occupied, entry_offsets=entries, rows_displayed=first_empty,
                              output_events=len(output)))
    return dict(loop=loop, handler=row_entry, modelled_call_targets=sorted(stubs),
                renderer_executed=False, all_occupied_output=output, scenarios=scenarios)


def check_offer_sector_domain(original):
    """Проверяет выбор сектора до отдельного поиска планеты в STAT.C."""
    def sector_code(high, low):
        if 0x4A <= high < 0x4E and 0x36 <= low < 0x3A:
            return 0
        if 0x47 <= high < 0x4A and 0x34 <= low < 0x38:
            return 1
        if 0x47 <= high < 0x4A and 0x38 <= low < 0x3B:
            return 2
        return 3

    classifier = bytes(original[0xD92A:0xD96B])
    assert len(classifier) == 65
    assert classifier == payload(7)[0x2779:0x27BA] == payload(17)[0x1068:0x10A9]
    names_raw = payload(4)[0x90B2:0x90FD]
    assert len(names_raw) == 75 and names_raw.startswith(b'\n') and names_raw.endswith(b'\n')
    names = names_raw[1:-1].decode('cp866').split('\n')
    assert names == ['Федерация Галактики', 'Конфедерация Первых', 'Содружество Миров', 'Свободные Земли']
    memory = bytearray(original)
    stack = 0x5FFE
    memory[stack:stack + 2] = bytes.fromhex('ff3f')
    cpu = Simulator(memory)
    initial = get_registers(dict(SP=stack, IX=AVAILABLE), None, False)
    valid = set()
    for high, low in product(range(256), repeat=2):
        cpu.registers[:] = initial
        cpu.registers[H], cpu.registers[L] = high, low
        cpu.run(start=0xD92A, stop=0x3FFF)
        code = sector_code(high, low)
        assert (cpu.registers[A], cpu.registers[H], cpu.registers[L]) == (code, high, low)
        if code != 3:
            valid.add((high, low))
    assert len(valid) == 37

    offsets = ((0, 0), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1))
    selected_sectors = set()
    fallback_choices = 0
    for (high, low), nibble in product(sorted(valid), range(16)):
        memory[0xBA53:0xBA55] = bytes((low, high))
        cpu.registers[:] = initial
        cpu.registers[H], cpu.registers[L] = nibble, 0x81
        cpu.run(start=0x9F8E, stop=0xA000)
        assert cpu.registers[SP] == stack
        first = nibble if nibble < 9 else nibble - 9
        for index in range(first, -1, -1):
            delta_high, delta_low = offsets[index]
            expected = high + delta_high, low + delta_low
            if expected in valid:
                break
        assert (cpu.registers[H], cpu.registers[L]) == expected
        fallback_choices += index != first
        selected_sectors.add(expected)
    assert selected_sectors == valid

    # Проверяем запись выбранного слова отдельно от вычисления планеты и тарифа.
    assert memory[0xA0CE:0xA0DA] == bytes.fromhex('DD7300 DD7201 DD7102 DD7003')
    for high, low in sorted(selected_sectors):
        cpu.registers[:] = get_registers(dict(SP=stack, IX=AVAILABLE, DE=high << 8 | low, BC=0x1234), None, False)
        cpu.run(start=0xA0CE, stop=0xA0DA)
        assert memory[AVAILABLE:AVAILABLE + 4] == bytes((low, high, 0x34, 0x12))
    return dict(sector_classification_cases=65536, accepted_center_sectors=len(valid),
                matching_current_classifiers=[dict(slot=7, offset=0x2779, address=0xE779),
                                             dict(slot=17, offset=0x1068, address=0x6E2B)],
                original_classifier_sha256=sha256(classifier).hexdigest(), classifier_bytes=len(classifier),
                current_MAP_political_label_names=names,
                sector_selector_cases=len(valid) * 16, fallback_choices=fallback_choices,
                destination_word_store_cases=len(selected_sectors),
                destination_low_byte_values=sorted({lo for _, lo in selected_sectors}),
                distinct_from_empty_marker_FF_for_valid_centers=True,
                authored_valid_center_required=True, full_generator_in_this_check=False,
                current_ACTION_record_roles_proved=False)


def verify():
    archive_path = ROOT / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenAuthor.zip'
    with ZipFile(archive_path) as archive:
        scl = archive.read('AWAKEN_D.SCL')
    data = unpack(scl, PACKED)
    assert len(data) == 0x926B and scl[0x20CC0:0x20CCD] == b'STAT.C  C\x00\x6a\x6b\x92'
    original = bytearray(0x10000)
    original[ORIGIN:ORIGIN + len(data)] = data
    empty = bytes.fromhex('FF') + bytes(15)
    assert original[ACCEPTED:ACCEPTED + 64] == payload(17)[0x3C48:0x3C88] == empty * 4
    assert original[AVAILABLE:AVAILABLE + 160] == bytes(160)
    assert original[0xBA4F:0xBA53] == bytes.fromhex('22 01 10 10')
    station = payload(4)
    assert station[0x383B:0x3843] == original[0xBA4F:0xBA57] == bytes.fromhex('22011010384BF34A')
    station_tick = bytes.fromhex('3A3E98 C601 27 323E98 3E01 3801 3D 32999A'
                                 ' 3A3D98 CE00 27 323D98 3A3B98 CE00 27 323B98 3A3C98 CE00 27 323C98')
    flight_order = bytes.fromhex('3A3D98 47 3A3E98 323D98 78 323E98')
    assert station[0x3B8A:0x3B8A + len(station_tick)] == station_tick
    assert station[0x2145:0x2145 + len(flight_order)] == flight_order
    spans = {
        0x9A0A: '3E00 3C 320B9A FE28 D8 AF 320B9A 2A51BA 7D C601 27 6F 7C CE00 27 67'
                ' 2251BA EB 2A4FBA 7D CE00 27 6F 7C CE00 27 67 224FBA',
        0x8121: 'DD2126BB 11DD9D 060A',
        0x818A: 'DD21D1BA D9 111000 0604 D9 DD7E00 6F 3C 284C DD6601 A7 ED52 202E'
                ' DD6E02 DD6603 ED42 2024 3A5BBA DDBE0F 201C CD2182 DD3600FF',
        0x81BF: 'DD6E0C DD660D CD4CA5',
        0x8221: 'D5 DD6E04 DD6605 ED5B4FBA A7 ED52 380D DD6E06 DD6607 ED5B51BA A7 ED52 D1 C9',
        0x9DE7: '210DCD CDCA9C CDBF9D DD21D1BA 0604 C5 CDC39E C1 10F9',
        0x9E31: 'DD6E04 DD6605 ED5B4FBA A7 ED52 DA569E 2016 DD6E06 DD6607 ED5B51BA A7 ED52 CA569E D2599E',
        0x9E6F: '07 07 07 07 4F 0604 111000 21D1BA 7E 3C 2805 19 10F9 1838 EB 0600'
                ' 2126BB 09 E5 DDE1 3A62BA DD860E 4F 3A63BA B9 3821 011000 EDB0 DD360500 DD3600FF',
        0x9EC3: 'DD7E00 3C C8 C5 3D 5F DD5601 ED53FBE6 DD6E02 DD6603 22F8E6 CDC4E0',
        0x9EE9: 'DD7E0F 3D 2807 F5 CDF7E6 F1 18F6 CD85DA',
        0x9EFE: 'DD7E0E CD30B3',
        0x9F5B: 'DD6E0C DD660D CD89B2',
        0x9F77: 'C5 2A4FBA DD7508 DD7409 3A52BA DD770B DD360A99',
        0xA083: 'DD770F',
        0xA0B5: 'DD7E0B 85 27 DD7707 DD7E08 8C 27 DD7704 DD7E09 CE00 27 DD7705'
                ' DD7300 DD7201 DD7102 DD7003',
        0xA102: 'DD750C DD740D DD730E C1 C9',
    }
    for pc, expected_hex in spans.items():
        expected = bytes.fromhex(expected_hex)
        assert original[pc:pc + len(expected)] == expected, hex(pc)
    expiry_pattern = re.compile(
        rb'\xDD\x6E\x04\xDD\x66\x05\xED\x5B(..)\xA7\xED\x52\x38.'
        rb'\xDD\x6E\x06\xDD\x66\x07\xED\x5B(..)\xA7\xED\x52', re.S)
    assert [(match.start(), match.groups()) for match in expiry_pattern.finditer(data)] == [
        (0x8222 - ORIGIN, (b'\x4F\xBA', b'\x51\xBA'))]
    assert not list(expiry_pattern.finditer(DISK))

    memory = bytearray(original)
    cpu = Simulator(memory)

    def run(pc, stops, **registers):
        cpu.registers[:] = get_registers(dict(PC=pc, SP=0x5FFE, **registers), None, False)
        for _ in range(120):
            if cpu.registers[PC] in stops:
                return cpu.registers[PC]
            cpu.run()
        raise AssertionError((hex(pc), registers))

    def word(address, value):
        memory[address:address + 2] = value.to_bytes(2, 'little')

    # Сравнение ключа и планеты перед входом в проверку срока.
    key_cases = 0
    for first in (0x4B38, 0x4B39, 0x4BFF):
        for second in (0x4438, 0x4439):
            for planet in (1, 2):
                word(ACCEPTED, first)
                word(ACCEPTED + 2, second)
                memory[ACCEPTED + 15] = planet
                memory[0xBA5B] = 2
                pc = run(0x8195, {0x81B6, 0x81D2, 0x81E8}, IX=ACCEPTED, DE=0x4B38, BC=0x4439)
                expected = 0x81E8 if first == 0x4BFF else 0x81B6 if (first, second, planet) == (0x4B38, 0x4439, 2) else 0x81D2
                assert pc == expected and cpu.registers[SP] == 0x5FFE
                key_cases += 1

    # Проверка срока сравнивает второе слово после любого первого без заёма.
    clock_values = (0, 0x0001, 0x1299, 0x1300, 0x9999)
    deadline_cases = 0
    memory[0x5FFE:0x6000] = bytes.fromhex('FF3F')
    for days in clock_values:
        for current_days in clock_values:
            for smaller_time in clock_values:
                for current_time in clock_values:
                    word(ACCEPTED + 4, days)
                    word(ACCEPTED + 6, smaller_time)
                    word(0xBA4F, current_days)
                    word(0xBA51, current_time)
                    run(0x8221, {0x3FFF}, IX=ACCEPTED, DE=0x2198)
                    assert bool(cpu.registers[F] & 1) == (days < current_days or smaller_time < current_time)
                    assert cpu.registers[SP] == 0x6000
                    pc = run(0x9E31, {0x9E56, 0x9E59}, IX=ACCEPTED)
                    assert (pc == 0x9E56) == ((days, smaller_time) <= (current_days, current_time))
                    assert cpu.registers[SP] == 0x5FFE
                    deadline_cases += 1

    # При 40-м вызове младшие четыре десятичные цифры времени увеличиваются как одно слово.
    clock_cases = 0
    compared_station_ticks = 0
    for count in (0, 38, 39):
        for day in (0, 1, 1299, 9999):
            for time in (0, 59, 959, 2359, 9998, 9999):
                memory[0x9A0B] = count
                word(0xBA4F, int(str(day), 16))
                word(0xBA51, int(str(time), 16))
                pc = run(0x9A0A, {0x9A38, 0x3FFF})
                tick = count == 39
                assert pc == (0x9A38 if tick else 0x3FFF)
                assert memory[0x9A0B] == (count + 1) % 40
                expected_time = (time + tick) % 10000
                expected_day = (day + (time + tick) // 10000) % 10000
                clock = int(str(expected_day), 16).to_bytes(2, 'little')
                clock += int(str(expected_time), 16).to_bytes(2, 'little')
                assert memory[0xBA4F:0xBA53] == clock
                if tick:
                    old_order = int(str(day), 16).to_bytes(2, 'little')
                    old_order += int(str(time), 16).to_bytes(2, 'little')
                    memory[0x983B:0x983F] = old_order[:2] + old_order[2:][::-1]
                    memory[0x9B8A:0x9B8A + len(station_tick)] = station_tick
                    memory[0x7E99:0x7E99 + len(flight_order)] = flight_order
                    run(0x9B8A, {0x9B8A + len(station_tick)})
                    run(0x7E99, {0x7E99 + len(flight_order)})
                    assert memory[0x983B:0x983F] == clock
                    compared_station_ticks += 1
                clock_cases += 1

    # Исходное меню копирует ровно шестнадцать байтов предложения в первую пустую позицию.
    acceptance_cases = 0
    populated = bytes.fromhex('38 4B 39 44 00 01 00 12 99 00 99 59 64 00 05 02')
    for selection in range(10):
        for first_empty in range(5):
            for capacity in (14, 15):
                memory[:] = original
                for slot in range(first_empty):
                    start = ACCEPTED + slot * 16
                    memory[start:start + 16] = populated
                offer = AVAILABLE + 16 * selection
                memory[offer:offer + 16] = populated
                memory[0xBA62:0xBA64] = bytes((10, capacity))
                expected_orders = bytearray(memory[ACCEPTED:ACCEPTED + 64])
                expected_offer = populated
                accepted = first_empty < 4 and capacity == 15
                if accepted:
                    start = first_empty * 16
                    expected_orders[start:start + 16] = populated
                    expected_offer = b'\xFF' + populated[1:5] + b'\x00' + populated[6:]
                pc = run(0x9E6F, {0x9EA9, 0x9EBD}, AF=selection << 8)
                assert pc == (0x9EA9 if accepted else 0x9EBD)
                assert memory[ACCEPTED:ACCEPTED + 64] == expected_orders
                assert memory[offer:offer + 16] == expected_offer and cpu.registers[SP] == 0x5FFE
                acceptance_cases += 1
    with ZipFile(archive_path) as archive:
        bank = unpack(archive.read('AWAKEN_D.SCL'), 0x2C633)
    bank_memory = bytearray(0x10000)
    bank_memory[0xC000:0xC000 + len(bank)] = bank
    row_displays = [
        check_display_loop(original[:], 0x9DF0, 0x9EC3, ACCEPTED, (0xE6FB, 0xE6F8), (0xAF0C, 0xAF0D),
                           (0xAF0A, 0xB330, 0xB289, 0xE6F7, 0xE0C4, 0xB26A, 0xDA85)),
        check_display_loop(bank_memory, 0xC9CE, 0xF519, 0xC08B, (0xDF43, 0xDF40), (0xDC03, 0xDC04),
                           (0xDC01, 0xF392, 0xF5CD, 0xDF3F, 0xD685, 0xF373, 0xD061)),
    ]
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                scl_sha256=sha256(scl).hexdigest(), STAT_C_sha256=sha256(data).hexdigest(),
                packed_offset=PACKED, origin=ORIGIN, accepted_start=ACCEPTED, available_start=AVAILABLE,
                accepted_empty_record_matches_current_disks=True,
                instruction_spans={hex(pc): raw for pc, raw in spans.items()},
                expiry_machine_pattern_found_in_STAT_C_only_relative_to_raw_original=True,
                archive_machine_forms=inspect_delivery_machine_forms(expiry_pattern),
                archived_row_displays=row_displays,
                key_cases=key_cases, deadline_cases=deadline_cases, proposal_refresh_cases=deadline_cases,
                clock_cases=clock_cases, acceptance_cases=acceptance_cases,
                current_clock_tick_and_flight_swap_cases=compared_station_ticks,
                common_clock_and_location_initial_bytes=station[0x383B:0x3843].hex(),
                archived_TIME_source=check_archived_time_source(),
                archived_offer_sector_domain=check_offer_sector_domain(original),
                demo_delivery_map=check_delivery_map(original),
                banked_delivery_lookup=check_banked_order_lookup(original),
                current_ACTION_delivery_consumer_established=False, native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    result = verify()
    report = ROOT / 'Tools/Disasm/Reports/ArchivedDeliveryOrderVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    total = sum(result[key] for key in ('key_cases', 'deadline_cases', 'proposal_refresh_cases',
                                         'clock_cases', 'acceptance_cases'))
    display_total = sum(len(variant['scenarios']) for variant in result['archived_row_displays'])
    print(f'Проверено {total} сценариев доставки и счётчика STAT.C, {display_total} обхода строк')
