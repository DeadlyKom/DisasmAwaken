"""Возврат по рабочим байтам двух вершин и исполнение хвоста ACTION.

Документация в ../../../Docs/ActionArchivedFileEnd.md#переход-через-стек-вершин
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckActionTailVertexDecrement import (ACTION_START, DISK, ENTRY, PC, SP, ROOT, REPORTS,
                                            SCRATCH, TraceMemory, PortTrace, Simulator, boot, payload)
from skoolkit.simutils import A, C, F, H, L, IFF, R, T


FIRST = 0xF869
POINTS = bytes.fromhex('28 01 e2 ff 69 f8 00 e0 ff 78')
WATCH = {0xA188, 0x8F22, 0x8F70, 0x8F7E, 0x8E04, 0x8E05, 0x9B8E, 0x9E99, 0x9E9A,
         0xD2D8, 0xD2D9, 0x9F1C, 0x9F1D, 0xD699, 0xD7AC}


class VertexReturnMemory(TraceMemory):
    def observe(self, address, mode, value):
        # различаем адреса заголовка в банке 4 и кода заливки в банке 0
        if address in WATCH:
            self.events.append((self.pc, address, mode, value, self.o7ffd))
        if self.o7ffd & 7 == 0 and address >= 0xF866:
            self.tail.append((self.step, self.pc, address, mode, value))


def scene(snapshot, y):
    # запись 8 задаёт St11, запись 9 проецируется после неё и оставляет в стеке две точки
    banks, registers = snapshot
    m = VertexReturnMemory(banks=[bank.copy() for bank in banks], out7ffd=16)
    m.events, m.writes, m.tail = [], [], []
    for n in range(10):
        if n == 8:
            fields = (400, y, 1761, 0xEC, 192)
        elif n == 9:
            fields = (640, -280, 1300, 0, 0x8080)
        else:
            fields = ({2: 640, 4: 2}.get(n, 0), 0, 0x2100 + 256*n, 0, 0x99 if n == 2 else 0)
        for j, v in enumerate(fields):
            a = 0xA100 + 64*n + 2*j
            m[a], m[a+1] = v & 255, (v >> 8) & 255
    m[0xA380], m[0xA381] = 0xFF, 0x80
    cpu = Simulator(m)
    cpu.registers[:] = registers
    ports = PortTrace(cpu)
    cpu.set_tracer(ports)
    return cpu, m, ports


def check_mask(action):
    # исходный C обнуляется, пары битов задают взаимоисключающие стороны по двум осям
    assert action[0x7EFF:0x7F06] == bytes.fromhex('0e007e2c2cfe80')
    assert action[0x7F75:0x7F7C] == bytes.fromhex('cbc17ea7fa9ddf')
    assert action[0x7F9D:0x7FA9] == bytes.fromhex('cbd92c7907070707eef0b177')
    # через SET 3,C входят только 8, 9, A, затем старшая тетрада дополняется
    results = [((c << 4) ^ 0xF0) | c for c in (8, 9, 10)]
    assert results == [0x78, 0x69, 0x5A]
    assert min(0xF800 + v for v in results if v >= 0x66) == FIRST
    return results


def execute(snapshot, action, model, y):
    cpu, m, ports = scene(snapshot, y)
    r = cpu.registers
    # сверяем ключевые команды с ACTION до установки изменяемых операндов
    for pc, code in ((0xDEB3, '77'), (0xE4FE, '7efe01c8'), (0xDB97, 'e5'),
                     (0xDFA8, '77'), (0xE4BA, 'e1228d9b'), (0xD5C9, '3a8e9b6f'),
                     (0xAAF0, 'eda0eda0'), (0xD5DA, '9632acd7'), (0xD698, '31008e'),
                     (0xD7AB, '18fe'), (0xD79F, 'c9')):
        raw = bytes.fromhex(code)
        assert bytes(m[pc:pc+len(raw)]) == action[pc-0x6000:pc-0x6000+len(raw)] == raw
    assert action[0x3E99:0x3E9B] == bytes.fromhex('d8d2')
    assert bytes(m.banks[4][0x12D8:0x12DA]) == model[0x12D8:0x12DA] == bytes.fromhex('2314')
    indices, nodes, route = [], [], []
    start = None
    for step in range(170000):
        pc = r[PC]
        if pc in (0, 0xA880):
            break
        assert pc >= 0x4000
        if m.o7ffd == 16:
            hl = 256*r[H] + r[L]
            if pc == 0xE4BA:
                nodes.append(r[SP]-3)
            if pc == ENTRY:
                indices.append(r[L])
                if len(indices) == 11:
                    port_index = len(ports.writes)
            if len(indices) == 10 and pc == 0xDB97 and r[SP] == 0x8E07:
                assert hl == 248
                route.append((step, pc))
            if len(indices) == 10 and pc == 0xDFA8 and hl == 0x8E04:
                # первая точка справа и выше поля, младший байт второй абсциссы уже записан
                assert bytes(m[0x8E00:0x8E04]) == POINTS[:4] and m[0x8E05] == 0xF8
                assert r[C] == 9 and r[A] == ((9 << 4) ^ 0xF0) | 9
                route.append((step, pc))
            if pc == 0xE4FE and hl == 0x8F7E:
                assert bytes(m[0x8E00:0x8E0A]) == POINTS
                assert m[hl] == (0x1E if y == 64 else 1)
                route.append((step, pc))
            if len(indices) == 11 and pc in (0xD5D0, 0xD698, 0xD7AB, 0xD79F):
                route.append((step, pc))
                assert bytes(m[0x8E00:0x8E0A]) == POINTS
                if pc == 0xD5D0:
                    assert bytes(m[0x9F1C:0x9F1E]) == model[0x12D8:0x12DA]
                    assert ports.writes[port_index:] == [(0x7FFD, 20), (0x7FFD, 16)]
                if pc == 0xD698:
                    assert bytes(m[pc:pc+3]) == bytes.fromhex('31048e') and r[SP] == 0xBFF2
                if pc == 0xD7AB:
                    assert m[pc+1] == (6 - 0x14) & 255 and pc+2+6-0x14 == 0xD79F
                if pc in (0xD7AB, 0xD79F):
                    assert r[SP] == 0x8E04 and not r[IFF]
            if pc == FIRST:
                # код уже использовал пару заливки, её второй байт отличен от исходного нуля
                assert start is None and r[SP] == 0x8E06 and r[H] == 255
                assert (r[A], r[F]) == (0xFF, 0xBB)
                assert bytes(m[0xF866:0x10000]) == bytes(0xFFDF-0xF866) + b'\x8c' + bytes(32)
                start, initial = step, list(r)
            if start is not None:
                assert pc == FIRST + step - start
                assert m[pc] == (0x8C if pc == 0xFFDF else 0)
                if pc in (FIRST, 0xFF7F, 0xFFDE, 0xFFDF, 0xFFE0, 0xFFFF):
                    route.append((step, pc))
        # в протокол попадают только собственные операции процессора
        m.pc, m.step, m.recording = pc, step, True
        cpu.run()
        m.recording = False
    else:
        raise AssertionError((y, pc))

    assert m.o7ffd == 16 and nodes[:10] == [14*i + 0x8F00 for i in (*range(7,-1,-1), 8, 9)]
    assert indices[:10] == [0]*8 + [0xEE, 2]
    assert [p for _, p in route[:3]] == [0xDB97, 0xDFA8, 0xE4FE]
    # на десятой проекции именно эти две записи дали слово, которое затем снято со стека
    stores = [e for e in m.events if e[1] in (0x8E04, 0x8E05) and e[2] == 'w']
    assert stores[-2:] == [(0xDB97, 0x8E05, 'w', 0xF8, 16), (0xDFA8, 0x8E04, 'w', 0x69, 16)]
    early = [e for e in m.tail if start is None or e[0] < start]
    assert early and {e[2] for e in early} == SCRATCH
    last_pair = [e for e in early if e[3] == 'w'][-2:]
    assert [(p, a, v) for _, p, a, _, v in last_pair] == [(0xD3AE, 0xFFDE, 0), (0xD3AE, 0xFFDF, 140)]
    summary = dict(y=y, instructions=step, stop_pc=pc, indices=indices, nodes=nodes, step_pc=route,
                   projected_bytes=POINTS.hex(), last_scratch_writes=last_pair)
    if y == 65:
        assert pc == 0xA880 and len(nodes) == len(indices) == 10 and start is None
        assert (0xE4FE, 0x8F7E, 'r', 1, 16) in m.events
        return summary

    # проверяем выбор неверного индекса, обе смены страницы, восстановление банка 0 и рабочий SP
    assert nodes[10:] == [0x8F1E] and indices[10:] == [0x99]
    chain = [(0xE131, 0xA188, 'r', 0x99, 16), (0xE49E, 0x8F22, 'w', 0x99, 16),
             (0xE469, 0x8F70, 'w', 0x7E, 16), (0xE46F, 0x8F7E, 'w', 1, 16),
             (0xDEBD, 0x8F7E, 'r', 1, 16), (0xDEB3, 0x8F7E, 'w', 0x1E, 16),
             (0xE4FE, 0x8F70, 'r', 0x7E, 16), *stores[-2:],
             (0xE4FE, 0x8F7E, 'r', 0x1E, 16), (0xE4BA, 0x8F22, 'r', 0x99, 16),
             (0xE4BB, 0x9B8E, 'w', 0x99, 16), (0xD5C9, 0x9B8E, 'r', 0x99, 16),
             (0xAAE4, 0x9E99, 'r', 0xD8, 16), (0xAAE6, 0x9E9A, 'r', 0xD2, 16),
             (0xAAF0, 0xD2D8, 'r', 0x23, 20), (0xAAF0, 0x9F1C, 'w', 0x23, 20),
             (0xAAF2, 0xD2D9, 'r', 0x14, 20), (0xAAF2, 0x9F1D, 'w', 0x14, 20),
             (0xD5D5, 0xD699, 'w', 4, 16), (0xD5DA, 0x9F1D, 'r', 0x14, 16),
             (0xD5DB, 0xD7AC, 'w', 0xF2, 16), (0xD698, 0xD699, 'r', 4, 16),
             (0xD7AB, 0xD7AC, 'r', 0xF2, 16), (0xD79F, 0x8E04, 'r', 0x69, 16),
             (0xD79F, 0x8E05, 'r', 0xF8, 16)]
    # первые десять вызовов также устанавливают 04, выделяем последнюю пару по входу в узел
    boundary = m.events.index((0xE4BA, 0x8F22, 'r', 0x99, 16))
    assert [e for e in m.events[:boundary] if e in chain[:10]] == chain[:10]
    assert [e for e in m.events[boundary:] if e in chain] == chain[10:]
    assert [p for _, p in route[3:7]] == [0xD5D0, 0xD698, 0xD7AB, 0xD79F]
    assert start == route[6][0]+1 and pc == 0 and step-start == 0x10000-FIRST
    # каждый байт был прочитан как команда, скрытых обращений в этом интервале нет
    fetches = [(start + a-FIRST, a, a, 'r', 0x8C if a == 0xFFDF else 0) for a in range(FIRST, 0x10000)]
    assert early + fetches == m.tail
    # ADC A,H с входным переносом даёт FF и флаги S, Y, H, X, C, остальные команды NOP
    initial[PC], initial[F] = 0, 0xB9
    initial[R] = (initial[R] & 128) | ((initial[R] + len(fetches)) & 127)
    initial[T] += 4*len(fetches)
    assert initial == list(r)
    summary.update(first_pc=FIRST, last_pc=0xFFFF, fetch_count=len(fetches), sp_after_ret=0x8E06,
                   executed_bytes_sha256=sha256(bytes(e[4] for e in fetches)).hexdigest(),
                   adc_a_h_pc=0xFFDF, af_before=0xFFBB, af_after=0xFFB9, pc_address_mode_value_page=chain)
    return summary


def verify_point_fields(action, model, trial):
    # Проверка происхождения каждого из двух байтов по отдельному владельцу и полю структуры.
    from VerifySources import structure_symbols
    symbols = json.loads((REPORTS / 'Symbols.json').read_bytes())
    fields = structure_symbols()
    left = symbols['ActionObjectPointers.Offset98.Target']
    right = symbols['ActionObjectPointers.Offset9A.Target']
    assert left == 0x9E98 and right == left + fields['FOBJECTDATAPOINTER']
    for address in (left, right):
        start = address - 0x6000
        assert action[start:start+2] == symbols['ActionModels.CRG1'].to_bytes(2, 'little')
    source = int.from_bytes(action[left-0x6000+1:right-0x6000+1], 'little')
    assert source == symbols['ActionModels.R128A_09'] + fields['FACTIONMODELPRIMITIVE4.VERTEX3']
    assert source + 1 == symbols['ActionModels.R128A_0A'] + fields['FACTIONMODELPRIMITIVE4.HEADER']
    header = model[source-0xC000:source-0xC000+2]
    assert header == bytes.fromhex('23 14')
    assert 0xD7AD + 6 - header[1] == symbols['Action.ProjectRenderVertexGroup.ReturnViaSP'] == 0xD79F
    points = bytes.fromhex(trial['projected_bytes'])
    first = fields['FRENDERPROJECTEDPOINT.CLIPCODE']
    second = fields['FRENDERPROJECTEDPOINT'] + fields['FRENDERPROJECTEDPOINT.SECOND']
    assert first + 1 == second and trial['sp_after_ret'] == 0x8E00 + first + 2
    assert points[first] + 256*points[second] == trial['first_pc'] == FIRST
    # Счётчик относится только к ранее проверенной непрерывной цепочке без пропусков.
    mapping = (REPORTS / 'SourceMap.json').read_bytes()
    open_bytes = {0x6000 + n for row in json.loads(mapping)
                  if row['slot'] == 17 and row['kind'] == 'unclassified'
                  for n in range(row['offset'], row['offset'] + row['length'])}
    executed = set(range(trial['first_pc'], trial['last_pc'] + 1))
    assert len(executed) == trial['fetch_count'] and len(open_bytes) == 1777
    assert open_bytes - executed == {0xF866, 0xF867, 0xF868}
    return dict(pointer_entries=[left, right], object_address=source, header_hex=header.hex(),
                return_word_offsets=[first, second], source_map_sha256=sha256(mapping).hexdigest(),
                unclassified_addresses_executed=len(open_bytes & executed),
                unclassified_addresses_outside_trace=sorted(open_bytes - executed),
                helper_sha256=sha256(Path(__file__).with_name('CheckActionTailVertexDecrement.py').read_bytes()).hexdigest())


def main():
    action, model = payload(17), payload(24)
    assert DISK == (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert DISK[ACTION_START:ACTION_START+len(action)] == action and not any(action[0x9866:])
    model_start = 256*(16*DISK[24*16 + 15] + DISK[24*16 + 14])
    assert model_start == 321792 and DISK[model_start:model_start+len(model)] == model
    snapshot = boot(action)
    result = dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                  source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  action_slot=17, action_start=ACTION_START, tail_bank=0, first_action_offset=FIRST-0x6000,
                  first_disk_offset=ACTION_START+FIRST-0x6000, last_disk_offset=ACTION_START+0x9FFF,
                  original_interval_sha256=sha256(action[FIRST-0x6000:]).hexdigest(),
                  object3d_slot=24, header_bank=4, header_offset=0x12D8, header_disk_offset=model_start+0x12D8,
                  projection_mask_values_at_DFA8=check_mask(action),
                  trial=execute(snapshot, action, model, 64), control=execute(snapshot, action, model, 65),
                  boot_disk_calls_substituted=True, prepared_objects=True, interrupts_delivered=False,
                  first_rom_instruction_executed=False, natural_game_scene_proved=False,
                  historical_purpose_established=False, native_execution=False, assembly_executed=False)
    result['physical_fields'] = verify_point_fields(action, model, result['trial'])
    (REPORTS / 'ActionTailVertexReturnVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Проверены переход через #8E04, команды #F869..#FFFF и контроль Y=65')


if __name__ == '__main__':
    main()
