"""Зависимость хвоста SpawnAlternate от двух байтов ограничителя.

Документация: ../../../Docs/ActionSpawnPhysicalRows.md#чтение-ограничителя-хвостом-обработчика
"""
import json

from CheckActionParameterActivation import flat_action
from CheckIntro import ROOT
from CheckMusic import Simulator, get_registers
from PackedRefreshTrace import PackedRefreshTrace
from skoolkit.simutils import A, F, PC, SP, R, I, IFF, IM, T


class AccessMemory(list):
    recording = False

    def __getitem__(self, key):
        if self.recording:
            assert isinstance(key, int)
            self.reads.append(key)
        return super().__getitem__(key)

    def __setitem__(self, key, value):
        if self.recording:
            self.writes.append((key, value))
        super().__setitem__(key, value)


def comparison_flags(value):
    # Расчёт флагов CP 80, биты 5 и 3 берутся из второго операнда и равны нулю.
    result = (value - 0x80) & 255
    return (2 | (result & 128) | (0x40 if result == 0 else 0)
            | ((value ^ 0x80 ^ result) & 16)
            | (4 if (value ^ 0x80) & (value ^ result) & 128 else 0)
            | int(value < 0x80))


def main():
    memory = AccessMemory(flat_action())
    ends = [memory[0x7799 + 2*i] + 256*memory[0x779A + 2*i] + 8 for i in range(16)]
    assert len(set(ends)) == 16
    assert all(memory[address:address+2] == [255, 128] for address in ends)
    flow = json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'))
    rows = [row for region in flow if region['name'] == 'Action'
            for row in region['instructions'] if 0x793A <= row['address'] < 0x7946]
    assert [row['hex'] for row in rows] == ['dd7e01','fe80','c1','d1','e1','c8','c3a178']
    simulator = Simulator(memory)
    cases = returned = continued = 0
    costs = {}
    # Перебор всего слова на первом физическом ограничителе, младшего байта на остальных пятнадцати.
    for index, address in enumerate(ends):
        for high in (range(256) if index == 0 else (128,)):
            for low in range(256):
                memory[address:address+2] = [low, high]
                memory[0xBFF8:0xC000] = [0x9C,0x36,0x68,0x24,0x57,0x13,0xFF,0x3F]
                initial = get_registers({'PC':0x793A,'SP':0xBFF8,'IX':address,
                    'IY':0xA100,'AF':0xA55A,'HL':0xCDEF,'DE':0x89AB,'BC':0x4567,
                    '^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
                initial[R] = low
                initial[I], initial[IFF], initial[IM] = high, low & 1, low % 3
                simulator.registers[:] = initial
                r = simulator.registers
                trace = PackedRefreshTrace(rows, initial[R])
                memory.reads = []
                memory.writes = []
                for _ in range(8):
                    if r[PC] in (0x3FFF,0x78A1):
                        break
                    trace.before(memory,r[PC],r[R])
                    memory.recording = True
                    simulator.run()
                    memory.recording = False
                    trace.after(r[R])
                else:
                    raise AssertionError(('хвост не завершён',index,low,high,r[PC]))
                trace.finish(r[R])
                expected = initial.copy()
                expected[A], expected[F] = high, comparison_flags(high)
                expected[2:8] = [0x36,0x9C,0x24,0x68,0x13,0x57]
                expected[PC] = 0x3FFF if high == 128 else 0x78A1
                expected[SP] = 0xC000 if high == 128 else 0xBFFE
                cost = 7 if high == 128 else 8
                # Проверка всех регистров, кроме отдельно проверенного R и не моделируемого здесь времени T.
                assert all(r[n] == expected[n] for n in range(len(r)) if n not in (R,T)), (index,low,high)
                assert trace.m1 == cost and trace.steps == cost-1
                assert address not in memory.reads and memory.reads.count(address+1) == 1
                assert not memory.writes
                assert [a for a in memory.reads if 0xBFF8 <= a < 0xC000] == list(range(0xBFF8,expected[SP]))
                costs[cost] = costs.get(cost,0)+1
                returned += high == 128
                continued += high != 128
                cases += 1
        memory[address:address+2] = [255,128]
    report = dict(passed=True,cases=cases,all_words_on_first_physical_end=True,
        low_byte_values_on_all_16_physical_ends=True,return_cases=returned,
        continuation_boundary_cases=continued,M1_cases=costs,
        low_byte_not_read_by_this_tail=True,high_byte_read_once=True,
        all_registers_except_time_checked=True,every_instruction_and_R_step_checked=True,
        writes_absent=True,stack_reads_checked=True,tail_entry=0x793A,
        original_end_bytes_restored=True,whole_spawn_executed=False,
        global_low_byte_unused_proved=False,irq_executed=False,native_execution=False,
        assembly_executed=False)
    (ROOT/'Tools/Disasm/Reports/SpawnTemplateEndDependencyVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
