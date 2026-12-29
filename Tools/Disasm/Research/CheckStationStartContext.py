"""Полный запуск до последнего JP, независимые таблицы и конечный CPU-контекст.

Документация: ../../../Docs/StationBootstrap.md#передача-в-основной-цикл-станции
Записи загрузчика: ../../../Docs/StationBootstrap.md#записи-загрузчика-в-операнды-станции
"""
import json
from hashlib import sha256
from pathlib import Path

from CheckStationFlightCycle import payload, DISK, ENTRIES
from CheckMapViewCenter import reference
from PackedResourceCodec import decode
from TraceFlight import ROOT, PC, SP, A, B, C, D, E, F, H, L, Memory, Ports, Simulator, main as trace
from skoolkit.simutils import get_registers


# писатель, адрес операнда, исходная команда Station до её настройки
STATION_OPERANDS = (
    (0x400F, 0x9E78, '3e00'), (0x41B4, 0x9CA6, '21def3'),
    (0x41EB, 0x66CF, '1600'), (0x41F0, 0x66D1, '3e00'),
    (0x41F5, 0x6501, '0608'), (0x41FA, 0x66CD, '1e01'),
    (0x4200, 0x6550, '110000'), (0x4206, 0x64B3, '110000'),
    (0x421A, 0x6639, '3e00'), (0x423B, 0x65A8, '3e00'),
    (0x423F, 0x9CAA, '3e00'), (0x42A6, 0x9B62, 'fe00'),
)

# прежние команды #6300 уже исполнились, последнее слово перекрывает начало LDIR
RETIRED_BOOT = (
    (0x41E6, 0x6307, '01ff02'), (0x428C, 0x6304, '110158'), (0x42AC, 0x6309, '75edb0'),
)


def direct_writes(original):
    # проверка прямых LD по исходным командам двух областей, без реестра самомодификации
    reports = ROOT / 'Tools/Disasm/Reports'
    flow = json.loads((reports / 'ControlFlow.json').read_bytes())
    code = {group['name']: {row['address']: row for row in group['instructions']}
            for group in flow if group['name'] in ('StationBoot', 'Station')}
    base = ENTRIES[4]['offset']
    assert sha256(DISK).hexdigest() == json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())['sha256']
    assert original == DISK[base:base + len(original)]
    occupied = {pc + n for region in code.values() for pc, row in region.items()
                for n in range(len(bytes.fromhex(row['hex'])))}
    found = set()
    banked = {}
    for pc, row in code['StationBoot'].items():
        raw = bytes.fromhex(row['hex'])
        # проверка физического источника каждой команды до и после переноса на экран
        offset = pc - 0x6000 if pc >= 0x6300 else 0x319 + pc - 0x4000
        assert row['slot'] == 4 and row['offset'] == offset
        assert original[offset:offset + len(raw)] == raw
        if raw[0] in (0x22, 0x32) or raw[:2].hex() in ('dd22', 'fd22', 'ed43', 'ed53', 'ed63', 'ed73'):
            address = int.from_bytes(raw[-2:], 'little')
            size = 1 if raw[0] == 0x32 else 2
            if occupied.intersection(range(address, address + size)):
                if address >= 0xC000:
                    # адреса #C2xx имеют код в странице 0, запуск настраивает D3D в странице 4
                    assert 0x40E3 <= pc <= 0x4104 and 0xC200 <= address <= 0xC21C
                    banked[pc] = address
                else:
                    found.add((pc, address))
    assert len(banked) == 11
    assert found == {(pc, target) for pc, target, _ in STATION_OPERANDS + RETIRED_BOOT}

    stores = {}
    for writer, target, expected_hex in STATION_OPERANDS + RETIRED_BOOT:
        # для ядра #6322..#7F8B физический источник находится выше на #02AC
        retired = target < 0x6322
        region = code['StationBoot' if retired else 'Station']
        start = target if target == 0x6309 else target - 1
        offset = start - 0x6000 + (0x2AC if 0x6322 <= start < 0x7F8C else 0)
        row = region[start]
        assert row['slot'] == 4 and row['offset'] == offset
        raw = bytes.fromhex(row['hex'])
        if target == 0x6309:
            assert raw == b'\x75' and region[0x630A]['hex'].lower() == 'edb0'
            raw += bytes.fromhex(region[0x630A]['hex'])
        assert raw.hex() == expected_hex and original[offset:offset + len(raw)] == raw
        size = 2 if retired else len(raw) - 1
        instruction = code['StationBoot'][writer]
        assert bytes.fromhex(instruction['hex']) == bytes((0x32 if size == 1 else 0x22,)) + target.to_bytes(2, 'little')
        # адрес на диске указывает на первый изменяемый байт, для #6309 это сам код операции
        target_offset = offset + target - start
        stores[writer] = dict(writer=writer, writer_hex=instruction['hex'],
            writer_disk_offset=base + instruction['offset'], target=target, size=size,
            target_bank=5 if target < 0x8000 else 2, target_disk_offset=base + target_offset,
            target_instruction=start, original_code_hex=expected_hex,
            before=int.from_bytes(original[target_offset:target_offset + size], 'little'),
            after_by_initial_R=[])
    return dict(sorted(stores.items())), banked


class StartMemory(Memory):
    registers = None

    def begin(self, registers, stores):
        # конец переноса ядра, до самой первой записи проверяем код по рабочим адресам
        assert self.registers is None
        self.registers = registers
        self.watched = set()
        self.events = []
        for store in stores.values():
            start = store['target_instruction']
            code = bytes.fromhex(store['original_code_hex'])
            assert bytes(self[start + i] for i in range(len(code))) == code
            target = store['target']
            assert self.memory[target // 0x4000] is self.banks[store['target_bank']]
            self.watched.update(range(target, target + store['size']))

    def __setitem__(self, address, value):
        # регистрация самой записи сохраняет и случаи, когда новое значение равно прежнему
        if self.registers is not None and address in self.watched:
            writer = self.registers[PC]
            opcode = bytes(self[writer + i] for i in range(3))
            self.events.append((writer, opcode, address, self[address], value))
        super().__setitem__(address, value)

    def check_writes(self, stores, expected):
        # проверка порядка, единственности каждой записи и фактических байтов команды писателя
        wanted = []
        assert expected.keys() == stores.keys()
        for pc, store in stores.items():
            target, size = store['target'], store['size']
            old = store['before'].to_bytes(size, 'little')
            new = expected[pc].to_bytes(size, 'little')
            wanted.extend((pc, bytes.fromhex(store['writer_hex']), target + i, old[i], new[i])
                          for i in range(size))
            actual = bytes(self[target + i] for i in range(size))
            assert actual == new
            store['after_by_initial_R'].append(int.from_bytes(actual, 'little'))
        assert self.events == wanted


class Finished(Exception):
    pass


class StartCPU(Simulator):
    def accept_interrupt(self,registers,memory,prev_pc):
        accepted = super().accept_interrupt(registers,memory,prev_pc)
        if accepted:
            self.accepted_interrupts.append(prev_pc)
        return accepted


class DevicePorts(Ports):
    def __init__(self,memory,joystick,mouse_x,mouse_y):
        super().__init__(memory)
        self.values = {0x021F:joystick,0xFBDF:mouse_x,0xFFDF:mouse_y}
        self.reads = []

    def read_port(self,registers,port):
        if port in self.values:
            value = self.values[port]
            self.reads.append((port,value))
            return value
        return super().read_port(registers,port)


def main(report_name='StationStartContextVerification.json'):
    original = payload(4)
    assert (ROOT/'Tools/Disasm/Extracted/Active/04_STATIONF.C.bin').read_bytes()==original
    stores, banked = direct_writes(original)
    records = []
    for offset in range(0x90FD,len(original)-15,16):
        row = original[offset:offset+16]
        if row[0]==0x80:
            marker = 0x6000+offset
            break
        records.append((0x6000+offset,row))
    else:
        raise AssertionError('Не найден исходный ограничитель интерфейса')
    patches = {}
    for index,(_,row) in enumerate(records):
        handler = int.from_bytes(row[12:14],'little')
        patches[handler+1],patches[handler+2] = index,0
    map_index = patches[0x6DA9]
    map_row = records[map_index][1]
    size_word = (((((map_row[11]-3)&255)<<8)|((map_row[10]-2)&255))*8)&65535
    width,height = size_word&255,size_word>>8
    first = int.from_bytes(original[0x383F:0x3841],'little')
    second = int.from_bytes(original[0x3841:0x3843],'little')
    x=(first&255)*256+(second&255)
    y=(first>>8)*256+(second>>8)
    origin_x,origin_y,flags = reference(x,y,width,height)
    expected_de = (origin_y&255)*256+(origin_x&255)
    expected_bc = 0xFF00|(-(height>>1)&255)
    profiles = []
    backdrop_indices = set()
    screens = [row for row in json.loads((ROOT/'Tools/Disasm/Reports/Screens.json').read_text(encoding='utf-8')) if row['slot']==9]
    for seed in range(16):
        joystick = 1 if seed&1 else 0
        mouse_x = 255 if seed&2 else 254
        mouse_y = 255 if seed&4 else 253
        memory = StartMemory(out7ffd=0x10)
        for index,value in enumerate(original):
            memory[0x6000+index] = value
        cpu = StartCPU(memory,config={'fast_ldir':False,'fast_djnz':False})
        cpu.accepted_interrupts = []
        initial = get_registers(dict(PC=0x6300,SP=0x5FFF,IY=0x5C3A,R=seed,
            **{'^AF':0xA55A,'^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC}),None,False)
        cpu.registers[:] = initial
        ports = DevicePorts(memory,joystick,mouse_x,mouse_y)
        backdrop = []
        d3d_stores = []
        def observe(frame,ram,registers):
            if registers[PC]==0x400B:
                ram.begin(registers, stores)
            if registers[PC] in banked:
                # проверка физической страницы при совпадении адреса с кодом станции
                assert ram.o7ffd & 7 == 4 and ram.memory[3] is ram.banks[4]
                d3d_stores.append(registers[PC])
            if registers[PC]==0x413E:
                backdrop.append(registers[A]&15)
            if registers[PC]==0x42B2:
                raise Finished
        try:
            trace(['--region','station','--frames','1'],boot_simulator=cpu,
                  ports_factory=lambda _:ports,instruction_observer=observe,save_reports=False)
        except Finished:
            pass
        else:
            raise AssertionError((seed,'Не достигнут последний JP загрузчика'))
        assert bytes(memory[0x42B2+i] for i in range(3))==bytes.fromhex('c3599a')
        assert d3d_stores == sorted(banked)
        # Проверка конечного перехода отдельно, без принятия IRQ после EI.
        cpu.run()
        r = cpu.registers
        assert not cpu.accepted_interrupts
        assert (r[PC],r[SP],r[14],r[26],r[27],memory.o7ffd)==(0x9A59,0x5FFF,0x80,1,2,0x10)
        assert r[13]==initial[13] and memory[0x6306]==0x10
        assert r[:8]==[original[0x39B3],flags,expected_bc>>8,expected_bc&255,expected_de>>8,expected_de&255,0x99,0x3D],(seed,r[:8])
        # Проверка реального слова курсора после переиспользования области начального bootstrap.
        assert bytes(memory[a] for a in (0x6309,0x630A))==b'\x3D\x99'
        assert len(backdrop)==1
        screen = screens[backdrop[0]]
        start = ENTRIES[9]['offset']+screen['offset']
        decoded = decode(DISK[start:start+screen['packed_size']])
        tail_word = decoded['final_tail_word']
        alternate = initial[16:18]+[0,decoded['final_output_count_low'],tail_word>>8,tail_word&255,0x27,0x58]
        assert r[8]*256+r[9]==marker and r[10:12]==initial[10:12] and r[16:24]==alternate,(seed,hex(marker),list(r[8:12]),list(r[16:24]),alternate)
        # Проверка распакованного фона и пяти заменённых атрибутов, DAFC записывается дважды.
        expected_backdrop = bytearray(decoded['data'])
        assert len(expected_backdrop)==6912
        expected_backdrop[-5:] = bytes([0x38])*5
        assert bytes(memory.banks[3][:6912])==expected_backdrop
        # Проверка четырёх загруженных модулей вместе с их физическими секторными хвостами.
        for slot,bank,offset in ((7,1,0),(8,7,0x1B00),(5,6,0),(6,4,0)):
            item = ENTRIES[slot]
            expected_module = bytearray(DISK[item['offset']:item['offset']+item['allocated_length']])
            if slot==6:
                for address,size,value in ((0x200,2,0),(0x202,1,0),(0x20E,2,0),(0x212,2,0),
                    (0x218,2,0),(0x21A,2,0),(0x210,2,0),(0x216,2,0),
                    (0x20C,2,0x7FFF),(0x214,2,0x7FFF),(0x21C,2,0x7FFF)):
                    expected_module[address:address+size] = value.to_bytes(size,'little')
            assert bytes(memory.banks[bank][offset:offset+len(expected_module)])==expected_module,(seed,slot)
        # Проверка собственных экранных таблиц и исходных границ интерфейса.
        assert bytes(memory[0x8000+i] for i in range(257))==bytes([0x81])*257
        assert bytes(memory[0x8181+i] for i in range(3))==bytes.fromhex('c3ea9a')
        addresses=[0x4000|((line&7)<<8)|((line&0x38)<<2)|((line&0xC0)<<5) for line in range(256)]
        assert bytes(memory[0x8200+i] for i in range(256))==bytes(address>>8 for address in addresses)
        assert bytes(memory[0x8300+i] for i in range(256))==bytes(address&255 for address in addresses)
        assert bytes(memory[0x8400+i] for i in range(256))==bytes(i>>3 for i in range(256))
        for address,row in records:
            assert bytes(memory[address+i] for i in range(4))==row[8:12]
        assert all(memory[address]==value for address,value in patches.items())
        assert (memory[0x6304],memory[0x6305])==(width,height)
        assert memory[0x6639]==int(bool(joystick&31))&(~(original[0x39B0]&127)&255)
        assert memory[0x65A8]==int(mouse_x==255 and mouse_y==255)&(~(original[0x39AE]&127)&255)
        assert memory[0x9B62]==original[0x39B3] and memory[0x6309]+256*memory[0x630A]==0x993D
        # целевые значения задают исходные настройки, размеры карты и результаты проб устройств
        memory.check_writes(stores, {
            0x400F: 0, 0x41B4: 0xF3DE, 0x41E6: 0, 0x41EB: 0xBF, 0x41F0: 0xFF,
            0x41F5: 8, 0x41FA: 2, 0x4200: 0, 0x4206: 0x6000,
            0x421A: int(bool(joystick & 31)) & ~(original[0x39B0] & 127),
            0x423B: int(mouse_x == 255 and mouse_y == 255) & ~(original[0x39AE] & 127),
            0x423F: 0, 0x428C: size_word, 0x42A6: original[0x39B3], 0x42AC: 0x993D,
        })
        assert ports.reads==[(0x021F,joystick),(0xFBDF,mouse_x),(0xFFDF,mouse_y)],(seed,ports.reads)
        assert len(backdrop)==1
        backdrop_indices.update(backdrop)
        profiles.append(dict(initial_R=seed,backdrop=backdrop[0],device_ports=ports.reads,
            final_AF=r[A]*256+r[F],final_BC=expected_bc,final_DE=expected_de,final_HL=0x993D,
            final_alternate_pairs=[r[i]*256+r[i+1] for i in (22,20,18,16)],
            final_IX=marker,final_IY=r[10]*256+r[11],final_SP=r[SP]))
    assert backdrop_indices==set(range(16))
    assert all(len(store['after_by_initial_R']) == 16 for store in stores.values())
    report = dict(passed=True,total_cases=len(profiles),profiles=profiles,
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=sha256(DISK).hexdigest(),
        station_operand_writes=[stores[pc] for pc, _, _ in STATION_OPERANDS],
        retired_boot_writes=[stores[pc] for pc, _, _ in RETIRED_BOOT],
        direct_writes_observed_from=0x400B, every_target_byte_written_once_per_profile=True,
        unchanged_byte_writes_included=True, initial_opcodes_and_disk_offsets_verified=True,
        D3D_bank4_overlapping_station_bank0_writers=sorted(banked),
        secondary_cursor_word_address=0x6309,secondary_cursor_word_value=0x993D,
        secondary_cursor_RAM_word_compared_in_every_profile=True,
        original_interface_records=len(records),all_16_backdrops_observed=True,
        all_8_binary_device_predicate_combinations=True,
        map_dimensions=[width,height],map_origin=[origin_x,origin_y],
        four_loaded_modules_and_allocated_suffixes_compared=True,
        decoded_backdrop_except_five_replaced_attributes_compared=True,
        own_IM2_and_screen_tables_compared=True,restored_geometry_and_handler_indices_compared=True,
        final_registers_except_R_T_compared=True,final_I=0x80,final_IM=2,final_IFF=1,
        original_station_boot_executed=True,TRDOS_calls_substituted=True,
        initial_station_RAM_and_entry_prepared=True,independent_full_RAM_comparison=False,
        all_saved_settings_or_input_states_exhausted=False,IRQ_executed=False,
        assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports'/report_name).write_text(
        json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:value for key,value in report.items()
                      if key not in ('profiles','station_operand_writes','retired_boot_writes')},indent=2))


if __name__=='__main__':
    main()
