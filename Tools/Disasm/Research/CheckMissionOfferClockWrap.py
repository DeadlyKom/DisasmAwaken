"""Сохранность текущего предложения при переносе всех четырёх BCD-пар.

Документация: ../../../Docs/MissionOffer.md#миссия-при-переполнении-станционного-счётчика
"""
from copy import deepcopy
from hashlib import sha256
import json
from unittest.mock import patch

import CheckMissionMouseCycle as mission
from CheckAwakenBasicRun import BasicLoadMemory
from CheckBootBankFileReads import watch_addresses
from CheckMusic import Simulator
from CheckStationFlightCycle import ROOT, DISK
from skoolkit.simutils import PC, SP


CLOCK = range(0x983B, 0x983F)
WATCHED = dict.fromkeys((*CLOCK, *mission.OFFER, mission.ACTIVE, mission.COMPLETED), 2)


def inspect():
    recorded = []

    def examine(reached, ports):
        assert not recorded
        initial_offer = bytes(reached.memory[mission.OFFER.start:mission.OFFER.stop])
        assert initial_offer[4:12] == bytes(8)

        def replay(words):
            memory = BasicLoadMemory()
            for bank, original in zip(memory.banks, reached.memory.banks, strict=True):
                bank[:] = original
            memory.roms = tuple(bytearray(rom) for rom in reached.memory.roms)
            memory.out7ffd(reached.memory.o7ffd)
            cpu = Simulator(memory, config=dict(frame_duration=reached.frame_duration, int_active=reached.int_active))
            cpu.registers[:] = reached.registers
            mouse = type(ports)(memory)
            for key, value in vars(ports).items():
                if key != 'memory':
                    setattr(mouse, key, deepcopy(value))
            mouse.buttons, mouse.release_after_samples = 255, None
            cpu.set_tracer(mouse)
            clock = slice(CLOCK.start - 0x8000, CLOCK.stop - 0x8000)
            body = slice(mission.UNKNOWN.start - 0x8000, mission.UNKNOWN.stop - 0x8000)
            bank = memory.banks[2]
            bank[clock] = bytes.fromhex('99 99 99 99')
            bank[body] = words
            ticks, frames = [], []
            previous = bytes(bank[clock])
            for frame in range(1, 161):
                with watch_addresses(cpu, WATCHED, WATCHED) as accesses:
                    cpu.run(0x9A81, 0x9A81, interrupts=True)
                assert (cpu.registers[PC], cpu.registers[SP], memory.o7ffd) == (0x9A81, 0x5FFF, 0x10)
                assert (memory[mission.ACTIVE], memory[mission.COMPLETED]) == (1, 0)
                assert not any(address in mission.UNKNOWN for _, address, _ in accesses)
                assert bytes(bank[body]) == words
                assert bytes(memory[mission.OFFER.start:mission.OFFER.stop]) == initial_offer[:4] + words + initial_offer[12:]
                current = bytes(bank[clock])
                if current != previous:
                    writes = [(address, pc) for operation, address, pc in accesses
                              if operation == 'write' and address in CLOCK]
                    assert set(address for address, _ in writes) == set(CLOCK)
                    ticks.append(dict(frame=frame, before=previous.hex(), after=current.hex(), clock_writer_PCs=writes))
                    previous = current
                normalized = [bytearray(page) for page in memory.banks]
                normalized[2][body] = bytes(8)
                frames.append((list(cpu.registers), sha256(b''.join(normalized)).hexdigest()))
            assert len(ticks) >= 3
            assert [tick['after'] for tick in ticks[:3]] == ['00000000', '00000001', '00000002']
            assert mouse.attempts == ports.attempts
            return ticks, frames

        variant_words = bytes.fromhex('99 99 99 99 00 01 22 01')
        ticks, frames = replay(bytes(8))
        assert replay(variant_words) == (ticks, frames)
        recorded.append(dict(initial_offer=initial_offer.hex(), variant_words=variant_words.hex(),
                             frames_per_profile=len(frames), clock_ticks=ticks,
                             normalized_state_sha256=sha256(json.dumps(frames).encode()).hexdigest()))

    original_follow = mission.follow

    def observe_accept(cpu, mouse, basic):
        return original_follow(cpu, mouse, basic, accepted_observer=examine)

    with patch.object(mission, 'follow', observe_accept):
        parent = mission.inspect()
    assert parent['passed'] and len(recorded) == 1
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                active_on_every_observed_frame=True, unclassified_word_accesses=0,
                same_all_registers_and_normalized_RAM=True, original_IRQ_executed=True,
                clock_and_variant_fields_prepared_at_real_mission_acceptance=True,
                assembly_executed=False, native_execution=False, **recorded[0])


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/MissionOfferClockWrapVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверено сохранение принятой миссии при переполнении станционного счётчика')
