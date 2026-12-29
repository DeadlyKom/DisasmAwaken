"""Исходный загрузчик, разбиение и растровый цикл scene1po из свободных секторов."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from CheckAwakenBasicRun import BasicReadPorts, model_rom_context
from CheckBankStripArchiveConsumer import ArchivePorts, ExtendedMemory
from CheckControlsLegacySectorRead import run_with_rom
from CheckInsetFrame import bitmap_address
from CheckStationFlightCycle import DISK, ENTRIES, payload, put, run_to
from TraceFlight import A, C, H, L, PC, SP, ROOT, Simulator
from skoolkit.simutils import get_registers


FIXED_OFFSET = 0x8B100
SLOT = 30
RETURN_SENTINEL = 0x3FFF
ROW_BYTES = 92
HEIGHT = 203
INPUT = 0x7700


class SceneArchiveMemory(ExtendedMemory):
    scratch_writes = None
    background_reads = None
    contract_writes = None

    def __getitem__(self, address):
        if self.background_reads is not None and isinstance(address, int) and address >= INPUT:
            self.background_reads.append(address)
        return super().__getitem__(address)

    def __setitem__(self, address, value):
        if self.scratch_writes is not None and 0x5D25 <= address < 0x5E25:
            self.scratch_writes.append((address, value))
        if self.contract_writes is not None:
            assert isinstance(address,int)
            self.contract_writes.append((address,value))
        super().__setitem__(address, value)


def start_call(cpu, address, *, stack=0x5BFC, **pairs):
    cpu.registers[:] = get_registers(dict(pairs, PC=address, SP=stack), None, False)
    put(cpu.memory, stack, RETURN_SENTINEL.to_bytes(2, 'little'))


def viewport_source_read_counts():
    """Кратность чтения байтов ресурса по пересечениям диапазонов X и Y."""
    counts = {}
    for row in range(HEIGHT):
        first_y = max(0, row - 191)
        last_y = min(11, row)
        row_views = last_y - first_y + 1
        gap_views = max(0, min(last_y, row - 167) - max(first_y, row - 176) + 1)
        for column in range(90):
            full_views = min(58, column) - max(0, column - 31) + 1
            gap_columns = max(0, min(58, column - 15) - max(0, column - 16) + 1)
            counts[INPUT + row * ROW_BYTES + column] = (
                (row_views - gap_views) * full_views + gap_views * gap_columns)
    return counts


def check_background(cpu, ports, raw, *, verify_contract=False, selector_mode=0, before_step=None):
    """Сверяет полный вывод 4974 по раскладке ULA и исходным строкам ресурса."""
    assert selector_mode in (0, 1, 2)
    assert verify_contract or selector_mode == 0
    memory = cpu.memory
    assert (memory[0x4A4F], memory[0x4A53]) == (58, 11)
    initial_bitmap = bytes((index * 37 + 91) & 255 for index in range(6912))
    rows = [(y, 0, 32) for y in range(191, 24, -1)]
    rows += [(y, 0, 32) for y in range(14, -1, -1)]
    rows += [(y, 15, 2) for y in range(24, 14, -1)]
    counts = sum(width for _, _, width in rows)
    assert counts == 5844
    addresses_read = set()
    if verify_contract:
        observed_source_reads = Counter()
        from Analyze import decoder
        from CheckArchiveEngineSource import ARCHIVE,ORIGIN,compare_source
        engine=(ARCHIVE/'46_ENGINE.C.sectors.bin').read_bytes()
        assert engine==DISK[FIXED_OFFSET:FIXED_OFFSET+0x1100]
        assert compare_source(engine)==(1325,653)
        image=bytearray(65536);image[ORIGIN:ORIGIN+len(engine)]=engine
        own_instructions=decoder(image).disassemble(0x4974,0x4A00,'h')
        own_counts={row.address:(18 if row.address in (0x4999,0x499A,0x499C) else
            20 if 0x498D<=row.address<=0x499F else 8 if 0x49E7<=row.address<=0x49F6 else 1)
            for row in own_instructions}
        own_m1=sum(own_counts[row.address]*(2 if row.bytes[0] in (0xCB,0xED,0xDD,0xFD) else 1)
                   for row in own_instructions)
        assert own_m1==424
        own_t=0
        # Базовые такты собственного тела, включая два переноса в переходах между группами.
        for row in own_instructions:
            pc,op=row.address,row.operation
            if pc in (0x4997,0x499F,0x49F6):
                own_t+={0x4997:2*12+18*7,0x499F:19*12+7,0x49F6:7*12+7}[pc]
                continue
            if op.startswith('CALL '):cost=17
            elif op in ("EX AF,AF'",'LD A,E','LD E,A','LD A,D','LD D,A','DEC A','DEC D'):cost=4
            elif op in ('LD A,(HL)','LD (DE),A'):cost=7
            elif op.startswith(('LD A,#','LD C,#','SUB #','ADD A,#')):cost=7
            elif op.startswith(('LD DE,(#','LD BC,(#')):cost=20
            elif op.startswith('LD A,(#'):cost=13
            elif op.startswith(('LD (#','LD HL,(#')):cost=16
            elif op.startswith(('LD DE,#','LD BC,#')):cost=10
            elif op.startswith('ADD HL,'):cost=11
            elif op.startswith(('SLA ','RL ')):cost=8
            elif op=='LDI':cost=16
            elif op in ('DEC HL','DEC DE'):cost=6
            elif op=='RET':cost=10
            else:raise AssertionError(('Не учтены такты',pc,op))
            own_t+=own_counts[pc]*cost
        assert own_t==3047
        m1_values=set();t_values=set();final_flags=set();min_stack=65536
    for y in range(12):
        for x in range(59):
            memory.banks[7][:6912] = initial_bitmap
            memory[0x4A55] = y
            put(memory, 0x4A57, (INPUT + x).to_bytes(2, 'little'))
            wanted = bytearray(initial_bitmap)
            reads = []
            for line, column, width in rows:
                source = (y + 191 - line) * ROW_BYTES + x + column
                destination = bitmap_address(line) - 0x4000 + column
                wanted[destination:destination + width] = raw[source:source + width]
                reads.extend(range(INPUT + source, INPUT + source + width))
            start_call(cpu, 0x4974)
            if verify_contract:
                r=cpu.registers
                for index in (*range(8,12),*range(16,24)):r[index]=(index*73+x*17+y*5)&255
                r[0:4]=[(x*73)&255,(y*29)&255,(x*37)&255,(y*53)&255]
                r[14]=(x+y)&255;r[15]=((59*y+x)*73)&255;r[26]=(x+y)&1;r[27]=(x+y)%3
                initial=r.copy();pc_counts=Counter();measured_m1=0
            ports.pages.clear()
            memory.background_reads = []
            if verify_contract:
                memory.contract_writes=[]
                for _ in range(20000):
                    if r[PC]==RETURN_SENTINEL:break
                    if before_step is not None:before_step(cpu)
                    pc=r[PC];opcode=memory[pc]
                    pc_counts[pc]+=1
                    measured_m1+=2 if opcode in (0xCB,0xED,0xDD,0xFD) else 1
                    cpu.run();min_stack=min(min_stack,r[SP])
                else:raise AssertionError(('Нет возврата ShowViewport',x,y))
                writes=memory.contract_writes;memory.contract_writes=None
                assert {pc:count for pc,count in pc_counts.items() if pc in own_counts}==own_counts
                assert len(writes)==(6263,6265,6271)[selector_mode]
                bottom=0x5BFC-(4,6,10)[selector_mode]
                stack_counts=Counter(address for address,_ in writes if bottom<=address<0x5BFC)
                expected_stack=Counter({0x5BF8:183,0x5BF9:183,0x5BFA:25,0x5BFB:25})
                if selector_mode==1:expected_stack.update({0x5BF6:1,0x5BF7:1})
                if selector_mode==2:expected_stack.update({0x5BF6:1,0x5BF7:1,0x5BF4:2,0x5BF5:2,0x5BF2:1,0x5BF3:1})
                assert stack_counts==expected_stack
                assert sum(0xC000<=address<0xD800 for address,_ in writes)==5844
                assert Counter(address for address,_ in writes if address<bottom)==Counter({0x5012:1,0x4A5A:1,0x4A5B:1})
                assert all(bottom<=address<0x5BFC or address in (0x5012,0x4A5A,0x4A5B) or
                           0xC000<=address<0xD800 for address,_ in writes)
                first=INPUT+y*ROW_BYTES+x
                last=raw[(y+176)*ROW_BYTES+x+16]
                expected_f=0x44|(last&8)|((last&2)<<4)
                assert (r[H]*256+r[L],r[4]*256+r[5],r[2]*256+r[3],r[0],r[1],r[16],r[17])==(
                    first+176*ROW_BYTES+17,0xC731,90,0,expected_f,0xC7,0x90),(x,y,r[:8],r[16:18])
                for index in (*range(8,12),14,*range(18,24),26,27):assert r[index]==initial[index]
                assert int.from_bytes(bytes(memory[0x4A5A:0x4A5C]),'little')==first+167*ROW_BYTES
                assert memory[0x5012]==7
                assert bytes(memory[0x5BF8:0x5BFC])==bytes.fromhex('00C0CC49')
                if selector_mode==1:
                    assert bytes(memory[0x5BF6:0x5BF8])==bytes((initial[1],7))
                if selector_mode==2:
                    assert bytes(memory[0x5BF2:0x5BF8])==bytes((0x53,0x2A,0xFC,0x4F,initial[L],initial[H]))
                expected_m1=own_m1+12945+67+y.bit_count()+(21,18,29)[selector_mode]
                expected_t=own_t+104583+414+6*y.bit_count()+(137,148,246)[selector_mode]
                assert measured_m1==expected_m1
                assert r[15]==((initial[15]&128)|((initial[15]+expected_m1)&127))
                assert r[25]-initial[25]==expected_t,(x,y,r[25]-initial[25])
                m1_values.add(measured_m1);t_values.add(expected_t);final_flags.add(expected_f)
            if memory.background_reads != reads:
                mismatch = next((i for i, (actual, expected) in enumerate(zip(memory.background_reads, reads))
                                 if actual != expected), min(len(memory.background_reads), len(reads)))
                raise AssertionError((x, y, mismatch, len(memory.background_reads), len(reads),
                                      [hex(address) for address in memory.background_reads[mismatch:mismatch + 4]],
                                      [hex(address) for address in reads[mismatch:mismatch + 4]]))
            if verify_contract:
                observed_source_reads.update(memory.background_reads)
            memory.background_reads = None
            assert memory.banks[7][:6912] == wanted, (x, y)
            assert ports.pages == [0x1F] and cpu.registers[SP] == 0x5BFE
            addresses_read.update(reads)
    assert addresses_read == {INPUT + row * ROW_BYTES + column
                              for row in range(HEIGHT) for column in range(90)}
    result=dict(profiles=59 * 12, written_bitmap_bytes_per_profile=counts,
                fixed_source_first=min(addresses_read), fixed_source_last=max(addresses_read),
                distinct_source_bytes=len(addresses_read), all_reads_in_fixed_ram=True,
                source_row_visible_bytes=90, source_row_trailing_bytes_not_read=2,
                copied_page_13_or_14_read=False, intermediate_rows=[15, 24],
                intermediate_columns=[15, 16], untouched_bitmap_and_attributes_compared=True)
    if verify_contract:
        assert min_stack==0x5BFC-(4,6,10)[selector_mode]
        expected_source_reads = viewport_source_read_counts()
        assert observed_source_reads == expected_source_reads
        assert sum(observed_source_reads.values()) == 708 * 5844 and min(observed_source_reads.values()) == 1
        result['source_read_coverage'] = dict(
            multiplicity_by_independent_interval_formula=True, visible_bytes_each_row=90, rows=HEIGHT,
            total_reads=sum(observed_source_reads.values()),
            reads_per_byte=[min(observed_source_reads.values()),max(observed_source_reads.values())],
            first_row_reads=sum(observed_source_reads[INPUT + column] for column in range(90)),
            last_row_reads=sum(observed_source_reads[INPUT + (HEIGHT-1)*ROW_BYTES + column] for column in range(90)))
        result['contract']=dict(passed=True,own_original_bytes_checked=0x8C,
            own_M1=own_m1,own_base_T=own_t,own_PC_multiplicity_checked=True,
            exact_registers_AF_AFprime_SP_R_and_base_T_checked=True,
            memory_write_count_per_call=(6263,6265,6271)[selector_mode],bitmap_writes=5844,stack_writes=(416,418,424)[selector_mode],
            scene_and_page_state_writes=3,max_stack_depth=(4,6,10)[selector_mode],
            observed_M1_values=sorted(m1_values),observed_base_T_values=sorted(t_values),
            observed_final_F_values=sorted(final_flags),selector=('Pentagon','Scorpion','ATM-2')[selector_mode],
            M1_formula=f'{(13457,13454,13465)[selector_mode]}+popcount(ViewY)',
            base_T_formula=f'{(108181,108192,108290)[selector_mode]}+6*popcount(ViewY)')
    return result


def exercise(include_sector_tail, rom_profile=None, *, check_full_background=False, verify_background_contract=False):
    raw = payload(SLOT)
    entry = ENTRIES[SLOT]
    assert len(raw) == ROW_BYTES * HEIGHT and entry['length'] == len(raw)
    sectors = DISK[entry['offset']:entry['offset'] + 0x4900]
    data = sectors if include_sector_tail else raw
    memory = SceneArchiveMemory()
    put(memory, 0x4000, DISK[FIXED_OFFSET:FIXED_OFFSET + 0x1100])
    assert int.from_bytes(memory[0x4A4B:0x4A4D], 'little') == ROW_BYTES
    assert int.from_bytes(memory[0x4A51:0x4A53], 'little') == HEIGHT
    assert bytes(memory[0x5018:0x501A]) == bytes.fromhex('B8 4F')
    put(memory, 0x4FB6, memory[0x5018:0x501A])
    cpu = Simulator(memory)
    memory.cpu = cpu
    ports = ArchivePorts(memory)
    cpu.set_tracer(ports)
    if rom_profile is not None:
        put(memory, 0x5C00, rom_profile[2])
        memory[0x5D06] = 9
        fixed_marker = bytes(range(0x91, 0x9D))
        put(memory, INPUT + len(raw), fixed_marker)
    start_call(cpu, 0x4916, IY=0x5C3A, stack=0x5FFD if rom_profile is not None else 0x5BFC)
    run_to(cpu, 0x3D13)
    key = bytes(memory[0x5CDD:0x5CE6])
    assert key == DISK[16 * SLOT:16 * SLOT + 9] == b'scene1pos'
    registers = cpu.registers
    assert (registers[A], registers[C], registers[H], registers[L]) == (255, 0x0E, 0x77, 0)
    file_reads = None
    if rom_profile is None:
        put(memory, INPUT, data)
        stack = registers[SP]
        registers[PC] = int.from_bytes(memory[stack:stack + 2], 'little')
        registers[SP] += 2
        assert registers[PC] == 0x492B
    else:
        basic, dos, _ = rom_profile
        disk_ports = BasicReadPorts(memory)
        cpu.set_tracer(disk_ports)

        def set_rom(image):
            memory.memory[0] = image

        set_rom(basic)
        memory.scratch_writes = []
        try:
            run_with_rom(cpu, basic, dos, set_rom, 0x492B)
        except AssertionError as error:
            raise AssertionError((hex(registers[PC]), disk_ports.attempts[-10:],
                                  disk_ports.read_destinations[-10:])) from error
        file_reads = [(sector, address) for sector, address in disk_ports.read_destinations if sector[0]]
        first = entry['offset'] // 256
        full_sectors, final_bytes = divmod(len(raw), 256)
        assert final_bytes == 244 and entry['sector_count'] == full_sectors + 1
        targets = [INPUT + 256 * i for i in range(full_sectors)] + [0x5D25]
        expected_reads = [(divmod(index, 16), address) for index, address in enumerate(targets, first)]
        assert file_reads == [((track, sector + 1), address) for (track, sector), address in expected_reads]
        assert bytes(memory[INPUT:INPUT + len(raw)]) == raw
        assert bytes(memory[INPUT + len(raw):0xC000]) == fixed_marker
        sector_writes = list(enumerate(sectors[-256:], 0x5D25))
        assert any(memory.scratch_writes[i:i + 256] == sector_writes
                   for i, (address, _) in enumerate(memory.scratch_writes) if address == 0x5D25)
        memory.scratch_writes = None
        cpu.set_tracer(ports)
    run_to(cpu, RETURN_SENTINEL)

    extra_fixed = bytes(memory[INPUT + len(raw):0xC000])
    old_page14 = bytes((index * 17 + 53) & 255 for index in range(0x4000))
    memory.banks[14][:] = old_page14
    start_call(cpu, 0x492D)
    run_to(cpu, RETURN_SENTINEL)
    assert ports.pages == [0x5D, 0x5E] and registers[SP] == 0x5BFE
    first = 178 * ROW_BYTES
    assert bytes(memory.banks[13][:first]) == raw[:first]
    assert not any(memory.banks[13][first:])
    second_start = 0x54
    second = raw[first:] + extra_fixed + old_page14[:80]
    wanted = bytearray(old_page14)
    wanted[second_start:second_start + len(second)] = second
    assert memory.banks[14] == wanted
    assert len(raw[first:]) == 25 * ROW_BYTES and len(second) == 26 * ROW_BYTES
    assert int.from_bytes(memory[0x4A44:0x4A46], 'little') == ROW_BYTES - 32
    assert int.from_bytes(memory[0x4A57:0x4A59], 'little') == INPUT + (90 - 32) // 2
    background = check_background(cpu, ports, raw,verify_contract=verify_background_contract) if check_full_background else None

    # Сверка окон, включая обе физические страницы и первую и последнюю строки.
    window_bytes = 0
    for row, count, column in ((0, 8, 29), (170, 8, 60), (178, 8, 0), (195, 8, 29)):
        page = 13 if row < 178 else 14
        source = 0xC000 + (row * ROW_BYTES if page == 13 else second_start + (row - 178) * ROW_BYTES) + column
        memory.out7ffd(0x50 + page - 8)
        screen = bytearray(memory[0x4000:0x5B00])
        # Окно не пересекает код, который исполняется по 4A00.
        dest = bitmap_address(95)
        for index in range(count):
            destination = bitmap_address(95 - index) - 0x4000
            begin = (row + index) * ROW_BYTES + column
            screen[destination:destination + 32] = raw[begin:begin + 32]
        start_call(cpu, 0x4A00, AF=count << 8, HL=source, DE=dest)
        run_to(cpu, RETURN_SENTINEL)
        assert bytes(memory[0x4000:0x5B00]) == screen, (row, count, column)
        window_bytes += count * 32

    return dict(file_key=key.decode('ascii'), sector_tail_supplied=include_sector_tail,
                loaded_bytes=len(data), initial_destination=INPUT, width_bytes=ROW_BYTES, height=HEIGHT,
                first_page=13, first_page_rows=178, second_page=14, second_page_start=second_start,
                second_page_rows=25, extra_fixed_bytes=len(extra_fixed), extra_bank_bytes=80,
                window_bytes_compared=window_bytes, trdos_substituted=rom_profile is None,
                physical_file_reads=file_reads, full_background=background)


def check_viewport_contract():
    """Pentagon, все окна и точные регистры, ../../../Docs/Scene1PixelPairs.md#полный-договор-вывода-окна."""
    profile=exercise(False,check_full_background=True,verify_background_contract=True)
    contract=profile['full_background']['contract']
    assert contract['passed'] and profile['full_background']['profiles']==708
    report=dict(passed=True,original_disk_sha256=hashlib.sha256(DISK).hexdigest(),
        profile=profile,selector='Pentagon',extended_memory_model=True,
        original_engine_and_structured_source_compared=True,
        scope='Все 708 штатных положений окна, исходные ShowViewport и помощники. Загрузка scene1po подменена, селектор Pentagon исполняется, экран и CPU-стек подготовлены. Нет IRQ/NMI, аппаратных задержек, полного игрового кадра и входа из активного Awaken.',
        assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ArchiveViewportContractVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(contract,ensure_ascii=False,indent=2));return report


def observe_last_source_row(cpu, expected, last_row_address):
    memory = cpu.memory
    original_bitmap = bytes((index * 37 + 91) & 255 for index in range(6912))
    screen_offset = bitmap_address(0) - 0x4000
    views = []
    # При верхних смещениях 10 и 11 окно заканчивается на строках 201 и 202.
    for y in (10, 11):
        for x in range(59):
            memory.banks[7][:6912] = original_bitmap
            memory[0x4A55] = y
            put(memory, 0x4A57, (INPUT + x).to_bytes(2, 'little'))
            start_call(cpu, 0x4974)
            memory.background_reads = []
            run_to(cpu, RETURN_SENTINEL)
            source = (y + 191) * ROW_BYTES + x
            addresses = [addr for addr in memory.background_reads if last_row_address <= addr < last_row_address + ROW_BYTES]
            memory.background_reads = None
            expected_reads = list(range(last_row_address + x, last_row_address + x + 32)) if y == 11 else []
            assert addresses == expected_reads, (x, y, addresses)
            screen = bytes(memory.banks[7][:6912])
            assert screen[screen_offset:screen_offset + 32] == expected[source:source + 32]
            assert cpu.registers[SP] == 0x5BFE and memory.o7ffd == 0x1F
            views.append((x, y, screen, addresses))
    return views


def check_scene_length_sources(rom_profile, *, verify_rendered_boundary=False):
    """Сопоставляет слово сцены и длину каталога на выводе исходного ROM-загрузчика."""
    basic, dos, sysvars = rom_profile
    raw = payload(SLOT)
    length_offset = 16 * SLOT + 11
    assert int.from_bytes(DISK[length_offset:length_offset + 2], 'little') == len(raw) == ROW_BYTES * HEIGHT
    short_length = len(raw) - ROW_BYTES
    assert len(raw) // 256 == short_length // 256
    short_disk = DISK[:length_offset] + short_length.to_bytes(2, 'little') + DISK[length_offset + 2:]
    retained_row = bytes(value ^ 255 for value in raw[-ROW_BYTES:])
    last_row_address = INPUT + short_length
    copied_last_row = 0x54 + (HEIGHT - 1 - 178) * ROW_BYTES
    profiles = []
    scenes = []

    def profile(source_rows, logical_length, disk):
        memory = SceneArchiveMemory()
        put(memory, 0x4000, DISK[FIXED_OFFSET:FIXED_OFFSET + 0x1100])
        put(memory, 0x4A51, source_rows.to_bytes(2, 'little'))
        put(memory, 0x4FB6, memory[0x5018:0x501A])
        put(memory, 0x5C00, sysvars)
        memory[0x5D06] = 9
        put(memory, last_row_address, retained_row)
        cpu = Simulator(memory)
        memory.cpu = cpu
        controller = BasicReadPorts(memory)
        controller.disk = disk
        cpu.set_tracer(controller)

        def set_rom(rom):
            memory.memory[0] = rom

        set_rom(basic)
        start_call(cpu, 0x4916, IY=0x5C3A, stack=0x5FFD)
        run_with_rom(cpu, basic, dos, set_rom, RETURN_SENTINEL)
        expected = raw if logical_length == len(raw) else raw[:short_length] + retained_row
        assert bytes(memory[INPUT:INPUT + len(raw)]) == expected
        ports = ArchivePorts(memory)
        cpu.set_tracer(ports)
        start_call(cpu, 0x492D)
        run_to(cpu, RETURN_SENTINEL)
        assert bytes(memory.banks[14][copied_last_row:copied_last_row + ROW_BYTES]) == expected[-ROW_BYTES:]
        assert ports.pages == [0x5D, 0x5E]
        assert bytes(memory[0x4A51:0x4A53]) == source_rows.to_bytes(2, 'little')
        snapshots = [bytearray(bank) for bank in memory.banks]
        snapshots[5][0xA51:0xA53] = bytes(2)
        profiles.append(dict(source_rows=source_rows, catalogue_length=logical_length,
                             sector_reads=controller.read_destinations,
                             final_row_sha256=hashlib.sha256(expected[-ROW_BYTES:]).hexdigest(),
                             banks_normalized_sha256=[hashlib.sha256(bank).hexdigest() for bank in snapshots]))
        if verify_rendered_boundary:
            state = tuple(cpu.registers), ports.pages.copy()
            rendered = observe_last_source_row(cpu, expected, last_row_address)
            scenes.append(rendered)
            if source_rows == HEIGHT and logical_length == len(raw):
                # Подмена только подготовленных расширенных копий, исходный растр остаётся в фиксированной RAM.
                copied = ((13, 0, 178 * ROW_BYTES), (14, 0x54, 0x54 + 26 * ROW_BYTES))
                for bank, start, end in copied:
                    assert bytes(memory.banks[bank][start:end]) == bytes(snapshots[bank][start:end])
                    memory.banks[bank][start:end] = [byte ^ 255 for byte in snapshots[bank][start:end]]
                assert bytes(memory[INPUT:INPUT + len(raw)]) == expected
                alternative = observe_last_source_row(cpu, expected, last_row_address)
                assert rendered == alternative
                for bank, start, end in copied:
                    assert bytes(memory.banks[bank][start:end]) == bytes(byte ^ 255 for byte in snapshots[bank][start:end])
                    memory.banks[bank][start:end] = snapshots[bank][start:end]
                profiles[-1]['independent_expanded_copy_control'] = dict(views=len(alternative),
                    physical_pages_changed=[bank for bank, _, _ in copied],
                    bytes_changed=sum(end - start for _, start, end in copied),
                    fixed_RAM_preserved=True, full_screen_and_final_row_reads_identical=True)
            return state
        return tuple(cpu.registers), ports.pages

    baseline = profile(HEIGHT, len(raw), DISK)
    for source_rows in (0, 0xFFFF):
        assert profile(source_rows, len(raw), DISK) == baseline
        assert profiles[-1]['banks_normalized_sha256'] == profiles[0]['banks_normalized_sha256']
    profile(HEIGHT, short_length, short_disk)
    assert all(row['sector_reads'] == profiles[0]['sector_reads'] for row in profiles)
    assert profiles[-1]['final_row_sha256'] != profiles[0]['final_row_sha256']
    result = dict(passed=True, original_disk_sha256=hashlib.sha256(DISK).hexdigest(),
                original_scene_bytes=len(raw), catalogue_length_offset=length_offset,
                final_row_address=last_row_address, final_row_offset_in_page14=copied_last_row,
                profiles=profiles, original_trdos_executed=True, test_disk_in_memory_only=True,
                assembly_executed=False, native_execution=False)
    if verify_rendered_boundary:
        original, zero, full, shortened = scenes
        assert original == zero == full
        views = []
        for (x, y, screen, reads), (short_x, short_y, short_screen, short_reads) in zip(original, shortened, strict=True):
            assert (x, y, reads) == (short_x, short_y, short_reads)
            changed = [address + 0xC000 for address, (before, after) in
                       enumerate(zip(screen, short_screen, strict=True)) if before != after]
            assert changed == (list(range(0xC000, 0xC020)) if y == 11 else []), (x, y, changed)
            views.append(dict(horizontal_offset=x, vertical_offset=y, last_source_row_reads=len(reads),
                              first_source_address=reads[0] if reads else None,
                              changed_screen_bytes=len(changed),
                              original_screen_sha256=hashlib.sha256(screen).hexdigest(),
                              shortened_screen_sha256=hashlib.sha256(short_screen).hexdigest()))
        result['rendered_boundary'] = dict(views=views, source_rows_variants_identical=True,
                                           changed_screen_address_range=[0xC000, 0xC01F],
                                           fixture_sets_view_offsets=True, full_frame_executed=False)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dos-rom', type=Path)
    parser.add_argument('--scene-length-sources', action='store_true')
    parser.add_argument('--rendered-boundary', action='store_true')
    args = parser.parse_args()
    if args.rendered_boundary and not args.scene_length_sources:
        parser.error('--rendered-boundary требует --scene-length-sources')
    if args.scene_length_sources:
        if args.dos_rom is None:
            parser.error('--scene-length-sources требует --dos-rom')
        result = check_scene_length_sources(model_rom_context(args.dos_rom),
                                            verify_rendered_boundary=args.rendered_boundary)
        filename = 'SceneRenderedLengthBoundaryVerification.json' if args.rendered_boundary else 'SceneLengthSourcesVerification.json'
        report = ROOT / 'Tools/Disasm/Reports' / filename
        report.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
        print('Сверены исходная загрузка фона, два варианта SourceRows и укороченная запись каталога')
        return
    cases = [exercise(False, check_full_background=args.dos_rom is None), exercise(True)]
    rom_hash = None
    if args.dos_rom:
        basic, dos, sysvars = model_rom_context(args.dos_rom)
        cases.append(exercise(False, (basic, dos, sysvars), check_full_background=True))
        rom_hash = hashlib.sha256(dos).hexdigest()
    result = dict(passed=True, original_sha256=hashlib.sha256(DISK).hexdigest(), total_cases=len(cases),
                  archived_loader_disk_offset=FIXED_OFFSET, profiles=cases, dos_rom_sha256=rom_hash,
                  real_trdos_profile_executed=rom_hash is not None,
                  machine_paging_model=True, active_game_entry_proved=False,
                  native_execution=False, assembly_executed=False)
    report = ROOT / 'Tools/Disasm/Reports/Scene1ArchiveConsumerVerification.json'
    report.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(f'{len(cases)} профиля scene1po, 203 строки в двух страницах, по 1024 байта вывода')


if __name__ == '__main__':
    main()
