"""Запись исходного LANG в порядок карты при выходящем за таблицу индексе груза.

Документация: ../../../Docs/SecondaryPointOrder.md#косвенная-запись-lang-при-внештатном-индексе
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckOriginalTradeScript import LangWorkspaceMemory, make_context
from CheckMusic import Simulator, get_registers, PC, SP
from CheckScreenUpdate import PortTrace, put

ROOT = Path(__file__).resolve().parents[3]


class Memory(LangWorkspaceMemory):
    recording = False

    def __setitem__(self, address, value):
        if self.recording and 0x9970 <= address <= 0x997A:
            self.order_writes.append(dict(PC=self.registers[PC], address=address, value=value))
        super().__setitem__(address, value)


def check():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 5)
    lang = disk[entry['offset']:entry['offset'] + entry['allocated_length']]
    _, _, banks = make_context()
    banks[6][:len(lang)] = lang
    profiles = []
    # Проверка всех чётных адресов заголовка и порядка, достижимых байтовым индексом g.
    for index in range(143, 149):
        memory = Memory(banks=[bank.copy() for bank in banks], out7ffd=0x16)
        cpu = Simulator(memory)
        memory.registers = cpu.registers
        cpu.set_tracer(PortTrace(cpu))
        memory[0x6306], memory[0x983A] = 0x16, 10
        memory[0x7026], memory[0x7068] = 0, index
        memory[0x984A], memory[0x9851] = 255, 200
        put(memory, 0x9852, bytes(60))
        put(memory, 0x988E, bytes(52))
        put(memory, 0x98F6, bytes(14))
        put(memory, 0x984E, bytes(2))
        memory[0x9555 + 2 * index], memory[0x9556 + 2 * index] = 1, 1
        put(memory, 0x9970, bytes((0x2A,)) + bytes(5 * k for k in range(10)))
        target = 0x9852 + 2 * index
        memory[target] = 5
        before = bytes(memory[0x9970:0x997B])
        put(memory, 0x6E8B, [10, 0])
        put(memory, 0x9CA6, [0xDE, 0xF3])
        put(memory, 0xF3DE, [0x8A, 0x6E, 1, 1])
        memory[0x9A82] = memory[0x6E91] = 0xA7
        put(memory, 0x7FFE, [255, 63])
        cpu.registers[:] = get_registers(dict(PC=0xC000, SP=0x7FFE, IX=0x2468, IY=0x5C3A), None, False)
        memory.order_writes, memory.recording = [], True
        for steps in range(220000):
            if cpu.registers[PC] == 0x3FFF:
                break
            cpu.run()
        else:
            raise AssertionError(('нет возврата', index))
        memory.recording = False
        after = bytearray(before)
        after[target - 0x9970] = 4
        assert bytes(memory[0x9970:0x997B]) == after
        assert len(memory.order_writes) == 1
        assert memory.order_writes[0]['address'] == target and memory.order_writes[0]['value'] == 4
        assert memory[0x984E] == 1 and memory[0x984F] == 0
        assert cpu.registers[SP] == 0x8000 and memory.o7ffd == 0x16
        assert bytes(memory.banks[6][0xA8F:0x1000]) == lang[0xA8F:0x1000]
        profiles.append(dict(default_index=index, target=target, before=list(before),
                             after=list(after), writes=memory.order_writes, instructions=steps))
    assert len({p['writes'][0]['PC'] for p in profiles}) == 1
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
                  script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  LANG_sha256=sha256(lang).hexdigest(), profiles=profiles,
                  original_interpreter_and_original_event10_script_executed=True,
                  desired_order_value_not_written_by_fixture_after_entry=True,
                  index_and_initial_target_prepared=True,
                  normal_UI_reachability_of_indices_proved=False,
                  odd_order_addresses_reachable_by_this_default_g_writer=False,
                  IRQ_executed=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/TradeMapOrderAliasVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, profiles=len(profiles), writer_PC=profiles[0]['writes'][0]['PC'])))
    return result


if __name__ == '__main__':
    check()
