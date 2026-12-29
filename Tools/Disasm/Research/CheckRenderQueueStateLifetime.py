"""Передача ModeBits от производителя до выхода из рисователя с кадровыми IRQ.

Документация: ../../../Docs/ActionRenderHeaderPhysicalData.md#от-записи-режима-до-следующего-кадра
"""
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
from pathlib import Path
import io
import json
import struct

from CheckReachedRenderHeader import (DESTINATION, DISK, FRAME, FlightKeys, MODE, MODEL, PC,
    PHASE0, PHASE2, QUEUE_END, QUEUE_HEADER_PUSH, QUEUE_ROW_BYTES, QUEUE_START, ROOT,
    SEGMENTS, SP, check_flight, check_intro_transition, observe_sites, payload)
from CheckPlayerPanelNavigation import steer


REPORTS = ROOT / 'Tools/Disasm/Reports'
AFTER_STORE, BEFORE_POP, BUILD, DRAWN = 0xE145, 0xE4BA, 0xE4DB, 0xE4FE
NODES = tuple(range(QUEUE_START + 3, QUEUE_END, QUEUE_ROW_BYTES))
GAPS = tuple(address - delta for address in NODES for delta in (2, 1))


class ObservedKeys(FlightKeys):
    """Учитываем все обращения к портам, включая чтения клавиатуры."""
    def __init__(self, memory):
        super().__init__(memory)
        self.ports = sha256()
        self.reads = self.writes = 0

    def read_port(self, registers, port):
        value = super().read_port(registers, port)
        self.ports.update(struct.pack('<BHHB', 0, registers[PC], port, value))
        self.reads += 1
        return value

    def write_port(self, registers, port, value, offset):
        self.ports.update(struct.pack('<BHHB', 1, registers[PC], port, value))
        self.writes += 1
        super().write_port(registers, port, value, offset)


def inspect():
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    symbols = json.loads((REPORTS / 'Symbols.json').read_bytes())
    action = payload(17)
    for pc, raw in ((0xE142, '328d9bfd214ce1'), (0xE49F, '2a8d9be5'),
                    (BEFORE_POP, 'e1228d9b'), (BUILD, 'cd9bc9cd23cb'), (DRAWN, '7e')):
        assert action[pc - 0x6000:pc - 0x6000 + len(raw)//2] == bytes.fromhex(raw)

    def trace(cpu, ports, basic_rom, dos_rom, set_rom, *, mark_context):
        boot = check_flight(cpu, ports, basic_rom, dos_rom, set_rom, mark_context=mark_context,
                            stock=(7, 0), symbols=symbols, coordinates=(250, 68), finish_first_frame=False)
        assert boot['selected_context'] == DESTINATION and boot['accepted']
        memory, registers = cpu.memory, cpu.registers
        saved = tuple(bytes(bank) for bank in memory.banks)
        initial = registers.copy()
        opcodes = cpu.opcodes.copy()

        def replay(profile, frames, mask, gaps):
            for bank, original in zip(memory.banks, saved, strict=True):
                bank[:] = original
            registers[:] = initial
            memory.out7ffd(16)
            keys = ObservedKeys(memory)
            cpu.set_tracer(keys)
            page = memory.banks[2]
            changes = {}
            if gaps:
                for i, address in enumerate(GAPS, 1):
                    changes[address] = i
                    page[address - 0x8000] ^= i
            snapshots, pushes, restores = [], [], []
            producers, pairs, slots = Counter(), Counter(), Counter()
            active = None

            def snapshot(pc):
                # Снимаем разницу только с копии банка для сравнения.
                # Реальный байт живёт до следующей записи самой игры.
                copy = bytearray(page)
                for address, flip in changes.items():
                    copy[address - 0x8000] ^= flip
                banks = tuple(sha256(copy if i == 2 else bytes(data)).digest()
                              for i, data in enumerate(memory.banks))
                snapshots.append((frame, pc, tuple(registers), memory.o7ffd, keys.ports.digest(), banks))

            def observer(pc):
                nonlocal active
                assert memory.o7ffd & 7 == 0
                if pc == AFTER_STORE:
                    mode = memory[MODE]
                    assert mode == int(not (memory[PHASE0] | memory[PHASE2]))
                    producers[mode] += 1
                    page[MODE - 0x8000] ^= mask
                    changes[MODE] = mask
                elif pc == QUEUE_HEADER_PUSH:
                    address = registers[SP] - 2
                    mode = memory[MODE] ^ mask
                    assert address in NODES and mode in (0, 1)
                    changes[address] = mask
                    pushes.append((frame, address, mode, memory[MODEL]))
                elif pc == BEFORE_POP:
                    address = registers[SP]
                    assert active is None and address in NODES
                    active = (frame, address, memory[address] ^ mask, memory[address + 1])
                    assert active in pushes
                    restores.append(active)
                    pairs[active[2:]] += 1
                    slots[address] += 1
                else:
                    assert active and active[0] == frame
                    assert (memory[MODE] ^ mask, memory[MODEL]) == active[2:]
                    if pc == DRAWN:
                        snapshot(pc)
                        active = None

            observe_sites(cpu, (AFTER_STORE, QUEUE_HEADER_PUSH, BEFORE_POP, BUILD, DRAWN), observer)
            try:
                for frame in range(1, frames + 1):
                    if profile == 'navigation':
                        steer(keys, frame)
                    elif profile == 'straight_boost':
                        keys.boost_pressed = frame >= 33
                    cpu.run(FRAME, FRAME, interrupts=True)
                    assert (registers[PC], registers[SP], memory.o7ffd) == (FRAME, 0xBFFC, 16)
                    assert active is None
                    snapshot(FRAME)
            finally:
                cpu.opcodes[:] = opcodes
            assert Counter(pushes) == Counter(restores)
            result = dict(profile=profile, frames=frames, writes=sum(producers.values()),
                          nodes=len(pushes), mode_counts=dict(producers), slots=dict(slots),
                          pairs=[dict(mode=a, model=b, count=n) for (a, b), n in sorted(pairs.items())],
                          reads=keys.reads, outputs=keys.writes, checks=len(snapshots),
                          ports_sha256=keys.ports.hexdigest())
            return result, snapshots, pushes, restores

        cases = []
        for (profile, frames), counts in zip(SEGMENTS, ((402, 199), (54, 5), (258, 82)), strict=True):
            base = replay(profile, frames, 0, False)
            assert (base[0]['writes'], base[0]['nodes']) == counts
            for mask, gaps in ((254, False), (0, True)):
                probe = replay(profile, frames, mask, gaps)
                for left, right in zip(base[1], probe[1], strict=True):
                    assert left == right, (profile, mask, gaps, left[:2],
                        [i for i, pair in enumerate(zip(left, right)) if pair[0] != pair[1]])
                assert probe == base
            cases.append(base[0])
        return cases

    with redirect_stdout(io.StringIO()):
        run = check_intro_transition(basic, dos, 0, mark_context=False, flight_check=trace)
    return dict(passed=True, disk_sha256=sha256(DISK).hexdigest(),
                source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                TRDOS_ROM_sha256=sha256(dos).hexdigest(), basic_ROM_sha256=sha256(basic).hexdigest(),
                profiles=run['flight_transition'], comparison_PCs=[DRAWN, FRAME],
                separate_probes=['XOR FE after each E142', 'XOR 1..36 at node +1/+2 before first frame'],
                normalized_only_in_snapshot=True, registers_including_ticks=True,
                RAM_banks=8, keyboard_and_port_output_compared=True, interrupts=True,
                universal_absence_of_other_accesses=False, native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    report = inspect()
    (REPORTS / 'RenderQueueStateLifetimeVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print([(p['profile'], p['checks']) for p in report['profiles']])
