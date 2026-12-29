"""Четырнадцатая широкая координата поверх полётных индексов транспорта.

Документация: ../../../Docs/ActionTransferredPlayerFields.md#индексы-как-младшее-слово-широкой-координаты
Чтение байтов предложения: ../../../Docs/MissionOffer.md#чтение-восьми-байтов-после-стыковки
Чтение NEWS и ORDER: ../../../Docs/StationOrderCompatibleSlots.md#шестой-путь-по-индексу-скимера
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckActionParameterActivation import flat_action
from CheckMusic import Simulator, PC

ROOT = Path(__file__).resolve().parents[3]


class Memory(bytearray):
    recording = False
    def __getitem__(self,address):
        value = super().__getitem__(address)
        if self.recording and isinstance(address,int) and address in (0x9BCB,0x9BCC):
            self.reads.append((self.cpu.registers[PC],address,value))
        return value
    def __setitem__(self,address,value):
        if self.recording and isinstance(address,int) and address in (0x9BCB,0x9BCC):
            self.writes.append((self.cpu.registers[PC],address,value))
        super().__setitem__(address,value)


def skimmer_address(code):
    if code == 255:
        return None
    return 0x9829 + ((code + 4 * code + (code >> 6)) & 255)


def motion_domain(baseline, disk_hash):
    """Границы движения без усиления и без изменения SpeedWord другими обработчиками."""
    from skoolkit.simutils import get_registers
    speeds = json.loads((ROOT/'Tools/Disasm/Reports/ActionSpeedTwoKeyReachabilityVerification.json').read_bytes())
    assert speeds['passed'] and speeds['original_disk_sha256'] == disk_hash
    assert speeds['reachable_signed_speeds'] == list(range(-20,133,8))
    cpu = Simulator(baseline.copy())
    steps = set()
    for speed in speeds['reachable_signed_speeds']:
        for a in range(-128,128):
            cpu.registers[:] = get_registers(dict(PC=0xD12C, IX=0x3FFF, A=a&255, DE=speed&65535), None, False)
            for _ in range(120):
                if cpu.registers[PC] == 0x3FFF:
                    break
                cpu.run()
            assert cpu.registers[PC] == 0x3FFF
            magnitude = 0 if a == -128 else abs(a*speed)//128
            value = -magnitude if a*speed < 0 else magnitude
            assert cpu.registers[6]*256 + cpu.registers[7] == value & 65535
            steps.add(value//4 or 1)
    assert steps == set(range(-33,33)) - {0}
    targets = {0x9828+5*i for i in range(4)}
    codes = {code for code in range(256) if skimmer_address(code) in targets}
    assert codes == {52+51*i+j for i in range(4) for j in range(3)}
    words = [code*256+low for code in codes for low in range(256)]
    # До первого попадания на кольце 65536 даже при изменении шага между проходами.
    down = min((0xFF06-v)&65535 for v in words)
    up = min((v-0xFF06)&65535 for v in words)
    assert (down,up) == (0xFF06-0xCFFF, 0x13400-0xFF06)
    assert (down+31)//32 == 377 and (up+32)//33 == 411
    return dict(speeds=speeds['reachable_signed_speeds'], products=5120, steps=sorted(steps),
                skimmer_codes=sorted(codes), minimum_distances=[down,up], lower_bounds=[377,411],
                no_boost_or_other_index_writers=True, prepared_count_required=True)


def trade_after_arrival(cpu, pair, count, offer):
    """Продажа собственного корабля, затем запрос покупки той же строки LANG."""
    from CheckStationFlightCycle import PortTrace, put, run_to
    from skoolkit.simutils import SP
    m, r = cpu.memory,cpu.registers
    assert r[PC] == 0x9A81 and m.o7ffd == 0x10
    cpu.set_tracer(PortTrace(cpu))
    index = pair & 255
    assert index in (35,36,37)
    transactions = []

    def word(addr):
        return m[addr]+256*m[addr+1]

    def player():
        return [m[0x9849], word(0x984E), m[0x9851], m[0x9850]]

    # Пять байтов строки соответствуют стандартным формулам LANG даже за концом каталога.
    capacity = 0x9802 + 5*index
    price = word(capacity+1)
    flag = m[capacity+4]
    price_reads = [(0xC5F5,capacity+1,price&255),(0xC5F7,capacity+2,price>>8)]
    assert player()[:2] == [index,1999] and pair == 0xFE00+index
    if index == 36:
        assert price == (65535 if count>=23 else 0)
        assert flag == (255 if count==24 else 0)
    if index == 37:
        assert price == (0x22E7 if count==24 else 1000)
    if index == 35:
        assert flag == (29 if count>=23 else 0)

    for event in (2,1):
        # Отдельные вызовы сценария с заданным событием и выбранной строкой. Текущая модель взята из ACTION.
        m[0x983A] = event
        m.banks[4][0x2146] = index
        m.banks[4][0x2148] = 0
        m.out7ffd(0x16)
        m[0x6306] = 0x16
        before = player()
        m.trade_reads, messages = [], []
        m.registers = r

        def watch(pc):
            if pc == 0xA85F:
                messages.append(r[0]+1)

        put(m,0x7FFE,(255,63))
        r[PC],r[SP] = 0xC000,0x7FFE
        run_to(cpu,0x3FFF,watch)
        assert r[SP] == 0x8000 and m.o7ffd == 0x16
        assert bytes(m[0x98B4:0x98BC]) == offer
        # Сверка значений, прочитанных командами процессора, и полного итога сделки.
        reads = m.trade_reads
        m.registers = None
        ship, credit, limit, weight = before
        if event == 2:
            balance = min(65535,credit+price)
            assert ship == index and reads == [(0xC605,capacity+4,flag)] + price_reads*(1+bool(flag))
            assert messages == ([4] if not flag else ([11] if balance>65000 else [])+[12])
            assert player() == [255,balance,0 if flag else limit,weight]
        else:
            assert ship == 255 and price<=credit
            success = m[capacity]>=weight
            assert reads == (price_reads+[(0xC605,capacity,m[capacity])])*(1+success)
            assert messages == ([12] if success else [3])
            assert player() == ([index,credit-price,m[capacity],weight] if success else before)
        transactions.append(dict(event=event,before=before,after=player(),reads=reads,messages=messages))
    return transactions


def return_with_indices(snapshot, count, passes, *, step=32, trade=False, context_reads=None):
    """От входа стыковки до записи тоннажа, без присвоений индексов и байтов предложения."""
    from CheckStationFlightCycle import SliceableMemory, PortTrace, run_to, substitute_file_read, trace, payload
    from CheckWeightedLoad import reference
    from skoolkit.simutils import SP

    class Observed(SliceableMemory):
        registers = None
        trade_reads = None

        def __getitem__(self, addr):
            value = super().__getitem__(addr)
            if self.registers is not None and isinstance(addr, int) and 0x98B4 <= addr <= 0x9905:
                if self.registers[PC] == 0xC8FD and self.o7ffd & 7 == 6:
                    if addr < 0x98BC:
                        reads.append((addr, value))
                    if context_reads is not None and addr >= 0x98BF:
                        context_reads.append((addr, value))
            if self.registers is not None and isinstance(addr, int) and 0x9802 <= addr < 0x9900:
                if self.trade_reads is not None and self.registers[PC] in (0xC605,0xC5F5,0xC5F7) and self.o7ffd & 7 == 6:
                    self.trade_reads.append((self.registers[PC],addr,value))
            return value

        def __setitem__(self, addr, value):
            if self.trade_reads is None and self.registers is not None and addr == 0x9850 and self.o7ffd & 7 == 6:
                writes.append((self.registers[PC], value))
            super().__setitem__(addr, value)

    banks, regs = snapshot
    m = Observed(banks=[bank.copy() for bank in banks], out7ffd=0x10)
    cpu = Simulator(m)
    cpu.registers[:] = regs
    cpu.set_tracer(PortTrace(cpu))
    r = cpu.registers
    before = bytes(m[0x9BBD:0x9DBD])
    expected = bytearray(before)
    expected[2],expected[3] = expected[3],expected[2]
    pair = int.from_bytes(before[14:16],'little')
    assert pair == (0xFF06 - (step*passes if count >= 14 else 0)) & 65535
    # Отдельный вызов переноса. До команды DOS исполняются переключения и LDIR из оригинала.
    r[PC],r[SP] = 0x6CE4,0xBFFC
    run_to(cpu,0x3D13)
    assert bytes(m[0x4000:0x4200]) == expected
    substitute_file_read(cpu,4,b'STATIONFC',0x421F)
    run_to(cpu,0x6300)
    assert r[SP] == 0x5FFF and bytes(m[0x983B:0x9A1C]) == expected[:481]
    table = payload(4)[0x3824:0x3839]
    assert bytes(m[0x9824:0x9839]) == table
    target = skimmer_address(pair >> 8)
    selected = target if target is not None else 0x964F
    events, reads, writes, sums = [], [], [], []
    m.registers = r
    offer = bytes(m[0x98B4:0x98BC])

    def watch(_, ram, reg):
        pc = reg[PC]
        if pc == 0x9A79 and ram.o7ffd == 0x16:
            assert ram[0x983A] == 15
        elif ram.o7ffd & 7 != 6 or pc not in (0xC0DB,0xC86F,0xC8EB,0xC8FD,0xC8FE,0xC8FF,0xC0E1,0xC0E4):
            return
        events.append(pc)
        hl = reg[6]*256+reg[7]
        if pc == 0xC86F:
            assert hl == 0xC0DB
            # Расчёт всех трёх групп на входе в T. Эталон читает память вне PC наблюдаемой команды.
            weight, flags, partial, addr, _ = reference(ram, hl)
            assert addr == selected and (count > 14 or partial == 13)
            sums.append(dict(partial=partial, added=(weight-partial)&255, weight=weight, flags=flags))
        if pc in (0xC8EB,0xC8FE):
            assert ram[0x984A] == pair >> 8 and reg[3] == sums[-1]['partial']
        if pc == 0xC8FD:
            assert hl == target
        if pc == 0xC8FE:
            assert hl == selected and reg[0] == sums[-1]['added']
        if pc in (0xC8FF,0xC0E1,0xC0E4):
            assert reg[0] == sums[-1]['weight'] and reg[1] == sums[-1]['flags']
        if pc == 0xC0E4:
            assert ram[0x9850] == reg[0]

    # Сама станция выбирает сценарий 15 и передаёт HL, команда пересчёта не вызывается стендом.
    result = trace(['--region','station','--frames','2'], boot_simulator=cpu, save_reports=False,
                   instruction_observer=watch)
    m.registers = None
    path = [0xC0DB,0xC86F,0xC8EB]+([0xC8FD] if target else [])+[0xC8FE,0xC8FF,0xC0E1,0xC0E4]
    assert sums and events == [0x9A79]+path*len(sums), (count,passes,events)
    assert count > 14 or len(sums) == 1
    assert result['reason'] == 'requested_frame_entries' and r[PC] == 0x9A81
    assert bytes(m[0x9849:0x984B]) == before[14:16] and bytes(m[0x9824:0x9839]) == table
    assert writes == [(0xC0E1, row['weight']) for row in sums] and m[0x9850] == sums[-1]['weight']
    added = sums[-1]['added']
    if context_reads is not None:
        # Сверка чтения Text с байтом полётного контекста до обоих переносов.
        assert 0x98BF <= target <= 0x9905
        assert context_reads == [(target, before[target-0x983B])] == [(target, added)]
    if target in (0x982D,0x9832,0x9837):
        assert added == table[target-0x9824] == {0x982D:150,0x9832:130,0x9837:100}[target]
    if count >= 22 and not trade:
        assert bytes(m[0x98B4:0x98BC]) == offer and 0x98B4 <= target < 0x98BC
        assert reads == [(target,offer[target-0x98B4])]*len(sums)
        assert all(row['added'] == value for row, (_,value) in zip(sums,reads,strict=True))
    else:
        assert not reads
    trade_result = trade_after_arrival(cpu,pair,count,offer) if trade else []
    return dict(count=count, passes=passes, indices=pair, address=target, sums=sums, trade=trade_result,
                added=added, weight=sums[-1]['weight'], script_pc=events, offer=offer.hex(), reads=reads, writes=writes)


def check_context_reads(disk_hash, samples):
    """Сопоставление адресов шестого читателя с пятью входами, уже проверенными на том же TRD."""
    proof = json.loads((ROOT/'Tools/Disasm/Reports/OrderTradeReaderAliasesVerification.json').read_bytes())
    assert proof['passed'] and proof['original_disk_sha256'] == disk_hash
    assert proof['source_script_sha256'] == sha256((ROOT/'Tools/Disasm/Research/CheckOrderTradeReaderAliases.py').read_bytes()).hexdigest()
    previous = {a for row in proof['witnesses'] for a in row['read_order_addresses']}
    order = set(range(0x98C6,0x98F6))
    missing = order - previous
    assert len(previous) == 38 and sorted(missing) == proof['addresses_not_read_by_these_five_readers']
    # Расчёт адресов по формуле двух RLCA, включая пропуск кода FF.
    codes = {k:skimmer_address(k) for k in range(256) if skimmer_address(k) in order}
    targets = set(codes.values())
    assert len(codes) == 46 and len(targets) == 19 and previous | targets == order
    assert {codes[k] for k in range(0xEC,0xF6)} == missing
    assert all(codes[0xB9+i] == codes[0xEC+i] == 0x98C8+5*i for i in range(7))
    # Контроль чтений на реальной цепочке стыковки, включая нулевые слагаемые.
    assert {row['station'] for row in samples} == missing | {0x98BF,0x98C3,0x9904}
    return dict(instruction=0xC8FD, bank=6, order_codes_by_formula=len(codes),
                order_addresses_by_formula=len(targets), additional_order_addresses=sorted(missing),
                combined_order_addresses=len(previous | targets), docking_samples=samples)


def check_motion_return(disk_hash, baseline):
    """Реальный возврат из MoveWideList и условная стыковка с неизменённым LANG."""
    from CheckStationFlightCycle import SliceableMemory, PortTrace, put, payload, trace, run_to, substitute_file_read
    from skoolkit.simutils import SP
    domain = motion_domain(baseline, disk_hash)
    m = SliceableMemory(out7ffd=0x10)
    put(m,0x6000,payload(4))
    cpu = Simulator(m,dict(PC=0x6300, SP=0x5FFF, IY=0x5C3A))
    r = cpu.registers
    trace(['--region','station','--frames','8'],boot_simulator=cpu,save_reports=False)
    assert r[PC] == 0x9A81 and bytes(m[0x9849:0x984B]) == b'\x06\xff'
    cpu.set_tracer(PortTrace(cpu))
    r[PC] = 0x7E5A
    run_to(cpu,0x3D13)
    substitute_file_read(cpu,17,b'ACTION  C',0x4236)
    run_to(cpu,0x6000)
    trace(['--frames','2'],boot_simulator=cpu,save_reports=False)
    assert (r[PC], m.o7ffd) == (0xA85E, 0x10)
    assert bytes(m[0x9BCB:0x9BCF]) == bytes.fromhex('06FF0005')
    assert m[0xCC09] == 127 and m[0xA78F] == 20
    assert bytes(m[0xD12C:0xD194]) == bytes(baseline[0xD12C:0xD194]) == payload(17)[0x712C:0x7194]
    cpu.set_tracer(PortTrace(cpu))

    def call(entry):
        put(m,0xBFFE,(255,63))
        r[PC],r[SP] = entry,0xBFFE
        run_to(cpu,0x3FFF)
        assert r[SP] == 0xC000 and m.o7ffd == 0x10

    original = [bank.copy() for bank in m.banks], list(r)
    for press in range(1,15):
        call(0x7680)
        assert bytes(m[0xA78F:0xA791]) == (20+8*press).to_bytes(2,'little')
    call(0x6E72)
    assert [bytes(m[a:a+2]) for a in (0xE5B3,0xE5D2,0xE5ED)] == [bytes(2),bytes(2),b'\x82\0']
    start = [bank.copy() for bank in m.banks], list(r)
    results = []
    # Для десяти пропущенных байтов ORDER и трёх соседних полей берётся первый шаг с нужным кодом.
    controls = {0xEC+i:(0x98C8+5*i, 255 if i == 6 else 0) for i in range(10)}
    controls.update({0x84:(0x98BF,1), 0xEB:(0x98C3,0), 0xF8:(0x9904,80)})
    samples = []
    for count in (6,13,14):
        for bank, initial in zip(m.banks,start[0],strict=True):
            bank[:] = initial
        r[:] = start[1]
        # Задана лишь длина широкого списка, коды и исходное слово скорости не присваиваются.
        m[0x688B] = count
        last = 1624 if count == 14 else 400
        for n in range(1,last+1):
            call(0x688A)
            value = int.from_bytes(bytes(m[0x9BCB:0x9BCF]),'little')
            assert value == 0x0500FF06-(n*32 if count == 14 else 0)
            assert bytes(m[0x6925:0x6927]) == bytes((32,0))
            if count != 14:
                selected = n == last
            else:
                selected = n in (376,377) or (n%8 == 0 and ((value>>8)&255) in domain['skimmer_codes'])
            if selected:
                results.append(return_with_indices((m.banks,r),count,n))
            if count == 14 and n%8 == 1 and (value>>8)&255 in controls:
                code = (value>>8)&255
                target, added = controls[code]
                flight = target + (0x9BBD-0x983B)
                assert n == 8*(255-code)-7 and m[flight] == start[0][2][flight-0x8000] == added
                observed = []
                row = return_with_indices((m.banks,r),count,n,context_reads=observed)
                assert observed == [(target,added)] and row['weight'] == (13+added)&255
                samples.append(dict(passes=n, skimmer=code, flight=flight, station=target,
                                    added=added, weight=row['weight']))
    aliases = check_context_reads(disk_hash,samples)
    assert len(results) == 16 and results[3]['passes'] == 377
    assert [row['weight'] for row in results] == [13,13,14,113]+[113,143,163]*4
    assert sorted(row['indices']>>8 for row in results[4:]) == domain['skimmer_codes']
    # Поиск всех кодов, выбирающих байт четырёх слов после двух циклических сдвигов.
    codes = {v:skimmer_address(v) for v in range(255) if 0x98B4 <= skimmer_address(v) < 0x98BC}
    assert codes == {0xB5:0x98B4,0xE8:0x98B4,0x1C:0x98B5,0x4F:0x98B5,0x82:0x98B5,
                     0xB6:0x98B9,0xE9:0x98B9,0x1D:0x98BA,0x50:0x98BA,0x83:0x98BA}
    # Выбор числа шагов, дающего ненулевой байт даже у старшего разряда Y22 после займа.
    visits = {8*(255-code) - (7 if addr == 0x98B5 else 0) + (2048 if addr == 0x98B4 else 0):code
              for code,addr in codes.items()}
    visits[184] = 0xE8
    profiles = []
    for count in (22,23,24):
        for bank, initial in zip(m.banks,start[0],strict=True):
            bank[:] = initial
        r[:] = start[1]
        m[0x688B] = count
        initial = bytes(m[0x9C33:0x9C3F])
        assert initial == bytes.fromhex('4B060000 00000000 000000E8')
        wanted = {n for n,c in visits.items() if count in (22,23) and codes[c]<0x98B9
                  or count in (23,24) and codes[c]>=0x98B9}
        for n in range(1,max(wanted)+1):
            call(0x688A)
            if n not in wanted:
                continue
            # Три вычитания независимы, заём не переносится в соседнюю компоненту.
            values = (0x064B - (n if count>=23 else 0), -32*n if count>=23 else 0,
                      0xE8000000 - (n if count==24 else 0))
            assert bytes(m[0x9C33:0x9C3F]) == b''.join((v&0xFFFFFFFF).to_bytes(4,'little') for v in values)
            row = return_with_indices((m.banks,r),count,n)
            assert row['indices']>>8 == visits[n] and row['address'] == codes[visits[n]]
            profiles.append(row)
    for n,code in visits.items():
        before, after = [row for row in profiles if row['passes']==n]
        assert before['indices'] == after['indices'] and before['added'] == 0
        assert [s['partial'] for s in before['sums']] == [s['partial'] for s in after['sums']]
        assert (after['added'] == 0) == (n == 184)
        if n == 176:
            assert (before['weight'],after['weight']) == (150,230)
    assert len(profiles)==22
    sales = []
    for count in (22,23,24):
        for bank, initial in zip(m.banks,original[0],strict=True):
            bank[:] = initial
        r[:] = original[1]
        # Два уменьшения скорости дают 4, проекция 3 после деления переходит в минимальный шаг 1.
        call(0x76A3)
        call(0x76A3)
        call(0x6E72)
        assert list(m[0xA78F:0xA791]) == [4,0] and list(m[0xE5ED:0xE5EF]) == [3,0]
        m[0x688B] = count
        for n in range(1,228):
            call(0x688A)
            assert list(m[0x6925:0x6927]) == [1,0]
            if n>=225:
                row = return_with_indices((m.banks,r),count,n,step=1,trade=True)
                sales.append(row)
    covered = {a for row in profiles for a,_ in row['reads']}
    covered.update(a for row in sales for tx in row['trade'] for _,a,_ in tx['reads'] if 0x98B4<=a<0x98BC)
    assert covered == set(range(0x98B4,0x98BC)) and len(sales)==9
    return dict(domain=domain, profiles=results, offer_profiles=profiles, trade_profiles=sales,
                news_order_aliases=aliases,
                offer_bytes_read=sorted(covered), trade_events_and_selected_row_prepared=True,
                trade_decrease_calls=2, trade_speed=4, trade_step=1, original_coefficient=127,
                increase_calls=14, speed=132, scaled_depth=130, step=32,
                count_operand_prepared=True, isolated_procedure_calls=True,
                file_requests_substituted=True, all_station_script_calls_from_original=True,
                actual_game_reachability=False, full_flight_frames_between_calls=False)


def inspect():
    flow_bytes = (ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    count_proof_path = ROOT/'Tools/Disasm/Reports/WideVectorCountDomainVerification.json'
    count_proof_bytes = count_proof_path.read_bytes()
    count_proof = json.loads(count_proof_bytes)
    assert count_proof['passed'] and count_proof['returned_A']==list(range(7))
    assert count_proof['original_disk_sha256']==manifest['sha256']
    assert count_proof['source_script_sha256']==sha256((ROOT/'Tools/Disasm/Research/CheckWideVectorCountDomain.py').read_bytes()).hexdigest()
    entries = {row['slot']:row for row in manifest['entries']}
    code = {row['address']:row for group in flow if group['name']=='Action'
            for row in group['instructions'] if 0x688A<=row['address']<0x6950}
    baseline = flat_action()
    for pc,row in code.items():
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset']+row['offset']
        assert disk[offset:offset+len(raw)]==raw and bytes(baseline[pc:pc+len(raw)])==raw
    assert 0x9B27+13*12+8 == 0x9BCB
    witnesses = []
    cases = 0
    for count in (13,14):
        for ship in (0,1,6,255):
            for skimmer in range(256):
                for high_word in (0,65535):
                    memory = Memory(baseline)
                    memory[0x688B] = count
                    # Подготовка нулевых аргументов даёт исходный шаг +1 по каждой оси.
                    for address in (0xE5B3,0xE5D2,0xE5ED):
                        memory[address:address+2] = bytes(2)
                    initial = ship+256*skimmer+(high_word<<16)
                    memory[0x9BCB:0x9BCF] = initial.to_bytes(4,'little')
                    expected = bytearray(memory)
                    # Расчёт независимого результата каждой 32-битной компоненты.
                    for address in range(0x9B27,0x9B27+count*12,4):
                        value = int.from_bytes(expected[address:address+4],'little')
                        expected[address:address+4] = ((value-1)&0xFFFFFFFF).to_bytes(4,'little')
                    for address in (0x68D5,0x68FD,0x6925):
                        expected[address:address+2] = bytes((1,0))
                    cpu = Simulator(memory,{'PC':0x688A,'SP':0xBFFE})
                    memory.cpu = cpu
                    memory.reads,memory.writes,memory.recording = [],[],True
                    for step in range(3000):
                        if cpu.registers[PC]==0x6950:
                            break
                        assert cpu.registers[PC] in code
                        cpu.run()
                    else:
                        raise AssertionError('Широкое смещение не завершилось')
                    memory.recording = False
                    expected[0xBFFC:0xBFFE] = memory[0xBFFC:0xBFFE]
                    assert memory==expected
                    result = int.from_bytes(memory[0x9BCB:0x9BCF],'little')
                    assert result == ((initial-1)&0xFFFFFFFF if count==14 else initial)
                    if count==13:
                        assert not memory.reads and not memory.writes
                    else:
                        assert [(a,v) for pc,a,v in memory.reads]==[(0x9BCB,ship),(0x9BCC,skimmer)]
                        assert [(a,v) for pc,a,v in memory.writes]==[(0x9BCB,(ship-1)&255),
                            (0x9BCC,(skimmer-int(ship==0))&255)]
                    if ship in (0,6) and skimmer in (0,1,255) and high_word==0:
                        witnesses.append(dict(count=count,ship=ship,skimmer=skimmer,
                            result_32=result,reads=memory.reads,writes=memory.writes))
                    cases += 1
    return dict(passed=True,cases=cases, motion_and_docking=check_motion_return(manifest['sha256'],baseline),all_256_initial_skimmer_bytes=True,
        initial_ship_indices=[0,1,6,255],initial_high_words=[0,65535],counts=[13,14],
        witnesses=witnesses,all_RAM_checked_except_two_PUSH_AF_scratch_bytes=True,
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        prepared_counter_and_zero_motion_arguments=True,CPU_execution=True,
        separate_ordinary_count_proof_sha256=sha256(count_proof_bytes).hexdigest(),
        ordinary_generator_count_domain=[0,6],normal_reachability_of_count14_proved=False,
        paging_IRQ_full_flight_frame_or_all_motion_steps_proved=False,
        assembly_executed=False,native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/WideMotionPlayerIndexAliasVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,cases=result['cases'])))
