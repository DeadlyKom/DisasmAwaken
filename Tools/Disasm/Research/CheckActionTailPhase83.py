"""Путь фазы #83 из очереди St11 до записи ROM во весь нулевой хвост ACTION.

Документация в ../../../Docs/ActionArchivedFileEnd.md#фаза-83-и-запись-rom-в-хвост-action
"""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckSt11OccupiedNodeRaster import QueueMemory, Simulator, PortTrace
from CheckSt11PhaseCopy import boot_state, DISK, REPORTS, payload, PC, SP, H, ENTRY, BUFFER
from skoolkit.simutils import F, IYh, IYl, IFF


ROOT = Path(__file__).resolve().parents[3]
FIRST, END = 0xF866, 0x10000
SCRATCH = (0xFFDE, 0xFFDF)
ROM_HASH = '8d93c3342321e9d1e51d60afcd7d15f6a7afd978c231b43435a7c0757c60b9a3'
WATCH = {0x8F22, 0x8F7E, 0x9B8E, 0x9E83, 0x9E84, 0x40CA, 0x9F1D, 0xD7AC,
         0x5C51, 0x5C52, 0x8DFC, 0x8DFD}


class TraceMemory(QueueMemory):
    def observe(self, address, mode, value):
        # В верхнем окне учитываем только физический банк 0.
        page = self.o7ffd & 7
        if page == 0 and FIRST <= address < END:
            self.tail.append((self.step, self.pc, address, mode, value))
        if address in WATCH and (address < 0xC000 or page == 0):
            self.links.append((self.pc, address, mode, value))


def physical_ranges(action):
    # Сверяем физическое положение каждого промежутка с содержимым исходного диска.
    source_map = json.loads((REPORTS / 'SourceMap.json').read_bytes())
    ranges = []
    cursor = FIRST
    for part in source_map:
        if part['slot'] != 17 or part['offset'] < FIRST - 0x6000:
            continue
        size = part['length']
        assert part['offset'] + 0x6000 == cursor
        data = action[part['offset']:part['offset'] + size]
        assert sha256(data).hexdigest() == part['sha256'] and not any(data)
        if part['kind'] == 'unclassified':
            assert data == (ROOT / part['path']).read_bytes()
            ranges.append((cursor, cursor + size))
        cursor += size
    assert cursor == END and len(ranges) == 41 and sum(b - a for a, b in ranges) == 1777
    return ranges


def scene(snapshot, y):
    # Десять видимых записей. Фаза третьей записи и чётные индексы моделей в опытах одинаковы.
    banks, registers = snapshot
    mem = TraceMemory(banks=[bank.copy() for bank in banks], out7ffd=16)
    mem.events, mem.writes, mem.tail, mem.links = [], [], [], []
    cpu = Simulator(mem)
    cpu.registers[:] = registers
    ports = PortTrace(cpu)
    cpu.set_tracer(ports)
    assert sha256(bytes(mem[0:0x4000])).hexdigest() == ROM_HASH
    assert registers[PC] == 0xA85E and registers[SP] == 0xBFFC
    assert bytes(mem[0x5C51:0x5C53]) == bytes(mem[0x8DFC:0x8DFE]) == b'\0\0'
    for n in range(10):
        x = {2: 640, 4: 2}.get(n, 0)
        fields = ((400, y, 1761, 0xEC, 192) if n == 9 else
                  (x, 0, 0x2100 + 256*n, 0, 0x83 if n == 2 else 0))
        for j, value in enumerate(fields):
            a = 0xA100 + 64*n + 2*j
            mem[a], mem[a+1] = value & 255, value >> 8
    mem[0xA380], mem[0xA381] = 0xFF, 0x80
    assert [mem[0xA106 + 64*n] for n in range(10)] == [0]*9 + [0xEC]
    return cpu, mem, ports


def execute(snapshot, action, ranges, y):
    cpu, m, ports = scene(snapshot, y)
    r = cpu.registers
    copies, path, note_pcs = [], [], []
    before_reset = None
    source = None
    checkpoints = (0xD7AB, 0xD75E, 0xD75F, 0x0010, 0x15F2, 0x15F4, 0x162C,
                   0xAFF3, 0xBBB5, 0xBBC7, 0xBBE8, 0xBBEA, 0x0000, 0x11CB, 0x11DC)
    for step in range(180000):
        pc = r[PC]
        hl = 256*r[H] + r[H+1]
        assert not (0x3D00 <= pc < 0x3E00) and not (m.o7ffd == 16 and pc >= FIRST)
        if pc == 0xA880 and m.o7ffd == 16:
            assert y == 65 and r[SP] == 0xBFFC
            break
        if pc == ENTRY:
            copies.append(r[H+1])
            if len(copies) == 11:
                assert copies[-1] == 0x83 and m.o7ffd == 16
                assert bytes(m[0x9E83:0x9E85]) == action[0x3E83:0x3E85] == bytes.fromhex('c940')
                source = bytes(m[0x40C9:0x40C9 + 1980])
                assert source[1] == 0x55
                first_out = len(ports.writes)
        if source is not None:
            if pc == 0xD5D0:
                assert bytes(m[BUFFER:0xA6D8]) == source and m.o7ffd == 16
                assert ports.writes[first_out:] == [(0x7FFD, 20), (0x7FFD, 16)]
            if pc in checkpoints and (pc != 0x11DC or hl == 0xFFFF):
                assert m.o7ffd == 16
                path.append(pc)
            if pc == 0xD7AB:
                assert bytes(m[pc:pc+2]) == bytes.fromhex('18b1') and r[SP] == 0x8E04
                assert bytes(m[0xD75D:0xD760]) == action[0x775D:0x7760] == bytes.fromhex('c2a0d7')
            if pc == 0x162C:
                assert hl == 0xAFF3 and bytes(m[0:2]) == bytes.fromhex('f3af')
            if pc == 0xAFF3:
                assert bytes(m[pc:pc+2]) == action[0x4FF3:0x4FF5] == bytes.fromhex('fde9')
                assert 256*r[IYh] + r[IYl] == 0xBBB5
            if 0xBBB5 <= pc <= 0xBBEA:
                note_pcs.append(pc)
                if pc == 0xBBB5:
                    assert bytes(m[pc:0xBBEB]) == action[0x5BB5:0x5BEB] and r[SP] == 0x8DFE
                if pc == 0xBBEA:
                    assert m[pc] == 0xE0 and r[SP] == 0x8DFC and not (r[F] & 4)
            if pc == 0:
                assert r[SP] == 0x8DFE and before_reset is None
                before_reset = [bank.copy() for bank in m.banks]
                reset_step = step
            if pc == 0x11DE and hl == FIRST:
                assert m.o7ffd == 16 and not r[IFF]
                break
        m.pc, m.step, m.recording = pc, step, True
        cpu.run()
        m.recording = False
    else:
        raise AssertionError((y, pc))

    # Разделяем раннее временное слово заливки и запись ROM по убывающим адресам.
    assert copies[:10] == [0]*9 + [0xEE]
    old = [e for e in m.tail if e[1] != 0x11DC]
    assert {e[2] for e in old} == set(SCRATCH)
    counts = Counter(e[3] for e in old)
    assert counts['w'] == counts['r']
    writes = [e for e in m.tail if e[1] == 0x11DC]
    result = dict(y9=y, instructions=step, stop=pc, copy_indices=copies,
                  scratch_byte_writes=len(old)//2, scratch_byte_reads=len(old)//2,
                  rom_tail_writes=len(writes))
    if y == 65:
        assert copies == [0]*9 + [0xEE] and not writes
        assert (0xE4FE, 0x8F7E, 'r', 1) in m.links
        return result

    # Доказываем перенос от фазы через узел очереди к смещению JR и чтения обоих нулевых слов.
    expected = [(0xE49E, 0x8F22, 'w', 0x83), (0xE46F, 0x8F7E, 'w', 1),
                (0xDEB3, 0x8F7E, 'w', 0x1E), (0xE4FE, 0x8F7E, 'r', 0x1E),
                (0xE4BA, 0x8F22, 'r', 0x83), (0xE4BB, 0x9B8E, 'w', 0x83),
                (0xD5C9, 0x9B8E, 'r', 0x83), (0xAAE4, 0x9E83, 'r', 0xC9),
                (0xAAE6, 0x9E84, 'r', 0x40), (0xAAF2, 0x40CA, 'r', 0x55),
                (0xAAF2, 0x9F1D, 'w', 0x55), (0xD5DA, 0x9F1D, 'r', 0x55),
                (0xD5DB, 0xD7AC, 'w', 0xB1), (0xD7AB, 0xD7AC, 'r', 0xB1),
                (0x15F4, 0x5C51, 'r', 0), (0x15F4, 0x5C52, 'r', 0),
                (0xBBEA, 0x8DFC, 'r', 0), (0xBBEA, 0x8DFD, 'r', 0)]
    assert [event for event in m.links if event in expected] == expected
    assert not any(mode == 'w' and address in (0x5C51, 0x5C52, 0x8DFC, 0x8DFD)
                   for _, address, mode, _ in m.links)
    assert path == list(checkpoints) and len(note_pcs) == 48 and len(copies) == 11
    assert ports.writes[first_out:] == [(0x7FFD, 20), (0x7FFD, 16), (0x07FE, 7)]
    assert [(a, mode, v) for _, _, a, mode, v in writes] == [
        (a, 'w', 2) for a in range(END - 1, FIRST - 1, -1)]
    assert writes[0][0] > reset_step > old[-1][0]
    before_reset[0][FIRST - 0xC000:] = bytes([2]) * (END - FIRST)
    assert before_reset == m.banks
    hit = {e[2] for e in writes}
    assert all(set(range(a, b)) <= hit for a, b in ranges)
    result.update(copy_source=0x40C9, copy_length=len(source), copy_sha256=sha256(source).hexdigest(),
                  milestones=path, links_pc_address_mode_value=expected,
                  author_notes_instructions=len(note_pcs), reset_step=reset_step,
                  first_rom_write=writes[0][0], last_rom_write=writes[-1][0],
                  unclassified_ranges_written=len(ranges), unclassified_bytes_written=sum(b-a for a, b in ranges),
                  all_banks_checked_from_reset_entry=True, prior_tail_accesses_only_polygon_scratch=True)
    return result


def main():
    action = payload(17)
    assert DISK == (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert DISK[236288:236288+0xA000] == action
    ranges = physical_ranges(action)
    snapshot = boot_state()
    result = dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(), rom_128_1_sha256=ROM_HASH,
                  source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  phase=0x83, x2=640, x4=2, profile=execute(snapshot, action, ranges, 64),
                  control=execute(snapshot, action, ranges, 65), boot_disk_calls_substituted=True,
                  uses_zero_CURCHL_and_zero_word_8DFC=True, prepared_scene=True,
                  interrupts_delivered=False, natural_game_scene_proved=False,
                  historical_purpose_established=False, native_execution=False, assembly_executed=False)
    (REPORTS / 'ActionTailPhase83Verification.json').write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверены 41 промежуток ACTION, 1777 байтов и контроль смещения по Y')


if __name__ == '__main__':
    main()
