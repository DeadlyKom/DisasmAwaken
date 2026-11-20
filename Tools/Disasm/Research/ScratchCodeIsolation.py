"""Изоляция исполняемых байтов от тестового буфера трёх частичных моделей.

Документация: ../../../Docs/ConformancePlan.md#изоляция-исполнения-частичных-фикстур-b400
"""
from pathlib import Path
import json, sys

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / 'Tools/Disasm'), str(ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1')]
from InspectZ80 import decoder
from skoolkit.simulator import Simulator
from skoolkit.simutils import PC


class GuardedScratchSimulator(Simulator):
    _stats = {}
    _all_ranges = set()

    @classmethod
    def reset_guard_stats(cls):
        cls._stats = dict(instances=0, guarded_opcode_dispatches=0,
                          nearby_instructions_decoded=0, instruction_byte_overlaps=0)
        cls._all_ranges = set()

    @classmethod
    def guard_stats(cls):
        return dict(**cls._stats,
                    protected_ranges=[dict(start=f'{a:04X}', end_exclusive=f'{b:04X}')
                                      for a, b in sorted(cls._all_ranges)],
                    irq_supported=False, native_execution=False,
                    isolated_scenario_only=True, full_game_proved=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._scratch_ranges = ()
        self._scratch_decoder = None
        type(self)._stats['instances'] += 1

    def guard_scratch(self, ranges):
        # Проверка только объявленного тестового буфера, новые области памяти игре не выделяются.
        assert ranges and all(0 <= a < b <= 65536 for a, b in ranges)
        self._scratch_ranges = tuple(ranges)
        type(self)._all_ranges.update(ranges)

    def _check_fetch(self):
        # Проверка наличия границ до первого исполнения сценария.
        assert self._scratch_ranges, 'не заданы границы тестового буфера'
        pc = self.registers[PC]
        stats = type(self)._stats
        # Декодирование нужно только возле границы, команды этого симулятора занимают до четырёх байтов.
        if any(pc < b and pc + 4 > a for a, b in self._scratch_ranges):
            if self._scratch_decoder is None:
                self._scratch_decoder = decoder(self.memory)
            instruction = self._scratch_decoder.disassemble(pc, pc + 1, 'h')[0]
            end = pc + len(instruction.bytes)
            stats['nearby_instructions_decoded'] += 1
            # Проверка всего диапазона выборки, включая операнды команды перед буфером.
            for a, b in self._scratch_ranges:
                if pc < b and end > a:
                    stats['instruction_byte_overlaps'] += 1
                    raise AssertionError(('исполнение тестового буфера', hex(pc), hex(end), hex(a), hex(b)))
        stats['guarded_opcode_dispatches'] += 1

    def run(self, start=None, stop=None, interrupts=False):
        # Проверка области применения, эти три модели не доставляют IRQ симулятором.
        assert not interrupts, 'проверка изоляции не поддерживает доставку IRQ'
        if start is not None:
            self.registers[PC] = start
        if stop is None:
            self._check_fetch()
            return super().run()
        # Исполнение исходных обработчиков опкодов без замены дочерних процедур.
        for _ in range(400000):
            self._check_fetch()
            super().run()
            if self.registers[PC] == stop:
                return
        raise AssertionError(('не достигнут конец частичной модели', hex(self.registers[PC]), hex(stop)))


def verify_guard():
    # Проверка защитного механизма на искусственном коде, включая пересечение только операнда.
    cases = (
        ('opcode_inside', '00', 0x4000, (0x4000, 0x4001), None, True),
        ('operand_inside', '3e42', 0x4000, (0x4001, 0x4002), None, True),
        ('adjacent_before', '000000', 0x4000, (0x4001, 0x4002), None, False),
        ('adjacent_after', '000000', 0x4002, (0x4001, 0x4002), None, False),
        ('operand_in_run_loop', '003e42', 0x4000, (0x4002, 0x4003), 0x4003, True),
    )
    results = []
    for name, code, start, protected, stop, rejected in cases:
        GuardedScratchSimulator.reset_guard_stats()
        memory = bytearray(65536)
        memory[0x4000:0x4000 + len(bytes.fromhex(code))] = bytes.fromhex(code)
        simulator = GuardedScratchSimulator(memory)
        simulator.guard_scratch((protected,))
        blocked = False
        try:
            simulator.run(start=start, stop=stop)
        except AssertionError as error:
            assert isinstance(error.args[0], tuple) and error.args[0][0] == 'исполнение тестового буфера'
            blocked = True
        assert blocked == rejected, name
        stats = GuardedScratchSimulator.guard_stats()
        assert stats['instruction_byte_overlaps'] == int(rejected)
        results.append(dict(name=name, rejected=blocked,
                            guarded_opcode_dispatches=stats['guarded_opcode_dispatches']))
    report = dict(passed=True, cases=results, opcode_and_operand_overlap_rejected=True,
                  adjacent_instructions_allowed=True, run_stop_loop_checked=True,
                  synthetic_memory_only=True, irq_executed=False, assembly_executed=False)
    (ROOT / 'Tools/Disasm/Reports/FixtureScratchGuardVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    verify_guard()
