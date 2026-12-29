"""Судьба старших битов ReuseByte после выбора слота и попытки создать груз.

Документация в ../../../Docs/ActionObjectRecords.md#старшие-биты-reusebyte-после-возврата
"""

from hashlib import sha256
import json
from pathlib import Path

from CheckActionParameterActivation import flat_action, RecordedBanks
from CheckMusic import Simulator, PC, SP
from CheckScreenUpdate import PortTrace
from skoolkit.simutils import A, C, F, IYh, IYl


ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'
DISK = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
FLOW = json.loads((REPORTS / 'ControlFlow.json').read_bytes())
ACTION = {i['address']: i for part in FLOW if part['name'] == 'Action' for i in part['instructions']}
INSTRUCTIONS = {pc: bytes.fromhex(row['hex']) for pc, row in ACTION.items()}
SEARCH = {0x60EC: 0x6106, 0x617D: 0xEC15, 0x6443: 0x6499, 0x78A1: 0x78B1,
          0x79CC: 0xEC15, 0x7B6F: 0xEC15, 0xE885: 0xE6CA, 0xF3FB: 0xE6B3}
CARGO = (0xF1BB, 0xF302)
PARENT = 0xA180
FIELD = PARENT + 0x18


def initial_memory():
    # Восстанавливаем фиксированные банки и верхнюю страницу с перенесённым ядром ACTION.
    flat = bytes(flat_action())
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    slot = next(entry for entry in manifest['entries'] if entry['slot'] == 17)
    data = DISK[slot['offset']:slot['offset'] + slot['length']]
    assert sha256(data).hexdigest() == slot['payload_sha256']
    assert flat[0x6000:0x7F8F] == data[0x23D:0x21CC] and flat[0x7F8F:] == data[0x1F8F:]
    assert flat[0xA740:0xA742] == b'\x80\x80'
    for index in range(25):
        p = 0xA100 + 64*index
        assert flat[p:p+2] == b'\x00\x80' and flat[p+0x18] == 0
    for target, sites in ((0xE9A1, SEARCH), (0x6417, CARGO)):
        refs = [(part['name'], i['address'], i['operation']) for part in FLOW for i in part['instructions']
                if i['operation'].endswith(f'#{target:04X}')]
        assert sorted(refs) == [('Action', pc, f'CALL #{target:04X}') for pc in sorted(sites)]
    banks = [bytearray(16384) for _ in range(8)]
    for bank, base in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        banks[bank][:] = flat[base:base+16384]
    return banks, data


def execute(banks, start, stop, value, visited, cargo_class=None, full=False):
    memory = RecordedBanks(banks=[page.copy() for page in banks], out7ffd=16)
    cpu = Simulator(memory, {'PC': start, 'SP': 0xBFFE, 'IX': PARENT,
                             'HL': 0x5423, 'DE': 0xBCF1, 'BC': 0xEE10})
    ports = PortTrace(cpu)
    cpu.set_tracer(ports)
    r = cpu.registers
    # В первом опыте меняем свободную запись, во втором только байт действующего родителя.
    if cargo_class is None:
        memory[0xA118] = value
    else:
        if full:
            for index in range(25):
                memory[0xA101 + 64*index] = 0
        memory[PARENT+1], memory[PARENT+0x12], memory[FIELD] = 0, cargo_class, value
    trace = []
    for _ in range(400):
        pc = r[PC]
        if pc == stop:
            break
        trace.append(pc)
        visited.add(pc)
        assert memory.o7ffd == 16
        raw = INSTRUCTIONS[pc]
        assert bytes(memory[pc:pc+len(raw)]) == raw, (hex(pc), start, value)
        if cargo_class is None and pc == start + 3:
            # Проверяем выбор второго слота только после полного FF и нулевой Z при успешном поиске.
            assert 256*r[IYh] + r[IYl] == (0xA140 if value == 255 else 0xA100)
            assert r[A] == (1 if value == 255 else value + 1) and not r[F] & 64
            assert memory[0xA118] == 0 and r[SP] == 0xBFFE
        if cargo_class is not None and pc in (0x641B, start + 3, 0xB04D):
            assert r[C] == value
        cpu.run()
    else:
        raise AssertionError((start, value, pc))
    assert not ports.writes and memory.o7ffd == 16
    if cargo_class is None:
        assert start + 3 in trace and trace.count(0xE9B7) == 1 + (value == 255)
    else:
        assert all(pc in trace for pc in (0x641A, 0x641B, start + 3, 0xF0F8, 0xB04D))
        assert (0xE9A1 in trace) == bool(value & 3)
        assert (0x64A9 in trace) == (not full and bool(value & 3))
        assert memory[FIELD] == (value-1 if value & 3 else value)
        # CPU уже остановлен. Для сравнения исключаем только доказанно сохранённую тройку в самом поле.
        memory[FIELD] &= 0x1F
    return tuple(trace), tuple(r), tuple(bytes(page) for page in memory.banks)


def main():
    if not __debug__:
        raise RuntimeError('Для проверки обязательны включённые assert')
    banks, action = initial_memory()
    visited, searches, cargo = set(), [], []
    for site, stop in SEARCH.items():
        # При одинаковом выборе должны совпасть трасса, все регистры, счётчик времени и восемь банков.
        expected = execute(banks, site, stop, 0, visited)
        for value in range(1, 255):
            assert execute(banks, site, stop, value, visited) == expected
        skipped = execute(banks, site, stop, 255, visited)
        assert skipped[0] != expected[0]
        searches.append(dict(call=site, stop_before=stop, equal_inputs=255, selected_if_FF=0xA140,
                             normal_instructions=len(expected[0]), skipped_instructions=len(skipped[0])))

    for site in CARGO:
        for cargo_class in (0, 8):
            for full in (False, True):
                # В каждой группе из восьми входов различаются только разряды 7..5.
                for low in range(32):
                    expected = execute(banks, site, 0xB04E, low, visited, cargo_class, full)
                    for high in range(1, 8):
                        value = (high << 5) | low
                        assert execute(banks, site, 0xB04E, value, visited, cargo_class, full) == expected
                cargo.append(dict(call=site, parent_class=cargo_class, full_pool=full,
                                  equal_groups=32, inputs_in_group=8, stop_before=0xB04E))

    # Каждая исполненная инструкция сверяется с физическим смещением слота, включая перенесённый код.
    for pc in visited:
        row = ACTION[pc]
        raw = bytes.fromhex(row['hex'])
        bank = (5, 2, 0)[(pc >> 14) - 1]
        offset = pc & 0x3FFF
        assert row['slot'] == 17 and raw == action[row['offset']:row['offset']+len(raw)]
        assert raw == banks[bank][offset:offset+len(raw)]
    report = dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                  source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  instructions_checked=len(visited), search_cases=256*len(searches),
                  search=searches, cargo_cases=256*len(cargo), cargo=cargo,
                  cargo_original_C_verified_at_load_return_and_before_replacement=True,
                  cargo_comparison_excludes_only_mask_E0_at_A198=True, equal_registers_and_paths_within_groups=True,
                  all_eight_banks_compared=True, begins_at_calls=True, arbitrary_parent_and_pool_states=False,
                  natural_scene_proved=False, all_indirect_uses_checked=False, interrupts_delivered=False,
                  native_execution=False, assembly_executed=False)
    (REPORTS / 'CheckReuseCallers.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Проверены 2048 входов поиска и 2048 входов создания груза')


if __name__ == '__main__':
    main()
