"""Продолжение ошибочного выбора состояния до уничтожения рамки начальным кодом ROM.

Документация: ../../../Docs/ActionArchivedFileEnd.md#начало-инициализации-rom-и-утрата-рамки
"""
from hashlib import sha256
import inspect
import json
from pathlib import Path

from CheckActionParameterActivation import RecordedBanks, flat_action
from CheckActionNoiseExit import ROM48, ROM128
from CheckMusic import Simulator
from CheckScreenUpdate import PortTrace
from skoolkit.simutils import PC, SP, R, T, I, IFF

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'


def check():
    parent_raw = (REPORTS / 'ActionStateTailFallthroughVerification.json').read_bytes()
    parent = json.loads(parent_raw)
    assert parent['passed'] and parent['CPU_cases'] == 104
    assert parent['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/CheckActionStateTailFallthrough.py').read_bytes()).hexdigest()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == parent['original_disk_sha256']
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    action = next(row for row in manifest['entries'] if row['slot'] == 17)
    original = disk[action['offset']:action['offset'] + action['length']]
    flow_raw = (REPORTS / 'ControlFlow.json').read_bytes()
    assert sha256(flow_raw).hexdigest() == parent['control_flow_sha256']
    code = {row['address']: row for group in json.loads(flow_raw) if group['name'] == 'Action'
            for row in group['instructions']}
    flat = flat_action()
    assert bytes(flat[0x6000:0x7F8F]) == original[0x23D:0x21CC]
    assert bytes(flat[0x7F8F:0x10000]) == original[0x1F8F:]
    count = 0x10000 - 0xBFFA
    cases, roms = [], []
    ROM_PCs = {0, 1, 2, 5, 0x11CB, 0x11CC, 0x11CE, 0x11D0, 0x11D2,
               *range(0x11D4, 0x11DA), 0x11DA, 0x11DB, 0x11DC, 0x11DE, 0x11DF, 0x11E0}
    for path in (ROM48, ROM128[1]):
        rom = Path(path).read_bytes()
        assert len(rom) == 0x4000
        assert rom[:8] == bytes.fromhex('F3 AF 11 FF FF C3 CB 11')
        assert rom[0x11CB:0x11E2] == bytes.fromhex(
            '47 3E 07 D3 FE 3E 3F ED 47 00 00 00 00 00 00 62 6B 36 02 2B BC 20 FA')
        roms.append(dict(name=Path(path).name, sha256=sha256(rom).hexdigest()))
        for profile in parent['cases']:
            banks = [bytearray([0xA0 + page] * 0x4000) for page in range(8)]
            banks[5], banks[2], banks[0] = (bytearray(flat[0x4000:0x8000]),
                                           bytearray(flat[0x8000:0xC000]), bytearray(flat[0xC000:]))
            memory = RecordedBanks(banks=banks, out7ffd=0x10)
            memory.roms = (memory.roms[0], list(rom))
            memory.out7ffd(0x10)
            state, target = profile['StateCode'], profile['target']
            assert target == int.from_bytes(bytes(flat[0xEF50 + (2 * state & 255):
                                                        0xEF52 + (2 * state & 255)]), 'little')
            memory[0xA10A], memory[0xA10C] = state, 0xA5
            cpu = Simulator(memory, {'PC': 0xF843, 'IX': 0xA100, 'IY': 0x5C3A, 'SP': 0xBFFE})
            cpu.registers[R], cpu.registers[IFF] = profile['initial_R'], profile['initial_IFF']
            ports = PortTrace(cpu)
            cpu.set_tracer(ports)
            memory.writes, memory.recording = [], True
            for _ in range(32):
                pc = cpu.registers[PC]
                assert bytes(memory[pc:pc + len(bytes.fromhex(code[pc]['hex']))]) == bytes.fromhex(code[pc]['hex'])
                cpu.run()
                if pc == 0xF85D:
                    break
            else:
                raise AssertionError('Нет косвенного перехода')
            assert cpu.registers[PC] == target
            for pc in range(target, 0x10000):
                assert cpu.registers[PC] == pc and memory[pc] == 0
                cpu.run()
            assert cpu.registers[PC] == 0 and len(memory.writes) == 5
            assert bytes(memory[0xBFFA:0xBFFE]) == bytes.fromhex('5E F8 00 A1')
            before_T, before_R = cpu.registers[T], cpu.registers[R]
            expected = [bank.copy() for bank in memory.banks]
            # ROM выполняется непрерывно после NOP, без назначения регистров на границе PC=0000.
            for steps in range(70000):
                pc = cpu.registers[PC]
                assert pc in ROM_PCs
                cpu.run()
                if len(memory.writes) == 5 + count:
                    break
            else:
                raise AssertionError('Не достигнута последняя запись рамки')
            writes = memory.writes[5:]
            assert len(writes) == count and cpu.registers[PC] == 0x11DE
            for address, (bank, offset, value) in zip(range(0xFFFF, 0xBFF9, -1), writes):
                wanted_bank = 2 if address < 0xC000 else 0
                assert (bank, offset, value) == (wanted_bank, address & 0x3FFF, 2)
                expected[bank][offset] = 2
            assert memory.banks == expected and memory.o7ffd == 0x10
            assert ports.writes == [(0x07FE, 7)]
            assert bytes(memory[0xBFFA:0xBFFE]) == bytes([2] * 4)
            assert bytes(memory[0xC000:0x10000]) == bytes([2] * 0x4000)
            assert cpu.registers[SP] == 0xBFFA and cpu.registers[IFF] == 0 and cpu.registers[I] == 0x3F
            assert cpu.registers[T] - before_T == 98 + 32 * (count - 1) + 10
            m1 = 18 + 4 * (count - 1) + 1
            assert cpu.registers[R] == (before_R & 128) | ((before_R + m1) & 127)
            cases.append(dict(rom=Path(path).name, StateCode=state, target=target,
                initial_R=profile['initial_R'], initial_IFF=profile['initial_IFF'],
                ROM_instructions=steps + 1, RAM_writes=count, final_PC=0x11DE, final_SP=0xBFFA))
        print(Path(path).name + ': 104 continuous ROM-entry profiles passed', flush=True)
    assert len(cases) == 208
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=parent['original_disk_sha256'], control_flow_sha256=parent['control_flow_sha256'],
        parent_report_sha256=sha256(parent_raw).hexdigest(), ROMs=roms, cases=cases, CPU_cases=208,
        model_source_sha256={name: sha256(Path(inspect.getfile(value)).read_bytes()).hexdigest()
                             for name, value in (('Simulator', Simulator), ('RecordedBanks', RecordedBanks),
                                                 ('PortTrace', PortTrace), ('flat_action', flat_action))},
        no_PC_or_register_reset_at_tail_or_ROM_boundary=True, initial_zero_tail_required=True,
        StateCode_prepared=True, IRQ_injected=False, all_eight_RAM_banks_compared=True,
        original_resume_code_and_saved_frame_overwritten_with_02=True,
        stopped_after_last_frame_byte_overwrite=True, complete_ROM_initialization_executed=False,
        natural_game_state_generation_or_native_failure_proved=False,
        CPU_execution=True, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = check()
    (REPORTS / 'ActionStateTailRomEntryVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('208 continuous profiles: ROM RAM initialization overwrites old resume code and saved frame')
