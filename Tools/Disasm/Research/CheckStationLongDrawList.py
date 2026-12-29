"""Расширение станционного списка рисования в продолжении исходного ввода мыши.

Документация: ../../../Docs/UnclassifiedRanges.md#список-из-828-указателей
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json

import CheckShipSaleMouseOrigin as origin
from CheckStationFlightCycle import DISK, ENTRIES
from skoolkit.simutils import PC, SP, H, L, T

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT/'Tools/Disasm/Reports'
HEAD, WATCH, END = 0xF3DE, 0xF4DE, 0xFA58
HANDLER = 0x6774
FIRST_COUNT, LAST_COUNT = 138, 828


class LastAppend(Exception):
    """Возврат по слову из ROM после последнего добавления в наблюдаемой цепочке."""


def observe():
    reference = (REPORTS/'ShipSaleDrawStackBoundaryMouseOriginVerification.json').read_bytes()
    saved = json.loads(reference)
    disk_hash = sha256(DISK).hexdigest()
    assert saved['passed'] and saved['original_disk_sha256'] == disk_hash
    witness = saved['held_selection_witness']
    earlier = [tuple(row) for frame in witness['tail_access_frames'] for row in frame['accesses']]
    assert len(earlier) == 152 and HEAD + 2*(LAST_COUNT+1) == END
    pos = ENTRIES[4]['offset']
    station = DISK[pos:pos+0xA000]
    assert len(station) == 0xA000 and not any(station[WATCH-0x6000:])
    assert station[0x5E7F:0x5E91] == bytes.fromhex('C1702B71232336012336016069C1D1AF3CC9')
    assert station[0x5E3E:0x5E41] == bytes.fromhex('4e2346')
    started = {}
    appends = screens = interrupts = steps = cursor = 0
    low_sp = 65536
    histogram = Counter()
    continuation = dict(steps=0, interrupts=0, lowest_SP=65536, trace=[])
    previous = None

    def probe(cpu, prefix):
        nonlocal appends, screens, interrupts, steps, cursor, low_sp, previous
        m, r = cpu.memory, cpu.registers
        pc, sp = r[PC], r[SP]
        log = m.watched_accesses
        if 'end_ticks' in started:
            # После 828-й записи следим за тем же процессором, не меняя память и расписание IRQ.
            assert len(log) == cursor and continuation['steps'] < 20000
            continuation['steps'] += 1
            continuation['interrupts'] += int(pc == 0x9AEA)
            continuation['lowest_SP'] = min(continuation['lowest_SP'], sp)
            assert pc not in (0xCC01, 0x63D1) and pc >= 0x4000
            if pc in (0xA6B8, 0x63C3, 0x63C8, 0x63C9, 0x63CE, 0x6547, 0x4299):
                continuation['trace'].append([pc, sp])
            if pc == 0x63C8:
                assert sp == 0x4001 and m[pc] == 0xC5
                continuation['BC'] = 256*r[2] + r[3]
                continuation['rom_tail'] = bytes(m[0x3FFD:0x4000]).hex()
                continuation['rom_sha256'] = sha256(bytes(m.memory[0])).hexdigest()
            if pc == 0x63C9:
                assert previous == 0x63C8 and sp == 0x3FFF and m[0x4000] == r[2]
                assert bytes(m[0x3FFD:0x4000]).hex() == continuation['rom_tail'] == '99423c'
            if pc == 0x63CE:
                assert sp == 0x3FFF and bytes(m[pc:pc+3]) == bytes.fromhex('cd4765')
                continuation['return_intended'] = pc+3
            if pc == 0x6547:
                assert previous == 0x63CE and sp == 0x3FFD
                continuation['return_on_stack'] = m[sp] + 256*m[sp+1]
                assert continuation['return_on_stack'] == 0x4299
            if pc == 0x4299:
                # Останавливаемся до выполнения первого байта экранной области как инструкции.
                assert (sp, previous, m[previous]) == (0x3FFF, 0x654A, 0xC0)
                assert continuation['steps'] == 8466 and continuation['BC'] == 0
                assert continuation['trace'] == [[0xA6B8,0x400B],[0x63C3,0x4009],[0x63C8,0x4001],
                    [0x63C9,0x3FFF],[0x63CE,0x3FFF],[0x6547,0x3FFD],[0x4299,0x3FFF]]
                assert continuation['interrupts'] == 2 and continuation['lowest_SP'] == 0x3FFD
                assert bytes(m[0x3FFD:0x4000]).hex() == continuation['rom_tail']
                assert bytes(m.banks[0][END-0xC000-2:]) == bytes([1,1]) + bytes(65536-END)
                continuation.update(ret_PC=previous, ret_opcode=m[previous], new_list_accesses=0,
                                    additional_pointer=False, stop_before_screen_byte=True)
                raise LastAppend()
            previous = pc
            return
        if not started:
            assert (pc, sp, m.o7ffd) == (0xA49F, 0x5B05, 0x18) and log == earlier
            assert prefix['screen_stack_boundary'] == witness['screen_stack_boundary']
            assert prefix['completed_appends'] == witness['completed_appends']
            assert prefix['active_confirm_reached_from_ports']
            assert [i['current'] for i in prefix['MainLoop_routes']] == [2, 2, 2, 3]
            assert bytes(m.banks[0][0x34F4:]) == bytes(0x10000-0xF4F4)
            started.update(pc=pc, sp=sp, ticks=r[T], prefix_events=len(earlier))
        assert 0x4000 <= pc < 0x10000 and sp >= 0x4000 and steps < 12000000
        low_sp = min(low_sp, sp)
        if pc == 0x9AEA:
            interrupts += 1
        if pc == 0xCC01 and m.o7ffd & 7 == 0:
            appends += 1
            assert 256*r[H]+r[L] == HANDLER and sp == 0x5B09 - 10*appends
        if pc == 0xA49F and m.o7ffd & 7 == 0:
            count = FIRST_COUNT+appends
            assert appends == screens and sp == 0x5B05-10*appends and m.o7ffd == 0x18
            assert bytes(m[pc:pc+3]) == bytes.fromhex('e5d5c5')
            # Предыдущая запись после поиска замещается указателем, новый конец получает 0101.
            def matched(kind, address, site):
                nonlocal cursor
                assert log[cursor] == (kind, address, site), (cursor, log[cursor], kind, address, site)
                histogram[kind, site] += 1
                cursor += 1

            for n in range(128 if not screens else count, count+1):
                marker = HEAD+2*n
                for address in range(WATCH, marker, 2):
                    matched('read', address, 0xBE3E)
                    matched('read', address+1, 0xBE40)
                if marker > WATCH:
                    matched('write', marker-1, 0xBE80)
                    matched('write', marker-2, 0xBE82)
                matched('write', marker, 0xBE85)
                matched('write', marker+1, 0xBE88)
            assert cursor == len(log)
            # Берём физический снимок отдельно от наблюдателя обращений CPU.
            actual = bytes(m.banks[0][WATCH-0xC000:])
            assert actual == HANDLER.to_bytes(2, 'little')*(count-128) + b'\x01\x01' + bytes(65536-marker-2)
            screens += 1
            if count == LAST_COUNT:
                assert sp == 0x4011 and marker == 0xFA56
                started.update(end_ticks=r[T], end_pc=pc, end_sp=sp, remaining_zero_bytes=65536-marker-2)
                return
        steps += 1

    try:
        origin.check(held_confirm_to_models=True, trace_draw_tail_write=True, trace_draw_tail_read=True,
                     trace_draw_stack_boundary=True, draw_observer=probe)
    except LastAppend:
        assert appends == 690 and screens == 691 and cursor == 493502
    else:
        raise AssertionError('Не достигнут конец наблюдения')
    assert reference == (REPORTS/'ShipSaleDrawStackBoundaryMouseOriginVerification.json').read_bytes()
    assert sum(n for (kind, _), n in histogram.items() if kind == 'read') == 490700
    return dict(passed=True, original_disk_sha256=disk_hash, original_slot=4,
                script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                scenario_sha256=sha256(Path(origin.__file__).read_bytes()).hexdigest(),
                reference_sha256=sha256(reference).hexdigest(),
                after_last_append=continuation,
                checkpoints=started, initial_list_count=FIRST_COUNT, final_list_count=LAST_COUNT,
                following_appends=appends, following_instructions=steps, following_ISR_entries=interrupts,
                minimum_SP=low_sp, same_simulator_and_interrupt_schedule=True,
                original_mouse_scenario=True, physical_bank=0, observed_from=WATCH,
                events=cursor, by_site={f'{kind}_{site:04X}': n for (kind, site), n in sorted(histogram.items())},
                pointer=HANDLER, read_extent=[WATCH, END-2], written_extent=[WATCH, END],
                marker=END-2, written_bytes=END-WATCH, new_bytes=END-0xF4F4,
                original_bytes_sha256=sha256(station[WATCH-0x6000:END-0x6000]).hexdigest(),
                first_remaining_file_offset=END-0x6000,
                maximum_list_length_proved=False, screen_integrity_assumed=False,
                native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    result = observe()
    (REPORTS/'StationLongDrawListVerification.json').write_text(
        json.dumps(result, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
    print(result['written_extent'], result['events'], result['minimum_SP'])
