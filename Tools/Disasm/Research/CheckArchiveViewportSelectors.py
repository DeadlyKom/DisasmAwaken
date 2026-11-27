"""Полный договор ShowViewport для трёх исходных селекторов, без сборки.

Документация ../../../Docs/Scene1PixelPairs.md#полный-договор-вывода-окна
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import CheckScene1ArchiveConsumer as viewport
from CheckArchiveEngineSource import ARCHIVE, DISK_OFFSET, PHYSICAL_SIZE, compare_source
from CheckAwakenBasicRun import model_rom_context


def check_mode(mode, basic, dos):
    engine = (ARCHIVE / '46_ENGINE.C.sectors.bin').read_bytes()
    assert engine == viewport.DISK[DISK_OFFSET:DISK_OFFSET + PHYSICAL_SIZE]
    assert compare_source(engine) == (1325, 653)
    assert tuple(int.from_bytes(engine[p - 0x4000:p - 0x4000 + 2], 'little')
                 for p in (0x5018, 0x501A, 0x501C)) == (0x4FB8, 0x4FCF, 0x4FE5)

    class Ports(viewport.ArchivePorts):
        def __init__(self, memory):
            super().__init__(memory)
            self.writes = []

        def write_port(self, registers, port, value, offset):
            self.writes.append((port, value))
            # Верхнее окно здесь выбирается кодом 7 во всех ветвях.
            # Физическая разводка расширенных страниц Scorpion/ATM-2 не моделируется.
            if port == 0x7FFD:
                super().write_port(registers, port, value, offset)

    memory = viewport.SceneArchiveMemory()
    viewport.put(memory, 0x4000, engine)
    viewport.put(memory, 0x4FB6, (0x4FB8, 0x4FCF, 0x4FE5)[mode].to_bytes(2, 'little'))
    # В исходном образе операнд пропуска ещё нулевой, подготовка страниц задаёт 92−32.
    assert bytes(memory[0x4A44:0x4A46]) == b'\x00\x00'
    viewport.put(memory, 0x4A44, (92 - 32).to_bytes(2, 'little'))
    raw = viewport.payload(viewport.SLOT)
    assert len(raw) == 92 * 203
    viewport.put(memory, viewport.INPUT, raw)
    cpu = viewport.Simulator(memory)
    memory.cpu = cpu
    ports = Ports(memory)
    cpu.set_tracer(ports)
    memory.memory[0] = basic
    dos_paged = False
    rom_visits = Counter()

    def before_step(cpu):
        nonlocal dos_paged
        pc = cpu.registers[viewport.PC]
        # Переключение только по выборке команды, правила те же, что в run_with_rom.
        if dos_paged and pc >= 0x4000:
            memory.memory[0] = basic
            dos_paged = False
        elif not dos_paged and 0x3D00 <= pc < 0x3E00:
            memory.memory[0] = dos
            dos_paged = True
        if pc < 0x4000:
            assert dos_paged and pc in (0x3D2F, 0x3D30, 0x2A53, 0x2A55), hex(pc)
            rom_visits[pc] += 1

    result = viewport.check_background(cpu, ports, raw, verify_contract=True,
        selector_mode=mode, before_step=before_step)
    expected_ports = (
        [(0x7FFD, 0x1F)],
        [(0x1FFD, 0), (0x7FFD, 0x1F)],
        [(0x7FFD, 0x1F), (0xFFF7, 0xF8)],
    )[mode]
    assert ports.writes == expected_ports * 708
    assert rom_visits == (Counter({pc: 708 for pc in (0x3D2F, 0x3D30, 0x2A53, 0x2A55)})
                          if mode == 2 else Counter())
    assert not dos_paged
    return dict(mode=mode, **result, port_sequence_per_call=expected_ports,
        rom_instruction_visits=dict(rom_visits),
        prepared_state=dict(selector_operand=0x4FB6, selector_target=(0x4FB8, 0x4FCF, 0x4FE5)[mode],
                            row_advance_operand=0x4A44, row_advance=60, stack=0x5BFC))


def main():
    rom_path = viewport.ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'
    basic, dos, _ = model_rom_context(rom_path)
    assert dos[0x3D2F:0x3D31] == bytes.fromhex('00C9')
    assert dos[0x2A53:0x2A56] == bytes.fromhex('ED79C9')
    profiles = [check_mode(mode, basic, dos) for mode in range(3)]
    report = dict(passed=True, cases=sum(p['profiles'] for p in profiles), profiles=profiles,
        original_disk_sha256=sha256(viewport.DISK).hexdigest(),
        engine_sha256=sha256((ARCHIVE / '46_ENGINE.C.sectors.bin').read_bytes()).hexdigest(),
        scene_sha256=sha256(viewport.payload(viewport.SLOT)).hexdigest(),
        basic_rom_sha256=sha256(basic).hexdigest(), dos_rom_sha256=sha256(dos).hexdigest(),
        checker_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        viewport_checker_sha256=sha256(Path(viewport.__file__).read_bytes()).hexdigest(),
        scope='Все 708 штатных окон для каждого из трёх селекторов. Исходные CPU-инструкции, включая четыре инструкции ROM ATM-2, выполняются без подмены вызовов внутри ShowViewport. Загрузка ресурса, стек и два изменяемых операнда подготовлены. IRQ/NMI и задержки памяти не подаются. Физическая разводка расширенных страниц Scorpion/ATM-2 и вход из активного Awaken не доказаны.',
        physical_extended_paging_proved=False, natural_entry_proved=False,
        assembly_executed=False, native_execution=False)
    assert report['cases'] == 2124
    (viewport.ROOT / 'Tools/Disasm/Reports/ArchiveViewportSelectorsVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, cases=report['cases'],
        contracts=[p['contract'] for p in profiles]), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
