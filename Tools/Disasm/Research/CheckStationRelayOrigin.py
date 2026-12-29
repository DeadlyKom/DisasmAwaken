"""Два источника последних 256 байтов перехода из STATIONF в ACTION.

Документация: ../../../Docs/StationExit.md#из-чего-собирается-страница-перехода
"""
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path

from CheckBootBankFileReads import run_with_rom, watch_addresses
from CheckMapCallbackMouseOrigin import ROOT, check
from CheckMapMarkerBankHandoff import depart
from skoolkit.simutils import PC, SP


def track_im2_copy(cpu, station, resume):
    """Последовательность LDIR по #4009 и построения IM 2 до первого кадра станции."""
    m, r = cpu.memory, cpu.registers
    assert r[PC] == 0x6300 and (bytes(m.banks[5][0x2000:])+bytes(m.banks[2])+bytes(m.banks[m.o7ffd & 7])) == station
    assert station[0x20FF:0x2102] == bytes.fromhex('C3 56 7E')
    assert station[0x1ED5:0x1ED8] == bytes.fromhex('01 05 00')
    assert station[0x2180:0x2186] == bytes.fromhex('21 00 50 11 01 50')
    assert station[0x319:0x324] == bytes.fromhex('21 CE 65 11 22 63 01 6A 1C ED B0')
    assert station[0x4BB:0x4CA] == bytes.fromhex('36 81 ED B0 21 81 81 36 C3 2C 36 EA 2C 36 9A')
    original_type = type(m)
    log, patches, cursor = [], [], []
    targets = frozenset((*range(0x8000,0x8101),*range(0x8181,0x8184),*range(0x7ED5,0x7ED8)))

    class RelocationMemory(original_type):
        def __getitem__(self, a):
            v = super().__getitem__(a)
            if isinstance(a,int) and a in targets:
                log.append((r[PC],a,'r',v))
            if a in (0x6309,0x630A):
                cursor.append(('read',r[PC],a,v))
            return v

        def __setitem__(self, a, v):
            if isinstance(a,int) and a in targets:
                log.append((r[PC],a,'w',v))
            if isinstance(a,int) and 0x7D54 <= a < 0x7E56 and r[PC] != 0x4009:
                patches.append((r[PC],a,self.banks[5][a-0x4000],v))
            if a in (0x6309,0x630A):
                cursor.append(('write',r[PC],a,v))
            if a == 0x8000 and r[PC] == 0x41A2:
                assert bytes(self.banks[5][0x3D54:0x3E56]) == station[0x2000:0x2102]
            return super().__setitem__(a,v)

    m.__class__ = RelocationMemory
    try:
        value = resume()
    finally:
        m.__class__ = original_type
    # Когда чтение дойдёт до #8181, три байта назначения уже послужили источником.
    expected = []
    for i in range(0x1C6A):
        src, dst = 0x65CE+i, 0x6322+i
        byte = station[src-0x6000]
        if src in targets:
            expected.append((0x4009,src,'r',byte))
        if dst in targets:
            expected.append((0x4009,dst,'w',byte))
    expected.append((0x41A2,0x8000,'w',0x81))
    for i in range(256):
        expected.extend([(0x41A4,0x8000+i,'r',0x81),(0x41A4,0x8001+i,'w',0x81)])
    expected.extend((0x41A9+3*i,0x8181+i,'w',b) for i,b in enumerate((0xC3,0xEA,0x9A)))
    assert log == expected
    assert station[0x309:0x30C] == bytes.fromhex('75 ED B0')
    assert cursor == [('read',0x6309,0x6309,0x75)] + [('read',0x630A,0x630A,0xED)]*767 + [
        ('write',0x42AC,0x6309,0x3D),('write',0x42AC,0x630A,0x99)], (Counter(cursor),cursor[:3],cursor[-4:])
    assert bytes(m.banks[5][0x2309:0x230C]) == bytes.fromhex('3D 99 B0')
    assert bytes(m[0x7C29:0x7C2C]) == station[0x1ED5:0x1ED8]
    assert bytes(m[0x7ED5:0x7ED8]) == station[0x2181:0x2184]
    entries = [(0x7D9A,4),(0x7DB6,5),(0x7DE2,6),(0x7E1A,7),(0x7D54,16),(0x7D78,35)]
    assert patches == [step for a,b in entries for step in ((0x426E,a,0,b),(0x4270,a+1,0,0))]
    rebuilt = bytearray(station[0x2000:0x2102])
    for a,b in entries:
        rebuilt[a-0x7D54] = b
    assert bytes(m.banks[5][0x3D54:0x3E56]) == rebuilt
    assert bytes(m[0x8000:0x8102]) == bytes([0x81])*257 + b'\x7E'
    assert bytes(m[0x8181:0x8184]) == bytes.fromhex('C3 EA 9A')
    return value, dict(cursor_reads=len(cursor)-2, cursor_writes=cursor[-2:], before_jump=station[0x2181:0x2184].hex(), vector_source_end=0x8100,
                       vector_copy_start=0x7D54, vector_copy_end=0x7E54, accesses=len(log), initialized_words=entries,
                       selected=[item for item in log if item[1] >= 0x80FF or item[1] < 0x8000],
                       access_sha256=sha256(json.dumps(log).encode()).hexdigest())


def verify():
    disasm = ROOT / 'Tools/Disasm'
    manifest = json.loads((disasm / 'Disk/Manifest.json').read_bytes())
    disk = (disasm / 'Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    slots = {row['slot']: row for row in manifest['entries']}
    base = slots[4]['offset']
    station = disk[base:base+0xA000]
    dos = (disasm / 'Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    layout = json.loads((disasm / 'Reports/SourceMap.json').read_bytes())

    # Вычисляем оба источника с учётом границы LDIR в InitializeStation.
    def word(data, offset):
        return int.from_bytes(data[offset:offset+2], 'little')

    source, target, count = (word(station, 0x319+i) for i in (1, 4, 7))
    assert (source, target, count) == (0x65CE, 0x6322, 0x1C6A)
    assert station[0x322:0x324] == b'\xed\xb0'
    origin = 0x7EB2-target + source-0x6000
    src, dst, size = (word(station, origin+i) for i in (1, 4, 7))
    assert (src, dst, size) == (0x7EC0, 0x4200, 256)
    assert station[origin+9:origin+14] == bytes.fromhex('ed b0 c3 00 42')
    split = target+count-src
    assert split == 204
    offsets = [a-0x6000+(source-target if a < target+count else 0) for a in range(src, src+size)]
    assert offsets == [*range(0x216C, 0x2238), *range(0x1F8C, 0x1FC0)]
    page = bytes(station[a] for a in offsets)
    parts = []
    # Получаем владельцев из реестра в порядке адресов назначения, включая начало внутри процедуры.
    for i, pos in enumerate(offsets):
        row, = (r for r in layout if r['slot']==4 and r['offset']<=pos<r['offset']+r['length'])
        if not parts or parts[-1]['path'] != row['path']:
            parts.append(dict(path=row['path'], disk_offset=base+pos, source_offset=pos,
                              original_entry=row['origin'], first_byte_in_file=pos-row['offset'],
                              destination=dst+i, length=0))
        parts[-1]['length'] += 1
    assert [p['length'] for p in parts] == [72, 9, 6, 25, 3, 2, 87, 24, 6, 10, 12]
    assert parts[7]['first_byte_in_file'] == 26 and parts[7]['original_entry'] == 0x7CC6
    assert page[0xE4:0xE7] == page[0x51:0x54] == bytes.fromhex('21 00 00')
    assert [word(station, 0x90FD+16*i+12) for i in (0, 8, 18)] == [0x7F35, 0x7F11, 0x7CF8]
    events = {}

    def observer(cpu, mouse, basic, follow):
        m, r = cpu.memory, cpu.registers

        def rom(image):
            m.memory[0] = image

        # Наблюдение в фиксированном банке 5. Снимки читаются вне процессорного журнала.
        with watch_addresses(cpu, [*range(src, src+size), *range(dst, dst+size)], 5) as log:
            result = follow()
            assert result['mouse_frames'] == 8
            x, y, reached = depart(cpu, mouse)
            assert r[PC] == dst and m.banks[5][0x3CF9] == 18
            actual = bytes(m.banks[5][0x200:0x300])
            assert actual == bytes(m.banks[5][0x3EC0:0x3FC0])
            assert [(i, a, b) for i, (a, b) in enumerate(zip(page, actual)) if a != b] == [(0x52, 0, 8)]
            # Проверяем чтение и запись каждого из 256 байтов, с первым выбором команды по #4200.
            expected = [event for i in range(size) for event in (
                ('read', src+i, 0x7EBB), ('write', dst+i, 0x7EBB))]
            assert log[-513:] == expected + [('read', dst, dst)]
            assert bytes(m.banks[2][:257]) == bytes([0x81])*257
            assert bytes(m.banks[2][0x181:0x184]) == bytes.fromhex('c3 ea 9a')
            assert all(word(m.banks[2], bus) == 0x8181 for bus in range(256))
            log.clear()
            run_with_rom(cpu, basic, dos, rom, 0x6000, step_limit=7000000)
            # После копирования до входа в ACTION выбираются команды и ключ DOS, остаток не читается.
            relay = [(op, a, pc) for op, a, pc in log if dst <= a < dst+size]
            assert max(a for _, a, _ in relay) == 0x4250 and all(op=='read' for op, _, _ in relay)
            assert [a for _, a, pc in relay if pc == 0x422B and a >= 0x4248] == list(range(0x4248, 0x4251))
            assert bytes(m.banks[5][0x200:0x300]) == actual
            assert actual[0x15:0x18].hex() == events['im2_copy']['before_jump']
            assert [(op,a,pc) for op,a,pc in relay if 0x4215 <= a < 0x4218] == [
                ('read',0x4215,0x4214), ('read',0x4216,0x4214), ('read',0x4217,0x4217)], relay[:36]
            log.clear()
            run_with_rom(cpu, basic, dos, rom, dst, step_limit=7000000)
            # Перекрывающееся заполнение сначала обнуляет байт, лишь затем читает его для следующего.
            erased = [event for a in range(dst, dst+size) for event in (
                ('write', a, 0x6026), ('read', a, 0x6026))]
            assert log == erased + [('write', a, 0x6040) for a in range(dst, dst+size)]
            offset = slots[17]['offset']+0x43
            assert bytes(m.banks[5][0x200:0x300]) == disk[offset:offset+256]
            events.update(button=[x,y], station_entries=reached, stack_at_action_boot=r[SP],
                          changed_destination=0x4252, item=8, position_of_unpatched_copy=0x42E5,
                          im2_addresses_checked=256, relay_read_limit=0x4250, unused_suffix_in_this_run=175,
                          context_accesses=dict(Counter(hex(pc) for _, _, pc in log)),
                          station_page_sha256=sha256(actual).hexdigest())
        return result

    import CheckBootBankFileReads as boot
    from unittest.mock import patch
    run = boot.run_with_rom

    def run_until(cpu, basic, dos, select, stop, *args, **options):
        def resume():
            return run(cpu, basic, dos, select, stop, *args, **options)
        if cpu.registers[PC] != 0x6300 or stop != 0x9A59:
            return resume()
        assert 'im2_copy' not in events
        value, events['im2_copy'] = track_im2_copy(cpu, station, resume)
        return value

    with patch.object(boot, 'run_with_rom', run_until), redirect_stdout(io.StringIO()):
        result = check(first_press_chord=True, activation_key=3, mouse_observer=observer)
    assert not result['trdos_calls_substituted'] and events['im2_copy']['accesses'] == 782
    return dict(passed=True, source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                original_disk_sha256=manifest['sha256'], ROM_sha256=result['ROM_sha256'],
                loaded_source=src, destination=dst, relocated_prefix=split, residual_bytes=size-split,
                parts=parts, trdos_calls_substituted=False, all_departures_verified=False,
                native_execution=False, assembly_executed=False, **events)


if __name__ == '__main__':
    report = verify()
    (ROOT / 'Tools/Disasm/Reports/StationRelayOriginVerification.json').write_text(
        json.dumps(report, indent=2, ensure_ascii=False)+'\n', encoding='utf8')
    print('PASS: 11 fragments, 204 + 52 bytes, 81 used before ACTION')
