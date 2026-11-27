"""Три селектора страниц и составное применение кадров, без рисования и IRQ.

Документация: [составное применение кадров](../../../Docs/ArchiveEngineAnimation.md#составной-договор-применения-кадров)
"""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

from CheckArchiveEngineSource import ROOT, DISK_OFFSET, PHYSICAL_SIZE, compare_source
from CheckArchiveEngineStartup import init_prefix, enter_call, RETURN, STACK
from CheckArchiveEnginePaging import expected_select
from CheckAwakenBasicRun import model_rom_context
from CheckControlsLegacySectorRead import run_with_rom
from CheckStartArchiveMenu import PagingPorts
from FighterAssetData import original
from CheckMusic import get_registers
from skoolkit.simutils import A, PC, SP, R, T, I, IM, IFF


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert len(disk) == 655360 and sha256(disk).hexdigest() == manifest['sha256']
    raw = disk[DISK_OFFSET:DISK_OFFSET + PHYSICAL_SIZE]
    assert compare_source(raw) == (1325, 653)
    bar, _ = original()
    entry = next(row for row in manifest['entries'] if row['slot'] == 39)
    assert bar == disk[entry['offset']:entry['offset'] + entry['length']]
    basic, dos, _ = model_rom_context(ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom')
    assert dos[0x3D2F:0x3D31] == bytes.fromhex('00c9') and dos[0x2A53:0x2A56] == bytes.fromhex('ed79c9')
    profiles = []
    for mode in range(3):
        cpu = init_prefix(mode)
        memory, ports = cpu.memory, PagingPorts(cpu.memory)
        cpu.set_tracer(ports)
        base_type = type(memory)

        class RecordedMemory(base_type):
            events = None

            def __setitem__(self, address, value):
                super().__setitem__(address, value)
                if self.events is not None:
                    self.events.append((address, value))

        memory.__class__ = RecordedMemory
        # Загрузка исходного BAR в физический банк 0 остаётся явно заданным условием стенда.
        memory.banks[0][:len(bar)] = bar
        memory.banks[0][0x1000:0x1000 + len(bar)] = bar

        def call(address):
            enter_call(cpu, address)
            memory.memory[0] = basic
            before_r, before_t = cpu.registers[R], cpu.registers[T]
            measured, bottom = 0, cpu.registers[SP]
            original_run = cpu.run

            def observed_run(*args, **kwargs):
                nonlocal measured, bottom
                opcode = memory[cpu.registers[PC]]
                measured += 2 if opcode in (0xCB, 0xDD, 0xED, 0xFD) else 1
                result = original_run(*args, **kwargs)
                bottom = min(bottom, cpu.registers[SP])
                return result

            cpu.run = observed_run
            try:
                visited, _ = run_with_rom(cpu, basic, dos, lambda image: memory.memory.__setitem__(0, image), RETURN)
            finally:
                cpu.run = original_run
            assert cpu.registers[SP] == STACK
            assert cpu.registers[R] == (before_r & 128) | ((before_r + measured) & 127)
            return measured, cpu.registers[T] - before_t, bottom, visited

        # Подготовка двух действительных текущих групп исходными обработчиками.
        cpu.registers[A] = 0
        call(0x4FB1)
        for state in (0x4842, 0x4895):
            cpu.registers[8], cpu.registers[9] = state >> 8, state & 255
            call(0x427B)
        baseline = [bytes(bank) for bank in memory.banks]
        cases, max_depth, unchanged_cases = 0, 0, 0
        variants = [(first, second, None) for first, second in product(range(36), repeat=2)]
        variants += [(0, 0, pending) for pending in product((0, 1), repeat=2)]
        for first, second, pending in variants:
            initial = get_registers(dict(AF=(cases * 73) & 65535, HL=0x1357, DE=0x247A,
                BC=0x36C9, IX=0xABCD, IY=0x5C3A, **{'^HL':0x369C, '^DE':0x47AD,
                '^BC':0x58BE, '^AF':(cases * 137) & 65535}), None, False)
            initial[R], initial[I], initial[IFF], initial[IM], initial[T] = cases & 255, (31 * cases) & 255, cases & 1, cases % 3, cases % 1000

            def reset():
                memory.events = None
                for bank, data in zip(memory.banks, baseline):
                    bank[:] = data
                memory.out7ffd(0x1F)
                memory[0x5012] = 7
                for index, (state, action) in enumerate(((0x4842, first), (0x4895, second))):
                    memory[state + 5] = action
                    memory[state + 6] = 255 if pending is None else 0
                    memory[state + 77] = 0xA7 if pending is None else pending[index]
                cpu.registers[:] = initial
                ports.writes.clear()

            # Эталон композиции, исходный выбор страницы и два отдельных уже исследованных обработчика.
            reset()
            cpu.registers[A] = 0
            reference_m1, reference_t, _, _ = call(0x4FB1)
            for state in (0x4842, 0x4895):
                cpu.registers[8], cpu.registers[9] = state >> 8, state & 255
                m1, cycles, _, _ = call(0x427B)
                reference_m1 += m1
                reference_t += cycles
            expected_registers = cpu.registers.copy()
            expected_banks = [bytes(bank) for bank in memory.banks]
            expected_ports = ports.writes.copy()
            # Исполнение настоящей обёртки со всеми тремя CALL.
            reset()
            memory.events = []
            measured, cycles, bottom, visited = call(0x4236)
            events, memory.events = memory.events, None
            # enter_call подготавливает внешний возврат, эти две хозяйские записи не относятся к телу.
            assert events[:2] == [(STACK - 2, RETURN & 255), (STACK - 1, RETURN >> 8)]
            events = events[2:]
            expected_registers[R] = (initial[R] & 128) | ((initial[R] + measured) & 127)
            expected_registers[T] = initial[T] + reference_t + 96
            assert measured == reference_m1 + 9 and cycles == reference_t + 96
            assert list(cpu.registers) == list(expected_registers), (mode, first, second, pending)
            assert ports.writes == expected_ports == expected_select(mode, 0, initial[1])[0]
            assert memory.o7ffd == 0x18 and memory[0x5012] == 0
            assert all(memory[state + 6] == memory[state + 5] and memory[state + 77] == 0 for state in (0x4842, 0x4895))
            assert (visited[0x3D2F], visited[0x2A53]) == ((1, 1) if mode == 2 else (0, 0))
            depth = (6, 6, 10)[mode]
            low, high = STACK - 2 - depth, STACK - 2
            assert bottom >= low
            # Проверка всей физической RAM, только различающиеся рамки отдельных и составного вызовов исключаются из сравнения.
            for index, (bank, expected) in enumerate(zip(memory.banks, expected_banks)):
                if index == 5:
                    assert bank[:low - 0x4000] == expected[:low - 0x4000]
                    assert bank[high - 0x4000:] == expected[high - 0x4000:]
                else:
                    assert bank == expected
            offsets = {0,1,2,3,4,6,15,16,17,18,20,21,23,24,25,26,27,28,29,72,77,79,80,81,82}
            allowed_fields = {state + offset for state in (0x4842, 0x4895) for offset in offsets} | {0x4A57, 0x5012}
            assert all(address in allowed_fields or low <= address < high for address, _ in events)
            assert memory[STACK - 4:STACK - 2] == [0x49, 0x42]
            max_depth = max(max_depth, STACK - 2 - bottom)
            unchanged_cases += pending is not None
            cases += 1
        assert cases == 1300 and unchanged_cases == 4
        profiles.append(dict(mode=mode, cases=cases, unchanged_group_cases=unchanged_cases,
                             maximum_temporary_depth=max_depth, selected_logical_page=0, final_7FFD=0x18))
    paths = ['Source/ArchiveEngine/ApplyFighterFrames.asm','Source/ArchiveEngine/ApplyFighterAction.asm','Source/ArchiveEngine/SelectPage.asm']
    return dict(passed=True, original_disk_sha256=sha256(disk).hexdigest(), ENGINE_sha256=sha256(raw).hexdigest(),
        BAR_sha256=sha256(bar).hexdigest(), DOS_ROM_sha256=sha256(dos).hexdigest(),
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        source_sha256={path:sha256((ROOT/path).read_bytes()).hexdigest() for path in paths},
        helper_sha256={name:sha256((Path(__file__).parent/name).read_bytes()).hexdigest() for name in (
            'CheckArchiveEngineStartup.py','CheckArchiveEnginePaging.py','CheckAwakenBasicRun.py',
            'CheckControlsLegacySectorRead.py','CheckStartArchiveMenu.py','FighterAssetData.py','CheckBankStripArchiveConsumer.py')},
        profiles=profiles, cases=sum(row['cases'] for row in profiles),
        reference_is_composition_of_original_procedures_not_independent_leaf_algorithm=True,
        all_registers_R_and_base_T_checked=True, wrapper_extra_M1=9, wrapper_extra_T=96,
        all_physical_RAM_except_temporary_frames_compared=True, original_ATM_ROM_bridge_executed=True,
        writes_limited_to_documented_fields_page_shadow_and_temporary_stack=True,
        all_input_states_exhausted=False, physical_Scorpion_ATM_paging_proved=False,
        IRQ_enabled=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/ApplyFighterFramesContractVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('passed','cases','profiles')}))
