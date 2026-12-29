"""Откуда берутся старшие байты целей #AB, #AC и #AD у диспетчера KARTA.

Документация: ../../../Docs/ArcWorkspace.md#три-соседних-индекса-при-изменении-порядка
"""
from hashlib import sha256
from pathlib import Path
import json

from CheckTradeMapOrderAlias import Memory, make_context, Simulator, get_registers, PC, SP, PortTrace, put, ROOT
from InspectRenderHeaderAbsoluteAccesses import absolute_operand
from InspectInterfaceFlagAccessors import memory_store_kind

REPORTS = ROOT / 'Tools/Disasm/Reports'
LOW = {0xDEAB, 0xDEAC, 0xDEAD}
HIGH = {address+256 for address in LOW}
MARKERS = range(0xCDC3, 0xD0C3)


def conditional_writers(load, image):
    """Сохраняем ограничения на таблицы, обычный стек и адреса вывода каждого помощника."""
    flow = load('ControlFlow')
    reads = load('MapWorkspaceReadsInspection')
    for name, digest in reads['inputs_sha256'].items():
        assert sha256((REPORTS/(name+'.json')).read_bytes()).hexdigest() == digest
    layout = load('MapLayoutWriteDomainsInspection')
    arc = load('MapArcQuadrantFlowInspection')
    assert arc['evidence_sha256']['MapLayoutWriteDomainsInspection'] == sha256(
        (REPORTS/'MapLayoutWriteDomainsInspection.json').read_bytes()).hexdigest()
    assert arc['control_flow_sha256'] == sha256((REPORTS/'ControlFlow.json').read_bytes()).hexdigest()
    flags = load('MapSeenFlagsWriteDomainInspection')
    stack = load('MapStackReadDomainsInspection')
    lower = load('MapLowerHelperWriteDomainInspection')
    # Сопоставление обращений с физическим содержимым записи 7, включая операции со словами.
    code = {i['address']: i for group in flow if group['name'] == 'Map' for i in group['instructions']}
    assert len(code) == 4636
    sites, direct, direct_reads = [], {}, []
    for pc, row in sorted(code.items()):
        raw = bytes.fromhex(row['hex'])
        assert row['slot'] == 7 and row['offset'] == pc-0xC000
        assert image[row['offset']:row['offset']+len(raw)] == raw
        if kind := memory_store_kind(raw):
            sites.append(dict(PC=pc, kind=kind, operation=row['operation']))
        if access := absolute_operand(raw):
            mode, addr, width = access
            overlap = (LOW | HIGH).intersection(range(addr, addr+width))
            if mode == 'write' and overlap:
                assert width == 1 and row['operation'] == f'LD (#{addr:04X}),A'
                direct[pc] = addr
            if mode == 'read' and 0xDFAD in overlap:
                direct_reads.append(pc)
    assert sites == layout['store_sites']
    assert direct == {0xC041: 0xDFAC, 0xC07A: 0xDFAB, 0xC09E: 0xDFAD}
    assert direct_reads == reads['direct_QuadrantCode_reads'] == arc['direct_read_PCs']
    # Проверка младшего байта слова. При загрузке DE поле Radius попадает в D.
    byte_reads = [pc for pc in direct_reads if code[pc]['operation'] == 'LD A,(#DFAD)']
    word_reads = [pc for pc in direct_reads if code[pc]['operation'] == 'LD DE,(#DFAD)']
    assert len(byte_reads) == 7 and len(word_reads) == 6 and sorted(byte_reads+word_reads) == direct_reads
    assert arc['values_after_writer'] == [0, 1, 2, 3] and arc['original_value'] == 15
    assert arc['both_rejection_paths_skip_writer_and_dispatch']
    # Страничная оценка SET захватывает всю DE. Сужаем её по фактическим LD HL,#DE39.
    setters = {s['PC'] for s in flags['conditional_SET_writers'] if s['target'] == 0xDE39}
    assert len(setters) == 20
    lo, hi = layout['offset_loop_destination_interval']
    assert (HIGH | LOW).isdisjoint(range(lo, hi+1))
    covered = {0xCA3E}
    for group in layout['table_destination_domains']:
        lo, hi = group['destination_interval']
        group_sites = {item['PC'] for item in group['sites']}
        if (HIGH | LOW).intersection(range(lo, hi+1)):
            assert group_sites == setters and group['function'] == 'MapClipCases'
        assert covered.isdisjoint(group_sites)
        covered.update(group_sites)
    assert len(covered) == 162
    assert covered == {s['PC'] for s in sites if s['kind'] in ('indirect_data', 'block_data')}
    # В каждом профиле S обозначает свой входной SP. Профили не суммируются в глубину главного цикла.
    frames = set()
    for profile in stack['symbolic_profiles']:
        for site in profile['own_Map_stack_write_sites']:
            frames.add(site['PC'])
            assert all(-24 <= offset <= -2 for offset in site['word_offsets'])
    assert len(frames) == 390 and frames == {s['PC'] for s in sites if s['kind'] == 'implicit_stack'}
    assert all(addr < 0xC000 for addr in lower['nonpixel_data_addresses'])
    assert lower['pixel_data_interval'] == [0x4000, 0x57FF]
    assert lower['glyph_30_kernel_bodies_and_7_nonpixel_bodies_are_below_C000']
    assert all(addr < 0xC000 for helper in lower['lower_helpers']
               for op in helper['data_writes'] for addr in op['destinations'])
    # Замыкание по кадрам, включая путь без записи и повторную загрузку с диска.
    assert all(image[a-0xC000] == 0 for a in LOW) and image[0x1FAD] == 15
    old = {image[0x1FAD]}
    while True:
        updated = old | set(arc['values_after_writer']) | {image[0x1FAD]}
        if old == updated:
            break
        old = updated
    assert old == {0, 1, 2, 3, 15} and all(q*256 not in MARKERS for q in old)
    return dict(direct_writers=direct, byte_reads_DFAD=byte_reads, word_reads_DFAD=word_reads,
                indirect_and_block=len(covered),
                implicit_stack=len(frames), own_stack_relative_offsets=[-24, -1],
                conditional_AD_values=sorted(old), conditional_AD_targets=[q*256 for q in sorted(old)],
                reload_from_KARTA_or_rejection_or_full_replacement=True,
                ordinary_entries_preserved_tables_and_bounded_screen_required=True,
                lower_helpers_and_profile_stacks_in_fixed_RAM_required=True,
                external_writes_IRQ_or_damaged_code_excluded_by_assumption=True)


class Watch(Memory):
    watching = False

    def __setitem__(self, address, value):
        if self.watching and (address in LOW or address in HIGH):
            assert self.o7ffd & 7 == 1
            self.arc_writes.append((self.registers[PC], address, value))
        super().__setitem__(address, value)

    def __getitem__(self, address):
        value = super().__getitem__(address)
        if self.watching and isinstance(address, int) and self.registers[PC] in (0xD4D2, 0xD4D4):
            if 0xDE00 <= address <= 0xDFFF:
                assert self.o7ffd & 7 == 1
                self.table_reads.append((self.registers[PC], address, value))
        return value


def scene(banks, index, dx, dy, sale):
    m = Watch(banks=[bank.copy() for bank in banks], out7ffd=0x16)
    cpu = Simulator(m)
    m.registers = cpu.registers
    cpu.set_tracer(PortTrace(cpu))
    # Подготовка условий продажи до входа в LANG. Внештатная строка 144 взята из проверки Order01.
    m[0x6306], m[0x983A] = 0x16, 10
    m[0x7026], m[0x7068] = 0, 144
    m[0x984A], m[0x9851] = 255, 200
    for where, size in [(0x9852, 60), (0x988E, 52), (0x98F6, 14), (0x984E, 2)]:
        put(m, where, bytes(size))
    put(m, 0x9555+2*144, [1, 1])
    put(m, 0x6E8B, [10, 0])
    put(m, 0x9CA6, [0xDE, 0xF3])
    put(m, 0xF3DE, [0x8A, 0x6E, 1, 1])
    m[0x9A82] = m[0x6E91] = 0xA7
    # Смещение окна относительно исходного ключа. Координата Y второй точки даёт проверяемый старший байт.
    assert bytes(m[0x983F:0x9843]) == bytes.fromhex('38 4B F3 4A')
    x, y = 0x38F3-64-dx, 0x4B4A-48+dy
    put(m, 0x6300, [x & 255, y & 255, x >> 8, y >> 8])
    pts = [(-1, -1), (30, index*256)] + [(35, 30)]*8
    for k, (a, b) in enumerate(pts):
        tx, ty = (x+a) & 65535, (y+b) & 65535
        put(m, 0x993D + 5*k, [tx >> 8, ty >> 8, tx & 255, ty & 255, 0])
    put(m, 0x9970, [0x2A]+[5*k for k in range(10)])
    before = bytes(m[0x993D:0x997B])

    def call(pc, **regs):
        put(m, 0x7FFE, [255, 63])
        cpu.registers[:] = get_registers(dict(PC=pc, SP=0x7FFE, **regs), None, False)
        for _ in range(220000):
            if cpu.registers[PC] == 0x3FFF:
                assert cpu.registers[SP] == 0x8000
                return
            cpu.run()
        raise AssertionError(hex(pc))

    m.order_writes, m.recording = [], True
    if sale:
        call(0xC000, IX=0x2468, IY=0x5C3A)
        assert m.order_writes == [dict(PC=0xC6B4, address=0x9972, value=4)]
    m.recording = False
    assert m.o7ffd == 0x16
    # Переключение банка и установка окна 128 на 96, код и таблицы карты не подменяются.
    m.out7ffd(0x11)
    call(0xC49B, DE=0)
    call(0xD0C3, HL=0x5F7F)
    assert (m[0xE109], m[0xE006], m[0xD44D], m[0xD468]) == (64, 48, 128, 96)
    assert bytes(m[0xDFAB:0xDFB0]) == bytes.fromhex('00 00 0F 28 00')
    put(m, 0x7FFE, [255, 63])
    cpu.registers[:] = get_registers(dict(PC=0xC000, SP=0x7FFE, A=0), None, False)
    m.arc_writes, m.table_reads, m.watching = [], [], True
    for _ in range(30000):
        pc = cpu.registers[PC]
        if pc == 0xD4DC:
            break
        assert 0xC000 <= pc <= 0xFFFF and pc not in MARKERS
        cpu.run()
    else:
        raise AssertionError('Не достигнуто чтение таблицы')
    m.watching = False
    expected = bytearray(before)
    expected[0x9972-0x993D] -= int(sale)
    assert bytes(m[0x993D:0x997B]) == expected
    assert m[0xF808] == index and m[0xF804] == 0x5A and m[0xF809] == 0x78
    assert (m[0xDE33], m[0xDE38]) == ((0x5A, index) if sale else (0x78, 0xF0))
    writes = [(0xC041, 0xDFAC, abs(dx) & 255)]
    if abs(dx) < 64:
        writes.append((0xC07A, 0xDFAB, abs(dy) & 255))
        if abs(dy) < 48:
            writes.append((0xC09E, 0xDFAD, int(dx >= 0)+2*int(dy >= 0)))
    assert m.arc_writes == writes
    target = cpu.registers[6]*256 + cpu.registers[7]
    at = index if sale else 0x80
    assert m.table_reads == [(0xD4D2, 0xDE00+at, target & 255), (0xD4D4, 0xDF00+at, target >> 8)]
    if sale:
        assert target == {0xAB: abs(dy) & 255, 0xAC: abs(dx) & 255,
                          0xAD: writes[-1][2] if len(writes) == 3 else 15}[index]*256
    else:
        assert target == 0xD779
    return target


def inspect():
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    hashes = {}

    def load(name):
        raw = (REPORTS/(name+'.json')).read_bytes()
        hashes[name] = sha256(raw).hexdigest()
        data = json.loads(raw)
        if name.endswith('Inspection'):
            assert data['passed'] and data['original_disk_sha256'] == manifest['sha256']
            script = Path(__file__).with_name('Inspect'+name[:-10]+'.py')
            assert data['producer_sha256'] == sha256(script.read_bytes()).hexdigest()
        return data

    _, _, banks = make_context()
    for slot, bank in ((5, 6), (7, 1)):
        e, = (entry for entry in manifest['entries'] if entry['slot'] == slot)
        data = disk[e['offset']:e['offset']+e['allocated_length']]
        if slot == 5:
            banks[bank][:len(data)] = data
        else:
            assert bytes(banks[bank][:e['length']]) == data[:e['length']]
    domain = conditional_writers(load, data)
    hits, cases = [], 0
    # Сравнение каждого байта расстояния с неизменённым порядком, без исполнения полученных целей.
    for index in (0xAB, 0xAC):
        destinations = set()
        for distance in range(256):
            dx, dy = (1, distance) if index == 0xAB else (distance, 1)
            target = scene(banks, index, dx, dy, True)
            control = scene(banks, index, dx, dy, False)
            cases += 1
            destinations.add(target)
            if target in MARKERS:
                hits.append(dict(index=index, dx=dx, dy=dy, target=target, unchanged_order=control))
        assert destinations == set(range(0, 65536, 256))
    assert len(hits) == 6
    actual = set()
    for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1), (1, 206), (206, 1)):
        actual.add(scene(banks, 0xAD, dx, dy, True))
        scene(banks, 0xAD, dx, dy, False)
        cases += 1
    assert sorted(actual) == domain['conditional_AD_targets']
    helpers = ['CheckTradeMapOrderAlias', 'CheckOriginalTradeScript', 'CheckRowHighlight',
               'CheckScreenUpdate', 'CheckExpressionControl', 'InspectInterfaceFlagAccessors',
               'InspectRenderHeaderAbsoluteAccesses']
    return dict(passed=True, original_disk_sha256=manifest['sha256'], inputs_sha256=hashes,
                producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                helper_sha256={n: sha256(Path(__file__).with_name(n+'.py').read_bytes()).hexdigest() for n in helpers},
                conditional_writers=domain, scene_pairs=cases, displaced_Y_and_X_cases_each=256,
                conditional_marker_targets=hits, observed_AD_targets=sorted(actual), unmodified_control_target=0xD779,
                initial_key=[0x38F3, 0x4B4A], origin_and_points_prepared=True, prepared_sale_row=144,
                market_script_entry=0xC000, sale_writer=0xC6B4, bank_switch_and_between_call_frames_by_harness=True,
                KARTA_setup=[0xC49B, 0xD0C3], KARTA_scene=0xC000, stop_before_jump=0xD4DC,
                marker_execution_tested=False, normal_ui_reachability_proved=False,
                CPU_execution=True, IRQ_execution=False, native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    result = inspect()
    (REPORTS/'MapArcTableAliasesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print('Пары сцен', result['scene_pairs'], 'адреса целей по AD', result['observed_AD_targets'])
