"""Уменьшение байтов банка 0 после перехода внутрь SLL L.

Документация в ../../../Docs/ActionArchivedFileEnd.md#уменьшение-байтов-через-второй-байт-sll-l
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from struct import pack

from CheckSt11PhaseCopy import TrackedStorage, put, Simulator, trace_flight, payload, PC, SP
from CheckActionTailPhase83 import ROOT, REPORTS, DISK, ENTRY, H, ROM_HASH, TraceMemory, PortTrace
from skoolkit.simutils import A, L, F


# фаза, адрес и смещение заголовка в ACTION, показатель, исходный JR и цель после замены
HEADERS = {
    0x63: (0x79D3, 0x1C10, 0xCD, 0xD7AB, 0xD7E6),
    0x65: (0xBED4, 0x5ED4, 0x8E, 0xD9B8, 0xDA32),
    0x71: (0x6BDA, 0x0E17, 0xCB, 0xD9B8, 0xD9F5),
}
ACTION_START = 236288
SCRATCH = {0xFFDE, 0xFFDF}
RANGES = ((0xFF80, 0xFFDD), (0xFFDE, 0xFFFF))
PATCH = ((0xD5DB, 0xD7AC), (0xD5DE, 0xD7C7), (0xD5E1, 0xD9B9))


class BootMemory(TrackedStorage):
    registers = None

    def __setitem__(self, address, value):
        # учитываем даже запись прежнего значения после установки файла в RAM
        if self.registers is not None and address >= 0xFF7F and self.o7ffd & 7 == 0:
            self.stores.append((self.registers[PC], address, value))
        super().__setitem__(address, value)


def boot(action):
    memory = BootMemory(out7ffd=16)
    put(memory, 0x6000, action)
    cpu = Simulator(memory, {'PC': 0x6000, 'SP': 0x5FFF, 'IY': 0x5C3A})
    memory.registers, memory.stores = cpu.registers, []
    result = trace_flight(['--frames', '2'], boot_simulator=cpu, save_reports=False)
    assert result['reason'] == 'requested_frame_entries' and memory.o7ffd == 16
    assert cpu.registers[PC] == 0xA85E and cpu.registers[SP] == 0xBFFC
    assert not memory.stores and bytes(memory.banks[0][0x3F7F:]) == action[0x9F7F:]
    return memory.banks, list(cpu.registers)


class VertexMemory(TraceMemory):
    def observe(self, address, mode, value):
        # верхние адреса указателей и команд относятся к физическому банку 0
        if self.o7ffd & 7 == 0 and address >= 0xF866:
            self.tail.append((self.step, self.pc, address, mode, value))
        if address in self.watch:
            self.events.append((self.pc, address, mode, value, self.o7ffd))


def scene(snapshot, y, phase1, phase2, source):
    # расстановка десяти записей совпадает со сценой проверки фазы 83
    banks, registers = snapshot
    m = VertexMemory(banks=[b.copy() for b in banks], out7ffd=16)
    m.events, m.writes, m.tail = [], [], []
    m.watch = {0xA188, 0x8F22, 0x8F7E, 0x9B8E, 0x9E00 + phase1, 0x9E01 + phase1,
               source + 1, 0x9F1D, 0xD7AC, 0xD7C7, 0xD9B9}
    assert sha256(bytes(m[0:0x4000])).hexdigest() == ROM_HASH
    for n in range(10):
        x = {2: 640, 4: 2}.get(n, 0)
        angles = phase1 + 256*phase2 if n == 2 else 0
        fields = (400, y, 1761, 0xEC, 192) if n == 9 else (x, 0, 0x2100 + 256*n, 0, angles)
        for j, v in enumerate(fields):
            a = 0xA100 + 64*n + 2*j
            m[a], m[a+1] = v & 255, v >> 8
    m[0xA380], m[0xA381] = 0xFF, 0x80
    assert [m[0xA106 + 64*n] for n in range(10)] == [0]*9 + [0xEC]
    cpu = Simulator(m)
    cpu.registers[:] = registers
    ports = PortTrace(cpu)
    cpu.set_tracer(ports)
    return cpu, m, ports


def observation(snapshot, action, phase1, phase2, y):
    source, offset, exponent, branch, dec = HEADERS[phase1]
    cpu, m, ports = scene(snapshot, y, phase1, phase2, source)
    r = cpu.registers
    displacement = (6 - exponent) & 255
    assert branch + 2 + displacement == dec
    # сверяем команды с диском до изменения трёх смещений JR
    for address, raw in ((0xD5D8, '3e069632acd732c7d732b9d9'), (branch, '18fe'),
                         (dec-1, 'cb35'), (0xD7A4, '6f07e601ed4467'), (0xD9AE, '6f07e601ed4467')):
        size = len(bytes.fromhex(raw))
        assert bytes(m[address:address+size]) == action[address-0x6000:address-0x6000+size] == bytes.fromhex(raw)
    assert offset == source - 0x6000 + (0x23D if source < 0x7F8F else 0)
    assert action[offset + 1] == exponent
    assert action[0x3E00+phase1:0x3E02+phase1] == source.to_bytes(2, 'little')
    copies, operations = [], []
    entry_step = None
    positive = 0
    previous = None
    local = None
    # с начала кадра меняет память только код Z80, останов перед чтением двенадцатого узла
    for step in range(230000):
        pc = r[PC]
        assert 0x4000 <= pc < 0xF866 or m.o7ffd & 7
        if m.o7ffd == 16 and pc == 0xA880:
            assert y == 65
            break
        if m.o7ffd == 16 and pc == 0xE4BA and len(copies) == 11:
            assert y == 64
            break
        if pc == ENTRY:
            assert m.o7ffd == 16
            copies.append(r[L])
            if len(copies) == 11:
                assert r[L] == phase1 and y == 64
                assert bytes(m[source:source+2]) == action[offset:offset+2]
                assert bytes(m[0xFFDE:0xFFE0]) == bytes.fromhex('4d8d')
                assert bytes(m[0xFF7F:0xFFDE]) == action[0x9F7F:0x9FDE]
                assert bytes(m[0xFFE0:0x10000]) == action[0x9FE0:]
                entry_step, start_out = step, len(ports.writes)
        if entry_step is not None and m.o7ffd == 16:
            if pc == 0xD5D0:
                assert ports.writes[start_out:] == [(0x7FFD, 20), (0x7FFD, 16)]
                assert bytes(m[0x9F1C:0x9F1E]) == action[offset:offset+2]
            if pc == (0xD7A4 if branch == 0xD7AB else 0xD9AE):
                local = r[A]
            if pc == branch:
                # входной байт расширен со знаком, при положительном знаке адрес лежит в ROM
                assert r[H]*256 + r[L] == (local if local < 128 else 0xFF00 + local)
                assert m[pc] == 0x18 and m[pc+1] == displacement
            if pc == dec:
                assert previous == branch and m[pc-1] == 0xCB and m[pc] == 0x35
                address, carry = 256*r[H] + r[L], r[F] & 1
                if local >= 128:
                    assert address == 0xFF00 + local
                    operations.append((step, pc, address))
                else:
                    assert address == local
                    positive += 1
        # записи и чтения проверяющего сценария в трассу не входят
        m.step, m.pc, m.recording = step, pc, True
        cpu.run()
        m.recording = False
        if pc == dec:
            assert r[PC] == pc + 1 and r[F] & 1 == carry
        if entry_step is not None and pc == branch:
            assert r[PC] == dec
        previous = pc
    else:
        raise AssertionError((phase1, phase2, y, pc))

    # до одиннадцатой копии в хвосте используется только пара временного стека
    early = [event for event in m.tail if entry_step is None or event[0] < entry_step]
    assert early and {event[2] for event in early} == SCRATCH
    assert copies[:10] == [0]*9 + [0xEE]
    if y == 65:
        assert len(copies) == 10 and not operations and r[PC] == 0xA880
        assert (0xE4FE, 0x8F7E, 'r', 1, 16) in m.events
        return step

    # подтверждаем сквозной порядок от исходной фазы до записи операндов JR
    chain = [(0xE131, 0xA188, 'r', phase1, 16), (0xE49E, 0x8F22, 'w', phase1, 16),
             (0xE46F, 0x8F7E, 'w', 1, 16), (0xDEB3, 0x8F7E, 'w', 0x1E, 16),
             (0xE4FE, 0x8F7E, 'r', 0x1E, 16), (0xE4BA, 0x8F22, 'r', phase1, 16),
             (0xE4BB, 0x9B8E, 'w', phase1, 16), (0xD5C9, 0x9B8E, 'r', phase1, 16),
             (0xAAE4, 0x9E00+phase1, 'r', source & 255, 16),
             (0xAAE6, 0x9E01+phase1, 'r', source >> 8, 16),
             (0xAAF2, source+1, 'r', exponent, 20), (0xAAF2, 0x9F1D, 'w', exponent, 20),
             (0xD5DA, 0x9F1D, 'r', exponent, 16)]
    chain += [(pc, address, 'w', displacement, 16) for pc, address in PATCH]
    assert [event for event in m.events if event in chain] == chain
    # восстанавливаем содержимое по порядку всех обращений, включая рабочую пару заливки
    image = bytearray(action[0x9F7F:])
    for _, _, address, mode, value in early:
        if mode == 'r':
            assert value == image[address-0xFF7F]
        else:
            image[address-0xFF7F] = value
    expected, counts = [], Counter()
    for tick, ip, address in operations:
        old = image[address-0xFF7F]
        if address not in SCRATCH and not counts[address]:
            assert old == 0
        new = (old-1) & 255
        expected += [(tick, ip, address, 'r', old), (tick, ip, address, 'w', new)]
        image[address-0xFF7F] = new
        counts[address] += 1
    assert expected and early + expected == m.tail
    assert image == bytes(m.banks[0][0x3F7F:])
    digest = sha256(b''.join(pack('<IHHcB', tick, ip, a, op.encode(), v)
                             for tick, ip, a, op, v in expected)).hexdigest()
    return dict(phase1=phase1, phase2=phase2, source=source, action_header_offset=offset,
                exponent=exponent, displacement=displacement, branch_pc=branch, dec_pc=dec,
                eleventh_copy_step=entry_step, stop_step=step, stop_pc=r[PC], rom_operands=positive,
                bank0_decrements=sum(counts.values()), distinct_addresses=len(counts),
                counts_from_FF80_hex=bytes(counts[a] for a in range(0xFF80, 0x10000)).hex(),
                first_read_write=expected[:2], last_read_write=expected[-2:],
                ordered_accesses_sha256=digest), counts


def main():
    action = payload(17)
    assert DISK == (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert DISK[ACTION_START:ACTION_START+0xA000] == action and action[0x9F7F:] == bytes(129)
    snapshot = boot(action)
    profiles, total = [], Counter()
    for p, q in ((0x63, 0), (0x65, 0), (0x71, 0), (0x63, 1), (0x63, 2), (0x63, 3)):
        row, counts = observation(snapshot, action, p, q, 64)
        row['control_y65_instructions'] = observation(snapshot, action, p, q, 65)
        profiles.append(row)
        total.update(counts)
    # проверяем максимальную область RAM знакового расширения для всех 256 входных байтов
    domain = {i if i < 128 else 0xFF00 + i for i in range(256)}
    assert set(total) == {a for a in domain if a >= 0x4000} == set(range(0xFF80, 0x10000))
    ranges = []
    for start, end in RANGES:
        data = action[start-0x6000:end-0x6000+1]
        addresses = sorted(a for a in total if start <= a <= end)
        assert addresses == list(range(start, end+1))
        ranges.append(dict(cpu_start=start, cpu_end_inclusive=end, action_offset=start-0x6000,
                           disk_offset=ACTION_START + start-0x6000, length=len(data),
                           sha256=sha256(data).hexdigest(), decrements=sum(total[a] for a in addresses),
                           addresses=addresses, first_reads_after_scratch_writes=sorted(SCRATCH.intersection(addresses))))
    result = dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                  source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(), rom_128_1_sha256=ROM_HASH,
                  action_slot=17, bank=0, ranges=ranges, profiles=profiles, x2=640, x4=2, y9=64,
                  ten_prepared_records=True, starts_at_second_frame=True, boot_disk_calls_substituted=True,
                  prior_bank0_writes_FF7F_FFFF_during_boot=0, scratch_before_copy_hex='4d8d',
                  original_zero_operands=126, ff7f_excluded_by_sign_extension=True,
                  ordered_access_format='<IHHcB step, pc, address, r/w, value',
                  interrupts_delivered=False, native_execution=False, assembly_executed=False,
                  natural_game_scene_proved=False, historical_purpose_established=False)
    (REPORTS / 'ActionTailVertexDecrementVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Проверены 128 адресов банка 0, операций DEC (HL)', sum(total.values()))


if __name__ == '__main__':
    main()
