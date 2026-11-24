"""Исходный выбор шаблона, создание класса 12 и первый полный UpdateObjects.

Документация: ../../../Docs/ActionObjectRecords.md#источник-нулевого-unknown11-шаблонного-класса-12
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckActionParameterActivation import flat_action
from CheckClass12State09Byte11 import ReadBanks
from CheckControlsWordRandom import reference as random_step
from CheckMusic import Simulator, get_registers, PC
from CheckScreenUpdate import PortTrace
from skoolkit.simutils import SP, R, IXh, IXl


ROOT = Path(__file__).resolve().parents[3]


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    flat = flat_action()
    banks = [bytearray(0x4000) for _ in range(8)]
    for bank, origin in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        banks[bank][:] = bytes(flat[origin:origin + 0x4000])
    resources = {}
    # Проверка физических файлов и переносимой части ACTION до исполнения создателя.
    for slot in (17, 20, 21, 22, 23, 24):
        entry = next(row for row in manifest['entries'] if row['slot'] == slot)
        raw = (ROOT / (entry['path'] + '.bin')).read_bytes()
        assert raw == disk[entry['offset']:entry['offset'] + len(raw)]
        resources[slot] = raw
    assert bytes(flat[0x6000:0x7F8F]) == resources[17][0x23D:0x21CC]
    assert bytes(flat[0x7F8F:0x10000]) == resources[17][0x1F8F:]
    for slot, bank, origin in ((20, 3, 0xC000), (21, 3, 0xEC00),
            (22, 1, 0xC000), (23, 1, 0xDADE), (24, 4, 0xC000)):
        raw = resources[slot]
        banks[bank][origin - 0xC000:origin - 0xC000 + len(raw)] = raw
    # Подбор входных зёрен, выбор указателя в CPU затем выполняет настоящий BuildSeededIndices.
    seeds = {}
    for control in range(256):
        x, y = 0, control * 25173 & 65535
        for _ in range(control + 1):
            x, y, output, _ = random_step(x, y)
        index = ((output ^ 255) >> 2) & 15
        seeds.setdefault(index, control)
    assert set(seeds) == set(range(16))
    memory = ReadBanks(banks=[bank.copy() for bank in banks], out7ffd=16)
    memory.watched_offsets = {0x2100 + 64 * i + 17 for i in range(26)}
    cpu = Simulator(memory)
    trace = PortTrace(cpu)
    cpu.set_tracer(trace)
    profiles = []
    cases = 0
    for index, control in sorted(seeds.items()):
        pointer = flat[0x7799 + 2 * index] + 256 * flat[0x779A + 2 * index]
        assert flat[pointer + 8:pointer + 10] == [255, 128]
        for refresh in (0, 128):
            baseline = None
            for initial_value in (0, 0x55, 255):
                memory.watching = memory.recording = False
                for bank in range(8):
                    memory.banks[bank][:] = banks[bank]
                trace.writes.clear()
                # Подготовка одной опоры класса 0, трёх свободных слотов и маркера.
                for slot in range(5):
                    address = 0xA100 + 64 * slot
                    for offset in range(64):
                        memory[address + offset] = 0
                    memory[address] = slot + 1 if slot < 4 else 128
                    memory[address + 1] = 1 if slot == 0 else 128
                memory[0xA151] = initial_value
                # Подготовка исходных аргументов Entry, координаты и зерно не меняются после входа.
                for offset in range(9):
                    memory[0x9B78 + offset] = 0
                memory[0x9B82] = memory[0x9B83] = memory[0x9BCD] = 0
                second = control * 25173 & 65535
                for offset, byte in enumerate((0, 0, second & 255, second >> 8, control)):
                    memory[0x9BC1 + offset] = byte
                memory[0xBFFE], memory[0xBFFF] = 255, 63
                cpu.registers[:] = get_registers({'PC': 0x7859, 'SP': 0xBFFE}, None, False)
                cpu.registers[R] = refresh
                memory.field_reads, memory.writes = [], []
                memory.watching = memory.recording = True
                selected = None
                for steps in range(200000):
                    pc = cpu.registers[PC]
                    if pc == 0x3FFF:
                        break
                    if pc == 0x78A1:
                        selected = cpu.registers[IXh] * 256 + cpu.registers[IXl]
                    cpu.run()
                else:
                    raise AssertionError(('Нет возврата создателя', index, refresh))
                memory.watching = memory.recording = False
                assert selected == pointer
                assert memory[0xA152] == 0x12 and memory[0xA14A] == 9
                assert memory[0xA151] == 0
                assert not memory.field_reads
                assert [(offset, value) for bank, offset, value in memory.writes
                    if bank == 2 and offset in memory.watched_offsets] == [(0x2151, 0)]
                # Первый полный обход продолжает созданную запись, её поля не подменяются.
                memory[0xBFFE], memory[0xBFFF] = 255, 63
                cpu.registers[SP], cpu.registers[PC] = 0xBFFE, 0xF729
                memory.field_reads, memory.writes = [], []
                memory.watching = memory.recording = True
                for update_steps in range(200000):
                    if cpu.registers[PC] == 0x3FFF:
                        break
                    cpu.run()
                else:
                    raise AssertionError(('Нет возврата UpdateObjects', index, refresh))
                memory.watching = memory.recording = False
                assert memory.o7ffd == 16 and cpu.registers[SP] == 0xC000
                assert cpu.registers[IXh] * 256 + cpu.registers[IXl] == 0xA200
                assert [memory[0xA14A], memory[0xA14D], memory[0xA156]] == [11, 0, 2]
                assert memory[0xA151] == 0 and not memory.field_reads
                assert not [(bank, offset, value) for bank, offset, value in memory.writes
                    if bank == 2 and offset in memory.watched_offsets]
                # Итог не зависит от прежнего байта свободного слота, нормализация не применяется.
                signature = sha256(b''.join(bytes(bank) for bank in memory.banks)
                    + json.dumps(list(cpu.registers)).encode()).hexdigest()
                if baseline is None:
                    baseline = signature
                assert signature == baseline
                cases += 1
            profiles.append(dict(template_index=index, control=control, initial_R=refresh,
                selected_pointer=pointer, creator_instructions=steps,
                UpdateObjects_instructions=update_steps, final_result_sha256=baseline))
    result = dict(passed=True, cases=cases, original_templates=16,
        initial_free_byte11_values=[0, 0x55, 255], initial_R_profiles=[0, 128],
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],
        physical_resource_sha256={str(slot): sha256(raw).hexdigest() for slot, raw in resources.items()},
        dependency_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
            for name in ('CheckActionParameterActivation.py', 'CheckClass12State09Byte11.py',
                'CheckControlsWordRandom.py')}, profiles=profiles,
        real_banked_template_selection=True, creator_parent_byte11_writes_zero=True,
        creator_and_first_UpdateObjects_byte11_reads=0,
        first_UpdateObjects_parent_state_link_counter=[11, 0, 2],
        all_eight_banks_and_registers_equal_without_normalization=True,
        prepared_initial_list_camera_and_seed=True, continuous_main_game_loop=False,
        all_camera_positions_registers_seeds_or_IRQ_exhausted=False,
        assembly_executed=False, native_execution=False)
    (reports / 'Class12TemplateOriginVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(cases, 'сценариев, 16 исходных шаблонов, создатель и первый полный UpdateObjects')
    return result


if __name__ == '__main__':
    check()
