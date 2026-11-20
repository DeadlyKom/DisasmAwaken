"""Исходный создатель груза вида 18 и последовательный подбор его реальных записей.

Документация: ../../../Docs/CargoField.md#создание-и-подбор-вида-18
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckActionParameterActivation import flat_action
from CheckActionTextQueueCalls import Memory, Ports
from CheckControlsTextQueue import base_memory
from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers
from CheckScreenUpdate import put


def check():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    flat = flat_action()
    banks = [bytearray(0x4000) for _ in range(8)]
    for bank, address in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        banks[bank][:] = flat[address:address + 0x4000]
    banks[1][:] = base_memory()[0xC000:]
    memory = Memory(banks=banks, out7ffd=0x10)
    cpu = Simulator(memory)
    cpu.set_tracer(Ports(memory))
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    checked = 0
    # Проверка исходных команд ACTION и верхнего окна Controls до подготовки стенда.
    for group in json.loads(flow_bytes):
        if group['name'] not in ('Action', 'Controls'):
            continue
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            pc = row['address']
            if group['name'] == 'Action' and pc >= 0x6000:
                assert bytes(memory[pc:pc + len(raw)]) == raw
            elif group['name'] == 'Controls' and pc >= 0xC000:
                assert bytes(memory.banks[1][pc - 0xC000:pc - 0xC000 + len(raw)]) == raw
            checked += 1
    # Создание пустого грузового состояния и исходного маркера конца обычного массива объектов.
    put(memory, 0x9BD2, [0, 50])
    put(memory, 0x9BD4, bytes(60))
    for index in range(25):
        put(memory, 0xA100 + 64 * index, [0, 0x80])
        memory[0xA118 + 64 * index] = 0
    put(memory, 0xA740, [0x80, 0x80])
    memory[0xA01C] = 0xFE
    parent = 0xA700
    # Расчёт исходного положения родителя, прибавление 200 создателем даст близкие нулевые координаты ребёнка.
    for axis in range(3):
        put(memory, parent + 2 * axis, [0x38, 0xFF])
    for offset in (7, 8, 9, 16):
        memory[parent + offset] = 0
    probes = []

    def run(start, ix, seed):
        put(memory, 0xBFFE, [255, 63])
        cpu.registers[:] = get_registers(dict(PC=start, SP=0xBFFE, IX=ix, IY=0x5C3A, R=seed), None, False)
        read_R = None
        for _ in range(7000):
            pc = cpu.registers[PC]
            if pc == 0x3FFF:
                assert cpu.registers[SP] == 0xC000
                return read_R
            if pc == 0x6429:
                read_R = cpu.registers[0]
            cpu.run()
        raise AssertionError(('step_limit', start, seed))

    # Подбор допустимого начального R выполнением создателя, вид и количество ребёнка не подставляются.
    selected_seed = None
    for seed in range(128):
        put(memory, 0xA100, [0, 0x80])
        memory[parent + 24] = 1
        read_R = run(0x6417, parent, seed)
        kind, amount = memory[0xA123], memory[0xA111]
        probes.append(dict(initial_R=seed, read_R=read_R, kind=kind, amount=amount))
        if kind == 18 and amount == 2:
            selected_seed = seed
            break
    assert selected_seed is not None
    assert bytes(memory[0x9BD4:0x9C10]) == bytes(60)
    milestones = []
    # Последовательная композиция, между создателем и подбором запись ребёнка остаётся неизменной.
    for number in range(1, 102):
        if number > 1:
            memory[parent + 24] = 1
            read_R = run(0x6417, parent, selected_seed)
        assert memory[0xA123] == 18 and memory[0xA111] == 2
        assert memory[0xA10A] == 4 and memory[0xA112] == 0x13
        assert bytes(memory[0xA100:0xA106]) == bytes(6)
        memory[0x7318] = 1
        memory[0x9B1B] = 0
        run(0x7317, 0xABCD, 0)
        assert memory[0x9BE6] == min(2 * number, 200)
        assert memory[0x9BD2:0x9BD4] == [0, 50]
        assert bytes(memory[0xA100:0xA102]) == (b'\0\x80' if number <= 100 else b'\0\0')
        other = bytes(memory[0x9BD4:0x9BE6]) + bytes(memory[0x9BE7:0x9C10])
        assert other == bytes(59)
        if number in (1, 63, 64, 65, 100, 101):
            milestones.append(dict(spawn_and_pickup_pairs=number, raw_quantity=memory[0x9BE6],
                amount_created=2, used_tonnage=memory[0x9BD2], accepted=number <= 100))
    helper_names = ('CheckActionParameterActivation.py', 'CheckActionTextQueueCalls.py', 'CheckControlsTextQueue.py')
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(), original_instructions_checked=checked,
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        helper_source_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
                              for name in helper_names}, R_probes=probes, selected_initial_R=selected_seed,
        original_CreateCargoAndUpdateList_executed=True, original_RequestAimOrCollectTarget_executed=True,
        original_tractor_rule=0x80, kind_created=18, amount_created=2,
        child_record_not_reassigned_between_spawn_and_pickup=True,
        cargo_not_reassigned_between_pairs=True, capacity=50, pair_count=101,
        first_bit7_pair=64, milestones=milestones,
        parent_components_prepared=[-200, -200, -200], parent_ReuseByte_reset_to_1_before_each_spawn=True,
        initial_R_chosen_per_spawn=True, initial_object_list_head_FE_prepared=True,
        original_parent_handler_or_full_frame_executed=False,
        native_occurrence_of_repeated_parent_requests_proved=False,
        original_bit7_game_purpose_proved=False, IRQ_executed=False,
        assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/SpawnedCargoPickupHighBitVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, pairs=101, initial_R=selected_seed, first_bit7_pair=64)))


if __name__ == '__main__':
    check()
