"""Полный кадр ACTION с исчерпанием восемнадцати мест очереди.

Документация: ../../../Docs/ActionRenderQueueInsert.md#полный-пул-и-девятнадцатый-объект
"""
from collections import Counter
from hashlib import sha256
import json

from CheckActionNonemptyRenderFrame import code_bank, flat_action, taken_return, word_from_payload
from CheckActionPatchedVector import OUTPUTS
from CheckEffects import memory_image
from CheckFlightKeyPaths import ClipDispatchProbe
from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers
from CheckRenderQueueSkippedBytes import INSTANCES, UNKNOWN, WatchedMemory, positive_control
from CheckScreenUpdate import PortTrace
from CheckStationFlightCycle import DISK, payload
from ReferenceActionLogRatio import EXP, LOG
from ReferenceActionPatchedVector import evaluate
from skoolkit.simutils import H, L


def inspect():
    flat = flat_action()
    baseline = [bytearray(0x4000) for _ in range(8)]
    for bank, start in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        baseline[bank][:] = bytes(flat[start:start + 0x4000])
    baseline[3][:] = bytes(memory_image()[0xC000:])
    models = payload(24)
    baseline[4][:len(models)] = models
    baseline[2][0x1100:0x1400] = bytes(value & 255 for value in LOG) + bytes(value >> 8 for value in LOG) + bytes(EXP)
    symbols = json.loads((ROOT / 'Tools/Disasm/Reports/Symbols.json').read_bytes())
    branches = {symbols[f'Action.InsertRenderQueue.Insert{name}']: name for name in ('Head', 'Middle', 'Tail')}
    controls = positive_control()
    INSTANCES.clear()

    def profile(label, extra_depth):
        memory = WatchedMemory(banks=[bank.copy() for bank in baseline], out7ffd=16)
        clip = ClipDispatchProbe(bytes(flat[0xD000:0xD100]))
        matrix = ((127, 0, 0), (0, 127, 0), (0, 0, 127))

        def put(address, value):
            memory[address], memory[address + 1] = value & 255, value >> 8

        memory[0x9B81], memory[0x688B] = 1, 0
        for index in range(9):
            put(0x9B00 + 2 * index, 0x7F00 if index % 4 == 0 else 0)
        for address in range(0x9B95, 0x9B98):
            memory[address] = 0
        put(0xBFFE, 0x3FFF)
        depths = [0x2100 + 0x100 * index for index in range(18)] + [extra_depth]
        expected, order = [], []
        outputs = [memory[address] | memory[address + 1] << 8 for address in OUTPUTS]
        for index, depth in enumerate(depths):
            record = 0xA100 + 64 * index
            put(record, 0)
            put(record + 2, 0)
            put(record + 4, depth)
            put(record + 6, 0)
            put(record + 8, 0)
            outputs = evaluate((0, 0, depth), matrix, outputs)['outputs']
            assert outputs[2] >> 8 >= 31
            expected.append(bytes((1, 0, 0, 0, 0)) + b''.join(value.to_bytes(2, 'little') for value in outputs))
            if index < 18:
                before = next((pos for pos, previous in enumerate(order)
                               if (word_from_payload(expected[previous]) - outputs[2] - int(previous == 0)) & 32768),
                              len(order))
                order.insert(before, index)
        put(0xA100 + 64 * len(depths), 0x80FF)
        rejected, consumed, rendered = [], [], []
        sim = Simulator(memory)
        trace = PortTrace(sim)
        sim.set_tracer(trace)
        sim.registers[:] = get_registers({'PC': 0xE020, 'SP': 0xBFFE, 'IY': 0x5C3A}, None, False)
        terminal_count = 0
        before_rejection = None
        initial_tail = bytes(memory[0x8FFC:0x9000])
        for _ in range(1_000_000):
            registers = sim.registers
            pc = registers[PC]
            if pc == 0x3FFF:
                break
            clip.observe(memory, registers)
            if pc in branches and memory[0x9BA2] == 0xFC:
                rejected.append(branches[pc])
                before_rejection = bytes(memory[0x8F00:0x9000])
                assert (memory[OUTPUTS[2]] | memory[OUTPUTS[2] + 1] << 8) == word_from_payload(expected[-1])
            if pc == 0xE4A6:
                terminal_count += 1
                assert bytes(memory[0x8F00:0x9000]) == before_rejection
                assert (memory[0x9BA1], memory[0x9BA2]) == (14 * order[0], 0xFC)
                for position, index in enumerate(order):
                    node = 0x8F00 + 14 * index
                    assert bytes(memory[node + 3:node + 14]) == expected[index]
                    assert memory[node] == (14 * order[position + 1] if position < 17 else 1)
            if pc == 0xE4B1:
                assert registers[H] == 0x8F and registers[SP] == 0xBFFE
                consumed.append(registers[L] // 14)
            if pc == 0xE4DB:
                assert registers[SP] == 0xBFFC
                node = memory[0xBFFC] | memory[0xBFFD] << 8
                rendered.append((node - 0x8F00) // 14)
            memory.instruction = (code_bank(memory, pc), pc, memory[pc])
            returned = taken_return(memory, pc, registers[1], registers[SP])
            memory.executing = True
            sim.run()
            memory.executing = False
            if returned is not None:
                assert registers[PC] == returned[0]
        else:
            raise AssertionError(('Кадр очереди не завершился', label))
        assert terminal_count == 1 and rejected == [label] and consumed == rendered == order
        assert (sim.registers[SP], memory.o7ffd) == (0xC000, 16)
        assert bytes(memory[0x8FFC:0x9000]) == initial_tail
        assert all(memory[address] == old for address, old in memory.initial_unknown.items())
        assert not any(address in UNKNOWN for _, _, _, address in memory.queue_accesses)
        accesses = Counter((kind, (address - 0x8F00) % 14)
                           for kind, _, _, address in memory.queue_accesses.elements())
        assert {offset for _, offset in accesses} == {0, *range(3, 14)}
        return dict(extra_record_depth=extra_depth, refused_at=label, consumed=consumed, rendered=rendered,
                    pool_unchanged_on_refusal=True, raster_sha256=sha256(bytes(memory[0x8000:0x8C00])).hexdigest(),
                    preserved_bytes=len(UNKNOWN), pool_tail=initial_tail.hex(),
                    accesses=[dict(kind=kind, offset=offset, count=count)
                              for (kind, offset), count in sorted(accesses.items())])

    profiles = [profile(name, depth) for name, depth in (('Head', 0x3400), ('Middle', 0x2940), ('Tail', 0x2000))]
    assert len({profile['raster_sha256'] for profile in profiles}) == 1
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(), modelled_active_records=19, queue_capacity=18,
                positive_control_CPU_accesses=controls, profiles=profiles,
                original_model_bank=True, prepared_records=True, native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ActionFullRenderQueueVerification.json'
    report.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print('Проверены три отказа девятнадцатому объекту и чтение восемнадцати узлов')
