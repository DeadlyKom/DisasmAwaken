"""Сочетания клавиш, накопление, регистры и точный журнал опроса бойца.

Документация: [договор опроса](../../../Docs/FighterAssets.md#договор-опроса-клавиш-бойца)
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckArchiveEngineSource import DISK_OFFSET, PHYSICAL_SIZE, compare_source
from CheckFighterRepeatFlags import Writes
from CheckMusic import ROOT, Simulator, get_registers
from skoolkit.simutils import A, F, B, C, D, E, H, L, PC, SP, R, T, xA, xF


class Ports:
    def read_port(self, registers, port):
        value = self.values[port]
        self.reads.append((port, value))
        return value


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert len(disk) == 655360 and sha256(disk).hexdigest() == manifest['sha256']
    raw = disk[DISK_OFFSET:DISK_OFFSET + PHYSICAL_SIZE]
    instructions = []
    assert compare_source(raw, instructions_out=instructions) == (1325, 653)
    code = dict(instructions)
    memory = Writes(65536)
    memory[0x4000:0x4000 + len(raw)] = raw
    memory[0x7FFE:0x8000] = bytes.fromhex('ff3f')
    expected_memory = bytearray(memory)
    cpu, ports = Simulator(memory), Ports()
    cpu.set_tracer(ports)
    cases, profiles, costs = 0, Counter(), set()
    # Проверка наблюдения записи прежнего значения, OR накопителя тоже обязан её выполнять.
    probe = Writes(65536)
    probe[0x3000:0x3003] = bytes.fromhex('320070')
    control = Simulator(probe)
    control.registers[PC] = 0x3000
    probe.writes, probe.recording = [], True
    control.run()
    assert probe.writes == [(0x7000, 0)]

    def run(state, side, pressed, old_primary, old_extra, profile):
        nonlocal cases
        memory.recording = False
        for offset, value in ((0, side), (73, old_primary), (74, old_extra)):
            memory[state + offset] = expected_memory[state + offset] = value
        # Чтение исходных троек портов и масок, без замены физической таблицы раскладкой из документации.
        offsets = [((0x1E if side == 0 else 0x2D) + 3 * i) for i in range(5)]
        offsets += [0x3C + 3 * i for i in range(4)]
        keys = [(int.from_bytes(memory[state + offset:state + offset + 2], 'little'),
                 memory[state + offset + 2]) for offset in offsets]
        assert len(set(keys)) == 9 and all(mask and mask & (mask - 1) == 0 for _, mask in keys)
        ports.values = {port: 255 for port, _ in keys}
        # Формирование единого значения каждой строки клавиатуры для одновременных нажатий.
        for index, (port, mask) in enumerate(keys):
            if pressed & (1 << index):
                ports.values[port] &= ~mask
        ports.reads = []
        expected_reads = [(port, ports.values[port]) for port, _ in keys]
        initial = get_registers(dict(PC=0x4439, SP=0x7FFE, HL=0x1357, DE=0x247A,
            BC=0x36C9, AF=(cases * 73) & 65535, IX=state, IY=0x5C3A,
            **{'^HL':0x369C, '^DE':0x47AD, '^BC':0x58BE, '^AF':(cases * 137) & 65535}), None, False)
        initial[R], initial[14], initial[26], initial[27] = cases & 255, (cases * 31) & 255, cases & 1, cases % 3
        cpu.registers[:] = initial
        writes, primary, extra = [], old_primary, old_extra
        # Расчёт накапливаемого OR по логическим позициям, включая записи уже установленных битов.
        for index in range(9):
            if pressed & (1 << index):
                if index < 5:
                    primary |= 1 << index
                    writes.append((state + 73, primary))
                else:
                    extra |= 1 << (index - 5)
                    writes.append((state + 74, extra))
        wanted = initial.copy()
        wanted[H], wanted[L] = (state + 0x48) >> 8, (state + 0x48) & 255
        wanted[D], wanted[E] = state >> 8, 0x10
        wanted[B], wanted[C] = keys[-1][0] >> 8, keys[-1][0] & 255
        wanted[A], wanted[F] = 0, 0x42
        wanted[xA] = extra if pressed & 0x100 else ports.values[keys[-1][0]] & keys[-1][1]
        wanted[xF] = 0  # Последний SLA E преобразует #08 в #10, сбрасывая все флаги.
        wanted[PC], wanted[SP] = 0x3FFF, 0x8000
        memory.writes, memory.recording = [], True
        m1 = 0
        for _ in range(256):
            pc = cpu.registers[PC]
            if pc == 0x3FFF:
                break
            assert 0x4439 <= pc < 0x448B and pc in code
            m1 += 2 if memory[pc] in (0xCB, 0xDD, 0xED, 0xFD) else 1
            cpu.run()
        else:
            raise AssertionError('Опрос клавиш не вернулся')
        memory.recording = False
        assert m1 == 156 + int(side != 0) + 5 * pressed.bit_count()
        wanted[R] = (initial[R] & 128) | ((initial[R] + m1) & 127)
        assert all(value == wanted[i] for i, value in enumerate(cpu.registers) if i != T), (state, side, pressed, old_primary, old_extra)
        assert memory.writes == writes and ports.reads == expected_reads
        for address, value in writes:
            expected_memory[address] = value
        cases += 1
        profiles[profile] += 1
        costs.add(m1)

    for state in (0x4842, 0x4895):
        for side in (0, 1, 255):
            # Полное множество сочетаний девяти клавиш с пустыми и полностью заполненными накопителями.
            for pressed in range(512):
                for old in (0, 255):
                    run(state, side, pressed, old, old, 'all_key_combinations')
            # Каждый прежний байт обоих накопителей, смешанные значения и три разных профиля нажатий.
            for old in range(256):
                for pressed in (0, 0x155, 0x1FF):
                    run(state, side, pressed, old, old ^ 255, 'old_accumulator_bytes')
    assert cases == 10752 and bytes(memory) == expected_memory
    return dict(passed=True, original_disk_sha256=sha256(disk).hexdigest(),
        ENGINE_sha256=sha256(raw).hexdigest(), producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        source_sha256=sha256((ROOT / 'Source/ArchiveEngine/PollFighterKeys.asm').read_bytes()).hexdigest(),
        write_observer_sha256=sha256((Path(__file__).parent / 'CheckFighterRepeatFlags.py').read_bytes()).hexdigest(),
        cases=cases, profiles=dict(profiles), M1_costs=sorted(costs), input_reads_per_call=9,
        sides=[0, 1, 255], exact_main_and_alternative_AF=True, exact_read_and_write_order=True,
        all_registers_except_independent_T_checked=True, final_full_RAM_checked=True,
        unchanged_value_write_control=True, own_stack_writes=0, full_old_accumulator_pair_product=False,
        IRQ_enabled=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/FighterKeyboardContractVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: result[key] for key in ('passed', 'cases', 'profiles', 'M1_costs')}))
